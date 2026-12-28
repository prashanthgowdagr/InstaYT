"""Add progress_pct column to uploads table.

The Upload model declares ``progress_pct`` but no earlier migration created it,
so any query touching ``uploads`` (e.g. GET /api/history) failed on a database
built by ``alembic upgrade head``.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable progress_pct (default 0) to uploads."""
    op.add_column(
        "uploads",
        sa.Column("progress_pct", sa.Integer(), nullable=True, server_default="0"),
    )


def downgrade() -> None:
    """Remove progress_pct from uploads."""
    with op.batch_alter_table("uploads") as batch_op:
        batch_op.drop_column("progress_pct")
