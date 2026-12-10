"""Tests for async compute jobs, Redis caching, rate limiting, and multi-tenant isolation."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, Quota, User
from tests.conftest import FakeCache, FakeJobQueue, FakeProvisioner, FakeRateLimiter


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_healthz_readyz_request_id_and_dashboard(client: TestClient) -> None:
    health = client.get("/healthz", headers={"X-Request-ID": "req-123"})
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.headers["X-Request-ID"] == "req-123"

    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["redis"] is True

    dash = client.get("/")
    assert dash.status_code == 200
    assert "Mini Cloud Console" in dash.text
    assert "/static/favicon.svg" in dash.text

    favicon = client.get("/favicon.ico")
    assert favicon.status_code == 200
    assert len(favicon.content) > 0


def test_async_instance_lifecycle_returns_202_and_polls_job(
    client: TestClient,
    db_session: Session,
    fake_provisioner: FakeProvisioner,
    fake_job_queue: FakeJobQueue,
) -> None:
    headers = _signup_and_headers(client, "owner@example.com")

    # Defer worker execution to verify 202 Accepted returns immediately while pending.
    fake_job_queue.auto_run = False
    launch_res = client.post(
        "/instances",
        headers=headers,
        json={
            "name": "web-01",
            "instance_type": "medium",
            "image": "nginxinc/nginx-unprivileged:alpine",
        },
    )
    assert launch_res.status_code == 202
    job = launch_res.json()
    assert job["action"] == "launch"
    assert job["status"] == "pending"
    inst_id = job["instance_id"]

    # Simulate worker picking up the job.
    fake_job_queue.auto_run = True
    fake_job_queue.enqueue_launch(job["id"])

    job_status = client.get(f"/jobs/{job['id']}", headers=headers)
    assert job_status.status_code == 200
    assert job_status.json()["status"] == "succeeded"

    inst = client.get(f"/instances/{inst_id}", headers=headers).json()
    assert inst["name"] == "web-01"
    assert inst["status"] == "running"
    assert inst["cpu_limit"] == 1.0
    assert inst["memory_limit_mb"] == 512
    assert inst["network_name"].startswith("minicloud-net-")
    assert inst["url"].endswith(".localhost")
    assert inst["container_id"] in fake_provisioner.containers

    # Stop -> Start -> Terminate (all 202 Accepted)
    stop_res = client.post(f"/instances/{inst_id}/stop", headers=headers)
    assert stop_res.status_code == 202
    assert client.get(f"/instances/{inst_id}", headers=headers).json()["status"] == "stopped"

    start_res = client.post(f"/instances/{inst_id}/start", headers=headers)
    assert start_res.status_code == 202
    assert client.get(f"/instances/{inst_id}", headers=headers).json()["status"] == "running"

    term_res = client.delete(f"/instances/{inst_id}", headers=headers)
    assert term_res.status_code == 202
    assert inst["container_id"] not in fake_provisioner.containers
    assert client.get("/instances", headers=headers).json()["total"] == 0


def test_user_cannot_access_another_users_instance_or_job(client: TestClient) -> None:
    alice_headers = _signup_and_headers(client, "alice@example.com")
    bob_headers = _signup_and_headers(client, "bob@example.com")

    job = client.post(
        "/instances",
        headers=alice_headers,
        json={"name": "alice-vm", "instance_type": "small"},
    ).json()
    inst_id = job["instance_id"]

    assert client.get("/instances", headers=bob_headers).json()["total"] == 0
    assert client.get(f"/instances/{inst_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/jobs/{job['id']}", headers=bob_headers).status_code == 404
    assert client.post(f"/instances/{inst_id}/stop", headers=bob_headers).status_code == 404
    assert client.post(f"/instances/{inst_id}/start", headers=bob_headers).status_code == 404
    assert client.delete(f"/instances/{inst_id}", headers=bob_headers).status_code == 404


def test_admin_can_list_all_instances_when_requested(
    client: TestClient, db_session: Session
) -> None:
    user_headers = _signup_and_headers(client, "tenant@example.com")
    admin_headers = _signup_and_headers(client, "admin@example.com")

    admin_user = db_session.scalar(select(User).where(User.email == "admin@example.com"))
    assert admin_user is not None
    admin_user.role = "admin"
    db_session.commit()

    client.post(
        "/instances",
        headers=user_headers,
        json={"name": "tenant-vm", "instance_type": "small"},
    )

    assert client.get("/instances", headers=admin_headers).json()["total"] == 0
    all_res = client.get("/instances?include_all=true", headers=admin_headers).json()
    assert all_res["total"] == 1
    assert all_res["items"][0]["name"] == "tenant-vm"


def test_invalid_image_rejected_and_provisioning_failure_recorded(
    client: TestClient,
    db_session: Session,
    fake_provisioner: FakeProvisioner,
) -> None:
    headers = _signup_and_headers(client, "err@example.com")

    bad_img = client.post(
        "/instances",
        headers=headers,
        json={"name": "bad-vm", "instance_type": "small", "image": "untrusted/image:latest"},
    )
    assert bad_img.status_code == 422

    fake_provisioner.fail_next_launch = True
    failed_launch = client.post(
        "/instances",
        headers=headers,
        json={"name": "fail-vm", "instance_type": "large"},
    )
    assert failed_launch.status_code == 202
    job = db_session.scalar(select(Job))
    assert job is not None
    assert job.status == "failed"
    assert "Simulated Docker failure" in (job.error_message or "")


def test_instance_quota_enforced_and_reclaimed_on_terminate(
    client: TestClient, db_session: Session
) -> None:
    headers = _signup_and_headers(client, "quota-user@example.com")
    user = db_session.scalar(select(User).where(User.email == "quota-user@example.com"))
    assert user is not None
    quota = db_session.scalar(select(Quota).where(Quota.user_id == user.id))
    assert quota is not None
    quota.max_instances = 2
    db_session.commit()

    first = client.post("/instances", headers=headers, json={"name": "vm-1"})
    second = client.post("/instances", headers=headers, json={"name": "vm-2"})
    assert first.status_code == 202
    assert second.status_code == 202

    third = client.post("/instances", headers=headers, json={"name": "vm-3"})
    assert third.status_code == 403
    assert "Instance quota exceeded" in third.json()["detail"]

    first_inst_id = first.json()["instance_id"]
    assert client.delete(f"/instances/{first_inst_id}", headers=headers).status_code == 202
    retry = client.post("/instances", headers=headers, json={"name": "vm-3"})
    assert retry.status_code == 202


def test_redis_cache_hits_and_invalidates_on_change(
    client: TestClient,
    fake_cache: FakeCache,
) -> None:
    headers = _signup_and_headers(client, "cache-user@example.com")

    # First read misses cache and populates Redis.
    assert client.get("/instances", headers=headers).status_code == 200
    assert fake_cache.hits == 0

    # Second read hits cache.
    assert client.get("/instances", headers=headers).status_code == 200
    assert fake_cache.hits == 1

    # Launching an instance invalidates cache so next read sees the new instance.
    client.post("/instances", headers=headers, json={"name": "cached-vm", "instance_type": "small"})
    listed = client.get("/instances", headers=headers).json()
    assert listed["total"] == 1


def test_rate_limit_blocks_with_429_and_retry_after(
    client: TestClient,
    fake_rate_limiter: FakeRateLimiter,
) -> None:
    headers = _signup_and_headers(client, "rate-user@example.com")
    fake_rate_limiter.override_limit = 2

    assert client.get("/instances", headers=headers).status_code == 200
    assert client.get("/instances", headers=headers).status_code == 200

    blocked = client.get("/instances", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
    assert int(blocked.headers["Retry-After"]) >= 1
