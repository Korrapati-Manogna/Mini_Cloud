"""AWS 220+ Services Directory & Unified Resource/IaC Workbench API."""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, get_read_db
from app.models import AwsService, ServiceResource, User
from app.schemas import (
    AwsServiceResponse,
    AwsServicesListResponse,
    ServiceResourceActionRequest,
    ServiceResourceCreateRequest,
    ServiceResourceResponse,
)
from app.security import get_current_user
from app.services.audit import record_audit_event
from app.services.aws_blueprints import GLOBAL_SERVICES, build_arn
from app.services.catalog import ensure_catalog_seeded, list_aws_services

router = APIRouter(prefix="/aws-services", tags=["aws-services"])


def _to_service_response(row: AwsService) -> AwsServiceResponse:
    try:
        bp = json.loads(row.blueprint_json or "{}")
    except ValueError:
        bp = {}
    return AwsServiceResponse(
        slug=row.slug,
        name=row.name,
        short_name=row.short_name,
        category=row.category,
        description=row.description,
        console_route=row.console_route,
        has_deep_console=row.has_deep_console,
        primitive_type=row.primitive_type,
        blueprint=bp,
    )


def _to_resource_response(row: ServiceResource) -> ServiceResourceResponse:
    try:
        cfg = json.loads(row.config_json or "{}")
    except ValueError:
        cfg = {}
    try:
        tags = json.loads(row.tags_json or "{}")
    except ValueError:
        tags = {}
    return ServiceResourceResponse(
        id=row.id,
        service_slug=row.service_slug,
        name=row.name,
        region_code=row.region_code,
        status=row.status,
        arn=row.arn,
        config=cfg,
        tags=tags,
        created_at=row.created_at,
    )


@router.get("", response_model=AwsServicesListResponse)
def get_all_aws_services(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    read_db: Session = Depends(get_read_db),
) -> AwsServicesListResponse:
    """Return the DB-seeded catalog of 220+ AWS services across 22 categories."""
    all_services = list_aws_services(read_db, active_only=True)
    categories = sorted({s.category for s in all_services})

    filtered = all_services
    if category:
        filtered = [s for s in filtered if s.category.lower() == category.strip().lower()]
    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            s
            for s in filtered
            if needle in s.name.lower()
            or needle in s.short_name.lower()
            or needle in s.slug.lower()
            or needle in s.description.lower()
        ]

    return AwsServicesListResponse(
        total=len(filtered),
        categories=categories,
        items=[_to_service_response(s) for s in filtered],
    )


@router.get("/{slug}", response_model=AwsServiceResponse)
def get_aws_service_detail(
    slug: str,
    read_db: Session = Depends(get_read_db),
) -> AwsServiceResponse:
    """Return a single AWS service along with its DB-stored blueprint."""
    ensure_catalog_seeded(read_db)
    svc = read_db.get(AwsService, slug)
    if svc is None or not svc.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS service not found")
    return _to_service_response(svc)


@router.get("/{slug}/resources", response_model=list[ServiceResourceResponse])
def list_service_resources(
    slug: str,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[ServiceResourceResponse]:
    """List user resources managed under any AWS service in the Unified Workbench."""
    ensure_catalog_seeded(read_db)
    svc = read_db.get(AwsService, slug)
    if svc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS service not found")
    stmt = (
        select(ServiceResource)
        .where(
            ServiceResource.service_slug == slug,
            ServiceResource.user_id == current_user.id,
        )
        .order_by(ServiceResource.created_at.desc())
    )
    return [_to_resource_response(r) for r in read_db.scalars(stmt).all()]


@router.post(
    "/{slug}/resources",
    response_model=ServiceResourceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_service_resource(
    slug: str,
    payload: ServiceResourceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ServiceResourceResponse:
    """Create a managed resource for any cataloged AWS service."""
    ensure_catalog_seeded(db)
    svc = db.get(AwsService, slug)
    if svc is None or not svc.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS service not found")
    bp = json.loads(svc.blueprint_json or "{}")
    res_type = str(bp.get("resource_type") or slug.replace("-", ""))
    arn = build_arn(
        service=slug,
        region=payload.region_code,
        account_id=str(current_user.id),
        resource_type=res_type,
        resource_name=payload.name.strip(),
        global_service=slug in GLOBAL_SERVICES,
    )
    row = ServiceResource(
        user_id=current_user.id,
        service_slug=slug,
        name=payload.name.strip(),
        region_code=payload.region_code,
        status="active",
        arn=arn,
        config_json=json.dumps(payload.config),
        tags_json=json.dumps(payload.tags),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        event_source=f"{slug}.minicloud.local",
        event_name=f"Create{svc.short_name.replace(' ', '')}Resource",
        user=current_user,
        resource_type=svc.short_name,
        resource_id=row.id,
        request=request,
        details={"name": row.name, "region": row.region_code},
    )
    return _to_resource_response(row)


@router.post("/{slug}/resources/{resource_id}/action", response_model=ServiceResourceResponse)
def execute_service_resource_action(
    slug: str,
    resource_id: uuid.UUID,
    payload: ServiceResourceActionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ServiceResourceResponse:
    """Execute a blueprint-defined lifecycle or operational action on any service resource."""
    svc = db.get(AwsService, slug)
    row = db.get(ServiceResource, resource_id)
    if (
        svc is None
        or row is None
        or row.service_slug != slug
        or (current_user.role != "admin" and row.user_id != current_user.id)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    bp = json.loads(svc.blueprint_json or "{}")
    actions = {a["id"]: a for a in bp.get("actions", []) if isinstance(a, dict)}
    action_def = actions.get(payload.action_id)
    if action_def is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported action '{payload.action_id}' for service '{slug}'",
        )

    cfg = json.loads(row.config_json or "{}")
    if payload.parameters:
        cfg.update(payload.parameters)
    cfg["last_action"] = payload.action_id
    row.config_json = json.dumps(cfg)
    row.status = str(action_def.get("target_status") or "active")
    db.commit()
    db.refresh(row)

    record_audit_event(
        db,
        event_source=f"{slug}.minicloud.local",
        event_name=str(action_def.get("event_name") or payload.action_id),
        user=current_user,
        resource_type=svc.short_name,
        resource_id=row.id,
        request=request,
        details={"action": payload.action_id, "new_status": row.status, "arn": row.arn},
    )
    return _to_resource_response(row)


@router.delete("/{slug}/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service_resource(
    slug: str,
    resource_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a managed service resource."""
    row = db.get(ServiceResource, resource_id)
    if (
        row is None
        or row.service_slug != slug
        or (current_user.role != "admin" and row.user_id != current_user.id)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    name = row.name
    db.delete(row)
    db.commit()
    record_audit_event(
        db,
        event_source=f"{slug}.minicloud.local",
        event_name="DeleteServiceResource",
        user=current_user,
        resource_type=slug,
        resource_id=resource_id,
        request=request,
        details={"name": name},
    )
