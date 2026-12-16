"""N1 identity + privacy tests (direction update Part 3.3).

Covers:
- individual registration + email verification
- organisation registration (company + first admin)
- invitation acceptance (new account + existing-account link)
- leaving an organisation (personal data preserved)
- context switching (personal vs org) changes the token claims
- TOTP MFA setup + verify + recovery codes
- PersonalScopedRepository isolation (owner scoping, add rejection)
- the privacy boundary: org data never leaks into personal scope and vice versa
"""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.company import Company
from app.models.identity import (
    Membership,
    MembershipRole,
    MembershipStatus,
    PlatformRoleRow,
    ShareGrant,
    User,
    UserStatus,
)
from app.repositories.personal_scoped import PersonalScopedRepository
from app.services import identity
from app.services.identity import (
    EmailAlreadyRegisteredError,
    IdentityError,
    generate_mfa_secret,
    generate_recovery_codes,
    mfa_provisioning_uri,
    verify_mfa_token,
)

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def clean(session: AsyncSession):
    """Wipe identity + company tables before each test."""
    from app.models.user_account import UserAccount

    for model in (
        ShareGrant,
        PlatformRoleRow,
        Membership,
        User,
        Company,
    ):
        await session.execute(model.__table__.delete())
    # Identity users have migration-era shadow rows in the legacy table. Clear
    # them too or the sentinel-company uniqueness constraint makes this suite
    # order-dependent after a failed/interrupted test run.
    await session.execute(UserAccount.__table__.delete())
    await session.commit()
    return session


# ---------------------------------------------------------------------------
# Individual registration + email verification
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_register_individual_creates_pending_user(clean: AsyncSession) -> None:
    user, token = await identity.register_individual(
        clean, email="NewUser@Example.com", password="Str0ngPass!", display_name="New User"
    )
    assert user.status == UserStatus.PENDING_VERIFICATION
    assert user.email_lower == "newuser@example.com"  # case-insensitive stored
    assert len(token) == 32


@pytest.mark.asyncio
async def test_register_individual_duplicate_email_rejected(clean: AsyncSession) -> None:
    await identity.register_individual(
        clean, email="dup@example.com", password="Str0ngPass!", display_name="A"
    )
    with pytest.raises(EmailAlreadyRegisteredError):
        await identity.register_individual(
            clean, email="DUP@example.com", password="Str0ngPass!", display_name="B"
        )


@pytest.mark.asyncio
async def test_verify_email_activates_user(clean: AsyncSession) -> None:
    user, token = await identity.register_individual(
        clean, email="verify@example.com", password="Str0ngPass!", display_name="V"
    )
    assert user.status == UserStatus.PENDING_VERIFICATION
    verified = await identity.verify_email(clean, raw_token=token)
    assert verified is not None
    assert verified.status == UserStatus.ACTIVE
    assert verified.email_verified_at is not None
    # Token is single-use
    assert await identity.verify_email(clean, raw_token=token) is None


@pytest.mark.asyncio
async def test_verify_email_invalid_token(clean: AsyncSession) -> None:
    assert await identity.verify_email(clean, raw_token="x" * 32) is None


# ---------------------------------------------------------------------------
# Organisation registration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_register_organisation_creates_company_and_admin(clean: AsyncSession) -> None:
    company, user, membership, token = await identity.register_organisation(
        clean,
        company_name="Acme Corp",
        admin_email="admin@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Acme Admin",
    )
    assert company.name == "Acme Corp"
    assert user.status == UserStatus.ACTIVE  # org admin is verified immediately
    assert membership.role == MembershipRole.COMPANY_ADMIN
    assert membership.status == MembershipStatus.ACTIVE
    assert membership.company_id == company.id


# ---------------------------------------------------------------------------
# Invitation acceptance
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_accept_invitation_creates_membership(clean: AsyncSession) -> None:
    company, _, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="boss@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Boss",
    )
    user, membership = await identity.accept_invitation(
        clean,
        email="worker@acme.test",
        company_id=company.id,
        role=MembershipRole.EMPLOYEE,
        password="Str0ngPass!",
        display_name="Worker",
    )
    assert user.status == UserStatus.ACTIVE
    assert membership.role == MembershipRole.EMPLOYEE
    assert membership.status == MembershipStatus.ACTIVE


@pytest.mark.asyncio
async def test_accept_invitation_links_existing_account(clean: AsyncSession) -> None:
    # An individual registers first (personal account).
    individual, _ = await identity.register_individual(
        clean, email="person@example.com", password="Str0ngPass!", display_name="Person"
    )
    await identity.verify_email(clean, raw_token=_)  # activate
    # Now an org invites that same email.
    company, _, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="boss2@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Boss2",
    )
    user, membership = await identity.accept_invitation(
        clean,
        email="person@example.com",
        company_id=company.id,
        role=MembershipRole.EMPLOYEE,
    )
    # Same global user, now with a membership.
    assert user.id == individual.id
    assert membership.company_id == company.id


@pytest.mark.asyncio
async def test_accept_invitation_new_account_requires_password(clean: AsyncSession) -> None:
    company, _, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="boss3@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Boss3",
    )
    with pytest.raises(IdentityError):
        await identity.accept_invitation(
            clean,
            email="nopw@acme.test",
            company_id=company.id,
            role=MembershipRole.EMPLOYEE,
            password=None,
        )


# ---------------------------------------------------------------------------
# Leaving an organisation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_leave_organisation_preserves_user(clean: AsyncSession) -> None:
    company, user, membership, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="leaver@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Leaver",
    )
    await identity.leave_organisation(clean, user_id=user.id, company_id=company.id)
    result = await clean.execute(select(Membership).where(Membership.user_id == user.id))
    m = result.scalar_one()
    assert m.status == MembershipStatus.LEFT
    assert m.left_at is not None
    # The global user still exists (personal account preserved).
    u_result = await clean.execute(select(User).where(User.id == user.id))
    assert u_result.scalar_one_or_none() is not None


# ---------------------------------------------------------------------------
# Authentication + context switching
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_authenticate_personal_context(clean: AsyncSession) -> None:
    user, token = await identity.register_individual(
        clean, email="solo@example.com", password="Str0ngPass!", display_name="Solo"
    )
    await identity.verify_email(clean, raw_token=token)
    result = await identity.authenticate_identity(
        clean, email="solo@example.com", password="Str0ngPass!", company_id=None
    )
    assert result.user.id == user.id
    assert result.membership is None
    assert result.redirect == "/my/dashboard"
    # Token carries personal context.
    from app.core.security import decode_access_token

    claims = decode_access_token(result.access_token)
    assert claims["ctx"] == "personal"
    assert claims["membership_id"] is None


@pytest.mark.asyncio
async def test_authenticate_org_context(clean: AsyncSession) -> None:
    company, user, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="orgadmin@acme.test",
        admin_password="Str0ngPass!",
        admin_name="OrgAdmin",
    )
    result = await identity.authenticate_identity(
        clean, email="orgadmin@acme.test", password="Str0ngPass!", company_id=company.id
    )
    assert result.membership is not None
    assert result.redirect == "/admin/dashboard"
    from app.core.security import decode_access_token

    claims = decode_access_token(result.access_token)
    assert claims["ctx"] == "org"
    assert claims["company_id"] == str(company.id)


@pytest.mark.asyncio
async def test_authenticate_wrong_password(clean: AsyncSession) -> None:
    await identity.register_individual(
        clean, email="wrongpw@example.com", password="Str0ngPass!", display_name="W"
    )
    with pytest.raises(IdentityError):
        await identity.authenticate_identity(
            clean, email="wrongpw@example.com", password="WrongPass1!", company_id=None
        )


@pytest.mark.asyncio
async def test_authenticate_pending_verification_rejected(clean: AsyncSession) -> None:
    await identity.register_individual(
        clean, email="pending@example.com", password="Str0ngPass!", display_name="P"
    )
    with pytest.raises(IdentityError):
        await identity.authenticate_identity(
            clean, email="pending@example.com", password="Str0ngPass!", company_id=None
        )


@pytest.mark.asyncio
async def test_switch_context_changes_claims(clean: AsyncSession) -> None:
    company, user, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="switcher@acme.test",
        admin_password="Str0ngPass!",
        admin_name="Switcher",
    )
    from app.core.security import decode_access_token

    # Org context token.
    org_token = await identity.switch_context(clean, user_id=user.id, company_id=company.id)
    org_claims = decode_access_token(org_token)
    assert org_claims["ctx"] == "org"
    # Personal context token.
    personal_token = await identity.switch_context(clean, user_id=user.id, company_id=None)
    personal_claims = decode_access_token(personal_token)
    assert personal_claims["ctx"] == "personal"


@pytest.mark.asyncio
async def test_switch_to_unknown_org_rejected(clean: AsyncSession) -> None:
    _, user, _, _ = await identity.register_organisation(
        clean,
        company_name="Acme",
        admin_email="nolink@acme.test",
        admin_password="Str0ngPass!",
        admin_name="NoLink",
    )
    with pytest.raises(IdentityError):
        await identity.switch_context(clean, user_id=user.id, company_id=uuid.uuid4())


@pytest.mark.asyncio
async def test_revoked_membership_context_does_not_fall_back(clean: AsyncSession) -> None:
    """A revoked org token must not silently switch to another membership."""
    from fastapi import HTTPException

    from app.api.deps import get_current_user
    from app.core.security import create_access_token

    user, verification_token = await identity.register_individual(
        clean,
        email="multi-org@example.com",
        password="Str0ngPass!",
        display_name="Multi Org",
    )
    await identity.verify_email(clean, raw_token=verification_token)

    first_company, _, first_membership, _ = await identity.register_organisation(
        clean,
        company_name="First Org",
        admin_email="first-admin@example.com",
        admin_password="Str0ngPass!",
        admin_name="First Admin",
    )
    # Link the existing global user to the first organisation and create a
    # second active membership so an unsafe fallback would be observable.
    first_membership = await identity.accept_invitation(
        clean,
        email=user.email,
        company_id=first_company.id,
        role=MembershipRole.EMPLOYEE,
        password=None,
        display_name=user.display_name,
    )
    second_company, _, _, _ = await identity.register_organisation(
        clean,
        company_name="Second Org",
        admin_email="second-admin@example.com",
        admin_password="Str0ngPass!",
        admin_name="Second Admin",
    )
    second_membership = await identity.accept_invitation(
        clean,
        email=user.email,
        company_id=second_company.id,
        role=MembershipRole.EMPLOYEE,
        password=None,
        display_name=user.display_name,
    )
    await clean.commit()

    token = create_access_token(
        user_id=user.id,
        role=MembershipRole.EMPLOYEE.value,
        company_id=first_company.id,
        department_id=None,
        team_scope=False,
        ctx="org",
        membership_id=first_membership[1].id,
    )
    first_membership[1].status = MembershipStatus.LEFT
    await clean.commit()

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(token=token, session=clean)
    assert exc_info.value.status_code == 401
    assert second_membership[1].status == MembershipStatus.ACTIVE


# ---------------------------------------------------------------------------
# TOTP MFA
# ---------------------------------------------------------------------------


def test_mfa_secret_and_verify() -> None:
    secret = generate_mfa_secret()
    assert len(secret) >= 32
    uri = mfa_provisioning_uri(secret, "user@example.com")
    assert uri.startswith("otpauth://totp/")
    # Generate a valid token and verify it.
    import pyotp

    token = pyotp.TOTP(secret).now()
    assert verify_mfa_token(secret, token) is True
    assert verify_mfa_token(secret, "000000") is False


def test_recovery_codes_unique() -> None:
    codes = generate_recovery_codes(8)
    assert len(codes) == 8
    assert len(set(codes)) == 8  # all unique


# ---------------------------------------------------------------------------
# PersonalScopedRepository isolation
# ---------------------------------------------------------------------------


class _ShareGrantRepo(PersonalScopedRepository):
    """Concrete personal repo over ShareGrant for isolation testing."""

    model = ShareGrant
    owner_column = "owner_user_id"


@pytest.mark.asyncio
async def test_personal_repo_scopes_by_owner(clean: AsyncSession) -> None:
    # Create real users so the share_grants.owner_user_id FK is satisfied.
    user_a = User(
        email="repo-a@example.com",
        email_lower="repo-a@example.com",
        display_name="A",
        password_hash="x",
        status=UserStatus.ACTIVE,
    )
    user_b = User(
        email="repo-b@example.com",
        email_lower="repo-b@example.com",
        display_name="B",
        password_hash="x",
        status=UserStatus.ACTIVE,
    )
    clean.add(user_a)
    clean.add(user_b)
    await clean.commit()

    repo_a = _ShareGrantRepo(clean, user_a.id)

    grant_a = ShareGrant(
        owner_user_id=user_a.id, item_type="case", item_id=uuid.uuid4(), company_id=None
    )
    grant_b = ShareGrant(
        owner_user_id=user_b.id, item_type="case", item_id=uuid.uuid4(), company_id=None
    )
    clean.add(grant_a)
    clean.add(grant_b)
    await clean.commit()

    # Owner A sees only their own grant.
    a_items = await repo_a.list(item_type="case")
    assert len(a_items) == 1
    assert a_items[0].owner_user_id == user_a.id
    # Owner A cannot fetch Owner B's grant by id (404 semantics).
    assert await repo_a.get(grant_b.id) is None


@pytest.mark.asyncio
async def test_personal_repo_rejects_foreign_owner(clean: AsyncSession) -> None:
    user = User(
        email="repo-c@example.com",
        email_lower="repo-c@example.com",
        display_name="C",
        password_hash="x",
        status=UserStatus.ACTIVE,
    )
    clean.add(user)
    await clean.commit()

    repo = _ShareGrantRepo(clean, user.id)
    foreign = ShareGrant(
        owner_user_id=uuid.uuid4(), item_type="case", item_id=uuid.uuid4(), company_id=None
    )
    with pytest.raises(ValueError, match="owner"):
        await repo.add(foreign)
