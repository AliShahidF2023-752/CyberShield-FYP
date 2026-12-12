"""n1_identity_users_memberships

N1 direction update (Part 3): global identity model.

Creates users, memberships, platform_roles, legacy_user_map, share_grants;
adds employees.user_id; backfills users + memberships from the existing
user_accounts table (data-preserving, reversible). Old user_accounts table is
NOT dropped — it stays for compatibility during the transition.

Revision ID: n1a3f5c7d9e2
Revises: b2c3d4e5f6a7
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "n1a3f5c7d9e2"
down_revision: str | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- Enum types -------------------------------------------------------
    user_status = sa.Enum(
        "pending_verification", "active", "suspended", "deleted",
        name="user_status",
    )
    membership_role = sa.Enum(
        "company_admin", "department_manager", "team_manager", "employee",
        name="membership_role",
    )
    membership_status = sa.Enum(
        "invited", "active", "suspended", "left", name="membership_status",
    )
    platform_role = sa.Enum("super_admin", name="platform_role")

    # --- users ------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("email_lower", sa.String(254), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("locale", sa.String(10), nullable=False, server_default="en"),
        sa.Column("status", user_status, nullable=False, server_default="active"),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("email_lower", name="uq_users_email_lower"),
    )
    op.create_index(op.f("ix_users_email_lower"), "users", ["email_lower"], unique=True)

    # --- memberships ------------------------------------------------------
    op.create_table(
        "memberships",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", UUID(as_uuid=True),
            sa.ForeignKey("users.id"), nullable=False,
        ),
        sa.Column(
            "company_id", UUID(as_uuid=True),
            sa.ForeignKey("companies.id"), nullable=False,
        ),
        sa.Column("role", membership_role, nullable=False),
        sa.Column("department_id", UUID(as_uuid=True), nullable=True),
        sa.Column("team_manager_id", UUID(as_uuid=True), nullable=True),
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("status", membership_status, nullable=False, server_default="active"),
        sa.Column("consent_policy_version", sa.String(50), nullable=True),
        sa.Column("consent_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.UniqueConstraint("user_id", "company_id", name="uq_membership_user_company"),
    )
    op.create_index(op.f("ix_memberships_user_id"), "memberships", ["user_id"])
    op.create_index(op.f("ix_memberships_company_id"), "memberships", ["company_id"])
    op.create_index(op.f("ix_memberships_department_id"), "memberships", ["department_id"])
    op.create_index(op.f("ix_memberships_employee_id"), "memberships", ["employee_id"])

    # --- platform_roles ---------------------------------------------------
    op.create_table(
        "platform_roles",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("role", platform_role, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.UniqueConstraint("user_id", "role", name="uq_platform_role_user_role"),
    )
    op.create_index(op.f("ix_platform_roles_user_id"), "platform_roles", ["user_id"])

    # --- legacy_user_map --------------------------------------------------
    op.create_table(
        "legacy_user_map",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("legacy_user_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("legacy_company_id", UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        op.f("ix_legacy_user_map_legacy_user_account_id"),
        "legacy_user_map",
        ["legacy_user_account_id"],
    )

    # --- share_grants -----------------------------------------------------
    op.create_table(
        "share_grants",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("item_type", sa.String(50), nullable=False),
        sa.Column("item_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "company_id", UUID(as_uuid=True), sa.ForeignKey("companies.id"), nullable=True
        ),
        sa.Column("shared_with_user_id", UUID(as_uuid=True), nullable=True),
        sa.Column("shared_with_role", sa.String(50), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
    )
    op.create_index(op.f("ix_share_grants_owner_user_id"), "share_grants", ["owner_user_id"])
    op.create_index(op.f("ix_share_grants_company_id"), "share_grants", ["company_id"])

    # --- employees.user_id ------------------------------------------------
    op.add_column("employees", sa.Column("user_id", UUID(as_uuid=True), nullable=True))
    op.create_index(op.f("ix_employees_user_id"), "employees", ["user_id"])
    op.create_foreign_key(
        "fk_employees_user_id_users", "employees", "users", ["user_id"], ["id"]
    )

    # --- Backfill: users + memberships + legacy map from user_accounts ----
    # Data-preserving: every existing user_accounts row becomes a users row
    # (same id where possible) plus one active membership for its company.
    op.execute(
        """
        INSERT INTO users (id, email, email_lower, display_name, password_hash,
                           status, mfa_enabled, failed_login_count, last_login_at,
                           locked_until, created_at, updated_at)
        SELECT ua.id,
               ua.email,
               lower(ua.email),
               ua.name,
               ua.password_hash,
               CASE WHEN ua.active THEN 'active' ELSE 'suspended' END::user_status,
               false,
               COALESCE(ua.failed_login_count, 0),
               ua.last_login_at,
               ua.locked_until,
               ua.created_at,
               ua.updated_at
        FROM user_accounts ua
        ON CONFLICT (email_lower) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO memberships (id, user_id, company_id, role, department_id,
                                 status, joined_at, created_at, updated_at)
        SELECT gen_random_uuid(),
               ua.id,
               ua.company_id,
               lower(ua.role::text)::membership_role,
               ua.department_id,
               CASE WHEN ua.active THEN 'active' ELSE 'suspended' END::membership_status,
               ua.created_at,
               ua.created_at,
               ua.updated_at
        FROM user_accounts ua
        ON CONFLICT (user_id, company_id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO legacy_user_map (id, legacy_user_account_id, user_id, legacy_company_id)
        SELECT gen_random_uuid(), ua.id, ua.id, ua.company_id
        FROM user_accounts ua
        ON CONFLICT DO NOTHING
        """
    )
    # Super admins: user_accounts with role super_admin get a platform_roles row.
    op.execute(
        """
        INSERT INTO platform_roles (id, user_id, role, created_at, updated_at)
        SELECT gen_random_uuid(), ua.id, 'super_admin'::platform_role,
               ua.created_at, ua.updated_at
        FROM user_accounts ua
        WHERE lower(ua.role::text) = 'super_admin'
        ON CONFLICT DO NOTHING
        """
    )
    # Link roster entries to their login account so org-level reporting
    # (employees.user_id -> users -> twin_snapshots) has data. Match on email
    # within the same company (user_accounts has a unique (company_id, email)).
    op.execute(
        """
        UPDATE employees e
        SET user_id = ua.id
        FROM user_accounts ua
        WHERE ua.email = e.email
          AND ua.company_id = e.company_id
          AND e.user_id IS NULL
        """
    )


def downgrade() -> None:
    # Reverse order. Drop the employees.user_id FK + column FIRST (it references
    # users), then the new tables, then the enum types. user_accounts is never
    # touched (data-preserving rollback).
    op.execute("ALTER TABLE employees DROP CONSTRAINT IF EXISTS fk_employees_user_id_users")
    op.drop_index(op.f("ix_employees_user_id"), table_name="employees", if_exists=True)
    op.drop_column("employees", "user_id")
    # DROP TABLE removes each table's own indexes automatically.
    op.execute("DROP TABLE IF EXISTS platform_roles")
    op.execute("DROP TABLE IF EXISTS legacy_user_map")
    op.execute("DROP TABLE IF EXISTS share_grants")
    op.execute("DROP TABLE IF EXISTS memberships")
    op.execute("DROP TABLE IF EXISTS users")
    # Drop enum types last.
    sa.Enum(name="platform_role").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="membership_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="membership_role").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="user_status").drop(op.get_bind(), checkfirst=True)
