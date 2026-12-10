"""Compute instance lifecycle endpoints (async job dispatch + cached read-replica queries)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import ContainerImage, Ec2Snapshot, Instance, InstanceTypeCatalog, Job, Region, User
from app.schemas import (
    ContainerLogsResponse,
    Ec2SnapshotCreateRequest,
    Ec2SnapshotResponse,
    InstanceCreateRequest,
    InstanceListResponse,
    InstanceResponse,
    JobResponse,
)
from app.security import get_current_user
from app.services.audit import record_audit_event
from app.services.cache_service import (
    CacheBackend,
    get_cache,
    instances_cache_key,
    invalidate_user_caches,
)
from app.services.catalog import ensure_catalog_seeded
from app.services.job_queue import JobQueueBackend, get_job_queue
from app.services.quotas import count_active_instances, get_or_create_quota

router = APIRouter(prefix="/instances", tags=["instances"])


def _get_owned_instance(
    instance_id: uuid.UUID,
    current_user: User,
    db: Session,
) -> Instance:
    """Fetch an instance ensuring non-admin users can only access their own resources."""
    instance = db.get(Instance, instance_id)
    if instance is None or instance.status == "terminated":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Instance not found",
        )
    if current_user.role != "admin" and instance.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Instance not found",
        )
    return instance


@router.post("", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def launch_instance(
    payload: InstanceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    cache: CacheBackend = Depends(get_cache),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Job:
    """Enqueue an async compute provisioning job and immediately return 202 Accepted.

    Why async via Celery: Docker image pulls and container startup can take
    several seconds. Enqueueing keeps API latency sub-second and isolates the
    Docker socket exclusively to worker containers.
    """
    ensure_catalog_seeded(db)

    type_spec = db.scalar(
        select(InstanceTypeCatalog).where(
            InstanceTypeCatalog.name == payload.instance_type,
            InstanceTypeCatalog.is_active.is_(True),
        )
    )
    if type_spec is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported or inactive instance type '{payload.instance_type}'",
        )

    if payload.image:
        image_row = db.scalar(
            select(ContainerImage).where(
                ContainerImage.image_uri == payload.image,
                ContainerImage.is_active.is_(True),
            )
        )
        if image_row is None:
            allowed = db.scalars(
                select(ContainerImage.image_uri).where(ContainerImage.is_active.is_(True))
            ).all()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported image. Allowed images: {', '.join(allowed)}",
            )
    else:
        image_row = db.scalar(
            select(ContainerImage)
            .where(ContainerImage.is_active.is_(True))
            .order_by(ContainerImage.is_default.desc())
        )
        if image_row is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No active container images configured in catalog",
            )

    if payload.region_code:
        region_row = db.scalar(
            select(Region).where(
                Region.code == payload.region_code,
                Region.is_active.is_(True),
            )
        )
        if region_row is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported or inactive region '{payload.region_code}'",
            )
    else:
        region_row = db.scalar(
            select(Region).where(Region.is_active.is_(True)).order_by(Region.is_default.desc())
        )

    quota = get_or_create_quota(db, current_user.id)
    active_count = count_active_instances(db, current_user.id)
    if active_count >= quota.max_instances:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Instance quota exceeded: {active_count}/{quota.max_instances} "
                "active instances in use"
            ),
        )

    instance = Instance(
        user_id=current_user.id,
        name=payload.name,
        instance_type=type_spec.name,
        image=image_row.image_uri,
        region_code=region_row.code if region_row else None,
        command=image_row.default_command,
        status="pending",
        cpu_limit=float(type_spec.cpu_limit),
        memory_limit_mb=int(type_spec.memory_limit_mb),
    )
    db.add(instance)
    db.flush()

    job = Job(
        user_id=current_user.id,
        instance_id=instance.id,
        action="launch",
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    invalidate_user_caches(cache, str(current_user.id))
    job_queue.enqueue_launch(str(job.id))
    record_audit_event(
        db,
        event_source="ec2.minicloud.local",
        event_name="RunInstances",
        user=current_user,
        resource_type="Instance",
        resource_id=instance.id,
        request=request,
        details={"instance_type": instance.instance_type, "image": instance.image},
    )
    return job


@router.get("", response_model=InstanceListResponse)
def list_instances(
    include_all: bool = Query(default=False, description="Admins may view all users' instances"),
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
    cache: CacheBackend = Depends(get_cache),
) -> InstanceListResponse:
    """List active instances using Redis cache and PostgreSQL read replica."""
    settings = get_settings()
    is_admin_all = include_all and current_user.role == "admin"
    cache_key = instances_cache_key(str(current_user.id))

    use_cache = not is_admin_all and settings.cache_ttl_seconds > 0
    if use_cache:
        cached = cache.get_json(cache_key)
        if cached is not None:
            return InstanceListResponse.model_validate(cached)

    stmt = select(Instance).where(Instance.status != "terminated")
    if not is_admin_all:
        stmt = stmt.where(Instance.user_id == current_user.id)
    stmt = stmt.order_by(Instance.created_at.desc())
    items = [InstanceResponse.model_validate(inst) for inst in read_db.scalars(stmt).all()]
    result = InstanceListResponse(items=items, total=len(items))

    if use_cache:
        cache.set_json(
            cache_key,
            result.model_dump(mode="json"),
            ttl_seconds=settings.cache_ttl_seconds,
        )

    return result


@router.get("/snapshots", response_model=list[Ec2SnapshotResponse])
def list_snapshots(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[Ec2Snapshot]:
    """List EBS/container image snapshots owned by the current user."""
    stmt = (
        select(Ec2Snapshot)
        .where(Ec2Snapshot.user_id == current_user.id)
        .order_by(Ec2Snapshot.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.get("/{instance_id}", response_model=InstanceResponse)
def get_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> Instance:
    """Retrieve a single instance from the read replica."""
    return _get_owned_instance(instance_id, current_user, read_db)


@router.post(
    "/{instance_id}/stop", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED
)
def stop_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    cache: CacheBackend = Depends(get_cache),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Job:
    """Enqueue an async stop job for a running compute instance."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no active container",
        )

    instance.status = "stopping"
    job = Job(user_id=current_user.id, instance_id=instance.id, action="stop", status="pending")
    db.add(job)
    db.commit()
    db.refresh(job)

    invalidate_user_caches(cache, str(instance.user_id))
    job_queue.enqueue_stop(str(job.id))
    return job


@router.post(
    "/{instance_id}/start", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED
)
def start_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    cache: CacheBackend = Depends(get_cache),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Job:
    """Enqueue an async start job for a stopped compute instance."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no container to start",
        )

    instance.status = "starting"
    job = Job(user_id=current_user.id, instance_id=instance.id, action="start", status="pending")
    db.add(job)
    db.commit()
    db.refresh(job)

    invalidate_user_caches(cache, str(instance.user_id))
    job_queue.enqueue_start(str(job.id))
    return job


@router.delete("/{instance_id}", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def terminate_instance(
    instance_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    cache: CacheBackend = Depends(get_cache),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Job:
    """Enqueue an async terminate job that removes the container and marks it terminated."""
    instance = _get_owned_instance(instance_id, current_user, db)
    instance.status = "terminating"
    job = Job(
        user_id=current_user.id,
        instance_id=instance.id,
        action="terminate",
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    invalidate_user_caches(cache, str(instance.user_id))
    job_queue.enqueue_terminate(str(job.id))
    record_audit_event(
        db,
        event_source="ec2.minicloud.local",
        event_name="TerminateInstances",
        user=current_user,
        resource_type="Instance",
        resource_id=instance.id,
        request=request,
    )
    return job


@router.post(
    "/{instance_id}/reboot", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED
)
def reboot_instance(
    instance_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    cache: CacheBackend = Depends(get_cache),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Job:
    """Enqueue an async container reboot job."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no active container to reboot",
        )
    job = Job(user_id=current_user.id, instance_id=instance.id, action="reboot", status="pending")
    db.add(job)
    db.commit()
    db.refresh(job)

    invalidate_user_caches(cache, str(instance.user_id))
    job_queue.enqueue_reboot(str(job.id))
    record_audit_event(
        db,
        event_source="ec2.minicloud.local",
        event_name="RebootInstances",
        user=current_user,
        resource_type="Instance",
        resource_id=instance.id,
        request=request,
    )
    return job


@router.get("/{instance_id}/logs", response_model=ContainerLogsResponse)
def get_instance_logs(
    instance_id: uuid.UUID,
    tail: int = Query(default=100, ge=10, le=500),
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> ContainerLogsResponse:
    """Fetch container logs through the Celery worker without exposing Docker to the API."""
    instance = _get_owned_instance(instance_id, current_user, read_db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no active container",
        )
    try:
        logs = job_queue.fetch_container_logs(instance.container_id, tail=tail)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to fetch container logs: {exc}",
        ) from exc
    return ContainerLogsResponse(
        instance_id=instance.id,
        container_id=instance.container_id,
        logs=logs,
    )


@router.post(
    "/{instance_id}/snapshots",
    response_model=Ec2SnapshotResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_instance_snapshot(
    instance_id: uuid.UUID,
    payload: Ec2SnapshotCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> Ec2Snapshot:
    """Capture an EBS/container image snapshot asynchronously via Celery."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no container to snapshot",
        )
    snap = Ec2Snapshot(
        user_id=current_user.id,
        instance_id=instance.id,
        name=payload.name.strip(),
        image_tag=f"minicloud-snap-{str(instance.id)[:8]}:{uuid.uuid4().hex[:6]}",
        status="pending",
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)

    job_queue.enqueue_snapshot(str(snap.id))
    record_audit_event(
        db,
        event_source="ec2.minicloud.local",
        event_name="CreateSnapshot",
        user=current_user,
        resource_type="Snapshot",
        resource_id=snap.id,
        request=request,
        details={"instance_id": str(instance.id), "image_tag": snap.image_tag},
    )
    return snap
