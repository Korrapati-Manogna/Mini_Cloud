"""FastAPI application entrypoint, request-ID logging, health/readiness probes, and dashboard."""

import logging
import socket
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db, get_read_db
from app.routers import (
    auth,
    aws_engines_app,
    aws_engines_infra,
    aws_services,
    aws_suite,
    billing,
    instances,
    jobs,
    platform,
    storage,
)
from app.schemas import ErrorResponse
from app.services.cache_service import CacheBackend, get_cache
from app.services.catalog import ensure_catalog_seeded
from app.services.job_queue import warm_up_job_queue
from app.services.metrics import record_http_metric, render_prometheus_metrics

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("minicloud.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Warm up broker and ensure primary DB catalog is seeded on startup."""
    try:
        warm_up_job_queue()
    except Exception as exc:
        logger.warning("Broker warmup skipped: %s", exc)
    try:
        with SessionLocal() as seed_db:
            ensure_catalog_seeded(seed_db)
    except Exception as exc:
        logger.warning("Startup catalog seed skipped: %s", exc)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description="Stateless self-service cloud platform mimicking AWS EC2/S3/IAM/ELB.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_id_logging_middleware(request: Request, call_next):
    """Attach a unique X-Request-ID, log structured timing, and record Prometheus metrics."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    started = time.perf_counter()
    response = await call_next(request)
    duration_seconds = time.perf_counter() - started
    duration_ms = round(duration_seconds * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    record_http_metric(request.method, request.url.path, response.status_code, duration_seconds)
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s replica=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        socket.gethostname(),
    )
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Return a consistent JSON error payload (preserving headers like Retry-After)."""
    body = ErrorResponse(
        detail=str(exc.detail),
        error_code="RATE_LIMIT_EXCEEDED" if exc.status_code == 429 else f"HTTP_{exc.status_code}",
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=body.model_dump(),
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return a consistent JSON error payload for Pydantic validation errors."""
    first_error = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in first_error.get("loc", []))
    msg = first_error.get("msg", "Invalid request payload")
    detail = f"{loc}: {msg}" if loc else msg
    body = ErrorResponse(detail=detail, error_code="VALIDATION_ERROR")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=body.model_dump(),
    )


@app.get("/healthz", tags=["health"])
async def healthz() -> dict[str, str]:
    """Liveness probe endpoint reporting the serving replica hostname."""
    return {"status": "ok", "replica": socket.gethostname()}


@app.get("/readyz", tags=["health"])
def readyz(
    db: Session = Depends(get_db),
    read_db: Session = Depends(get_read_db),
    cache: CacheBackend = Depends(get_cache),
) -> JSONResponse:
    """Readiness probe verifying primary DB, read replica, and Redis connectivity."""
    try:
        db.execute(text("SELECT 1"))
        primary_ok = True
    except Exception:
        primary_ok = False

    try:
        read_db.execute(text("SELECT 1"))
        replica_ok = True
    except Exception:
        replica_ok = False

    redis_ok = cache.ping()
    ready = primary_ok and replica_ok and redis_ok
    payload = {
        "status": "ready" if ready else "not_ready",
        "primary_db": primary_ok,
        "read_db": replica_ok,
        "redis": redis_ok,
        "replica": socket.gethostname(),
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )


@app.get("/metrics", include_in_schema=False)
def metrics(read_db: Session = Depends(get_read_db)) -> Response:
    """Prometheus scrape endpoint."""
    payload, content_type = render_prometheus_metrics(read_db)
    return Response(content=payload, media_type=content_type)


app.include_router(auth.router)
app.include_router(instances.router)
app.include_router(jobs.router)
app.include_router(storage.router)
app.include_router(billing.router)
app.include_router(platform.router)
app.include_router(aws_services.router)
app.include_router(aws_suite.router)
app.include_router(aws_engines_app.router)
app.include_router(aws_engines_infra.router)

# Serve the Cloudscape React dashboard build (dist/) directly from FastAPI.
_dashboard_root = Path(settings.dashboard_dir)
_dashboard_dist = _dashboard_root / "dist"
_dashboard_path = _dashboard_dist if (_dashboard_dist / "index.html").is_file() else _dashboard_root
if _dashboard_path.is_dir():
    app.mount("/static", StaticFiles(directory=str(_dashboard_path)), name="dashboard-static")

    @app.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return FileResponse(str(_dashboard_path / "index.html"))

    @app.get("/favicon.ico", include_in_schema=False)
    def serve_favicon() -> Response:
        for candidate in (
            _dashboard_path / "favicon.ico",
            _dashboard_root / "public" / "favicon.ico",
        ):
            if candidate.is_file():
                return FileResponse(str(candidate), media_type="image/x-icon")
        return Response(status_code=status.HTTP_204_NO_CONTENT)
