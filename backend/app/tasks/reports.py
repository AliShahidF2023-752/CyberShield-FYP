"""Report generation tasks (M15, UC-30).

Celery task for PDF report generation (async via beat/queue).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.db import async_session_factory
from app.models.report_job import ReportJob, ReportJobStatus
from app.reports.generator import ReportGenerator
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _generate_report(job_id: str) -> dict:
    """
    Generate a PDF report job.

    Inner async implementation; wrapped by the Celery task below.
    """
    async with async_session_factory() as session:
        result = await session.execute(select(ReportJob).where(ReportJob.id == uuid.UUID(job_id)))
        job = result.scalar_one_or_none()

        if not job or job.status != ReportJobStatus.PENDING:
            return {"status": "skipped", "job_id": job_id}

        job.status = ReportJobStatus.RUNNING
        await session.flush()

        try:
            generator = ReportGenerator(session)
            filepath, fmt = await generator.generate(
                company_id=job.company_id,
                report_type=job.report_type,
                parameters=job.parameters_json,
                output_format="pdf",
                actor_id=job.requested_by,
            )

            job.output_path = filepath
            job.status = ReportJobStatus.COMPLETED
            job.completed_at = datetime.now(UTC)

            # Notify the requester that the report is ready (UC-30).
            if job.requested_by:
                from app.services.notifications import create_notification

                await create_notification(
                    session,
                    user_id=job.requested_by,
                    company_id=job.company_id,
                    notification_type="report_ready",
                    title="Your report is ready",
                    body=(
                        f"The {job.report_type.value} report has been generated "
                        "and is available for download."
                    ),
                    resource_type="report_job",
                    resource_id=job.id,
                )

            await session.commit()
            return {"status": "completed", "job_id": job_id, "path": filepath}

        except Exception as e:
            job.status = ReportJobStatus.FAILED
            await session.commit()
            logger.error("Report job %s failed: %s", job_id, e)
            return {"status": "failed", "job_id": job_id, "error": str(e)}


@celery_app.task(name="app.tasks.reports.generate_report_job")  # type: ignore[misc]
def generate_report_job(job_id: str) -> dict:
    """Celery entrypoint: generate a PDF report job.

    Same dispatch strategy as risk.py: a real worker has no running loop
    (asyncio.run is fine); eager mode inside a request's loop must not block
    it, so hand the coroutine over and return immediately.
    """
    import asyncio

    coro = _generate_report(job_id)

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        task = asyncio.ensure_future(coro, loop=loop)
        task.add_done_callback(lambda _t: _t.exception() if not _t.cancelled() else None)
        return {"queued": True, "mode": "eager"}

    return asyncio.run(coro)
