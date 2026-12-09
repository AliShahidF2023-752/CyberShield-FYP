"""add issued_token_hash to browser_enrollments

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-10 03:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b2c3d4e5f6a7'
down_revision: str | None = 'a1b2c3d4e5f6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'browser_enrollments',
        sa.Column('issued_token_hash', sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('browser_enrollments', 'issued_token_hash')