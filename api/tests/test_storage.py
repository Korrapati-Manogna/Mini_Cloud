"""Tests for per-user MinIO storage, storage quota enforcement, and Nginx route config."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Quota, User
from app.services.proxy_config import remove_instance_route, write_instance_route


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_storage_bucket_upload_list_download_delete_and_isolation(client: TestClient) -> None:
    alice = _signup_and_headers(client, "alice-s3@example.com")
    bob = _signup_and_headers(client, "bob-s3@example.com")

    bucket_res = client.post("/storage/bucket", headers=alice)
    assert bucket_res.status_code == 201
    assert bucket_res.json()["created"] is True
    assert bucket_res.json()["bucket_name"].startswith("minicloud-")

    upload = client.post(
        "/storage/objects",
        headers=alice,
        files={"file": ("hello.txt", b"hello mini cloud", "text/plain")},
    )
    assert upload.status_code == 201
    assert upload.json()["key"] == "hello.txt"
    assert upload.json()["size_bytes"] == 16

    listed = client.get("/storage/objects", headers=alice).json()
    assert listed["used_bytes"] == 16
    assert len(listed["items"]) == 1

    # Bob has his own isolated bucket and cannot see or download Alice's file.
    bob_list = client.get("/storage/objects", headers=bob).json()
    assert bob_list["items"] == []
    assert client.get("/storage/objects/hello.txt", headers=bob).status_code == 404
    assert client.delete("/storage/objects/hello.txt", headers=bob).status_code == 404

    dl = client.get("/storage/objects/hello.txt", headers=alice)
    assert dl.status_code == 200
    assert dl.content == b"hello mini cloud"

    assert client.delete("/storage/objects/hello.txt", headers=alice).status_code == 204
    assert client.get("/storage/objects", headers=alice).json()["used_bytes"] == 0


def test_storage_quota_and_invalid_key_rejected(
    client: TestClient, db_session: Session
) -> None:
    headers = _signup_and_headers(client, "storage-cap@example.com")
    user = db_session.scalar(select(User).where(User.email == "storage-cap@example.com"))
    assert user is not None
    quota = db_session.scalar(select(Quota).where(Quota.user_id == user.id))
    assert quota is not None
    quota.max_storage_mb = 1
    db_session.commit()

    # Path traversal key is rejected cleanly.
    bad_key = client.post(
        "/storage/objects",
        headers=headers,
        data={"key": "../secret.txt"},
        files={"file": ("secret.txt", b"abc", "text/plain")},
    )
    assert bad_key.status_code == 400

    # Uploading > 1 MB returns 413 with clear error message.
    too_big = client.post(
        "/storage/objects",
        headers=headers,
        files={"file": ("big.bin", b"x" * (1024 * 1024 + 1), "application/octet-stream")},
    )
    assert too_big.status_code == 413
    assert "Storage quota exceeded" in too_big.json()["detail"]

    quota_res = client.get("/auth/quota", headers=headers)
    assert quota_res.status_code == 200
    assert quota_res.json()["max_storage_mb"] == 1


def test_proxy_route_file_written_and_removed(tmp_path: Path) -> None:
    conf_dir = str(tmp_path)
    instance_id = "12345678-1234-1234-1234-1234567890ab"
    write_instance_route(conf_dir, instance_id, "minicloud-vm-12345678", "localhost")
    conf_file = tmp_path / f"{instance_id}.conf"
    assert conf_file.exists()
    content = conf_file.read_text(encoding="utf-8")
    assert "instance-12345678.localhost" in content
    assert "http://minicloud-vm-12345678:8080" in content

    remove_instance_route(conf_dir, instance_id)
    assert not conf_file.exists()
