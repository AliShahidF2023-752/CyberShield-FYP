"""Learning Center models (direction update N2 — Part 5.1).

Additive to the existing training models (training_modules / training_questions are
kept and mapped via ``legacy_training_map`` so old assignments, attempts and public
token links keep working).

Scope: learning content is PLATFORM-scoped (shared catalogue). Enrollments and
progress are PERSONAL-scoped (owner_user_id). Org assignment of paths reuses the
existing training_assignments table (ORG-scoped) via legacy_training_map.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ContentStatus(str, enum.Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ContentSource(str, enum.Enum):
    AUTHORED = "authored"
    AI_DRAFTED_REVIEWED = "ai_drafted_reviewed"


class Audience(str, enum.Enum):
    INDIVIDUAL = "individual"
    ORGANISATION = "organisation"
    BOTH = "both"


class BlockKind(str, enum.Enum):
    TEXT = "text"
    IMAGE = "image"
    INTERACTIVE_EXAMPLE = "interactive_example"
    VIDEO_LINK = "video_link"
    CALLOUT = "callout"


class LearningEnrollmentStatus(str, enum.Enum):
    ENROLLED = "enrolled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class LearningCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """The 9 seeded learning categories (PLATFORM scope)."""

    __tablename__ = "learning_categories"

    code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)  # A..I
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Course(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A course groups lessons (PLATFORM scope). Migrated from training_modules."""

    __tablename__ = "courses"

    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_categories.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)  # 1-5
    subject_tags_json: Mapped[list] = mapped_column(JSONB, default=list)
    twin_dimensions_json: Mapped[list] = mapped_column(JSONB, default=list)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=15)
    audience: Mapped[Audience] = mapped_column(
        Enum(Audience, name="content_audience"), default=Audience.BOTH
    )
    language: Mapped[str] = mapped_column(String(8), default="en")
    status: Mapped[ContentStatus] = mapped_column(
        Enum(ContentStatus, name="course_status"), default=ContentStatus.DRAFT
    )
    source: Mapped[ContentSource] = mapped_column(
        Enum(ContentSource, name="content_source"), default=ContentSource.AUTHORED
    )
    author: Mapped[str | None] = mapped_column(String(120))
    reviewer: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Lesson(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A lesson within a course (PLATFORM scope)."""

    __tablename__ = "lessons"

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)
    subject_tags_json: Mapped[list] = mapped_column(JSONB, default=list)
    twin_dimensions_json: Mapped[list] = mapped_column(JSONB, default=list)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=8)
    audience: Mapped[Audience] = mapped_column(
        Enum(Audience, name="content_audience"), default=Audience.BOTH
    )
    language: Mapped[str] = mapped_column(String(8), default="en")
    status: Mapped[ContentStatus] = mapped_column(
        Enum(ContentStatus, name="lesson_status"), default=ContentStatus.DRAFT
    )
    source: Mapped[ContentSource] = mapped_column(
        Enum(ContentSource, name="content_source"), default=ContentSource.AUTHORED
    )
    author: Mapped[str | None] = mapped_column(String(120))
    reviewer: Mapped[str | None] = mapped_column(String(120))
    # The version a learner started is frozen (content_versions); current is head.
    version: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LessonBlock(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Ordered content blocks within a lesson (PLATFORM scope)."""

    __tablename__ = "lesson_blocks"

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False, index=True
    )
    kind: Mapped[BlockKind] = mapped_column(
        Enum(BlockKind, name="lesson_block_kind"), nullable=False
    )
    body_json: Mapped[dict] = mapped_column(JSONB, nullable=False)  # kind-specific payload
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)


class KnowledgeCheck(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A knowledge check (3-5 questions) attached to a lesson (PLATFORM scope)."""

    __tablename__ = "knowledge_checks"

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="Knowledge check")
    pass_mark: Mapped[int] = mapped_column(SmallInteger, default=70)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class KnowledgeCheckQuestion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A single question in a knowledge check (PLATFORM scope)."""

    __tablename__ = "knowledge_check_questions"

    check_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_checks.id"), nullable=False, index=True
    )
    stem: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    correct_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)


class LearningPath(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An ordered learning path (PLATFORM scope)."""

    __tablename__ = "learning_paths"

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    audience: Mapped[Audience] = mapped_column(
        Enum(Audience, name="content_audience"), default=Audience.BOTH
    )
    status: Mapped[ContentStatus] = mapped_column(
        Enum(ContentStatus, name="path_status"), default=ContentStatus.DRAFT
    )
    source: Mapped[ContentSource] = mapped_column(
        Enum(ContentSource, name="content_source"), default=ContentSource.AUTHORED
    )
    author: Mapped[str | None] = mapped_column(String(120))
    reviewer: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LearningPathItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An ordered item in a learning path (PLATFORM scope)."""

    __tablename__ = "learning_path_items"
    __table_args__ = (UniqueConstraint("path_id", "sort_order", name="uq_path_sort"),)

    path_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_paths.id"), nullable=False, index=True
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), index=True
    )
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), index=True
    )
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class Enrollment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A user's enrolment in a course or path (PERSONAL scope: owner_user_id)."""

    __tablename__ = "enrollments"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), index=True
    )
    path_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_paths.id"), index=True
    )
    status: Mapped[LearningEnrollmentStatus] = mapped_column(
        Enum(LearningEnrollmentStatus, name="learning_enrollment_status"),
        default=LearningEnrollmentStatus.ENROLLED,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LessonProgress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-lesson progress for a user (PERSONAL scope)."""

    __tablename__ = "lesson_progress"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "lesson_id", name="uq_user_lesson_progress"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False, index=True
    )
    # The content version the learner started (frozen for the duration).
    started_version: Mapped[int] = mapped_column(Integer, default=1)
    last_block_sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Server-side completion gate: the lesson's knowledge check must have been
    # passed (when the lesson defines one) before completion is accepted.
    knowledge_check_passed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    knowledge_check_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    knowledge_check_passed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CourseProgress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Aggregate per-course progress for a user (PERSONAL scope)."""

    __tablename__ = "course_progress"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "course_id", name="uq_user_course_progress"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_accounts.id"), nullable=False, index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), nullable=False, index=True
    )
    lessons_completed: Mapped[int] = mapped_column(SmallInteger, default=0)
    lessons_total: Mapped[int] = mapped_column(SmallInteger, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable published version of a lesson/course (PLATFORM scope)."""

    __tablename__ = "content_versions"

    content_type: Mapped[str] = mapped_column(String(20), nullable=False)  # lesson | course
    content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_by: Mapped[str | None] = mapped_column(String(120))


class LegacyTrainingMap(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Maps old training_modules/training_questions to new courses/lessons/question_bank
    so old assignments, attempts and public token links keep working (Part 5.1 migration)."""

    __tablename__ = "legacy_training_map"

    legacy_type: Mapped[str] = mapped_column(String(20), nullable=False)  # module | question
    legacy_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    new_type: Mapped[str] = mapped_column(String(20), nullable=False)  # course|lesson|qbank
    new_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
