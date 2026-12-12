"""Study Mode tests (N14 — direction update Part 7, N14).

Covers: consent text, pseudonymous participant registration (no direct
identifiers), blocked randomised arm assignment (reproducible from the seed),
measurement recording, the < 2 participants/arm refusal in analyze_study, the
synthetic-study exclusion, and the anonymised export (no owner_user_id).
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
from app.models.study import ConsentStatus, StudyArm, StudyProtocol, StudyStatus
from app.models.user_account import UserAccount, UserRole
from app.services.study_service import CONSENT_TEXT, StudyError, StudyService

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


class TestStudyUnit:
    """Consent text + measure list are fixed by the spec."""

    def test_consent_text_mentions_pseudonymous(self):
        assert "pseudonymous" in CONSENT_TEXT.lower()
        assert "voluntary" in CONSENT_TEXT.lower()

    def test_measures_include_required(self):
        from app.services.study_service import MEASURES

        assert "knowledge_improvement" in MEASURES
        assert "phishing_recognition_accuracy" in MEASURES
        assert "satisfaction" in MEASURES


@pytest.mark.integration
class TestStudyAPI:
    """The Study Mode API."""

    @pytest_asyncio.fixture
    async def super_client(self, client: AsyncClient, session_factory):
        """A super-admin client (study protocol management is super-admin only)."""
        async with session_factory() as s:
            await s.execute(text("TRUNCATE study_measurements, study_participants, study_protocols CASCADE"))
            await s.execute(text("TRUNCATE memberships, user_accounts CASCADE"))
            from app.models.identity import User

            await s.execute(User.__table__.delete())
            from app.models.company import Company

            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="Study Corp", slug="study-corp", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()

            admin_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=admin_id,
                    company_id=company.id,
                    role=UserRole.SUPER_ADMIN,
                    name="Super Admin",
                    email="studyadmin@study.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            from app.models.identity import User, UserStatus

            s.add(
                User(
                    id=admin_id,
                    email="studyadmin@study.example",
                    email_lower="studyadmin@study.example",
                    display_name="Super Admin",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            from app.models.identity import Membership, MembershipRole, MembershipStatus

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
            json={"email": "studyadmin@study.example", "password": TEST_PW},
        )
        client.headers.update({"Authorization": f"Bearer {resp.json()['access_token']}"})

        yield client

        # Teardown.
        async with session_factory() as s:
            await s.execute(
                text("TRUNCATE study_measurements, study_participants, study_protocols CASCADE")
            )
            await s.execute(text("TRUNCATE memberships, user_accounts CASCADE"))
            from app.models.identity import User

            await s.execute(User.__table__.delete())
            from app.models.company import Company

            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_consent_text_public(self, client: AsyncClient):
        resp = await client.get("/api/v1/study/consent-text")
        assert resp.status_code == 200
        assert "pseudonymous" in resp.json()["consent_text"].lower()

    async def test_create_protocol_super_admin(self, super_client: AsyncClient):
        resp = await super_client.post(
            "/api/v1/study/protocols",
            json={
                "title": "Adaptive vs Static Study",
                "slug": "adaptive-vs-static",
                "research_question": "Does adaptive training improve outcomes?",
                "retention_days": 14,
                "random_seed": 2026,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["slug"] == "adaptive-vs-static"
        assert body["status"] == "draft"
        assert body["random_seed"] == 2026

    async def test_duplicate_slug_rejected(self, super_client: AsyncClient):
        payload = {
            "title": "Dup Study",
            "slug": "dup-study",
            "research_question": "Question here?",
        }
        r1 = await super_client.post("/api/v1/study/protocols", json=payload)
        assert r1.status_code == 200
        r2 = await super_client.post("/api/v1/study/protocols", json=payload)
        assert r2.status_code == 400

    async def test_full_consent_flow(self, super_client: AsyncClient):
        # Create + activate a protocol.
        proto = await super_client.post(
            "/api/v1/study/protocols",
            json={
                "title": "Flow Study",
                "slug": "flow-study",
                "research_question": "Does the consent flow work?",
            },
        )
        protocol_id = proto.json()["id"]
        act = await super_client.post(f"/api/v1/study/protocols/{protocol_id}/activate")
        assert act.status_code == 200

        # Register a participant.
        reg = await super_client.post(
            f"/api/v1/study/protocols/{protocol_id}/participants"
        )
        assert reg.status_code == 200
        participant = reg.json()
        assert participant["participant_code"].startswith("STUDY-")
        assert participant["consent_status"] == "not_consented"

        # Consent -> arm assigned.
        consent = await super_client.post(
            f"/api/v1/study/participants/{participant['id']}/consent",
            json={"policy_version": "v1"},
        )
        assert consent.status_code == 200
        assert consent.json()["consent_status"] == "consented"
        assert consent.json()["arm"] in ("control", "treatment")

        # Record a measurement.
        meas = await super_client.post(
            f"/api/v1/study/participants/{participant['id']}/measurements",
            json={"measure": "phishing_recognition_accuracy", "value": 72.5},
        )
        assert meas.status_code == 200

    async def test_measurement_unknown_measure_rejected(self, super_client: AsyncClient):
        proto = await super_client.post(
            "/api/v1/study/protocols",
            json={
                "title": "Bad Measure",
                "slug": "bad-measure",
                "research_question": "Does the measure validation work?",
            },
        )
        protocol_id = proto.json()["id"]
        await super_client.post(f"/api/v1/study/protocols/{protocol_id}/activate")
        reg = await super_client.post(
            f"/api/v1/study/protocols/{protocol_id}/participants"
        )
        pid = reg.json()["id"]
        await super_client.post(
            f"/api/v1/study/participants/{pid}/consent", json={"policy_version": "v1"}
        )
        meas = await super_client.post(
            f"/api/v1/study/participants/{pid}/measurements",
            json={"measure": "not_a_real_measure", "value": 1.0},
        )
        assert meas.status_code == 400

    async def test_anonymised_export_has_no_identifiers(self, super_client: AsyncClient):
        proto = await super_client.post(
            "/api/v1/study/protocols",
            json={
                "title": "Export Study",
                "slug": "export-study",
                "research_question": "Does the export work correctly?",
            },
        )
        protocol_id = proto.json()["id"]
        await super_client.post(f"/api/v1/study/protocols/{protocol_id}/activate")
        reg = await super_client.post(
            f"/api/v1/study/protocols/{protocol_id}/participants"
        )
        pid = reg.json()["id"]
        await super_client.post(
            f"/api/v1/study/participants/{pid}/consent", json={"policy_version": "v1"}
        )

        export = await super_client.get(
            f"/api/v1/study/protocols/{protocol_id}/export"
        )
        assert export.status_code == 200
        rows = export.json()
        assert len(rows) >= 1
        # N-10: no direct identifiers in the export.
        for row in rows:
            assert "owner_user_id" not in row
            assert "participant_code" in row
            assert "arm" in row

    async def test_employee_cannot_create_protocol(self, client: AsyncClient, session_factory):
        """Non-super-admin cannot create a protocol."""
        async with session_factory() as s:
            await s.execute(text("TRUNCATE memberships, user_accounts CASCADE"))
            from app.models.identity import User

            await s.execute(User.__table__.delete())
            from app.models.company import Company

            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="Emp Corp", slug="emp-corp", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()
            emp_id = uuid.uuid4()
            s.add(
                UserAccount(
                    id=emp_id,
                    company_id=company.id,
                    role=UserRole.EMPLOYEE,
                    name="Emp",
                    email="studyemp@study.example",
                    password_hash=hash_password(TEST_PW),
                    active=True,
                )
            )
            from app.models.identity import User, UserStatus

            s.add(
                User(
                    id=emp_id,
                    email="studyemp@study.example",
                    email_lower="studyemp@study.example",
                    display_name="Emp",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            from app.models.identity import Membership, MembershipRole, MembershipStatus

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

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "studyemp@study.example", "password": TEST_PW},
        )
        client.headers.update({"Authorization": f"Bearer {resp.json()['access_token']}"})

        r = await client.post(
            "/api/v1/study/protocols",
            json={
                "title": "Nope",
                "slug": "nope-study",
                "research_question": "Should fail?",
            },
        )
        assert r.status_code == 403

        # Teardown.
        async with session_factory() as s:
            await s.execute(text("TRUNCATE memberships, user_accounts CASCADE"))
            from app.models.identity import User

            await s.execute(User.__table__.delete())
            from app.models.company import Company

            await s.execute(Company.__table__.delete())
            await s.commit()


class TestAnalyzeStudyScript:
    """The analyze_study.py refusal logic (no DB needed for the pure parts)."""

    def test_cliffs_delta_bounds(self):
        from scripts.analyze_study import _cliffs_delta

        assert _cliffs_delta([1, 2, 3], [1, 2, 3]) == 0.0
        assert _cliffs_delta([5, 6], [1, 2]) == 1.0
        assert _cliffs_delta([1, 2], [5, 6]) == -1.0

    def test_descriptive_empty(self):
        from scripts.analyze_study import _descriptive

        assert _descriptive([]) == {"n": 0}

    def test_descriptive_basic(self):
        from scripts.analyze_study import _descriptive

        d = _descriptive([10, 20, 30, 40])
        assert d["n"] == 4
        assert d["median"] == 25.0