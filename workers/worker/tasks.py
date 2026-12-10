"""Celery provisioning tasks with usage metering and Prometheus instrumentation.

Why only workers touch Docker and close usage intervals:
- Keeps the Docker socket completely isolated from user-facing API replicas.
- Records exact [started_at, ended_at] UsageRecord intervals at container
  start, stop, and terminate transitions so billing reflects real runtime.
"""

import json
import logging
import time
import uuid
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    Ec2Snapshot,
    EcsClusterService,
    Instance,
    InstanceTypeCatalog,
    Job,
    LambdaFunction,
    LambdaInvocation,
    RdsDatabase,
    SsmCommandRun,
    UsageRecord,
)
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
            command=instance.command,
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


def process_reboot_job(
    job_id: str,
    db: Session,
    provisioner: Provisioner,
    cache: CacheBackend,
) -> None:
    """Execute an in-place container reboot job."""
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
        new_status = provisioner.reboot(instance.container_id)
    except ProvisioningError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utcnow()
        db.commit()
        invalidate_user_caches(cache, str(instance.user_id))
        WORKER_TASKS_TOTAL.labels(action="reboot", status="failed").inc()
        return

    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = _utcnow()
    db.commit()
    invalidate_user_caches(cache, str(instance.user_id))
    WORKER_TASKS_TOTAL.labels(action="reboot", status="succeeded").inc()


def process_snapshot_job(
    snapshot_id: str,
    db: Session,
    provisioner: Provisioner,
) -> None:
    """Create a container filesystem snapshot image for an EC2 instance."""
    snap = db.get(Ec2Snapshot, uuid.UUID(snapshot_id))
    if snap is None or snap.instance_id is None:
        return
    instance = db.get(Instance, snap.instance_id)
    if instance is None or not instance.container_id:
        snap.status = "failed"
        db.commit()
        return
    try:
        size_mb = provisioner.snapshot(instance.container_id, snap.image_tag)
        snap.size_mb = size_mb
        snap.status = "available"
    except ProvisioningError:
        snap.status = "failed"
    db.commit()


def process_rds_launch_job(
    db_id: str,
    password: str,
    db: Session,
    provisioner: Provisioner,
) -> None:
    """Provision a managed PostgreSQL or Redis RDS container."""
    rds = db.get(RdsDatabase, uuid.UUID(db_id))
    if rds is None:
        return
    type_row = db.get(InstanceTypeCatalog, rds.instance_type)
    cpu_limit = float(type_row.cpu_limit) if type_row else 0.5
    mem_mb = int(type_row.memory_limit_mb) if type_row else 256
    try:
        res = provisioner.launch_rds(
            db_id=str(rds.id),
            user_id=str(rds.user_id),
            name=rds.name,
            engine=rds.engine,
            cpu_limit=cpu_limit,
            memory_limit_mb=mem_mb,
            db_name=rds.db_name,
            username=rds.username,
            password=password,
        )
        rds.container_id = res.container_id
        rds.network_name = res.network_name
        rds.endpoint = res.url
        rds.status = "available" if res.status == "running" else res.status
    except ProvisioningError:
        rds.status = "failed"
    db.commit()


def process_rds_terminate_job(
    container_id: str | None,
    provisioner: Provisioner,
) -> None:
    if container_id:
        try:
            provisioner.terminate(container_id)
        except ProvisioningError:
            pass


def process_lambda_invoke(
    invocation_id: str,
    payload_json: str,
    db: Session,
    provisioner: Provisioner,
) -> None:
    """Execute a Lambda function inside an isolated worker sandbox container."""
    inv = db.get(LambdaInvocation, uuid.UUID(invocation_id))
    if inv is None:
        return
    fn = db.get(LambdaFunction, inv.function_id)
    if fn is None:
        inv.status = "failed"
        inv.error_message = "Function not found"
        db.commit()
        return

    started = time.perf_counter()
    try:
        status_str, logs = provisioner.run_lambda(
            runtime=fn.runtime,
            code=fn.code,
            payload_json=payload_json,
            memory_mb=fn.memory_mb,
            timeout_sec=fn.timeout_sec,
        )
        inv.status = status_str
        inv.output = logs
        if status_str == "failed":
            inv.error_message = logs or "Non-zero exit code"
    except ProvisioningError as exc:
        inv.status = "failed"
        inv.error_message = str(exc)
    inv.duration_ms = max(1, int((time.perf_counter() - started) * 1000))
    db.commit()


def process_ecs_launch_job(service_id: str, db: Session, provisioner: Provisioner) -> None:
    """Provision multi-container ECS/EKS tasks on user's isolated VPC."""
    svc = db.get(EcsClusterService, uuid.UUID(service_id))
    if svc is None:
        return
    try:
        container_ids = provisioner.launch_ecs_service(
            service_id=str(svc.id),
            user_id=str(svc.user_id),
            service_name=svc.service_name,
            image_uri=svc.image_uri,
            desired_count=svc.desired_count,
            cpu_limit=svc.cpu_limit,
            memory_limit_mb=svc.memory_limit_mb,
        )
        svc.container_ids_json = json.dumps(container_ids)
        svc.running_count = len(container_ids)
        svc.status = "ACTIVE"
    except ProvisioningError:
        svc.status = "FAILED"
    db.commit()


def process_ecs_terminate_job(container_ids: list[str], provisioner: Provisioner) -> None:
    if container_ids:
        provisioner.terminate_ecs_service(container_ids)


def process_ssm_command_job(
    command_id: str, db: Session, provisioner: Provisioner
) -> None:
    """Execute SSM Run Command inside a running EC2 container."""
    run = db.get(SsmCommandRun, uuid.UUID(command_id))
    if run is None:
        return
    inst = db.get(Instance, run.instance_id) if run.instance_id else None
    if inst is None or not inst.container_id or inst.status != "running":
        run.status = "Failed"
        run.output = "Target instance is not running or has no container attached."
        db.commit()
        return
    try:
        code, output = provisioner.exec_command(inst.container_id, run.command_text)
        run.status = "Success" if code == 0 else "Failed"
        run.output = output or f"(exit code {code})"
    except ProvisioningError as exc:
        run.status = "Failed"
        run.output = str(exc)
    db.commit()


@celery_app.task(name="minicloud.provision_reboot")
def provision_reboot(job_id: str) -> None:
    with SessionLocal() as db:
        process_reboot_job(
            job_id=job_id, db=db, provisioner=DockerProvisioner(), cache=RedisCache()
        )


@celery_app.task(name="minicloud.provision_snapshot")
def provision_snapshot(snapshot_id: str) -> None:
    with SessionLocal() as db:
        process_snapshot_job(snapshot_id=snapshot_id, db=db, provisioner=DockerProvisioner())


@celery_app.task(name="minicloud.fetch_container_logs")
def fetch_container_logs(container_id: str, tail: int = 100) -> str:
    return DockerProvisioner().get_logs(container_id, tail=tail)


@celery_app.task(name="minicloud.provision_rds_launch")
def provision_rds_launch(db_id: str, password: str) -> None:
    with SessionLocal() as db:
        process_rds_launch_job(
            db_id=db_id, password=password, db=db, provisioner=DockerProvisioner()
        )


@celery_app.task(name="minicloud.provision_rds_terminate")
def provision_rds_terminate(container_id: str | None) -> None:
    process_rds_terminate_job(container_id=container_id, provisioner=DockerProvisioner())


@celery_app.task(name="minicloud.invoke_lambda")
def invoke_lambda(invocation_id: str, payload_json: str) -> None:
    with SessionLocal() as db:
        process_lambda_invoke(
            invocation_id=invocation_id,
            payload_json=payload_json,
            db=db,
            provisioner=DockerProvisioner(),
        )


@celery_app.task(name="minicloud.provision_ecs_service")
def provision_ecs_service(service_id: str) -> None:
    with SessionLocal() as db:
        process_ecs_launch_job(service_id=service_id, db=db, provisioner=DockerProvisioner())


@celery_app.task(name="minicloud.terminate_ecs_service")
def terminate_ecs_service(container_ids: list[str]) -> None:
    process_ecs_terminate_job(container_ids=container_ids, provisioner=DockerProvisioner())


@celery_app.task(name="minicloud.ssm_run_command")
def ssm_run_command(command_id: str) -> None:
    with SessionLocal() as db:
        process_ssm_command_job(command_id=command_id, db=db, provisioner=DockerProvisioner())
