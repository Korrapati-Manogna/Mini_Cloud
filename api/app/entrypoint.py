"""Container entrypoint for the Mini Cloud API replicas.

Optionally runs PostgreSQL advisory-locked Alembic migrations before replacing the
process with Uvicorn via ``os.execvp`` so Uvicorn receives PID 1 signals directly.
"""

from __future__ import annotations

import logging
import os
import sys

from app.config import get_settings
from app.migrate import run_migrations_with_lock


def main(argv: list[str] | None = None) -> None:
    """Run startup migrations if enabled, then exec Uvicorn."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if settings.run_migrations_on_startup:
        run_migrations_with_lock()

    uvicorn_args = argv if argv is not None else [
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ]
    os.execvp(uvicorn_args[0], uvicorn_args)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
