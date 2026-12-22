"""Auth API routes: login, logout, refresh, me.

UC-01: POST /auth/login
UC-03: POST /auth/logout, POST /auth/refresh
GET /auth/me: return current user info
"""

import logging
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import decode_access_token, generate_refresh_token, hash_password, hash_token
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    MessageResponse,
    MfaChallengeRequest,
    MfaChallengeResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    TokenRefreshResponse,
)
from app.services import identity as identity_service
from app.services.auth import AuthError, authenticate_user, logout, refresh_access_token
from app.services.identity import IdentityAuthResult, IdentityError

router = APIRouter(prefix="/auth", tags=["auth"])
_settings = get_settings()
limiter = Limiter(
    key_func=get_remote_address,
    enabled=_settings.rate_limit_enabled,
)


async def _try_identity_login(
    session: AsyncSession, email: str, password: str
) -> IdentityAuthResult | None:
    """Migration fallback: authenticate against the NEW global identity model.

    Returns the :class:`IdentityAuthResult` on success, or ``None`` when the
    credentials are invalid / the account is locked / unverified / suspended.
    Used by the legacy ``/auth/login`` endpoint so individuals registered
    through the new identity flow can sign in without changing the frontend.
    """
    try:
        return await identity_service.authenticate_identity(session, email=email, password=password)
    except IdentityError:
        return None


async def _log_auth_event(
    session: AsyncSession,
    *,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    action: str,
    email: str,
    client_ip: str | None,
    user_agent: str | None,
) -> None:
    """Append an audit entry for an authentication event (login success/fail).

    Best-effort: never let audit failure break authentication. IP is stored
    as a salted hash, never raw (spec rule 6).
    """
    try:
        from datetime import UTC, datetime

        from app.core.security import hash_ip
        from app.models.audit_log import ActorType, AuditLog

        audit = AuditLog(
            company_id=company_id or uuid.UUID(int=0),
            actor_id=actor_id,
            actor_type=ActorType.USER_ACCOUNT,
            action=action,
            resource_type="user_account",
            resource_id=actor_id,
            detail_json={"email": email},
            ip_hash=hash_ip(client_ip) if client_ip else None,
            user_agent=(user_agent or "")[:255],
            occurred_at=datetime.now(UTC),
        )
        session.add(audit)
        await session.commit()
    except Exception:  # pragma: no cover - audit must never break auth
        logging.getLogger(__name__).exception("Failed to write auth audit event")


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/15minutes")
async def login(
    request: Request,
    response: Response,
    body: LoginRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> LoginResponse:
    """Authenticate user and issue access + refresh tokens (UC-01).

    Rate limit: 5 attempts per IP per 15 minutes (spec §6).
    Sets HTTP-only refresh cookie on success.
    """
    s = get_settings()
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")
    try:
        result = await authenticate_user(
            session,
            body.email,
            body.password,
            lockout_threshold=s.lockout_threshold,
            lockout_window_minutes=s.lockout_window_minutes,
        )
    except AuthError as e:
        # Migration fallback: this email may belong to the NEW global identity
        # model (users + memberships) rather than the legacy user_accounts table.
        # Try the identity login; on success, set the refresh cookie and return
        # the same LoginResponse shape so the frontend keeps working unchanged.
        identity_result = await _try_identity_login(session, body.email, body.password)
        if identity_result is None:
            # Audit the failed attempt (security forensics) — best-effort.
            await _log_auth_event(
                session,
                company_id=None,
                actor_id=None,
                action="auth.login_failed",
                email=body.email,
                client_ip=client_ip,
                user_agent=user_agent,
            )
            # Generic error for both wrong creds and locked accounts (spec §6)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=e.message,
                headers={"WWW-Authenticate": "Bearer"},
            ) from e
        # Identity-model login succeeded — set the refresh cookie and respond.
        cid = identity_result.membership.company_id if identity_result.membership else None
        await _log_auth_event(
            session,
            company_id=cid,
            actor_id=identity_result.user.id,
            action="auth.login",
            email=body.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        # N-9: password correct but MFA is on — return a challenge signal
        # instead of tokens; the client POSTs /auth/mfa-challenge next.
        if identity_result.mfa_required:
            return LoginResponse(
                access_token="",
                token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
                redirect="",
                user={},
                mfa_required=True,
            )
        response.set_cookie(
            key="refresh_token",
            value=identity_result.refresh_token,
            httponly=True,
            secure=not s.debug,
            samesite="strict",
            path="/api/v1/auth",
            max_age=s.refresh_token_expire_days * 24 * 60 * 60,
        )
        return LoginResponse(
            access_token=identity_result.access_token,
            token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
            redirect=identity_result.redirect,
            user={
                "id": str(identity_result.user.id),
                "email": identity_result.user.email,
                "name": identity_result.user.display_name,
                "role": (
                    identity_result.membership.role.value
                    if identity_result.membership
                    else "employee"
                ),
                "company_id": (
                    str(identity_result.membership.company_id) if identity_result.membership else ""
                ),
            },
        )

    # N-9: password correct but MFA is on (legacy user_accounts path) — return
    # a challenge signal instead of tokens; the client POSTs /auth/mfa-challenge.
    if getattr(result, "mfa_required", False):
        return LoginResponse(
            access_token="",
            token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
            redirect="",
            user={},
            mfa_required=True,
        )

    # Audit the successful legacy login.
    await _log_auth_event(
        session,
        company_id=result.user.company_id,
        actor_id=result.user.id,
        action="auth.login",
        email=body.email,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    # Set HTTP-only refresh cookie
    response.set_cookie(
        key="refresh_token",
        value=result.refresh_token,
        httponly=True,
        secure=not s.debug,  # Secure in prod, not in dev
        samesite="strict",
        path="/api/v1/auth",
        max_age=s.refresh_token_expire_days * 24 * 60 * 60,
    )

    return LoginResponse(
        access_token=result.access_token,
        token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
        redirect=result.redirect,
        user={
            "id": str(result.user.id),
            "email": result.user.email,
            "name": result.user.name,
            "role": result.user.role.value,
            "company_id": str(result.user.company_id),
        },
    )


@router.post("/mfa-challenge", response_model=MfaChallengeResponse)
@limiter.limit("10/15minutes")
async def mfa_challenge(
    request: Request,
    response: Response,
    body: MfaChallengeRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> MfaChallengeResponse:
    """Complete an MFA-enabled login with a TOTP or recovery code (N-9).

    Re-verifies the password (so the challenge cannot be replayed with a
    stolen token alone), then checks the second factor. On success issues
    tokens exactly like a normal login and sets the refresh cookie.
    """
    from datetime import UTC, datetime, timedelta

    from app.models.refresh_session import RefreshSession
    from app.services import identity as identity_service
    from app.services.identity import IdentityError

    s = get_settings()
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")

    try:
        # Password must still be correct.
        auth_result = await identity_service.authenticate_identity(
            session, email=body.email, password=body.password
        )
        user = auth_result.user
        if not (user.mfa_enabled and user.mfa_secret_enc):
            raise IdentityError()
        # Verify the second factor.
        ok = await identity_service.check_mfa_challenge(session, user=user, token=body.token)
        if not ok:
            await _log_auth_event(
                session,
                company_id=None,
                actor_id=user.id,
                action="auth.mfa_failed",
                email=body.email,
                client_ip=client_ip,
                user_agent=user_agent,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication code",
            )
        # Second factor OK — record the login and issue tokens for the
        # user's primary context (personal when no membership).
        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = datetime.now(UTC)
        await session.commit()

        from sqlalchemy import select

        from app.models.identity import Membership, MembershipRole, MembershipStatus

        m_res = await session.execute(
            select(Membership)
            .where(
                Membership.user_id == user.id,
                Membership.status == MembershipStatus.ACTIVE,
            )
            .order_by(Membership.created_at.asc())
        )
        membership = m_res.scalars().first()

        from app.core.security import create_access_token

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
                expires_at=datetime.now(UTC) + timedelta(days=s.refresh_token_expire_days),
            )
        )
        await session.commit()

        await _log_auth_event(
            session,
            company_id=(membership.company_id if membership else None),
            actor_id=user.id,
            action="auth.login",
            email=body.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        response.set_cookie(
            key="refresh_token",
            value=refresh_raw,
            httponly=True,
            secure=not s.debug,
            samesite="strict",
            path="/api/v1/auth",
            max_age=s.refresh_token_expire_days * 24 * 60 * 60,
        )
        redirect = (
            "/my/dashboard"
            if membership is None
            else identity_service._home_for_role(membership.role)
        )
        return MfaChallengeResponse(
            access_token=access_token,
            token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
            redirect=redirect,
            user={
                "id": str(user.id),
                "email": user.email,
                "name": user.display_name,
                "role": (membership.role.value if membership else "employee"),
                "company_id": (str(membership.company_id) if membership else ""),
            },
        )
    except HTTPException:
        raise
    except IdentityError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=e.message) from e
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication code"
        ) from None


@router.post("/logout", response_model=MessageResponse)
async def logout_endpoint(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Revoke refresh session and clear cookie (UC-03)."""
    refresh_token = request.cookies.get("refresh_token")
    if refresh_token:
        await logout(session, refresh_token)

    response.delete_cookie(key="refresh_token", path="/api/v1/auth")
    return MessageResponse(message="Logged out successfully")


@router.post("/refresh", response_model=TokenRefreshResponse)
async def refresh_endpoint(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenRefreshResponse:
    """Rotate refresh token and issue new access token (UC-01, UC-03).

    Implements token rotation: old token revoked, new token issued.
    """
    s = get_settings()
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No refresh token provided",
        )

    try:
        result = await refresh_access_token(session, refresh_token)
    except AuthError as e:
        # Token reuse or invalid: clear cookie
        response.delete_cookie(key="refresh_token", path="/api/v1/auth")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
        ) from e

    # Set new refresh cookie
    response.set_cookie(
        key="refresh_token",
        value=result.refresh_token,
        httponly=True,
        secure=not s.debug,
        samesite="strict",
        path="/api/v1/auth",
        max_age=s.refresh_token_expire_days * 24 * 60 * 60,
    )

    return TokenRefreshResponse(
        access_token=result.access_token,
        token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
        redirect=result.redirect,
    )


@router.get("/me")
async def me(request: Request) -> dict[str, str | uuid.UUID | None]:
    """Return current user info from access token claims."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    token = auth_header.split(" ", 1)[1]
    try:
        claims = decode_access_token(token)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from e

    return {
        "id": claims["sub"],
        "role": claims["role"],
        "company_id": claims["company_id"],
        "department_id": claims.get("department_id"),
        "team_scope": str(claims.get("team_scope", "")) or None,
    }


# ---------------------------------------------------------------------------
# Password reset (W-03)
# ---------------------------------------------------------------------------


@router.post("/password-reset/request", response_model=MessageResponse)
@limiter.limit("3/hour")
async def request_password_reset(
    request: Request,  # noqa: ARG001 - used by slowapi
    body: PasswordResetRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Request a password reset link (W-03).

    Always returns success to avoid user enumeration. The reset token is
    generated, stored hashed, and emailed via the configured sender.
    Rate limit: 3 requests per IP per hour.
    """
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.models.password_reset import PasswordResetToken
    from app.models.user_account import UserAccount

    # Look up user by email
    result = await session.execute(
        select(UserAccount).where(UserAccount.email == body.email, UserAccount.active.is_(True))
    )
    user = result.scalar_one_or_none()

    if user:
        # Generate reset token (32-char hex, same as refresh tokens)
        raw_token = generate_refresh_token()
        token_hash = hash_token(raw_token)

        # Store hashed token with 1-hour expiry
        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            used=False,
        )
        session.add(reset_token)
        await session.commit()

        # Send reset email via the configured sender (spec 3A rule 3).
        from urllib.parse import quote

        from app.core.mailer import get_mail_sender

        settings = get_settings()
        reset_link = f"{settings.frontend_url}/reset-password?token={quote(raw_token)}"
        email_body = (
            f"Hi {user.name},\n\n"
            "We received a request to reset your CyberShield password.\n\n"
            f"Reset link: {reset_link}\n\n"
            f"If the link doesn't work, use this token on the reset page:\n{raw_token}\n\n"
            "The link expires in 1 hour and can only be used once.\n"
            "If you didn't request this, you can ignore this email.\n\n"
            "— CyberShield"
        )
        sender = get_mail_sender()
        sent = await sender.send(user.email, "Reset your CyberShield password", email_body)
        if not sent:
            # Never leak the failure to the client (no enumeration); log it.
            logger = logging.getLogger(__name__)
            logger.error("Password reset email failed to send to %s", user.email)

    # Always return success (no user enumeration)
    return MessageResponse(
        message="If an account exists for that email, a reset link has been sent."
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
async def confirm_password_reset(
    body: PasswordResetConfirm = Body(),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Confirm password reset with token (W-03).

    Validates the token, marks it used, and updates the user's password.
    """
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.models.password_reset import PasswordResetToken
    from app.models.user_account import UserAccount

    # Hash the incoming token and look it up
    token_hash = hash_token(body.token)
    result = await session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used.is_(False),
            PasswordResetToken.expires_at > datetime.now(UTC),
        )
    )
    reset_token = result.scalar_one_or_none()

    if not reset_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    # Look up user
    user_result = await session.execute(
        select(UserAccount).where(UserAccount.id == reset_token.user_id)
    )
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Update password
    user.password_hash = hash_password(body.new_password)
    reset_token.used = True
    await session.commit()

    return MessageResponse(message="Password reset successfully. You can now sign in.")
