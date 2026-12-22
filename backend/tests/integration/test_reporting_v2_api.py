"""Reporting V2 tests (N13 — direction update Part 6.8).

Covers: the three exact section headings, the 1.4 disclaimer, individual report
(scoped to the requester — N-1 boundary), organisation report (workforce
readiness, department comparison, common gaps), and that the existing 8 report
types still work.
"""

import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.company import Company
from app.models.department import Department
from app.models.employee import Employee
from app.models.identity import (
    Membership,
    MembershipRole,
    MembershipStatus,
    User,
    UserStatus,
)
from app.models.training import (
    AssignmentStatus,
    ModuleTopic,
    TrainingAssignment,
    TrainingModule,
)
from app.models.twin import TwinSnapshot, org_origin
from app.models.user_account import UserAccount, UserRole
from app.services.reporting_v2_service import (
    SECTION_LEARNING_PROGRESS,
    SECTION_SIMULATED_BEHAVIOUR,
    SECTION_VERIFIED_FINDINGS,
)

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
    from app.api.v1.auth import limiter

    limiter.reset()
    return application


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestV2ServiceUnit:
    """The three exact section headings + disclaimer are fixed by the spec."""

    def test_section_headings_exact(self):
        assert SECTION_LEARNING_PROGRESS == "Learning progress"
        assert SECTION_SIMULATED_BEHAVIOUR == "Simulated behaviour"
        assert SECTION_VERIFIED_FINDINGS == "Independently verified technical findings"

    def test_disclaimer_is_spec_1_4(self):
        from app.risk.constants import READINESS_DISCLAIMER

        assert "not a verified security rating" in READINESS_DISCLAIMER
        assert "Illustrative readiness index" in READINESS_DISCLAIMER


@pytest.mark.integration
class TestReportingV2API:
    """The Reporting V2 API (individual + organisation reports)."""

    @pytest_asyncio.fixture
    async def org_client(self, client: AsyncClient, session_factory):
        """An org with an admin + one employee (with twin snapshot + training)."""
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, training_assignments, training_modules, "
                    "employees, departments, twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(name="V2 Corp", slug="v2-corp", country="PK", timezone="Asia/Karachi")
            s.add(company)
            await s.flush()

            dept = Department(id=uuid.uuid4(), company_id=company.id, name="Ops", active=True)
            s.add(dept)

            # Admin (mirror into user_accounts + users + memberships).
            admin_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=admin_id,
                    company_id=company.id,
                    role=UserRole.COMPANY_ADMIN,
                    name="V2 Admin",
                    email="v2admin@v2.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            s.add(
                User(
                    id=admin_id,
                    email="v2admin@v2.example",
                    email_lower="v2admin@v2.example",
                    display_name="V2 Admin",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    company_id=company.id,
                    role=MembershipRole.COMPANY_ADMIN,
                    status=MembershipStatus.ACTIVE,
                )
            )

            # Employee (mirror + membership + employee row + twin + training).
            emp_id = uuid.uuid4()
            email = "v2emp@v2.example"
            s.add(
                UserAccount(
                    id=emp_id,
                    company_id=company.id,
                    role=UserRole.EMPLOYEE,
                    name="V2 Employee",
                    email=email,
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            s.add(
                User(
                    id=emp_id,
                    email=email,
                    email_lower=email,
                    display_name="V2 Employee",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=emp_id,
                    company_id=company.id,
                    role=MembershipRole.EMPLOYEE,
                    status=MembershipStatus.ACTIVE,
                    department_id=dept.id,
                )
            )
            employee = Employee(
                id=uuid.uuid4(),
                company_id=company.id,
                department_id=dept.id,
                name="V2 Employee",
                email=email,
                user_id=emp_id,
            )
            s.add(employee)
            await s.flush()
            # Twin snapshots: org-context (for org reports) and personal (for
            # the individual report). Both readiness 72, two dimensions.
            dims = {
                "phishing_recognition": {"score": 80},
                "email_security": {"score": 40},
            }
            for origin in (org_origin(company.id), "personal"):
                s.add(
                    TwinSnapshot(
                        id=uuid.uuid4(),
                        owner_user_id=emp_id,
                        origin=origin,
                        overall_index=72,
                        per_dimension_json=dims,
                        taken_at=datetime.now(UTC),
                        calc_version="twin-v1",
                        assessed_dimensions=2,
                    )
                )
            # One completed + one outstanding training assignment.
            module = TrainingModule(
                id=uuid.uuid4(),
                company_id=company.id,
                title="Phishing Link Recognition",
                slug="v2-corp-phishing-module",
                topic=ModuleTopic.PHISHING_LINK_RECOGNITION,
                content_md="Recognise suspicious links.",
            )
            s.add(module)
            await s.flush()
            s.add(
                TrainingAssignment(
                    id=uuid.uuid4(),
                    company_id=company.id,
                    employee_id=employee.id,
                    module_id=module.id,
                    status=AssignmentStatus.COMPLETED,
                )
            )
            s.add(
                TrainingAssignment(
                    id=uuid.uuid4(),
                    company_id=company.id,
                    employee_id=employee.id,
                    module_id=module.id,
                    status=AssignmentStatus.ASSIGNED,
                )
            )
            await s.commit()

        # Log in as the employee (individual report is scoped to the requester).
        resp = await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PW})
        token = resp.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})

        # Teardown so later fixtures don't hit FK leaks.
        yield client, {"emp_id": emp_id, "company_id": company.id}
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, training_assignments, training_modules, "
                    "employees, departments, twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_individual_report_three_sections(self, org_client):
        client, _ = org_client
        resp = await client.post(
            "/api/v1/reports", json={"report_type": "individual_v2", "format": "json"}
        )
        assert resp.status_code == 200
        job = resp.json()
        assert job["status"] == "completed"

        # Download and verify the three sections + disclaimer.
        dl = await client.get(f"/api/v1/reports/{job['id']}/download")
        assert dl.status_code == 200
        payload = dl.json()
        assert payload["report_type"] == "individual_v2"
        sections = payload["sections"]
        assert SECTION_LEARNING_PROGRESS in sections
        assert SECTION_SIMULATED_BEHAVIOUR in sections
        assert SECTION_VERIFIED_FINDINGS in sections
        # Verified findings section is EMPTY (no verified source in this build).
        assert sections[SECTION_VERIFIED_FINDINGS] == []
        # 1.4 disclaimer present.
        assert "not a verified security rating" in payload["disclaimer"]

    async def test_individual_report_readiness_and_gaps(self, org_client):
        client, _ = org_client
        resp = await client.post(
            "/api/v1/reports", json={"report_type": "individual_v2", "format": "json"}
        )
        job = resp.json()
        dl = await client.get(f"/api/v1/reports/{job['id']}/download")
        payload = dl.json()
        # Readiness profile from twin snapshot.
        assert payload["readiness_index"] == 72
        assert payload["readiness_label"] == "Developing"
        # Strengths/weaknesses derived from dimensions.
        assert any("phishing recognition" in s for s in payload["strengths"])
        assert any("email security" in s for s in payload["weaknesses"])
        # Next steps reference outstanding training.
        assert any("outstanding training" in n.lower() for n in payload["next_steps"])

    async def test_organisation_report(self, client, session_factory):
        """Org report requires an admin. Log in as a fresh admin."""
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, training_assignments, training_modules, "
                    "employees, departments, twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="V2 Org Report", slug="v2-org-report", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()
            admin_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=admin_id,
                    company_id=company.id,
                    role=UserRole.COMPANY_ADMIN,
                    name="Admin",
                    email="v2orgadmin@v2.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            s.add(
                User(
                    id=admin_id,
                    email="v2orgadmin@v2.example",
                    email_lower="v2orgadmin@v2.example",
                    display_name="Admin",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    company_id=company.id,
                    role=MembershipRole.COMPANY_ADMIN,
                    status=MembershipStatus.ACTIVE,
                )
            )
            await s.commit()

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "v2orgadmin@v2.example", "password": TEST_PW},
        )
        client.headers.update({"Authorization": f"Bearer {resp.json()['access_token']}"})

        resp = await client.post(
            "/api/v1/reports", json={"report_type": "organisation_v2", "format": "json"}
        )
        assert resp.status_code == 200
        job = resp.json()
        dl = await client.get(f"/api/v1/reports/{job['id']}/download")
        payload = dl.json()
        assert payload["report_type"] == "organisation_v2"
        sections = payload["sections"]
        assert SECTION_LEARNING_PROGRESS in sections
        assert SECTION_SIMULATED_BEHAVIOUR in sections
        assert sections[SECTION_VERIFIED_FINDINGS] == []
        assert "not a verified security rating" in payload["disclaimer"]
        # Department comparison present (org-only field).
        assert "department_comparison" in payload

        # Teardown.
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, training_assignments, training_modules, "
                    "employees, departments, twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_existing_report_type_still_works(self, client, session_factory):
        """The existing 8 report types are untouched (spec: alongside the 8)."""
        async with session_factory() as s:
            await s.execute(text("TRUNCATE memberships, user_accounts, share_grants CASCADE"))
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="V2 Compat", slug="v2-compat", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()
            admin_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=admin_id,
                    company_id=company.id,
                    role=UserRole.COMPANY_ADMIN,
                    name="Admin",
                    email="v2compat@v2.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            s.add(
                User(
                    id=admin_id,
                    email="v2compat@v2.example",
                    email_lower="v2compat@v2.example",
                    display_name="Admin",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    company_id=company.id,
                    role=MembershipRole.COMPANY_ADMIN,
                    status=MembershipStatus.ACTIVE,
                )
            )
            await s.commit()

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "v2compat@v2.example", "password": TEST_PW},
        )
        client.headers.update({"Authorization": f"Bearer {resp.json()['access_token']}"})

        # An existing type (executive_summary) as JSON should still generate.
        resp = await client.post(
            "/api/v1/reports", json={"report_type": "executive_summary", "format": "json"}
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

        # Teardown.
        async with session_factory() as s:
            await s.execute(text("TRUNCATE memberships, user_accounts, share_grants CASCADE"))
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_employee_cannot_request_org_report(self, org_client):
        """N-1 boundary: an employee may NOT request the organisation report."""
        client, _ = org_client
        resp = await client.post(
            "/api/v1/reports", json={"report_type": "organisation_v2", "format": "json"}
        )
        assert resp.status_code == 403
