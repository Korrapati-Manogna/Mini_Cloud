"""Compute instance lifecycle endpoints (async job dispatch + cached read-replica queries)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import Instance, Job, User
from app.schemas import (
    ALLOWED_IMAGES,
    INSTANCE_SPECS,
    InstanceCreateRequest,
    InstanceListResponse,
    InstanceResponse,
    JobResponse,
)
from app.security import get_current_user
from app.services.cache_service import (
    CacheBackend,
    get_cache,
    instances_cache_key,
    invalidate_user_caches,
)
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
    if payload.image not in ALLOWED_IMAGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported image. Allowed images: {', '.join(ALLOWED_IMAGES)}",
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

    spec = INSTANCE_SPECS[payload.instance_type]
    instance = Instance(
        user_id=current_user.id,
        name=payload.name,
        instance_type=payload.instance_type.value,
        image=payload.image,
        status="pending",
        cpu_limit=float(spec["cpu_limit"]),
        memory_limit_mb=int(spec["memory_limit_mb"]),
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
    return job
