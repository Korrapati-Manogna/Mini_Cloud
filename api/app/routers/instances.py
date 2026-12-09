"""Compute instance lifecycle endpoints (launch, list, inspect, start, stop, terminate)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Instance, Job, User
from app.schemas import (
    ALLOWED_IMAGES,
    INSTANCE_SPECS,
    InstanceCreateRequest,
    InstanceListResponse,
    InstanceResponse,
)
from app.security import get_current_user
from app.services.docker_provisioner import Provisioner, ProvisioningError, get_provisioner
from app.services.quotas import count_active_instances, get_or_create_quota

router = APIRouter(prefix="/instances", tags=["instances"])


def _get_owned_instance(
    instance_id: uuid.UUID,
    current_user: User,
    db: Session,
) -> Instance:
    """Fetch an instance ensuring non-admin users can only access their own resources.

    Why 404 instead of 403 for unowned IDs: Prevents resource ID enumeration
    across tenants while strictly isolating every user's instances.
    """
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


@router.post("", response_model=InstanceResponse, status_code=status.HTTP_201_CREATED)
def launch_instance(
    payload: InstanceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provisioner: Provisioner = Depends(get_provisioner),
) -> Instance:
    """Launch a new compute container with enforced CPU and memory limits.

    Phase 1 executes provisioning synchronously during the request and records a
    Job row. Phase 3 will enqueue the Job onto Celery and return 202 Accepted.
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
        status="running",
    )
    db.add(job)
    db.commit()

    try:
        result = provisioner.launch(
            instance_id=str(instance.id),
            user_id=str(current_user.id),
            name=instance.name,
            image=instance.image,
            cpu_limit=instance.cpu_limit,
            memory_limit_mb=instance.memory_limit_mb,
        )
    except ProvisioningError as exc:
        instance.status = "failed"
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    instance.container_id = result.container_id
    instance.network_name = result.network_name
    instance.url = result.url
    instance.status = result.status
    job.status = "succeeded"
    job.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(instance)
    return instance


@router.get("", response_model=InstanceListResponse)
def list_instances(
    include_all: bool = Query(default=False, description="Admins may view all users' instances"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InstanceListResponse:
    """List active instances owned by the current user (or all for admin)."""
    stmt = select(Instance).where(Instance.status != "terminated")
    if not (include_all and current_user.role == "admin"):
        stmt = stmt.where(Instance.user_id == current_user.id)
    stmt = stmt.order_by(Instance.created_at.desc())
    items = list(db.scalars(stmt).all())
    return InstanceListResponse(items=items, total=len(items))


@router.get("/{instance_id}", response_model=InstanceResponse)
def get_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provisioner: Provisioner = Depends(get_provisioner),
) -> Instance:
    """Retrieve a single instance and sync its live Docker status when available."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if instance.container_id:
        live_status = provisioner.inspect_status(instance.container_id)
        if live_status and live_status != instance.status:
            instance.status = live_status
            db.commit()
            db.refresh(instance)
    return instance


@router.post("/{instance_id}/stop", response_model=InstanceResponse)
def stop_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provisioner: Provisioner = Depends(get_provisioner),
) -> Instance:
    """Stop a running compute instance."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no active container",
        )

    job = Job(user_id=current_user.id, instance_id=instance.id, action="stop", status="running")
    db.add(job)
    db.commit()

    try:
        new_status = provisioner.stop(instance.container_id, instance_id=str(instance.id))
    except ProvisioningError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(instance)
    return instance


@router.post("/{instance_id}/start", response_model=InstanceResponse)
def start_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provisioner: Provisioner = Depends(get_provisioner),
) -> Instance:
    """Start a stopped compute instance."""
    instance = _get_owned_instance(instance_id, current_user, db)
    if not instance.container_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instance has no container to start",
        )

    job = Job(user_id=current_user.id, instance_id=instance.id, action="start", status="running")
    db.add(job)
    db.commit()

    try:
        new_status = provisioner.start(
            instance.container_id,
            instance_id=str(instance.id),
            user_id=str(current_user.id),
        )
    except ProvisioningError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    instance.status = new_status
    job.status = "succeeded"
    job.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(instance)
    return instance


@router.delete("/{instance_id}", status_code=status.HTTP_204_NO_CONTENT)
def terminate_instance(
    instance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provisioner: Provisioner = Depends(get_provisioner),
) -> None:
    """Terminate an instance by removing its container and marking it terminated.

    Why soft-delete in DB after removing the container: Preserves usage history
    for Phase 4 billing/metering while immediately removing the container and
    hiding the instance from active listings.
    """
    instance = _get_owned_instance(instance_id, current_user, db)
    job = Job(
        user_id=current_user.id,
        instance_id=instance.id,
        action="terminate",
        status="running",
    )
    db.add(job)
    db.commit()

    if instance.container_id:
        try:
            provisioner.terminate(instance.container_id, instance_id=str(instance.id))
        except ProvisioningError as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(UTC)
            db.commit()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    instance.status = "terminated"
    instance.terminated_at = datetime.now(UTC)
    job.status = "succeeded"
    job.completed_at = datetime.now(UTC)
    db.commit()
