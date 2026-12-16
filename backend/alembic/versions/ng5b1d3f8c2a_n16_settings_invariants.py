"""Enforce versioned company-settings invariants.

Revision ID: ng5b1d3f8c2a
Revises: nf4a9c2e7b1
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "ng5b1d3f8c2a"
down_revision: str | None = "nf4a9c2e7b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Prevent duplicate versions and multiple current rows per company."""
    op.create_unique_constraint(
        "uq_company_settings_version",
        "company_settings",
        ["company_id", "version"],
    )
    op.create_index(
        "uq_company_settings_current",
        "company_settings",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
    )


def downgrade() -> None:
    """Remove the database-level version invariants."""
    op.drop_index("uq_company_settings_current", table_name="company_settings")
    op.drop_constraint(
        "uq_company_settings_version",
        "company_settings",
        type_="unique",
    )
