"""Auth request/response schemas (Pydantic v2)."""

import uuid

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Login request body."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class LoginResponse(BaseModel):
    """Login response with access token and user info."""

    access_token: str
    token_type: str = "bearer"
    redirect: str
    user: dict[str, str | uuid.UUID | None]


class TokenRefreshResponse(BaseModel):
    """Token refresh response."""

    access_token: str
    token_type: str = "bearer"
    redirect: str


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str


class PasswordResetRequest(BaseModel):
    """Password reset request (W-03)."""

    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Password reset confirmation with token."""

    token: str = Field(..., min_length=32, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
