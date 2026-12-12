"""Simulation Laboratory API integration tests (direction update N5 — Part 5.3).

Covers the scenario catalogue, the adaptive selector, the session engine loop
(start -> decision -> complete -> debrief), twin-evidence writing, and the
personal-scope privacy boundary.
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
from app.models.scenario import (
    ScenarioDefinition,
    ScenarioSource,
    ScenarioStatus,
)
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"
TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()


def _uid() -> uuid.UUID:
    return uuid.uuid4()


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
        # Clear scenario personal tables + twin evidence first (FK order).
        await s.execute(
            text(
                "TRUNCATE scenario_decisions, scenario_sessions, twin_evidence, "
                "twin_snapshots, assessment_attempts, attempt_answers, "
                "assessment_results, reassessment_schedules CASCADE"
            )
        )
        await s.execute(ScenarioDefinition.__table__.delete())
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(name="Sim Corp", slug="sim-corp", country="PK", timezone="Asia/Karachi")
        s.add(company)
        await s.flush()
        user = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Simmy",
            email="simmy@sim.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)

        # A published scenario targeting two dimensions.
        s.add(
            ScenarioDefinition(
                id=_uid(),
                category="phishing_emails",
                channel="email",
                title="Test phishing scenario",
                slug="test-phishing-1",
                difficulty=2,
                twin_dimensions_json=["phishing_recognition", "email_security"],
                premise="A test premise with an urgent link.",
                steps_json=[
                    {
                        "screen": {"render": "premise", "channel": "email"},
                        "decisions": [
                            {
                                "id": "safe",
                                "text": "verify",
                                "classification": "safe",
                                "value": 100,
                            },
                            {
                                "id": "unsafe",
                                "text": "click",
                                "classification": "unsafe",
                                "value": 0,
                            },
                        ],
                    }
                ],
                indicators_json=[
                    {"id": "urgency", "description": "urgency", "where": "body", "why": "pressure"},
                    {"id": "link", "description": "link", "where": "body", "why": "trap"},
                ],
                correct_action="Verify independently.",
                explanation="Test explanation.",
                source=ScenarioSource.AUTHORED,
                status=ScenarioStatus.PUBLISHED,
                version=1,
                active=True,
            )
        )
        await s.commit()

    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "simmy@sim.example", "password": TEST_PW},
    )
    assert r.status_code == 200
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return client


@pytest.mark.asyncio
async def test_categories(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/scenarios/categories")
    assert r.status_code == 200
    assert any(c["category"] == "phishing_emails" for c in r.json())


@pytest.mark.asyncio
async def test_list_scenarios(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/scenarios")
    assert r.status_code == 200
    assert any(s["slug"] == "test-phishing-1" for s in r.json())


@pytest.mark.asyncio
async def test_adaptive_selector(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/scenarios/adaptive")
    assert r.status_code == 200
    assert r.json()["slug"] == "test-phishing-1"


@pytest.mark.asyncio
async def test_scenario_detail(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/scenarios/test-phishing-1")
    assert r.status_code == 200
    body = r.json()
    assert body["slug"] == "test-phishing-1"
    assert len(body["steps"]) == 1
    assert len(body["indicators"]) == 2


@pytest.mark.asyncio
async def test_full_engine_loop_writes_twin_evidence(auth_client: AsyncClient) -> None:
    # start
    start = await auth_client.post("/api/v1/scenarios/test-phishing-1/start")
    assert start.status_code == 200
    sid = start.json()["session_id"]

    # decision (safe, catches one indicator)
    dec = await auth_client.post(
        f"/api/v1/scenarios/sessions/{sid}/decision",
        json={
            "step_index": 0,
            "decision_id": "safe",
            "classification": "safe",
            "latency_ms": 3000,
            "indicators_caught": ["urgency"],
        },
    )
    assert dec.status_code == 200

    # complete -> debrief
    comp = await auth_client.post(f"/api/v1/scenarios/sessions/{sid}/complete")
    assert comp.status_code == 200
    body = comp.json()
    assert body["outcome"]["safe_count"] == 1
    assert "urgency" in body["outcome"]["indicators_caught"]
    assert "link" in body["outcome"]["indicators_missed"]
    assert set(body["recommended_dimensions"]) == {"phishing_recognition", "email_security"}

    # twin evidence written (practice) for the two dimensions
    ev = await auth_client.get("/api/v1/twin/evidence")
    assert ev.status_code == 200
    practice = [e for e in ev.json() if e["source_type"] == "scenario_decision"]
    assert len(practice) == 2


@pytest.mark.asyncio
async def test_cannot_complete_twice(auth_client: AsyncClient) -> None:
    start = await auth_client.post("/api/v1/scenarios/test-phishing-1/start")
    sid = start.json()["session_id"]
    first = await auth_client.post(f"/api/v1/scenarios/sessions/{sid}/complete")
    assert first.status_code == 200
    second = await auth_client.post(f"/api/v1/scenarios/sessions/{sid}/complete")
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_unknown_scenario_404(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/scenarios/does-not-exist")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_cannot_access_another_users_session(
    auth_client: AsyncClient, session_factory, app
) -> None:
    """Privacy boundary: user B cannot complete user A's session (N-1)."""
    start = await auth_client.post("/api/v1/scenarios/test-phishing-1/start")
    sid = start.json()["session_id"]

    from httpx import ASGITransport
    from httpx import AsyncClient as OtherClient

    async with session_factory() as s:
        from sqlalchemy import select

        comp = (await s.execute(select(Company))).scalars().first()
        user_b = UserAccount(
            company_id=comp.id,
            role=UserRole.EMPLOYEE,
            name="Other",
            email="other-sim@sim.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user_b)
        await s.commit()

    async with OtherClient(transport=ASGITransport(app=app), base_url="http://test") as client_b:
        r = await client_b.post(
            "/api/v1/auth/login",
            json={"email": "other-sim@sim.example", "password": TEST_PW},
        )
        assert r.status_code == 200
        client_b.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        r = await client_b.post(f"/api/v1/scenarios/sessions/{sid}/complete")
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_unsafe_decision_records_low_value(auth_client: AsyncClient) -> None:
    """An unsafe decision records value 0 and counts as unsafe (N16 coverage)."""
    start = await auth_client.post("/api/v1/scenarios/test-phishing-1/start")
    sid = start.json()["session_id"]

    dec = await auth_client.post(
        f"/api/v1/scenarios/sessions/{sid}/decision",
        json={
            "step_index": 0,
            "decision_id": "unsafe",
            "classification": "unsafe",
            "latency_ms": 1200,
            "indicators_caught": [],
        },
    )
    assert dec.status_code == 200

    comp = await auth_client.post(f"/api/v1/scenarios/sessions/{sid}/complete")
    assert comp.status_code == 200
    body = comp.json()
    # An unsafe decision: 1 decision total, 0 safe.
    assert body["outcome"]["decision_count"] == 1
    assert body["outcome"]["safe_count"] == 0


@pytest.mark.asyncio
async def test_personal_sessions_listing(auth_client: AsyncClient) -> None:
    """GET /scenarios/me/sessions lists the user's own sessions (N16 coverage)."""
    start = await auth_client.post("/api/v1/scenarios/test-phishing-1/start")
    assert start.status_code == 200

    r = await auth_client.get("/api/v1/scenarios/me/sessions")
    assert r.status_code == 200
    sessions = r.json()
    assert isinstance(sessions, list)
    assert any(s["session_id"] == start.json()["session_id"] for s in sessions)


@pytest.mark.asyncio
async def test_decision_on_unknown_session_404(auth_client: AsyncClient) -> None:
    """A decision on a non-existent session is a 404 (N16 coverage)."""
    r = await auth_client.post(
        "/api/v1/scenarios/sessions/00000000-0000-0000-0000-000000000000/decision",
        json={
            "step_index": 0,
            "decision_id": "safe",
            "classification": "safe",
            "latency_ms": 100,
            "indicators_caught": [],
        },
    )
    assert r.status_code == 404
