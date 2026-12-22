"""Personal Cybersecurity Twin models (direction update N4 — Part 4.2).

Append-only evidence + snapshots. The ONLY way anything writes to the Twin is
through EvidenceService (Part 1.2a): no module computes or edits a score itself.

- twin_evidence: one row per observed fact (knowledge / behaviour / practice /
  verified_technical). Never updated or deleted (retention job aside).
- twin_snapshots: a point-in-time computed profile (overall index + per-dimension
  score/confidence/trend/evidence_count). Never updated or deleted.

Scopes: PERSONAL (owner_user_id, company_id NULL). Evidence carries `origin`
("personal" or "org:<company_id>"); org views are computed ONLY from org-origin
evidence for members of that org.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin

PERSONAL_ORIGIN = "personal"


def org_origin(company_id: uuid.UUID) -> str:
    """Canonical origin string for organisation-context evidence/snapshots."""
    return f"org:{company_id}"


def parse_origin(origin: str | None) -> tuple[str, uuid.UUID | None]:
    """Parse and validate ``personal`` or ``org:<company_id>``.

    Raises ValueError for legacy/ambiguous values such as a bare ``org``.
    """
    if not isinstance(origin, str):
        raise ValueError("Invalid origin: expected 'personal' or 'org:<company_id>'")
    value = origin.strip()
    if value == PERSONAL_ORIGIN:
        return ("personal", None)
    if value.startswith("org:"):
        raw = value[4:].strip()
        try:
            company_id = uuid.UUID(raw)
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError(
                "Invalid origin: expected 'personal' or 'org:<company_id>'"
            ) from exc
        return ("org", company_id)
    raise ValueError("Invalid origin: expected 'personal' or 'org:<company_id>'")


def normalize_origin(origin: str | None) -> str:
    """Return the canonical origin string, rejecting invalid values."""
    kind, company_id = parse_origin(origin)
    if kind == "org" and company_id is not None:
        return org_origin(company_id)
    return PERSONAL_ORIGIN


def origin_company_id(origin: str) -> uuid.UUID | None:
    """The company id for an org origin, else None."""
    kind, company_id = parse_origin(origin)
    return company_id if kind == "org" else None


# The 13 Twin dimensions (Part 4.1), in order.
TWIN_DIMENSIONS: list[str] = [
    "phishing_recognition",
    "social_engineering_awareness",
    "password_security",
    "authentication_mfa",
    "email_security",
    "mobile_security",
    "browser_web_safety",
    "privacy_social_media",
    "financial_fraud_awareness",
    "cloud_account_security",
    "ai_deepfake_threat_awareness",
    "incident_response_preparedness",
    "backup_recovery",
]


class EvidenceKind(str, enum.Enum):
    """What the evidence represents (Part 4.2). Never merged blindly."""

    KNOWLEDGE = "knowledge"  # what the user knows
    BEHAVIOUR = "behaviour"  # what the user actually did when not told it was practice
    PRACTICE = "practice"  # whether the user can apply what they learned
    VERIFIED_TECHNICAL = "verified_technical"  # deterministic technical findings (not user)


class EvidenceSource(str, enum.Enum):
    """Where the evidence came from (Part 4.2 source_type)."""

    ASSESSMENT_ANSWER = "assessment_answer"
    KNOWLEDGE_CHECK = "knowledge_check"
    SCENARIO_DECISION = "scenario_decision"
    SIMULATION_EVENT = "simulation_event"
    LESSON_COMPLETE = "lesson_complete"
    TOOL_USE = "tool_use"
    INCIDENT_DRILL = "incident_drill"
    RESILIENCE_CASE = "resilience_case"
    LEGACY_RISK_EVENT = "legacy_risk_event"


class TwinEvidence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One observed fact about a user's cyber resilience. Append-only."""

    __tablename__ = "twin_evidence"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    origin: Mapped[str] = mapped_column(String(64), nullable=False)  # "personal" | "org:<id>"
    dimension: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    kind: Mapped[EvidenceKind] = mapped_column(
        Enum(EvidenceKind, name="twin_evidence_kind"), nullable=False
    )
    source_type: Mapped[EvidenceSource] = mapped_column(
        Enum(EvidenceSource, name="twin_evidence_source"), nullable=False
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    value: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0-100
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)  # > 0
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)  # short text shown to the user
    calc_meta: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (
        Index("ix_twin_evidence_owner_dim", "owner_user_id", "dimension"),
        Index("ix_twin_evidence_owner_kind", "owner_user_id", "kind"),
    )


class TwinSnapshot(Base, UUIDPrimaryKeyMixin):
    """A point-in-time computed Twin profile. Append-only."""

    __tablename__ = "twin_snapshots"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # "personal" or "org:<company_id>" — snapshots are computed per origin so
    # org-context data never leaks into the personal Twin (and vice versa).
    origin: Mapped[str] = mapped_column(
        String(64), nullable=False, default=PERSONAL_ORIGIN, server_default=PERSONAL_ORIGIN
    )
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calc_version: Mapped[str] = mapped_column(String(32), nullable=False, default="twin-v1")
    overall_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0-100
    per_dimension_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # per_dimension: {dim: {score, confidence, trend, evidence_count, kinds_observed,
    #                   kinds_missing, top_evidence}}
    assessed_dimensions: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_twin_snapshots_owner_taken", "owner_user_id", "taken_at"),)
