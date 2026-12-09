"""Pytest fixtures providing an isolated SQLite DB and a fake Docker provisioner."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import app
from app.services.docker_provisioner import ContainerResult, ProvisioningError, get_provisioner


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
        self.containers[cid] = {
            "user_id": user_id,
            "name": name,
            "image": image,
            "cpu_limit": cpu_limit,
            "memory_limit_mb": memory_limit_mb,
            "status": "running",
        }
        return ContainerResult(container_id=cid, status="running")

    def stop(self, container_id: str) -> str:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        self.containers[container_id]["status"] = "stopped"
        return "stopped"

    def start(self, container_id: str) -> str:
        if container_id not in self.containers:
            raise ProvisioningError("Container not found")
        self.containers[container_id]["status"] = "running"
        return "running"

    def terminate(self, container_id: str) -> None:
        self.containers.pop(container_id, None)

    def inspect_status(self, container_id: str) -> str | None:
        container = self.containers.get(container_id)
        return container["status"] if container else None


@pytest.fixture()
def fake_provisioner() -> FakeProvisioner:
    return FakeProvisioner()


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
    db_session: Session, fake_provisioner: FakeProvisioner
) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_provisioner] = lambda: fake_provisioner
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
