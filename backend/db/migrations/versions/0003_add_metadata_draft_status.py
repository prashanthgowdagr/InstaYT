"""Add status column to metadata_drafts table.

Revision ID: 0003
Revises: 0002
Create Date: 2026-09-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add status column to metadata_drafts with default 'ready' for existing rows."""
    op.add_column(
        "metadata_drafts",
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default="ready",
        ),
    )


def downgrade() -> None:
    """Remove status column from metadata_drafts."""
    op.drop_column("metadata_drafts", "status")
