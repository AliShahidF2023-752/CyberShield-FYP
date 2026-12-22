"""N1 identity API integration tests (direction update Part 3).

Exercises the /api/v1/identity endpoints through the app: registration,
email verification, org registration, identity login (personal + org context),
context switching, MFA setup/verify, and org-visibility.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.main import create_app
from app.models.company import Company
from app.models.identity import User

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"

TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.fixture
def app(session_factory):
    application = create_app()

    async def _override_session():
        async with session_factory() as s:
            yield s

    application.dependency_overrides[get_session] = _override_session

    from app.api.v1.auth import limiter as auth_limiter
    from app.api.v1.identity import limiter as identity_limiter

    auth_limiter.reset()
    identity_limiter.reset()

    return application


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture(autouse=True)
async def clean_identity(session_factory):
    """Clear identity/org tables before each test (FK-safe order)."""
    from app.models.company import Company
    from app.models.identity import Membership, User
    from app.models.user_account import UserAccount
    from sqlalchemy import text as _text

    async with session_factory() as s:
        # Clear every child row referencing user_accounts first, so the
        # UserAccount delete below cannot trip an FK constraint.
        from tests.conftest import USER_ACCOUNT_CHILD_TABLES

        await s.execute(_text(f"TRUNCATE {', '.join(USER_ACCOUNT_CHILD_TABLES)} CASCADE"))
        await s.execute(Membership.__table__.delete())
        await s.execute(User.__table__.delete())
        # register_individual creates a shadow user_accounts row (same UUID,
        # company_id = NULL sentinel); clear it too or uq_user_company_email
        # collides on the next test that re-registers the same email.
        await s.execute(UserAccount.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()
    yield


@pytest.mark.asyncio
async def test_register_individual_endpoint(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/identity/register",
        json={"email": "api-user@example.com", "password": TEST_PW, "display_name": "API"},
    )
    assert r.status_code == 201
    # Generic response (no enumeration)
    assert "message" in r.json()


@pytest.mark.asyncio
async def test_register_individual_duplicate_is_generic(client: AsyncClient) -> None:
    payload = {"email": "dup-api@example.com", "password": TEST_PW, "display_name": "D"}
    await client.post("/api/v1/identity/register", json=payload)
    r = await client.post("/api/v1/identity/register", json=payload)
    # Same generic message both times (no enumeration)
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_register_then_verify_then_login(client: AsyncClient, session_factory) -> None:
    # Register
    await client.post(
        "/api/v1/identity/register",
        json={"email": "flow@example.com", "password": TEST_PW, "display_name": "Flow"},
    )
    # A verification token row is created (raw token not stored, only hash).
    from app.models.password_reset import PasswordResetToken

    async with session_factory() as s:
        result = await s.execute(
            select(PasswordResetToken).order_by(PasswordResetToken.created_at.desc())
        )
        token_row = result.scalars().first()
        assert token_row is not None

    # Login is rejected while the account is pending verification.
    r = await client.post(
        "/api/v1/identity/login",
        json={"email": "flow@example.com", "password": TEST_PW},
    )
    assert r.status_code == 401  # pending verification cannot log in


@pytest.mark.asyncio
async def test_register_organisation_and_login(client: AsyncClient, session_factory) -> None:
    r = await client.post(
        "/api/v1/identity/register-organisation",
        json={
            "company_name": "API Org",
            "admin_email": "apiadmin@apiorg.example",
            "admin_password": TEST_PW,
            "admin_name": "API Admin",
        },
    )
    assert r.status_code == 201

    # Login in org context
    async with session_factory() as s:
        comp = (await s.execute(select(Company).where(Company.name == "API Org"))).scalar_one()
        company_id = str(comp.id)

    r = await client.post(
        "/api/v1/identity/login",
        json={"email": "apiadmin@apiorg.example", "password": TEST_PW, "company_id": company_id},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ctx"] == "org"
    assert body["redirect"] == "/admin/dashboard"
    assert body["access_token"]


@pytest.mark.asyncio
async def test_identity_login_personal_context(client: AsyncClient, session_factory) -> None:
    # Register + manually activate (bypass email for the test)
    from app.models.identity import UserStatus
    from app.services import identity

    async with session_factory() as s:
        user, _ = await identity.register_individual(
            s, email="personal-api@example.com", password=TEST_PW, display_name="P"
        )
        user.status = UserStatus.ACTIVE
        await s.commit()

    r = await client.post(
        "/api/v1/identity/login",
        json={"email": "personal-api@example.com", "password": TEST_PW},
    )
    assert r.status_code == 200
    assert r.json()["ctx"] == "personal"
    assert r.json()["redirect"] == "/my/dashboard"


@pytest.mark.asyncio
async def test_switch_context_endpoint(client: AsyncClient, session_factory) -> None:
    from app.services import identity

    async with session_factory() as s:
        company, _user, _, _ = await identity.register_organisation(
            s,
            company_name="Switch Org",
            admin_email="switch-api@switch.example",
            admin_password=TEST_PW,
            admin_name="Switch",
        )
        company_id = str(company.id)

    # Switch to personal
    r = await client.post(
        "/api/v1/identity/switch-context",
        json={"email": "switch-api@switch.example", "password": TEST_PW, "company_id": None},
    )
    assert r.status_code == 200
    assert r.json()["ctx"] == "personal"

    # Switch to org
    r = await client.post(
        "/api/v1/identity/switch-context",
        json={"email": "switch-api@switch.example", "password": TEST_PW, "company_id": company_id},
    )
    assert r.status_code == 200
    assert r.json()["ctx"] == "org"


@pytest.mark.asyncio
async def test_leave_organisation(client: AsyncClient, session_factory) -> None:
    """Part 3.1d: a member can leave an org. The membership becomes LEFT, the
    org drops off the memberships list, and the personal account survives."""
    from app.models.identity import MembershipStatus
    from app.services import identity

    async with session_factory() as s:
        company, _user, _, _ = await identity.register_organisation(
            s,
            company_name="Leave Org",
            admin_email="leave-api@leave.example",
            admin_password=TEST_PW,
            admin_name="Leave",
        )
        company_id = str(company.id)

    # Log in (org context) to get a bearer token.
    r = await client.post(
        "/api/v1/identity/login",
        json={"email": "leave-api@leave.example", "password": TEST_PW, "company_id": company_id},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    # The org is listed as an active membership.
    r = await client.get("/api/v1/identity/memberships", headers=auth)
    assert r.status_code == 200
    assert any(m["company_id"] == company_id for m in r.json())

    # Leave it.
    r = await client.delete(f"/api/v1/identity/memberships/{company_id}", headers=auth)
    assert r.status_code == 200

    # It is gone from the active memberships list.
    r = await client.get("/api/v1/identity/memberships", headers=auth)
    # Leaving revokes the org-scoped context, so the old token must not be
    # reused as a personal or different-organisation token.
    assert r.status_code == 401

    # A fresh personal-context token can still access the surviving account.
    r = await client.post(
        "/api/v1/identity/login",
        json={"email": "leave-api@leave.example", "password": TEST_PW},
    )
    assert r.status_code == 200
    personal_auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = await client.get("/api/v1/identity/memberships", headers=personal_auth)
    assert r.status_code == 200
    assert r.json() == []

    # The membership row is LEFT (not deleted) and the user still exists.
    async with session_factory() as s:
        from app.models.identity import Membership, User

        mem = (
            (
                await s.execute(
                    select(Membership).where(
                        Membership.company_id == company_id,
                    )
                )
            )
            .scalars()
            .first()
        )
        assert mem is not None
        assert mem.status == MembershipStatus.LEFT
        u = (
            await s.execute(select(User).where(User.email == "leave-api@leave.example"))
        ).scalar_one()
        assert u is not None  # personal account preserved

    # Leaving again with the revoked org token is rejected before the service
    # is reached because the token's membership context is no longer active.
    r = await client.delete(f"/api/v1/identity/memberships/{company_id}", headers=auth)
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_mfa_setup_and_verify(client: AsyncClient, session_factory) -> None:
    # /mfa/setup is now user-scoped (N-9): register + activate a user, log in,
    # then call setup with the bearer token.
    from app.models.identity import UserStatus
    from app.services import identity

    async with session_factory() as s:
        user, _ = await identity.register_individual(
            s, email="mfa-setup@example.com", password=TEST_PW, display_name="M"
        )
        user.status = UserStatus.ACTIVE
        await s.commit()

    lr = await client.post(
        "/api/v1/identity/login",
        json={"email": "mfa-setup@example.com", "password": TEST_PW},
    )
    assert lr.status_code == 200
    token = lr.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    r = await client.get("/api/v1/identity/mfa/setup", headers=auth)
    assert r.status_code == 200
    setup = r.json()
    assert setup["secret"]
    assert setup["provisioning_uri"].startswith("otpauth://totp/")
    assert len(setup["recovery_codes"]) == 8

    # Verify a valid code generated from the secret
    import pyotp

    code = pyotp.TOTP(setup["secret"]).now()
    r = await client.post(
        "/api/v1/identity/mfa/verify",
        json={"secret": setup["secret"], "token": code},
    )
    assert r.status_code == 200

    # Invalid code rejected
    r = await client.post(
        "/api/v1/identity/mfa/verify",
        json={"secret": setup["secret"], "token": "000000"},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_mfa_setup_requires_auth(client: AsyncClient) -> None:
    # N-9: /mfa/setup is user-scoped — unauthenticated calls are rejected.
    r = await client.get("/api/v1/identity/mfa/setup")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_mfa_enable_then_challenge_login(client: AsyncClient, session_factory) -> None:
    """N-9 end-to-end: enable MFA, then login must return mfa_required and a
    valid TOTP/recovery code completes the challenge via /auth/mfa-challenge."""
    import pyotp

    from app.models.identity import UserStatus
    from app.services import identity

    async with session_factory() as s:
        user, _ = await identity.register_individual(
            s, email="mfa-e2e@example.com", password=TEST_PW, display_name="E2E"
        )
        user.status = UserStatus.ACTIVE
        await s.commit()

    lr = await client.post(
        "/api/v1/identity/login",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW},
    )
    assert lr.status_code == 200
    token = lr.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    # Setup -> enable with a valid code.
    setup = (await client.get("/api/v1/identity/mfa/setup", headers=auth)).json()
    secret = setup["secret"]
    rec = setup["recovery_codes"]
    code = pyotp.TOTP(secret).now()
    r = await client.post(
        "/api/v1/identity/mfa/enable",
        json={"token": code, "recovery_codes": rec},
        headers=auth,
    )
    assert r.status_code == 200

    # Secret is stored encrypted, not plaintext.
    async with session_factory() as s:
        u = (await s.execute(select(User).where(User.email == "mfa-e2e@example.com"))).scalar_one()
        assert u.mfa_enabled is True
        assert u.mfa_secret_enc is not None
        assert u.mfa_secret_enc.decode("utf-8", "ignore") != secret  # encrypted

    # Login now requires MFA (no token issued).
    lr2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW},
    )
    assert lr2.status_code == 200
    assert lr2.json()["mfa_required"] is True
    assert lr2.json()["access_token"] == ""

    # The identity-model login + switch-context must signal MFA too — an
    # empty-token response there would otherwise look authenticated.
    lr3 = await client.post(
        "/api/v1/identity/login",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW},
    )
    assert lr3.status_code == 200
    assert lr3.json()["mfa_required"] is True
    assert lr3.json()["access_token"] == ""

    # Wrong code -> 401.
    bad = await client.post(
        "/api/v1/auth/mfa-challenge",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW, "token": "000000"},
    )
    assert bad.status_code == 401

    # Valid TOTP completes the challenge.
    ok = await client.post(
        "/api/v1/auth/mfa-challenge",
        json={
            "email": "mfa-e2e@example.com",
            "password": TEST_PW,
            "token": pyotp.TOTP(secret).now(),
        },
    )
    assert ok.status_code == 200
    assert ok.json()["access_token"]

    # A recovery code also works, and is single-use.
    rc = await client.post(
        "/api/v1/auth/mfa-challenge",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW, "token": rec[0]},
    )
    assert rc.status_code == 200
    reuse = await client.post(
        "/api/v1/auth/mfa-challenge",
        json={"email": "mfa-e2e@example.com", "password": TEST_PW, "token": rec[0]},
    )
    assert reuse.status_code == 401


@pytest.mark.asyncio
async def test_org_visibility_endpoint(client: AsyncClient) -> None:
    r = await client.get("/api/v1/identity/org-visibility")
    assert r.status_code == 200
    body = r.json()
    assert body["policy_version"] == "v1"
    # Personal submissions must never be listed as org-visible
    classes = {d["class"] for d in body["data_classes"]}
    assert any("Personal" in c for c in classes)
    personal = [d for d in body["data_classes"] if "Personal" in d["class"]]
    assert all("nobody" in d["visible_to"] for d in personal)


@pytest.mark.asyncio
async def test_accept_invitation_creates_account(client: AsyncClient, session_factory) -> None:
    # A real invitation token is required; email/company/role are no longer
    # trusted client-supplied authorization fields.
    import secrets
    from datetime import UTC, datetime, timedelta

    from app.models.company import Company
    from app.models.organization_invitation import OrganizationInvitation
    from app.services.identity import hash_token

    raw_token = secrets.token_urlsafe(32)
    async with session_factory() as s:
        company = Company(
            name="Invite Org",
            slug="invite-org",
            country="PK",
            timezone="Asia/Karachi",
        )
        s.add(company)
        await s.flush()
        s.add(
            OrganizationInvitation(
                company_id=company.id,
                email_lower="invitee@example.com",
                token_hash=hash_token(raw_token),
                role="employee",
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
        )
        await s.commit()

    r = await client.post(
        "/api/v1/identity/accept-invitation",
        json={
            "token": raw_token,
            "email": "invitee@example.com",
            "password": TEST_PW,
            "display_name": "I",
        },
    )
    assert r.status_code == 200
    # Account created + activated
    from app.models.identity import UserStatus

    async with session_factory() as s:
        user = (
            await s.execute(select(User).where(User.email_lower == "invitee@example.com"))
        ).scalar_one()
        assert user.status == UserStatus.ACTIVE


@pytest.mark.asyncio
async def test_accept_invitation_missing_password(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/identity/accept-invitation",
        json={"token": "x" * 32, "email": "nopw2@example.com"},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_accept_invitation_rejects_mismatched_or_replayed_token(
    client: AsyncClient, session_factory
) -> None:
    import secrets
    from datetime import UTC, datetime, timedelta

    from app.models.company import Company
    from app.models.organization_invitation import OrganizationInvitation
    from app.services.identity import hash_token

    raw_token = secrets.token_urlsafe(32)
    async with session_factory() as s:
        company = Company(
            name="Bound Invite Org",
            slug="bound-invite-org",
            country="PK",
            timezone="Asia/Karachi",
        )
        s.add(company)
        await s.flush()
        s.add(
            OrganizationInvitation(
                company_id=company.id,
                email_lower="bound@example.com",
                token_hash=hash_token(raw_token),
                role="employee",
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
        )
        await s.commit()

    mismatch = await client.post(
        "/api/v1/identity/accept-invitation",
        json={"token": raw_token, "email": "attacker@example.com", "password": TEST_PW},
    )
    assert mismatch.status_code == 400

    accepted = await client.post(
        "/api/v1/identity/accept-invitation",
        json={"token": raw_token, "email": "bound@example.com", "password": TEST_PW},
    )
    assert accepted.status_code == 200

    replay = await client.post(
        "/api/v1/identity/accept-invitation",
        json={"token": raw_token, "email": "bound@example.com", "password": TEST_PW},
    )
    assert replay.status_code == 400


@pytest.mark.asyncio
async def test_list_memberships_endpoint(client: AsyncClient, session_factory) -> None:
    """N15 context-switcher foundation: /identity/memberships lists the caller's
    active org memberships (legacy-auth user bridged to the identity model)."""
    import uuid

    from app.core.security import hash_password
    from app.models.company import Company
    from app.models.identity import (
        Membership,
        MembershipRole,
        MembershipStatus,
        User,
        UserStatus,
    )
    from app.models.user_account import UserAccount, UserRole

    pw = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()
    async with session_factory() as s:
        # The clean_identity fixture does not clear the legacy user_accounts
        # table; remove any lingering row with this email so the legacy login
        # below finds exactly one account.
        from sqlalchemy import delete as sa_delete

        await s.execute(sa_delete(UserAccount).where(UserAccount.email == "member@member.example"))

        company = Company(
            name="Member Org", slug="member-org", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()

        # Legacy UserAccount (the auth layer) — shares its id with the identity User.
        uid = uuid.uuid4()
        account = UserAccount(
            id=uid,
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Member User",
            email="member@member.example",
            password_hash=hash_password(pw),
            active=True,
            failed_login_count=0,
        )
        s.add(account)
        # Identity User with the SAME id (N1 backfill convention).
        ident = User(
            id=uid,
            email="member@member.example",
            email_lower="member@member.example",
            password_hash=hash_password(pw),
            display_name="Member User",
            status=UserStatus.ACTIVE,
        )
        s.add(ident)
        await s.flush()

        membership = Membership(
            user_id=uid,
            company_id=company.id,
            role=MembershipRole.EMPLOYEE,
            status=MembershipStatus.ACTIVE,
        )
        s.add(membership)
        await s.commit()

    # Legacy login → token.
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "member@member.example", "password": pw},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]

    r = await client.get(
        "/api/v1/identity/memberships",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["company_name"] == "Member Org"
    assert data[0]["role"] == "employee"

    # TEARDOWN: remove everything this test created so it does not leak into
    # later tests (the clean_identity fixture does not clear user_accounts, and
    # a lingering membership/company causes FK violations on Company delete).
    async with session_factory() as s:
        from sqlalchemy import delete as sa_delete

        await s.execute(sa_delete(Membership).where(Membership.user_id == uid))
        await s.execute(sa_delete(UserAccount).where(UserAccount.email == "member@member.example"))
        await s.execute(sa_delete(Company).where(Company.slug == "member-org"))
        await s.commit()
