"""Assessment models (direction update N3 — Part 5.2).

PLATFORM-scoped: question_bank, assessment_definitions.
PERSONAL-scoped (owner_user_id): assessment_attempts, attempt_answers,
assessment_results — append-only where noted.

The question bank carries parallel forms (A/B/none) for study mode (N14) and
item statistics (times_used / times_correct) updated after each attempt.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class QuestionForm(str, enum.Enum):
    A = "A"
    B = "B"
    NONE = "none"


class QuestionStatus(str, enum.Enum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    ARCHIVED = "archived"


class QuestionSource(str, enum.Enum):
    AUTHORED = "authored"
    AI_DRAFTED_REVIEWED = "ai_drafted_reviewed"


class AssessmentType(str, enum.Enum):
    BASELINE = "baseline"
    TOPIC = "topic"
    POST_TRAINING = "post_training"
    PERIODIC = "periodic"
    CERTIFICATION = "certification"
    STUDY_PRE = "study_pre"
    STUDY_POST = "study_post"
    STUDY_DELAYED = "study_delayed"


class QuestionType(str, enum.Enum):
    SINGLE = "single"
    MULTI = "multi"
    SCENARIO_CHOICE = "scenario_choice"
    TRUE_FALSE = "true_false"


class QuestionBank(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A single question in the shared bank (PLATFORM scope)."""

    __tablename__ = "question_bank"

    stem: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[QuestionType] = mapped_column(
        Enum(QuestionType, name="qb_question_type"), nullable=False
    )
    options_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    correct_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    twin_dimension: Mapped[str | None] = mapped_column(String(60), index=True)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)  # 1-5
    form: Mapped[QuestionForm] = mapped_column(
        Enum(QuestionForm, name="qb_form"), default=QuestionForm.NONE
    )
    status: Mapped[QuestionStatus] = mapped_column(
        Enum(QuestionStatus, name="qb_status"), default=QuestionStatus.DRAFT
    )
    source: Mapped[QuestionSource] = mapped_column(
        Enum(QuestionSource, name="qb_source"), default=QuestionSource.AUTHORED
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    times_correct: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AssessmentDefinition(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A named assessment (baseline, topic exam, …) (PLATFORM scope)."""

    __tablename__ = "assessment_definitions"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    type: Mapped[AssessmentType] = mapped_column(
        Enum(AssessmentType, name="assessment_type"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Selection rules: e.g. {"per_dimension": 2, "count": 26} or {"category": "B", "count": 10}
    question_selection_rules_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    time_limit_minutes: Mapped[int | None] = mapped_column(Integer)
    pass_mark: Mapped[int] = mapped_column(SmallInteger, default=70)
    # Twin dimensions this assessment informs.
    twin_dimensions_json: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[QuestionStatus] = mapped_column(
        Enum(QuestionStatus, name="assessment_status"), default=QuestionStatus.DRAFT
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AssessmentAttempt(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One attempt at an assessment (PERSONAL scope, append-only)."""

    __tablename__ = "assessment_attempts"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_definitions.id"), nullable=False, index=True
    )
    # The frozen question set for this attempt (ids in order).
    question_ids_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    form: Mapped[QuestionForm] = mapped_column(
        Enum(QuestionForm, name="attempt_form"), default=QuestionForm.NONE
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Study-mode participant code (N14); null outside study mode.
    study_code: Mapped[str | None] = mapped_column(String(40), index=True)


class AttemptAnswer(Base, UUIDPrimaryKeyMixin):
    """One answer within an attempt (PERSONAL scope, append-only)."""

    __tablename__ = "attempt_answers"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_attempts.id"), nullable=False, index=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("question_bank.id"), nullable=False, index=True
    )
    answer_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AssessmentResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Server-scored result of an attempt (PERSONAL scope)."""

    __tablename__ = "assessment_results"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_attempts.id"), nullable=False, index=True
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_definitions.id"), nullable=False, index=True
    )
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0-100
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    correct_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    total_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Per-dimension breakdown {dimension: {correct, total}}.
    per_dimension_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_best: Mapped[bool] = mapped_column(Boolean, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReassessmentSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """When a user is due for a periodic reassessment (PERSONAL scope)."""

    __tablename__ = "reassessment_schedules"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_definitions.id"), nullable=False, index=True
    )
    interval_days: Mapped[int] = mapped_column(SmallInteger, default=90)
    last_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
