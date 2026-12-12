"""N11 — Organisation Security Culture Intelligence settings (Part 6.6 / tie-breaks 5-6).

Adds org-culture columns to company_settings: members_visibility (privacy-preserving
default aggregate_only for NEW orgs), external_lookups_enabled (OFF by default, N-5),
security contact (email/name), reporting_links, and k_threshold (default 5).

Reversible. Existing orgs keep current behaviour via a data migration that sets
members_visibility='manager_individual' for pre-existing companies (spec tie-break 6:
migrated orgs keep manager_individual so existing flows/tests keep working).

Revision ID: na1b5c9d2e7f
Revises: n9c4e8a1b6d2
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "na1b5c9d2e7f"
down_revision = "n9c4e8a1b6d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company_settings",
        sa.Column("members_visibility", sa.String(32), nullable=False, server_default="aggregate_only"),
    )
    op.add_column(
        "company_settings",
        sa.Column("external_lookups_enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("company_settings", sa.Column("security_contact_email", sa.String(254), nullable=True))
    op.add_column("company_settings", sa.Column("security_contact_name", sa.String(120), nullable=True))
    op.add_column("company_settings", sa.Column("reporting_links", sa.JSON, nullable=False, server_default="[]"))
    op.add_column("company_settings", sa.Column("k_threshold", sa.Integer, nullable=False, server_default="5"))

    # Spec tie-break 6: migrated/existing orgs keep manager_individual behaviour.
    # The seeded demo org (acme) and any pre-existing company get manager_individual
    # so existing flows and tests keep working. New orgs created after this migration
    # default to aggregate_only (the column default).
    op.execute(
        """
        UPDATE company_settings
        SET members_visibility = 'manager_individual'
        WHERE company_id IN (SELECT id FROM companies)
        """
    )


def downgrade() -> None:
    op.drop_column("company_settings", "k_threshold")
    op.drop_column("company_settings", "reporting_links")
    op.drop_column("company_settings", "security_contact_name")
    op.drop_column("company_settings", "security_contact_email")
    op.drop_column("company_settings", "external_lookups_enabled")
    op.drop_column("company_settings", "members_visibility")