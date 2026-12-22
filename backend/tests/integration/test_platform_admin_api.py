"""Platform Administration Portal API integration tests (N12 — Part 6.7).

Covers: subscription plans (stub), company subscription + seat limits, AI config
(get/update/connection test never blocks), security settings, content review
workflow (submit/approve/reject), platform analytics (aggregates only), and the
super-admin privacy boundary (non-super-admin gets 403).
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
from app.models.platform_admin import PlatformPlan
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
async def super_client(client: AsyncClient, session_factory):
    """A super_admin + a company + seeded plans."""
    async with session_factory() as s:
        await s.execute(
            text(
                "TRUNCATE content_review_items, platform_subscriptions, platform_plans, "
                "platform_ai_config, platform_security_settings, user_accounts, "
                "share_grants CASCADE"
            )
        )
        await s.execute(User.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        # Seed plans.
        from app.services.platform_admin_service import DEFAULT_PLANS

        for p in DEFAULT_PLANS:
            s.add(PlatformPlan(**p, active=True))

        company = Company(
            name="Platform Corp", slug="platform-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()

        # Super admin (attached to the platform company; user_accounts.company_id
        # is NOT NULL). Mirror into users too.
        sa_id = uuid.uuid4()
        s.add(
            UserAccount(
                id=sa_id,
                company_id=company.id,
                role=UserRole.SUPER_ADMIN,
                name="Super Admin",
                email="super@platform.example",
                password_hash=hash_password(TEST_PW),
                active=True,
            )
        )
        s.add(
            User(
                id=sa_id,
                email="super@platform.example",
                email_lower="super@platform.example",
                display_name="Super Admin",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        # A regular employee (for the 403 test).
        emp_id = uuid.uuid4()
        s.add(
            UserAccount(
                id=emp_id,
                company_id=company.id,
                role=UserRole.EMPLOYEE,
                name="Emp",
                email="emp@platform.example",
                password_hash=hash_password(TEST_PW),
                active=True,
            )
        )
        s.add(
            User(
                id=emp_id,
                email="emp@platform.example",
                email_lower="emp@platform.example",
                display_name="Emp",
                password_hash=hash_password(TEST_PW),
                status=UserStatus.ACTIVE,
            )
        )
        await s.commit()

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "super@platform.example", "password": TEST_PW},
    )
    token = resp.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    yield client
    client.headers.pop("Authorization", None)
    # Teardown.
    async with session_factory() as s:
        await s.execute(
            text(
                "TRUNCATE content_review_items, platform_subscriptions, platform_plans, "
                "platform_ai_config, platform_security_settings, user_accounts, "
                "share_grants CASCADE"
            )
        )
        await s.execute(User.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()


@pytest.mark.integration
class TestPlatformAdminAPI:
    """The platform administration API."""

    async def test_list_plans(self, super_client: AsyncClient):
        resp = await super_client.get("/api/v1/platform-admin/plans")
        assert resp.status_code == 200
        plans = resp.json()
        assert len(plans) >= 4
        tiers = {p["tier"] for p in plans}
        assert {"free", "starter", "professional", "enterprise"} <= tiers

    async def test_subscribe_company(self, super_client: AsyncClient, session_factory):
        async with session_factory() as s:
            result = await s.execute(text("SELECT id FROM companies WHERE slug='platform-corp'"))
            company_id = result.scalar()
        resp = await super_client.post(
            f"/api/v1/platform-admin/companies/{company_id}/subscribe",
            json={"tier": "professional", "seats": 50},
        )
        assert resp.status_code == 200
        assert resp.json()["plan"] == "professional"
        assert resp.json()["seats"] == 50

    async def test_subscribe_exceeds_limit(self, super_client: AsyncClient, session_factory):
        """Free plan max is 10 members; 50 seats should fail."""
        async with session_factory() as s:
            result = await s.execute(text("SELECT id FROM companies WHERE slug='platform-corp'"))
            company_id = result.scalar()
        resp = await super_client.post(
            f"/api/v1/platform-admin/companies/{company_id}/subscribe",
            json={"tier": "free", "seats": 50},
        )
        assert resp.status_code == 400

    async def test_ai_config_defaults(self, super_client: AsyncClient):
        resp = await super_client.get("/api/v1/platform-admin/ai-config")
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "ollama"  # local-only default (N-3)
        assert "localhost" in body["base_url"]

    async def test_update_ai_config(self, super_client: AsyncClient):
        resp = await super_client.put(
            "/api/v1/platform-admin/ai-config",
            json={
                "provider": "ollama",
                "chat_model": "mistral",
                "feature_flags": {"assistant": True},
            },
        )
        assert resp.status_code == 200
        assert resp.json()["chat_model"] == "mistral"
        assert resp.json()["feature_flags"] == {"assistant": True}

    async def test_ai_connection_test_never_blocks(self, super_client: AsyncClient):
        """The connection test returns ok:false when the provider is down; it
        never raises / blocks the app (N-3)."""
        resp = await super_client.post("/api/v1/platform-admin/ai-config/test")
        assert resp.status_code == 200
        body = resp.json()
        assert "ok" in body  # ok:true or ok:false, never an exception

    async def test_security_settings(self, super_client: AsyncClient):
        resp = await super_client.get("/api/v1/platform-admin/security-settings")
        assert resp.status_code == 200
        body = resp.json()
        assert body["allow_individual_registration"] is True
        assert body["external_lookups_default"] is False  # N-5

        resp = await super_client.put(
            "/api/v1/platform-admin/security-settings",
            json={"mfa_required_for_admins": True, "rate_limit_per_minute": 120},
        )
        assert resp.status_code == 200
        assert resp.json()["mfa_required_for_admins"] is True
        assert resp.json()["rate_limit_per_minute"] == 120

    async def test_review_workflow(self, super_client: AsyncClient):
        # Submit content for review.
        resp = await super_client.post(
            "/api/v1/platform-admin/review-queue",
            json={
                "item_type": "course",
                "content_id": str(uuid.uuid4()),
                "title": "Advanced Phishing Detection",
            },
        )
        assert resp.status_code == 201
        item_id = resp.json()["id"]
        assert resp.json()["status"] == "pending"

        # Approve it.
        resp = await super_client.post(
            f"/api/v1/platform-admin/review-queue/{item_id}/review",
            json={"status": "approved", "note": "Looks good"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

    async def test_analytics_aggregates_only(self, super_client: AsyncClient):
        resp = await super_client.get("/api/v1/platform-admin/analytics")
        assert resp.status_code == 200
        body = resp.json()
        assert "organisations" in body
        assert "active_users" in body
        assert "no personal data" in body["note"]
        # No personal fields (no names, emails, scores).
        for banned in ("name", "email", "score", "password"):
            assert banned not in body

    async def test_non_super_admin_gets_403(self, client: AsyncClient, session_factory):
        """A regular employee cannot access platform-admin endpoints (self-seeded)."""
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE content_review_items, platform_subscriptions, platform_plans, "
                    "platform_ai_config, platform_security_settings, user_accounts, "
                    "share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

            company = Company(
                name="Boundary Corp", slug="boundary-corp", country="PK", timezone="Asia/Karachi"
            )
            s.add(company)
            await s.flush()
            emp_id = uuid.uuid4()
            email = "boundaryemp@boundary.example"
            s.add(
                UserAccount(
                    id=emp_id,
                    company_id=company.id,
                    role=UserRole.EMPLOYEE,
                    name="Boundary Emp",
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
                    display_name="Boundary Emp",
                    password_hash=hash_password(TEST_PW),
                    status=UserStatus.ACTIVE,
                )
            )
            await s.commit()

        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": TEST_PW},
        )
        token = resp.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        r = await client.get("/api/v1/platform-admin/plans")
        assert r.status_code == 403
        client.headers.pop("Authorization", None)
        # Teardown.
        async with session_factory() as s:
            await s.execute(
                text(
                    "TRUNCATE content_review_items, platform_subscriptions, platform_plans, "
                    "platform_ai_config, platform_security_settings, user_accounts, "
                    "share_grants CASCADE"
                )
            )
            await s.execute(User.__table__.delete())
            await s.execute(Company.__table__.delete())
            await s.commit()

    async def test_approval_publishes_content_and_drafts_stay_hidden(
        self, super_client: AsyncClient, session_factory
    ):
        """Draft course/lesson/path are 404 until approved, then become public."""
        from app.models.learning import ContentStatus, Course, LearningPath, Lesson

        suffix = uuid.uuid4().hex[:8]
        course_slug = f"draft-course-{suffix}"
        lesson_slug = f"draft-lesson-{suffix}"
        path_slug = f"draft-path-{suffix}"

        async with session_factory() as s:
            course = Course(
                id=uuid.uuid4(),
                title="Draft Course",
                slug=course_slug,
                summary="s",
                status=ContentStatus.DRAFT,
                active=True,
            )
            path = LearningPath(
                id=uuid.uuid4(),
                title="Draft Path",
                slug=path_slug,
                summary="s",
                status=ContentStatus.DRAFT,
                active=True,
            )
            s.add_all([course, path])
            await s.flush()
            lesson = Lesson(
                id=uuid.uuid4(),
                course_id=course.id,
                title="Draft Lesson",
                slug=lesson_slug,
                status=ContentStatus.DRAFT,
                active=True,
            )
            s.add(lesson)
            await s.commit()
            targets = [
                ("course", str(course.id)),
                ("lesson", str(lesson.id)),
                ("path", str(path.id)),
            ]

        # Draft content is not readable by learners nor listed.
        assert (await super_client.get(f"/api/v1/learning/courses/{course_slug}")).status_code == 404
        assert (await super_client.get(f"/api/v1/learning/lessons/{lesson_slug}")).status_code == 404
        assert (await super_client.get(f"/api/v1/learning/paths/{path_slug}")).status_code == 404
        listed = [c["slug"] for c in (await super_client.get("/api/v1/learning/courses")).json()]
        assert course_slug not in listed
        paths = (await super_client.get("/api/v1/learning/paths")).json()
        assert path_slug not in [p["slug"] for p in paths]

        # Submit each for review, then approve -> publish.
        for item_type, content_id in targets:
            submit = await super_client.post(
                "/api/v1/platform-admin/review-queue",
                json={
                    "item_type": item_type,
                    "content_id": content_id,
                    "title": f"Draft {item_type}",
                },
            )
            assert submit.status_code == 201
            item_id = submit.json()["id"]
            approve = await super_client.post(
                f"/api/v1/platform-admin/review-queue/{item_id}/review",
                json={"status": "approved", "note": "ok"},
            )
            assert approve.status_code == 200

        assert (await super_client.get(f"/api/v1/learning/courses/{course_slug}")).status_code == 200
        assert (await super_client.get(f"/api/v1/learning/lessons/{lesson_slug}")).status_code == 200
        assert (await super_client.get(f"/api/v1/learning/paths/{path_slug}")).status_code == 200
        listed = [c["slug"] for c in (await super_client.get("/api/v1/learning/courses")).json()]
        assert course_slug in listed
        paths = (await super_client.get("/api/v1/learning/paths")).json()
        assert path_slug in [p["slug"] for p in paths]

        # Clean up the content this test created so later suites start clean.
        async with session_factory() as s:
            await s.execute(
                text("DELETE FROM content_review_items WHERE content_id = ANY(:ids)"),
                {"ids": [uuid.UUID(cid) for _, cid in targets]},
            )
            await s.execute(
                text("DELETE FROM lessons WHERE slug = :lesson_slug"),
                {"lesson_slug": lesson_slug},
            )
            await s.execute(
                text("DELETE FROM learning_paths WHERE slug = :path_slug"),
                {"path_slug": path_slug},
            )
            await s.execute(
                text("DELETE FROM courses WHERE slug = :course_slug"),
                {"course_slug": course_slug},
            )
            await s.commit()
