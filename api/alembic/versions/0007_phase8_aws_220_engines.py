"""Add Phase 8 AWS 220-service blueprint column, ARNs, and multi-engine tables.

Revision ID: 0007_phase8_aws_220_engines
Revises: 0006_phase7_aws_full_suite
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_phase8_aws_220_engines"
down_revision: str | Sequence[str] | None = "0006_phase7_aws_full_suite"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "aws_services",
        sa.Column("blueprint_json", sa.Text(), nullable=False, server_default="{}"),
    )
    op.add_column(
        "service_resources",
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
    )

    op.create_table(
        "dynamo_tables",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("partition_key", sa.String(length=64), nullable=False, server_default="id"),
        sa.Column("partition_key_type", sa.String(length=4), nullable=False, server_default="S"),
        sa.Column("sort_key", sa.String(length=64), nullable=True),
        sa.Column("sort_key_type", sa.String(length=4), nullable=True),
        sa.Column(
            "billing_mode", sa.String(length=32), nullable=False, server_default="PAY_PER_REQUEST"
        ),
        sa.Column("read_capacity", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("write_capacity", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dynamo_tables_user_id", "dynamo_tables", ["user_id"], unique=False)

    op.create_table(
        "dynamo_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "table_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("dynamo_tables.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pk_value", sa.String(length=255), nullable=False),
        sa.Column("sk_value", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("item_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dynamo_items_table_id", "dynamo_items", ["table_id"], unique=False)
    op.create_index("ix_dynamo_items_user_id", "dynamo_items", ["user_id"], unique=False)
    op.create_index("ix_dynamo_items_pk_value", "dynamo_items", ["pk_value"], unique=False)
    op.create_index("ix_dynamo_items_sk_value", "dynamo_items", ["sk_value"], unique=False)

    op.create_table(
        "sqs_queues",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_fifo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("visibility_timeout_sec", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("url", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sqs_queues_user_id", "sqs_queues", ["user_id"], unique=False)

    op.create_table(
        "sqs_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "queue_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("sqs_queues.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("attributes_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column(
            "message_group_id", sa.String(length=128), nullable=False, server_default="default"
        ),
        sa.Column("receipt_handle", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("visible_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sqs_messages_queue_id", "sqs_messages", ["queue_id"], unique=False)
    op.create_index("ix_sqs_messages_user_id", "sqs_messages", ["user_id"], unique=False)

    op.create_table(
        "sns_topics",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("is_fifo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sns_topics_user_id", "sns_topics", ["user_id"], unique=False)

    op.create_table(
        "sns_subscriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "topic_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("sns_topics.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("protocol", sa.String(length=32), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="confirmed"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_sns_subscriptions_topic_id", "sns_subscriptions", ["topic_id"], unique=False
    )
    op.create_index("ix_sns_subscriptions_user_id", "sns_subscriptions", ["user_id"], unique=False)

    op.create_table(
        "step_state_machines",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("machine_type", sa.String(length=32), nullable=False, server_default="STANDARD"),
        sa.Column("definition_json", sa.Text(), nullable=False),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_step_state_machines_user_id", "step_state_machines", ["user_id"], unique=False
    )

    op.create_table(
        "step_executions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "machine_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("step_state_machines.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="SUCCEEDED"),
        sa.Column("input_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("trace_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_step_executions_machine_id", "step_executions", ["machine_id"], unique=False
    )
    op.create_index("ix_step_executions_user_id", "step_executions", ["user_id"], unique=False)

    op.create_table(
        "eventbridge_rules",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("event_bus_name", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("schedule_expression", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("event_pattern_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("target_type", sa.String(length=32), nullable=False, server_default="log"),
        sa.Column("target_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="ENABLED"),
        sa.Column("invocations_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eventbridge_rules_user_id", "eventbridge_rules", ["user_id"], unique=False)

    op.create_table(
        "kms_keys",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("alias", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column(
            "key_spec", sa.String(length=64), nullable=False, server_default="SYMMETRIC_DEFAULT"
        ),
        sa.Column("key_material_enc", sa.Text(), nullable=False),
        sa.Column("key_state", sa.String(length=32), nullable=False, server_default="Enabled"),
        sa.Column("rotation_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_kms_keys_user_id", "kms_keys", ["user_id"], unique=False)

    op.create_table(
        "secret_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column(
            "kms_key_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("kms_keys.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("version_id", sa.String(length=64), nullable=False),
        sa.Column("rotation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_secret_items_user_id", "secret_items", ["user_id"], unique=False)

    op.create_table(
        "apigateway_apis",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("protocol", sa.String(length=16), nullable=False, server_default="HTTP"),
        sa.Column("stage_name", sa.String(length=32), nullable=False, server_default="prod"),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_apigateway_apis_user_id", "apigateway_apis", ["user_id"], unique=False)

    op.create_table(
        "apigateway_routes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "api_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("apigateway_apis.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("method", sa.String(length=16), nullable=False, server_default="GET"),
        sa.Column("path", sa.String(length=128), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False, server_default="mock"),
        sa.Column("target_ref", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("response_template_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_apigateway_routes_api_id", "apigateway_routes", ["api_id"], unique=False)
    op.create_index("ix_apigateway_routes_user_id", "apigateway_routes", ["user_id"], unique=False)

    op.create_table(
        "route53_zones",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("domain_name", sa.String(length=255), nullable=False),
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("comment", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_route53_zones_user_id", "route53_zones", ["user_id"], unique=False)

    op.create_table(
        "route53_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "zone_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("route53_zones.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("record_name", sa.String(length=255), nullable=False),
        sa.Column("record_type", sa.String(length=16), nullable=False, server_default="A"),
        sa.Column("ttl", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("values_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_route53_records_zone_id", "route53_records", ["zone_id"], unique=False)
    op.create_index("ix_route53_records_user_id", "route53_records", ["user_id"], unique=False)

    op.create_table(
        "cloudfront_distributions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("domain_name", sa.String(length=255), nullable=False),
        sa.Column("origin_domain", sa.String(length=255), nullable=False),
        sa.Column("origin_type", sa.String(length=32), nullable=False, server_default="s3"),
        sa.Column(
            "price_class", sa.String(length=32), nullable=False, server_default="PriceClass_100"
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("invalidation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_cloudfront_distributions_user_id",
        "cloudfront_distributions",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "ecs_cluster_services",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("orchestrator", sa.String(length=16), nullable=False, server_default="ECS"),
        sa.Column("cluster_name", sa.String(length=128), nullable=False),
        sa.Column("service_name", sa.String(length=128), nullable=False),
        sa.Column("image_uri", sa.String(length=255), nullable=False),
        sa.Column("desired_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("running_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cpu_limit", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("memory_limit_mb", sa.Integer(), nullable=False, server_default="256"),
        sa.Column("container_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PROVISIONING"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_ecs_cluster_services_user_id", "ecs_cluster_services", ["user_id"], unique=False
    )

    op.create_table(
        "cloudformation_stacks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stack_name", sa.String(length=128), nullable=False),
        sa.Column("template_json", sa.Text(), nullable=False),
        sa.Column("parameters_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("outputs_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_resources_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="CREATE_COMPLETE"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_cloudformation_stacks_user_id", "cloudformation_stacks", ["user_id"], unique=False
    )

    op.create_table(
        "ssm_parameters",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("param_type", sa.String(length=32), nullable=False, server_default="String"),
        sa.Column("value_ciphertext", sa.Text(), nullable=False),
        sa.Column(
            "kms_key_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("kms_keys.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("arn", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ssm_parameters_user_id", "ssm_parameters", ["user_id"], unique=False)

    op.create_table(
        "ssm_command_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instance_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("instances.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("command_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="Success"),
        sa.Column("output", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ssm_command_runs_user_id", "ssm_command_runs", ["user_id"], unique=False)

    op.create_table(
        "bedrock_invocations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model_id", sa.String(length=128), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("temperature", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("max_tokens", sa.Integer(), nullable=False, server_default="512"),
        sa.Column("response_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_bedrock_invocations_user_id", "bedrock_invocations", ["user_id"], unique=False
    )


def downgrade() -> None:
    for table in (
        "bedrock_invocations",
        "ssm_command_runs",
        "ssm_parameters",
        "cloudformation_stacks",
        "ecs_cluster_services",
        "cloudfront_distributions",
        "route53_records",
        "route53_zones",
        "apigateway_routes",
        "apigateway_apis",
        "secret_items",
        "kms_keys",
        "eventbridge_rules",
        "step_executions",
        "step_state_machines",
        "sns_subscriptions",
        "sns_topics",
        "sqs_messages",
        "sqs_queues",
        "dynamo_items",
        "dynamo_tables",
    ):
        op.drop_table(table)
    op.drop_column("service_resources", "arn")
    op.drop_column("aws_services", "blueprint_json")
