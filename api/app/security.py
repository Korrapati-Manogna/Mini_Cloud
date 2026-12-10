"""Authentication and authorization helpers (Argon2 hashing + JWT tokens).

Why Argon2 + PyJWT:
- Argon2 is memory-hard (resistant to GPU cracking) and avoids bcrypt's 72-byte
  truncation limit.
- PyJWT encodes short-lived access tokens and refresh tokens so the API remains
  completely stateless with no server-side session store in Phase 1.
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import IamAccessKey, User
from app.services.rate_limiter import RateLimiterBackend, enforce_rate_limit, get_rate_limiter

# OWASP-recommended Argon2id parameters (19 MiB, 2 iterations) balance strong
# brute-force resistance with predictable CPU/memory usage under high concurrency.
_password_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its stored Argon2 hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except VerifyMismatchError:
        return False


def _create_token(user: User, token_type: str, expires_delta: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user: User) -> str:
    """Issue a short-lived JWT access token."""
    settings = get_settings()
    return _create_token(
        user,
        token_type="access",
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user: User) -> str:
    """Issue a longer-lived JWT refresh token."""
    settings = get_settings()
    return _create_token(
        user,
        token_type="refresh",
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str, expected_type: str) -> dict:
    """Validate JWT signature, expiry, and expected token type."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Expected {expected_type} token",
        )
    return payload


def get_current_user(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_read_db),
    write_db: Session = Depends(get_db),
    limiter: RateLimiterBackend = Depends(get_rate_limiter),
) -> User:
    """Resolve authenticated user via Bearer JWT or X-API-Key and enforce rate limiting."""
    api_key_header = request.headers.get("X-API-Key", "").strip()
    user: User | None = None

    if credentials is not None and credentials.credentials:
        payload = decode_token(credentials.credentials, expected_type="access")
        try:
            user_id = uuid.UUID(payload["sub"])
        except (KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Malformed token subject",
            ) from exc
        user = db.get(User, user_id)
    elif api_key_header and ":" in api_key_header:
        key_id, secret = api_key_header.split(":", 1)
        key_row = write_db.scalar(
            select(IamAccessKey).where(
                IamAccessKey.access_key_id == key_id.strip(),
                IamAccessKey.is_active.is_(True),
            )
        )
        if key_row is None or not verify_password(secret.strip(), key_row.secret_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API access key",
            )
        key_row.last_used_at = datetime.now(UTC)
        write_db.commit()
        user = db.get(User, key_row.user_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token or X-API-Key",
        )

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    # Detach loaded user attributes and return the DB connection immediately
    # before Redis rate-limiting or downstream MinIO/Celery work runs.
    db.expunge(user)
    db.close()

    enforce_rate_limit(request, response, f"user:{user.id}", limiter)
    return user
