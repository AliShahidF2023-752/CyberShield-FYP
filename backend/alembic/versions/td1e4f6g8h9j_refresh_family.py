"""Scope refresh-token reuse detection to the rotation family.

Revision ID: td1e4f6g8h9j
Revises: sc9d5f2a8e4b
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "td1e4f6g8h9j"
down_revision: str | None = "sc9d5f2a8e4b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "refresh_sessions",
        sa.Column("family_id", sa.UUID(), nullable=True),
    )
    op.create_index(
        "ix_refresh_sessions_family_id",
        "refresh_sessions",
        ["family_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_refresh_sessions_family_id", table_name="refresh_sessions")
    op.drop_column("refresh_sessions", "family_id")
