"""Gamification + Certificates models (direction update N10 — Parts 5.4, 5.5).

Gamification (5.4):
- point_ledger: APPEND-ONLY points. Rewards demonstrated learning and improvement
  (N-7: no points for speed/volume). Daily cap + diminishing returns enforced in
  the service.
- badges / user_badges: >= 12 seeded badges (first baseline, 7-day streak, category
  mastery, first resilience journey, incident drill, ...).
- streaks: days with >= 1 meaningful learning action, one "freeze" per week.
- levels: derived from lifetime points with thresholds in data.
- challenges / challenge_progress.
- org_leaderboard_settings: per-org opt-in (OFF by default, N-7); individuals can
  hide themselves; hidden when fewer than k participants.

Certificates (5.5):
- certificates: id, user_id, type (course|path|competency), reference_id,
  criteria_json, issued_at, verification_code (random 128-bit URL-safe),
  content_hash, revoked_at, revoked_reason. Public verification at /verify/{code}.

Personal scope: points/badges/streaks/certificates belong to the user (owner_user_id,
company_id NULL) and are invisible to orgs unless explicitly shared (N-1). Leaderboards
are the ONE org-facing aggregation and are opt-in + k-suppressed.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CertificateType(str, enum.Enum):
    COURSE = "course"
    PATH = "path"
    COMPETENCY = "competency"


class PointReason(str, enum.Enum):
    """Why points were awarded (N-7: mastery/improvement only, never speed)."""

    LESSON_FIRST_PASS = "lesson_first_pass"
    ASSESSMENT_IMPROVEMENT = "assessment_improvement"
    SCENARIO_CORRECT_HARDER = "scenario_correct_harder"
    REPORTED_SUSPICIOUS_ITEM = "reported_suspicious_item"
    JOURNEY_COMPLETED = "journey_completed"
    INCIDENT_DRILL = "incident_drill"
    TOOLBOX_CHECKLIST = "toolbox_checklist"


# ---------------------------------------------------------------------------
# Gamification (5.4)
# ---------------------------------------------------------------------------


class PointLedger(Base, UUIDPrimaryKeyMixin):
    """One points event. APPEND-ONLY. PERSONAL scope."""

    __tablename__ = "point_ledger"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[PointReason] = mapped_column(
        Enum(PointReason, name="point_reason"), nullable=False
    )
    # Reference to the source object (lesson/attempt/scenario/case id) as text.
    source_ref: Mapped[str | None] = mapped_column(String(120))
    # Idempotency key so the same achievement is not awarded twice.
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Badge(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A badge definition. PLATFORM-scoped content."""

    __tablename__ = "badges"

    key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Icon hint + colour for the UI.
    icon: Mapped[str | None] = mapped_column(String(40))
    color: Mapped[str | None] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class UserBadge(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A badge earned by a user. PERSONAL scope."""

    __tablename__ = "user_badges"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "badge_key", name="uq_user_badge"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    badge_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Streak(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A user's learning streak. PERSONAL scope.

    current_length counts consecutive days with >= 1 meaningful learning action.
    freeze_available: one freeze per week (a missed day can be frozen).
    """

    __tablename__ = "streaks"
    __table_args__ = (
        UniqueConstraint("owner_user_id", name="uq_streak_owner"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    current_length: Mapped[int] = mapped_column(Integer, default=0)
    longest_length: Mapped[int] = mapped_column(Integer, default=0)
    last_activity_date: Mapped[date | None] = mapped_column(Date)
    freezes_used_this_week: Mapped[int] = mapped_column(Integer, default=0)
    week_start: Mapped[date | None] = mapped_column(Date)


class Level(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A level definition (thresholds in data). PLATFORM-scoped content."""

    __tablename__ = "levels"

    level_number: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Lifetime points required to reach this level.
    threshold_points: Mapped[int] = mapped_column(Integer, nullable=False)


class Challenge(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A challenge definition. PLATFORM-scoped content."""

    __tablename__ = "challenges"

    key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # What must be done (e.g. {"type": "complete_lessons", "count": 5}).
    criteria_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reward_points: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ChallengeProgress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-user challenge progress. PERSONAL scope."""

    __tablename__ = "challenge_progress"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "challenge_key", name="uq_challenge_progress"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    challenge_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    progress_count: Mapped[int] = mapped_column(Integer, default=0)
    target_count: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrgLeaderboardSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-org leaderboard settings. Leaderboards are OFF by default (N-7)."""

    __tablename__ = "org_leaderboard_settings"
    __table_args__ = (
        UniqueConstraint("company_id", name="uq_leaderboard_company"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Minimum participants before a leaderboard is shown (k-anonymity).
    k_threshold: Mapped[int] = mapped_column(Integer, default=5)
    # Show only first names / aliases.
    show_aliases_only: Mapped[bool] = mapped_column(Boolean, default=True)


class UserLeaderboardOptOut(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An individual hiding themselves from leaderboards (N-7)."""

    __tablename__ = "user_leaderboard_optouts"
    __table_args__ = (
        UniqueConstraint("owner_user_id", name="uq_leaderboard_optout_owner"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    opted_out: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------------------------------------------------------------------------
# Certificates (5.5)
# ---------------------------------------------------------------------------


class Certificate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An issued certificate. PERSONAL scope. Public verification by code."""

    __tablename__ = "certificates"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, name="certificate_type"), nullable=False
    )
    # Reference to the course/path/competency that earned it.
    reference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reference_title: Mapped[str | None] = mapped_column(String(200))
    # The criteria that were met (stored for the certificate text + tests).
    criteria_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Random 128-bit URL-safe verification code.
    verification_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    # Hash of the certificate content (for integrity).
    content_hash: Mapped[str | None] = mapped_column(String(128))
    # Holder consent to show their name on the public verification page.
    allow_public_name: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(String(300))
