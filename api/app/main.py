"""FastAPI application entrypoint, consistent error handlers, and dashboard mount."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.routers import auth, instances, storage
from app.schemas import ErrorResponse

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Self-service mini cloud platform mimicking core AWS EC2/S3/IAM workflows.",
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Return a consistent JSON error payload for all HTTPExceptions."""
    body = ErrorResponse(
        detail=str(exc.detail),
        error_code=f"HTTP_{exc.status_code}",
    )
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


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
def healthz() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(instances.router)
app.include_router(storage.router)

# Serve the minimal Phase 1 dashboard directly from FastAPI so one command starts
# the entire platform without needing an extra reverse-proxy container yet.
_dashboard_path = Path(settings.dashboard_dir)
if _dashboard_path.is_dir():
    app.mount("/static", StaticFiles(directory=str(_dashboard_path)), name="dashboard-static")

    @app.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return FileResponse(str(_dashboard_path / "index.html"))
