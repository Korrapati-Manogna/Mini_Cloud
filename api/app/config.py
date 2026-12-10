"""Application configuration loaded exclusively from environment variables.

Why env-only config: Keeps every API container identical and stateless so
horizontal scaling (Phase 3/5) requires zero per-instance config files.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings validated at startup."""

    app_name: str = "Mini Cloud"
    environment: str = "development"
    log_level: str = "INFO"

    # Region & platform metadata (driven from environment rather than UI constants)
    region_code: str = "us-east-1"
    region_name: str = "US East (Local Docker)"
    availability_zone: str = "us-east-1a"
    currency: str = "USD"

    # Default per-tenant quotas applied on signup
    default_max_instances: int = 5
    default_max_storage_mb: int = 1024

    # Observability UI URLs served dynamically to the Console
    grafana_url: str = "http://localhost:3000"
    prometheus_url: str = "http://localhost:9090"

    # Instance validation policy
    instance_name_pattern: str = r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$"

    # JWT settings: short-lived access tokens + longer-lived refresh tokens
    # reduce blast radius if an access token is leaked.
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Database URLs (primary for writes, read replica via PgBouncer for reads/dashboards)
    database_url: str = (
        "postgresql+psycopg://minicloud:minicloud_dev_password@pgbouncer:6432/minicloud"
    )
    read_database_url: str = ""
    # Direct PostgreSQL URL bypassing PgBouncer transaction pooling for schema migrations
    direct_database_url: str = ""
    run_migrations_on_startup: bool = False

    # Redis cache, rate limiting, and Celery broker
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_queue_name: str = "minicloud_jobs"
    cache_ttl_seconds: int = 30

    # Per-user / per-IP rate limiting
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60

    # Optional artificial delay in workers to demonstrate non-blocking 202 launches
    worker_provision_delay_seconds: float = 0.0

    # Docker provisioning & per-user network isolation defaults
    default_instance_image: str = "nginxinc/nginx-unprivileged:alpine"
    docker_container_prefix: str = "minicloud-vm"
    docker_network_prefix: str = "minicloud-net"

    # Reverse proxy (Nginx) routing for instance-<id>.localhost
    proxy_container_name: str = "minicloud-proxy"
    proxy_conf_dir: str = "/etc/nginx/conf.d/instances"
    instance_domain_suffix: str = "localhost"

    # Object storage (MinIO S3-compatible)
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minicloud_minio"
    minio_secret_key: str = "minicloud_minio_secret"
    minio_secure: bool = False
    minio_bucket_prefix: str = "minicloud"

    # Optional override for dashboard directory path (defaults to repo_root/dashboard)
    dashboard_dir: str = str(Path(__file__).resolve().parents[2] / "dashboard")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance so env parsing happens once per process."""
    return Settings()
