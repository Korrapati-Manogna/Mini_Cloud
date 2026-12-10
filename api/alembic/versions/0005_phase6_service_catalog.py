"""Add dynamic AWS control-plane catalog tables (regions, instance_types, container_images).

Revision ID: 0005_phase6_service_catalog
Revises: 0004_phase4_usage_records
Create Date: 2026-12-09
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision: str = "0005_phase6_service_catalog"
down_revision: str | Sequence[str] | None = "0004_phase4_usage_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "regions",
        sa.Column("code", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("availability_zone", sa.String(length=64), nullable=False),
        sa.Column("endpoint_suffix", sa.String(length=128), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "instance_types",
        sa.Column("name", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column("cpu_limit", sa.Float(), nullable=False),
        sa.Column("memory_limit_mb", sa.Integer(), nullable=False),
        sa.Column("hourly_rate_usd", sa.Float(), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "container_images",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("image_uri", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("default_command", sa.String(length=255), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_container_images_image_uri", "container_images", ["image_uri"], unique=True
    )

    op.add_column("instances", sa.Column("region_code", sa.String(length=32), nullable=True))
    op.add_column("instances", sa.Column("command", sa.String(length=255), nullable=True))

    now = datetime.now(UTC)
    regions_table = sa.table(
        "regions",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("availability_zone", sa.String),
        sa.column("endpoint_suffix", sa.String),
        sa.column("is_default", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        regions_table,
        [
            {
                "code": "us-east-1",
                "name": "US East (Local Docker)",
                "availability_zone": "us-east-1a",
                "endpoint_suffix": "localhost",
                "is_default": True,
                "is_active": True,
                "created_at": now,
            }
        ],
    )

    instance_types_table = sa.table(
        "instance_types",
        sa.column("name", sa.String),
        sa.column("display_name", sa.String),
        sa.column("cpu_limit", sa.Float),
        sa.column("memory_limit_mb", sa.Integer),
        sa.column("hourly_rate_usd", sa.Float),
        sa.column("description", sa.String),
        sa.column("sort_order", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        instance_types_table,
        [
            {
                "name": "small",
                "display_name": "mc.small",
                "cpu_limit": 0.5,
                "memory_limit_mb": 256,
                "hourly_rate_usd": 0.02,
                "description": "Lightweight web and development containers",
                "sort_order": 1,
                "is_active": True,
                "created_at": now,
            },
            {
                "name": "medium",
                "display_name": "mc.medium",
                "cpu_limit": 1.0,
                "memory_limit_mb": 512,
                "hourly_rate_usd": 0.05,
                "description": "Balanced general-purpose application workloads",
                "sort_order": 2,
                "is_active": True,
                "created_at": now,
            },
            {
                "name": "large",
                "display_name": "mc.large",
                "cpu_limit": 2.0,
                "memory_limit_mb": 1024,
                "hourly_rate_usd": 0.10,
                "description": "High-concurrency compute workloads",
                "sort_order": 3,
                "is_active": True,
                "created_at": now,
            },
        ],
    )

    images_table = sa.table(
        "container_images",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("image_uri", sa.String),
        sa.column("display_name", sa.String),
        sa.column("description", sa.String),
        sa.column("default_command", sa.String),
        sa.column("is_default", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        images_table,
        [
            {
                "id": uuid.uuid4(),
                "image_uri": "nginxinc/nginx-unprivileged:alpine",
                "display_name": "Nginx Unprivileged (Alpine)",
                "description": "Rootless HTTP server routed via instance-<id> reverse proxy",
                "default_command": None,
                "is_default": True,
                "is_active": True,
                "created_at": now,
            },
            {
                "id": uuid.uuid4(),
                "image_uri": "alpine:latest",
                "display_name": "Alpine Linux Base",
                "description": "Minimal Alpine Linux sandbox container",
                "default_command": "sleep infinity",
                "is_default": False,
                "is_active": True,
                "created_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_column("instances", "command")
    op.drop_column("instances", "region_code")
    op.drop_index("ix_container_images_image_uri", table_name="container_images")
    op.drop_table("container_images")
    op.drop_table("instance_types")
    op.drop_table("regions")
