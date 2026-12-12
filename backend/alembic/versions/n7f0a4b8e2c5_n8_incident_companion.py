"""N8 — Incident Companion (direction update Part 6.4).

Adds incident_playbooks (PLATFORM), incident_reports and incident_steps
(PERSONAL, append-only steps). Reversible. Enum labels UPPERCASE to match
the Python enum .name storage convention (DECISIONS.md #15).

Revision ID: n7f0a4b8e2c5
Revises: n6e9f3a7c1d4
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n7f0a4b8e2c5"
down_revision = "n6e9f3a7c1d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    incident_status = postgresql.ENUM("ACTIVE", "DOCUMENTED", "CLOSED", name="incident_status")

    op.create_table(
        "incident_playbooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False),
        sa.Column("body_json", postgresql.JSONB, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_incident_playbooks_category", "incident_playbooks", ["category"])

    op.create_table(
        "incident_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("status", incident_status, nullable=False, server_default="ACTIVE"),
        sa.Column("workflow_state", sa.String(32), nullable=False, server_default="understand"),
        sa.Column("narrative", sa.Text, nullable=True),
        sa.Column("source_case_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("documented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_incident_reports_owner_user_id", "incident_reports", ["owner_user_id"])
    op.create_index("ix_incident_reports_category", "incident_reports", ["category"])

    op.create_table(
        "incident_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "report_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incident_reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("workflow_state", sa.String(32), nullable=False),
        sa.Column("ticked_steps_json", postgresql.JSONB, nullable=True),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_steps_report_id", "incident_steps", ["report_id"])
    op.create_index("ix_incident_steps_owner_user_id", "incident_steps", ["owner_user_id"])


def downgrade() -> None:
    op.drop_table("incident_steps")
    op.drop_table("incident_reports")
    op.drop_table("incident_playbooks")
    sa.Enum(name="incident_status").drop(op.get_bind(), checkfirst=True)