"""S3-compatible object storage service backed by MinIO.

Why per-user buckets:
- Enforces clean tenant isolation at the S3 bucket boundary (mirroring per-tenant
  IAM bucket policies in AWS S3).
- Simplifies per-user storage quota calculation and future lifecycle/backup rules.
"""

import io
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from minio import Minio
from minio.error import S3Error

from app.config import get_settings


class StorageError(Exception):
    """Raised when MinIO rejects or fails a storage operation."""


class ObjectNotFoundError(StorageError):
    """Raised when a requested object key does not exist in the user's bucket."""


@dataclass(frozen=True)
class StoredObject:
    """Metadata for a stored object."""

    key: str
    size_bytes: int
    last_modified: datetime | None = None
    etag: str | None = None


class StorageBackend(Protocol):
    """Protocol implemented by MinioStorageService and test fakes."""

    def bucket_name_for_user(self, user_id: uuid.UUID) -> str: ...

    def ensure_bucket(self, user_id: uuid.UUID) -> tuple[str, bool]: ...

    def list_objects(self, user_id: uuid.UUID) -> list[StoredObject]: ...

    def total_used_bytes(self, user_id: uuid.UUID) -> int: ...

    def upload_object(
        self, user_id: uuid.UUID, key: str, data: bytes, content_type: str
    ) -> StoredObject: ...

    def download_object(self, user_id: uuid.UUID, key: str) -> tuple[bytes, str]: ...

    def delete_object(self, user_id: uuid.UUID, key: str) -> None: ...

    def presign_download_url(
        self, user_id: uuid.UUID, key: str, expires_seconds: int = 3600
    ) -> str: ...


def validate_object_key(raw_key: str) -> str:
    """Sanitize and validate an S3 object key to block path traversal or empty keys."""
    key = raw_key.strip().lstrip("/")
    if not key or len(key) > 512:
        raise StorageError("Object key must be between 1 and 512 characters")
    parts = key.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise StorageError("Invalid object key path")
    return key


class MinioStorageService:
    """Manages per-user MinIO buckets and objects."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def _client(self) -> Minio:
        return Minio(
            self._settings.minio_endpoint,
            access_key=self._settings.minio_access_key,
            secret_key=self._settings.minio_secret_key,
            secure=self._settings.minio_secure,
        )

    def bucket_name_for_user(self, user_id: uuid.UUID) -> str:
        """Return deterministic lowercase S3 bucket name for a user."""
        return f"{self._settings.minio_bucket_prefix}-{user_id}"

    def ensure_bucket(self, user_id: uuid.UUID) -> tuple[str, bool]:
        """Create the user's bucket if it does not yet exist."""
        bucket = self.bucket_name_for_user(user_id)
        client = self._client()
        try:
            if client.bucket_exists(bucket):
                return bucket, False
            client.make_bucket(bucket)
            return bucket, True
        except S3Error as exc:
            raise StorageError(f"Failed to provision bucket: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc

    def list_objects(self, user_id: uuid.UUID) -> list[StoredObject]:
        """List all objects inside the user's bucket."""
        bucket, _ = self.ensure_bucket(user_id)
        client = self._client()
        try:
            objects = client.list_objects(bucket, recursive=True)
            return [
                StoredObject(
                    key=obj.object_name,
                    size_bytes=int(obj.size or 0),
                    last_modified=obj.last_modified,
                    etag=obj.etag,
                )
                for obj in objects
                if obj.object_name
            ]
        except S3Error as exc:
            raise StorageError(f"Failed to list objects: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc

    def total_used_bytes(self, user_id: uuid.UUID) -> int:
        """Return total bytes currently stored in the user's bucket."""
        return sum(obj.size_bytes for obj in self.list_objects(user_id))

    def upload_object(
        self,
        user_id: uuid.UUID,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StoredObject:
        """Upload bytes to the user's bucket."""
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        client = self._client()
        try:
            result = client.put_object(
                bucket_name=bucket,
                object_name=clean_key,
                data=io.BytesIO(data),
                length=len(data),
                content_type=content_type or "application/octet-stream",
            )
            return StoredObject(
                key=clean_key,
                size_bytes=len(data),
                etag=result.etag,
            )
        except S3Error as exc:
            raise StorageError(f"Failed to upload object: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc

    def download_object(self, user_id: uuid.UUID, key: str) -> tuple[bytes, str]:
        """Download an object's bytes and content type from the user's bucket."""
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        client = self._client()
        response = None
        try:
            response = client.get_object(bucket, clean_key)
            data = response.read()
            content_type = response.headers.get("Content-Type", "application/octet-stream")
            return data, content_type
        except S3Error as exc:
            if exc.code in ("NoSuchKey", "NoSuchBucket"):
                raise ObjectNotFoundError(f"Object '{clean_key}' not found") from exc
            raise StorageError(f"Failed to download object: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc
        finally:
            if response is not None:
                response.close()
                response.release_conn()

    def delete_object(self, user_id: uuid.UUID, key: str) -> None:
        """Delete an object from the user's bucket after verifying it exists."""
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        client = self._client()
        try:
            # stat_object verifies existence so DELETE returns 404 on missing keys.
            client.stat_object(bucket, clean_key)
            client.remove_object(bucket, clean_key)
        except S3Error as exc:
            if exc.code in ("NoSuchKey", "NoSuchBucket"):
                raise ObjectNotFoundError(f"Object '{clean_key}' not found") from exc
            raise StorageError(f"Failed to delete object: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc

    def presign_download_url(
        self, user_id: uuid.UUID, key: str, expires_seconds: int = 3600
    ) -> str:
        """Generate a time-limited S3 presigned GET URL."""
        clean_key = validate_object_key(key)
        bucket, _ = self.ensure_bucket(user_id)
        client = self._client()
        try:
            client.stat_object(bucket, clean_key)
            return client.presigned_get_object(
                bucket,
                clean_key,
                expires=timedelta(seconds=expires_seconds),
            )
        except S3Error as exc:
            if exc.code in ("NoSuchKey", "NoSuchBucket"):
                raise ObjectNotFoundError(f"Object '{clean_key}' not found") from exc
            raise StorageError(f"Failed to presign object URL: {exc}") from exc
        except Exception as exc:
            raise StorageError(f"Object storage unavailable: {exc}") from exc


def get_storage_service() -> StorageBackend:
    """FastAPI dependency returning the MinIO storage service."""
    return MinioStorageService()
