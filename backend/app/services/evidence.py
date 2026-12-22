"""EvidenceService — the ONLY way anything writes to the Twin (Part 1.2a).

No module computes or edits a score itself; they all call EvidenceService to
record evidence. This service also owns the source-type weight/value defaults
(Part 4.4 "Weights by source") and the kind mapping (Part 4.2 "Mapping rules").

A contract test greps/imports for direct TwinEvidence writes outside this module
to enforce the single-write-path rule.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.twin import (
    PERSONAL_ORIGIN,
    EvidenceKind,
    EvidenceSource,
    TwinEvidence,
    normalize_origin,
    org_origin,
)

# Source-type -> evidence kind (Part 4.2 mapping rules).
SOURCE_TO_KIND: dict[EvidenceSource, EvidenceKind] = {
    EvidenceSource.ASSESSMENT_ANSWER: EvidenceKind.KNOWLEDGE,
    EvidenceSource.KNOWLEDGE_CHECK: EvidenceKind.KNOWLEDGE,
    EvidenceSource.LESSON_COMPLETE: EvidenceKind.KNOWLEDGE,
    EvidenceSource.SIMULATION_EVENT: EvidenceKind.BEHAVIOUR,
    EvidenceSource.LEGACY_RISK_EVENT: EvidenceKind.BEHAVIOUR,
    # resilience_case user actions -> behaviour (handled at call site via override)
    EvidenceSource.RESILIENCE_CASE: EvidenceKind.BEHAVIOUR,
    EvidenceSource.SCENARIO_DECISION: EvidenceKind.PRACTICE,
    EvidenceSource.INCIDENT_DRILL: EvidenceKind.PRACTICE,
    EvidenceSource.TOOL_USE: EvidenceKind.PRACTICE,
}

# Source-type -> (default weight, default value) when not supplied (Part 4.4).
SOURCE_DEFAULTS: dict[EvidenceSource, tuple[float, int]] = {
    EvidenceSource.ASSESSMENT_ANSWER: (1.0, 50),  # x difficulty factor applied by caller
    EvidenceSource.KNOWLEDGE_CHECK: (0.5, 50),
    EvidenceSource.LESSON_COMPLETE: (0.3, 70),
    EvidenceSource.SCENARIO_DECISION: (1.0, 50),
    EvidenceSource.SIMULATION_EVENT: (1.0, 50),
    EvidenceSource.TOOL_USE: (0.2, 60),
    EvidenceSource.INCIDENT_DRILL: (1.0, 50),
    EvidenceSource.RESILIENCE_CASE: (1.0, 50),
    EvidenceSource.LEGACY_RISK_EVENT: (1.0, 50),
}


class EvidenceService:
    """Single write path to twin_evidence."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        owner_user_id: uuid.UUID,
        dimension: str,
        source_type: EvidenceSource,
        value: int,
        *,
        origin: str = "personal",
        weight: float | None = None,
        source_id: uuid.UUID | None = None,
        explanation: str | None = None,
        occurred_at: datetime | None = None,
        calc_meta: dict | None = None,
        kind: EvidenceKind | None = None,
    ) -> TwinEvidence:
        """Append one evidence row. `value` is clamped to 0-100.

        ``origin`` must be ``personal`` or ``org:<company_id>``; it is stored in
        canonical form. Any other value (including the legacy bare ``org``) is
        rejected so org evidence can never leak into a personal Twin view.
        """
        origin = normalize_origin(origin)
        value = max(0, min(100, int(value)))
        if weight is None:
            weight = SOURCE_DEFAULTS.get(source_type, (1.0, 50))[0]
        if kind is None:
            kind = SOURCE_TO_KIND.get(source_type, EvidenceKind.KNOWLEDGE)

        ev = TwinEvidence(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            origin=origin,
            dimension=dimension,
            kind=kind,
            source_type=source_type,
            source_id=source_id,
            value=value,
            weight=float(weight),
            occurred_at=occurred_at or datetime.now(UTC),
            explanation=explanation,
            calc_meta=calc_meta,
        )
        self._session.add(ev)
        await self._session.flush()
        return ev

    async def record_many(self, rows: list[TwinEvidence]) -> None:
        for ev in rows:
            self._session.add(ev)
        await self._session.flush()


# Legacy risk-engine -> Twin dimension mapping (Part 4.3).
LEGACY_DIMENSION_MAP: dict[str, list[str]] = {
    "link_verification": ["phishing_recognition"],
    "credential_hygiene": ["phishing_recognition", "password_security"],  # 50/50
    "attachment_safety": ["email_security"],
    "urgency_resistance": ["social_engineering_awareness"],
    "authority_resistance": ["social_engineering_awareness"],
    "warning_compliance": ["browser_web_safety"],
    "safe_browsing": ["browser_web_safety"],
    "threat_reporting": ["incident_response_preparedness"],
    # training_engagement -> the dimension of the module taken (resolved by caller)
}

# Old event-type effect -> value (Part 4.3): risky action 0-25 by severity,
# reported/safe action 90-100.
RISKY_EVENT_VALUES: dict[str, int] = {
    "clicked": 10,
    "credential_form_viewed": 15,
    "credential_form_submitted": 5,
    "attachment_opened": 10,
    "qr_opened": 15,
    "warning_ignored": 20,
}
SAFE_EVENT_VALUES: dict[str, int] = {
    "threat_reported": 95,
    "safe_decision": 95,
    "quiz_passed": 90,
    "training_completed": 90,
}


def legacy_event_to_evidence_kwargs(
    event_type: str,
    risk_dimension: str | None,
    occurred_at: datetime,
    *,
    company_id: uuid.UUID | None = None,
    origin: str | None = None,
) -> list[dict]:
    """Convert one legacy security event into zero or more evidence-row kwargs.

    Returns a list because credential_hygiene splits across two dimensions
    (50% phishing_recognition + 50% password_security).

    Legacy campaign/simulation events are organisation-context: callers pass
    ``company_id`` (or an explicit canonical ``origin``) so the evidence is
    scoped to ``org:<company_id>`` instead of the old unscoped ``"org"``.
    """
    # Determine value + whether this is a risky or safe event.
    if event_type in RISKY_EVENT_VALUES:
        value = RISKY_EVENT_VALUES[event_type]
    elif event_type in SAFE_EVENT_VALUES:
        value = SAFE_EVENT_VALUES[event_type]
    else:
        return []  # not a scoring event (e.g. sent/opened/training_started)

    dims = LEGACY_DIMENSION_MAP.get(risk_dimension or "", [])
    if not dims:
        return []

    # Resolve the origin: an explicit origin wins, then company_id, then the
    # personal default. A bare legacy "org" is only meaningful with a company.
    if origin is not None:
        if origin.strip() == "org":
            if company_id is None:
                raise ValueError("Legacy 'org' origin requires company_id")
            resolved_origin = org_origin(company_id)
        else:
            resolved_origin = normalize_origin(origin)
    elif company_id is not None:
        resolved_origin = org_origin(company_id)
    else:
        resolved_origin = PERSONAL_ORIGIN

    kwargs_list = []
    for dim in dims:
        kwargs_list.append(
            {
                "dimension": dim,
                "source_type": EvidenceSource.LEGACY_RISK_EVENT,
                "value": value,
                "origin": resolved_origin,
                "explanation": f"Legacy simulation event: {event_type}",
                "occurred_at": occurred_at,
                "calc_meta": {"legacy_event_type": event_type, "legacy_dimension": risk_dimension},
            }
        )
    return kwargs_list
