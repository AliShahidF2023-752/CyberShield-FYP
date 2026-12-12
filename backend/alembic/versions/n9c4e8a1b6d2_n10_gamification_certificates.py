"""N10 — Gamification + Certificates (direction update Parts 5.4, 5.5).

Adds point_ledger (append-only), badges, user_badges, streaks, levels, challenges,
challenge_progress, org_leaderboard_settings, user_leaderboard_optouts, and
certificates (with public verification code). Reversible. Enum labels UPPERCASE to
match the Python enum .name storage convention (DECISIONS.md #15).

Revision ID: n9c4e8a1b6d2
Revises: n8b2c6d9f3a7
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n9c4e8a1b6d2"
down_revision = "n8b2c6d9f3a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    point_reason = postgresql.ENUM(
        "LESSON_FIRST_PASS",
        "ASSESSMENT_IMPROVEMENT",
        "SCENARIO_CORRECT_HARDER",
        "REPORTED_SUSPICIOUS_ITEM",
        "JOURNEY_COMPLETED",
        "INCIDENT_DRILL",
        "TOOLBOX_CHECKLIST",
        name="point_reason",
    )
    certificate_type = postgresql.ENUM(
        "COURSE", "PATH", "COMPETENCY", name="certificate_type"
    )

    # --- point_ledger (append-only) -------------------------------------
    op.create_table(
        "point_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("points", sa.Integer, nullable=False),
        sa.Column("reason", point_reason, nullable=False),
        sa.Column("source_ref", sa.String(120), nullable=True),
        sa.Column("idempotency_key", sa.String(160), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_point_ledger_owner_user_id", "point_ledger", ["owner_user_id"])

    # --- badges (PLATFORM) ----------------------------------------------
    op.create_table(
        "badges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("icon", sa.String(40), nullable=True),
        sa.Column("color", sa.String(20), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_badges_key", "badges", ["key"])

    # --- user_badges (PERSONAL) -----------------------------------------
    op.create_table(
        "user_badges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("badge_key", sa.String(64), nullable=False),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", "badge_key", name="uq_user_badge"),
    )
    op.create_index("ix_user_badges_owner_user_id", "user_badges", ["owner_user_id"])
    op.create_index("ix_user_badges_badge_key", "user_badges", ["badge_key"])

    # --- streaks (PERSONAL) ---------------------------------------------
    op.create_table(
        "streaks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("current_length", sa.Integer, nullable=False, server_default="0"),
        sa.Column("longest_length", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_activity_date", sa.Date, nullable=True),
        sa.Column("freezes_used_this_week", sa.Integer, nullable=False, server_default="0"),
        sa.Column("week_start", sa.Date, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", name="uq_streak_owner"),
    )
    op.create_index("ix_streaks_owner_user_id", "streaks", ["owner_user_id"])

    # --- levels (PLATFORM) ----------------------------------------------
    op.create_table(
        "levels",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("level_number", sa.Integer, nullable=False, unique=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("threshold_points", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- challenges (PLATFORM) ------------------------------------------
    op.create_table(
        "challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("criteria_json", postgresql.JSONB, nullable=False),
        sa.Column("reward_points", sa.Integer, nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_challenges_key", "challenges", ["key"])

    # --- challenge_progress (PERSONAL) ----------------------------------
    op.create_table(
        "challenge_progress",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("challenge_key", sa.String(64), nullable=False),
        sa.Column("progress_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("target_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("completed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", "challenge_key", name="uq_challenge_progress"),
    )
    op.create_index("ix_challenge_progress_owner_user_id", "challenge_progress", ["owner_user_id"])
    op.create_index("ix_challenge_progress_challenge_key", "challenge_progress", ["challenge_key"])

    # --- org_leaderboard_settings (OFF by default, N-7) -----------------
    op.create_table(
        "org_leaderboard_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "company_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("k_threshold", sa.Integer, nullable=False, server_default="5"),
        sa.Column("show_aliases_only", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", name="uq_leaderboard_company"),
    )
    op.create_index("ix_org_leaderboard_settings_company_id", "org_leaderboard_settings", ["company_id"])

    # --- user_leaderboard_optouts (N-7) ---------------------------------
    op.create_table(
        "user_leaderboard_optouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("opted_out", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", name="uq_leaderboard_optout_owner"),
    )
    op.create_index("ix_user_leaderboard_optouts_owner_user_id", "user_leaderboard_optouts", ["owner_user_id"])

    # --- certificates (5.5) ---------------------------------------------
    op.create_table(
        "certificates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", certificate_type, nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reference_title", sa.String(200), nullable=True),
        sa.Column("criteria_json", postgresql.JSONB, nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verification_code", sa.String(64), nullable=False, unique=True),
        sa.Column("content_hash", sa.String(128), nullable=True),
        sa.Column("allow_public_name", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_certificates_owner_user_id", "certificates", ["owner_user_id"])
    op.create_index("ix_certificates_verification_code", "certificates", ["verification_code"])


def downgrade() -> None:
    op.drop_table("certificates")
    op.drop_table("user_leaderboard_optouts")
    op.drop_table("org_leaderboard_settings")
    op.drop_table("challenge_progress")
    op.drop_table("challenges")
    op.drop_table("levels")
    op.drop_table("streaks")
    op.drop_table("user_badges")
    op.drop_table("badges")
    op.drop_table("point_ledger")
    certificate_type = postgresql.ENUM(name="certificate_type")
    certificate_type.drop(op.get_bind(), checkfirst=True)
    point_reason = postgresql.ENUM(name="point_reason")
    point_reason.drop(op.get_bind(), checkfirst=True)