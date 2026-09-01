"""Add error_message column to process_jobs table.

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable error_message column to process_jobs."""
    op.add_column(
        "process_jobs",
        sa.Column("error_message", sa.String(), nullable=True),
    )


def downgrade() -> None:
    """Remove error_message column from process_jobs."""
    op.drop_column("process_jobs", "error_message")
