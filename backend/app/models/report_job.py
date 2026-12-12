"""Report job model — background PDF/CSV report jobs."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ReportType(str, enum.Enum):
    CAMPAIGN_RESULTS = "campaign_results"
    EMPLOYEE_RISK = "employee_risk"
    TEAM = "team"
    DEPARTMENT = "department"
    ORGANISATION = "organisation"
    CSR_DIGITAL_SAFETY = "csr_digital_safety"
    ESTIMATED_COST_SAVING = "estimated_cost_saving"
    EXECUTIVE_SUMMARY = "executive_summary"
    # N13 — Reporting V2 (alongside the existing 8)
    INDIVIDUAL_V2 = "individual_v2"
    ORGANISATION_V2 = "organisation_v2"


class ReportJobStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ReportJob(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Background PDF/CSV report jobs."""

    __tablename__ = "report_jobs"

    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    report_type: Mapped[ReportType] = mapped_column(
        Enum(ReportType, name="report_type"), nullable=False
    )
    parameters_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[ReportJobStatus] = mapped_column(
        Enum(ReportJobStatus, name="report_job_status"), default=ReportJobStatus.PENDING
    )
    output_path: Mapped[str | None] = mapped_column(String(255))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
