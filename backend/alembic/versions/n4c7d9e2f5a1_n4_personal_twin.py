"""N4 — Personal Cybersecurity Twin (direction update Part 4.2).

Adds append-only twin_evidence and twin_snapshots tables. Reversible.
Enum types are created automatically by op.create_table (SQLAlchemy emits
CREATE TYPE for each Enum column exactly once), matching the N3 pattern.

Revision ID: n4c7d9e2f5a1
Revises: n3b5c7d9e2f4
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n4c7d9e2f5a1"
down_revision = "n3b5c7d9e2f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    evidence_kind = postgresql.ENUM(
        "KNOWLEDGE", "BEHAVIOUR", "PRACTICE", "VERIFIED_TECHNICAL", name="twin_evidence_kind"
    )
    evidence_source = postgresql.ENUM(
        "ASSESSMENT_ANSWER",
        "KNOWLEDGE_CHECK",
        "SCENARIO_DECISION",
        "SIMULATION_EVENT",
        "LESSON_COMPLETE",
        "TOOL_USE",
        "INCIDENT_DRILL",
        "RESILIENCE_CASE",
        "LEGACY_RISK_EVENT",
        name="twin_evidence_source",
    )

    op.create_table(
        "twin_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("origin", sa.String(64), nullable=False),
        sa.Column("dimension", sa.String(64), nullable=False),
        sa.Column("kind", evidence_kind, nullable=False),
        sa.Column("source_type", evidence_source, nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("value", sa.SmallInteger, nullable=False),
        sa.Column("weight", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("explanation", sa.Text, nullable=True),
        sa.Column("calc_meta", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_twin_evidence_owner_user_id", "twin_evidence", ["owner_user_id"])
    op.create_index("ix_twin_evidence_dimension", "twin_evidence", ["dimension"])
    op.create_index("ix_twin_evidence_owner_dim", "twin_evidence", ["owner_user_id", "dimension"])
    op.create_index("ix_twin_evidence_owner_kind", "twin_evidence", ["owner_user_id", "kind"])

    op.create_table(
        "twin_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("calc_version", sa.String(32), nullable=False, server_default="twin-v1"),
        sa.Column("overall_index", sa.SmallInteger, nullable=False),
        sa.Column("per_dimension_json", postgresql.JSONB, nullable=False),
        sa.Column("assessed_dimensions", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("reason", sa.Text, nullable=True),
    )
    op.create_index("ix_twin_snapshots_owner_user_id", "twin_snapshots", ["owner_user_id"])
    op.create_index(
        "ix_twin_snapshots_owner_taken", "twin_snapshots", ["owner_user_id", "taken_at"]
    )


def downgrade() -> None:
    op.drop_table("twin_snapshots")
    op.drop_table("twin_evidence")
    for enum_name in ("twin_evidence_source", "twin_evidence_kind"):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)