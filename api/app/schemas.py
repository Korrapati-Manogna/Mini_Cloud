"""Pydantic schemas and instance type catalog for input validation and responses."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class InstanceType(StrEnum):
    """Supported compute instance sizes (analogous to EC2 t3.micro/small/medium)."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


# Fixed hardware profiles mapped to Docker CPU/memory enforcement flags.
# Using a constant table avoids scattered if/elif branches.
INSTANCE_SPECS: dict[InstanceType, dict[str, float | int]] = {
    InstanceType.SMALL: {"cpu_limit": 0.5, "memory_limit_mb": 256},
    InstanceType.MEDIUM: {"cpu_limit": 1.0, "memory_limit_mb": 512},
    InstanceType.LARGE: {"cpu_limit": 2.0, "memory_limit_mb": 1024},
}

# Restrict launchable images to a vetted allowlist of non-root / unprivileged-safe
# images so user containers run cleanly with cap_drop=["ALL"] and no root privileges.
ALLOWED_IMAGES: tuple[str, ...] = ("nginxinc/nginx-unprivileged:alpine", "alpine:latest")


class SignupRequest(BaseModel):
    """Payload for POST /auth/signup."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Payload for POST /auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Payload for POST /auth/refresh."""

    refresh_token: str = Field(min_length=10)


class UserResponse(BaseModel):
    """Public user representation (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT access + refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class InstanceCreateRequest(BaseModel):
    """Payload for POST /instances."""

    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    instance_type: InstanceType = InstanceType.SMALL
    image: str = Field(default="nginxinc/nginx-unprivileged:alpine", max_length=128)


class InstanceResponse(BaseModel):
    """Compute instance representation returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    instance_type: str
    image: str
    container_id: str | None
    network_name: str | None = None
    url: str | None = None
    status: str
    cpu_limit: float
    memory_limit_mb: int
    created_at: datetime
    terminated_at: datetime | None


class InstanceListResponse(BaseModel):
    """Wrapper for listing instances."""

    items: list[InstanceResponse]
    total: int


class ErrorResponse(BaseModel):
    """Consistent error envelope returned across all error handlers."""

    detail: str
    error_code: str


class QuotaUsageResponse(BaseModel):
    """Current resource usage alongside per-user quota ceilings."""

    max_instances: int
    active_instances: int
    max_storage_mb: int
    used_storage_bytes: int


class QuotaUpdateRequest(BaseModel):
    """Admin payload to adjust a user's quotas."""

    max_instances: int | None = Field(default=None, ge=0, le=100)
    max_storage_mb: int | None = Field(default=None, ge=0, le=102400)


class BucketResponse(BaseModel):
    """Result of creating/ensuring a user's object storage bucket."""

    bucket_name: str
    created: bool


class StorageObjectInfo(BaseModel):
    """Metadata for a single object stored in a user's bucket."""

    key: str
    size_bytes: int
    last_modified: datetime | None = None
    etag: str | None = None


class StorageListResponse(BaseModel):
    """Bucket listing paired with storage quota usage."""

    bucket_name: str
    used_bytes: int
    max_storage_mb: int
    items: list[StorageObjectInfo]


class JobResponse(BaseModel):
    """Async provisioning job status returned with 202 Accepted and GET /jobs/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    instance_id: uuid.UUID | None
    action: str
    status: str
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class InstanceUsageSummary(BaseModel):
    """Aggregated compute runtime and cost for a single instance within a billing period."""

    instance_id: uuid.UUID
    instance_name: str
    instance_type: str
    hourly_rate_usd: float
    duration_seconds: float
    cost_usd: float
    still_running: bool


class BillingReportResponse(BaseModel):
    """Monthly usage and cost breakdown for the authenticated user."""

    month: str
    currency: Literal["USD"] = "USD"
    hourly_rates: dict[str, float]
    total_seconds: float
    total_cost_usd: float
    by_type: dict[str, float]
    by_instance: list[InstanceUsageSummary]
