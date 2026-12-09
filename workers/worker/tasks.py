"""Celery provisioning tasks executed exclusively in worker containers.

Why only workers touch Docker:
- Keeps the Docker socket completely isolated from user-facing API replicas.
- Allows provisioning (image pulls, network setup, container creation) to scale
  and retry asynchronously without blocking API event loops.
"""

import logging
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import Instance, Job
from app.services.cache_service import CacheBackend, RedisCache, invalidate_user_caches
from worker.celery_app import celery_app
from worker.docker_provisioner import DockerProvisioner, Provisioner, ProvisioningError

logger = logging.getLogger("minicloud.worker")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def process_launch_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
    delay_seconds: float = 0.0,
) -> None:
    """Execute a container launch job and update Instance + Job records."""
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
        return

    instance.container_id = result.container_id
    instance.network_name = result.network_name
    instance.url = result.url
    instance.status = result.status
    job.status = "succeeded"
    job.completed_at = _utcnow()
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))


def process_stop_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container stop job."""
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None or not instance.container_id:
        job.status = "failed"
        job.error_message = "Instance or container missing"
        job.completed_at = _utcnow()
        db.commit()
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
        return

    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = _utcnow()
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))


def process_start_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container start job."""
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None or not instance.container_id:
        job.status = "failed"
        job.error_message = "Instance or container missing"
        job.completed_at = _utcnow()
        db.commit()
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
        return

    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = _utcnow()
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))


def process_terminate_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute a container termination job."""
    job = db.get(Job, uuid.UUID(job_id))
    if job is None or job.instance_id is None:
        return
    instance = db.get(Instance, job.instance_id)
    if instance is None:
        job.status = "failed"
        job.error_message = "Instance missing"
        job.completed_at = _utcnow()
        db.commit()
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
            return

    instance.status = "terminated"
    instance.terminated_at = _utcnow()
    job.status = "succeeded"
    job.completed_at = _utcnow()
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))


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
