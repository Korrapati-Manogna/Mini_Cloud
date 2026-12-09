"""SQLAlchemy database engine, session factory, and FastAPI dependency."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def _create_engine():
    settings = get_settings()
    # SQLite (used only in local unit tests) requires check_same_thread=False
    # for FastAPI's test client thread pool; PostgreSQL uses pool_pre_ping.
    if settings.database_url.startswith("sqlite"):
        return create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
        )
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
    )


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped database session per HTTP request and close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
