"""Training models — modules, questions, assignments, attempts."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ModuleTopic(str, enum.Enum):
    PHISHING_LINK_RECOGNITION = "phishing_link_recognition"
    CREDENTIAL_HYGIENE = "credential_hygiene"
    ATTACHMENT_SAFETY = "attachment_safety"
    WARNING_COMPLIANCE = "warning_compliance"
    REPORTING_CULTURE = "reporting_culture"
    SAFE_BROWSING_BASICS = "safe_browsing_basics"
    URGENCY_RESISTANCE = "urgency_resistance"
    AUTHORITY_RESISTANCE = "authority_resistance"
    QR_CODE_SAFETY = "qr_code_safety"
    SOCIAL_ENGINEERING = "social_engineering"
    PASSWORD_MANAGEMENT = "password_management"  # nosec B105
    INCIDENT_REPORTING = "incident_reporting"


class QuestionType(str, enum.Enum):
    MULTIPLE_CHOICE = "multiple_choice"
    TRUE_FALSE = "true_false"


class AssignmentStatus(str, enum.Enum):
    QUEUED = "queued"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


class TrainingModule(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Micro-learning modules (12 required)."""

    __tablename__ = "training_modules"

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    topic: Mapped[ModuleTopic] = mapped_column(
        Enum(ModuleTopic, name="module_topic"), nullable=False
    )
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)  # 1-5
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=10)
    learning_objectives_json: Mapped[list] = mapped_column(JSONB, default=list)
    content_md: Mapped[str] = mapped_column(Text, nullable=False)
    interactive_scenario_json: Mapped[dict | None] = mapped_column(JSONB)
    passing_score: Mapped[int] = mapped_column(SmallInteger, default=80)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    llm_generated: Mapped[bool] = mapped_column(Boolean, default=False)


class TrainingQuestion(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Quiz questions per module."""

    __tablename__ = "training_questions"

    module_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    question_type: Mapped[QuestionType] = mapped_column(
        Enum(QuestionType, name="question_type"), nullable=False
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    correct_answer_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)


class TrainingAssignment(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Training assigned to an employee (auto or manual)."""

    __tablename__ = "training_assignments"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    module_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    trigger_reason: Mapped[str | None] = mapped_column(Text)
    trigger_dimension: Mapped[str | None] = mapped_column(String(120))
    priority: Mapped[int] = mapped_column(SmallInteger, default=3)
    status: Mapped[AssignmentStatus] = mapped_column(
        Enum(AssignmentStatus, name="assignment_status"), default=AssignmentStatus.ASSIGNED
    )
    assignment_token_hash: Mapped[str | None] = mapped_column(String(255), unique=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    best_score: Mapped[int | None] = mapped_column(SmallInteger)


class TrainingAttempt(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only quiz attempts. No update/delete."""

    __tablename__ = "training_attempts"

    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answers_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
