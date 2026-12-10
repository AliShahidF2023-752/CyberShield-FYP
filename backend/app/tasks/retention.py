"""Retention beat job (M15).

Daily: delete/expire data older than retention_days per table class.
Audit logs kept 7 years (never deleted).
"""

from __future__ import annotations

import logging

from app.core.db import async_session_factory
from app.services.retention import run_retention
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _retention_job() -> dict:
    """
    Run the retention job (called by Celery beat, daily).

    Logs a summary of deleted rows.
    """
    async with async_session_factory() as session:
        summary = await run_retention(session)

    logger.info("Retention job summary: %s", summary)
    return summary


@celery_app.task(name="app.tasks.retention.retention_job")  # type: ignore[misc]
def retention_job() -> dict:
    """Celery Beat entrypoint: daily data retention.

    Same dispatch strategy as risk.py / reports.py.
    """
    import asyncio

    coro = _retention_job()

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        task = asyncio.ensure_future(coro, loop=loop)
        task.add_done_callback(lambda _t: _t.exception() if not _t.cancelled() else None)
        return {"queued": True, "mode": "eager"}

    return asyncio.run(coro)
