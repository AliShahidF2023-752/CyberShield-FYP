"""Add an explicit queued state for capped training assignments.

Revision ID: rb9c4e6f1a3d
Revises: qb8f3d5e1a2c
"""

from collections.abc import Sequence

from alembic import op

revision: str = "rb9c4e6f1a3d"
down_revision: str | None = "qb8f3d5e1a2c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE assignment_status ADD VALUE IF NOT EXISTS 'QUEUED'")


def downgrade() -> None:
    # PostgreSQL cannot remove an enum value in-place. Convert any queued
    # rows, rebuild the enum, and restore the original four-value type.
    op.execute("UPDATE training_assignments SET status = 'ASSIGNED' WHERE status = 'QUEUED'")
    op.execute(
        "ALTER TABLE training_assignments ALTER COLUMN status TYPE text " "USING status::text"
    )
    op.execute("DROP TYPE assignment_status")
    op.execute(
        "CREATE TYPE assignment_status AS ENUM ('ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'OVERDUE')"
    )
    op.execute(
        "ALTER TABLE training_assignments ALTER COLUMN status TYPE assignment_status "
        "USING status::assignment_status"
    )
