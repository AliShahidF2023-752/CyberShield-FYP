"""Incident Companion API integration tests (N8 — Part 6.4).

Covers: the 11 categories + playbooks are served, starting a guided incident,
the eight-state workflow (server-enforced order, cannot skip), the Document
step narrative, HTML export, opt-in sharing via share_grants, and the personal
privacy boundary (another user gets 404).
"""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.company import Company
from app.models.identity import User, UserStatus
from app.models.user_account import UserAccount, UserRole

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


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient, session_factory):
    async with session_factory() as s:
        # Clear incident tables + users/companies (FK order).
        await s.execute(text("TRUNCATE incident_steps, incident_reports, share_grants CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(User.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Incident Corp", slug="incident-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()

        # The active auth uses legacy UserAccount (user_accounts), but
        # ShareGrant.owner_user_id FKs to the N1 users table. The N1 migration
        # backfills users from user_accounts preserving the same UUID, so we
        # mirror each user into BOTH tables with a shared id.
        user_id = uuid.uuid4()
        user = UserAccount(
            id=user_id,
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Io",
            email="io@incident.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)
        s.add(
            User(
                id=user_id,
                email="io@incident.example",
                email_lower="io@incident.example",
                display_name="Io",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        await s.commit()

        other_id = uuid.uuid4()
        other = UserAccount(
            id=other_id,
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Other",
            email="other2@incident.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(other)
        s.add(
            User(
                id=other_id,
                email="other2@incident.example",
                email_lower="other2@incident.example",
                display_name="Other",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        await s.commit()

        # A company_admin for the org-view test (N-1 share_grants).
        admin_id = uuid.uuid4()
        admin = UserAccount(
            id=admin_id,
            company_id=company.id,
            role=UserRole.COMPANY_ADMIN,
            name="Admin",
            email="admin@incident.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(admin)
        s.add(
            User(
                id=admin_id,
                email="admin@incident.example",
                email_lower="admin@incident.example",
                display_name="Admin",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        await s.commit()

    async def _login(email: str) -> dict:
        resp = await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PW})
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    headers = await _login("io@incident.example")
    client.headers.update(headers)
    yield client
    client.headers.pop("Authorization", None)


@pytest.mark.integration
class TestIncidentAPI:
    """The Incident Companion guided workflow."""

    @pytest.mark.asyncio
    async def test_categories_returns_eleven(self, auth_client):
        resp = await auth_client.get("/api/v1/incidents/categories")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["categories"]) == 11
        assert "disclaimer" in data

    @pytest.mark.asyncio
    async def test_playbook_served_with_disclaimer(self, auth_client):
        resp = await auth_client.get("/api/v1/incidents/playbooks/suspected_ransomware")
        assert resp.status_code == 200
        data = resp.json()
        assert data["category"] == "suspected_ransomware"
        assert "disclaimer" in data
        assert "not a replacement" in data["disclaimer"].lower()

    @pytest.mark.asyncio
    async def test_unknown_playbook_404(self, auth_client):
        resp = await auth_client.get("/api/v1/incidents/playbooks/nope")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_start_incident(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "suspicious_link_clicked"}
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["category"] == "suspicious_link_clicked"
        assert data["workflow_state"] == "understand"
        assert data["status"] == "active"
        assert "disclaimer" in data

    @pytest.mark.asyncio
    async def test_start_incident_unknown_category_400(self, auth_client):
        resp = await auth_client.post("/api/v1/incidents", json={"category": "bogus"})
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_workflow_advances_in_order(self, auth_client):
        # Start
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "suspected_account_takeover"}
        )
        report_id = resp.json()["id"]

        # Advance understand -> assess
        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/advance", json={"target_state": "assess"}
        )
        assert resp.status_code == 200
        assert resp.json()["workflow_state"] == "assess"

    @pytest.mark.asyncio
    async def test_cannot_skip_workflow_state(self, auth_client):
        resp = await auth_client.post("/api/v1/incidents", json={"category": "financial_scam"})
        report_id = resp.json()["id"]

        # Jump straight from understand to secure (skipping assess/prioritise/guide)
        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/advance", json={"target_state": "secure"}
        )
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_full_workflow_to_educate_closes(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "lost_or_stolen_device"}
        )
        report_id = resp.json()["id"]

        for target in ["assess", "prioritise", "guide", "secure", "verify"]:
            resp = await auth_client.post(
                f"/api/v1/incidents/{report_id}/advance", json={"target_state": target}
            )
            assert resp.status_code == 200

        # document sets status documented
        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/narrative",
            json={"narrative": "Lost phone at the office; reported to IT."},
        )
        assert resp.status_code == 200

        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/advance", json={"target_state": "document"}
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "documented"

        # educate closes
        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/advance", json={"target_state": "educate"}
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "closed"

    @pytest.mark.asyncio
    async def test_export_html_contains_record(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "suspicious_application_installed"}
        )
        report_id = resp.json()["id"]
        await auth_client.post(
            f"/api/v1/incidents/{report_id}/narrative",
            json={"narrative": "Installed a suspicious PDF reader."},
        )

        resp = await auth_client.get(f"/api/v1/incidents/{report_id}/export")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        body = resp.text
        assert "Incident Record" in body
        assert "suspicious_application_installed" in body
        assert "Installed a suspicious PDF reader." in body
        assert "not a replacement" in body.lower()

    @pytest.mark.asyncio
    async def test_share_creates_grant(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "accidental_confidential_data_disclosure"}
        )
        report_id = resp.json()["id"]

        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/share",
            json={"shared_with_role": "company_admin"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["item_type"] == "incident_report"
        assert data["item_id"] == report_id
        assert "share_grant_id" in data

    @pytest.mark.asyncio
    async def test_privacy_boundary_other_user_404(self, auth_client, session_factory):  # noqa: ARG002
        """Another user cannot see this user's incident (personal scope)."""
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "suspected_malware_infection"}
        )
        report_id = resp.json()["id"]

        # Log in as the other user and try to read it.
        login = await auth_client.post(
            "/api/v1/auth/login",
            json={"email": "other2@incident.example", "password": TEST_PW},
        )
        other_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        resp = await auth_client.get(f"/api/v1/incidents/{report_id}", headers=other_headers)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_share_grant_lifecycle(self, auth_client, session_factory):  # noqa: ARG002
        """N-1 share_grants: share an incident -> it appears in my shares and in
        the org-admin shared view -> revoke -> it disappears from the org view.
        A non-admin employee gets 403 on the org view."""
        # Start + share an incident.
        resp = await auth_client.post(
            "/api/v1/incidents", json={"category": "financial_scam"}
        )
        report_id = resp.json()["id"]
        resp = await auth_client.post(
            f"/api/v1/incidents/{report_id}/share",
            json={"shared_with_role": "company_admin"},
        )
        assert resp.status_code == 201
        grant_id = resp.json()["share_grant_id"]

        # My active shares include it.
        resp = await auth_client.get("/api/v1/incidents/shares")
        assert resp.status_code == 200
        assert any(g["share_grant_id"] == grant_id for g in resp.json())

        # Org admin sees the shared incident.
        admin_login = await auth_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@incident.example", "password": TEST_PW},
        )
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        resp = await auth_client.get("/api/v1/incidents/org/shared", headers=admin_headers)
        assert resp.status_code == 200
        assert any(s["incident"]["id"] == report_id for s in resp.json())

        # Revoke -> gone from the org view.
        resp = await auth_client.delete(f"/api/v1/incidents/shares/{grant_id}")
        assert resp.status_code == 200
        assert resp.json()["revoked"] is True
        resp = await auth_client.get("/api/v1/incidents/org/shared", headers=admin_headers)
        assert not any(s["incident"]["id"] == report_id for s in resp.json())

        # A non-admin employee cannot read the org view.
        other_login = await auth_client.post(
            "/api/v1/auth/login",
            json={"email": "other2@incident.example", "password": TEST_PW},
        )
        other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
        resp = await auth_client.get("/api/v1/incidents/org/shared", headers=other_headers)
        assert resp.status_code == 403
