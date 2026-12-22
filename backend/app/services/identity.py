"""Identity service (N1 — direction update Part 3).

Implements the global-identity flows on top of the ``users`` / ``memberships``
/ ``platform_roles`` model:

- individual self-registration with email verification
- organisation registration (creates company + first admin)
- invitation acceptance (manager / employee / existing-account link)
- leaving an organisation (personal account + personal data preserved)
- context switching (personal workspace vs an organisation) — audited
- TOTP MFA setup + challenge (pyotp), encrypted secret, hashed recovery codes

The old ``user_accounts``-based :mod:`app.services.auth` flow is left intact so
every existing login / RBAC test keeps passing; this service is the new path
used by the personal portal and registration screens.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pyotp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.company import Company

if TYPE_CHECKING:
    from app.models.user_account import UserRole
from app.models.identity import (
    Membership,
    MembershipRole,
    MembershipStatus,
    User,
    UserStatus,
)
from app.models.refresh_session import RefreshSession


class IdentityError(Exception):
    """Raised on identity-flow failures. Message is generic by default."""

    def __init__(self, message: str = "Request could not be completed") -> None:
        self.message = message
        super().__init__(self.message)


class EmailAlreadyRegisteredError(IdentityError):
    def __init__(self) -> None:
        super().__init__("Could not complete registration")


# ---------------------------------------------------------------------------
# Email verification tokens (stored hashed, single-use, 24h expiry)
# ---------------------------------------------------------------------------


async def _store_verification_token(
    session: AsyncSession, user_id: uuid.UUID, *, hours: int = 24
) -> str:
    """Create a single-use email-verification token; returns the raw token."""
    from app.models.password_reset import PasswordResetToken

    raw = generate_refresh_token()
    session.add(
        PasswordResetToken(
            user_id=user_id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=hours),
            used=False,
        )
    )
    await session.flush()
    return raw


# ---------------------------------------------------------------------------
# Individual self-registration
# ---------------------------------------------------------------------------


async def register_individual(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
) -> tuple[User, str]:
    """Create a global individual account (no organisation).

    Returns ``(user, verification_token)``. The account starts in
    ``pending_verification``; it cannot sign in until the token is confirmed.
    Raises :class:`EmailAlreadyRegisteredError` if the email is taken (the caller
    maps this to a generic response to avoid enumeration).
    """
    email_lower = email.lower()
    existing = await session.execute(select(User).where(User.email_lower == email_lower))
    if existing.scalar_one_or_none() is not None:
        raise EmailAlreadyRegisteredError()

    user = User(
        email=email,
        email_lower=email_lower,
        display_name=display_name,
        password_hash=hash_password(password),
        status=UserStatus.PENDING_VERIFICATION,
        mfa_enabled=False,
    )
    session.add(user)
    await session.flush()

    # Migration adapter: personal-scope tables (resilience_cases, twin_evidence,
    # gamification, incidents, scenarios, assessments, toolkit, learning, study)
    # carry a FK to user_accounts.id. New identity users live in `users`, so we
    # create an inert shadow user_accounts row with the SAME uuid (company_id =
    # the personal-context sentinel UUID(int=0)) so those FKs are satisfied
    # without changing any schema. The identity model stays the source of truth
    # for auth; the shadow row only satisfies the legacy FK constraint.
    await _ensure_shadow_user_account(session, user)

    token = await _store_verification_token(session, user.id)
    await session.commit()
    return user, token


async def _ensure_shadow_user_account(
    session: AsyncSession,
    user: User,
    *,
    company_id: uuid.UUID | None = None,
    role: UserRole | None = None,
) -> None:
    """Create an inert user_accounts shadow row for a new identity user.

    Idempotent: does nothing if a row with this id already exists. The shadow
    row satisfies the legacy ``user_accounts.id`` foreign keys on personal-scope
    tables; authentication still goes through the identity model. ``company_id``
    defaults to the personal-context sentinel UUID(int=0); pass the real company
    id for org-admin / invited-member accounts.
    """
    from app.models.user_account import UserAccount, UserRole

    existing = await session.execute(select(UserAccount).where(UserAccount.id == user.id))
    if existing.scalar_one_or_none() is not None:
        return

    if role is None:
        role = UserRole.EMPLOYEE
    shadow = UserAccount(
        id=user.id,
        company_id=(company_id if company_id is not None else uuid.UUID(int=0)),
        role=role,
        name=user.display_name,
        email=user.email,
        password_hash=user.password_hash,
        active=True,
    )
    session.add(shadow)
    await session.flush()


async def verify_email(session: AsyncSession, *, raw_token: str) -> User | None:
    """Confirm an email-verification token. Returns the user or None if invalid."""
    from app.models.password_reset import PasswordResetToken

    token_hash = hash_token(raw_token)
    result = await session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used.is_(False),
            PasswordResetToken.expires_at > datetime.now(UTC),
        )
    )
    reset = result.scalar_one_or_none()
    if reset is None:
        return None

    user_result = await session.execute(select(User).where(User.id == reset.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        return None

    reset.used = True
    if user.status == UserStatus.PENDING_VERIFICATION:
        user.status = UserStatus.ACTIVE
        user.email_verified_at = datetime.now(UTC)
    await session.commit()
    return user


# ---------------------------------------------------------------------------
# Organisation registration (company + first admin)
# ---------------------------------------------------------------------------


async def register_organisation(
    session: AsyncSession,
    *,
    company_name: str,
    admin_email: str,
    admin_password: str,
    admin_name: str,
    country: str = "PK",
    timezone: str = "Asia/Karachi",
    approved_domains: list[str] | None = None,
    members_visibility: str = "aggregate_only",
    k_threshold: int = 5,
    initial_department: str = "General",
) -> tuple[Company, User, Membership, str]:
    """Create a company, initial settings/department, and its first company_admin.

    The admin gets a global ``User`` (verified immediately — org registration
    is an authorised flow) plus an active ``Membership`` with COMPANY_ADMIN.
    Returns ``(company, user, membership, verification_token)``.
    """
    email_lower = admin_email.lower()
    existing = await session.execute(select(User).where(User.email_lower == email_lower))
    if existing.scalar_one_or_none() is not None:
        raise EmailAlreadyRegisteredError()

    # Derive a unique slug from the company name.
    import re

    base_slug = re.sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-") or "org"
    slug = base_slug
    suffix = 2
    while True:
        clash = await session.execute(select(Company).where(Company.slug == slug))
        if clash.scalar_one_or_none() is None:
            break
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    clean_domains = [d.strip().lower() for d in (approved_domains or []) if d and d.strip()]

    company = Company(
        name=company_name,
        slug=slug,
        country=country,
        timezone=timezone,
        approved_email_domains_json=clean_domains,
        active=True,
    )
    session.add(company)
    await session.flush()

    user = User(
        email=admin_email,
        email_lower=email_lower,
        display_name=admin_name,
        password_hash=hash_password(admin_password),
        status=UserStatus.ACTIVE,
        email_verified_at=datetime.now(UTC),
        mfa_enabled=False,
    )
    session.add(user)
    await session.flush()

    # Migration adapter: inert shadow user_accounts row (same uuid) so the legacy
    # FK on personal-scope tables is satisfied. Org admin -> real company + admin role.
    from app.models.user_account import UserRole as _LegacyUserRole

    await _ensure_shadow_user_account(
        session, user, company_id=company.id, role=_LegacyUserRole.COMPANY_ADMIN
    )

    membership = Membership(
        user_id=user.id,
        company_id=company.id,
        role=MembershipRole.COMPANY_ADMIN,
        status=MembershipStatus.ACTIVE,
        joined_at=datetime.now(UTC),
    )
    session.add(membership)
    await session.flush()

    # Create initial versioned CompanySettings and starter Department so org config
    # and team/employee provisioning work immediately after registration.
    from app.models.company_settings import CompanySettings
    from app.models.department import Department

    session.add(
        CompanySettings(
            id=uuid.uuid4(),
            company_id=company.id,
            version=1,
            is_current=True,
            timezone=timezone,
            retention_days=365,
            risk_thresholds={"flag_threshold": 55},
            approval_policy={"require_dual_approval": False},
            frequency_limits={"max_campaigns_per_week": 2},
            approved_domains=clean_domains,
            extension_policy={"enforce": True, "warning_action": "block"},
            feature_flags={"browser_extension": True, "rag_assistant": True},
            members_visibility=members_visibility,
            external_lookups_enabled=False,
            security_contact_name=admin_name,
            security_contact_email=admin_email,
            reporting_links=[],
            k_threshold=k_threshold,
            changed_by=user.id,
            changed_at=datetime.now(UTC),
            change_reason="initial organisation registration",
        )
    )
    session.add(
        Department(
            company_id=company.id,
            name=initial_department.strip() or "General",
            description="Default organisation department",
            active=True,
        )
    )
    await session.flush()

    token = await _store_verification_token(session, user.id)
    await session.commit()
    return company, user, membership, token


# ---------------------------------------------------------------------------
# Invitation acceptance
# ---------------------------------------------------------------------------


async def accept_invitation(
    session: AsyncSession,
    *,
    email: str,
    company_id: uuid.UUID,
    role: MembershipRole,
    password: str | None = None,
    display_name: str | None = None,
    employee_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
) -> tuple[User, Membership]:
    """Accept an organisation invitation for ``email``.

    If a global ``User`` already exists for the email, the invitation is linked
    to it (an existing individual account can join an org). Otherwise a new
    account is created. Returns ``(user, membership)``.
    """
    email_lower = email.lower()
    result = await session.execute(select(User).where(User.email_lower == email_lower))
    user = result.scalar_one_or_none()

    if user is None:
        if password is None:
            raise IdentityError("A password is required to accept this invitation")
        user = User(
            email=email,
            email_lower=email_lower,
            display_name=display_name or email.split("@")[0],
            password_hash=hash_password(password),
            status=UserStatus.ACTIVE,
            email_verified_at=datetime.now(UTC),
            mfa_enabled=False,
        )
        session.add(user)
        await session.flush()

        # Migration adapter: inert shadow user_accounts row (same uuid) so the
        # legacy FK on personal-scope tables is satisfied for invited members.
        from app.models.user_account import UserRole as _LegacyUserRole

        _inv_role = {
            "company_admin": _LegacyUserRole.COMPANY_ADMIN,
            "department_manager": _LegacyUserRole.DEPARTMENT_MANAGER,
            "team_manager": _LegacyUserRole.TEAM_MANAGER,
        }.get(str(role.value) if hasattr(role, "value") else str(role), _LegacyUserRole.EMPLOYEE)
        await _ensure_shadow_user_account(session, user, company_id=company_id, role=_inv_role)

    # Create (or reactivate) the membership for this company.
    existing_membership = await session.execute(
        select(Membership).where(Membership.user_id == user.id, Membership.company_id == company_id)
    )
    membership = existing_membership.scalar_one_or_none()
    if membership is not None:
        membership.status = MembershipStatus.ACTIVE
        membership.role = role
        membership.joined_at = datetime.now(UTC)
        membership.left_at = None
        if employee_id is not None:
            membership.employee_id = employee_id
        if department_id is not None:
            membership.department_id = department_id
    else:
        membership = Membership(
            user_id=user.id,
            company_id=company_id,
            role=role,
            status=MembershipStatus.ACTIVE,
            employee_id=employee_id,
            department_id=department_id,
            joined_at=datetime.now(UTC),
        )
        session.add(membership)

    await session.flush()
    await session.commit()
    return user, membership


# ---------------------------------------------------------------------------
# Leaving an organisation
# ---------------------------------------------------------------------------


async def leave_organisation(
    session: AsyncSession, *, user_id: uuid.UUID, company_id: uuid.UUID
) -> None:
    """Mark an ACTIVE membership as ``left``. Personal account + personal data
    are preserved; org-origin data stays with the organisation per retention.

    Only an ACTIVE membership can be left — leaving an already-LEFT (or
    suspended/pending) membership raises IdentityError so the endpoint returns
    404 rather than silently re-marking it.
    """
    result = await session.execute(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.company_id == company_id,
            Membership.status == MembershipStatus.ACTIVE,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise IdentityError("No active membership found for this organisation")
    membership.status = MembershipStatus.LEFT
    membership.left_at = datetime.now(UTC)
    await session.commit()


# ---------------------------------------------------------------------------
# Authentication against the new model + context switching
# ---------------------------------------------------------------------------


class IdentityAuthResult:
    def __init__(
        self,
        access_token: str,
        refresh_token: str,
        user: User,
        membership: Membership | None,
        redirect: str,
        mfa_required: bool = False,
    ) -> None:
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.user = user
        self.membership = membership
        self.redirect = redirect
        # N-9: True when the password was correct but the account has MFA on —
        # the caller must then collect a TOTP/recovery code before issuing tokens.
        self.mfa_required = mfa_required


async def authenticate_identity(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    company_id: uuid.UUID | None = None,
) -> IdentityAuthResult:
    """Authenticate a global user and issue tokens for a chosen context.

    ``company_id=None`` -> personal context (no org claims).
    ``company_id=<id>`` -> org context for that membership (must be active).
    Raises :class:`IdentityError` on bad credentials / locked / unverified.
    """
    now = datetime.now(UTC)
    result = await session.execute(select(User).where(User.email_lower == email.lower()))
    user = result.scalar_one_or_none()

    if user is None:
        raise IdentityError()
    if user.status == UserStatus.PENDING_VERIFICATION:
        raise IdentityError()
    if user.status in (UserStatus.SUSPENDED, UserStatus.DELETED):
        raise IdentityError()
    if user.locked_until and user.locked_until > now:
        raise IdentityError()
    if not verify_password(user.password_hash, password):
        user.failed_login_count = (user.failed_login_count or 0) + 1
        await session.commit()
        raise IdentityError()

    # N-9: password correct — if MFA is enabled, stop here and require a
    # TOTP/recovery code before any tokens are issued.
    if user.mfa_enabled and user.mfa_secret_enc:
        return IdentityAuthResult(
            access_token="",  # nosec B106 - empty token signals MFA challenge required
            refresh_token="",  # nosec B106 - empty token signals MFA challenge required
            user=user,
            membership=None,
            redirect="",
            mfa_required=True,
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now

    membership: Membership | None = None
    if company_id is not None:
        m_result = await session.execute(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.company_id == company_id,
                Membership.status == MembershipStatus.ACTIVE,
            )
        )
        membership = m_result.scalar_one_or_none()
        if membership is None:
            raise IdentityError()

    # Build the access token with context claims.
    access_token = create_access_token(
        user_id=user.id,
        role=(membership.role.value if membership else "employee"),
        company_id=(membership.company_id if membership else uuid.UUID(int=0)),
        department_id=(membership.department_id if membership else None),
        team_scope=(membership.role == MembershipRole.TEAM_MANAGER if membership else False),
        ctx=("org" if membership else "personal"),
        membership_id=(membership.id if membership else None),
    )

    refresh_raw = generate_refresh_token()
    session.add(
        RefreshSession(
            company_id=(membership.company_id if membership else user.id),
            user_id=user.id,
            token_hash=hash_token(refresh_raw),
            family_id=uuid.uuid4(),
            expires_at=now + timedelta(days=7),
        )
    )
    await session.commit()

    redirect = "/my/dashboard" if membership is None else _home_for_role(membership.role)
    return IdentityAuthResult(access_token, refresh_raw, user, membership, redirect)


def _home_for_role(role: MembershipRole) -> str:
    return {
        MembershipRole.COMPANY_ADMIN: "/admin/dashboard",
        MembershipRole.DEPARTMENT_MANAGER: "/department/dashboard",
        MembershipRole.TEAM_MANAGER: "/team/dashboard",
        MembershipRole.EMPLOYEE: "/my/dashboard",
    }.get(role, "/my/dashboard")


async def switch_context(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    company_id: uuid.UUID | None,
) -> str:
    """Issue a new access token for a different context (personal or an org).

    The switch is audited by the caller. Returns the new access token.
    Raises :class:`IdentityError` if the user has no active membership for the
    requested org (or the org context is requested without a company_id).
    """
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or user.status != UserStatus.ACTIVE:
        raise IdentityError()

    membership: Membership | None = None
    if company_id is not None:
        m_result = await session.execute(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.company_id == company_id,
                Membership.status == MembershipStatus.ACTIVE,
            )
        )
        membership = m_result.scalar_one_or_none()
        if membership is None:
            raise IdentityError()

    return create_access_token(
        user_id=user.id,
        role=(membership.role.value if membership else "employee"),
        company_id=(membership.company_id if membership else uuid.UUID(int=0)),
        department_id=(membership.department_id if membership else None),
        team_scope=(membership.role == MembershipRole.TEAM_MANAGER if membership else False),
        ctx=("org" if membership else "personal"),
        membership_id=(membership.id if membership else None),
    )


# ---------------------------------------------------------------------------
# TOTP MFA
# ---------------------------------------------------------------------------


def generate_mfa_secret() -> str:
    """Generate a new base32 TOTP secret (160-bit, pyotp default)."""
    return pyotp.random_base32()


def mfa_provisioning_uri(secret: str, email: str, issuer: str = "CyberShield") -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_mfa_token(secret: str, token: str, *, valid_window: int = 1) -> bool:
    """Verify a TOTP code against the secret. ``valid_window`` allows clock drift."""
    try:
        return pyotp.TOTP(secret).verify(token, valid_window=valid_window)
    except Exception:
        return False


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate single-use recovery codes (returned once, stored hashed)."""
    return [secrets.token_hex(5) for _ in range(count)]


# ---------------------------------------------------------------------------
# N-9 MFA persistence: enable / disable / login challenge
# ---------------------------------------------------------------------------


def _encrypt_mfa_secret(secret: str) -> bytes:
    from app.core.crypto import encrypt_url

    return encrypt_url(secret)


def _decrypt_mfa_secret(encrypted: bytes) -> str:
    from app.core.crypto import decrypt_url

    return decrypt_url(encrypted)


async def enable_mfa(
    session: AsyncSession,
    *,
    user: User,
    secret: str,
    recovery_codes: list[str],
) -> User:
    """Persist the encrypted TOTP secret + hashed recovery codes and flip
    ``mfa_enabled``. Called only after the client has proven possession of a
    valid code (the enable endpoint verifies first)."""
    from app.core.security import hash_token

    user.mfa_secret_enc = _encrypt_mfa_secret(secret)
    user.mfa_recovery_hashes = [hash_token(c) for c in recovery_codes]
    user.mfa_enabled = True
    await session.flush()
    return user


async def disable_mfa(session: AsyncSession, *, user: User) -> User:
    """Turn MFA off and clear the stored secret + recovery hashes."""
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    user.mfa_recovery_hashes = None
    await session.flush()
    return user


async def check_mfa_challenge(
    session: AsyncSession,
    *,
    user: User,
    token: str,
) -> bool:
    """Verify a login-time MFA token: a TOTP code against the stored secret,
    or a single-use recovery code (consumed on success). Returns True when the
    challenge is satisfied."""
    from app.core.security import hash_token

    if not user.mfa_enabled or not user.mfa_secret_enc:
        return False

    # 1) TOTP code.
    try:
        secret = _decrypt_mfa_secret(user.mfa_secret_enc)
    except Exception:
        return False
    if verify_mfa_token(secret, token):
        return True

    # 2) Recovery code (single-use: remove the matching hash).
    hashes = list(user.mfa_recovery_hashes or [])
    token_hash = hash_token(token)
    if token_hash in hashes:
        hashes.remove(token_hash)
        user.mfa_recovery_hashes = hashes or None
        await session.flush()
        return True

    return False
