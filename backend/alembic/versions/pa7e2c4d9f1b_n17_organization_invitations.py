"""Add tenant-scoped single-use organisation invitations.

Revision ID: pa7e2c4d9f1b
Revises: ng5b1d3f8c2a
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "pa7e2c4d9f1b"
down_revision: str | None = "ng5b1d3f8c2a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organization_invitations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("email_lower", sa.String(length=254), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("employee_id", sa.UUID(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invited_by", sa.UUID(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_organization_invitations_token"),
    )
    op.create_index(
        "ix_organization_invitations_email",
        "organization_invitations",
        ["company_id", "email_lower"],
    )
    op.create_index(
        "ix_organization_invitations_company_id",
        "organization_invitations",
        ["company_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_organization_invitations_email",
        table_name="organization_invitations",
    )
    op.drop_index(
        "ix_organization_invitations_company_id",
        table_name="organization_invitations",
    )
    op.drop_table("organization_invitations")
