"""Do not assign study arms before consent.

Revision ID: qb8f3d5e1a2c
Revises: pa7e2c4d9f1b
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "qb8f3d5e1a2c"
down_revision: str | None = "pa7e2c4d9f1b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE study_participants SET arm = NULL " "WHERE consent_status = 'NOT_CONSENTED'")
    op.alter_column(
        "study_participants",
        "arm",
        existing_type=sa.Enum("control", "treatment", name="study_arm"),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("UPDATE study_participants SET arm = 'control' WHERE arm IS NULL")
    op.alter_column(
        "study_participants",
        "arm",
        existing_type=sa.Enum("control", "treatment", name="study_arm"),
        nullable=False,
    )
