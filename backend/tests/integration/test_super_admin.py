"""P2-2 Super Admin console tests (UC-04/31; W-32/33; US-04/33).

US-04 AC1: create client organisations.
US-04 AC2: suspend → users blocked, data retained; duplicate name → 409.
US-33 AC1: platform dashboard shows aggregates only — no personal data.
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.company import Company
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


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

    from app.api.v1.auth import limiter

    limiter.reset()

    return application


@pytest_asyncio.fixture
async def super_admin(session_factory):
    """A company + super_admin user."""
    async with session_factory() as session:
        company = Company(
            name=f"SuperCo {uuid.uuid4().hex[:8]}",
            slug=f"superco-{uuid.uuid4().hex[:8]}",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company)
        await session.flush()

        sa = UserAccount(
            company_id=company.id,
            department_id=None,
            role=UserRole.SUPER_ADMIN,
            name="Platform Admin",
            email=f"superadmin-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("TestPass123!"),
            active=True,
        )
        session.add(sa)
        await session.commit()
        return {"company_id": str(company.id), "email": sa.email}


@pytest_asyncio.fixture
async def company_admin(session_factory):
    """A company_admin in a separate org (for role-guard tests)."""
    async with session_factory() as session:
        company = Company(
            name=f"ClientCo {uuid.uuid4().hex[:8]}",
            slug=f"clientco-{uuid.uuid4().hex[:8]}",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company)
        await session.flush()

        ca = UserAccount(
            company_id=company.id,
            department_id=None,
            role=UserRole.COMPANY_ADMIN,
            name="Client Admin",
            email=f"clientadmin-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("TestPass123!"),
            active=True,
        )
        session.add(ca)
        await session.commit()
        return {"company_id": str(company.id), "email": ca.email}


async def _login(client: AsyncClient, email: str) -> str:
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPass123!"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


class TestSuperAdminConsole:
    @pytest.mark.asyncio
    async def test_overview_aggregates_only(self, app, super_admin):
        """US-33 AC1: aggregates only — no personal data in response."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])
            r = await client.get(
                "/api/v1/platform/overview",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            data = r.json()
            assert "total_companies" in data
            assert "avg_click_rate" in data
            assert "companies" in data
            # No personal data fields anywhere
            raw = str(data).lower()
            for forbidden in ["password", "email@", "phone", "salary"]:
                assert forbidden not in raw

    @pytest.mark.asyncio
    async def test_create_company(self, app, super_admin):
        """US-04 AC1: create a client organisation."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])
            r = await client.post(
                "/api/v1/platform/companies",
                json={
                    "name": f"NewOrg {uuid.uuid4().hex[:6]}",
                    "country": "PK",
                    "timezone": "Asia/Karachi",
                    "approved_email_domains": ["neworg.example"],
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 201
            data = r.json()
            assert data["active"] is True
            assert "id" in data

    @pytest.mark.asyncio
    async def test_duplicate_company_name_409(self, app, super_admin):
        """US-04 AC2: duplicate name → 409."""
        name = f"DupeOrg {uuid.uuid4().hex[:6]}"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])
            # Create once
            r1 = await client.post(
                "/api/v1/platform/companies",
                json={"name": name, "country": "PK"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r1.status_code == 201
            # Duplicate → 409
            r2 = await client.post(
                "/api/v1/platform/companies",
                json={"name": name, "country": "PK"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r2.status_code == 409

    @pytest.mark.asyncio
    async def test_suspend_blocks_users_retains_data(self, app, super_admin, session_factory):
        """US-04 AC2: suspend → users blocked, data retained."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])

            # Create a company with an admin + employee
            cr = await client.post(
                "/api/v1/platform/companies",
                json={"name": f"SusCo {uuid.uuid4().hex[:6]}", "country": "PK"},
                headers={"Authorization": f"Bearer {token}"},
            )
            company_id = cr.json()["id"]

            ir = await client.post(
                f"/api/v1/platform/companies/{company_id}/invite-admin",
                json={"name": "Sus Admin", "email": f"susadmin-{uuid.uuid4().hex[:6]}@example.com"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert ir.status_code == 201

            # Suspend
            sr = await client.post(
                f"/api/v1/platform/companies/{company_id}/suspend",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert sr.status_code == 200
            assert sr.json()["users_blocked"] is True

            # Data retained: company still exists
            async with session_factory() as session:
                from sqlalchemy import select

                result = await session.execute(
                    select(Company).where(Company.id == uuid.UUID(company_id))
                )
                company = result.scalar_one()
                assert company is not None  # retained, not deleted
                assert company.active is False

            # User blocked: login fails
            login_r = await client.post(
                "/api/v1/auth/login",
                json={"email": ir.json()["email"], "password": ir.json()["temporary_password"]},
            )
            assert login_r.status_code in (401, 403, 429)

    @pytest.mark.asyncio
    async def test_reactivate(self, app, super_admin):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])
            cr = await client.post(
                "/api/v1/platform/companies",
                json={"name": f"ReCo {uuid.uuid4().hex[:6]}", "country": "PK"},
                headers={"Authorization": f"Bearer {token}"},
            )
            company_id = cr.json()["id"]
            await client.post(
                f"/api/v1/platform/companies/{company_id}/suspend",
                headers={"Authorization": f"Bearer {token}"},
            )
            rr = await client.post(
                f"/api/v1/platform/companies/{company_id}/reactivate",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert rr.status_code == 200
            assert rr.json()["reactivated"] is True

    @pytest.mark.asyncio
    async def test_company_admin_cannot_access_platform(self, app, company_admin):
        """Role guard: only super_admin reaches the console."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, company_admin["email"])
            r = await client.get(
                "/api/v1/platform/overview",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_invite_first_admin(self, app, super_admin):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, super_admin["email"])
            cr = await client.post(
                "/api/v1/platform/companies",
                json={"name": f"InvCo {uuid.uuid4().hex[:6]}", "country": "PK"},
                headers={"Authorization": f"Bearer {token}"},
            )
            company_id = cr.json()["id"]
            ir = await client.post(
                f"/api/v1/platform/companies/{company_id}/invite-admin",
                json={
                    "name": "First Admin",
                    "email": f"firstadmin-{uuid.uuid4().hex[:6]}@example.com",
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            assert ir.status_code == 201
            data = ir.json()
            assert "temporary_password" in data
            assert data["email"].endswith("@example.com")
