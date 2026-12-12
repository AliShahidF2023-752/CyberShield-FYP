"""N14 — Evaluation / Study Mode: study protocols, participants, measurements.

Revision: nc5d1e4a9b3f (N13 reporting V2 head).

Three PLATFORM-scope tables: study_protocols, study_participants (pseudonymous —
no direct identifiers), study_measurements. AssessmentAttempt.study_code already
exists (N3) and links participants to attempts.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "nd2e6f1b8a4c"
down_revision = "nc5d1e4a9b3f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enums (UPPERCASE labels per DECISIONS.md #15). Created idempotently via
    # DO blocks so re-runs never hit DuplicateObjectError.
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE study_status AS ENUM ('DRAFT', 'ACTIVE', 'COMPLETED', 'ARCHIVED');
        EXCEPTION WHEN duplicate_object THEN NULL; END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE study_arm AS ENUM ('CONTROL', 'TREATMENT');
        EXCEPTION WHEN duplicate_object THEN NULL; END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE study_consent_status AS ENUM ('NOT_CONSENTED', 'CONSENTED', 'WITHDRAWN');
        EXCEPTION WHEN duplicate_object THEN NULL; END $$;
        """
    )

    op.create_table(
        "study_protocols",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(200), nullable=False, unique=True),
        sa.Column("research_question", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(name="study_status", create_type=False),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("random_seed", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("instruments_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("ethics_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "study_participants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "protocol_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("study_protocols.id"),
            nullable=False,
        ),
        sa.Column("participant_code", sa.String(40), nullable=False, unique=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id"),
            nullable=True,
        ),
        sa.Column(
            "arm",
            postgresql.ENUM(name="study_arm", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "consent_status",
            postgresql.ENUM(name="study_consent_status", create_type=False),
            nullable=False,
            server_default="NOT_CONSENTED",
        ),
        sa.Column("consent_policy_version", sa.String(120), nullable=True),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("block_number", sa.Integer(), nullable=True),
        sa.Column("retention_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_participants_protocol_id", "study_participants", ["protocol_id"])
    op.create_index("ix_study_participants_owner_user_id", "study_participants", ["owner_user_id"])

    op.create_table(
        "study_measurements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "participant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("study_participants.id"),
            nullable=False,
        ),
        sa.Column("measure", sa.String(60), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("instrument", sa.String(60), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_measurements_participant_id", "study_measurements", ["participant_id"])
    op.create_index("ix_study_measurements_measure", "study_measurements", ["measure"])


def downgrade() -> None:
    op.drop_table("study_measurements")
    op.drop_table("study_participants")
    op.drop_table("study_protocols")
    for name in ("study_consent_status", "study_arm", "study_status"):
        op.execute(f"DROP TYPE IF EXISTS {name}")
