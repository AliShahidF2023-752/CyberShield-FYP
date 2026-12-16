"""Database engine and session factory (async)."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    echo=False,
    pool_pre_ping=True,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields a database session."""
    async with async_session_factory() as session:
        yield session


@asynccontextmanager
async def task_session() -> AsyncGenerator[AsyncSession, None]:
    """Session for Celery task entrypoints.

    Celery prefork workers call ``asyncio.run()`` per task, which creates a
    fresh event loop every time. Pooled asyncpg connections stay bound to the
    previous (now closed) loop, so the next task in the same worker process
    fails with "Future attached to a different loop". Disposing the pool when
    the task finishes keeps every task isolated to its own loop.
    """
    try:
        async with async_session_factory() as session:
            yield session
    finally:
        await engine.dispose()
