"""RAG background tasks (M14).

Periodic KB re-ingestion for all companies.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select

from app.models.company import Company
from app.rag.ingest import ingest_directory

logger = logging.getLogger(__name__)

KB_DIR = Path(__file__).parent.parent.parent / "data" / "kb"


async def reingest_all_companies() -> dict[str, int]:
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
