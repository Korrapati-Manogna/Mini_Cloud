"""Add network_name and url columns to instances for Phase 2 networking and proxy routing.

Revision ID: 0002_phase2_instance_network_url
Revises: 0001_initial_schema
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_phase2_instance_network_url"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("instances", sa.Column("network_name", sa.String(length=128), nullable=True))
    op.add_column("instances", sa.Column("url", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("instances", "url")
    op.drop_column("instances", "network_name")
