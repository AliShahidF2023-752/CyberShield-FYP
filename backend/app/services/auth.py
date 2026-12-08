"""Auth service: login, logout, refresh token rotation, lockout enforcement.

UC-01: login/logout/refresh/lockout
UC-03: logout revokes refresh session server-side
"""

from datetime import UTC, datetime, timedelta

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
        user: UserAccount,
        redirect: str,
    ) -> None:
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.user = user
        self.redirect = redirect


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
        # Token reuse detected: revoke entire session family
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == refresh_session.user_id)
            .values(revoked_at=now)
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
        expires_at=now + timedelta(days=7),
    )
    session.add(new_session)

    # Fetch user for access token
    user_result = await session.execute(
        select(UserAccount).where(UserAccount.id == refresh_session.user_id)
    )
    user_account = user_result.scalar_one_or_none()
    if user_account is None or not user_account.active:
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
