"""Identity API routes (N1 — direction update Part 3).

Public flows: individual registration, email verification, organisation
registration, invitation acceptance.
Authenticated flows: identity login, context switching, MFA setup/verify,
"What my organisation can see" (N-2 transparency).
"""

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.models.company import Company
from app.models.identity import Membership, MembershipRole, MembershipStatus, User, UserStatus
from app.models.organization_invitation import OrganizationInvitation
from app.models.user_account import UserAccount
from app.schemas.identity import (
    AcceptInvitationRequest,
    IdentityLoginRequest,
    IdentityLoginResponse,
    MessageResponse,
    MfaDisableRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    OrgVisibilityResponse,
    RegisterIndividualRequest,
    RegisterOrganisationRequest,
    RegisterOrganisationResponse,
    SwitchContextRequest,
    VerifyEmailRequest,
)
from app.services import identity
from app.services.identity import (
    EmailAlreadyRegisteredError,
    IdentityError,
    generate_mfa_secret,
    generate_recovery_codes,
    mfa_provisioning_uri,
    verify_mfa_token,
)

router = APIRouter(prefix="/identity", tags=["identity"])
_identity_settings = get_settings()
limiter = Limiter(
    key_func=get_remote_address,
    enabled=_identity_settings.rate_limit_enabled,
)


# ---------------------------------------------------------------------------
# Public: registration + verification
# ---------------------------------------------------------------------------


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour")
async def register_individual(
    request: Request,  # noqa: ARG001 - required by slowapi
    request_body: RegisterIndividualRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Individual self-registration. Always returns success (no enumeration);
    a verification email is sent when the account is created."""
    try:
        user, token = await identity.register_individual(
            session,
            email=request_body.email,
            password=request_body.password,
            display_name=request_body.display_name,
        )
    except EmailAlreadyRegisteredError:
        # Generic response — do not reveal whether the email is taken.
        return MessageResponse(message="If that email is available, registration succeeded.")

    # Send the verification email (best-effort).
    from app.core.mailer import get_mail_sender

    s = get_settings()
    link = f"{s.frontend_url}/verify-email?token={token}"
    sender = get_mail_sender()
    await sender.send(
        user.email,
        "Verify your CyberShield account",
        f"Hi {user.display_name},\n\nVerify your email: {link}\n\n— CyberShield",
    )
    return MessageResponse(message="If that email is available, registration succeeded.")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    body: VerifyEmailRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    user = await identity.verify_email(session, raw_token=body.token)
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    return MessageResponse(message="Email verified. You can now sign in.")


@router.post(
    "/register-organisation",
    response_model=RegisterOrganisationResponse,
    status_code=201,
)
@limiter.limit("5/hour")
async def register_organisation(
    request: Request,  # noqa: ARG001 - required by slowapi
    body: RegisterOrganisationRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> RegisterOrganisationResponse:
    """Create a company, initial configuration, and its first admin (verified immediately)."""
    try:
        company, _user, _membership, _token = await identity.register_organisation(
            session,
            company_name=body.company_name,
            admin_email=body.admin_email,
            admin_password=body.admin_password,
            admin_name=body.admin_name,
            country=body.country,
            timezone=body.timezone,
            approved_domains=body.approved_domains,
            members_visibility=body.members_visibility,
            k_threshold=body.k_threshold,
            initial_department=body.initial_department,
        )
    except EmailAlreadyRegisteredError:
        return RegisterOrganisationResponse(
            message="If that email is available, registration succeeded."
        )
    return RegisterOrganisationResponse(
        message="Organisation registered. The admin can now sign in.",
        company_id=str(company.id),
        company_slug=company.slug,
        company_name=company.name,
    )


@router.post("/accept-invitation", response_model=MessageResponse)
async def accept_invitation(
    body: AcceptInvitationRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Accept a single-use, tenant-scoped invitation token."""
    from datetime import UTC, datetime

    from app.core.security import hash_token

    invitation_result = await session.execute(
        select(OrganizationInvitation)
        .where(
            OrganizationInvitation.token_hash == hash_token(body.token),
            OrganizationInvitation.used_at.is_(None),
            OrganizationInvitation.expires_at > datetime.now(UTC),
        )
        .with_for_update()
    )
    invitation = invitation_result.scalar_one_or_none()
    if invitation is None or invitation.email_lower != body.email.lower():
        raise HTTPException(status_code=400, detail="Invalid or expired invitation")

    try:
        invitation_role = MembershipRole(invitation.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid invitation role") from exc

    # Look up an existing global account for this email.
    result = await session.execute(select(User).where(User.email_lower == body.email.lower()))
    user = result.scalar_one_or_none()
    if user is None:
        if body.password is None:
            raise HTTPException(status_code=400, detail="A password is required")
        # Create + activate the account. Invitation acceptance is an authorised
        # flow (the invitee demonstrated access to the mailbox via the invite
        # link), so the account is verified immediately. The membership itself
        # is attached by the org-admin / invitation-token flow (N2).
        new_user, _token = await identity.register_individual(
            session,
            email=body.email,
            password=body.password,
            display_name=body.display_name or body.email.split("@")[0],
        )
        # Activate directly — the invitation already proved mailbox access.
        new_user.status = UserStatus.ACTIVE
        new_user.email_verified_at = datetime.now(UTC)
    try:
        await identity.accept_invitation(
            session,
            email=body.email,
            company_id=invitation.company_id,
            role=invitation_role,
            password=None,
            display_name=body.display_name,
            employee_id=invitation.employee_id,
            department_id=invitation.department_id,
        )
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc

    invitation.used_at = datetime.now(UTC)
    await session.commit()
    return MessageResponse(message="Invitation accepted.")


# ---------------------------------------------------------------------------
# Authenticated: login, context, MFA, visibility
# ---------------------------------------------------------------------------


@router.post("/login", response_model=IdentityLoginResponse)
@limiter.limit("5/15minutes")
async def identity_login(
    request: Request,  # noqa: ARG001 - required by slowapi
    body: IdentityLoginRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> IdentityLoginResponse:
    """Authenticate against the global identity model with an optional org context."""
    try:
        result = await identity.authenticate_identity(
            session,
            email=body.email,
            password=body.password,
            company_id=body.company_id,
        )
    except IdentityError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from e

    return IdentityLoginResponse(
        access_token=result.access_token,
        token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
        redirect=result.redirect,
        ctx=("org" if result.membership else "personal"),
        mfa_required=result.mfa_required,
        user={
            "id": str(result.user.id),
            "email": result.user.email,
            "name": result.user.display_name,
            "company_id": str(result.membership.company_id) if result.membership else None,
            # N15: include the role so the client can route/guard after login/switch.
            # Personal context (no membership) -> effective role "employee" (matches
            # the JWT claim), so the client can route/guard like any other user.
            "role": (result.membership.role.value if result.membership else "employee"),
        },
    )


@router.post("/switch-context", response_model=IdentityLoginResponse)
@limiter.limit("10/15minutes")
async def switch_context(
    request: Request,  # noqa: ARG001 - required by slowapi
    body: SwitchContextRequest = Body(),
    session: AsyncSession = Depends(get_session),
) -> IdentityLoginResponse:
    """Switch the active context (personal vs an organisation) without logging
    out. Re-authenticates with credentials for safety and issues a token whose
    claims reflect the target context. The switch is audited."""
    try:
        result = await identity.authenticate_identity(
            session,
            email=body.email,
            password=body.password,
            company_id=body.company_id,
        )
    except IdentityError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=e.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from e

    # Audit the context switch (best-effort; never break the switch).
    try:
        from datetime import UTC, datetime

        from app.models.audit_log import ActorType, AuditLog

        session.add(
            AuditLog(
                company_id=(
                    result.membership.company_id if result.membership else uuid.UUID(int=0)
                ),
                actor_id=result.user.id,
                actor_type=ActorType.USER_ACCOUNT,
                action="identity.context_switch",
                resource_type="membership",
                resource_id=(result.membership.id if result.membership else None),
                detail_json={"ctx": "org" if result.membership else "personal"},
                occurred_at=datetime.now(UTC),
            )
        )
        await session.commit()
    except Exception:  # pragma: no cover - audit must never break the switch
        pass  # nosec B110 - audit logging must never break the login flow

    return IdentityLoginResponse(
        access_token=result.access_token,
        token_type="bearer",  # nosec B106 - OAuth2 token type, not a password
        redirect=result.redirect,
        ctx=("org" if result.membership else "personal"),
        mfa_required=result.mfa_required,
        user={
            "id": str(result.user.id),
            "email": result.user.email,
            "name": result.user.display_name,
            "company_id": str(result.membership.company_id) if result.membership else None,
            # N15: include the role so the client can route/guard after login/switch.
            # Personal context (no membership) -> effective role "employee" (matches
            # the JWT claim), so the client can route/guard like any other user.
            "role": (result.membership.role.value if result.membership else "employee"),
        },
    )


@router.get("/mfa/status")
async def mfa_status(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict[str, bool]:
    """Whether MFA is currently enabled for the caller (N-9). Lets the
    settings page show the right state after a reload."""
    global_user = await _load_identity_user(session, user.id)
    return {"mfa_enabled": bool(global_user and global_user.mfa_enabled)}


@router.get("/mfa/setup", response_model=MfaSetupResponse)
async def mfa_setup(
    user: UserAccount = Depends(get_current_user),
) -> MfaSetupResponse:
    """Generate a TOTP secret + provisioning URI + recovery codes for the
    caller (N-9). The secret is returned ONCE for QR enrollment; enabling MFA
    (POST /mfa/enable) persists it encrypted server-side after the client
    proves possession with a valid code."""
    secret = generate_mfa_secret()
    # Remember the pending secret for this user so /mfa/enable can persist it.
    # Stored in-memory keyed by user id; a server restart simply forces a
    # fresh setup (safe — MFA is opt-in).
    _pending_mfa_secrets[user.id] = secret
    return MfaSetupResponse(
        secret=secret,
        provisioning_uri=mfa_provisioning_uri(secret, user.email),
        recovery_codes=generate_recovery_codes(8),
    )


@router.post("/mfa/verify", response_model=MessageResponse)
@limiter.limit("10/15minutes")
async def mfa_verify(
    request: Request,  # noqa: ARG001 - required by slowapi
    body: MfaVerifyRequest = Body(),
) -> MessageResponse:
    """Verify a TOTP code against a secret (stateless contract test)."""
    if not verify_mfa_token(body.secret, body.token):
        raise HTTPException(status_code=400, detail="Invalid verification code")
    return MessageResponse(message="Code verified.")


class MfaEnableRequest(BaseModel):
    token: str = Field(..., min_length=6, max_length=12)
    recovery_codes: list[str] = Field(..., min_length=1)


@router.post("/mfa/enable", response_model=MessageResponse)
@limiter.limit("10/15minutes")
async def mfa_enable(
    request: Request,  # noqa: ARG001 - required by slowapi
    body: MfaEnableRequest = Body(),
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MessageResponse:
    """Enable MFA for the caller (N-9).

    Requires a valid TOTP code generated from the secret handed out by
    /mfa/setup (proves the authenticator was actually enrolled), then
    persists the secret AES-256-GCM encrypted and the recovery codes hashed.
    """
    global_user = await _load_identity_user(session, user.id)
    if global_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    secret = _pending_mfa_secrets.get(user.id)
    if secret is None:
        raise HTTPException(
            status_code=400,
            detail="No pending MFA setup. Call /mfa/setup first.",
        )
    if not verify_mfa_token(secret, body.token):
        raise HTTPException(status_code=400, detail="Invalid verification code")

    await identity.enable_mfa(
        session,
        user=global_user,
        secret=secret,
        recovery_codes=body.recovery_codes,
    )
    # enable_mfa only flushes; commit so the encrypted secret + hashed recovery
    # codes are actually persisted (the session dependency does not auto-commit).
    await session.commit()
    _pending_mfa_secrets.pop(user.id, None)
    return MessageResponse(message="MFA enabled.")


@router.post("/mfa/disable", response_model=MessageResponse)
async def mfa_disable(
    body: MfaDisableRequest = Body(),
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MessageResponse:
    """Disable MFA for the caller (requires a valid current code)."""
    global_user = await _load_identity_user(session, user.id)
    if global_user is None or not global_user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA is not enabled")
    if not await identity.check_mfa_challenge(session, user=global_user, token=body.token):
        raise HTTPException(status_code=400, detail="Invalid verification code")
    await identity.disable_mfa(session, user=global_user)
    await session.commit()
    return MessageResponse(message="MFA disabled.")


async def _load_identity_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    from app.models.identity import User

    result = await session.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


# In-memory pending MFA secrets, keyed by user id. Cleared on enable/disable
# or server restart (a restart just forces a fresh setup — MFA is opt-in).
_pending_mfa_secrets: dict[uuid.UUID, str] = {}


@router.get("/org-visibility", response_model=OrgVisibilityResponse)
async def org_visibility() -> OrgVisibilityResponse:
    """What my organisation can see (direction rule N-2 transparency).

    Returns the data classes visible to the organisation, the roles that can
    see them, and the policy version. Personal-context data is never listed.
    """
    return OrgVisibilityResponse(
        policy_version="v1",
        data_classes=[
            {
                "class": "Org training completion",
                "visible_to": "manager, admin",
                "since": "join",
            },
            {
                "class": "Org simulation outcomes",
                "visible_to": "manager, admin",
                "since": "join",
            },
            {
                "class": "Personal submissions (cases, incidents, chats)",
                "visible_to": "nobody (personal scope)",
                "since": "always",
            },
        ],
    )


@router.get("/memberships")
async def list_memberships(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict[str, object]]:
    """List the caller's ACTIVE organisation memberships (N15 context switcher).

    Returns one entry per org the user belongs to, with the company id/name,
    role and membership id, so a client can offer a personal <-> org context
    switcher. Personal context is implicit (company_id null) and not listed.
    """
    result = await session.execute(
        select(Membership, Company)
        .join(Company, Company.id == Membership.company_id)
        .where(
            Membership.user_id == user.id,
            Membership.status == MembershipStatus.ACTIVE,
        )
        .order_by(Company.name)
    )
    return [
        {
            "membership_id": str(membership.id),
            "company_id": str(company.id),
            "company_name": company.name,
            "role": membership.role.value,
        }
        for membership, company in result.all()
    ]


@router.delete("/memberships/{company_id}", response_model=MessageResponse)
async def leave_membership(
    company_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MessageResponse:
    """Leave an organisation (direction update Part 3.1d).

    Marks the caller's membership as ``left`` (personal account + personal data
    are preserved; org-origin data stays with the organisation per retention).
    The caller can no longer switch into that org context, and it disappears
    from the context switcher. Idempotent: leaving twice is a no-op message.
    """
    from app.services import identity as identity_service
    from app.services.identity import IdentityError

    try:
        await identity_service.leave_organisation(session, user_id=user.id, company_id=company_id)
    except IdentityError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    return MessageResponse(
        message="You have left the organisation. Your personal account and data are unaffected."
    )
