"""Add full AWS 220+ services suite tables (CloudTrail, IAM Keys, Snapshots, RDS, Lambda, Alarms).

Revision ID: 0006_phase7_aws_full_suite
Revises: 0005_phase6_service_catalog
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_phase7_aws_full_suite"
down_revision: str | Sequence[str] | None = "0005_phase6_service_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "aws_services",
        sa.Column("slug", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("short_name", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("console_route", sa.String(length=128), nullable=False),
        sa.Column("has_deep_console", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "primitive_type",
            sa.String(length=64),
            nullable=False,
            server_default="managed-resource",
        ),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_aws_services_category", "aws_services", ["category"], unique=False)

    op.create_table(
        "service_resources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "service_slug",
            sa.String(length=64),
            sa.ForeignKey("aws_services.slug", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("region_code", sa.String(length=32), nullable=False, server_default="us-east-1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("config_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("tags_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_service_resources_user_id", "service_resources", ["user_id"], unique=False)
    op.create_index(
        "ix_service_resources_service_slug", "service_resources", ["service_slug"], unique=False
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_email", sa.String(length=255), nullable=False, server_default="anonymous"),
        sa.Column("event_source", sa.String(length=64), nullable=False),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("resource_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("source_ip", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("request_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="success"),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_user_id", "audit_events", ["user_id"], unique=False)
    op.create_index("ix_audit_events_event_source", "audit_events", ["event_source"], unique=False)
    op.create_index("ix_audit_events_event_name", "audit_events", ["event_name"], unique=False)
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"], unique=False)

    op.create_table(
        "iam_access_keys",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("access_key_id", sa.String(length=32), nullable=False),
        sa.Column("secret_hash", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_iam_access_keys_user_id", "iam_access_keys", ["user_id"], unique=False)
    op.create_index(
        "ix_iam_access_keys_access_key_id", "iam_access_keys", ["access_key_id"], unique=True
    )

    op.create_table(
        "ec2_snapshots",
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
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("image_tag", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("size_mb", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ec2_snapshots_user_id", "ec2_snapshots", ["user_id"], unique=False)

    op.create_table(
        "s3_backups",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("bucket_name", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("object_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("manifest_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_s3_backups_user_id", "s3_backups", ["user_id"], unique=False)

    op.create_table(
        "rds_databases",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("engine", sa.String(length=32), nullable=False),
        sa.Column("instance_type", sa.String(length=32), nullable=False, server_default="small"),
        sa.Column("db_name", sa.String(length=64), nullable=False, server_default="appdb"),
        sa.Column("username", sa.String(length=64), nullable=False, server_default="dbadmin"),
        sa.Column("container_id", sa.String(length=128), nullable=True),
        sa.Column("network_name", sa.String(length=128), nullable=True),
        sa.Column("endpoint", sa.String(length=255), nullable=True),
        sa.Column("port", sa.Integer(), nullable=False, server_default="5432"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="creating"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rds_databases_user_id", "rds_databases", ["user_id"], unique=False)
    op.create_index("ix_rds_databases_status", "rds_databases", ["status"], unique=False)

    op.create_table(
        "lambda_functions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("runtime", sa.String(length=32), nullable=False, server_default="python3.12"),
        sa.Column("handler", sa.String(length=64), nullable=False, server_default="main.handler"),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("memory_mb", sa.Integer(), nullable=False, server_default="128"),
        sa.Column("timeout_sec", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_lambda_functions_user_id", "lambda_functions", ["user_id"], unique=False)

    op.create_table(
        "lambda_invocations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "function_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("lambda_functions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="succeeded"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_lambda_invocations_function_id", "lambda_invocations", ["function_id"], unique=False
    )
    op.create_index(
        "ix_lambda_invocations_user_id", "lambda_invocations", ["user_id"], unique=False
    )

    op.create_table(
        "cloudwatch_alarms",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("comparison", sa.String(length=16), nullable=False, server_default="gt"),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="OK"),
        sa.Column("last_value", sa.Float(), nullable=False, server_default="0"),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cloudwatch_alarms_user_id", "cloudwatch_alarms", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cloudwatch_alarms_user_id", table_name="cloudwatch_alarms")
    op.drop_table("cloudwatch_alarms")
    op.drop_index("ix_lambda_invocations_user_id", table_name="lambda_invocations")
    op.drop_index("ix_lambda_invocations_function_id", table_name="lambda_invocations")
    op.drop_table("lambda_invocations")
    op.drop_index("ix_lambda_functions_user_id", table_name="lambda_functions")
    op.drop_table("lambda_functions")
    op.drop_index("ix_rds_databases_status", table_name="rds_databases")
    op.drop_index("ix_rds_databases_user_id", table_name="rds_databases")
    op.drop_table("rds_databases")
    op.drop_index("ix_s3_backups_user_id", table_name="s3_backups")
    op.drop_table("s3_backups")
    op.drop_index("ix_ec2_snapshots_user_id", table_name="ec2_snapshots")
    op.drop_table("ec2_snapshots")
    op.drop_index("ix_iam_access_keys_access_key_id", table_name="iam_access_keys")
    op.drop_index("ix_iam_access_keys_user_id", table_name="iam_access_keys")
    op.drop_table("iam_access_keys")
    op.drop_index("ix_audit_events_created_at", table_name="audit_events")
    op.drop_index("ix_audit_events_event_name", table_name="audit_events")
    op.drop_index("ix_audit_events_event_source", table_name="audit_events")
    op.drop_index("ix_audit_events_user_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_service_resources_service_slug", table_name="service_resources")
    op.drop_index("ix_service_resources_user_id", table_name="service_resources")
    op.drop_table("service_resources")
    op.drop_index("ix_aws_services_category", table_name="aws_services")
    op.drop_table("aws_services")
