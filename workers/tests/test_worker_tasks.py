"""Unit tests for Celery worker provisioning tasks."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
from app.models import Instance, Job, UsageRecord, User
from app.services.cache_service import instances_cache_key
from tests.conftest import FakeCache, FakeProvisioner
from worker.tasks import (
    process_launch_job,
    process_start_job,
    process_stop_job,
    process_terminate_job,
)


@pytest.fixture()
def worker_db(tmp_path: Path) -> Session:
    engine = create_engine(f"sqlite:///{tmp_path / 'worker.sqlite3'}")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_worker_full_instance_lifecycle_and_failure_handling(worker_db: Session) -> None:
    user = User(email="worker-test@example.com", hashed_password="x", role="user")
    worker_db.add(user)
    worker_db.flush()

    instance = Instance(
        user_id=user.id,
        name="worker-vm",
        instance_type="small",
        image="nginxinc/nginx-unprivileged:alpine",
        status="pending",
        cpu_limit=0.5,
        memory_limit_mb=256,
    )
    worker_db.add(instance)
    worker_db.flush()

    launch_job = Job(user_id=user.id, instance_id=instance.id, action="launch", status="pending")
    worker_db.add(launch_job)
    worker_db.commit()

    provisioner = FakeProvisioner()
    cache = FakeCache()
    cache.set_json(instances_cache_key(str(user.id)), {"stale": True})

    process_launch_job(str(launch_job.id), worker_db, provisioner, cache)
    worker_db.refresh(instance)
    worker_db.refresh(launch_job)
    assert launch_job.status == "succeeded"
    assert instance.status == "running"
    assert instance.container_id in provisioner.containers
    assert instances_cache_key(str(user.id)) not in cache.store

    # Failure during stop restores running status and records error_message.
    stop_job = Job(user_id=user.id, instance_id=instance.id, action="stop", status="pending")
    worker_db.add(stop_job)
    worker_db.commit()
    provisioner.fail_next_stop = True
    process_stop_job(str(stop_job.id), worker_db, provisioner, cache)
    worker_db.refresh(stop_job)
    worker_db.refresh(instance)
    assert stop_job.status == "failed"
    assert "Simulated stop failure" in (stop_job.error_message or "")
    assert instance.status == "running"

    # Successful stop -> start -> terminate.
    stop_ok = Job(user_id=user.id, instance_id=instance.id, action="stop", status="pending")
    worker_db.add(stop_ok)
    worker_db.commit()
    process_stop_job(str(stop_ok.id), worker_db, provisioner, cache)
    worker_db.refresh(instance)
    assert instance.status == "stopped"

    start_ok = Job(user_id=user.id, instance_id=instance.id, action="start", status="pending")
    worker_db.add(start_ok)
    worker_db.commit()
    process_start_job(str(start_ok.id), worker_db, provisioner, cache)
    worker_db.refresh(instance)
    assert instance.status == "running"

    term_ok = Job(user_id=user.id, instance_id=instance.id, action="terminate", status="pending")
    worker_db.add(term_ok)
    worker_db.commit()
    process_terminate_job(str(term_ok.id), worker_db, provisioner, cache)
    worker_db.refresh(instance)
    assert instance.status == "terminated"
    assert instance.terminated_at is not None
    assert instance.container_id not in provisioner.containers

    # Launch + start should have created 2 closed UsageRecord intervals.
    usage_rows = list(worker_db.query(UsageRecord).all())
    assert len(usage_rows) == 2
    assert all(row.ended_at is not None for row in usage_rows)
