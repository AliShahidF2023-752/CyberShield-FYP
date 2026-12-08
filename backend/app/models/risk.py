"""Risk models — profiles, dimensions, and score history."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class RiskTier(str, enum.Enum):
    CRITICAL = "critical"
    HIGH_RISK = "high_risk"
    AT_RISK = "at_risk"
    DEVELOPING = "developing"
    AWARE = "aware"


class ConfidenceLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskDimension(str, enum.Enum):
    LINK_VERIFICATION = "link_verification"
    CREDENTIAL_HYGIENE = "credential_hygiene"
    ATTACHMENT_SAFETY = "attachment_safety"
    URGENCY_RESISTANCE = "urgency_resistance"
    AUTHORITY_RESISTANCE = "authority_resistance"
    WARNING_COMPLIANCE = "warning_compliance"
    THREAT_REPORTING = "threat_reporting"
    SAFE_BROWSING = "safe_browsing"
    TRAINING_ENGAGEMENT = "training_engagement"


class RiskProfile(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Current score, tier, confidence and flag per employee (1:1)."""

    __tablename__ = "risk_profiles"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, index=True
    )
    overall_score: Mapped[int] = mapped_column(SmallInteger, default=85)  # 0-100
    tier: Mapped[RiskTier] = mapped_column(
        Enum(RiskTier, name="risk_tier"), default=RiskTier.DEVELOPING
    )
    confidence: Mapped[ConfidenceLevel] = mapped_column(
        Enum(ConfidenceLevel, name="confidence_level"), default=ConfidenceLevel.LOW
    )
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    flag_reason: Mapped[str | None] = mapped_column(Text)
    campaigns_participated: Mapped[int] = mapped_column(default=0)
    risky_clicks: Mapped[int] = mapped_column(default=0)
    credential_submissions: Mapped[int] = mapped_column(default=0)
    attachments_opened: Mapped[int] = mapped_column(default=0)
    warnings_ignored: Mapped[int] = mapped_column(default=0)
    threats_reported: Mapped[int] = mapped_column(default=0)
    safe_decisions: Mapped[int] = mapped_column(default=0)
    training_completed: Mapped[int] = mapped_column(default=0)
    quiz_average: Mapped[int | None] = mapped_column(SmallInteger)
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_calculated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manual_override_score: Mapped[int | None] = mapped_column(SmallInteger)
    manual_override_reason: Mapped[str | None] = mapped_column(Text)


class RiskDimensionScore(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Score per risk dimension (9 per employee)."""

    __tablename__ = "risk_dimension_scores"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    dimension: Mapped[RiskDimension] = mapped_column(
        Enum(RiskDimension, name="risk_dimension"), nullable=False
    )
    score: Mapped[int] = mapped_column(SmallInteger, default=85)  # 0-100
    confidence: Mapped[ConfidenceLevel] = mapped_column(
        Enum(ConfidenceLevel, name="dimension_confidence"), default=ConfidenceLevel.LOW
    )
    evidence_count: Mapped[int] = mapped_column(default=0)
    last_evidence_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    explanation_json: Mapped[dict | None] = mapped_column(JSONB)


class RiskScoreHistory(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only score history for trends and explanation. No update/delete."""

    __tablename__ = "risk_score_history"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    overall_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    tier: Mapped[RiskTier] = mapped_column(Enum(RiskTier, name="history_risk_tier"), nullable=False)
    dimension_scores_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    calculation_version: Mapped[str] = mapped_column(String(120), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
