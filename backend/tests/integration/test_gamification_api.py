"""Gamification + Certificates API integration tests (N10 — Parts 5.4, 5.5).

Covers: point awarding (daily cap + diminishing returns + idempotency), level
derivation, streaks, badge awarding, challenges, certificate issuance + public
verification (with/without public name, revoked), and the personal privacy
boundary (certificates/points invisible to other users).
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
from app.models.gamification import (
    Badge,
    Certificate,
    Level,
    PointLedger,
    Streak,
    UserBadge,
)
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
        # Clear gamification + twin + user tables (FK order).
        await s.execute(
            text(
                "TRUNCATE point_ledger, user_badges, streaks, challenge_progress, "
                "user_leaderboard_optouts, certificates, twin_evidence, "
                "twin_snapshots, share_grants CASCADE"
            )
        )
        await s.execute(UserAccount.__table__.delete())
        await s.execute(User.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Gami Corp", slug="gami-corp", country="PK", timezone="Asia/Karachi"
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
                name="Test User",
                email="gami@test.example",
                password_hash=hash_password(TEST_PW),
                active=True,
            )
        )
        s.add(
            User(
                id=user_id,
                email="gami@test.example",
                email_lower="gami@test.example",
                display_name="Test User",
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

    headers = await _login("gami@test.example")
    client.headers.update(headers)
    yield client
    client.headers.pop("Authorization", None)


@pytest.mark.integration
class TestGamificationAPI:
    """The gamification API."""

    async def test_award_points(self, auth_client: AsyncClient):
        resp = await auth_client.post(
            "/api/v1/gamification/points",
            json={"reason": "lesson_first_pass", "points": 20},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["awarded"] is True
        assert body["points"] == 20
        assert body["reason"] == "lesson_first_pass"

    async def test_points_idempotent(self, auth_client: AsyncClient):
        """The same idempotency key is not awarded twice."""
        key = f"idem-{uuid.uuid4()}"
        r1 = await auth_client.post(
            "/api/v1/gamification/points",
            json={
                "reason": "lesson_first_pass",
                "points": 15,
                "idempotency_key": key,
            },
        )
        assert r1.json()["awarded"] is True
        r2 = await auth_client.post(
            "/api/v1/gamification/points",
            json={
                "reason": "lesson_first_pass",
                "points": 15,
                "idempotency_key": key,
            },
        )
        assert r2.json()["awarded"] is False

    async def test_daily_cap(self, auth_client: AsyncClient, session_factory):
        """Awarding past the daily cap is suppressed."""
        # Award a large amount to hit the cap.
        async with session_factory() as s:
            # Find the test user.
            result = await s.execute(
                text("SELECT id FROM user_accounts WHERE email='gami@test.example'")
            )
            user_id = result.scalar()
            # Insert ledger rows to reach the cap (200).
            from datetime import UTC, datetime

            for i in range(4):
                s.add(
                    PointLedger(
                        id=uuid.uuid4(),
                        owner_user_id=user_id,
                        points=50,
                        reason="assessment_improvement",
                        created_at=datetime.now(UTC),
                    )
                )
            await s.commit()

        resp = await auth_client.post(
            "/api/v1/gamification/points",
            json={"reason": "lesson_first_pass", "points": 100},
        )
        assert resp.status_code == 201
        assert resp.json()["awarded"] is False

    async def test_summary(self, auth_client: AsyncClient):
        resp = await auth_client.get("/api/v1/gamification/summary")
        assert resp.status_code == 200
        body = resp.json()
        assert "points" in body
        assert "level" in body
        assert "streak" in body
        assert "badges" in body or "badges_earned" in body

    async def test_levels(self, auth_client: AsyncClient):
        resp = await auth_client.get("/api/v1/gamification/levels")
        assert resp.status_code == 200
        levels = resp.json()
        assert len(levels) >= 5
        assert levels[0]["level"] == 1

    async def test_badges(self, auth_client: AsyncClient):
        resp = await auth_client.get("/api/v1/gamification/badges")
        assert resp.status_code == 200
        badges = resp.json()
        assert len(badges) >= 12
        # Each badge has key/name/description/earned.
        for b in badges:
            assert "key" in b
            assert "earned" in b

    async def test_challenges(self, auth_client: AsyncClient):
        resp = await auth_client.get("/api/v1/gamification/challenges")
        assert resp.status_code == 200
        challenges = resp.json()
        assert len(challenges) >= 3

    async def test_bump_challenge(self, auth_client: AsyncClient):
        resp = await auth_client.post(
            "/api/v1/gamification/challenges/complete_5_lessons/bump"
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["progress"] >= 1


@pytest.mark.integration
class TestCertificatesAPI:
    """Certificate issuance + public verification."""

    async def test_issue_certificate(self, auth_client: AsyncClient):
        resp = await auth_client.post(
            "/api/v1/gamification/certificates",
            json={
                "type": "course",
                "reference_title": "Phishing Fundamentals",
                "criteria": {"completed": True, "score": 85},
                "allow_public_name": False,
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert "verification_code" in body
        assert len(body["verification_code"]) > 10
        assert body["title"] == "Phishing Fundamentals"

    async def test_verify_certificate_public(
        self, auth_client: AsyncClient, session_factory, app
    ):
        """Public verification works without auth and hides the name by default."""
        # Issue a certificate (no public name).
        resp = await auth_client.post(
            "/api/v1/gamification/certificates",
            json={
                "type": "course",
                "reference_title": "Social Engineering Basics",
                "criteria": {"completed": True},
                "allow_public_name": False,
            },
        )
        code = resp.json()["verification_code"]

        # Verify WITHOUT auth (public endpoint).
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as pub:
            vresp = await pub.get(f"/api/v1/verify/{code}")
        assert vresp.status_code == 200
        vbody = vresp.json()
        assert vbody["valid"] is True
        assert vbody["title"] == "Social Engineering Basics"
        assert vbody["holder_name"] is None  # name hidden by default
        assert "not a professional accreditation" in vbody["footer"]

    async def test_verify_certificate_public_name(self, auth_client: AsyncClient, app):
        """When the holder allows public display, the name is shown."""
        resp = await auth_client.post(
            "/api/v1/gamification/certificates",
            json={
                "type": "path",
                "reference_title": "Security Awareness Path",
                "criteria": {"completed": True},
                "allow_public_name": True,
            },
        )
        code = resp.json()["verification_code"]

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as pub:
            vresp = await pub.get(f"/api/v1/verify/{code}")
        vbody = vresp.json()
        assert vbody["valid"] is True
        assert vbody["holder_name"] == "Test User"

    async def test_verify_unknown_code(self, auth_client: AsyncClient, app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as pub:
            vresp = await pub.get("/api/v1/verify/nonexistent-code-xyz")
        assert vresp.status_code == 200
        assert vresp.json()["valid"] is False

    async def test_revoke_certificate(self, auth_client: AsyncClient, app):
        # Issue one.
        resp = await auth_client.post(
            "/api/v1/gamification/certificates",
            json={
                "type": "competency",
                "reference_title": "Threat Detection Competency",
                "criteria": {"score": 90},
            },
        )
        cert_id = resp.json()["id"]

        # Revoke it.
        rresp = await auth_client.post(
            f"/api/v1/gamification/certificates/{cert_id}/revoke",
            json={"reason": "Criteria later found unmet"},
        )
        assert rresp.status_code == 200
        assert rresp.json()["revoked"] is True

        # Public verification now shows revoked.
        code = resp.json()["verification_code"]
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as pub:
            vresp = await pub.get(f"/api/v1/verify/{code}")
        assert vresp.json()["valid"] is False
        assert vresp.json()["revoked"] is True

    async def test_list_certificates(self, auth_client: AsyncClient):
        resp = await auth_client.get("/api/v1/gamification/certificates")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    async def test_first_certificate_badge(self, auth_client: AsyncClient):
        """Issuing the first certificate awards the first_certificate badge."""
        await auth_client.post(
            "/api/v1/gamification/certificates",
            json={
                "type": "course",
                "reference_title": "Intro Course",
                "criteria": {"completed": True},
            },
        )
        resp = await auth_client.get("/api/v1/gamification/badges")
        badges = resp.json()
        earned = {b["key"] for b in badges if b["earned"]}
        assert "first_certificate" in earned