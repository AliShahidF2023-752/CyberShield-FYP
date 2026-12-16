"""Integration tests for end-to-end self-service business onboarding & credentials.

Covers:
1. Registering a business with configuration (timezone, country, approved domains,
   visibility policy, k-threshold, starter department).
2. Newly registered admin signing in via web /auth/login and reading business settings.
3. Creating departments, inviting managers with generated credentials, listing & resetting.
4. Adding employees with generated credentials (and generating credentials for roster-only
   employees) + verifying they sign in directly via /auth/login.
5. Privacy protection: never overwriting an unlinked personal user's existing password.
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.main import create_app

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
async def clean_tables(session_factory):
    from app.models.company import Company
    from app.models.company_settings import CompanySettings
    from app.models.department import Department
    from app.models.employee import Employee
    from app.models.identity import Membership, ShareGrant, User
    from app.models.user_account import UserAccount

    async def _wipe() -> None:
        async with session_factory() as s:
            await s.execute(
                text("TRUNCATE audit_logs, password_reset_tokens, refresh_sessions CASCADE")
            )
            await s.execute(ShareGrant.__table__.delete())
            await s.execute(Membership.__table__.delete())
            await s.execute(Employee.__table__.delete())
            await s.execute(CompanySettings.__table__.delete())
            await s.execute(UserAccount.__table__.delete())
            await s.execute(User.__table__.delete())
            await s.execute(Department.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    await _wipe()
    yield
    await _wipe()


@pytest.mark.asyncio
async def test_business_registration_setup_and_member_login(client: AsyncClient) -> None:
    suffix = uuid.uuid4().hex[:6]
    domain = f"biz{suffix}.example"
    admin_email = f"founder@{domain}"

    # 1. Register business with initial configuration
    reg = await client.post(
        "/api/v1/identity/register-organisation",
        json={
            "company_name": f"Nova FinTech {suffix}",
            "admin_name": "Ayesha Founder",
            "admin_email": admin_email,
            "admin_password": TEST_PW,
            "country": "AE",
            "timezone": "Asia/Dubai",
            "approved_domains": [domain],
            "members_visibility": "manager_individual",
            "k_threshold": 6,
            "initial_department": "Engineering",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["company_id"]
    assert reg_data["company_slug"].startswith("nova-fintech")

    # 2. Admin signs in via /auth/login
    login_admin = await client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": TEST_PW},
    )
    assert login_admin.status_code == 200
    admin_token = login_admin.json()["access_token"]
    assert login_admin.json()["user"]["role"] == "company_admin"
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Verify initial business & culture settings exist immediately
    settings_r = await client.get("/api/v1/settings", headers=admin_headers)
    assert settings_r.status_code == 200
    assert settings_r.json()["timezone"] == "Asia/Dubai"
    assert settings_r.json()["approved_domains"] == [domain]

    culture_r = await client.get("/api/v1/org-culture/settings", headers=admin_headers)
    assert culture_r.status_code == 200
    assert culture_r.json()["members_visibility"] == "manager_individual"
    assert culture_r.json()["k_threshold"] == 6

    # Starter department created automatically + create another department
    depts_r = await client.get("/api/v1/admin/departments", headers=admin_headers)
    assert depts_r.status_code == 200
    depts = depts_r.json()
    assert len(depts) == 1
    assert depts[0]["name"] == "Engineering"

    finance_r = await client.post(
        "/api/v1/admin/departments",
        headers=admin_headers,
        json={"name": "Finance", "description": "Treasury team"},
    )
    assert finance_r.status_code == 201
    finance_id = finance_r.json()["id"]

    # 3. Admin invites manager with immediate credentials
    mgr_email = f"mgr@{domain}"
    mgr_r = await client.post(
        "/api/v1/admin/managers/invite",
        headers=admin_headers,
        json={
            "name": "Tariq Manager",
            "email": mgr_email,
            "role": "department_manager",
            "department_id": finance_id,
            "generate_credentials": True,
        },
    )
    assert mgr_r.status_code == 201
    mgr_pw = mgr_r.json()["temporary_password"]
    assert mgr_pw

    # Manager shows up in GET /admin/managers
    mgr_list = await client.get("/api/v1/admin/managers", headers=admin_headers)
    assert mgr_list.status_code == 200
    assert any(m["email"] == mgr_email for m in mgr_list.json())

    # Manager logs in via web /auth/login using generated credentials
    mgr_login = await client.post(
        "/api/v1/auth/login",
        json={"email": mgr_email, "password": mgr_pw},
    )
    assert mgr_login.status_code == 200
    assert mgr_login.json()["user"]["role"] == "department_manager"

    # 4. Admin adds employee with immediate credentials
    emp1_email = f"sara@{domain}"
    emp1_r = await client.post(
        "/api/v1/admin/employees",
        headers=admin_headers,
        json={
            "name": "Sara Staff",
            "email": emp1_email,
            "department_id": finance_id,
            "job_title": "Analyst",
            "generate_credentials": True,
        },
    )
    assert emp1_r.status_code == 201
    emp1_pw = emp1_r.json()["temporary_password"]
    assert emp1_pw
    assert emp1_r.json()["has_login"] is True

    # Employee 1 logs in directly via /auth/login
    emp1_login = await client.post(
        "/api/v1/auth/login",
        json={"email": emp1_email, "password": emp1_pw},
    )
    assert emp1_login.status_code == 200
    assert emp1_login.json()["user"]["role"] == "employee"

    # 5. Roster-only employee can have credentials generated afterward
    emp2_email = f"bilal@{domain}"
    emp2_r = await client.post(
        "/api/v1/admin/employees",
        headers=admin_headers,
        json={
            "name": "Bilal Staff",
            "email": emp2_email,
            "department_id": depts[0]["id"],
            "generate_credentials": False,
        },
    )
    assert emp2_r.status_code == 201
    assert emp2_r.json()["has_login"] is False
    emp2_id = emp2_r.json()["id"]

    gen_r = await client.post(
        f"/api/v1/admin/employees/{emp2_id}/generate-credentials",
        headers=admin_headers,
    )
    assert gen_r.status_code == 200
    emp2_pw = gen_r.json()["temporary_password"]
    assert emp2_pw

    emp2_login = await client.post(
        "/api/v1/auth/login",
        json={"email": emp2_email, "password": emp2_pw},
    )
    assert emp2_login.status_code == 200
    assert emp2_login.json()["user"]["role"] == "employee"


@pytest.mark.asyncio
async def test_invalid_template_status_returns_validation_error(client: AsyncClient) -> None:
    """Enum query filters should return 422, not an uncaught server error."""
    suffix = uuid.uuid4().hex[:6]
    domain = f"filter{suffix}.example"
    reg = await client.post(
        "/api/v1/identity/register-organisation",
        json={
            "company_name": f"Filter Test {suffix}",
            "admin_name": "Filter Owner",
            "admin_email": f"owner@{domain}",
            "admin_password": TEST_PW,
            "approved_domains": [domain],
            "initial_department": "Security",
        },
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": f"owner@{domain}", "password": TEST_PW},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await client.get(
        "/api/v1/campaigns/templates?approval_status=not-a-status",
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_generate_credentials_does_not_overwrite_personal_user_password(
    client: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:6]
    domain = f"safe{suffix}.example"
    personal_email = f"indep@{domain}"
    personal_pw = f"PersonalOnly!{suffix}"

    # Existing independent personal user registers first
    await client.post(
        "/api/v1/identity/register",
        json={"email": personal_email, "password": personal_pw, "display_name": "Indep"},
    )

    # Company registers and creates an employee roster entry with the same email
    admin_email = f"admin@{domain}"
    await client.post(
        "/api/v1/identity/register-organisation",
        json={
            "company_name": f"SafeCo {suffix}",
            "admin_name": "Admin",
            "admin_email": admin_email,
            "admin_password": TEST_PW,
        },
    )
    login_r = await client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": TEST_PW},
    )
    headers = {"Authorization": f"Bearer {login_r.json()['access_token']}"}
    depts = (await client.get("/api/v1/admin/departments", headers=headers)).json()

    emp_r = await client.post(
        "/api/v1/admin/employees",
        headers=headers,
        json={
            "name": "Indep Employee",
            "email": personal_email,
            "department_id": depts[0]["id"],
            "generate_credentials": True,
        },
    )
    assert emp_r.status_code == 201
    data = emp_r.json()
    assert data["existing_account"] is True
    assert data["temporary_password"] is None
    assert data["invitation_url"] is not None
