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
) -> UserAccount:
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

    result = await session.execute(select(UserAccount).where(UserAccount.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()

    if user is None:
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
