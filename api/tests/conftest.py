"""Pytest fixtures providing isolated DB, fake Redis cache/rate limiter, queue, and MinIO."""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db, get_read_db
from app.main import app
from app.services.cache_service import get_cache
from app.services.job_queue import get_job_queue
from app.services.rate_limiter import RateLimitResult, get_rate_limiter
from app.services.storage_service import (
    ObjectNotFoundError,
    StoredObject,
    get_storage_service,
    validate_object_key,
)
from worker.docker_provisioner import ContainerResult, ProvisioningError
from worker.tasks import (
    process_ecs_launch_job,
    process_ecs_terminate_job,
    process_lambda_invoke,
    process_launch_job,
    process_rds_launch_job,
    process_rds_terminate_job,
    process_reboot_job,
    process_snapshot_job,
    process_ssm_command_job,
    process_start_job,
    process_stop_job,
    process_terminate_job,
)


class FakeProvisioner:
    """In-memory stand-in for DockerProvisioner during unit/integration tests."""

    def __init__(self) -> None:
        self.containers: dict[str, dict] = {}
        self.fail_next_launch = False
        self.fail_next_stop = False

    def launch(
        self,
        instance_id: str,
        user_id: str,
        name: str,
        image: str,
        cpu_limit: float,
        memory_limit_mb: int,
        command: str | None = None,
    ) -> ContainerResult:
        _ = command
        if self.fail_next_launch:
            self.fail_next_launch = False
            raise ProvisioningError("Simulated Docker failure")
        cid = f"fake-ctr-{instance_id.replace('-', '')[:16]}"
        network_name = f"minicloud-net-{user_id}"
        url = f"http://instance-{instance_id.replace('-', '')[:8]}.localhost"
        self.containers[cid] = {
            "user_id": user_id,
            "name": name,
            "image": image,
            "cpu_limit": cpu_limit,
            "memory_limit_mb": memory_limit_mb,
            "network_name": network_name,
            "url": url,
            "status": "running",
        }
        return ContainerResult(
            container_id=cid,
            status="running",
            network_name=network_name,
            url=url,
        )

    def stop(self, container_id: str, instance_id: str | None = None) -> str:
        if self.fail_next_stop:
            self.fail_next_stop = False
            raise ProvisioningError("Simulated stop failure")
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        self.containers[container_id]["status"] = "stopped"
        return "stopped"

    def start(
        self,
        container_id: str,
        instance_id: str | None = None,
        user_id: str | None = None,
    ) -> str:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        self.containers[container_id]["status"] = "running"
        return "running"

    def terminate(self, container_id: str, instance_id: str | None = None) -> None:
        self.containers.pop(container_id, None)

    def reboot(self, container_id: str) -> str:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        self.containers[container_id]["status"] = "running"
        return "running"

    def get_logs(self, container_id: str, tail: int = 100) -> str:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        return f"[fake-logs tail={tail}] container {container_id} healthy"

    def snapshot(self, container_id: str, repo_tag: str) -> int:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        _ = repo_tag
        return 42

    def launch_rds(
        self,
        db_id: str,
        user_id: str,
        name: str,
        engine: str,
        cpu_limit: float,
        memory_limit_mb: int,
        db_name: str,
        username: str,
        password: str,
    ) -> ContainerResult:
        _ = (db_name, username, password)
        cid = f"fake-rds-{db_id.replace('-', '')[:12]}"
        network_name = f"minicloud-net-{user_id}"
        port = 5432 if engine == "postgres" else 6379
        endpoint = f"minicloud-vm-rds-{db_id[:8]}:{port}"
        self.containers[cid] = {
            "user_id": user_id,
            "name": name,
            "engine": engine,
            "cpu_limit": cpu_limit,
            "memory_limit_mb": memory_limit_mb,
            "network_name": network_name,
            "url": endpoint,
            "status": "running",
        }
        return ContainerResult(
            container_id=cid,
            status="running",
            network_name=network_name,
            url=endpoint,
        )

    def run_lambda(
        self,
        runtime: str,
        code: str,
        payload_json: str,
        memory_mb: int,
        timeout_sec: int,
    ) -> tuple[str, str]:
        import io
        import json
        from contextlib import redirect_stdout

        _ = (memory_mb, timeout_sec)
        if runtime.startswith("python"):
            buf = io.StringIO()
            ns: dict[str, Any] = {}
            try:
                with redirect_stdout(buf):
                    exec(compile(code, "lambda.py", "exec"), ns)
                    fn = ns.get("handler")
                    evt = json.loads(payload_json or "{}")
                    res = fn(evt) if callable(fn) else None
                    if res is not None:
                        print(json.dumps(res))
                return "succeeded", buf.getvalue().strip()
            except Exception as exc:
                return "failed", str(exc)
        return "succeeded", f"simulated-{runtime}-ok"

    def exec_command(self, container_id: str, command: str) -> tuple[int, str]:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        return 0, f"[fake-ssm-exec {container_id}] ran: {command}"

    def launch_ecs_service(
        self,
        service_id: str,
        user_id: str,
        service_name: str,
        image_uri: str,
        desired_count: int,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> list[str]:
        cids = []
        for idx in range(desired_count):
            res = self.launch(
                instance_id=f"{service_id}-{idx}",
                user_id=user_id,
                name=f"{service_name}-{idx}",
                image=image_uri,
                cpu_limit=cpu_limit,
                memory_limit_mb=memory_limit_mb,
            )
            cids.append(res.container_id)
        return cids

    def terminate_ecs_service(self, container_ids: list[str]) -> None:
        for cid in container_ids:
            self.terminate(cid)


class FakeCache:
    """In-memory JSON cache stand-in for RedisCache."""

    def __init__(self) -> None:
        self.store: dict[str, Any] = {}
        self.hits = 0

    def get_json(self, key: str) -> Any | None:
        if key in self.store:
            self.hits += 1
            return self.store[key]
        return None

    def set_json(self, key: str, value: Any, ttl_seconds: int = 30) -> None:
        self.store[key] = value

    def delete(self, *keys: str) -> None:
        for key in keys:
            self.store.pop(key, None)

    def ping(self) -> bool:
        return True


class FakeRateLimiter:
    """In-memory rate limiter stand-in for RedisRateLimiter."""

    def __init__(self, override_limit: int | None = None) -> None:
        self.counts: dict[str, int] = {}
        self.override_limit = override_limit

    def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        effective_limit = self.override_limit if self.override_limit is not None else limit
        self.counts[key] = self.counts.get(key, 0) + 1
        count = self.counts[key]
        return RateLimitResult(
            allowed=count <= effective_limit,
            limit=effective_limit,
            remaining=max(0, effective_limit - count),
            retry_after=window_seconds,
        )


class FakeJobQueue:
    """Records enqueued job IDs and optionally executes them eagerly via worker logic."""

    def __init__(
        self,
        db: Session,
        provisioner: FakeProvisioner,
        cache: FakeCache,
        auto_run: bool = True,
    ) -> None:
        self.db = db
        self.provisioner = provisioner
        self.cache = cache
        self.auto_run = auto_run
        self.enqueued: list[tuple[str, str]] = []

    def enqueue_launch(self, job_id: str) -> None:
        self.enqueued.append(("launch", job_id))
        if self.auto_run:
            process_launch_job(job_id, self.db, self.provisioner, self.cache)

    def enqueue_stop(self, job_id: str) -> None:
        self.enqueued.append(("stop", job_id))
        if self.auto_run:
            process_stop_job(job_id, self.db, self.provisioner, self.cache)

    def enqueue_start(self, job_id: str) -> None:
        self.enqueued.append(("start", job_id))
        if self.auto_run:
            process_start_job(job_id, self.db, self.provisioner, self.cache)

    def enqueue_terminate(self, job_id: str) -> None:
        self.enqueued.append(("terminate", job_id))
        if self.auto_run:
            process_terminate_job(job_id, self.db, self.provisioner, self.cache)

    def enqueue_reboot(self, job_id: str) -> None:
        self.enqueued.append(("reboot", job_id))
        if self.auto_run:
            process_reboot_job(job_id, self.db, self.provisioner, self.cache)

    def enqueue_snapshot(self, snapshot_id: str) -> None:
        self.enqueued.append(("snapshot", snapshot_id))
        if self.auto_run:
            process_snapshot_job(snapshot_id, self.db, self.provisioner)

    def fetch_container_logs(self, container_id: str, tail: int = 100) -> str:
        return self.provisioner.get_logs(container_id, tail=tail)

    def enqueue_rds_launch(self, db_id: str, password: str) -> None:
        self.enqueued.append(("rds_launch", db_id))
        if self.auto_run:
            process_rds_launch_job(db_id, password, self.db, self.provisioner)

    def enqueue_rds_terminate(self, container_id: str | None) -> None:
        self.enqueued.append(("rds_terminate", str(container_id)))
        if self.auto_run:
            process_rds_terminate_job(container_id, self.provisioner)

    def invoke_lambda_sync(
        self, invocation_id: str, payload_json: str, timeout_sec: int = 15
    ) -> None:
        _ = timeout_sec
        self.enqueued.append(("lambda_invoke", invocation_id))
        process_lambda_invoke(invocation_id, payload_json, self.db, self.provisioner)

    def enqueue_ecs_launch(self, service_id: str) -> None:
        self.enqueued.append(("ecs_launch", service_id))
        if self.auto_run:
            process_ecs_launch_job(service_id, self.db, self.provisioner)

    def enqueue_ecs_terminate(self, container_ids: list[str]) -> None:
        self.enqueued.append(("ecs_terminate", ",".join(container_ids)))
        if self.auto_run:
            process_ecs_terminate_job(container_ids, self.provisioner)

    def run_ssm_command(self, command_id: str) -> None:
        self.enqueued.append(("ssm_command", command_id))
        process_ssm_command_job(command_id, self.db, self.provisioner)


class FakeStorageService:
    """In-memory stand-in for MinioStorageService during unit/integration tests."""

    def __init__(self) -> None:
        self.buckets: dict[str, dict[str, tuple[bytes, str, datetime]]] = {}

    def bucket_name_for_user(self, user_id: uuid.UUID) -> str:
        return f"minicloud-{user_id}"

    def ensure_bucket(self, user_id: uuid.UUID) -> tuple[str, bool]:
        bucket = self.bucket_name_for_user(user_id)
        if bucket in self.buckets:
            return bucket, False
        self.buckets[bucket] = {}
        return bucket, True

    def list_objects(self, user_id: uuid.UUID) -> list[StoredObject]:
        bucket, _ = self.ensure_bucket(user_id)
        return [
            StoredObject(key=k, size_bytes=len(v[0]), last_modified=v[2], etag="fake-etag")
            for k, v in sorted(self.buckets[bucket].items())
        ]

    def total_used_bytes(self, user_id: uuid.UUID) -> int:
        return sum(obj.size_bytes for obj in self.list_objects(user_id))

    def upload_object(
        self,
        user_id: uuid.UUID,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StoredObject:
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        now = datetime.now(UTC)
        self.buckets[bucket][clean_key] = (data, content_type, now)
        return StoredObject(key=clean_key, size_bytes=len(data), last_modified=now, etag="fake")

    def download_object(self, user_id: uuid.UUID, key: str) -> tuple[bytes, str]:
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        entry = self.buckets[bucket].get(clean_key)
        if entry is None:
            raise ObjectNotFoundError(f"Object '{clean_key}' not found")
        return entry[0], entry[1]

    def delete_object(self, user_id: uuid.UUID, key: str) -> None:
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        if clean_key not in self.buckets[bucket]:
            raise ObjectNotFoundError(f"Object '{clean_key}' not found")
        del self.buckets[bucket][clean_key]

    def presign_download_url(
        self, user_id: uuid.UUID, key: str, expires_seconds: int = 3600
    ) -> str:
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        if clean_key not in self.buckets[bucket]:
            raise ObjectNotFoundError(f"Object '{clean_key}' not found")
        return f"http://minio:9000/{bucket}/{clean_key}?X-Amz-Expires={expires_seconds}"


@pytest.fixture()
def fake_provisioner() -> FakeProvisioner:
    return FakeProvisioner()


@pytest.fixture()
def fake_cache() -> FakeCache:
    return FakeCache()


@pytest.fixture()
def fake_rate_limiter() -> FakeRateLimiter:
    return FakeRateLimiter()


@pytest.fixture()
def fake_storage() -> FakeStorageService:
    return FakeStorageService()


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test.sqlite3"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def fake_job_queue(
    db_session: Session,
    fake_provisioner: FakeProvisioner,
    fake_cache: FakeCache,
) -> FakeJobQueue:
    return FakeJobQueue(db_session, fake_provisioner, fake_cache, auto_run=True)


@pytest.fixture()
def client(
    db_session: Session,
    fake_storage: FakeStorageService,
    fake_cache: FakeCache,
    fake_rate_limiter: FakeRateLimiter,
    fake_job_queue: FakeJobQueue,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    monkeypatch.setattr("app.main.warm_up_job_queue", lambda: None)
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_read_db] = _override_get_db
    app.dependency_overrides[get_storage_service] = lambda: fake_storage
    app.dependency_overrides[get_cache] = lambda: fake_cache
    app.dependency_overrides[get_rate_limiter] = lambda: fake_rate_limiter
    app.dependency_overrides[get_job_queue] = lambda: fake_job_queue
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
