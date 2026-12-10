"""Tests for 220+ AWS services catalog, Workbench, CloudTrail, IAM Keys, VPC, RDS, Lambda."""

from fastapi.testclient import TestClient


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_aws_220_services_catalog_and_unified_workbench(client: TestClient) -> None:
    headers = _signup_and_headers(client, "workbench@example.com")

    catalog_res = client.get("/aws-services")
    assert catalog_res.status_code == 200
    body = catalog_res.json()
    assert body["total"] >= 200
    assert len(body["categories"]) == 22

    # Filter by search query
    filtered = client.get("/aws-services?q=bedrock")
    assert filtered.status_code == 200
    assert any(s["slug"] == "bedrock" for s in filtered.json()["items"])

    # Create, list, and delete a resource on Unified Workbench (e.g. Amazon Bedrock)
    created = client.post(
        "/aws-services/bedrock/resources",
        headers=headers,
        json={
            "name": "rag-endpoint-01",
            "region_code": "us-east-1",
            "config": {"model": "claude-sonnet", "throughput": "provisioned"},
            "tags": {"env": "prod"},
        },
    )
    assert created.status_code == 201
    res_id = created.json()["id"]
    assert created.json()["tags"]["env"] == "prod"

    listed = client.get("/aws-services/bedrock/resources", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    assert (
        client.delete(f"/aws-services/bedrock/resources/{res_id}", headers=headers).status_code
        == 204
    )


def test_iam_access_keys_authenticate_via_api_key_header(client: TestClient) -> None:
    headers = _signup_and_headers(client, "apikey@example.com")
    key_res = client.post("/auth/keys", headers=headers, json={"description": "CI pipeline key"})
    assert key_res.status_code == 201
    ak = key_res.json()["access_key_id"]
    sk = key_res.json()["secret_access_key"]
    key_uuid = key_res.json()["id"]
    assert ak.startswith("MCIA")

    # Authenticate using X-API-Key: <access_key_id>:<secret>
    me_res = client.get("/auth/me", headers={"X-API-Key": f"{ak}:{sk}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "apikey@example.com"

    # Revoke key and verify rejection
    assert client.delete(f"/auth/keys/{key_uuid}", headers=headers).status_code == 204
    assert client.get("/auth/me", headers={"X-API-Key": f"{ak}:{sk}"}).status_code == 401


def test_ec2_reboot_logs_snapshots_and_s3_presign_backups(client: TestClient) -> None:
    headers = _signup_and_headers(client, "ops@example.com")

    job = client.post(
        "/instances",
        headers=headers,
        json={"name": "ops-vm", "instance_type": "small"},
    ).json()
    inst_id = job["instance_id"]

    logs_res = client.get(f"/instances/{inst_id}/logs", headers=headers)
    assert logs_res.status_code == 200
    assert "healthy" in logs_res.json()["logs"]

    reboot_res = client.post(f"/instances/{inst_id}/reboot", headers=headers)
    assert reboot_res.status_code == 202
    assert reboot_res.json()["action"] == "reboot"

    snap_res = client.post(
        f"/instances/{inst_id}/snapshots",
        headers=headers,
        json={"name": "pre-upgrade-snap"},
    )
    assert snap_res.status_code == 202
    assert snap_res.json()["status"] == "available"
    assert snap_res.json()["size_mb"] == 42

    snaps = client.get("/instances/snapshots", headers=headers)
    assert snaps.status_code == 200
    assert len(snaps.json()) == 1

    # S3 presign & backup
    up = client.post(
        "/storage/objects",
        headers=headers,
        files={"file": ("config.json", b'{"ok":true}', "application/json")},
    )
    assert up.status_code == 201

    presign = client.get("/storage/presign?key=config.json", headers=headers)
    assert presign.status_code == 200
    assert "X-Amz-Expires=3600" in presign.json()["url"]

    backup = client.post("/storage/backups", headers=headers, json={"name": "nightly-backup"})
    assert backup.status_code == 201
    assert backup.json()["object_count"] == 1
    assert len(client.get("/storage/backups", headers=headers).json()) == 1


def test_vpc_rds_lambda_cloudtrail_and_cloudwatch_alarms(client: TestClient) -> None:
    headers = _signup_and_headers(client, "cloud@example.com")

    # RDS create + VPC overview
    rds = client.post(
        "/rds/databases",
        headers=headers,
        json={"name": "orders-db", "engine": "postgres", "instance_type": "small"},
    )
    assert rds.status_code == 202
    rds_id = rds.json()["id"]
    assert rds.json()["status"] == "available"
    assert rds.json()["port"] == 5432

    vpc = client.get("/vpc/networks", headers=headers)
    assert vpc.status_code == 200
    assert any(r["name"] == "orders-db" for r in vpc.json()["attached_resources"])

    # Lambda create + invoke
    fn = client.post(
        "/lambda/functions",
        headers=headers,
        json={
            "name": "hello-fn",
            "runtime": "python3.12",
            "code": "def handler(event):\n    return {'hello': event.get('name', 'world')}\n",
        },
    )
    assert fn.status_code == 201
    fn_id = fn.json()["id"]

    inv = client.post(
        f"/lambda/functions/{fn_id}/invoke",
        headers=headers,
        json={"payload": {"name": "AWS"}},
    )
    assert inv.status_code == 200
    assert inv.json()["status"] == "succeeded"
    assert "AWS" in inv.json()["output"]
    assert len(client.get(f"/lambda/functions/{fn_id}/invocations", headers=headers).json()) == 1

    # CloudWatch alarm evaluation
    alarm = client.post(
        "/cloudwatch/alarms",
        headers=headers,
        json={
            "name": "rds-running-alarm",
            "metric_name": "rds_databases",
            "comparison": "gte",
            "threshold": 1.0,
        },
    )
    assert alarm.status_code == 201
    assert alarm.json()["state"] == "ALARM"

    # CloudTrail audit trail recorded mutations
    events = client.get("/cloudtrail/events", headers=headers)
    assert events.status_code == 200
    event_names = [e["event_name"] for e in events.json()]
    assert "CreateDBInstance" in event_names
    assert "CreateFunction" in event_names
    assert "Invoke" in event_names

    # Cleanup RDS + Alarm + Lambda
    assert client.delete(f"/rds/databases/{rds_id}", headers=headers).status_code == 202
    assert (
        client.delete(f"/cloudwatch/alarms/{alarm.json()['id']}", headers=headers).status_code
        == 204
    )
    assert client.delete(f"/lambda/functions/{fn_id}", headers=headers).status_code == 204
