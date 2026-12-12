"""N5 — Simulation Laboratory (direction update Part 5.3).

Adds scenario_definitions (PLATFORM), scenario_sessions and scenario_decisions
(PERSONAL, append-only decisions). Reversible. Enum labels UPPERCASE to match
the Python enum .name storage convention (DECISIONS.md #15).

Revision ID: n5d8e2f6a4b2
Revises: n4c7d9e2f5a1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n5d8e2f6a4b2"
down_revision = "n4c7d9e2f5a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    scenario_source = postgresql.ENUM(
        "AUTHORED", "LLM_GENERATED_REVIEWED", name="scenario_source"
    )
    scenario_status = postgresql.ENUM(
        "DRAFT", "PUBLISHED", "ARCHIVED", name="scenario_status"
    )

    op.create_table(
        "scenario_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(200), nullable=False, unique=True),
        sa.Column("difficulty", sa.SmallInteger, nullable=False, server_default="3"),
        sa.Column("twin_dimensions_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("premise", sa.Text, nullable=False),
        sa.Column("steps_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("indicators_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("correct_action", sa.Text, nullable=True),
        sa.Column("verification_steps", postgresql.JSONB, nullable=True),
        sa.Column("explanation", sa.Text, nullable=True),
        sa.Column("related_lessons", postgresql.JSONB, nullable=True),
        sa.Column("source", scenario_source, nullable=False, server_default="AUTHORED"),
        sa.Column("status", scenario_status, nullable=False, server_default="DRAFT"),
        sa.Column("version", sa.SmallInteger, nullable=False, server_default="1"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_scenario_definitions_category", "scenario_definitions", ["category"])
    op.create_index(
        "ix_scenario_definitions_category_diff", "scenario_definitions", ["category", "difficulty"]
    )

    op.create_table(
        "scenario_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scenario_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scenario_definitions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("context", sa.String(64), nullable=False, server_default="personal"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome_json", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_scenario_sessions_owner_user_id", "scenario_sessions", ["owner_user_id"])
    op.create_index("ix_scenario_sessions_scenario_id", "scenario_sessions", ["scenario_id"])

    op.create_table(
        "scenario_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scenario_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_index", sa.SmallInteger, nullable=False),
        sa.Column("decision_id", sa.String(64), nullable=False),
        sa.Column("classification", sa.String(16), nullable=False),
        sa.Column("latency_ms", sa.SmallInteger, nullable=True),
        sa.Column("indicators_caught_json", postgresql.JSONB, nullable=True),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scenario_decisions_session_id", "scenario_decisions", ["session_id"])
    op.create_index("ix_scenario_decisions_owner_user_id", "scenario_decisions", ["owner_user_id"])
    op.create_index(
        "ix_scenario_decisions_session_step", "scenario_decisions", ["session_id", "step_index"]
    )


def downgrade() -> None:
    op.drop_table("scenario_decisions")
    op.drop_table("scenario_sessions")
    op.drop_table("scenario_definitions")
    for enum_name in ("scenario_status", "scenario_source"):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)