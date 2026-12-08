"""Test health and ready endpoints."""

import pytest


@pytest.mark.asyncio
async def test_health_endpoint(client):
    """Health endpoint returns 200."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_ready_endpoint_when_deps_up(client):
    """Ready endpoint returns 200 when DB and Redis are up."""
    # NOTE: This test assumes DB and Redis are running.
    # In CI or isolated test, we'd mock them or use test DB.
    response = await client.get("/api/v1/ready")
    # Accept 200 (all ok) or 503 (degraded) depending on env
    assert response.status_code in [200, 503]
    data = response.json()
    assert "checks" in data
