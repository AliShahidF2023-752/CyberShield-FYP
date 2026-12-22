"""Pytest fixtures.

Test-database isolation: the integration tests build the app via
``create_app()``, which reads ``DATABASE_URL`` from the environment through
``app.core.config.Settings`` (and ``app.core.db`` builds its engine from the
same setting at import time). We point ``DATABASE_URL`` at the dedicated
``cybershield_test`` database *before* any app module is imported, so no test
ever reads or writes the live development database. This prevents test
fixtures (templates, campaigns, employees) from leaking into demo data.
"""

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# Force the test database BEFORE app.core.db / app.main are imported.
# pydantic-settings reads DATABASE_URL from the environment.
TEST_DB_URL = os.environ.get(
    "DATABASE_URL_TEST",
    "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL

from app.core.db import engine as global_engine  # noqa: E402
from app.core.db import get_session  # noqa: E402
from app.main import create_app  # noqa: E402

# Tables with a foreign key to user_accounts, in dependency order (children
# before parents). Several test fixtures clear user_accounts with a plain
# DELETE; without clearing these first, the delete fails with an FK violation
# whenever an earlier test created progress/evidence rows for a test user.
# Using TRUNCATE ... CASCADE in the same order makes the cleanup order-proof.
USER_ACCOUNT_CHILD_TABLES = (
    "share_grants",
    "case_twin_updates",
    "case_defense",
    "case_practice_sessions",
    "case_recommendations",
    "case_steps",
    "case_analyses",
    "case_artifacts",
    "resilience_cases",
    "incident_steps",
    "incident_reports",
    "checklist_progress",
    "toolkit_runs",
    "scenario_decisions",
    "scenario_sessions",
    "assessment_results",
    "assessment_attempts",
    "reassessment_schedules",
    "course_progress",
    "lesson_progress",
    "enrollments",
    "twin_evidence",
    "twin_snapshots",
    "point_ledger",
    "user_badges",
    "streaks",
    "challenge_progress",
    "user_leaderboard_optouts",
    "certificates",
    "study_participants",
    "memberships",
    "password_reset_tokens",
    "notifications",
)


async def truncate_user_account_children(factory) -> None:
    """Clear every table referencing user_accounts so its DELETE cannot fail."""
    from sqlalchemy import text as _text

    async with factory() as s:
        await s.execute(
            _text(f"TRUNCATE {', '.join(USER_ACCOUNT_CHILD_TABLES)} CASCADE")
        )
        await s.commit()


@pytest.fixture
async def client():
    """Async HTTP client for testing (bound to the isolated test database)."""
    test_engine = create_async_engine(TEST_DB_URL, poolclass=NullPool)
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    app = create_app()

    async def _override_session():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _override_session

    # Reset the slowapi limiter so each test starts with a clean rate-limit
    # state (prevents cross-test limiter pollution causing hangs/429s).
    from app.api.v1.auth import limiter

    limiter.reset()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        await test_engine.dispose()
        await global_engine.dispose()
