"""N7 — Threat-to-Resilience Engine (direction update Part 6.1).

Adds the resilience case schema: resilience_cases, case_artifacts (encrypted),
case_analyses, case_steps (append-only), case_recommendations,
case_practice_sessions, case_defense, case_twin_updates. All PERSONAL-scoped
(owner_user_id). Reversible. Enum labels UPPERCASE to match the Python enum
.name storage convention (DECISIONS.md #15).

Revision ID: n6e9f3a7c1d4
Revises: n5d8e2f6a4b2
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n6e9f3a7c1d4"
down_revision = "n5d8e2f6a4b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    case_stage = postgresql.ENUM(
        "DISCOVER", "ANALYSE", "TEACH", "PRACTISE", "DEFEND", "IMPROVE", "CLOSED",
        name="case_stage",
    )
    case_status = postgresql.ENUM("ACTIVE", "CLOSED", "ABANDONED", name="case_status")
    case_actor = postgresql.ENUM("USER", "SYSTEM", name="case_actor")

    op.create_table(
        "resilience_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("context", sa.String(64), nullable=False, server_default="personal"),
        sa.Column("input_type", sa.String(32), nullable=False),
        sa.Column("stage", case_stage, nullable=False, server_default="DISCOVER"),
        sa.Column("status", case_status, nullable=False, server_default="ACTIVE"),
        sa.Column("summary", sa.String(300), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_resilience_cases_owner_user_id", "resilience_cases", ["owner_user_id"])
    op.create_index(
        "ix_resilience_cases_owner_stage", "resilience_cases", ["owner_user_id", "stage"]
    )

    op.create_table(
        "case_artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("content_encrypted", sa.Text, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("preview", sa.String(300), nullable=True),
        sa.Column("size_bytes", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_artifacts_case_id", "case_artifacts", ["case_id"])
    op.create_index("ix_case_artifacts_owner_user_id", "case_artifacts", ["owner_user_id"])

    op.create_table(
        "case_analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("result_json", postgresql.JSONB, nullable=False),
        sa.Column("analyzer_version", sa.String(64), nullable=False),
        sa.Column("llm_call_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_analyses_case_id", "case_analyses", ["case_id"])
    op.create_index("ix_case_analyses_owner_user_id", "case_analyses", ["owner_user_id"])

    op.create_table(
        "case_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", case_stage, nullable=False),
        sa.Column("actor", case_actor, nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_case_steps_case_id", "case_steps", ["case_id"])
    op.create_index("ix_case_steps_owner_user_id", "case_steps", ["owner_user_id"])
    op.create_index(
        "ix_case_steps_case_recorded", "case_steps", ["case_id", "recorded_at"]
    )

    op.create_table(
        "case_recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("reference_id", sa.String(200), nullable=True),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("caused_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_recommendations_case_id", "case_recommendations", ["case_id"])
    op.create_index(
        "ix_case_recommendations_owner_user_id", "case_recommendations", ["owner_user_id"]
    )

    op.create_table(
        "case_practice_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scenario_session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scenario_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "related_but_different", sa.Boolean, nullable=False, server_default=sa.true()
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_practice_sessions_case_id", "case_practice_sessions", ["case_id"])
    op.create_index(
        "ix_case_practice_sessions_owner_user_id", "case_practice_sessions", ["owner_user_id"]
    )
    op.create_index(
        "ix_case_practice_sessions_scenario_session_id",
        "case_practice_sessions",
        ["scenario_session_id"],
    )

    op.create_table(
        "case_defense",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("guidance_type", sa.String(32), nullable=False),
        sa.Column("steps_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("incident_report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_defense_case_id", "case_defense", ["case_id"])
    op.create_index("ix_case_defense_owner_user_id", "case_defense", ["owner_user_id"])

    op.create_table(
        "case_twin_updates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resilience_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("evidence_ids", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("what_changed_json", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_case_twin_updates_case_id", "case_twin_updates", ["case_id"])
    op.create_index(
        "ix_case_twin_updates_owner_user_id", "case_twin_updates", ["owner_user_id"]
    )


def downgrade() -> None:
    op.drop_table("case_twin_updates")
    op.drop_table("case_defense")
    op.drop_table("case_practice_sessions")
    op.drop_table("case_recommendations")
    op.drop_table("case_steps")
    op.drop_table("case_analyses")
    op.drop_table("case_artifacts")
    op.drop_table("resilience_cases")
    for enum_name in ("case_actor", "case_status", "case_stage"):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)