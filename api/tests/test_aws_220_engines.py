"""Integration tests for all 220 AWS service blueprints and 15+ execution engines."""

from fastapi.testclient import TestClient


def _signup_and_headers(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/signup", json={"email": email, "password": "strong-password-123"})
    login = client.post("/auth/login", json={"email": email, "password": "strong-password-123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_all_220_blueprints_and_actions(client: TestClient) -> None:
    headers = _signup_and_headers(client, "blueprints@example.com")

    catalog_res = client.get("/aws-services")
    assert catalog_res.status_code == 200
    items = catalog_res.json()["items"]
    assert len(items) == 220
    # Every single cataloged service must carry a non-empty DB blueprint schema
    for svc in items:
        bp = svc["blueprint"]
        assert bp["arn_pattern"].startswith("arn:aws:")
        assert len(bp["fields"]) >= 3
        assert len(bp["actions"]) >= 2
        assert len(bp["tabs"]) >= 3

    # Test creating resource and triggering blueprint action on a non-deep service (athena)
    create_res = client.post(
        "/aws-services/athena/resources",
        headers=headers,
        json={
            "name": "analytics-wg",
            "region_code": "us-east-1",
            "config": {"worker_type": "G.2X"},
        },
    )
    assert create_res.status_code == 201
    res_data = create_res.json()
    assert res_data["arn"].startswith("arn:aws:athena:us-east-1:")

    action_res = client.post(
        f"/aws-services/athena/resources/{res_data['id']}/action",
        headers=headers,
        json={"action_id": "pause"},
    )
    assert action_res.status_code == 200
    assert action_res.json()["status"] == "paused"


def test_dynamodb_sqs_sns_stepfunctions_eventbridge_bedrock(client: TestClient) -> None:
    headers = _signup_and_headers(client, "app-engines@example.com")

    # DynamoDB create + put + query + delete
    tbl = client.post(
        "/dynamodb/tables",
        headers=headers,
        json={"name": "orders", "partition_key": "orderId", "sort_key": "sk"},
    )
    assert tbl.status_code == 201
    tid = tbl.json()["id"]
    put_res = client.post(
        f"/dynamodb/tables/{tid}/items",
        headers=headers,
        json={"item": {"orderId": "ord-1", "sk": "v1", "total": 42}},
    )
    assert put_res.status_code == 201
    scan_res = client.get(f"/dynamodb/tables/{tid}/items?pk=ord-1", headers=headers)
    assert len(scan_res.json()) == 1

    # SQS queue + SNS topic -> SQS subscription fan-out
    q = client.post("/sqs/queues", headers=headers, json={"name": "events-q"})
    assert q.status_code == 201
    qid = q.json()["id"]
    top = client.post("/sns/topics", headers=headers, json={"name": "order-alerts"})
    assert top.status_code == 201
    tid_sns = top.json()["id"]
    sub = client.post(
        f"/sns/topics/{tid_sns}/subscriptions",
        headers=headers,
        json={"protocol": "sqs", "endpoint": "events-q"},
    )
    assert sub.status_code == 201
    pub = client.post(
        f"/sns/topics/{tid_sns}/publish",
        headers=headers,
        json={"subject": "New Order", "message": "ord-1 created"},
    )
    assert pub.status_code == 200
    assert pub.json()["deliveries"][0]["status"] == "queued"
    recv = client.post(f"/sqs/queues/{qid}/receive?delete_on_read=true", headers=headers)
    assert len(recv.json()) == 1

    # Step Functions state machine execution
    sm = client.post(
        "/step-functions/machines",
        headers=headers,
        json={
            "name": "order-flow",
            "definition": {
                "StartAt": "Prepare",
                "States": {
                    "Prepare": {"Type": "Pass", "Result": {"ready": True}, "Next": "Check"},
                    "Check": {
                        "Type": "Choice",
                        "Choices": [{"Variable": "$.ready", "BooleanEquals": True, "Next": "Done"}],
                        "Default": "Done",
                    },
                    "Done": {"Type": "Succeed"},
                },
            },
        },
    )
    assert sm.status_code == 201
    ex = client.post(
        f"/step-functions/machines/{sm.json()['id']}/executions",
        headers=headers,
        json={"name": "run-1", "input": {"orderId": "ord-1"}},
    )
    assert ex.status_code == 201
    assert ex.json()["status"] == "SUCCEEDED"
    assert len(ex.json()["trace"]) == 3

    # EventBridge rule matching -> SQS target
    rule = client.post(
        "/eventbridge/rules",
        headers=headers,
        json={
            "name": "capture-orders",
            "event_pattern": {"source": ["custom.orders"]},
            "target_type": "sqs",
            "target_id": "events-q",
        },
    )
    assert rule.status_code == 201
    put_evt = client.post(
        "/eventbridge/events",
        headers=headers,
        json={"source": "custom.orders", "detail_type": "OrderPlaced", "detail": {"id": 99}},
    )
    assert put_evt.status_code == 200
    assert "capture-orders" in put_evt.json()["matched_rules"]

    # Bedrock invocation
    bed = client.post(
        "/bedrock/invoke",
        headers=headers,
        json={"model_id": "anthropic.claude-3-5-sonnet", "prompt": "Design an HA VPC"},
    )
    assert bed.status_code == 201
    assert bed.json()["output_tokens"] > 0


def test_kms_secrets_apigw_route53_cloudfront_ecs_cfn_ssm(client: TestClient) -> None:
    headers = _signup_and_headers(client, "infra-engines@example.com")

    # KMS Key + Encrypt / Decrypt
    kms = client.post("/kms/keys", headers=headers, json={"alias": "alias/prod-cmk"})
    assert kms.status_code == 201
    kid = kms.json()["id"]
    enc = client.post(f"/kms/keys/{kid}/encrypt", headers=headers, json={"plaintext": "top-secret"})
    dec = client.post(
        f"/kms/keys/{kid}/decrypt",
        headers=headers,
        json={"ciphertext": enc.json()["ciphertext"]},
    )
    assert dec.json()["plaintext"] == "top-secret"

    # Secrets Manager create + reveal + rotate
    sec = client.post(
        "/secrets",
        headers=headers,
        json={"name": "prod/db/pass", "secret_value": "init-pass", "kms_key_id": kid},
    )
    assert sec.status_code == 201
    sid = sec.json()["id"]
    val = client.get(f"/secrets/{sid}/value", headers=headers)
    assert val.json()["secret_value"] == "init-pass"
    rot = client.post(f"/secrets/{sid}/rotate", headers=headers, json={})
    assert rot.json()["rotation_count"] == 1

    # API Gateway + live proxy invoke
    gw = client.post(
        "/apigw/apis", headers=headers, json={"name": "public-api", "stage_name": "prod"}
    )
    assert gw.status_code == 201
    gid = gw.json()["id"]
    rt = client.post(
        f"/apigw/apis/{gid}/routes",
        headers=headers,
        json={"method": "GET", "path": "/hello", "response_template": {"hello": "apigw"}},
    )
    assert rt.status_code == 201
    inv_gw = client.get(f"/apigw/invoke/{gid}/prod/hello")
    assert inv_gw.status_code == 200
    assert inv_gw.json()["hello"] == "apigw"

    # Route 53 + CloudFront
    zone = client.post("/route53/zones", headers=headers, json={"domain_name": "example.internal"})
    assert zone.status_code == 201
    rec = client.post(
        f"/route53/zones/{zone.json()['id']}/records",
        headers=headers,
        json={"record_name": "api.example.internal", "record_type": "A", "values": ["10.0.1.5"]},
    )
    assert rec.status_code == 201
    cf = client.post(
        "/cloudfront/distributions",
        headers=headers,
        json={"origin_domain": "bucket.minicloud.local", "origin_type": "s3"},
    )
    assert cf.status_code == 201
    inval = client.post(f"/cloudfront/distributions/{cf.json()['id']}/invalidate", headers=headers)
    assert inval.json()["invalidation_count"] == 1

    # ECS Service + ECR + SSM Run Command on EC2
    ecs = client.post(
        "/containers/services",
        headers=headers,
        json={
            "orchestrator": "EKS",
            "cluster_name": "prod-eks",
            "service_name": "web-api",
            "image_uri": "nginxinc/nginx-unprivileged:alpine",
            "desired_count": 2,
        },
    )
    assert ecs.status_code == 202
    assert ecs.json()["running_count"] == 2

    ecr = client.get("/containers/ecr/images", headers=headers)
    assert ecr.status_code == 200
    assert len(ecr.json()) >= 1

    inst = client.post(
        "/instances",
        headers=headers,
        json={
            "name": "ssm-target",
            "instance_type": "small",
            "image": "nginxinc/nginx-unprivileged:alpine",
        },
    )
    assert inst.status_code == 202
    cmd = client.post(
        "/ssm/commands",
        headers=headers,
        json={"instance_id": inst.json()["instance_id"], "command": "uname -a"},
    )
    assert cmd.status_code == 201
    assert cmd.json()["status"] == "Success"

    # SSM SecureString Parameter
    ssm_p = client.post(
        "/ssm/parameters",
        headers=headers,
        json={"name": "/app/token", "param_type": "SecureString", "value": "xyz"},
    )
    assert ssm_p.status_code == 201
    ssm_list = client.get("/ssm/parameters?decrypt=true", headers=headers)
    assert ssm_list.json()[0]["value"] == "xyz"

    # CloudFormation Stack Deploy -> Verify Table Created -> Delete Stack
    cfn = client.post(
        "/cloudformation/stacks",
        headers=headers,
        json={
            "stack_name": "app-stack",
            "template": {
                "Resources": {
                    "UsersTable": {
                        "Type": "AWS::DynamoDB::Table",
                        "Properties": {"TableName": "cfn-users"},
                    }
                }
            },
        },
    )
    assert cfn.status_code == 201
    assert cfn.json()["status"] == "CREATE_COMPLETE"
    tables_after = client.get("/dynamodb/tables", headers=headers).json()
    assert any(t["name"] == "cfn-users" for t in tables_after)
    del_cfn = client.delete(f"/cloudformation/stacks/{cfn.json()['id']}", headers=headers)
    assert del_cfn.status_code == 204
