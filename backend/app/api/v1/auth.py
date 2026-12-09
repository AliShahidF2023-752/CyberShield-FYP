"""Auth API routes: login, logout, refresh, me.

UC-01: POST /auth/login
UC-03: POST /auth/logout, POST /auth/refresh
GET /auth/me: return current user info
"""

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import decode_access_token
from app.schemas.auth import LoginRequest, LoginResponse, MessageResponse, TokenRefreshResponse
from app.services.auth import AuthError, authenticate_user, logout, refresh_access_token

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/15minutes")
async def login(
    request: Request,  # noqa: ARG001 - used by slowapi
    response: Response,
    body: LoginRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> LoginResponse:
    """Authenticate user and issue access + refresh tokens (UC-01).

    Rate limit: 5 attempts per IP per 15 minutes (spec §6).
    Sets HTTP-only refresh cookie on success.
    """
    s = get_settings()
    try:
        result = await authenticate_user(
            session,
            body.email,
            body.password,
            lockout_threshold=s.lockout_threshold,
            lockout_window_minutes=s.lockout_window_minutes,
        )
    except AuthError as e:
        # Generic error for both wrong creds and locked accounts (spec §6)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from e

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
