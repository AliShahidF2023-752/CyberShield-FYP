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

logger = logging.getLogger(__name__)


async def generate_report_job(job_id: str) -> dict:
    """
    Generate a PDF report job.

    Called by Celery when a PDF report is requested.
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

            await session.commit()
            return {"status": "completed", "job_id": job_id, "path": filepath}

        except Exception as e:
            job.status = ReportJobStatus.FAILED
            await session.commit()
            logger.error("Report job %s failed: %s", job_id, e)
            return {"status": "failed", "job_id": job_id, "error": str(e)}
