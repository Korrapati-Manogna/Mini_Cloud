"""CloudTrail audit event logger recording API mutations and auth events."""

import json
import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def record_audit_event(
    db: Session,
    *,
    event_source: str,
    event_name: str,
    user: User | None = None,
    actor_email: str | None = None,
    resource_type: str = "",
    resource_id: str | uuid.UUID = "",
    request: Request | None = None,
    status: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """Persist an immutable CloudTrail audit event to PostgreSQL."""
    source_ip = ""
    request_id = ""
    if request is not None:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        source_ip = forwarded or (request.client.host if request.client else "")
        request_id = request.headers.get("X-Request-ID", "")

    event = AuditEvent(
        user_id=user.id if user is not None else None,
        actor_email=(user.email if user is not None else actor_email) or "anonymous",
        event_source=event_source,
        event_name=event_name,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else "",
        source_ip=source_ip,
        request_id=request_id,
        status=status,
        details_json=json.dumps(details or {}, default=str),
    )
    db.add(event)
    db.commit()
