"""Tests for compute instance lifecycle, limits, jobs, and multi-tenant isolation."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, Quota, User
from tests.conftest import FakeProvisioner


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_healthz_and_dashboard_served(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    dash = client.get("/")
    assert dash.status_code == 200
    assert "Mini Cloud Console" in dash.text


def test_instance_lifecycle_and_resource_limits(
    client: TestClient,
    db_session: Session,
    fake_provisioner: FakeProvisioner,
) -> None:
    headers = _signup_and_headers(client, "owner@example.com")

    launch_res = client.post(
        "/instances",
        headers=headers,
        json={
            "name": "web-01",
            "instance_type": "medium",
            "image": "nginxinc/nginx-unprivileged:alpine",
        },
    )
    assert launch_res.status_code == 201
    inst = launch_res.json()
    assert inst["name"] == "web-01"
    assert inst["status"] == "running"
    assert inst["cpu_limit"] == 1.0
    assert inst["memory_limit_mb"] == 512
    assert inst["network_name"].startswith("minicloud-net-")
    assert inst["url"].endswith(".localhost")
    assert inst["container_id"] in fake_provisioner.containers
    assert fake_provisioner.containers[inst["container_id"]]["cpu_limit"] == 1.0
    assert fake_provisioner.containers[inst["container_id"]]["memory_limit_mb"] == 512

    # Verify Job audit record created
    jobs = list(db_session.scalars(select(Job)).all())
    assert len(jobs) == 1
    assert jobs[0].action == "launch"
    assert jobs[0].status == "succeeded"

    # Stop -> Start -> Terminate
    stop_res = client.post(f"/instances/{inst['id']}/stop", headers=headers)
    assert stop_res.status_code == 200
    assert stop_res.json()["status"] == "stopped"

    start_res = client.post(f"/instances/{inst['id']}/start", headers=headers)
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "running"

    term_res = client.delete(f"/instances/{inst['id']}", headers=headers)
    assert term_res.status_code == 204
    assert inst["container_id"] not in fake_provisioner.containers

    # Terminated instances are removed from active listings
    list_res = client.get("/instances", headers=headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 0


def test_user_cannot_access_another_users_instance(client: TestClient) -> None:
    alice_headers = _signup_and_headers(client, "alice@example.com")
    bob_headers = _signup_and_headers(client, "bob@example.com")

    created = client.post(
        "/instances",
        headers=alice_headers,
        json={"name": "alice-vm", "instance_type": "small"},
    ).json()
    inst_id = created["id"]

    # Bob cannot see Alice's instance in list or by ID or mutate it
    bob_list = client.get("/instances", headers=bob_headers).json()
    assert bob_list["total"] == 0
    assert client.get(f"/instances/{inst_id}", headers=bob_headers).status_code == 404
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
    assert failed_launch.status_code == 502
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
    assert first.status_code == 201
    assert second.status_code == 201

    third = client.post("/instances", headers=headers, json={"name": "vm-3"})
    assert third.status_code == 403
    assert "Instance quota exceeded" in third.json()["detail"]

    # Terminating one instance frees quota capacity.
    assert client.delete(f"/instances/{first.json()['id']}", headers=headers).status_code == 204
    retry = client.post("/instances", headers=headers, json={"name": "vm-3"})
    assert retry.status_code == 201
