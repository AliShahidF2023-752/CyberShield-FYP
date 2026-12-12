"""Global identity models (N1 — direction update Part 3).

CyberShield is moving from "one user_accounts row = one company" to a global
identity model:

- ``User``: a single global account (email unique case-insensitive across the
  whole platform). May belong to zero, one or many organisations.
- ``Membership``: the link between a User and a Company (role, department,
  status, consent). A user can be a member of several organisations with
  different roles.
- ``PlatformRole``: platform-level roles (currently only ``super_admin``).
- ``LegacyUserMap``: preserves the old ``user_accounts.id`` -> ``users.id``
  mapping so existing data (refresh sessions, audit logs, employees roster)
  keeps working during and after the migration.
- ``ShareGrant``: the ONLY way an organisation can see a personal item
  (direction rule N-1). Per-item, revocable, audited.

The old ``user_accounts`` table is kept (not dropped) for compatibility; the
migration backfills ``users`` + ``memberships`` from it and records the mapping.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSON, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UserStatus(str, enum.Enum):
    """Lifecycle status of a global user account."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class MembershipRole(str, enum.Enum):
    """Role a user holds WITHIN an organisation (membership scope)."""

    COMPANY_ADMIN = "company_admin"
    DEPARTMENT_MANAGER = "department_manager"
    TEAM_MANAGER = "team_manager"
    EMPLOYEE = "employee"


class MembershipStatus(str, enum.Enum):
    """Lifecycle status of a membership (user x company)."""

    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    LEFT = "left"


class PlatformRole(str, enum.Enum):
    """Platform-level role (cross-organisation)."""

    SUPER_ADMIN = "super_admin"


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Global identity. Email is unique case-insensitive across the platform."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email_lower", name="uq_users_email_lower"),)

    email: Mapped[str] = mapped_column(String(254), nullable=False)
    # Lowercased email for case-insensitive uniqueness (generated in app layer).
    email_lower: Mapped[str] = mapped_column(String(254), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="en")
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status", values_callable=lambda e: [m.value for m in e]),
        default=UserStatus.ACTIVE,
        nullable=False,
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # N-9 MFA persistence (additive): the TOTP secret is stored AES-256-GCM
    # encrypted (never plaintext); recovery codes are stored only as SHA-256
    # hashes. Both NULL until the user completes MFA enablement.
    mfa_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    mfa_recovery_hashes: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Membership(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Link between a global User and a Company (one row per user x company)."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_membership_user_company"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    role: Mapped[MembershipRole] = mapped_column(
        Enum(
            MembershipRole,
            name="membership_role",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    team_manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Link to the employees roster row this membership claims (nullable).
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    status: Mapped[MembershipStatus] = mapped_column(
        Enum(
            MembershipStatus,
            name="membership_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        default=MembershipStatus.ACTIVE,
        nullable=False,
    )
    consent_policy_version: Mapped[str | None] = mapped_column(String(50))
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlatformRoleRow(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Platform-level role assignment (super_admin). Separate table named
    PlatformRoleRow to avoid clashing with the PlatformRole enum."""

    __tablename__ = "platform_roles"
    __table_args__ = (UniqueConstraint("user_id", "role", name="uq_platform_role_user_role"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    role: Mapped[PlatformRole] = mapped_column(
        Enum(PlatformRole, name="platform_role", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )


class LegacyUserMap(Base, UUIDPrimaryKeyMixin):
    """Maps an old user_accounts.id to the new users.id (data-preserving migration)."""

    __tablename__ = "legacy_user_map"

    legacy_user_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    # Original company this account belonged to (for backfill reference).
    legacy_company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class ShareGrant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Explicit, per-item, revocable grant allowing an organisation to see a
    personal item (direction rule N-1). The ONLY path from personal to org data.
    """

    __tablename__ = "share_grants"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    item_type: Mapped[str] = mapped_column(String(50), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # Shared with a company (+ optional role filter) or a specific user.
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), index=True
    )
    shared_with_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    shared_with_role: Mapped[str | None] = mapped_column(String(50))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Free-form metadata about what is being shared (never the raw content).
    metadata_json: Mapped[dict | None] = mapped_column(JSONB)
