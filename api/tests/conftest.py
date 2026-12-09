"""Pytest fixtures providing isolated SQLite DB, fake Docker provisioner, and fake MinIO."""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import app
from app.services.docker_provisioner import ContainerResult, ProvisioningError, get_provisioner
from app.services.storage_service import (
    ObjectNotFoundError,
    StoredObject,
    get_storage_service,
    validate_object_key,
)


class FakeProvisioner:
    """In-memory stand-in for DockerProvisioner during unit/integration tests."""

    def __init__(self) -> None:
        self.containers: dict[str, dict] = {}
        self.fail_next_launch = False

    def launch(
        self,
        instance_id: str,
        user_id: str,
        name: str,
        image: str,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> ContainerResult:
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

    def inspect_status(self, container_id: str) -> str | None:
        container = self.containers.get(container_id)
        return container["status"] if container else None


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


@pytest.fixture()
def fake_provisioner() -> FakeProvisioner:
    return FakeProvisioner()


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
def client(
    db_session: Session,
    fake_provisioner: FakeProvisioner,
    fake_storage: FakeStorageService,
) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_provisioner] = lambda: fake_provisioner
    app.dependency_overrides[get_storage_service] = lambda: fake_storage
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
