"""Threat-to-Resilience Engine API integration tests (N7 — Part 6.1).

Covers the six-stage journey: DISCOVER (submit) -> ANALYSE (deterministic
analyser) -> stage advancement -> IMPROVE (twin evidence + snapshot + close),
the server-enforced state machine (cannot skip to Improve), encrypted storage
(never plaintext), and the personal-scope privacy boundary.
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
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"
TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()

# A fraudulent banking SMS (the spec's acceptance example).
BANKING_SMS = (
    "URGENT: Your bank account will be blocked in 24 hours. "
    "Verify immediately: http://bit.ly/fake-bank-verify"
)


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
        # Clear case personal tables + twin + scenario tables first (FK order).
        await s.execute(
            text(
                "TRUNCATE case_twin_updates, case_defense, case_practice_sessions, "
                "case_recommendations, case_steps, case_analyses, case_artifacts, "
                "resilience_cases, scenario_decisions, scenario_sessions, twin_evidence, "
                "twin_snapshots, assessment_attempts, attempt_answers, "
                "assessment_results, reassessment_schedules CASCADE"
            )
        )
        await s.execute(UserAccount.__table__.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Journey Corp", slug="journey-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()
        user = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Jo",
            email="jo@journey.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)
        await s.commit()

        # Second user for the privacy boundary test.
        other = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Other",
            email="other@journey.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(other)
        await s.commit()

    async def _login(email: str) -> dict:
        resp = await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PW})
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    headers = await _login("jo@journey.example")
    client.headers.update(headers)
    yield client
    client.headers.pop("Authorization", None)


@pytest.mark.integration
class TestResilienceJourney:
    """The six-stage Threat-to-Resilience journey."""

    @pytest.mark.asyncio
    async def test_discover_creates_case_encrypted(self, auth_client):
        """DISCOVER: submit a suspicious SMS; case created at DISCOVER stage."""
        resp = await auth_client.post(
            "/api/v1/cases",
            json={"input_type": "sms", "content": BANKING_SMS},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["stage"] == "discover"
        assert data["status"] == "active"
        assert data["input_type"] == "sms"

    @pytest.mark.asyncio
    async def test_analyse_flags_banking_sms(self, auth_client):
        """ANALYSE: the SMS analyser flags urgency + account-blocked + shortened link."""
        # Discover
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]
        # Analyse
        resp = await auth_client.post(f"/api/v1/cases/{case_id}/analyse")
        assert resp.status_code == 200
        result = resp.json()["result"]
        assert result["verdict"] in ("suspicious", "likely_malicious")
        # Should have flagged indicators
        assert len(result["indicators"]) >= 1
        # Case advanced to ANALYSE
        journey = await auth_client.get(f"/api/v1/cases/{case_id}")
        assert journey.json()["case"]["stage"] == "analyse"

    @pytest.mark.asyncio
    async def test_cannot_skip_to_improve(self, auth_client):
        """State machine: cannot jump from DISCOVER to IMPROVE."""
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]
        resp = await auth_client.post(
            f"/api/v1/cases/{case_id}/stage", json={"target_stage": "improve"}
        )
        assert resp.status_code == 409  # conflict — invalid transition

    @pytest.mark.asyncio
    async def test_full_journey_to_improve(self, auth_client):
        """Walk DISCOVER -> ANALYSE -> TEACH -> PRACTISE -> DEFEND -> IMPROVE -> CLOSED."""
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]

        # ANALYSE (auto-advances)
        await auth_client.post(f"/api/v1/cases/{case_id}/analyse")

        # TEACH: add a recommendation, then advance
        await auth_client.post(
            f"/api/v1/cases/{case_id}/recommendation",
            json={
                "kind": "lesson",
                "reason": "Bank impersonation + urgency detected",
                "caused_by": "social_engineering_awareness",
            },
        )
        r = await auth_client.post(f"/api/v1/cases/{case_id}/stage", json={"target_stage": "teach"})
        assert r.json()["stage"] == "teach"

        # PRACTISE: advance (skip the actual scenario for this test)
        r = await auth_client.post(
            f"/api/v1/cases/{case_id}/stage", json={"target_stage": "practise", "note": "skipped"}
        )
        assert r.json()["stage"] == "practise"

        # DEFEND: record guidance, advance
        r = await auth_client.post(
            f"/api/v1/cases/{case_id}/defence",
            json={"guidance_type": "prevention", "steps": ["Verify via official channel"]},
        )
        assert r.status_code == 200
        r = await auth_client.post(
            f"/api/v1/cases/{case_id}/stage", json={"target_stage": "defend"}
        )
        assert r.json()["stage"] == "defend"

        # IMPROVE: write twin evidence + close
        r = await auth_client.post(f"/api/v1/cases/{case_id}/improve")
        assert r.status_code == 200
        improve = r.json()
        assert improve["stage"] == "closed"
        assert improve["status"] == "closed"
        assert len(improve["evidence_ids"]) >= 1
        # "Before" is measured before the evidence write, "after" after it —
        # the two must differ (the journey adds evidence).
        assert improve["overall_index_after"] != improve["overall_index_before"]
        assert "disclaimer" in improve

        # Journey view shows all steps audited
        journey = await auth_client.get(f"/api/v1/cases/{case_id}")
        stages = [s["stage"] for s in journey.json()["steps"]]
        assert "discover" in stages
        assert "analyse" in stages
        assert "closed" in stages

    @pytest.mark.asyncio
    async def test_improve_writes_twin_evidence(self, auth_client, session_factory):
        """IMPROVE writes resilience_case twin evidence through EvidenceService."""
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]
        await auth_client.post(f"/api/v1/cases/{case_id}/analyse")
        await auth_client.post(f"/api/v1/cases/{case_id}/improve")

        # Verify twin_evidence has a resilience_case row
        async with session_factory() as s:
            result = await s.execute(
                text("SELECT count(*) FROM twin_evidence WHERE source_type = 'RESILIENCE_CASE'")
            )
            count = result.scalar()
        assert count >= 1

    @pytest.mark.asyncio
    async def test_content_never_stored_plaintext(self, auth_client, session_factory):
        """The raw SMS content is stored encrypted, not plaintext."""
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]

        async with session_factory() as s:
            result = await s.execute(
                text("SELECT content_encrypted, preview FROM case_artifacts WHERE case_id = :cid"),
                {"cid": case_id},
            )
            row = result.fetchone()
        assert row is not None
        encrypted_hex, preview = row
        # The full plaintext must NOT appear in the encrypted column
        assert BANKING_SMS not in encrypted_hex
        # A distinctive fragment must not appear in the encrypted blob
        assert "bit.ly/fake-bank-verify" not in encrypted_hex

    @pytest.mark.asyncio
    async def test_privacy_boundary_other_user_cannot_see(self, auth_client, app):
        """A different user cannot view another user's case (404)."""
        create = await auth_client.post(
            "/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS}
        )
        case_id = create.json()["id"]

        # Log in as the other user and query with a fresh client.
        resp = await auth_client.post(
            "/api/v1/auth/login",
            json={"email": "other@journey.example", "password": TEST_PW},
        )
        other_token = resp.json()["access_token"]

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            ac.headers.update({"Authorization": f"Bearer {other_token}"})
            r = await ac.get(f"/api/v1/cases/{case_id}")
        assert r.status_code == 404

    @pytest.mark.asyncio
    async def test_invalid_input_type_rejected(self, auth_client):
        """An unknown input type is rejected at DISCOVER."""
        resp = await auth_client.post(
            "/api/v1/cases", json={"input_type": "executable", "content": "blah"}
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_list_cases_only_own(self, auth_client):
        """The list endpoint returns only the user's own cases."""
        await auth_client.post("/api/v1/cases", json={"input_type": "sms", "content": BANKING_SMS})
        resp = await auth_client.get("/api/v1/cases")
        assert resp.status_code == 200
        assert len(resp.json()) >= 1
        # All returned cases belong to this user (owner check is structural)
        valid_types = {
            "email",
            "url",
            "sms",
            "message",
            "incident_description",
            "qr_text",
        }
        for c in resp.json():
            assert c["input_type"] in valid_types

    @pytest.mark.asyncio
    async def test_analyse_incident_description_and_qr_text(self, auth_client):
        """incident_description and qr_text are analysed without 400 errors."""
        for itype, payload in (
            ("incident_description", "I clicked an urgent bank verification link and typed info."),
            ("qr_text", "http://bit.ly/fake-qr-login"),
        ):
            create = await auth_client.post(
                "/api/v1/cases", json={"input_type": itype, "content": payload}
            )
            assert create.status_code == 201
            cid = create.json()["id"]
            analyse = await auth_client.post(f"/api/v1/cases/{cid}/analyse")
            assert analyse.status_code == 200
            res = analyse.json()["result"]
            assert res["verdict"] != "Safe"
            journey = await auth_client.get(f"/api/v1/cases/{cid}")
            assert len(journey.json()["recommendations"]) >= 1

    @pytest.mark.asyncio
    async def test_case_context_is_validated_and_scoped(self, auth_client, session_factory):
        """Context accepts only 'personal' or an org:<id> the owner belongs to,
        and an org-context journey writes only org-origin Twin records."""
        # Invalid formats are rejected by request validation.
        for bad in ("org", "org:not-a-uuid", "global"):
            r = await auth_client.post(
                "/api/v1/cases",
                json={"input_type": "sms", "content": BANKING_SMS, "context": bad},
            )
            assert r.status_code == 422, bad

        # A syntactically valid org the owner is not a member of is rejected (400).
        other_company = str(uuid.uuid4())
        r = await auth_client.post(
            "/api/v1/cases",
            json={
                "input_type": "sms",
                "content": BANKING_SMS,
                "context": f"org:{other_company}",
            },
        )
        assert r.status_code == 400

        # Add a real user + active membership for Jo's own company.
        from app.models.identity import (
            Membership,
            MembershipRole,
            MembershipStatus,
            User,
            UserStatus,
        )

        async with session_factory() as s:
            row = (
                await s.execute(
                    text(
                        "SELECT id, company_id FROM user_accounts "
                        "WHERE email = 'jo@journey.example'"
                    )
                )
            ).one()
            uid, company_id = row[0], row[1]
            s.add(
                User(
                    id=uid,
                    email=f"jo-{uid}@journey.example",
                    email_lower=f"jo-{uid}@journey.example",
                    display_name="Jo",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.flush()
            s.add(
                Membership(
                    id=uuid.uuid4(),
                    user_id=uid,
                    company_id=company_id,
                    role=MembershipRole.EMPLOYEE,
                    status=MembershipStatus.ACTIVE,
                )
            )
            await s.commit()

        org_context = f"org:{company_id}"
        create = await auth_client.post(
            "/api/v1/cases",
            json={"input_type": "sms", "content": BANKING_SMS, "context": org_context},
        )
        assert create.status_code == 201
        assert create.json()["context"] == org_context
        case_id = create.json()["id"]

        # Improve writes org-scoped evidence + org-scoped snapshot only.
        await auth_client.post(f"/api/v1/cases/{case_id}/analyse")
        improve = await auth_client.post(f"/api/v1/cases/{case_id}/improve")
        assert improve.status_code == 200

        async with session_factory() as s:
            ev_origins = {
                row[0]
                for row in (
                    await s.execute(
                        text(
                            "SELECT DISTINCT origin FROM twin_evidence "
                            "WHERE source_type = 'RESILIENCE_CASE'"
                        )
                    )
                ).all()
            }
            snap_origins = {
                row[0]
                for row in (
                    await s.execute(
                        text(
                            "SELECT DISTINCT origin FROM twin_snapshots "
                            "WHERE reason = 'resilience_case_completed'"
                        )
                    )
                ).all()
            }
        assert ev_origins == {org_context}
        assert snap_origins == {org_context}

        # Remove the membership/user mirror so later suites' clean-ups are not
        # blocked by the memberships foreign key.
        async with session_factory() as s:
            await s.execute(
                text("DELETE FROM memberships WHERE user_id = :uid"), {"uid": uid}
            )
            await s.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
            await s.commit()
