"""Shared quota lookup and active-resource counting helpers."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Instance, Quota

ACTIVE_INSTANCE_STATUSES = ("pending", "running", "stopped")


def get_or_create_quota(db: Session, user_id: uuid.UUID) -> Quota:
    """Return the user's Quota row, creating env-configured defaults if absent."""
    quota = db.scalar(select(Quota).where(Quota.user_id == user_id))
    if quota is None:
        settings = get_settings()
        quota = Quota(
            user_id=user_id,
            max_instances=settings.default_max_instances,
            max_storage_mb=settings.default_max_storage_mb,
        )
        db.add(quota)
        db.commit()
        db.refresh(quota)
    return quota


def count_active_instances(db: Session, user_id: uuid.UUID) -> int:
    """Count instances that count toward a user's active instance quota."""
    count = db.scalar(
        select(func.count(Instance.id)).where(
            Instance.user_id == user_id,
            Instance.status.in_(ACTIVE_INSTANCE_STATUSES),
        )
    )
    return int(count or 0)
