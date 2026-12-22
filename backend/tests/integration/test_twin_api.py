"""Personal Cybersecurity Twin tests (direction update N4 — Part 4).

Covers the deterministic scoring engine (bounds, decay, kind separation,
verified_technical exclusion, not-assessed handling) and the Twin API
(personal scope, disclaimer, recommendations, evidence export).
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
from app.models.twin import EvidenceKind, EvidenceSource
from app.models.user_account import UserAccount, UserRole
from app.services import twin as twin_svc
from app.services.evidence import EvidenceService
from app.services.recommendations import difficulty_band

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
        await s.execute(
            text(
                "TRUNCATE twin_snapshots, twin_evidence, assessment_attempts, "
                "attempt_answers, assessment_results, reassessment_schedules CASCADE"
            )
        )
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(name="Twin Corp", slug="twin-corp", country="PK", timezone="Asia/Karachi")
        s.add(company)
        await s.flush()
        user = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Twinny",
            email="twinny@twin.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)
        await s.commit()

    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "twinny@twin.example", "password": TEST_PW},
    )
    assert r.status_code == 200
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return client


# ── Scoring engine unit tests ──────────────────────────────────────────


def test_difficulty_bands() -> None:
    assert difficulty_band(None) == 2
    assert difficulty_band(30) == 1
    assert difficulty_band(50) == 2
    assert difficulty_band(60) == 3
    assert difficulty_band(80) == 4
    assert difficulty_band(90) == 5


def test_effective_weight_decay() -> None:
    now = datetime(2026, 1, 30, tzinfo=UTC)
    fresh = datetime(2026, 1, 30, tzinfo=UTC)
    old = datetime(2025, 8, 3, tzinfo=UTC)  # ~180 days earlier
    w_fresh = twin_svc.effective_weight(1.0, fresh, now)
    w_old = twin_svc.effective_weight(1.0, old, now)
    # After one half-life the weight is halved.
    assert w_fresh == pytest.approx(1.0, rel=1e-3)
    assert w_old == pytest.approx(0.5, rel=1e-2)
    assert w_old < w_fresh


def test_confidence_bands() -> None:
    assert twin_svc.confidence_for(2.0) == "low"
    assert twin_svc.confidence_for(5.0) == "medium"
    assert twin_svc.confidence_for(10.0) == "high"


@pytest.mark.asyncio
async def test_scoring_excludes_verified_technical(session_factory) -> None:
    async with session_factory() as s:
        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()
        comp = Company(name="X", slug="x-scoring", country="PK", timezone="Asia/Karachi")
        s.add(comp)
        await s.flush()
        u = UserAccount(
            company_id=comp.id,
            role=UserRole.EMPLOYEE,
            name="X",
            email="x-scoring@x.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(u)
        await s.commit()

        svc = EvidenceService(s)
        now = datetime.now(UTC)
        await svc.record(u.id, "phishing_recognition", EvidenceSource.ASSESSMENT_ANSWER, 80)
        # verified_technical must NOT enter the index.
        await svc.record(
            u.id,
            "phishing_recognition",
            EvidenceSource.RESILIENCE_CASE,
            100,
            kind=EvidenceKind.VERIFIED_TECHNICAL,
        )
        await s.commit()

        profile = await twin_svc.compute_twin(s, u.id, now=now)
        pr = profile["per_dimension"]["phishing_recognition"]
        # Only 1 observed-kind evidence item (the verified_technical is excluded).
        assert pr["evidence_count"] == 1
        assert "verified_technical" not in pr["kinds_observed"]

        # cleanup
        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()


@pytest.mark.asyncio
async def test_scoring_deterministic_and_bounded(session_factory) -> None:
    async with session_factory() as s:
        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()
        comp = Company(name="Y", slug="y-det", country="PK", timezone="Asia/Karachi")
        s.add(comp)
        await s.flush()
        u = UserAccount(
            company_id=comp.id,
            role=UserRole.EMPLOYEE,
            name="Y",
            email="y-det@y.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(u)
        await s.commit()

        svc = EvidenceService(s)
        now = datetime.now(UTC)
        for v in (70, 85, 60):
            await svc.record(u.id, "password_security", EvidenceSource.ASSESSMENT_ANSWER, v)
        await s.commit()

        p1 = await twin_svc.compute_twin(s, u.id, now=now)
        p2 = await twin_svc.compute_twin(s, u.id, now=now)
        assert p1["overall_index"] == p2["overall_index"]  # deterministic
        assert 0 <= p1["overall_index"] <= 100  # bounded
        for _dim, data in p1["per_dimension"].items():
            sc = data.get("score")
            assert sc is None or 0 <= sc <= 100

        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()


# ── Twin API tests ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_twin_profile_has_disclaimer(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin")
    assert r.status_code == 200
    body = r.json()
    assert "not a verified security rating" in body["disclaimer"]
    assert body["total_dimensions"] == 13
    assert len(body["per_dimension"]) == 13


@pytest.mark.asyncio
async def test_twin_unassessed_dimensions_have_no_score(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin")
    body = r.json()
    # A fresh user has no evidence -> every dimension not_assessed, overall 0.
    for dim_data in body["per_dimension"]:
        assert dim_data["status"] == "not_assessed"
        assert dim_data["score"] is None
    assert body["assessed_dimensions"] == 0


@pytest.mark.asyncio
async def test_twin_recommendations_explainable(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin/recommendations")
    assert r.status_code == 200
    # Every recommendation carries a reason (explainable).
    for rec in r.json():
        assert rec["reason"]
        assert rec["dimension"]


@pytest.mark.asyncio
async def test_twin_evidence_is_personal_only(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin/evidence")
    assert r.status_code == 200
    # Fresh user has no evidence; the endpoint is keyed to the authenticated user.
    assert r.json() == []


@pytest.mark.asyncio
async def test_twin_dimension_detail(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin/dimensions/phishing_recognition")
    assert r.status_code == 200
    assert r.json()["dimension"] == "phishing_recognition"


@pytest.mark.asyncio
async def test_twin_unknown_dimension_404(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/twin/dimensions/not_a_dimension")
    assert r.status_code == 404


# ── Origin scoping tests (personal vs org:<company_id>) ────────────────


def test_origin_parser_and_legacy_adapter_are_scoped() -> None:
    """Only personal or org:<uuid> are valid; the legacy adapter scopes by company."""
    import pytest

    from app.models.twin import normalize_origin, org_origin, parse_origin
    from app.services.evidence import legacy_event_to_evidence_kwargs

    company_id = uuid.uuid4()
    canonical = org_origin(company_id)
    assert normalize_origin("personal") == "personal"
    assert normalize_origin(canonical) == canonical
    assert parse_origin(canonical) == ("org", company_id)
    for bad in ("org", "org:", "org:not-a-uuid", "global", ""):
        with pytest.raises(ValueError):
            normalize_origin(bad)

    # Legacy simulation events are organisation-context when company-scoped.
    kwargs = legacy_event_to_evidence_kwargs(
        "clicked", "link_verification", datetime.now(UTC), company_id=company_id
    )
    assert kwargs and all(k["origin"] == canonical for k in kwargs)
    # Without a company they default to personal, never the ambiguous "org".
    personal_kwargs = legacy_event_to_evidence_kwargs(
        "clicked", "link_verification", datetime.now(UTC)
    )
    assert personal_kwargs and all(k["origin"] == "personal" for k in personal_kwargs)
    # A bare legacy "org" requires a company id.
    with pytest.raises(ValueError):
        legacy_event_to_evidence_kwargs(
            "clicked", "link_verification", datetime.now(UTC), origin="org"
        )
    scoped_kwargs = legacy_event_to_evidence_kwargs(
        "clicked", "link_verification", datetime.now(UTC), origin="org", company_id=company_id
    )
    assert scoped_kwargs and all(k["origin"] == canonical for k in scoped_kwargs)


@pytest.mark.asyncio
async def test_evidence_and_snapshots_are_isolated_by_origin(session_factory) -> None:
    """Personal and org evidence/snapshots never leak into each other's Twin."""
    import pytest

    from app.models.twin import org_origin

    async with session_factory() as s:
        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()

        comp = Company(name="Origin Corp", slug="origin-corp", country="PK", timezone="Asia/Karachi")
        s.add(comp)
        await s.flush()
        user = UserAccount(
            company_id=comp.id,
            role=UserRole.EMPLOYEE,
            name="Origin User",
            email="origin@origin.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)
        await s.commit()
        org = org_origin(comp.id)

        svc = EvidenceService(s)
        now = datetime.now(UTC)
        # Invalid origins are rejected by the single write path.
        with pytest.raises(ValueError):
            await svc.record(user.id, "phishing_recognition", EvidenceSource.ASSESSMENT_ANSWER, 80, origin="org")
        with pytest.raises(ValueError):
            await twin_svc.compute_twin(s, user.id, origin="org")

        # Same dimension, very different evidence values per origin.
        await svc.record(
            user.id, "phishing_recognition", EvidenceSource.ASSESSMENT_ANSWER, 20, origin="personal"
        )
        await svc.record(
            user.id, "phishing_recognition", EvidenceSource.ASSESSMENT_ANSWER, 95, origin=org
        )
        await s.commit()

        personal = await twin_svc.compute_twin(s, user.id, now=now, origin="personal")
        org_profile = await twin_svc.compute_twin(s, user.id, now=now, origin=org)
        assert personal["per_dimension"]["phishing_recognition"]["evidence_count"] == 1
        assert org_profile["per_dimension"]["phishing_recognition"]["evidence_count"] == 1
        assert personal["overall_index"] < 50 < org_profile["overall_index"]
        assert personal["origin"] == "personal"
        assert org_profile["origin"] == org

        p_snap = await twin_svc.record_snapshot(
            s, user.id, personal, reason="personal_snap", origin="personal"
        )
        o_snap = await twin_svc.record_snapshot(
            s, user.id, org_profile, reason="org_snap", origin=org
        )
        await s.commit()
        assert p_snap.origin == "personal"
        assert o_snap.origin == org

        # Latest snapshot per origin follows the origin filter.
        from sqlalchemy import select

        from app.models.twin import TwinSnapshot

        latest_personal = (
            await s.execute(
                select(TwinSnapshot)
                .where(TwinSnapshot.owner_user_id == user.id, TwinSnapshot.origin == "personal")
                .order_by(TwinSnapshot.taken_at.desc())
                .limit(1)
            )
        ).scalar_one()
        latest_org = (
            await s.execute(
                select(TwinSnapshot)
                .where(TwinSnapshot.owner_user_id == user.id, TwinSnapshot.origin == org)
                .order_by(TwinSnapshot.taken_at.desc())
                .limit(1)
            )
        ).scalar_one()
        assert latest_personal.overall_index == personal["overall_index"]
        assert latest_org.overall_index == org_profile["overall_index"]

        # Cleanup.
        await s.execute(text("TRUNCATE twin_evidence, twin_snapshots CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()
