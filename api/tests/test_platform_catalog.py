"""Tests for dynamic service catalog, admin catalog CRUD, telemetry, and IAM directory."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_public_catalog_returns_dynamic_defaults_regions_types_and_images(
    client: TestClient,
) -> None:
    res = client.get("/catalog")
    assert res.status_code == 200
    body = res.json()

    assert body["defaults"]["app_name"] == "Mini Cloud"
    assert body["defaults"]["currency"] == "USD"
    assert body["defaults"]["default_max_instances"] == 5
    assert body["defaults"]["grafana_url"]
    assert body["defaults"]["prometheus_url"]

    assert len(body["regions"]) >= 1
    assert body["regions"][0]["code"] == "us-east-1"

    type_names = [t["name"] for t in body["instance_types"]]
    assert set(["small", "medium", "large"]).issubset(type_names)

    image_uris = [img["image_uri"] for img in body["images"]]
    assert "nginxinc/nginx-unprivileged:alpine" in image_uris
    assert "alpine:latest" in image_uris


def test_admin_can_create_dynamic_instance_type_image_and_launch_with_it(
    client: TestClient, db_session: Session
) -> None:
    user_headers = _signup_and_headers(client, "catalog-user@example.com")
    admin_headers = _signup_and_headers(client, "catalog-admin@example.com")

    admin_user = db_session.scalar(select(User).where(User.email == "catalog-admin@example.com"))
    assert admin_user is not None
    admin_user.role = "admin"
    db_session.commit()

    # Non-admin users cannot mutate the service catalog or list all IAM users.
    forbidden = client.post(
        "/catalog/instance-types",
        headers=user_headers,
        json={
            "name": "xlarge",
            "display_name": "mc.xlarge",
            "cpu_limit": 4.0,
            "memory_limit_mb": 2048,
            "hourly_rate_usd": 0.25,
            "description": "High memory tier",
        },
    )
    assert forbidden.status_code == 403
    assert client.get("/auth/users", headers=user_headers).status_code == 403

    # Admin adds a custom instance type and custom AMI.
    created_type = client.post(
        "/catalog/instance-types",
        headers=admin_headers,
        json={
            "name": "xlarge",
            "display_name": "mc.xlarge",
            "cpu_limit": 4.0,
            "memory_limit_mb": 2048,
            "hourly_rate_usd": 0.25,
            "description": "High memory tier",
        },
    )
    assert created_type.status_code == 201

    created_img = client.post(
        "/catalog/images",
        headers=admin_headers,
        json={
            "image_uri": "busybox:latest",
            "display_name": "BusyBox Minimal",
            "description": "Tiny POSIX sandbox",
            "default_command": "sleep infinity",
            "is_default": False,
        },
    )
    assert created_img.status_code == 201

    # Regular user can immediately launch using the newly registered type & image.
    launch = client.post(
        "/instances",
        headers=user_headers,
        json={"name": "dynamic-vm", "instance_type": "xlarge", "image": "busybox:latest"},
    )
    assert launch.status_code == 202
    inst_id = launch.json()["instance_id"]
    inst = client.get(f"/instances/{inst_id}", headers=user_headers).json()
    assert inst["cpu_limit"] == 4.0
    assert inst["memory_limit_mb"] == 2048
    assert inst["image"] == "busybox:latest"
    assert inst["region_code"] == "us-east-1"

    # Billing reflects the dynamic $0.25/hr rate automatically.
    billing = client.get("/billing/usage", headers=user_headers)
    assert billing.status_code == 200
    assert billing.json()["hourly_rates"]["xlarge"] == 0.25

    # Admin IAM directory & telemetry summary endpoints succeed.
    iam_users = client.get("/auth/users", headers=admin_headers)
    assert iam_users.status_code == 200
    assert len(iam_users.json()) == 2

    telemetry = client.get("/platform/telemetry", headers=user_headers)
    assert telemetry.status_code == 200
    assert telemetry.json()["active_instances_total"] >= 1
