"""Per-user object storage endpoints backed by MinIO (S3-compatible)."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.database import get_read_db
from app.models import User
from app.schemas import BucketResponse, StorageListResponse, StorageObjectInfo
from app.security import get_current_user
from app.services.cache_service import CacheBackend, get_cache, quota_cache_key
from app.services.quotas import get_or_create_quota
from app.services.storage_service import (
    ObjectNotFoundError,
    StorageBackend,
    StorageError,
    get_storage_service,
)

router = APIRouter(prefix="/storage", tags=["storage"])


@router.post("/bucket", response_model=BucketResponse, status_code=status.HTTP_201_CREATED)
def create_bucket(
    current_user: User = Depends(get_current_user),
    storage: StorageBackend = Depends(get_storage_service),
) -> BucketResponse:
    """Create or verify the authenticated user's isolated MinIO bucket."""
    try:
        bucket_name, created = storage.ensure_bucket(current_user.id)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return BucketResponse(bucket_name=bucket_name, created=created)


@router.get("/objects", response_model=StorageListResponse)
def list_objects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_read_db),
    storage: StorageBackend = Depends(get_storage_service),
) -> StorageListResponse:
    """List all objects in the user's bucket along with storage quota usage."""
    quota = get_or_create_quota(db, current_user.id)
    try:
        bucket_name, _ = storage.ensure_bucket(current_user.id)
        objects = storage.list_objects(current_user.id)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    used_bytes = sum(obj.size_bytes for obj in objects)
    return StorageListResponse(
        bucket_name=bucket_name,
        used_bytes=used_bytes,
        max_storage_mb=quota.max_storage_mb,
        items=[
            StorageObjectInfo(
                key=obj.key,
                size_bytes=obj.size_bytes,
                last_modified=obj.last_modified,
                etag=obj.etag,
            )
            for obj in objects
        ],
    )


@router.post("/objects", response_model=StorageObjectInfo, status_code=status.HTTP_201_CREATED)
async def upload_object(
    file: UploadFile = File(...),
    key: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_read_db),
    storage: StorageBackend = Depends(get_storage_service),
    cache: CacheBackend = Depends(get_cache),
) -> StorageObjectInfo:
    """Upload a file into the user's MinIO bucket if within storage quota."""
    target_key = key or file.filename or ""
    if not target_key.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Object key or filename is required",
        )

    data = await file.read()
    quota = get_or_create_quota(db, current_user.id)
    max_storage_mb = quota.max_storage_mb
    max_bytes = max_storage_mb * 1024 * 1024
    db.close()

    def _upload_to_storage():
        existing_objects = storage.list_objects(current_user.id)
        # Re-uploading an existing key replaces its bytes rather than double-counting it.
        existing_without_target = sum(
            obj.size_bytes for obj in existing_objects if obj.key != target_key.strip().lstrip("/")
        )
        if existing_without_target + len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    f"Storage quota exceeded: upload ({len(data)} bytes) would exceed "
                    f"your {max_storage_mb} MB limit"
                ),
            )
        return storage.upload_object(
            user_id=current_user.id,
            key=target_key,
            data=data,
            content_type=file.content_type or "application/octet-stream",
        )

    try:
        uploaded = await run_in_threadpool(_upload_to_storage)
    except HTTPException:
        raise
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    cache.delete(quota_cache_key(str(current_user.id)))
    return StorageObjectInfo(
        key=uploaded.key,
        size_bytes=uploaded.size_bytes,
        last_modified=uploaded.last_modified,
        etag=uploaded.etag,
    )


@router.get("/objects/{key:path}")
def download_object(
    key: str,
    current_user: User = Depends(get_current_user),
    storage: StorageBackend = Depends(get_storage_service),
) -> Response:
    """Download an object owned by the authenticated user."""
    try:
        data, content_type = storage.download_object(current_user.id, key)
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    filename = key.rsplit("/", 1)[-1]
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.delete("/objects/{key:path}", status_code=status.HTTP_204_NO_CONTENT)
def delete_object(
    key: str,
    current_user: User = Depends(get_current_user),
    storage: StorageBackend = Depends(get_storage_service),
    cache: CacheBackend = Depends(get_cache),
) -> None:
    """Delete an object from the authenticated user's bucket."""
    try:
        storage.delete_object(current_user.id, key)
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    cache.delete(quota_cache_key(str(current_user.id)))
