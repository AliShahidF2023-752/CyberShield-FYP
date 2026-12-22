"""Identity API schemas (N1 — registration, invitations, MFA, context)."""

import uuid

from pydantic import BaseModel, EmailStr, Field


class RegisterIndividualRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=120)


class RegisterOrganisationRequest(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=120)
    admin_email: EmailStr
    admin_password: str = Field(..., min_length=8, max_length=128)
    admin_name: str = Field(..., min_length=1, max_length=120)
    country: str = Field(default="PK", min_length=2, max_length=60)
    timezone: str = Field(default="Asia/Karachi", min_length=1, max_length=60)
    approved_domains: list[str] = Field(default_factory=list)
    members_visibility: str = Field(
        default="aggregate_only",
        pattern="^(aggregate_only|manager_individual|admin_individual)$",
    )
    k_threshold: int = Field(default=5, ge=3, le=10)
    initial_department: str = Field(default="General", min_length=1, max_length=120)


class AcceptInvitationRequest(BaseModel):
    token: str = Field(..., min_length=32, max_length=128)
    email: EmailStr
    password: str | None = Field(default=None, min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=32, max_length=128)


class IdentityLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    # Optional: target a specific organisation context. None = personal.
    company_id: uuid.UUID | None = None


class IdentityLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    redirect: str
    ctx: str
    user: dict[str, str | uuid.UUID | None]
    # True when the password was correct but MFA is enabled — no token yet.
    mfa_required: bool = False


class SwitchContextRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    company_id: uuid.UUID | None = None


class MfaSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str
    recovery_codes: list[str]


class MfaVerifyRequest(BaseModel):
    secret: str = Field(..., min_length=16, max_length=128)
    token: str = Field(..., min_length=6, max_length=6)


class MfaDisableRequest(BaseModel):
    """Disable MFA — only a valid current code is required (the stored secret
    is checked server-side, so the client never has to resend it)."""

    token: str = Field(..., min_length=6, max_length=12)


class MessageResponse(BaseModel):
    message: str


class RegisterOrganisationResponse(BaseModel):
    message: str
    company_id: str | None = None
    company_slug: str | None = None
    company_name: str | None = None


class OrgVisibilityResponse(BaseModel):
    """What my organisation can see (direction rule N-2)."""

    policy_version: str
    data_classes: list[dict[str, str]]
