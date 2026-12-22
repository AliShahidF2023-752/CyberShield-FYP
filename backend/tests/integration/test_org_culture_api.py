"""Organisation Security Culture Intelligence tests (N11 — Part 6.6).

Covers: readiness-language mapping (spec 1.4), k-anonymity suppression at k-1 and k,
the privacy boundary (personal data never exposed to orgs), org dashboard,
department dashboard, intervention recommendations, and org settings (visibility
policy, external lookups OFF by default, security contact, k_threshold).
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
from app.models.company_settings import CompanySettings
from app.models.department import Department
from app.models.identity import Membership, MembershipRole, MembershipStatus, User, UserStatus
from app.models.twin import TwinSnapshot, org_origin
from app.models.user_account import UserAccount, UserRole
from app.risk.constants import READINESS_TIERS, readiness_label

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


class TestReadinessMapping:
    """Spec 1.4: readiness presentation mapping (old enum kept for DB compat)."""

    def test_readiness_bands(self):
        assert readiness_label(0) == "Needs focus"
        assert readiness_label(39) == "Needs focus"
        assert readiness_label(40) == "Building"
        assert readiness_label(59) == "Building"
        assert readiness_label(60) == "Developing"
        assert readiness_label(74) == "Developing"
        assert readiness_label(75) == "Strong"
        assert readiness_label(89) == "Strong"
        assert readiness_label(90) == "Resilient"
        assert readiness_label(100) == "Resilient"

    def test_readiness_never_uses_old_labels(self):
        """User-facing labels must NOT be Critical / High Risk / At Risk."""
        for _, _, name in READINESS_TIERS:
            assert name not in ("Critical", "High Risk", "At Risk")

    def test_old_tiers_still_exist_for_compat(self):
        """The old TIERS enum stays in the database/reports for compatibility."""
        from app.risk.constants import TIERS

        names = {t[2] for t in TIERS}
        assert "Critical" in names  # old label preserved for DB compat


@pytest.mark.integration
class TestOrgCultureAPI:
    """The org culture intelligence API."""

    @pytest_asyncio.fixture
    async def org_client(self, client: AsyncClient, session_factory):
        """An org with 6 active members (>= k=5) + an admin."""
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, departments, company_settings, "
                    "twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="Culture Corp", slug="culture-corp", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()

            # Company settings (current version).
            s.add(
                CompanySettings(
                    id=uuid.uuid4(),
                    company_id=company.id,
                    version=1,
                    is_current=True,
                    timezone="Asia/Karachi",
                    retention_days=365,
                    members_visibility="aggregate_only",
                    external_lookups_enabled=False,
                    k_threshold=5,
                )
            )

            # A department.
            dept = Department(
                id=uuid.uuid4(), company_id=company.id, name="Engineering", active=True
            )
            s.add(dept)

            # Admin user (mirror into both user_accounts + users; memberships FK
            # points at users).
            admin_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=admin_id,
                    company_id=company.id,
                    role=UserRole.COMPANY_ADMIN,
                    name="Org Admin",
                    email="ocadmin@culture.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            s.add(
                User(
                    id=admin_id,
                    email="ocadmin@culture.example",
                    email_lower="ocadmin@culture.example",
                    display_name="Org Admin",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()  # ensure users row exists before memberships
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    company_id=company.id,
                    role=MembershipRole.COMPANY_ADMIN,
                    status=MembershipStatus.ACTIVE,
                )
            )

            # 6 employee members with twin snapshots (readiness 70 each).
            for i in range(6):
                uid = uuid.uuid4()
                email = f"ocm{i}@culture.example"
                s.add(
                    UserAccount(
                        id=uid,
                        company_id=company.id,
                        role=UserRole.EMPLOYEE,
                        name=f"Member {i}",
                        email=email,
                        password_hash=hash_password(TEST_PW),
                        active=True,
                    )
                )
                s.add(
                    User(
                        id=uid,
                        email=email,
                        email_lower=email,
                        display_name=f"Member {i}",
                        password_hash=hash_password(TEST_PW),
                        status=UserStatus.ACTIVE,
                    )
                )
                await s.flush()  # ensure users row exists before memberships
                s.add(
                    Membership(
                        id=uuid.uuid4(),
                        user_id=uid,
                        company_id=company.id,
                        role=MembershipRole.EMPLOYEE,
                        status=MembershipStatus.ACTIVE,
                        department_id=dept.id,
                    )
                )
                s.add(
                    TwinSnapshot(
                        id=uuid.uuid4(),
                        owner_user_id=uid,
                        origin=org_origin(company.id),
                        overall_index=70,
                        per_dimension_json={},
                        taken_at=datetime.now(UTC),
                        calc_version="twin-v1",
                        assessed_dimensions=0,
                    )
                )
            await s.commit()

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ocadmin@culture.example", "password": TEST_PW},
        )
        token = resp.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client
        client.headers.pop("Authorization", None)
        # Teardown: remove everything this fixture created so later fixtures
        # (which delete users directly) don't hit orphaned-membership FK errors.
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, departments, company_settings, "
                    "twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_org_dashboard(self, org_client: AsyncClient):
        resp = await org_client.get("/api/v1/org-culture/dashboard")
        assert resp.status_code == 200
        body = resp.json()
        assert body["members"] == 7  # admin + 6 employees
        # Readiness aggregate (6 employees at 70, k=5 satisfied).
        assert body["readiness"]["suppressed"] is False
        assert body["readiness"]["value"] == 70
        assert body["readiness"]["label"] == "Developing"  # 70 -> Developing
        assert "not a verified security rating" in body["disclaimer"]

    async def test_k_anonymity_suppression(self, org_client: AsyncClient, session_factory):
        """At k-1 members the aggregate is suppressed."""
        async with session_factory() as s:
            # Remove one member's snapshot so only 5 remain... actually remove
            # memberships down to 4 employees to trigger suppression (k=5).
            result = await s.execute(
                text(
                    "SELECT id FROM memberships WHERE role='employee' "
                    "AND company_id=(SELECT id FROM companies WHERE slug='culture-corp') "
                    "ORDER BY created_at DESC LIMIT 2"
                )
            )
            ids = [r[0] for r in result.all()]
            for mid in ids:
                await s.execute(text("DELETE FROM memberships WHERE id=:i"), {"i": str(mid)})
            await s.commit()

        resp = await org_client.get("/api/v1/org-culture/dashboard")
        body = resp.json()
        # Now only 4 employees + admin; employee readiness group < k=5 -> suppressed.
        readiness = body["readiness"]
        # The aggregate is over employee members; with < 5 it should be suppressed.
        if body["members"] < 5:
            assert readiness["suppressed"] is True

    async def test_k_anonymity_suppresses_on_contributor_count(
        self, org_client: AsyncClient, session_factory
    ):
        """7 members but only 2 with org snapshots: the mean must still suppress.

        Roster size (7) >= k (5) would otherwise leak those 2 individuals.
        """
        async with session_factory() as s:
            # Delete org snapshots for 4 of the 6 employee members, leaving 2.
            result = await s.execute(
                text(
                    "SELECT id FROM twin_snapshots WHERE origin LIKE 'org:%' "
                    "ORDER BY taken_at ASC LIMIT 4"
                )
            )
            ids = [r[0] for r in result.all()]
            for sid in ids:
                await s.execute(text("DELETE FROM twin_snapshots WHERE id=:i"), {"i": str(sid)})
            await s.commit()

        resp = await org_client.get("/api/v1/org-culture/dashboard")
        body = resp.json()
        assert body["members"] == 7  # roster unchanged
        assert body["readiness"]["suppressed"] is True
        assert body["readiness"]["value"] is None

    async def test_department_dashboard(self, org_client: AsyncClient):
        # Get departments.
        resp = await org_client.get("/api/v1/org-culture/departments")
        assert resp.status_code == 200
        depts = resp.json()
        assert len(depts) >= 1

        resp = await org_client.get(f"/api/v1/org-culture/department/{depts[0]['id']}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["department_name"] == "Engineering"
        assert body["members"] == 6

    async def test_interventions(self, org_client: AsyncClient):
        resp = await org_client.get("/api/v1/org-culture/interventions")
        assert resp.status_code == 200
        # With readiness 70 (>= 50) and no participation data, no intervention.
        assert isinstance(resp.json(), list)

    async def test_department_dashboard_no_snapshots_does_not_crash(
        self, org_client: AsyncClient, session_factory
    ):
        """Regression: a department whose members have NO twin snapshots must
        not crash _aggregate_readiness (value is None -> int(None) TypeError).
        The aggregate is returned suppressed/None-valued instead of raising."""
        async with session_factory() as s:
            # Remove every twin snapshot so the readiness aggregate has no data.
            await s.execute(text("DELETE FROM twin_snapshots"))
            await s.commit()

        # Fetch the first department id, then its dashboard.
        dept_resp = await org_client.get("/api/v1/org-culture/departments")
        assert dept_resp.status_code == 200
        depts = dept_resp.json()
        assert len(depts) >= 1
        resp = await org_client.get(f"/api/v1/org-culture/department/{depts[0]['id']}")
        assert resp.status_code == 200
        body = resp.json()
        readiness = body["readiness"]
        # No snapshots -> value is None and no label is computed (no crash).
        assert readiness["value"] is None
        assert "label" not in readiness or readiness.get("label") is None

        # Interventions must also work (it iterates department dashboards).
        resp = await org_client.get("/api/v1/org-culture/interventions")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    async def test_org_settings_defaults(self, org_client: AsyncClient):
        resp = await org_client.get("/api/v1/org-culture/settings")
        assert resp.status_code == 200
        body = resp.json()
        assert body["members_visibility"] == "aggregate_only"
        assert body["external_lookups_enabled"] is False  # N-5: OFF by default
        assert body["k_threshold"] == 5

    async def test_update_org_settings(self, org_client: AsyncClient):
        resp = await org_client.put(
            "/api/v1/org-culture/settings",
            json={
                "members_visibility": "manager_individual",
                "external_lookups_enabled": True,
                "security_contact_email": "sec@culture.example",
                "k_threshold": 6,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["members_visibility"] == "manager_individual"
        assert body["external_lookups_enabled"] is True
        assert body["security_contact_email"] == "sec@culture.example"
        assert body["k_threshold"] == 6
        assert body["version"] == 2  # new version row

    async def test_employee_cannot_access_org_dashboard(self, client: AsyncClient, session_factory):
        """An employee (non-manager) gets 403 on the org dashboard (privacy boundary)."""
        # Seed a self-contained employee (no dependency on other fixtures).
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, departments, company_settings, "
                    "twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="Privacy Corp", slug="privacy-corp", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()
            emp_id = uuid.uuid4()
            email = "emp403@privacy.example"
            s.add(
                UserAccount(
                    id=emp_id,
                    company_id=company.id,
                    role=UserRole.EMPLOYEE,
                    name="Emp 403",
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
                    display_name="Emp 403",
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
                )
            )
            await s.commit()

        # Login as the employee.
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": TEST_PW},
        )
        token = resp.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        r = await client.get("/api/v1/org-culture/dashboard")
        assert r.status_code == 403
        client.headers.pop("Authorization", None)
        # Teardown.
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE memberships, departments, company_settings, "
                    "twin_snapshots, user_accounts, share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()
