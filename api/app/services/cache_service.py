"""Redis-backed caching layer with TTL and explicit invalidation on writes.

Why cache instance lists and quotas:
- Dashboard polling and read-heavy endpoints hit GET /instances and GET /auth/quota
  frequently. Caching per-user JSON payloads in Redis keeps p95 latency low and
  protects PostgreSQL under load while preserving consistency via write invalidation.
"""

import json
import logging
from functools import lru_cache
from typing import Any, Protocol

from redis import Redis
from redis.exceptions import RedisError

from app.config import get_settings

logger = logging.getLogger(__name__)


class CacheBackend(Protocol):
    """Protocol implemented by RedisCache and test fakes."""

    def get_json(self, key: str) -> Any | None: ...

    def set_json(self, key: str, value: Any, ttl_seconds: int = 30) -> None: ...

    def delete(self, *keys: str) -> None: ...

    def ping(self) -> bool: ...


@lru_cache
def _shared_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


class RedisCache:
    """Thin Redis JSON cache that degrades gracefully on transient Redis errors."""

    def __init__(self, client: Redis | None = None) -> None:
        self._client = client or _shared_redis_client()

    def get_json(self, key: str) -> Any | None:
        try:
            raw = self._client.get(key)
            return json.loads(raw) if raw is not None else None
        except (RedisError, ValueError) as exc:
            logger.warning("Redis cache get failed for %s: %s", key, exc)
            return None

    def set_json(self, key: str, value: Any, ttl_seconds: int = 30) -> None:
        if ttl_seconds <= 0:
            return
        try:
            self._client.setex(key, ttl_seconds, json.dumps(value, default=str))
        except RedisError as exc:
            logger.warning("Redis cache set failed for %s: %s", key, exc)

    def delete(self, *keys: str) -> None:
        if not keys:
            return
        try:
            self._client.delete(*keys)
        except RedisError as exc:
            logger.warning("Redis cache delete failed for %s: %s", keys, exc)

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except RedisError:
            return False


def instances_cache_key(user_id: str) -> str:
    return f"minicloud:cache:instances:{user_id}"


def quota_cache_key(user_id: str) -> str:
    return f"minicloud:cache:quota:{user_id}"


def invalidate_user_caches(cache: CacheBackend, user_id: str) -> None:
    """Clear all cached reads belonging to a specific user."""
    cache.delete(instances_cache_key(user_id), quota_cache_key(user_id))


@lru_cache
def get_cache() -> CacheBackend:
    """FastAPI dependency returning the shared Redis cache backend."""
    return RedisCache()
