"""FieldKit: serial-number sweep runs (F-002)

Revision ID: fk0001
Revises:
Create Date: 2026-12-09

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from undm.db.models import UtcDateTime

revision: str = "fk0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fk_sweep_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("systems", sa.JSON(), nullable=False),
        sa.Column("observed", sa.JSON(), nullable=False),
        sa.Column("expected", sa.JSON(), nullable=False),
        sa.Column("expected_name", sa.String(length=255), nullable=False),
        sa.Column("typed", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("fk_sweep_runs")
