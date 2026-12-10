"""Risk engine (M10) — deterministic, rule-based scoring.

SPEC RULE 7: NO cloud AI for risk scoring. The LLM only explains the score
after the math is done (M12), never generates it.

Pipeline (per employee):
  1. Gather security_events in a 90-day window (recurrence) + all-time (decay).
  2. Per dimension: accumulate negative/positive effects with decay,
     recurrence multipliers, and the no_risky_interaction bonus.
  3. Clamp each dimension 0-100; weight by DIMENSIONS (sum 100).
  4. Overall = weighted sum → tier (0-39 Critical … 90-100 Aware).
  5. Flag rule: overall < 55 AND risky_clicks >= 2 within 30 days.
  6. Append to risk_score_history (append-only).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.models.risk import (
    ConfidenceLevel,
    RiskDimension,
    RiskDimensionScore,
    RiskProfile,
    RiskScoreHistory,
    RiskTier,
)
from app.models.security_event import EventType, SecurityEvent
from app.risk.constants import (
    CALCULATION_VERSION,
    DIMENSIONS,
    EFFECTS,
    EVENT_DIMENSION,
    START_SCORE,
    clamp,
    decay_factor,
    recurrence_multiplier,
    tier_for_score,
)
from app.risk.constants import (
    confidence as confidence_for,
)

TIER_MAP: dict[str, RiskTier] = {
    "Critical": RiskTier.CRITICAL,
    "High Risk": RiskTier.HIGH_RISK,
    "At Risk": RiskTier.AT_RISK,
    "Developing": RiskTier.DEVELOPING,
    "Aware": RiskTier.AWARE,
}

CONFIDENCE_MAP: dict[str, ConfidenceLevel] = {
    "Low": ConfidenceLevel.LOW,
    "Medium": ConfidenceLevel.MEDIUM,
    "High": ConfidenceLevel.HIGH,
}


@dataclass
class DimensionEvidence:
    """Per-dimension explanation payload (explainability)."""

    dimension: str
    score: int
    weight_pct: int
    events_considered: int
    negatives: list[dict] = field(default_factory=list)
    positives: list[dict] = field(default_factory=list)
    confidence: str = "Low"
    last_event_at: datetime | None = None

    def to_json(self) -> dict:
        return {
            "dimension": self.dimension,
            "score": self.score,
            "weight_pct": self.weight_pct,
            "events_considered": self.events_considered,
            "confidence": self.confidence,
            "negatives": self.negatives,
            "positives": self.positives,
        }


@dataclass
class RiskResult:
    """Full risk calculation output for one employee."""

    employee_id: uuid.UUID
    overall_score: int
    tier: str
    confidence: str
    flagged: bool
    flag_reason: str | None
    dimensions: dict[str, DimensionEvidence]
    explanation: str  # plain-language summary


class RiskEngine:
    """Deterministic risk engine. Pure math; no LLM, no randomness."""

    WINDOW_DAYS = 90  # recurrence window
    FLAG_THRESHOLD_SCORE = 55
    FLAG_MIN_CLICKS_30D = 2

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def calculate(self, employee_id: uuid.UUID) -> RiskResult:
        """Recalculate overall + all 9 dimension scores for one employee."""
        now = datetime.now(UTC)

        # Resolve tenant scope from the employee
        emp_result = await self.session.execute(select(Employee).where(Employee.id == employee_id))
        employee = emp_result.scalar_one_or_none()
        if employee is None:
            raise ValueError(f"Employee {employee_id} not found")
        company_id = employee.company_id

        # Gather events (employee-scoped, all types)
        result = await self.session.execute(
            select(SecurityEvent)
            .where(SecurityEvent.employee_id == employee_id)
            .order_by(SecurityEvent.occurred_at.asc())
        )
        events = list(result.scalars().all())

        # Per-dimension accumulation
        dimensions: dict[str, DimensionEvidence] = {}
        for dim_name, weight in DIMENSIONS.items():
            dim_events = [e for e in events if EVENT_DIMENSION.get(e.event_type.value) == dim_name]
            evidence = self._score_dimension(dim_name, weight, dim_events, now)
            dimensions[dim_name] = evidence

        # Overall = weighted sum of dimension scores
        overall = sum(dimensions[d].score * w for d, w in DIMENSIONS.items()) / 100.0
        overall_score = clamp(overall)
        tier_name = tier_for_score(overall_score)
        conf = confidence_for(len(events))

        # Flag rule: overall score BELOW 55 AND >= 2 risky clicks in 30 days
        clicks_30d = sum(
            1
            for e in events
            if e.event_type == EventType.CLICKED and e.occurred_at >= now - timedelta(days=30)
        )
        flagged = (
            overall_score < self.FLAG_THRESHOLD_SCORE and clicks_30d >= self.FLAG_MIN_CLICKS_30D
        )
        flag_reason = (
            "Score below 55 with 2+ simulation clicks in the last 30 days" if flagged else None
        )

        # Upsert risk profile
        profile = await self._get_or_create_profile(employee_id, company_id)
        profile.overall_score = overall_score
        profile.tier = TIER_MAP[tier_name]
        profile.confidence = CONFIDENCE_MAP[conf]
        profile.flagged = flagged
        profile.flag_reason = flag_reason
        profile.campaigns_participated = self._count_campaigns(events)
        profile.risky_clicks = sum(1 for e in events if e.event_type == EventType.CLICKED)
        profile.credential_submissions = sum(
            1 for e in events if e.event_type == EventType.CREDENTIAL_FORM_SUBMITTED
        )
        profile.attachments_opened = sum(
            1 for e in events if e.event_type == EventType.ATTACHMENT_OPENED
        )
        profile.warnings_ignored = sum(
            1 for e in events if e.event_type == EventType.WARNING_IGNORED
        )
        profile.threats_reported = sum(
            1 for e in events if e.event_type == EventType.THREAT_REPORTED
        )
        profile.safe_decisions = sum(1 for e in events if e.event_type == EventType.SAFE_DECISION)
        profile.training_completed = sum(
            1 for e in events if e.event_type == EventType.TRAINING_COMPLETED
        )
        # Quiz average from append-only training attempts (best-effort; the
        # attempt rows carry the server-scored result).
        from app.models.training import TrainingAttempt

        attempt_result = await self.session.execute(
            select(TrainingAttempt).where(TrainingAttempt.employee_id == employee_id)
        )
        attempts = list(attempt_result.scalars().all())
        if attempts:
            profile.quiz_average = round(sum(a.score for a in attempts) / len(attempts))
        profile.last_event_at = events[-1].occurred_at if events else None
        profile.last_calculated_at = now

        # Upsert dimension score rows
        await self._upsert_dimension_scores(employee_id, company_id, dimensions)

        # Append score history (append-only, never update)
        history = RiskScoreHistory(
            company_id=company_id,
            employee_id=employee_id,
            overall_score=overall_score,
            tier=TIER_MAP[tier_name],
            dimension_scores_json={d: dimensions[d].score for d in DIMENSIONS},
            reason=self._build_explanation(dimensions, overall_score, tier_name),
            calculation_version=CALCULATION_VERSION,
            recorded_at=now,
        )
        self.session.add(history)

        return RiskResult(
            employee_id=employee_id,
            overall_score=overall_score,
            tier=tier_name,
            confidence=conf,
            flagged=flagged,
            flag_reason=flag_reason,
            dimensions=dimensions,
            explanation=history.reason or "",
        )

    def _score_dimension(
        self,
        dim_name: str,
        weight: int,
        dim_events: list[SecurityEvent],
        now: datetime,
    ) -> DimensionEvidence:
        """Score one dimension: decayed effects, recurrence, no-risk bonus."""
        negatives: list[dict] = []
        positives: list[dict] = []
        evidence = DimensionEvidence(
            dimension=dim_name,
            score=START_SCORE,
            weight_pct=weight,
            events_considered=0,
        )

        # Track occurrence index per effect type for recurrence
        occurrence_counters: dict[str, int] = {}

        last_event_at = None
        for event in dim_events:
            last_event_at = event.occurred_at
            etype = event.event_type.value
            effect = EFFECTS.get(etype, 0)
            days_ago = (now - event.occurred_at).total_seconds() / 86400
            positive = effect > 0
            decayed = abs(effect) * decay_factor(days_ago, positive)

            if etype == "clicked":
                # Recurrence: same dimension, 90-day window
                in_window = days_ago <= self.WINDOW_DAYS
                idx = occurrence_counters.get("clicked", 0)
                mult = recurrence_multiplier(idx) if in_window else 1.0
                if in_window:
                    occurrence_counters["clicked"] = idx + 1
                decayed *= mult
                negatives.append(
                    {
                        "event": etype,
                        "days_ago": round(days_ago, 1),
                        "effect": -round(decayed, 1),
                        "recurrence_multiplier": mult if in_window else 1.0,
                    }
                )
            elif positive:
                positives.append(
                    {
                        "event": etype,
                        "days_ago": round(days_ago, 1),
                        "effect": round(decayed, 1),
                    }
                )
            elif effect < 0:
                negatives.append(
                    {
                        "event": etype,
                        "days_ago": round(days_ago, 1),
                        "effect": -round(decayed, 1),
                    }
                )

        # No-risk interaction bonus: employee participated but had NO negative
        # events in this dimension. Does not stack with positive events
        # (avoids double-rewarding the same good behaviour).
        if not negatives and not positives and dim_events:
            positives.append(
                {
                    "event": "no_risky_interaction",
                    "days_ago": 0,
                    "effect": EFFECTS["no_risky_interaction"],
                }
            )

        raw = (
            START_SCORE + sum(p["effect"] for p in positives) + sum(n["effect"] for n in negatives)
        )
        evidence.score = clamp(raw)
        evidence.events_considered = len(dim_events)
        evidence.last_event_at = last_event_at
        evidence.negatives = negatives
        evidence.positives = positives
        evidence.confidence = confidence_for(len(dim_events))
        return evidence

    async def _get_or_create_profile(
        self, employee_id: uuid.UUID, company_id: uuid.UUID
    ) -> RiskProfile:
        result = await self.session.execute(
            select(RiskProfile).where(RiskProfile.employee_id == employee_id)
        )
        profile = result.scalar_one_or_none()
        if profile is None:
            profile = RiskProfile(
                company_id=company_id,
                employee_id=employee_id,
                overall_score=START_SCORE,
                tier=RiskTier.DEVELOPING,
            )
            self.session.add(profile)
            await self.session.flush()
        return profile

    async def _upsert_dimension_scores(
        self,
        employee_id: uuid.UUID,
        company_id: uuid.UUID,
        dimensions: dict[str, DimensionEvidence],
    ) -> None:
        for dim_name, evidence in dimensions.items():
            result = await self.session.execute(
                select(RiskDimensionScore).where(
                    RiskDimensionScore.employee_id == employee_id,
                    RiskDimensionScore.dimension == RiskDimension(dim_name),
                )
            )
            row = result.scalar_one_or_none()
            if row is None:
                row = RiskDimensionScore(
                    company_id=company_id,
                    employee_id=employee_id,
                    dimension=RiskDimension(dim_name),
                )
                self.session.add(row)
            row.score = evidence.score
            row.confidence = CONFIDENCE_MAP[evidence.confidence]
            row.evidence_count = evidence.events_considered
            row.last_evidence_at = evidence.last_event_at
            row.explanation_json = evidence.to_json()

    def _count_campaigns(self, events: list[SecurityEvent]) -> int:
        return len({e.campaign_target_id for e in events if e.campaign_target_id})

    def _build_explanation(
        self,
        dimensions: dict[str, DimensionEvidence],
        overall: int,
        tier: str,
    ) -> str:
        """Plain-language explanation from the weakest dimensions."""
        weakest = sorted(dimensions.values(), key=lambda e: e.score)[:3]
        parts = [f"Overall {overall}/100 ({tier})."]
        for w in weakest:
            if w.negatives:
                top = max(w.negatives, key=lambda n: abs(n["effect"]))
                parts.append(
                    f"{w.dimension.replace('_', ' ')}: {w.score}/100 "
                    f"(biggest factor: {top['event']} {top['effect']:+g} pts)"
                )
            else:
                parts.append(f"{w.dimension.replace('_', ' ')}: {w.score}/100 (no negative events)")
        return " ".join(parts)
