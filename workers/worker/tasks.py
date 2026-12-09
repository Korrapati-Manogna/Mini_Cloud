"""Celery provisioning tasks with usage metering and Prometheus instrumentation.

Why only workers touch Docker and close usage intervals:
- Keeps the Docker socket completely isolated from user-facing API replicas.
- Records exact [started_at, ended_at] UsageRecord intervals at container
  start, stop, and terminate transitions so billing reflects real runtime.
"""

import logging
import time
import uuid
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import Instance, Job, UsageRecord
from app.services.cache_service import CacheBackend, RedisCache, invalidate_user_caches
from worker.celery_app import celery_app
from worker.docker_provisioner import DockerProvisioner, Provisioner, ProvisioningError

logger = logging.getLogger("minicloud.worker")

WORKER_TASKS_TOTAL = Counter(
    "minicloud_worker_tasks_total",
    "Total provisioning tasks processed by Celery workers",
    ["action", "status"],
)

WORKER_TASK_DURATION_SECONDS = Histogram(
    "minicloud_worker_task_duration_seconds",
    "Duration of provisioning tasks in seconds",
    ["action"],
)

WORKER_ACTIVE_INSTANCES = Gauge(
    "minicloud_worker_active_instances",
    "Running instances observed by the worker",
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _open_usage_record(db: Session, instance: Instance, started_at: datetime) -> None:
    """Start a new metering interval when an instance enters the running state."""
    db.add(
        UsageRecord(
            user_id=instance.user_id,
            instance_id=instance.id,
            instance_name=instance.name,
            instance_type=instance.instance_type,
            started_at=started_at,
        )
    )


def _close_open_usage_records(db: Session, instance_id: uuid.UUID, ended_at: datetime) -> None:
    """Close any open metering interval(s) when an instance stops or terminates."""
    open_records = list(
        db.scalars(
            select(UsageRecord).where(
                UsageRecord.instance_id == instance_id,
                UsageRecord.ended_at.is_(None),
            )
        ).all()
    )
    for rec in open_records:
        rec.ended_at = ended_at


def _refresh_active_gauge(db: Session) -> None:
    try:
        count = db.scalar(select(func.count(Instance.id)).where(Instance.status == "running"))
        WORKER_ACTIVE_INSTANCES.set(int(count or 0))
    except Exception:
        pass


def process_launch_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
    delay_seconds: float = 0.0,
) -> None:
    """Execute a container launch job, update Instance + Job, and open a UsageRecord."""
    started = time.perf_counter()
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        logger.warning("Launch job %s or its instance not found", job_id)
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None:
        job.status = "failed"
        job.error_message = "Associated instance missing"
        job.completed_at = _utcnow()
        db.commit()
        WORKER_TASKS_TOTAL.labels(action="launch", status="failed").inc()
        return

    job.status = "running"
    db.commit()

    if delay_seconds > 0:
        time.sleep(delay_seconds)

    try:
        result = provisioner.launch(
            instance_id=str(instance.id),
            user_id=str(instance.user_id),
            name=instance.name,
            image=instance.image,
            cpu_limit=instance.cpu_limit,
            memory_limit_mb=instance.memory_limit_mb,
        )
    except ProvisioningError as exc:
        instance.status = "failed"
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        invalidate_user_caches(cache, str(instance.user_id))
        WORKER_TASKS_TOTAL.labels(action="launch", status="failed").inc()
        WORKER_TASK_DURATION_SECONDS.labels(action="launch").observe(time.perf_counter() - started)
        return

    now = _utcnow()
    instance.container_id = result.container_id
    instance.network_name = result.network_name
    instance.url = result.url
    instance.status = result.status
    job.status = "succeeded"
    job.completed_at = now
    if result.status == "running":
        _open_usage_record(db, instance, now)
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))
    _refresh_active_gauge(db)
    WORKER_TASKS_TOTAL.labels(action="launch", status="succeeded").inc()
    WORKER_TASK_DURATION_SECONDS.labels(action="launch").observe(time.perf_counter() - started)


def process_stop_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container stop job and close open UsageRecords."""
    started = time.perf_counter()
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None or not instance.container_id:
        job.status = "failed"
        job.error_message = "Instance or container missing"
        job.completed_at = _utcnow()
        db.commit()
        WORKER_TASKS_TOTAL.labels(action="stop", status="failed").inc()
        return

    job.status = "running"
    db.commit()

    try:
        new_status = provisioner.stop(instance.container_id, instance_id=str(instance.id))
    except ProvisioningError as exc:
        instance.status = "running"
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        invalidate_user_caches(cache, str(instance.user_id))
        WORKER_TASKS_TOTAL.labels(action="stop", status="failed").inc()
        WORKER_TASK_DURATION_SECONDS.labels(action="stop").observe(time.perf_counter() - started)
        return

    now = _utcnow()
    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = now
    _close_open_usage_records(db, instance.id, now)
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))
    _refresh_active_gauge(db)
    WORKER_TASKS_TOTAL.labels(action="stop", status="succeeded").inc()
    WORKER_TASK_DURATION_SECONDS.labels(action="stop").observe(time.perf_counter() - started)


def process_start_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container start job and open a fresh UsageRecord."""
    started = time.perf_counter()
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None or not instance.container_id:
        job.status = "failed"
        job.error_message = "Instance or container missing"
        job.completed_at = _utcnow()
        db.commit()
        WORKER_TASKS_TOTAL.labels(action="start", status="failed").inc()
        return

    job.status = "running"
    db.commit()

    try:
        new_status = provisioner.start(
            instance.container_id,
            instance_id=str(instance.id),
            user_id=str(instance.user_id),
        )
    except ProvisioningError as exc:
        instance.status = "stopped"
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        invalidate_user_caches(cache, str(instance.user_id))
        WORKER_TASKS_TOTAL.labels(action="start", status="failed").inc()
        WORKER_TASK_DURATION_SECONDS.labels(action="start").observe(time.perf_counter() - started)
        return

    now = _utcnow()
    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = now
    if new_status == "running":
        _open_usage_record(db, instance, now)
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))
    _refresh_active_gauge(db)
    WORKER_TASKS_TOTAL.labels(action="start", status="succeeded").inc()
    WORKER_TASK_DURATION_SECONDS.labels(action="start").observe(time.perf_counter() - started)


def process_terminate_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container termination job and close any open UsageRecords."""
    started = time.perf_counter()
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None:
        job.status = "failed"
        job.error_message = "Instance missing"
        job.completed_at = _utcnow()
        db.commit()
        WORKER_TASKS_TOTAL.labels(action="terminate", status="failed").inc()
        return

    job.status = "running"
    db.commit()

    if instance.container_id:
        try:
            provisioner.terminate(instance.container_id, instance_id=str(instance.id))
        except ProvisioningError as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = _utcnow()
            db.commit()
            invalidate_user_caches(cache, str(instance.user_id))
            WORKER_TASKS_TOTAL.labels(action="terminate", status="failed").inc()
            WORKER_TASK_DURATION_SECONDS.labels(action="terminate").observe(
                time.perf_counter() - started
            )
            return

    now = _utcnow()
    instance.status = "terminated"
    instance.terminated_at = now
    job.status = "succeeded"
    job.completed_at = now
    _close_open_usage_records(db, instance.id, now)
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))
    _refresh_active_gauge(db)
    WORKER_TASKS_TOTAL.labels(action="terminate", status="succeeded").inc()
    WORKER_TASK_DURATION_SECONDS.labels(action="terminate").observe(time.perf_counter() - started)


@celery_app.task(name="minicloud.provision_launch")
def provision_launch(job_id: str) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        process_launch_job(
            job_id=job_id,
            db=db,
            provisioner=DockerProvisioner(),
            cache=RedisCache(),
            delay_seconds=settings.worker_provision_delay_seconds,
        )


@celery_app.task(name="minicloud.provision_stop")
def provision_stop(job_id: str) -> None:
    with SessionLocal() as db:
        process_stop_job(job_id=job_id, db=db, provisioner=DockerProvisioner(), cache=RedisCache())


@celery_app.task(name="minicloud.provision_start")
def provision_start(job_id: str) -> None:
    with SessionLocal() as db:
        process_start_job(job_id=job_id, db=db, provisioner=DockerProvisioner(), cache=RedisCache())


@celery_app.task(name="minicloud.provision_terminate")
def provision_terminate(job_id: str) -> None:
    with SessionLocal() as db:
        process_terminate_job(
            job_id=job_id, db=db, provisioner=DockerProvisioner(), cache=RedisCache()
        )
