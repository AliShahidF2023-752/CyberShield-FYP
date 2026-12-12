"""Evaluation / Study Mode models (N14 — direction update Part 7, N14).

Research question: can an adaptive, AI-assisted platform improve recognition,
avoidance and response compared with conventional static awareness training?

These are PLATFORM-scope research records (the study itself is platform-level).
Participant records are PSEUDONYMOUS — they carry a participant code, never a
direct identifier, so exports contain no PII (N-10). AssessmentAttempt already
carries a study_code link (N3).

Append-only where the data is a measurement; study/participant records are
mutable only through the service (status changes).
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class StudyArm(str, enum.Enum):
    """Randomised assignment arms (N14)."""

    CONTROL = "control"  # static fixed-order lessons, no adaptivity/Twin/recs
    TREATMENT = "treatment"  # full adaptive workflow


class StudyStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ConsentStatus(str, enum.Enum):
    NOT_CONSENTED = "not_consented"
    CONSENTED = "consented"
    WITHDRAWN = "withdrawn"


class StudyProtocol(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A study protocol record (PLATFORM scope)."""

    __tablename__ = "study_protocols"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    research_question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[StudyStatus] = mapped_column(
        Enum(StudyStatus, name="study_status"), default=StudyStatus.DRAFT
    )
    # The random seed used for blocked assignment (stored for reproducibility).
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    # Configurable delayed-retention gap in days.
    retention_days: Mapped[int] = mapped_column(Integer, default=14)
    # Instrument configuration: which forms, which assessments, survey enabled.
    instruments_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    # is_synthetic marks the clearly-labelled demo study (UI only, excluded from
    # any results file — spec N14).
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    ethics_notes: Mapped[str | None] = mapped_column(Text)


class StudyParticipant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A pseudonymous participant (PLATFORM scope). No direct identifiers."""

    __tablename__ = "study_participants"

    protocol_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_protocols.id"), nullable=False, index=True
    )
    # Pseudonymous participant code (e.g. "STUDY-0001"). Never a real identifier.
    participant_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    # Optional link to a real account (for the app UI), but exports use only the
    # code. Nullable.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=True, index=True
    )
    arm: Mapped[StudyArm] = mapped_column(
        Enum(StudyArm, name="study_arm"), nullable=False
    )
    consent_status: Mapped[ConsentStatus] = mapped_column(
        Enum(ConsentStatus, name="study_consent_status"),
        default=ConsentStatus.NOT_CONSENTED,
    )
    consent_policy_version: Mapped[str | None] = mapped_column(String(120))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Blocked assignment metadata: block number + position within block.
    block_number: Mapped[int | None] = mapped_column(Integer)
    # Retention test scheduling.
    retention_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyMeasurement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One measurement for a participant (PLATFORM scope, research data).

    Stores the measure name + value (append-only per measurement id). Measure
    names: knowledge_improvement, phishing_recognition_accuracy,
    social_engineering_recognition_accuracy, safe_decision_rate,
    incident_response_knowledge, completion, retention, satisfaction,
    ai_explanation_usefulness.
    """

    __tablename__ = "study_measurements"

    participant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_participants.id"), nullable=False, index=True
    )
    measure: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    value: Mapped[float] = mapped_column(nullable=False)
    # Which instrument produced it (pre_test, post_test, retention, survey, ...).
    instrument: Mapped[str | None] = mapped_column(String(60))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
