"""Auth service: login, logout, refresh token rotation, lockout enforcement.

UC-01: login/logout/refresh/lockout
UC-03: logout revokes refresh session server-side
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    generate_refresh_token,
    get_role_home,
    hash_token,
    verify_password,
)
from app.models.refresh_session import RefreshSession
from app.models.user_account import UserAccount, UserRole

if TYPE_CHECKING:
    from app.models.identity import MembershipRole


class AuthError(Exception):
    """Raised on authentication failures. Message is always generic (spec §6)."""

    def __init__(self, message: str = "Email or password is incorrect") -> None:
        self.message = message
        super().__init__(self.message)


class LockedAccountError(AuthError):
    """Raised when an account is locked (neutral message, same as wrong creds)."""

    def __init__(self) -> None:
        super().__init__("Email or password is incorrect")


class AuthResult:
    """Result of a successful authentication."""

    def __init__(
        self,
        access_token: str,
        refresh_token: str,
        user: UserAccount | _IdentityUserView,
        redirect: str = "",
        mfa_required: bool = False,
    ) -> None:
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.user = user
        self.redirect = redirect
        # N-9: True when the password was correct but the account has MFA on.
        self.mfa_required = mfa_required


class _IdentityUserView:
    """Lightweight view over an identity-model user so the legacy refresh
    endpoint can build its LoginResponse unchanged (id, email, name, role.value,
    company_id). Migration helper — the new model has no ``user_accounts`` row.
    """

    def __init__(
        self,
        id: uuid.UUID,
        email: str,
        name: str,
        role_value: str,
        company_id: uuid.UUID | None,
    ) -> None:
        self.id = id
        self.email = email
        self.name = name
        self.role = _RoleView(role_value)
        self.company_id = company_id


class _RoleView:
    """Mimics an enum member with a ``.value`` for the legacy response shape."""

    def __init__(self, value: str) -> None:
        self.value = value


def _identity_home_for_role(role: MembershipRole) -> str:
    """Map an identity MembershipRole to its dashboard home (mirrors identity.py)."""
    from app.models.identity import MembershipRole

    return {
        MembershipRole.COMPANY_ADMIN: "/admin/dashboard",
        MembershipRole.DEPARTMENT_MANAGER: "/department/dashboard",
        MembershipRole.TEAM_MANAGER: "/team/dashboard",
        MembershipRole.EMPLOYEE: "/my/dashboard",
    }.get(role, "/my/dashboard")


async def authenticate_user(
    session: AsyncSession,
    email: str,
    password: str,
    *,
    lockout_threshold: int = 5,
    lockout_window_minutes: int = 15,
) -> AuthResult:
    """Authenticate a user by email + password (UC-01).

    Raises AuthError on wrong credentials or locked account (neutral message).
    Increments failed_login_count on wrong password; locks after threshold.
    """
    now = datetime.now(UTC)

    # Fetch user by email (case-insensitive)
    result = await session.execute(select(UserAccount).where(UserAccount.email == email.lower()))
    user = result.scalar_one_or_none()

    if user is None:
        # Generic error — do not reveal whether email exists
        raise AuthError()

    # Check lockout
    if user.locked_until and user.locked_until > now:
        raise LockedAccountError()

    # Check active status
    if not user.active:
        raise AuthError()

    # Verify password
    if not verify_password(user.password_hash, password):
        # Increment failure counter
        user.failed_login_count = (user.failed_login_count or 0) + 1

        # Lock if threshold reached
        if user.failed_login_count >= lockout_threshold:
            user.locked_until = now + timedelta(minutes=lockout_window_minutes)
            user.failed_login_count = 0  # reset after locking

        await session.commit()
        raise AuthError()

    # N-9: password correct. If this account has MFA enabled in the identity
    # model (employee1-style seeded accounts map 1:1 to users.id via the
    # legacy_user_map / shadow row), stop and require a second factor.
    try:
        from app.models.identity import User
        from app.services.identity import check_mfa_challenge  # noqa: F401

        id_result = await session.execute(select(User).where(User.id == user.id))
        identity_user = id_result.scalar_one_or_none()
        if identity_user is not None and identity_user.mfa_enabled and identity_user.mfa_secret_enc:
            return AuthResult(
                access_token="",  # nosec B106 - empty token signals MFA challenge required
                refresh_token="",  # nosec B106 - empty token signals MFA challenge required
                user=user,
                mfa_required=True,
            )
    except Exception:  # pragma: no cover - never break legacy login on MFA lookup
        logging.getLogger(__name__).debug("MFA lookup skipped on legacy login", exc_info=True)

    # Successful login: reset failure counter
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    await session.commit()

    # Create access token
    access_token = create_access_token(
        user_id=user.id,
        role=user.role.value,
        company_id=user.company_id,
        department_id=user.department_id,
        team_scope=(user.role == UserRole.TEAM_MANAGER),
    )

    # Create refresh token (store hash only)
    refresh_token_raw = generate_refresh_token()
    refresh_token_hashed = hash_token(refresh_token_raw)
    refresh_session = RefreshSession(
        company_id=user.company_id,
        user_id=user.id,
        token_hash=refresh_token_hashed,
        family_id=uuid.uuid4(),
        expires_at=now + timedelta(days=7),
    )
    session.add(refresh_session)
    await session.commit()

    redirect = get_role_home(user.role.value)

    return AuthResult(
        access_token=access_token,
        refresh_token=refresh_token_raw,
        user=user,
        redirect=redirect,
    )


async def refresh_access_token(
    session: AsyncSession,
    refresh_token_raw: str,
) -> AuthResult:
    """Rotate a refresh token and issue a new access token (UC-01, UC-03).

    Implements token rotation: old token is revoked, new token issued.
    Raises AuthError if token is invalid, expired, or revoked.
    """
    now = datetime.now(UTC)
    token_hash = hash_token(refresh_token_raw)

    # Find the session
    result = await session.execute(
        select(RefreshSession).where(RefreshSession.token_hash == token_hash)
    )
    refresh_session = result.scalar_one_or_none()

    if refresh_session is None:
        raise AuthError("Invalid refresh token")

    if refresh_session.revoked_at is not None:
        # Token reuse detected: revoke this rotation family only — a stolen
        # token should not sign the user out of unrelated devices/contexts.
        if refresh_session.family_id is not None:
            family_filter = RefreshSession.family_id == refresh_session.family_id
        else:  # legacy rows predating family_id: fall back to company scope
            family_filter = (
                (RefreshSession.user_id == refresh_session.user_id)
                & (RefreshSession.company_id == refresh_session.company_id)
            )
        await session.execute(
            update(RefreshSession).where(family_filter).values(revoked_at=now)
        )
        await session.commit()
        raise AuthError("Refresh token has been revoked")

    if refresh_session.expires_at < now:
        raise AuthError("Refresh token has expired")

    # Rotate: revoke old token, create new one
    refresh_session.revoked_at = now
    refresh_session.last_used_at = now

    new_refresh_raw = generate_refresh_token()
    new_refresh_hashed = hash_token(new_refresh_raw)
    new_session = RefreshSession(
        company_id=refresh_session.company_id,
        user_id=refresh_session.user_id,
        token_hash=new_refresh_hashed,
        family_id=refresh_session.family_id or uuid.uuid4(),
        expires_at=now + timedelta(days=7),
    )
    session.add(new_session)

    # Fetch user for access token. Migration fallback: the refresh session may
    # belong to the NEW global identity model (users) rather than legacy
    # user_accounts — look up the User model when no legacy account matches.
    user_result = await session.execute(
        select(UserAccount).where(UserAccount.id == refresh_session.user_id)
    )
    user_account = user_result.scalar_one_or_none()

    if user_account is None:
        # Try the new identity model (users + memberships).
        from app.models.identity import Membership as IdentityMembership
        from app.models.identity import MembershipRole, MembershipStatus, User, UserStatus

        user_res = await session.execute(select(User).where(User.id == refresh_session.user_id))
        identity_user = user_res.scalar_one_or_none()
        if identity_user is None or identity_user.status != UserStatus.ACTIVE:
            raise AuthError()

        # Determine the active membership for the refresh session's company scope.
        membership = None
        if refresh_session.company_id and refresh_session.company_id != uuid.UUID(int=0):
            m_res = await session.execute(
                select(IdentityMembership).where(
                    IdentityMembership.user_id == identity_user.id,
                    IdentityMembership.company_id == refresh_session.company_id,
                    IdentityMembership.status == MembershipStatus.ACTIVE,
                )
            )
            membership = m_res.scalar_one_or_none()

        role_value = membership.role.value if membership else "employee"
        access_token = create_access_token(
            user_id=identity_user.id,
            role=role_value,
            company_id=(membership.company_id if membership else uuid.UUID(int=0)),
            department_id=(membership.department_id if membership else None),
            team_scope=(membership.role == MembershipRole.TEAM_MANAGER if membership else False),
            ctx=("org" if membership else "personal"),
            membership_id=(membership.id if membership else None),
        )
        await session.commit()
        redirect = (
            "/my/dashboard" if membership is None else _identity_home_for_role(membership.role)
        )
        # Build a lightweight user object matching the legacy AuthResult.user shape
        # (id, email, name, role.value, company_id) so the endpoint responds unchanged.
        identity_user_obj = _IdentityUserView(
            id=identity_user.id,
            email=identity_user.email,
            name=identity_user.display_name,
            role_value=role_value,
            company_id=(membership.company_id if membership else None),
        )
        return AuthResult(
            access_token=access_token,
            refresh_token=new_refresh_raw,
            user=identity_user_obj,
            redirect=redirect,
        )

    if not user_account.active:
        raise AuthError()

    access_token = create_access_token(
        user_id=user_account.id,
        role=user_account.role.value,
        company_id=user_account.company_id,
        department_id=user_account.department_id,
        team_scope=(user_account.role == UserRole.TEAM_MANAGER),
    )

    await session.commit()

    redirect = get_role_home(user_account.role.value)

    return AuthResult(
        access_token=access_token,
        refresh_token=new_refresh_raw,
        user=user_account,
        redirect=redirect,
    )


async def logout(session: AsyncSession, refresh_token_raw: str) -> None:
    """Revoke a refresh session server-side (UC-03)."""
    token_hash = hash_token(refresh_token_raw)
    now = datetime.now(UTC)

    await session.execute(
        update(RefreshSession).where(RefreshSession.token_hash == token_hash).values(revoked_at=now)
    )
    await session.commit()
