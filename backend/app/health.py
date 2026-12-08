"""Health and readiness check endpoints."""

import asyncpg
import redis.asyncio as redis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness check — always returns 200 if the app is running."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(settings: Settings = Depends(get_settings)) -> JSONResponse:
    """Readiness check — verifies DB and Redis connections."""
    checks: dict[str, str] = {}
    all_ok = True

    # Check PostgreSQL
    try:
        # asyncpg expects plain postgresql:// scheme, not SQLAlchemy's postgresql+asyncpg://
        dsn = str(settings.database_url).replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(dsn)
        await conn.close()
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e!s}"
        all_ok = False

    # Check Redis
    try:
        r = redis.from_url(str(settings.redis_url))  # type: ignore[no-untyped-call]
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e!s}"
        all_ok = False

    status_code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=status_code,
        content={"status": "ok" if all_ok else "degraded", "checks": checks},
    )
