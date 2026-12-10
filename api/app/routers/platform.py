"""Dynamic service catalog, control-plane metadata, and live telemetry summary endpoints."""

import socket
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import ContainerImage, Instance, InstanceTypeCatalog, Job, Region, User
from app.schemas import (
    ContainerImageCreateRequest,
    ContainerImageResponse,
    InstanceTypeCatalogResponse,
    InstanceTypeCreateRequest,
    InstanceTypeUpdateRequest,
    PlatformCatalogResponse,
    PlatformDefaultsResponse,
    RegionCreateRequest,
    RegionResponse,
    TelemetrySummaryResponse,
)
from app.security import get_current_user
from app.services.catalog import (
    ensure_catalog_seeded,
    list_container_images,
    list_instance_types,
    list_regions,
)
from app.services.metrics import _broker_redis_client

router = APIRouter(tags=["platform"])


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required to modify service catalog",
        )


@router.get("/catalog", response_model=PlatformCatalogResponse)
def get_platform_catalog(
    include_inactive: bool = False,
    read_db: Session = Depends(get_read_db),
) -> PlatformCatalogResponse:
    """Return dynamic regions, instance types, pricing, vetted AMIs, and env defaults."""
    settings = get_settings()
    active_only = not include_inactive
    regions = list_regions(read_db, active_only=active_only)
    instance_types = list_instance_types(read_db, active_only=active_only)
    images = list_container_images(read_db, active_only=active_only)

    return PlatformCatalogResponse(
        defaults=PlatformDefaultsResponse(
            app_name=settings.app_name,
            environment=settings.environment,
            currency=settings.currency,
            default_max_instances=settings.default_max_instances,
            default_max_storage_mb=settings.default_max_storage_mb,
            access_token_expire_minutes=settings.access_token_expire_minutes,
            refresh_token_expire_days=settings.refresh_token_expire_days,
            rate_limit_requests=settings.rate_limit_requests,
            rate_limit_window_seconds=settings.rate_limit_window_seconds,
            instance_name_pattern=settings.instance_name_pattern,
            docker_network_prefix=settings.docker_network_prefix,
            minio_bucket_prefix=settings.minio_bucket_prefix,
            instance_domain_suffix=settings.instance_domain_suffix,
            grafana_url=settings.grafana_url,
            prometheus_url=settings.prometheus_url,
        ),
        regions=[RegionResponse.model_validate(r) for r in regions],
        instance_types=[InstanceTypeCatalogResponse.model_validate(t) for t in instance_types],
        images=[ContainerImageResponse.model_validate(img) for img in images],
    )


@router.get("/platform/telemetry", response_model=TelemetrySummaryResponse)
def get_telemetry_summary(
    _current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> TelemetrySummaryResponse:
    """Return a structured live telemetry snapshot for the CloudWatch Console page."""
    settings = get_settings()

    inst_rows = read_db.execute(
        select(Instance.instance_type, func.count(Instance.id))
        .where(Instance.status == "running")
        .group_by(Instance.instance_type)
    ).all()
    by_type = {str(itype): int(cnt) for itype, cnt in inst_rows}

    job_rows = read_db.execute(
        select(Job.status, func.count(Job.id)).group_by(Job.status)
    ).all()
    jobs_by_status = {str(st): int(cnt) for st, cnt in job_rows}

    total_users = int(read_db.scalar(select(func.count(User.id))) or 0)

    queue_len = 0
    try:
        queue_len = int(_broker_redis_client().llen(settings.celery_queue_name))
    except RedisError:
        queue_len = 0

    return TelemetrySummaryResponse(
        replica=socket.gethostname(),
        active_instances_total=sum(by_type.values()),
        active_instances_by_type=by_type,
        celery_queue_length=queue_len,
        jobs_by_status=jobs_by_status,
        total_users=total_users,
        grafana_url=settings.grafana_url,
        prometheus_url=settings.prometheus_url,
    )


@router.post("/catalog/regions", response_model=RegionResponse, status_code=status.HTTP_201_CREATED)
def create_region(
    payload: RegionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Region:
    """Admin-only endpoint to register a new cloud region."""
    _require_admin(current_user)
    ensure_catalog_seeded(db)
    if db.get(Region, payload.code) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Region '{payload.code}' already exists",
        )
    if payload.is_default:
        for existing in db.scalars(select(Region).where(Region.is_default.is_(True))).all():
            existing.is_default = False
    region = Region(
        code=payload.code,
        name=payload.name,
        availability_zone=payload.availability_zone,
        endpoint_suffix=payload.endpoint_suffix,
        is_default=payload.is_default,
        is_active=True,
    )
    db.add(region)
    db.commit()
    db.refresh(region)
    return region


@router.post(
    "/catalog/instance-types",
    response_model=InstanceTypeCatalogResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_instance_type(
    payload: InstanceTypeCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InstanceTypeCatalog:
    """Admin-only endpoint to add a compute instance type and hourly price."""
    _require_admin(current_user)
    ensure_catalog_seeded(db)
    if db.get(InstanceTypeCatalog, payload.name) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Instance type '{payload.name}' already exists",
        )
    row = InstanceTypeCatalog(
        name=payload.name,
        display_name=payload.display_name,
        cpu_limit=payload.cpu_limit,
        memory_limit_mb=payload.memory_limit_mb,
        hourly_rate_usd=payload.hourly_rate_usd,
        description=payload.description,
        sort_order=payload.sort_order,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/catalog/instance-types/{name}", response_model=InstanceTypeCatalogResponse)
def update_instance_type(
    name: str,
    payload: InstanceTypeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InstanceTypeCatalog:
    """Admin-only endpoint to update instance specs, hourly price, or active state."""
    _require_admin(current_user)
    ensure_catalog_seeded(db)
    row = db.get(InstanceTypeCatalog, name)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instance type not found")
    fields = (
        "display_name",
        "cpu_limit",
        "memory_limit_mb",
        "hourly_rate_usd",
        "description",
        "is_active",
    )
    for field in fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(row, field, val)
    db.commit()
    db.refresh(row)
    return row


@router.post(
    "/catalog/images",
    response_model=ContainerImageResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_container_image(
    payload: ContainerImageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContainerImage:
    """Admin-only endpoint to register a vetted container image (AMI)."""
    _require_admin(current_user)
    ensure_catalog_seeded(db)
    existing = db.scalar(
        select(ContainerImage).where(ContainerImage.image_uri == payload.image_uri)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Image '{payload.image_uri}' already exists",
        )
    if payload.is_default:
        for cur in db.scalars(
            select(ContainerImage).where(ContainerImage.is_default.is_(True))
        ).all():
            cur.is_default = False
    row = ContainerImage(
        image_uri=payload.image_uri,
        display_name=payload.display_name,
        description=payload.description,
        default_command=payload.default_command,
        is_default=payload.is_default,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/catalog/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_container_image(
    image_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Admin-only endpoint to deactivate an AMI from future launches."""
    _require_admin(current_user)
    ensure_catalog_seeded(db)
    row = db.get(ContainerImage, image_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    row.is_active = False
    db.commit()
