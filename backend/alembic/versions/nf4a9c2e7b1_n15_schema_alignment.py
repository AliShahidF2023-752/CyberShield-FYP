"""Align historical nullable timestamps and equivalent unique indexes.

Revision ID: nf4a9c2e7b1
Revises: ne3f8a2c1d9b
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlalchemy.dialects.postgresql

from alembic import op

revision: str = "nf4a9c2e7b1"
down_revision: str | None = "ne3f8a2c1d9b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_TIMESTAMP_TABLES = (
    "badges",
    "case_analyses",
    "case_artifacts",
    "case_defense",
    "case_practice_sessions",
    "case_recommendations",
    "case_twin_updates",
    "certificates",
    "challenge_progress",
    "challenges",
    "checklist_progress",
    "content_review_items",
    "incident_playbooks",
    "incident_reports",
    "levels",
    "org_leaderboard_settings",
    "platform_ai_config",
    "platform_plans",
    "platform_security_settings",
    "platform_subscriptions",
    "resilience_cases",
    "scenario_definitions",
    "scenario_sessions",
    "streaks",
    "toolkit_runs",
    "twin_evidence",
    "user_badges",
    "user_leaderboard_optouts",
)


def upgrade() -> None:
    """Make timestamp nullability match TimestampMixin and normalize indexes."""
    timestamp = sa.DateTime(timezone=True)
    for table in _TIMESTAMP_TABLES:
        # Historical rows were created with nullable timestamp columns. The
        # server defaults ensure newly inserted rows are populated; this
        # backfills any legacy NULL before enforcing the model invariant.
        op.execute(
            sa.text(
                f'UPDATE "{table}" SET created_at = COALESCE(created_at, now()), '
                "updated_at = COALESCE(updated_at, now()) "
                "WHERE created_at IS NULL OR updated_at IS NULL"
            )
        )
        op.alter_column(table, "created_at", existing_type=timestamp, nullable=False)
        op.alter_column(table, "updated_at", existing_type=timestamp, nullable=False)

    op.alter_column(
        "company_settings",
        "reporting_links",
        existing_type=sa.JSON(),
        type_=sqlalchemy.dialects.postgresql.JSONB(),
        postgresql_using="reporting_links::jsonb",
    )

    # These columns already have unique constraints. The old migrations also
    # left redundant secondary indexes, while the ORM model now represents the
    # constraint-only form.
    for table, index_name in (
        ("badges", "ix_badges_key"),
        ("certificates", "ix_certificates_verification_code"),
        ("challenges", "ix_challenges_key"),
        ("incident_playbooks", "ix_incident_playbooks_category"),
    ):
        op.drop_index(index_name, table_name=table)

    # The current schema already has the named unique constraint; the initial
    # identity migration additionally left this redundant unique index.
    op.drop_index("ix_users_email_lower", table_name="users")


def downgrade() -> None:
    """Restore the historical schema representation."""
    op.create_index("ix_users_email_lower", "users", ["email_lower"], unique=True)

    for table, index_name in (
        ("badges", "ix_badges_key"),
        ("certificates", "ix_certificates_verification_code"),
        ("challenges", "ix_challenges_key"),
        ("incident_playbooks", "ix_incident_playbooks_category"),
    ):
        op.create_index(
            index_name,
            table,
            [
                "key"
                if table in {"badges", "challenges"}
                else "verification_code"
                if table == "certificates"
                else "category"
            ],
        )

    op.alter_column(
        "company_settings",
        "reporting_links",
        existing_type=sqlalchemy.dialects.postgresql.JSONB(),
        type_=sa.JSON(),
        postgresql_using="reporting_links::json",
    )

    timestamp = sa.DateTime(timezone=True)
    for table in _TIMESTAMP_TABLES:
        op.alter_column(table, "created_at", existing_type=timestamp, nullable=True)
        op.alter_column(table, "updated_at", existing_type=timestamp, nullable=True)
