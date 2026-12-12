"""N9 — Personal Defense Toolkit (direction update Part 6.5).

Adds toolkit_runs (PERSONAL, non-sensitive metadata only) and checklist_progress
(PERSONAL, per-user item completion). Reversible. Enum labels UPPERCASE to match
the Python enum .name storage convention (DECISIONS.md #15).

Revision ID: n8b2c6d9f3a7
Revises: n7f0a4b8e2c5
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n8b2c6d9f3a7"
down_revision = "n7f0a4b8e2c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    toolkit_run_status = postgresql.ENUM(
        "COMPLETED", "ABANDONED", name="toolkit_run_status"
    )

    op.create_table(
        "toolkit_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tool_id", sa.String(64), nullable=False),
        sa.Column("status", toolkit_run_status, nullable=False, server_default="COMPLETED"),
        sa.Column("outcome_summary", sa.String(300), nullable=True),
        sa.Column("dimensions_json", postgresql.JSONB, nullable=True),
        sa.Column("source_case_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_toolkit_runs_owner_user_id", "toolkit_runs", ["owner_user_id"])
    op.create_index("ix_toolkit_runs_tool_id", "toolkit_runs", ["tool_id"])

    op.create_table(
        "checklist_progress",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tool_id", sa.String(64), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=False),
        sa.Column("completed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_checklist_progress_owner_user_id", "checklist_progress", ["owner_user_id"])
    op.create_index("ix_checklist_progress_tool_id", "checklist_progress", ["tool_id"])


def downgrade() -> None:
    op.drop_table("checklist_progress")
    op.drop_table("toolkit_runs")
    sa.Enum(name="toolkit_run_status").drop(op.get_bind(), checkfirst=True)