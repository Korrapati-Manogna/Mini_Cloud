"""Rich per-service AWS blueprints stored in PostgreSQL (`aws_services.blueprint_json`).

Provides every one of the 220 cataloged AWS services with:
- Standard AWS ARN formatting (`arn:aws:<svc>:<region>:<account>:<resource_type>/<name>`)
- Service-specific console tabs, typed configuration fields, executable actions,
  CloudWatch metrics namespace, AWS CLI examples, and Terraform/CloudFormation types.
"""

from typing import Any

# Services routed to dedicated live multi-engine consoles
DEEP_CONSOLE_ROUTES: dict[str, tuple[str, str]] = {
    "ec2": ("#/ec2", "docker-compute"),
    "lambda": ("#/lambda", "serverless-function"),
    "s3": ("#/s3", "object-storage"),
    "rds": ("#/rds", "managed-database"),
    "elasticache": ("#/rds", "managed-cache"),
    "vpc": ("#/vpc", "tenant-vpc"),
    "iam": ("#/iam", "iam-identity"),
    "cloudwatch": ("#/cloudwatch", "telemetry-alarms"),
    "cloudtrail": ("#/cloudtrail", "audit-log"),
    "billing": ("#/billing", "cost-billing"),
    "budgets": ("#/billing", "cost-billing"),
    "cost-explorer": ("#/billing", "cost-billing"),
    "dynamodb": ("#/dynamodb", "nosql-dynamodb"),
    "sqs": ("#/sqs", "queue-sqs"),
    "sns": ("#/sns", "pubsub-sns"),
    "step-functions": ("#/step-functions", "workflow-asl"),
    "eventbridge": ("#/eventbridge", "event-bus"),
    "kms": ("#/kms", "crypto-kms"),
    "secrets-manager": ("#/secrets-manager", "vault-secrets"),
    "api-gateway": ("#/api-gateway", "apigw-proxy"),
    "route53": ("#/route53", "dns-route53"),
    "cloudfront": ("#/cloudfront", "cdn-cloudfront"),
    "ecs": ("#/containers", "container-cluster"),
    "eks": ("#/containers", "container-cluster"),
    "fargate": ("#/containers", "container-cluster"),
    "ecr": ("#/containers", "container-registry"),
    "cloudformation": ("#/cloudformation", "iac-stack"),
    "systems-manager": ("#/ssm", "ssm-ops"),
    "bedrock": ("#/bedrock", "genai-playground"),
}

GLOBAL_SERVICES: set[str] = {
    "iam",
    "route53",
    "cloudfront",
    "s3",
    "waf",
    "shield",
    "organizations",
    "billing",
    "budgets",
    "cost-explorer",
    "global-accelerator",
    "support",
    "trusted-advisor",
}


def build_arn(
    service: str,
    region: str,
    account_id: str,
    resource_type: str,
    resource_name: str,
    *,
    global_service: bool = False,
) -> str:
    """Format an authentic AWS ARN (`arn:aws:<svc>:<region>:<acct>:<type>/<name>`)."""
    clean_acct = account_id.replace("-", "")[:12].ljust(12, "0")
    arn_region = "" if global_service else region
    clean_svc = service.replace("-", "")
    if resource_type:
        return f"arn:aws:{clean_svc}:{arn_region}:{clean_acct}:{resource_type}/{resource_name}"
    return f"arn:aws:{clean_svc}:{arn_region}:{clean_acct}:{resource_name}"


def _field(
    name: str,
    label: str,
    field_type: str,
    default_value: Any,
    *,
    options: list[str] | None = None,
    helper: str = "",
    required: bool = True,
) -> dict[str, Any]:
    return {
        "name": name,
        "label": label,
        "type": field_type,
        "default_value": default_value,
        "options": options or [],
        "helper": helper,
        "required": required,
    }


def _category_template(category: str, slug: str, short_name: str) -> dict[str, Any]:
    """Generate authentic AWS fields, tabs, and actions per service & category."""
    cat = category.lower()
    if "compute" in cat or "container" in cat:
        return {
            "resource_type": "workload",
            "resource_label": f"{short_name} Workload",
            "extra_tabs": [
                {"id": "capacity", "label": "Capacity & Scaling", "kind": "config-summary"},
                {"id": "networking", "label": "VPC & Subnets", "kind": "config-summary"},
            ],
            "fields": [
                _field(
                    "capacity_provider",
                    "Capacity Provider",
                    "select",
                    "FARGATE",
                    options=["FARGATE", "EC2_ON_DEMAND", "EC2_SPOT"],
                ),
                _field("desired_count", "Desired Tasks / Replicas", "number", 2),
                _field(
                    "cpu_units",
                    "vCPU Allocation",
                    "select",
                    "1 vCPU",
                    options=["0.5 vCPU", "1 vCPU", "2 vCPU", "4 vCPU"],
                ),
                _field("auto_scaling", "Enable Target Tracking Auto Scaling", "boolean", True),
            ],
            "actions": [
                {
                    "id": "deploy",
                    "label": "Deploy Rollout",
                    "target_status": "active",
                    "event_name": "DeployWorkload",
                },
                {
                    "id": "scale_up",
                    "label": "Scale Replicas +1",
                    "target_status": "scaling",
                    "event_name": "UpdateDesiredCount",
                },
                {
                    "id": "drain",
                    "label": "Drain & Pause",
                    "target_status": "paused",
                    "event_name": "DrainTasks",
                },
            ],
            "metrics": ["CPUUtilization", "MemoryUtilization", "ActiveTaskCount"],
        }

    if "database" in cat or "storage" in cat:
        return {
            "resource_type": "store",
            "resource_label": f"{short_name} Store",
            "extra_tabs": [
                {"id": "backup", "label": "Backups & Encryption", "kind": "config-summary"},
                {"id": "access", "label": "Storage Policy", "kind": "config-summary"},
            ],
            "fields": [
                _field(
                    "storage_class",
                    "Performance Tier",
                    "select",
                    "STANDARD",
                    options=["STANDARD", "PROVISIONED_IOPS", "INFREQUENT_ACCESS", "ARCHIVE"],
                ),
                _field("allocated_gb", "Allocated Capacity (GiB)", "number", 50),
                _field(
                    "encryption_mode",
                    "Encryption at Rest",
                    "select",
                    "aws:kms",
                    options=["aws:kms", "AES256", "CustomerManagedKey"],
                ),
                _field("point_in_time_recovery", "Point-in-Time Recovery (PITR)", "boolean", True),
            ],
            "actions": [
                {
                    "id": "snapshot",
                    "label": "Create Snapshot",
                    "target_status": "active",
                    "event_name": "CreateSnapshot",
                },
                {
                    "id": "verify",
                    "label": "Verify Encryption",
                    "target_status": "active",
                    "event_name": "DescribeEncryption",
                },
                {
                    "id": "quiesce",
                    "label": "Enable Read-Only Mode",
                    "target_status": "maintenance",
                    "event_name": "ModifyStorageMode",
                },
            ],
            "metrics": ["ReadIOPS", "WriteIOPS", "StorageBytesUsed"],
        }

    if "analytics" in cat:
        return {
            "resource_type": "pipeline",
            "resource_label": f"{short_name} Pipeline / Cluster",
            "extra_tabs": [
                {"id": "catalog", "label": "Data Catalog & Schema", "kind": "config-summary"},
                {"id": "queries", "label": "Query & Job History", "kind": "config-summary"},
            ],
            "fields": [
                _field(
                    "engine_version",
                    "Engine Version",
                    "select",
                    "Latest Managed",
                    options=["Latest Managed", "Spark 3.5 / Iceberg", "Trino v3", "Streaming v2"],
                ),
                _field(
                    "worker_type", "Worker Type", "select", "G.1X", options=["G.1X", "G.2X", "G.4X"]
                ),
                _field("number_of_workers", "Worker Nodes", "number", 4),
                _field("retention_hours", "Data Retention (Hours)", "number", 24),
            ],
            "actions": [
                {
                    "id": "run_job",
                    "label": "Run ETL / Query Job",
                    "target_status": "active",
                    "event_name": "StartJobRun",
                },
                {
                    "id": "refresh_catalog",
                    "label": "Sync Glue Catalog",
                    "target_status": "active",
                    "event_name": "UpdateDataCatalog",
                },
                {
                    "id": "pause",
                    "label": "Pause Cluster",
                    "target_status": "paused",
                    "event_name": "PauseCluster",
                },
            ],
            "metrics": ["RecordsProcessed", "QueryExecutionMs", "IncomingBytes"],
        }

    if "machine learning" in cat or "genai" in cat:
        return {
            "resource_type": "endpoint",
            "resource_label": f"{short_name} Model / Endpoint",
            "extra_tabs": [
                {"id": "models", "label": "Models & Guardrails", "kind": "config-summary"},
                {"id": "inference", "label": "Inference Telemetry", "kind": "config-summary"},
            ],
            "fields": [
                _field(
                    "model_family",
                    "Model / Framework",
                    "select",
                    "Foundation / Transformer",
                    options=[
                        "Foundation / Transformer",
                        "PyTorch 2.4",
                        "TensorFlow 2.16",
                        "XGBoost",
                    ],
                ),
                _field(
                    "accelerator",
                    "Accelerator Profile",
                    "select",
                    "ml.g5.xlarge",
                    options=[
                        "ml.t3.medium",
                        "ml.g5.xlarge",
                        "ml.p4d.24xlarge",
                        "ServerlessInference",
                    ],
                ),
                _field("max_concurrency", "Max Concurrency", "number", 10),
                _field("guardrail_pii_filter", "Enable PII & Content Guardrail", "boolean", True),
            ],
            "actions": [
                {
                    "id": "deploy",
                    "label": "Deploy Endpoint",
                    "target_status": "active",
                    "event_name": "CreateEndpoint",
                },
                {
                    "id": "invoke",
                    "label": "Run Sample Inference",
                    "target_status": "active",
                    "event_name": "InvokeEndpoint",
                },
                {
                    "id": "stop",
                    "label": "Stop Notebook / Endpoint",
                    "target_status": "stopped",
                    "event_name": "StopEndpoint",
                },
            ],
            "metrics": ["Invocations", "ModelLatencyMs", "TokenThroughput"],
        }

    if "security" in cat or "identity" in cat or "compliance" in cat:
        return {
            "resource_type": "policy",
            "resource_label": f"{short_name} Security Resource",
            "extra_tabs": [
                {"id": "findings", "label": "Security Findings & Rules", "kind": "config-summary"},
                {"id": "compliance", "label": "Compliance Standards", "kind": "config-summary"},
            ],
            "fields": [
                _field(
                    "scope",
                    "Enforcement Scope",
                    "select",
                    "REGIONAL",
                    options=["REGIONAL", "ACCOUNT", "ORGANIZATION"],
                ),
                _field(
                    "severity_threshold",
                    "Minimum Alert Severity",
                    "select",
                    "MEDIUM",
                    options=["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                ),
                _field("auto_remediate", "Automated Remediation", "boolean", False),
                _field(
                    "compliance_pack",
                    "Compliance Benchmark",
                    "select",
                    "CIS-AWS-3.0",
                    options=["CIS-AWS-3.0", "SOC2", "PCI-DSS", "HIPAA"],
                ),
            ],
            "actions": [
                {
                    "id": "scan",
                    "label": "Run Security Scan",
                    "target_status": "active",
                    "event_name": "StartAssessmentScan",
                },
                {
                    "id": "rotate",
                    "label": "Rotate Credentials / Policy",
                    "target_status": "active",
                    "event_name": "RotateCredential",
                },
                {
                    "id": "suppress",
                    "label": "Acknowledge Findings",
                    "target_status": "verified",
                    "event_name": "UpdateFindings",
                },
            ],
            "metrics": ["FindingsCritical", "ComplianceScorePct", "BlockedRequests"],
        }

    if "networking" in cat:
        return {
            "resource_type": "endpoint",
            "resource_label": f"{short_name} Network Resource",
            "extra_tabs": [
                {"id": "routes", "label": "Routes & Listeners", "kind": "config-summary"},
                {"id": "flowlogs", "label": "Traffic & Flow Logs", "kind": "config-summary"},
            ],
            "fields": [
                _field("cidr_block", "CIDR / Target Prefix", "text", "10.0.0.0/16"),
                _field("health_check_path", "Health Check Path", "text", "/healthz"),
                _field(
                    "tls_policy",
                    "TLS Security Policy",
                    "select",
                    "TLSv1.3",
                    options=["TLSv1.2", "TLSv1.3"],
                ),
                _field("cross_zone", "Cross-Zone Load Balancing", "boolean", True),
            ],
            "actions": [
                {
                    "id": "activate",
                    "label": "Verify Health Checks",
                    "target_status": "active",
                    "event_name": "DescribeTargetHealth",
                },
                {
                    "id": "flush",
                    "label": "Reset Connections",
                    "target_status": "active",
                    "event_name": "ResetNetworkState",
                },
                {
                    "id": "disable",
                    "label": "Drain Traffic",
                    "target_status": "draining",
                    "event_name": "DeregisterTargets",
                },
            ],
            "metrics": ["ActiveConnections", "HealthyHostCount", "BytesProcessed"],
        }

    if "developer" in cat or "front-end" in cat or "application integration" in cat:
        return {
            "resource_type": "pipeline",
            "resource_label": f"{short_name} Resource",
            "extra_tabs": [
                {"id": "stages", "label": "Stages & Integrations", "kind": "config-summary"},
                {"id": "webhooks", "label": "Triggers & Webhooks", "kind": "config-summary"},
            ],
            "fields": [
                _field("source_branch", "Source Branch", "text", "main"),
                _field(
                    "compute_environment",
                    "Build / Execution Environment",
                    "select",
                    "aws/codebuild/standard:7.0",
                    options=["aws/codebuild/standard:7.0", "node:22-alpine", "python:3.12-alpine"],
                ),
                _field("timeout_minutes", "Execution Timeout (Min)", "number", 15),
                _field("enable_webhooks", "Trigger on Git Push", "boolean", True),
            ],
            "actions": [
                {
                    "id": "trigger",
                    "label": "Trigger Build / Sync",
                    "target_status": "active",
                    "event_name": "StartExecution",
                },
                {
                    "id": "promote",
                    "label": "Promote Stage",
                    "target_status": "deployed",
                    "event_name": "PromoteRelease",
                },
                {
                    "id": "disable",
                    "label": "Disable Triggers",
                    "target_status": "paused",
                    "event_name": "DisableStageTransition",
                },
            ],
            "metrics": ["SucceededRuns", "FailedRuns", "AverageDurationSec"],
        }

    if "financial" in cat or "management" in cat or "customer" in cat:
        return {
            "resource_type": "policy",
            "resource_label": f"{short_name} Governance Rule",
            "extra_tabs": [
                {
                    "id": "thresholds",
                    "label": "Thresholds & Notifications",
                    "kind": "config-summary",
                },
            ],
            "fields": [
                _field("evaluation_window_min", "Evaluation Window (Min)", "number", 60),
                _field("budget_or_limit_usd", "Threshold / Limit", "number", 100),
                _field(
                    "notify_channel",
                    "Notification Target",
                    "select",
                    "SNS + Email",
                    options=["SNS + Email", "EventBridge", "CloudWatch"],
                ),
                _field("enforce_guardrail", "Enforce Automated Guardrail", "boolean", True),
            ],
            "actions": [
                {
                    "id": "evaluate",
                    "label": "Evaluate Compliance / Spend",
                    "target_status": "active",
                    "event_name": "EvaluateRule",
                },
                {
                    "id": "pause",
                    "label": "Mute Alerts",
                    "target_status": "muted",
                    "event_name": "SilenceRule",
                },
            ],
            "metrics": ["EvaluationsCount", "EstimatedSpendUSD", "NonCompliantResources"],
        }

    # IoT, Media, Business, End-User, Migration, Blockchain, Quantum, Robotics, Gaming
    return {
        "resource_type": slug.replace("-", ""),
        "resource_label": f"{short_name} Configuration",
        "extra_tabs": [
            {"id": "endpoints", "label": "Endpoints & Channels", "kind": "config-summary"},
        ],
        "fields": [
            _field(
                "service_tier",
                "Service Tier",
                "select",
                "PRODUCTION",
                options=["DEV_SANDBOX", "PRODUCTION", "HIGH_AVAILABILITY"],
            ),
            _field("throughput_units", "Provisioned Throughput / Units", "number", 10),
            _field("encryption_enabled", "Enforce TLS & KMS Encryption", "boolean", True),
        ],
        "actions": [
            {
                "id": "provision",
                "label": "Sync & Verify State",
                "target_status": "active",
                "event_name": f"Sync{short_name.replace(' ', '')}",
            },
            {
                "id": "test",
                "label": "Run Diagnostics",
                "target_status": "verified",
                "event_name": f"Test{short_name.replace(' ', '')}",
            },
            {
                "id": "pause",
                "label": "Put In Standby",
                "target_status": "standby",
                "event_name": f"Pause{short_name.replace(' ', '')}",
            },
        ],
        "metrics": ["RequestCount", "SuccessRatePct", "LatencyMs"],
    }


def build_service_blueprint(
    slug: str,
    name: str,
    short_name: str,
    category: str,
    console_route: str,
    has_deep_console: bool,
) -> dict[str, Any]:
    """Assemble full AWS Console blueprint metadata for any cataloged service."""
    tmpl = _category_template(category, slug, short_name)
    is_global = slug in GLOBAL_SERVICES
    clean_svc = slug.replace("-", "")
    pascal_short = "".join(part.capitalize() for part in slug.split("-"))

    return {
        "service_slug": slug,
        "name": name,
        "short_name": short_name,
        "category": category,
        "console_route": console_route,
        "has_deep_console": has_deep_console,
        "global_service": is_global,
        "arn_pattern": (
            f"arn:aws:{clean_svc}:{{region}}:{{account_id}}:{tmpl['resource_type']}/{{name}}"
        ),
        "resource_type": tmpl["resource_type"],
        "resource_label": tmpl["resource_label"],
        "tabs": [
            {"id": "resources", "label": f"{tmpl['resource_label']}s", "kind": "resources"},
            *tmpl["extra_tabs"],
            {"id": "cloudwatch", "label": "CloudWatch & CloudTrail", "kind": "observability"},
            {"id": "iac", "label": "Terraform / CFN / AWS CLI", "kind": "iac"},
        ],
        "fields": tmpl["fields"],
        "actions": tmpl["actions"],
        "metrics": {
            "namespace": f"AWS/{pascal_short}",
            "metric_names": tmpl["metrics"],
        },
        "cli_commands": [
            f"aws {slug} list-{tmpl['resource_type']}s --region <region>",
            (
                f"aws {slug} describe-{tmpl['resource_type']}"
                " --name <resource-name> --region <region>"
            ),
            (
                "aws cloudtrail lookup-events --lookup-attributes "
                f"AttributeKey=EventSource,AttributeValue={slug}.minicloud.local"
            ),
        ],
        "terraform_type": f"aws_{slug.replace('-', '_')}_resource",
        "cloudformation_type": f"AWS::{pascal_short}::Resource",
    }
