"""Tests for Prometheus /metrics endpoint and compute metering/billing service."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Instance, UsageRecord, User
from app.services.billing import HOURLY_RATES_USD, compute_monthly_billing


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_metrics_endpoint_exposes_http_and_instance_metrics(client: TestClient) -> None:
    headers = _signup_and_headers(client, "metrics@example.com")
    client.post("/instances", headers=headers, json={"name": "m-vm", "instance_type": "small"})
    client.get("/instances", headers=headers)

    res = client.get("/metrics")
    assert res.status_code == 200
    text = res.text
    assert "minicloud_http_requests_total" in text
    assert "minicloud_http_request_duration_seconds_bucket" in text
    assert "minicloud_active_instances" in text
    assert "minicloud_celery_queue_length" in text


def test_monthly_billing_calculates_exact_runtime_and_csv(
    client: TestClient, db_session: Session
) -> None:
    headers = _signup_and_headers(client, "bill@example.com")
    user = db_session.query(User).filter(User.email == "bill@example.com").one()

    inst = Instance(
        user_id=user.id,
        name="billed-vm",
        instance_type="medium",
        image="nginxinc/nginx-unprivileged:alpine",
        status="stopped",
        cpu_limit=1.0,
        memory_limit_mb=512,
    )
    db_session.add(inst)
    db_session.flush()

    # Run for exactly 1.5 hours (5400 seconds) at $0.05/hr -> expected $0.075000
    start = datetime(2026, 12, 5, 10, 0, 0, tzinfo=UTC)
    db_session.add(
        UsageRecord(
            user_id=user.id,
            instance_id=inst.id,
            instance_name=inst.name,
            instance_type="medium",
            started_at=start,
            ended_at=start + timedelta(minutes=30),
        )
    )
    db_session.add(
        UsageRecord(
            user_id=user.id,
            instance_id=inst.id,
            instance_name=inst.name,
            instance_type="medium",
            started_at=start + timedelta(hours=2),
            ended_at=start + timedelta(hours=3),
        )
    )
    db_session.commit()

    report = compute_monthly_billing(
        db_session,
        user.id,
        month="2026-12",
        now=datetime(2026, 12, 10, 0, 0, 0, tzinfo=UTC),
    )
    assert report.total_seconds == 5400.0
    expected_cost = round(1.5 * HOURLY_RATES_USD["medium"], 6)
    assert report.total_cost_usd == expected_cost
    assert report.by_type["medium"] == expected_cost

    # Verify HTTP endpoints /billing/usage and /billing/report?export=csv
    api_usage = client.get("/billing/usage?month=2026-12", headers=headers)
    assert api_usage.status_code == 200
    assert api_usage.json()["total_cost_usd"] == expected_cost

    csv_res = client.get("/billing/report?month=2026-12&export=csv", headers=headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "billed-vm" in csv_res.text
    assert str(expected_cost) in csv_res.text

    bad_month = client.get("/billing/usage?month=bad", headers=headers)
    assert bad_month.status_code == 422
