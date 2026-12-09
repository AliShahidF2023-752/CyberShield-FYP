"""P2-1 Employee portal tests (UC-34, W-25; US-25).

US-25 AC1: employees see only their own data — there is no employee-id
parameter anywhere in the API; the token carries the identity.
US-25 AC2: friendly empty state when no risk profile / assignments exist.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee, EnrollmentStatus
from app.models.risk import ConfidenceLevel, RiskProfile, RiskTier
from app.models.training import AssignmentStatus, ModuleTopic, TrainingAssignment, TrainingModule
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

    # Reset rate-limiter state so repeated test logins don't hit 5/15min
    from app.api.v1.auth import limiter

    limiter.reset()

    return application


async def _seed_org(session_factory) -> dict:
    """Create company + dept + admin + employee + employee-user in the test DB."""
    from app.models.company import Company

    async with session_factory() as session:
        company = Company(
            name=f"TestCo {uuid.uuid4().hex[:8]}",
            slug=f"testco-{uuid.uuid4().hex[:8]}",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company)
        await session.flush()

        dept = Department(company_id=company.id, name="Eng", description="Engineering")
        session.add(dept)
        await session.flush()

        admin = UserAccount(
            company_id=company.id,
            department_id=dept.id,
            role=UserRole.COMPANY_ADMIN,
            name="Admin",
            email=f"admin-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("TestPass123!"),
            active=True,
        )
        emp_user = UserAccount(
            company_id=company.id,
            department_id=dept.id,
            role=UserRole.EMPLOYEE,
            name="Emp One",
            email=f"emp1-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("TestPass123!"),
            active=True,
        )
        other_user = UserAccount(
            company_id=company.id,
            department_id=dept.id,
            role=UserRole.EMPLOYEE,
            name="Emp Two",
            email=f"emp2-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("TestPass123!"),
            active=True,
        )
        session.add_all([admin, emp_user, other_user])
        await session.flush()

        emp = Employee(
            company_id=company.id,
            department_id=dept.id,
            manager_id=admin.id,
            name="Emp One",
            email=emp_user.email,
            active=True,
            consent_status=ConsentStatus.GRANTED,
            consent_recorded_at=datetime.now(UTC),
            enrollment_status=EnrollmentStatus.ENROLLED,
        )
        other_emp = Employee(
            company_id=company.id,
            department_id=dept.id,
            manager_id=admin.id,
            name="Emp Two",
            email=other_user.email,
            active=True,
            consent_status=ConsentStatus.GRANTED,
            consent_recorded_at=datetime.now(UTC),
            enrollment_status=EnrollmentStatus.ENROLLED,
        )
        session.add_all([emp, other_emp])
        await session.flush()

        # Risk profile for emp one only
        profile = RiskProfile(
            company_id=company.id,
            employee_id=emp.id,
            overall_score=62,
            tier=RiskTier.AT_RISK,
            confidence=ConfidenceLevel.MEDIUM,
            risky_clicks=2,
            threats_reported=1,
            training_completed=1,
        )
        session.add(profile)
        await session.commit()

        return {
            "company_id": str(company.id),
            "admin_email": admin.email,
            "emp_email": emp_user.email,
            "other_emp_email": other_user.email,
            "emp_id": str(emp.id),
            "other_emp_id": str(other_emp.id),
        }


@pytest_asyncio.fixture
async def org(session_factory):
    return await _seed_org(session_factory)


async def _login(client: AsyncClient, email: str) -> str:
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPass123!"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


class TestEmployeePortal:
    @pytest.mark.asyncio
    async def test_summary_own_data(self, app, org):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            r = await client.get(
                "/api/v1/me/summary",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            data = r.json()
            assert data["score"] == 62
            assert data["tier"] == "at_risk"
            assert data["risky_clicks"] == 2
            assert data["threats_reported"] == 1
            # Reasons are present and plain-language
            assert len(data["reasons"]) > 0
            assert any("simulation link click" in x["detail"] for x in data["reasons"])

    @pytest.mark.asyncio
    async def test_summary_friendly_empty_state(self, app, org):
        """US-25 AC2: no profile -> baseline 85, not an error."""
        # The second employee has no risk profile (created without one)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["other_emp_email"])
            r = await client.get(
                "/api/v1/me/summary",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            data = r.json()
            assert data["score"] == 85
            assert data["tier"] == "developing"
            assert any(
                "baseline" in x["detail"].lower() or "No simulation" in x["detail"]
                for x in data["reasons"]
            )

    @pytest.mark.asyncio
    async def test_manager_cannot_access_portal(self, app, org):
        """Role guard: the portal is employee-only."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["admin_email"])
            r = await client.get(
                "/api/v1/me/summary",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_no_cross_employee_access(self, app, org):
        """US-25 AC1: there is no employee-id parameter — one employee
        cannot request another's data even by guessing ids in the path."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            # Try to reach another employee's data via path manipulation
            for path in [
                f"/api/v1/me/summary?employee_id={org['other_emp_id']}",
                f"/api/v1/me/{org['other_emp_id']}/summary",
                "/api/v1/me/summary/other",
            ]:
                r = await client.get(path, headers={"Authorization": f"Bearer {token}"})
                # Query params are ignored (own data) or 404/422 — never other data
                if r.status_code == 200:
                    assert r.json()["email"] == org["emp_email"]
                else:
                    assert r.status_code in (404, 422)

    @pytest.mark.asyncio
    async def test_training_list_own_only(self, app, session_factory, org):
        async with session_factory() as session:
            module = TrainingModule(
                company_id=uuid.UUID(org["company_id"]),
                title="Test Module",
                slug=f"test-{uuid.uuid4().hex[:8]}",
                topic=ModuleTopic.PHISHING_LINK_RECOGNITION,
                content_md="# Test",
            )
            session.add(module)
            await session.flush()

            # Assignment for emp one
            result2 = await session.execute(
                select(Employee).where(Employee.email == org["emp_email"])
            )
            emp = result2.scalar_one()
            assignment = TrainingAssignment(
                company_id=uuid.UUID(org["company_id"]),
                employee_id=emp.id,
                module_id=module.id,
                status=AssignmentStatus.ASSIGNED,
                priority=2,
                assigned_at=datetime.now(UTC),
                trigger_reason="2 simulation clicks",
            )
            session.add(assignment)
            await session.commit()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            r = await client.get(
                "/api/v1/me/training",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            items = r.json()
            assert len(items) == 1
            assert items[0]["module_title"] == "Test Module"
            assert items[0]["status"] == "assigned"

    @pytest.mark.asyncio
    async def test_consent_notice(self, app, org):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            r = await client.get(
                "/api/v1/me/consent",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            data = r.json()
            assert data["consent_status"] == "granted"
            assert data["show_notice"] is False  # consent already recorded

    @pytest.mark.asyncio
    async def test_report_phishing(self, app, session_factory, org):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            r = await client.post(
                "/api/v1/me/report",
                json={"description": "Suspicious login email asking for my password"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 201
            assert r.json()["recorded"] is True

            # Verify the event was recorded
            from app.models.security_event import EventType, SecurityEvent

            async with session_factory() as session:
                result = await session.execute(
                    select(SecurityEvent).where(
                        SecurityEvent.event_type == EventType.THREAT_REPORTED
                    )
                )
                events = result.scalars().all()
                assert len(events) >= 1

    @pytest.mark.asyncio
    async def test_history_empty(self, app, org):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _login(client, org["emp_email"])
            r = await client.get(
                "/api/v1/me/history",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 200
            assert isinstance(r.json(), list)
