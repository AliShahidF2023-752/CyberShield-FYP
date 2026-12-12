"""N-9 MFA persistence: store the encrypted TOTP secret + hashed recovery codes
on enable, and require a TOTP (or recovery) code at login when mfa_enabled.

Additive + reversible: new columns on users (mfa_secret_enc, mfa_recovery_hashes)
and a new mfa_challenge token state. Old clients that never enable MFA are
unaffected (mfa_enabled defaults False).

Revision ID: ne3f8a2c1d9b
Revises: nd2e6f1b8a4c
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlalchemy.dialects.postgresql
from alembic import op

revision: str = "ne3f8a2c1d9b"
down_revision: str | None = "nd2e6f1b8a4c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Encrypted TOTP secret (AES-256-GCM, same key as URL encryption) + the
    # SHA-256 hashes of the single-use recovery codes. Both nullable: a user
    # who never enables MFA has neither, and mfa_enabled stays False.
    op.add_column("users", sa.Column("mfa_secret_enc", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("mfa_recovery_hashes", sa.dialects.postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "mfa_recovery_hashes")
    op.drop_column("users", "mfa_secret_enc")