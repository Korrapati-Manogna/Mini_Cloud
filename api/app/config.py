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

    # JWT settings: short-lived access tokens + longer-lived refresh tokens
    # reduce blast radius if an access token is leaked.
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Database URL (PostgreSQL in Compose, overridable to SQLite in unit tests)
    database_url: str = "postgresql+psycopg://minicloud:minicloud_dev_password@postgres:5432/minicloud"

    # Docker provisioning defaults
    default_instance_image: str = "nginxinc/nginx-unprivileged:alpine"
    docker_container_prefix: str = "minicloud-vm"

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
