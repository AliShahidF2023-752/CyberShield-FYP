"""URL scan model."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.risk import ConfidenceLevel


class ScanStatus(str, enum.Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class URLVerdict(str, enum.Enum):
    SAFE = "safe"
    LOW_RISK = "low_risk"
    SUSPICIOUS = "suspicious"
    HIGH_RISK = "high_risk"
    MALICIOUS = "malicious"
    UNKNOWN = "unknown"


class SubmittedByType(str, enum.Enum):
    USER_ACCOUNT = "user_account"
    EMPLOYEE = "employee"
    SYSTEM = "system"


class URLScan(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """URL analysis results and history."""

    __tablename__ = "url_scans"

    submitted_by_type: Mapped[SubmittedByType] = mapped_column(
        Enum(SubmittedByType, name="submitted_by_type"), nullable=False
    )
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    original_url_encrypted: Mapped[str] = mapped_column(Text, nullable=False)  # AES-256-GCM
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_domain: Mapped[str | None] = mapped_column(String(120))
    url_hash: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[ScanStatus] = mapped_column(
        Enum(ScanStatus, name="scan_status"), default=ScanStatus.PENDING
    )
    verdict: Mapped[URLVerdict] = mapped_column(
        Enum(URLVerdict, name="url_verdict"), default=URLVerdict.UNKNOWN
    )
    risk_score: Mapped[int] = mapped_column(SmallInteger, default=0)  # 0-100
    confidence: Mapped[ConfidenceLevel] = mapped_column(
        Enum(ConfidenceLevel, name="scan_confidence"), default=ConfidenceLevel.LOW
    )
    summary: Mapped[str | None] = mapped_column(Text)
    findings_json: Mapped[list] = mapped_column(JSONB, default=list)
    recommendations_json: Mapped[list] = mapped_column(JSONB, default=list)
    scanner_version: Mapped[str] = mapped_column(String(120), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
