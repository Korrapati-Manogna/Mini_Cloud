"""Add indexes on frequently queried instance and job columns for Phase 3 scaling.

Revision ID: 0003_phase3_indexes
Revises: 0002_phase2_instance_network_url
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_phase3_indexes"
down_revision: str | Sequence[str] | None = "0002_phase2_instance_network_url"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_instances_user_status", "instances", ["user_id", "status"], unique=False)
    op.create_index("ix_instances_created_at", "instances", ["created_at"], unique=False)
    op.create_index("ix_jobs_user_created", "jobs", ["user_id", "created_at"], unique=False)
    op.create_index("ix_jobs_instance_id", "jobs", ["instance_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_jobs_instance_id", table_name="jobs")
    op.drop_index("ix_jobs_user_created", table_name="jobs")
    op.drop_index("ix_instances_created_at", table_name="instances")
    op.drop_index("ix_instances_user_status", table_name="instances")
