"""Authentication endpoints: signup, login, refresh, and current profile."""

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import IamAccessKey, Quota, User
from app.schemas import (
    AdminUserSummary,
    AdminUserUpdateRequest,
    IamAccessKeyCreatedResponse,
    IamAccessKeyCreateRequest,
    IamAccessKeyResponse,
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
from app.services.audit import record_audit_event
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
def signup(
    payload: SignupRequest, request: Request, db: Session = Depends(get_db)
) -> User:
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

    # Attach env-configured default quotas immediately so quota checks always find a record.
    settings = get_settings()
    db.add(
        Quota(
            user_id=user.id,
            max_instances=settings.default_max_instances,
            max_storage_mb=settings.default_max_storage_mb,
        )
    )
    db.commit()
    db.refresh(user)
    record_audit_event(
        db,
        event_source="iam.minicloud.local",
        event_name="CreateUser",
        user=user,
        resource_type="User",
        resource_id=user.id,
        request=request,
    )
    return user


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(client_ip_rate_limit)])
def login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    """Authenticate with email + password and issue access & refresh JWTs."""
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_audit_event(
            db,
            event_source="iam.minicloud.local",
            event_name="ConsoleLogin",
            actor_email=normalized_email,
            resource_type="Session",
            request=request,
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )
    record_audit_event(
        db,
        event_source="iam.minicloud.local",
        event_name="ConsoleLogin",
        user=user,
        resource_type="Session",
        request=request,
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


def _require_admin(current_user: User) -> None:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )


@router.get("/users", response_model=list[AdminUserSummary])
def list_users(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[AdminUserSummary]:
    """Admin-only IAM directory listing all platform users and their applied quotas."""
    _require_admin(current_user)
    settings = get_settings()
    rows = read_db.execute(
        select(User, Quota)
        .outerjoin(Quota, Quota.user_id == User.id)
        .order_by(User.created_at.desc())
    ).all()
    return [
        AdminUserSummary(
            id=u.id,
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            created_at=u.created_at,
            max_instances=q.max_instances if q else settings.default_max_instances,
            max_storage_mb=q.max_storage_mb if q else settings.default_max_storage_mb,
        )
        for u, q in rows
    ]


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user_iam(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Admin-only endpoint to update a user's IAM role or active state."""
    _require_admin(current_user)
    target_user = db.get(User, user_id)
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target_user.id == current_user.id and (
        (payload.role is not None and payload.role != "admin") or payload.is_active is False
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admins cannot demote or disable their own active account",
        )
    if payload.role is not None:
        target_user.role = payload.role
    if payload.is_active is not None:
        target_user.is_active = payload.is_active
    db.commit()
    db.refresh(target_user)
    return target_user


@router.get("/keys", response_model=list[IamAccessKeyResponse])
def list_access_keys(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[IamAccessKey]:
    """List programmatic IAM access keys belonging to the authenticated user."""
    stmt = (
        select(IamAccessKey)
        .where(IamAccessKey.user_id == current_user.id)
        .order_by(IamAccessKey.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.post(
    "/keys",
    response_model=IamAccessKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_access_key(
    payload: IamAccessKeyCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IamAccessKeyCreatedResponse:
    """Generate a new programmatic IAM access key (secret shown once)."""
    access_key_id = f"MCIA{secrets.token_hex(8).upper()}"
    secret_plain = secrets.token_urlsafe(32)
    row = IamAccessKey(
        user_id=current_user.id,
        access_key_id=access_key_id,
        secret_hash=hash_password(secret_plain),
        description=payload.description.strip() or "CLI / API key",
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        event_source="iam.minicloud.local",
        event_name="CreateAccessKey",
        user=current_user,
        resource_type="IamAccessKey",
        resource_id=access_key_id,
        request=request,
    )
    return IamAccessKeyCreatedResponse(
        id=row.id,
        access_key_id=row.access_key_id,
        description=row.description,
        is_active=row.is_active,
        last_used_at=row.last_used_at,
        created_at=row.created_at,
        secret_access_key=secret_plain,
    )


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_access_key(
    key_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Revoke and remove a programmatic IAM access key."""
    row = db.get(IamAccessKey, key_id)
    if row is None or (current_user.role != "admin" and row.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access key not found")
    ak_id = row.access_key_id
    db.delete(row)
    db.commit()
    record_audit_event(
        db,
        event_source="iam.minicloud.local",
        event_name="DeleteAccessKey",
        user=current_user,
        resource_type="IamAccessKey",
        resource_id=ak_id,
        request=request,
    )
