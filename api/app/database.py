"""SQLAlchemy database engines (primary write + read replica) and FastAPI dependencies.

Why separate write and read sessions:
- Write endpoints (signup, launch, quota updates) talk to the primary database
  through PgBouncer.
- Read-heavy endpoints (instance lists, job polling, dashboards) route to the
  PostgreSQL read replica through PgBouncer to offload the primary under load.
"""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def _build_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_size=15, max_overflow=10, pool_timeout=10)


_settings = get_settings()
engine = _build_engine(_settings.database_url)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

if _settings.read_database_url:
    read_engine = _build_engine(_settings.read_database_url)
    ReadSessionLocal = sessionmaker(bind=read_engine, autocommit=False, autoflush=False)
else:
    read_engine = engine
    ReadSessionLocal = SessionLocal


def get_db() -> Generator[Session, None, None]:
    """Yield a primary write-capable database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_read_db() -> Generator[Session, None, None]:
    """Yield a read-replica database session for read-only queries."""
    db = ReadSessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_databases_ready() -> tuple[bool, bool]:
    """Return (primary_ok, replica_ok) readiness probe flags."""
    primary_ok = False
    replica_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        primary_ok = True
    except Exception:
        primary_ok = False

    try:
        with read_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        replica_ok = True
    except Exception:
        replica_ok = False

    return primary_ok, replica_ok
