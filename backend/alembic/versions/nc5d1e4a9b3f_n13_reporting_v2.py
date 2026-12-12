"""N13 — Reporting V2: add individual_v2 and organisation_v2 report types.

Revision: nb2c7d0e3f8a (N12 platform admin head).

The existing 8 report types are kept for compatibility (spec: "alongside the
existing 8"). Two new types are added to the report_type enum.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "nc5d1e4a9b3f"
down_revision = "nb2c7d0e3f8a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add the two new enum values to report_type. PostgreSQL requires the type
    # to exist; ADD VALUE IF NOT EXISTS is safe and idempotent. Labels are
    # UPPERCASE to match how the initial migration created this enum (and the
    # rest of the schema) — DECISIONS.md #15.
    op.execute("ALTER TYPE report_type ADD VALUE IF NOT EXISTS 'INDIVIDUAL_V2'")
    op.execute("ALTER TYPE report_type ADD VALUE IF NOT EXISTS 'ORGANISATION_V2'")


def downgrade() -> None:
    # PostgreSQL cannot drop enum values. Keep them for forward compatibility;
    # the service simply will not generate them. (Recorded in DECISIONS.md.)
    pass