"""Per-user and per-IP fixed-window rate limiter backed by Redis.

Why Redis rate limiting:
- Shared across all stateless API replicas so a client cannot bypass limits by
  hitting different backend containers behind the load balancer.
- Uses an atomic pipeline (INCR + EXPIRE on first hit) and returns HTTP 429 with
  standard Retry-After headers when a client exceeds the window allowance.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from fastapi import Depends, HTTPException, Request, Response, status
from redis import Redis
from redis.exceptions import RedisError

from app.config import get_settings


@dataclass(frozen=True)
class RateLimitResult:
    """Outcome of checking a rate-limit bucket."""

    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class RateLimiterBackend(Protocol):
    """Protocol implemented by RedisRateLimiter and test fakes."""

    def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult: ...


@lru_cache
def _shared_rate_limit_redis() -> Redis:
    settings = get_settings()
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


class RedisRateLimiter:
    """Fixed-window Redis counter rate limiter."""

    def __init__(self, client: Redis | None = None) -> None:
        self._client = client or _shared_rate_limit_redis()

    def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        bucket_key = f"minicloud:ratelimit:{key}"
        try:
            pipe = self._client.pipeline()
            pipe.incr(bucket_key)
            pipe.ttl(bucket_key)
            count, ttl = pipe.execute()
            if count == 1 or ttl < 0:
                self._client.expire(bucket_key, window_seconds)
                ttl = window_seconds
            remaining = max(0, limit - int(count))
            return RateLimitResult(
                allowed=int(count) <= limit,
                limit=limit,
                remaining=remaining,
                retry_after=max(1, int(ttl)),
            )
        except RedisError:
            # Fail open on transient Redis outage so legitimate traffic is not blocked.
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=limit,
                retry_after=0,
            )


@lru_cache
def get_rate_limiter() -> RateLimiterBackend:
    """FastAPI dependency returning the shared Redis rate limiter."""
    return RedisRateLimiter()


def enforce_rate_limit(
    request: Request,
    response: Response,
    subject_key: str,
    limiter: RateLimiterBackend,
) -> None:
    """Check rate limit and attach standard rate-limit headers or raise 429."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    result = limiter.check(
        key=subject_key,
        limit=settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )
    response.headers["X-RateLimit-Limit"] = str(result.limit)
    response.headers["X-RateLimit-Remaining"] = str(result.remaining)

    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded ({result.limit} requests per "
                f"{settings.rate_limit_window_seconds}s). Retry after {result.retry_after}s."
            ),
            headers={
                "Retry-After": str(result.retry_after),
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
            },
        )


def client_ip_rate_limit(
    request: Request,
    response: Response,
    limiter: RateLimiterBackend = Depends(get_rate_limiter),
) -> None:
    """Rate-limit unauthenticated endpoints (e.g. login/signup) by client IP."""
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    client_host = forwarded or (request.client.host if request.client else "unknown")
    enforce_rate_limit(request, response, f"ip:{client_host}", limiter)
