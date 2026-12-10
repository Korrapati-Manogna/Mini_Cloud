"""Unit tests for advisory-locked startup migrations and API entrypoint."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, inspect

from app import entrypoint, migrate
from app.config import Settings


def test_resolve_migration_database_url_prefers_direct_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Direct database URL should override PgBouncer DATABASE_URL when configured."""
    monkeypatch.setattr(
        migrate,
        "get_settings",
        lambda: Settings(
            database_url="postgresql+psycopg://user:pw@pgbouncer:6432/db",
            direct_database_url="postgresql+psycopg://user:pw@postgres:5432/db",
        ),
    )
    assert (
        migrate.resolve_migration_database_url()
        == "postgresql+psycopg://user:pw@postgres:5432/db"
    )
    assert migrate.resolve_migration_database_url("sqlite:///custom.db") == "sqlite:///custom.db"


def test_run_migrations_with_lock_acquires_and_releases_advisory_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL migrations must serialize with pg_advisory_lock and unlock on failure."""
    executed_sql: list[tuple[str, dict]] = []
    upgrade_calls: list[str] = []

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, stmt, params=None):
            executed_sql.append((str(stmt), dict(params or {})))

    fake_engine = MagicMock()
    fake_engine.connect.return_value = FakeConn()

    monkeypatch.setattr(migrate, "create_engine", lambda *_args, **_kwargs: fake_engine)

    def fake_upgrade(_cfg, revision: str) -> None:
        upgrade_calls.append(revision)
        raise RuntimeError("simulated migration failure")

    monkeypatch.setattr(migrate.command, "upgrade", fake_upgrade)

    with pytest.raises(RuntimeError, match="simulated migration failure"):
        migrate.run_migrations_with_lock("postgresql+psycopg://user:pw@postgres:5432/db")

    assert upgrade_calls == ["head"]
    assert len(executed_sql) == 2
    assert "pg_advisory_lock" in executed_sql[0][0]
    assert "pg_advisory_unlock" in executed_sql[1][0]
    assert executed_sql[0][1] == {"lock_id": migrate.MIGRATION_ADVISORY_LOCK_ID}
    assert executed_sql[1][1] == {"lock_id": migrate.MIGRATION_ADVISORY_LOCK_ID}
    fake_engine.dispose.assert_called_once()


def test_run_migrations_with_lock_executes_alembic_on_sqlite(tmp_path: Path) -> None:
    """Alembic config resolution should work from any CWD and create all migrated tables."""
    db_path = tmp_path / "alembic_smoke.db"
    url = f"sqlite:///{db_path}"

    migrate.run_migrations_with_lock(url)

    engine = create_engine(url)
    try:
        tables = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()

    assert {"users", "quotas", "instances", "jobs", "alembic_version"}.issubset(tables)


@pytest.mark.parametrize("run_on_startup", [False, True])
def test_entrypoint_respects_run_migrations_on_startup(
    monkeypatch: pytest.MonkeyPatch, run_on_startup: bool
) -> None:
    """Entrypoint runs locked migrations only when RUN_MIGRATIONS_ON_STARTUP is enabled."""
    migrated = False
    exec_calls: list[tuple[str, list[str]]] = []

    monkeypatch.setattr(
        entrypoint,
        "get_settings",
        lambda: Settings(run_migrations_on_startup=run_on_startup),
    )

    def fake_migrate() -> None:
        nonlocal migrated
        migrated = True

    def fake_execvp(cmd: str, args: list[str]) -> None:
        exec_calls.append((cmd, args))

    monkeypatch.setattr(entrypoint, "run_migrations_with_lock", fake_migrate)
    monkeypatch.setattr(entrypoint.os, "execvp", fake_execvp)

    entrypoint.main()

    assert migrated is run_on_startup
    assert exec_calls == [
        ("uvicorn", ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"])
    ]
