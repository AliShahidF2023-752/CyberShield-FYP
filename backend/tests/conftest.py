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

# Force the test database BEFORE app.core.db / app.main are imported.
# pydantic-settings reads DATABASE_URL from the environment.
os.environ["DATABASE_URL"] = os.environ.get(
    "DATABASE_URL_TEST",
    "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test",
)

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture
async def client():
    """Async HTTP client for testing (bound to the isolated test database)."""
    app = create_app()
    # Reset the slowapi limiter so each test starts with a clean rate-limit
    # state (prevents cross-test limiter pollution causing hangs/429s).
    from app.api.v1.auth import limiter

    limiter.reset()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
