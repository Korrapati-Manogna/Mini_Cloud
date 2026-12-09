"""Authentication endpoints: signup, login, refresh, and current profile."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import Quota, User
from app.schemas import (
    LoginRequest,
    QuotaUpdateRequest,
    QuotaUsageResponse,
    RefreshRequest,
    SignupRequest,
    TokenResponse,
    UserResponse,
)
from app.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.services.cache_service import CacheBackend, get_cache, quota_cache_key
from app.services.quotas import count_active_instances, get_or_create_quota
from app.services.rate_limiter import client_ip_rate_limit
from app.services.storage_service import StorageBackend, StorageError, get_storage_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_token_pair(user: User) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(user),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post(
    "/signup",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(client_ip_rate_limit)],
)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> User:
    """Register a new user account and provision default resource quotas."""
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.flush()

    # Attach default quotas immediately so quota checks always find a record.
    db.add(Quota(user_id=user.id))
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(client_ip_rate_limit)])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate with email + password and issue access & refresh JWTs."""
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )
    return _issue_token_pair(user)


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(client_ip_rate_limit)])
def refresh_token(
    payload: RefreshRequest, db: Session = Depends(get_db)
) -> TokenResponse:
    """Exchange a valid refresh token for a fresh access/refresh token pair."""
    claims = decode_token(payload.refresh_token, expected_type="refresh")
    try:
        user_id = uuid.UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token subject",
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return _issue_token_pair(user)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> User:
    """Return the authenticated user's profile."""
    return current_user


@router.get("/quota", response_model=QuotaUsageResponse)
def get_my_quota(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
    storage: StorageBackend = Depends(get_storage_service),
    cache: CacheBackend = Depends(get_cache),
) -> QuotaUsageResponse:
    """Return the authenticated user's quotas and usage (cached in Redis)."""
    settings = get_settings()
    cache_key = quota_cache_key(str(current_user.id))
    if settings.cache_ttl_seconds > 0:
        cached = cache.get_json(cache_key)
        if cached is not None:
            return QuotaUsageResponse.model_validate(cached)

    quota = get_or_create_quota(read_db, current_user.id)
    active_instances = count_active_instances(read_db, current_user.id)
    try:
        used_storage_bytes = storage.total_used_bytes(current_user.id)
    except StorageError:
        used_storage_bytes = 0
    result = QuotaUsageResponse(
        max_instances=quota.max_instances,
        active_instances=active_instances,
        max_storage_mb=quota.max_storage_mb,
        used_storage_bytes=used_storage_bytes,
    )
    if settings.cache_ttl_seconds > 0:
        cache.set_json(
            cache_key,
            result.model_dump(mode="json"),
            ttl_seconds=settings.cache_ttl_seconds,
        )
    return result


@router.patch("/users/{user_id}/quota", response_model=QuotaUsageResponse)
def update_user_quota(
    user_id: uuid.UUID,
    payload: QuotaUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage_service),
    cache: CacheBackend = Depends(get_cache),
) -> QuotaUsageResponse:
    """Admin-only endpoint to adjust a user's compute or storage quota limits."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required to modify quotas",
        )
    target_user = db.get(User, user_id)
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    quota = get_or_create_quota(db, user_id)
    if payload.max_instances is not None:
        quota.max_instances = payload.max_instances
    if payload.max_storage_mb is not None:
        quota.max_storage_mb = payload.max_storage_mb
    db.commit()
    db.refresh(quota)
    cache.delete(quota_cache_key(str(user_id)))

    try:
        used_storage_bytes = storage.total_used_bytes(user_id)
    except StorageError:
        used_storage_bytes = 0
    return QuotaUsageResponse(
        max_instances=quota.max_instances,
        active_instances=count_active_instances(db, user_id),
        max_storage_mb=quota.max_storage_mb,
        used_storage_bytes=used_storage_bytes,
    )
