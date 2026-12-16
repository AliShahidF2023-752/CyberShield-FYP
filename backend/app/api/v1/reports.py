"""Reports API (M15, UC-30; W-24).

POST /reports — create report job (PDF/CSV/JSON).
GET /reports — list jobs.
GET /reports/{id}/download — scope-checked download (audited).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.report_job import ReportJob, ReportJobStatus, ReportType
from app.models.user_account import UserAccount, UserRole
from app.reports.generator import ReportGenerator
from app.services.reporting_v2_service import ReportingV2Service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportRequest(BaseModel):
    report_type: ReportType
    format: str = Field(default="pdf", pattern="^(pdf|csv|json)$")
    parameters: dict = Field(default_factory=dict)


class ReportJobResponse(BaseModel):
    id: uuid.UUID
    report_type: str
    status: str
    output_path: str | None
    created_at: object

    model_config = {"from_attributes": True}


@router.post("", response_model=ReportJobResponse)
async def create_report(
    body: ReportRequest,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ReportJobResponse:
    """Create a report job (UC-30). CSV/JSON immediate; PDF via Celery."""
    # Scope check: employees (and personal users) can only request their own
    # employee_risk or individual_v2 report.
    v2_types = (ReportType.INDIVIDUAL_V2, ReportType.ORGANISATION_V2)
    if user.role == UserRole.EMPLOYEE and body.report_type not in (
        ReportType.EMPLOYEE_RISK,
        ReportType.INDIVIDUAL_V2,
    ):
        raise HTTPException(status_code=403, detail="Employees may only request personal reports")
    if user.company_id is None and body.report_type != ReportType.INDIVIDUAL_V2:
        raise HTTPException(
            status_code=403,
            detail="Personal accounts may only request the Individual Readiness (V2) report",
        )

    effective_company_id = user.company_id or uuid.UUID(int=0)
    job = ReportJob(
        company_id=effective_company_id,
        requested_by=user.id,
        report_type=body.report_type,
        parameters_json=body.parameters,
        status=ReportJobStatus.PENDING,
    )
    db.add(job)
    await db.flush()

    # N13 Reporting V2: generate synchronously as JSON (the three-section payload
    # with the 1.4 disclaimer). No Celery dependency for V2.
    if body.report_type in v2_types:
        service = ReportingV2Service(db)
        if body.report_type == ReportType.INDIVIDUAL_V2:
            # Individual report is scoped to the requesting user (N-1 boundary).
            v2 = await service.individual_report(user.id)
        else:
            v2 = await service.organisation_report(user.company_id)
        payload = service.to_dict(v2)
        from app.reports.generator import REPORTS_DIR

        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        from datetime import datetime

        ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        basename = f"{body.report_type.value}_{ts}"
        v2_filepath = REPORTS_DIR / f"{basename}.json"
        import json as _json

        v2_filepath.write_text(_json.dumps(payload, indent=2, default=str), encoding="utf-8")
        job.output_path = str(v2_filepath)
        job.status = ReportJobStatus.COMPLETED
        job.completed_at = datetime.now(UTC)
    elif body.format in ("csv", "json"):
        generator = ReportGenerator(db)
        filepath, fmt = await generator.generate(
            company_id=user.company_id,
            report_type=body.report_type,
            parameters=body.parameters,
            output_format=body.format,
            actor_id=user.id,
        )
        job.output_path = filepath
        job.status = ReportJobStatus.COMPLETED
        from datetime import datetime

        job.completed_at = datetime.now(UTC)
    else:
        # PDF: dispatch the Celery task (runs inline in eager mode, queued otherwise).
        from app.tasks.reports import generate_report_job

        generate_report_job.delay(str(job.id))

    await db.commit()

    return ReportJobResponse(
        id=job.id,
        report_type=job.report_type.value,
        status=job.status.value,
        output_path=job.output_path,
        created_at=job.created_at,
    )


@router.get("", response_model=list[ReportJobResponse])
async def list_reports(
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[ReportJobResponse]:
    """List report jobs for the user's company."""
    effective_company_id = user.company_id or uuid.UUID(int=0)
    query = select(ReportJob).where(ReportJob.company_id == effective_company_id)

    # Employees only see their own jobs
    if user.role == UserRole.EMPLOYEE:
        query = query.where(ReportJob.requested_by == user.id)

    query = query.order_by(ReportJob.created_at.desc()).limit(50)
    result = await db.execute(query)
    jobs = result.scalars().all()

    return [
        ReportJobResponse(
            id=j.id,
            report_type=j.report_type.value,
            status=j.status.value,
            output_path=j.output_path,
            created_at=j.created_at,
        )
        for j in jobs
    ]


@router.get("/{job_id}/download")
async def download_report(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> FileResponse:
    """Download a completed report (scope-checked, AC1 audited at generation)."""
    effective_company_id = user.company_id or uuid.UUID(int=0)
    job = (
        await db.execute(
            select(ReportJob).where(
                ReportJob.id == job_id,
                ReportJob.company_id == effective_company_id,
            )
        )
    ).scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Report not found")

    # Employees can only download their own
    if user.role == UserRole.EMPLOYEE and job.requested_by != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    if not job.output_path or job.status != ReportJobStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Report not ready")

    filepath = Path(job.output_path)
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Report file missing")

    return FileResponse(str(filepath), filename=filepath.name)
