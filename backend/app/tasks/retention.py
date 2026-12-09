"""Retention beat job (M15).

Daily: delete/expire data older than retention_days per table class.
Audit logs kept 7 years (never deleted).
"""

from __future__ import annotations

import logging

from app.core.db import async_session_factory
from app.services.retention import run_retention

logger = logging.getLogger(__name__)


async def retention_job() -> dict:
    """
    Run the retention job (called by Celery beat, daily).

    Logs a summary of deleted rows.
    """
    async with async_session_factory() as session:
        summary = await run_retention(session)

    logger.info("Retention job summary: %s", summary)
    return summary
