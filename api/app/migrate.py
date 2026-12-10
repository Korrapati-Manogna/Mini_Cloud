"""Database migration runner guarded by a PostgreSQL session advisory lock.

Why this exists:
When running multiple API replicas concurrently (e.g. Docker Compose ``replicas: 3``),
each replica runs this before starting Uvicorn. The PostgreSQL advisory lock
serializes ``alembic upgrade head`` across replicas over a direct connection
(bypassing PgBouncer transaction pooling) so migrations never race and no separate
``migrate`` container is left behind in an Exited state.
"""

from __future__ import annotations

import logging
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, pool, text

from alembic import command
from app.config import get_settings

logger = logging.getLogger("minicloud.migrate")

# Arbitrary deterministic 64-bit signed integer ("MINIMIGR" in ASCII hex).
MIGRATION_ADVISORY_LOCK_ID = 0x4D494E494D494752


def resolve_migration_database_url(database_url: str | None = None) -> str:
    """Return the database URL used for migrations, preferring a direct connection."""
    if database_url:
        return database_url
    settings = get_settings()
    return settings.direct_database_url or settings.database_url


def build_alembic_config(database_url: str) -> Config:
    """Construct an Alembic Config bound to ``api/alembic.ini`` regardless of CWD."""
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("prepend_sys_path", str(api_dir))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def run_migrations_with_lock(database_url: str | None = None) -> None:
    """Run ``alembic upgrade head``, serialized via PostgreSQL advisory lock when on Postgres."""
    target_url = resolve_migration_database_url(database_url)
    alembic_cfg = build_alembic_config(target_url)

    if not target_url.startswith("postgresql"):
        command.upgrade(alembic_cfg, "head")
        return

    # Use a dedicated autocommit NullPool connection so the session-level advisory
    # lock stays held across Alembic's migration transactions and releases immediately.
    lock_engine = create_engine(target_url, poolclass=pool.NullPool, isolation_level="AUTOCOMMIT")
    try:
        with lock_engine.connect() as conn:
            logger.info(
                "Acquiring PostgreSQL migration advisory lock (%s)",
                MIGRATION_ADVISORY_LOCK_ID,
            )
            conn.execute(
                text("SELECT pg_advisory_lock(:lock_id)"),
                {"lock_id": MIGRATION_ADVISORY_LOCK_ID},
            )
            try:
                logger.info("Running Alembic migrations to head")
                command.upgrade(alembic_cfg, "head")
                logger.info("Alembic migrations complete")
            finally:
                conn.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": MIGRATION_ADVISORY_LOCK_ID},
                )
                logger.info("Released PostgreSQL migration advisory lock")
    finally:
        lock_engine.dispose()


def main() -> None:
    """CLI entrypoint for running locked database migrations."""
    logging.basicConfig(
        level=getattr(logging, get_settings().log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    run_migrations_with_lock()


if __name__ == "__main__":
    main()
