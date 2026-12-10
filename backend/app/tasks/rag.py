"""RAG background tasks (M14).

Periodic KB re-ingestion for all companies.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select

from app.models.company import Company
from app.rag.ingest import ingest_directory
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

KB_DIR = Path(__file__).parent.parent.parent / "data" / "kb"


async def _reingest_all_companies() -> dict[str, int]:
    """
    Re-ingest KB for all active companies.

    Called by the Celery beat schedule (weekly).
    """
    from app.core.db import async_session_factory

    results: dict[str, int] = {}

    async with async_session_factory() as session:
        # Get all companies (Company has no is_active field)
        result = await session.execute(select(Company))
        companies = result.scalars().all()

        for company in companies:
            try:
                counts = await ingest_directory(session, company.id, KB_DIR)
                total = sum(counts.values())
                results[str(company.id)] = total
                logger.info(
                    "Re-ingested KB for company %s: %d chunks",
                    company.id,
                    total,
                )
            except Exception as e:
                logger.error("Failed to re-ingest KB for %s: %s", company.id, e)

        await session.commit()

    return results


@celery_app.task(name="app.tasks.rag.reingest_all_companies")  # type: ignore[misc]
def reingest_all_companies() -> dict[str, int]:
    """Celery Beat entrypoint: weekly KB re-ingestion.

    Same dispatch strategy as risk.py / reports.py.
    """
    import asyncio

    coro = _reingest_all_companies()

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        task = asyncio.ensure_future(coro, loop=loop)
        task.add_done_callback(lambda _t: _t.exception() if not _t.cancelled() else None)
        return {}

    return asyncio.run(coro)
