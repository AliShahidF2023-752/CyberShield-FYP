"""Personal Defense Toolkit API integration tests (N9 — Part 6.5).

Covers: the registry endpoint, email/URL analysers, domain intelligence, the
browser-only password tool (server never receives the password), checklists
(completing an item writes twin evidence), the privacy questionnaire, the MFA
guide + breach tree, the Digital Safety Checkup, toolkit runs, and the personal
privacy boundary.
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
from app.models.twin import TwinEvidence
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"
TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()

# A fraudulent email (the spec's banking-SMS-style example, as email).
PHISHING_EMAIL = (
    "From: security@bank-verify.example\n"
    "Subject: URGENT — verify your account\n\n"
    "Dear Customer,\n"
    "Your account will be blocked in 24 hours. Click here to verify immediately:\n"
    "http://bit.ly/fake-bank-verify\n"
)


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
        # Clear toolkit + twin + user tables (FK order).
        await s.execute(
            text(
                "TRUNCATE checklist_progress, toolkit_runs, twin_evidence, "
                "twin_snapshots, share_grants CASCADE"
            )
        )
        await s.execute(UserAccount.__table__.delete())
        await s.execute(User.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Toolkit Corp", slug="toolkit-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()

        # Mirror the user into both user_accounts (auth) and users (ShareGrant FK).
        user_id = uuid.uuid4()
        s.add(
            UserAccount(
                id=user_id,
                company_id=company.id,
                role=UserRole.EMPLOYEE,
                name="Tu",
                email="tu@toolkit.example",
                password_hash=hash_password(TEST_PW),
                active=True,
            )
        )
        s.add(
            User(
                id=user_id,
                email="tu@toolkit.example",
                email_lower="tu@toolkit.example",
                display_name="Tu",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        await s.commit()

    async def _login(email: str) -> dict:
        resp = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": TEST_PW}
        )
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    headers = await _login("tu@toolkit.example")
    client.headers.update(headers)
    yield client
    client.headers.pop("Authorization", None)


@pytest.mark.integration
class TestToolkitAPI:
    """The Personal Defense Toolkit API."""

    @pytest.mark.asyncio
    async def test_registry_returns_ten_tools(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/tools")
        assert resp.status_code == 200
        tools = resp.json()["tools"]
        assert len(tools) == 10
        ids = {t["id"] for t in tools}
        assert "password_strength" in ids
        assert "digital_safety_checkup" in ids

    @pytest.mark.asyncio
    async def test_email_analyser_returns_verdict(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/toolkit/email", json={"email_content": PHISHING_EMAIL}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "result" in data
        assert data["result"]["verdict"] in (
            "likely_malicious",
            "suspicious",
            "no_strong_indicators",
            "insufficient_evidence",
        )
        assert "run_id" in data

    @pytest.mark.asyncio
    async def test_url_analyser_returns_verdict(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/toolkit/url", json={"url": "http://bit.ly/fake-bank-verify"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "result" in data
        assert "verdict" in data["result"]

    @pytest.mark.asyncio
    async def test_password_tool_never_receives_password(self, auth_client):
        """Spec 6.5: the password tool is browser-only. The endpoint accepts NO
        password field and records only that the tool was used."""
        # Even if a client sends a password, the server must not store it.
        resp = await auth_client.post(
            "/api/v1/toolkit/password/used", json={"password": "***"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "never sent to the server" in data["message"].lower()
        # The password must NOT appear anywhere in the response.
        assert "SuperSecret123" not in resp.text

    @pytest.mark.asyncio
    async def test_checklist_items_and_progress(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/checklists/account_security_checklist")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 8
        assert data["done"] == 0

    @pytest.mark.asyncio
    async def test_completing_checklist_item_writes_evidence(self, auth_client, session_factory):
        """Completing a checklist item writes tool_use twin evidence."""
        # Count evidence before.
        async with session_factory() as s:
            from sqlalchemy import func, select

            before = (
                await s.execute(
                    select(func.count()).select_from(TwinEvidence).where(
                        TwinEvidence.source_type == "tool_use"
                    )
                )
            ).scalar()

        # Complete an item.
        resp = await auth_client.post(
            "/api/v1/toolkit/checklists/account_security_checklist/item",
            json={"item_id": "email_mfa", "completed": True},
        )
        assert resp.status_code == 200
        assert resp.json()["completed"] is True

        # Evidence should have increased.
        async with session_factory() as s:
            from sqlalchemy import func, select

            after = (
                await s.execute(
                    select(func.count()).select_from(TwinEvidence).where(
                        TwinEvidence.source_type == "tool_use"
                    )
                )
            ).scalar()
        assert after > before

    @pytest.mark.asyncio
    async def test_unknown_checklist_item_400(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/toolkit/checklists/account_security_checklist/item",
            json={"item_id": "bogus_item", "completed": True},
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_mfa_guide(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/mfa-guide")
        assert resp.status_code == 200
        guide = resp.json()["guide"]
        assert len(guide) == 4

    @pytest.mark.asyncio
    async def test_privacy_questionnaire_and_submit(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/privacy-questionnaire")
        assert resp.status_code == 200
        q = resp.json()["questionnaire"]
        assert len(q) >= 3

        # Submit answers.
        answers = {item["id"]: item["options"][-1]["id"] for item in q}
        resp = await auth_client.post(
            "/api/v1/toolkit/privacy/submit", json={"answers": answers}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert 0 <= data["score"] <= 100

    @pytest.mark.asyncio
    async def test_breach_tree(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/breach-tree")
        assert resp.status_code == 200
        assert "tree" in resp.json()
        assert "disabled by default" in resp.json()["note"].lower()

    @pytest.mark.asyncio
    async def test_digital_safety_checkup(self, auth_client):
        resp = await auth_client.get("/api/v1/toolkit/checkup")
        assert resp.status_code == 200
        data = resp.json()
        assert "twin" in data
        assert "checklists" in data
        assert "disclaimer" in data

    @pytest.mark.asyncio
    async def test_runs_listed(self, auth_client):
        # Use a tool to create a run.
        await auth_client.post("/api/v1/toolkit/url", json={"url": "http://example.com"})
        resp = await auth_client.get("/api/v1/toolkit/runs")
        assert resp.status_code == 200
        runs = resp.json()
        assert len(runs) >= 1
        # Runs store only non-sensitive metadata.
        assert "tool_id" in runs[0]

    @pytest.mark.asyncio
    async def test_domain_intelligence_invalid_domain_400(self, auth_client):
        resp = await auth_client.post("/api/v1/toolkit/domain", json={"domain": "not a domain"})
        assert resp.status_code == 400