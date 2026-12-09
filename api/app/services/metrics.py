"""Prometheus metrics for the stateless FastAPI API replicas.

Why refresh DB/queue gauges on /metrics scrape:
- Counters and histograms track per-replica HTTP traffic in process memory,
  which Prometheus aggregates across all replicas via PromQL sum/rate.
- Active instance counts and Celery queue depth live in PostgreSQL and Redis,
  so reading them on scrape keeps every API replica stateless and accurate.
"""

from functools import lru_cache

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Instance

HTTP_REQUESTS_TOTAL = Counter(
    "minicloud_http_requests_total",
    "Total HTTP requests handled by Mini Cloud API",
    ["method", "path", "status_code"],
)

HTTP_ERRORS_TOTAL = Counter(
    "minicloud_http_errors_total",
    "Total HTTP 4xx/5xx error responses",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "minicloud_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

ACTIVE_INSTANCES_GAUGE = Gauge(
    "minicloud_active_instances",
    "Currently running compute instances grouped by user and instance type",
    ["user_id", "instance_type"],
)

CELERY_QUEUE_LENGTH_GAUGE = Gauge(
    "minicloud_celery_queue_length",
    "Current pending jobs in the Celery Redis queue",
)


def normalize_path(raw_path: str) -> str:
    """Collapse dynamic IDs/keys into template paths to prevent label cardinality explosion."""
    if raw_path.startswith("/static/"):
        return "/static/*"
    if raw_path.startswith("/storage/objects/"):
        return "/storage/objects/{key}"
    parts = raw_path.strip("/").split("/")
    if len(parts) >= 2 and parts[0] == "instances":
        return f"/instances/{{id}}/{parts[2]}" if len(parts) >= 3 else "/instances/{id}"
    if len(parts) == 2 and parts[0] == "jobs":
        return "/jobs/{id}"
    if len(parts) == 4 and parts[0] == "auth" and parts[1] == "users" and parts[3] == "quota":
        return "/auth/users/{id}/quota"
    return raw_path


@lru_cache
def _broker_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(
        settings.celery_broker_url,
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )


def record_http_metric(method: str, path: str, status_code: int, duration_seconds: float) -> None:
    """Record per-request count, error count, and latency histogram."""
    norm_path = normalize_path(path)
    if norm_path in ("/metrics", "/static/*"):
        return
    code_str = str(status_code)
    HTTP_REQUESTS_TOTAL.labels(method=method, path=norm_path, status_code=code_str).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, path=norm_path).observe(duration_seconds)
    if status_code >= 400:
        HTTP_ERRORS_TOTAL.labels(method=method, path=norm_path, status_code=code_str).inc()


def render_prometheus_metrics(read_db: Session) -> tuple[bytes, str]:
    """Refresh live DB/queue gauges and serialize Prometheus metrics output."""
    settings = get_settings()

    # Refresh active running instance gauge per user & type.
    ACTIVE_INSTANCES_GAUGE.clear()
    try:
        rows = read_db.execute(
            select(Instance.user_id, Instance.instance_type, func.count(Instance.id))
            .where(Instance.status == "running")
            .group_by(Instance.user_id, Instance.instance_type)
        ).all()
        for uid, itype, count in rows:
            ACTIVE_INSTANCES_GAUGE.labels(user_id=str(uid), instance_type=itype).set(int(count))
    except Exception:
        pass

    # Refresh Celery Redis queue length gauge.
    try:
        qlen = _broker_redis_client().llen(settings.celery_queue_name)
        CELERY_QUEUE_LENGTH_GAUGE.set(int(qlen))
    except RedisError:
        pass

    return generate_latest(), CONTENT_TYPE_LATEST
