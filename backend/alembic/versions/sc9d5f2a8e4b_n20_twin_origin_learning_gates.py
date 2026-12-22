"""Scope Twin snapshots by origin and gate lesson completion.

Revision ID: sc9d5f2a8e4b
Revises: rb9c4e6f1a3d
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "sc9d5f2a8e4b"
down_revision: str | None = "rb9c4e6f1a3d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Twin snapshots remember which origin they were computed for.
    op.add_column(
        "twin_snapshots",
        sa.Column("origin", sa.String(length=64), nullable=False, server_default="personal"),
    )
    op.create_index(
        "ix_twin_snapshots_owner_origin_taken",
        "twin_snapshots",
        ["owner_user_id", "origin", "taken_at"],
        unique=False,
    )

    # 2. Normalize legacy bare "org" evidence to the scoped "org:<company_id>"
    #    origin so org-context data is attributable to one organisation only.
    op.execute(
        """
        UPDATE twin_evidence AS e
        SET origin = 'org:' || ua.company_id::text
        FROM user_accounts AS ua
        WHERE e.owner_user_id = ua.id
          AND e.origin = 'org'
          AND ua.company_id IS NOT NULL
        """
    )

    # 3. Lesson completion is gated server-side on passing the knowledge check.
    op.add_column(
        "lesson_progress",
        sa.Column(
            "knowledge_check_passed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "lesson_progress",
        sa.Column("knowledge_check_score", sa.SmallInteger(), nullable=True),
    )
    op.add_column(
        "lesson_progress",
        sa.Column("knowledge_check_passed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("lesson_progress", "knowledge_check_passed_at")
    op.drop_column("lesson_progress", "knowledge_check_score")
    op.drop_column("lesson_progress", "knowledge_check_passed")
    op.execute(
        """
        UPDATE twin_evidence
        SET origin = 'org'
        WHERE origin LIKE 'org:%'
        """
    )
    op.drop_index("ix_twin_snapshots_owner_origin_taken", table_name="twin_snapshots")
    op.drop_column("twin_snapshots", "origin")
