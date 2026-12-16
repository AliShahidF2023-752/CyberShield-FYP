"""Shared API dependencies (M12+) — proper JWT auth dependency."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.security import decode_access_token
from app.models.user_account import UserAccount, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> UserAccount | _IdentityUserAccountView:
    """
    Dependency: decode JWT, load UserAccount, check active.

    Raises 401 on invalid/expired token, 403 if account inactive.
    """
    try:
        claims: dict[str, Any] = decode_access_token(token)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject",
        )

    try:
        uid = uuid.UUID(str(user_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    ctx = claims.get("ctx")
    membership_id_raw = claims.get("membership_id")
    membership_id: uuid.UUID | None = None

    # An explicit membership claim is a hard context binding. Never fall back
    # to another active membership if that membership was revoked or left.
    if membership_id_raw is not None:
        try:
            membership_id = uuid.UUID(str(membership_id_raw))
        except (ValueError, TypeError, AttributeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid membership context",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    if ctx == "personal" and membership_id is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid personal context",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Identity-model tokens are also represented by legacy shadow rows during
    # migration. Resolve an explicit membership claim first, otherwise a
    # revoked membership could fall through to that shadow row.
    if membership_id is not None:
        member_view = await _resolve_identity_user(session, uid, membership_id=membership_id)
        if member_view is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Membership context is no longer active",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return member_view

    # Respect explicit personal or membership-scoped context claims (N15).
    if ctx == "personal":
        personal_view = await _resolve_identity_user(session, uid, personal_only=True)
        if personal_view is not None:
            return personal_view
    result = await session.execute(select(UserAccount).where(UserAccount.id == uid))
    user = result.scalar_one_or_none()

    if user is None:
        # Migration fallback: the token may belong to the NEW global identity
        # model (users + memberships). Resolve it and return a UserAccount-shaped
        # view so the rest of the app (which depends on UserAccount) keeps working.
        identity_user = await _resolve_identity_user(
            session,
            uid,
            personal_only=ctx == "personal",
            membership_id=membership_id,
        )
        if identity_user is not None:
            return identity_user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if not user.active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    return user


async def _resolve_identity_user(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    personal_only: bool = False,
    membership_id: uuid.UUID | None = None,
) -> _IdentityUserAccountView | None:
    """Resolve a new-identity user into a UserAccount-shaped view, or None.

    The JWT ``sub`` for identity-model users is the ``users.id``. We load the
    User + its active membership (matching the token's company context) and
    return a lightweight object exposing the attributes the app reads off
    ``get_current_user`` (id, email, name, display_name, role, company_id,
    department_id, active). Returns None when no such identity user exists.
    """
    from app.models.identity import Membership, MembershipStatus, User, UserStatus

    result = await session.execute(select(User).where(User.id == user_id))
    u = result.scalar_one_or_none()
    if u is None or u.status not in (UserStatus.ACTIVE,):
        return None

    # Find the active membership for this user unless personal context was requested.
    membership = None
    if not personal_only:
        query = select(Membership).where(
            Membership.user_id == u.id,
            Membership.status == MembershipStatus.ACTIVE,
        )
        if membership_id is not None:
            query = query.where(Membership.id == membership_id)
        m_result = await session.execute(query)
        memberships = m_result.scalars().all()
        if not memberships:
            # An explicit membership claim must resolve to exactly an active
            # membership; returning a personal-shaped view here would bypass
            # the token's organisation binding.
            if membership_id is not None:
                return None
        else:
            membership = memberships[0]

    role_value = membership.role.value if membership else "employee"
    try:
        role = UserRole(role_value)
    except ValueError:
        role = UserRole.EMPLOYEE

    return _IdentityUserAccountView(
        id=u.id,
        email=u.email,
        name=u.display_name,
        display_name=u.display_name,
        role=role,
        company_id=(membership.company_id if membership else None),
        department_id=(membership.department_id if membership else None),
        active=True,
    )


class _IdentityUserAccountView:
    """UserAccount-shaped view over a new-identity user (migration helper).

    Exposes the attributes the app reads off ``get_current_user`` so identity-model
    users flow through the existing org-scoped endpoints unchanged.
    """

    def __init__(
        self,
        id: uuid.UUID,
        email: str,
        name: str,
        display_name: str,
        role: UserRole,
        company_id: uuid.UUID | None,
        department_id: uuid.UUID | None,
        active: bool,
    ) -> None:
        self.id = id
        self.email = email
        self.name = name
        self.display_name = display_name
        self.role = role
        self.company_id = company_id
        self.department_id = department_id
        self.active = active


async def require_admin(
    user: UserAccount = Depends(get_current_user),
) -> UserAccount:
    """Dependency: require company_admin or super_admin role. Raises 403 otherwise."""
    if user.role not in (UserRole.COMPANY_ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


async def require_manager_or_above(
    user: UserAccount = Depends(get_current_user),
) -> UserAccount:
    """Dependency: require department_manager, team_manager, company_admin, or super_admin."""
    if user.role not in (
        UserRole.COMPANY_ADMIN,
        UserRole.SUPER_ADMIN,
        UserRole.DEPARTMENT_MANAGER,
        UserRole.TEAM_MANAGER,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager access required",
        )
    return user


class BrowserExtensionContext:
    """Authenticated browser-extension context (enrollment-token based).

    The extension authenticates with its enrolment token (not a user JWT),
    because it runs in a separate browser context with no web-app session.
    """

    __slots__ = ("company_id", "employee_id", "enrollment")

    def __init__(self, enrollment: Any) -> None:
        self.enrollment = enrollment
        self.employee_id = enrollment.employee_id
        self.company_id = enrollment.company_id


async def get_browser_extension(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> BrowserExtensionContext:
    """Dependency: authenticate the browser extension via its enrolment token.

    The Bearer token is the raw enrolment token the user pasted into the
    extension popup. We hash it and look up the enabled, consented
    BrowserEnrollment row. Raises 401 if the token is unknown/disabled.
    """
    from sqlalchemy import or_

    from app.models.browser import BrowserEnrollment
    from app.services.browser import hash_enrollment_token

    token_hash = hash_enrollment_token(token)
    result = await session.execute(
        select(BrowserEnrollment).where(
            or_(
                BrowserEnrollment.enrollment_token_hash == token_hash,
                BrowserEnrollment.issued_token_hash == token_hash,
            ),
            BrowserEnrollment.enabled.is_(True),
            BrowserEnrollment.consent_confirmed.is_(True),
        )
    )
    enrollment = result.scalar_one_or_none()
    if enrollment is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or disabled enrolment token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return BrowserExtensionContext(enrollment)


def parse_uuid(value: str, name: str = "id") -> uuid.UUID:
    """Parse a UUID path parameter, raising 422 (not 500) on malformed input."""
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError) as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {name}: must be a valid UUID",
        ) from e
