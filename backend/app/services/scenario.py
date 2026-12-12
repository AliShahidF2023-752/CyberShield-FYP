"""Simulation Laboratory service (direction update N5 — Part 5.3).

The engine loop: select -> present -> record each decision -> evaluate ->
explain indicators -> recommend lessons -> adapt difficulty -> write
twin_evidence (via EvidenceService).

The adaptive selector is deterministic: choose the category/dimension with the
lowest twin score; base difficulty from that dimension's score; never repeat a
scenario within 14 days.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.scenario import (
    ScenarioDecision,
    ScenarioDefinition,
    ScenarioSession,
    ScenarioStatus,
)
from app.models.twin import TWIN_DIMENSIONS, EvidenceSource
from app.services.evidence import EvidenceService


# Base difficulty from a dimension score (Part 5.3 adaptive selector).
def base_difficulty_for_score(score: int | None) -> int:
    if score is None:
        return 2  # unassessed -> base difficulty 2
    if score < 40:
        return 1
    if score < 55:
        return 2
    if score < 70:
        return 3
    if score < 85:
        return 4
    return 5


class ScenarioError(Exception):
    """Raised when a scenario operation cannot be completed."""


async def list_categories(session: AsyncSession) -> list[dict]:
    """List scenario categories with published-scenario counts."""
    result = await session.execute(
        select(ScenarioDefinition).where(
            ScenarioDefinition.status == ScenarioStatus.PUBLISHED,
            ScenarioDefinition.active.is_(True),
        )
    )
    rows = list(result.scalars())
    by_cat: dict[str, int] = {}
    for r in rows:
        by_cat[r.category] = by_cat.get(r.category, 0) + 1
    return [{"category": c, "count": by_cat.get(c, 0)} for c in sorted(by_cat)]


async def list_scenarios(
    session: AsyncSession, category: str | None = None
) -> list[ScenarioDefinition]:
    stmt = select(ScenarioDefinition).where(
        ScenarioDefinition.status == ScenarioStatus.PUBLISHED,
        ScenarioDefinition.active.is_(True),
    )
    if category:
        stmt = stmt.where(ScenarioDefinition.category == category)
    result = await session.execute(
        stmt.order_by(ScenarioDefinition.category, ScenarioDefinition.difficulty)
    )
    return list(result.scalars())


async def get_scenario(session: AsyncSession, slug: str) -> ScenarioDefinition:
    result = await session.execute(
        select(ScenarioDefinition).where(
            ScenarioDefinition.slug == slug,
            ScenarioDefinition.active.is_(True),
        )
    )
    scenario = result.scalar_one_or_none()
    if scenario is None:
        raise ScenarioError("Scenario not found")
    return scenario


async def select_adaptive(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    twin_profile: dict | None,
) -> ScenarioDefinition | None:
    """Deterministic adaptive selection.

    Picks the category whose twin dimension score is lowest, then a scenario at
    the base difficulty for that score, not attempted within 14 days.
    """
    # Determine the weakest assessed dimension.
    weakest_dim: str | None = None
    weakest_score: int | None = None
    if twin_profile:
        for dim, data in twin_profile.get("per_dimension", {}).items():
            score = data.get("score")
            if score is None:
                continue
            if weakest_score is None or score < weakest_score:
                weakest_dim = dim
                weakest_score = score

    target_difficulty = base_difficulty_for_score(weakest_score)

    # Map dimension -> scenario categories that target it.
    target_categories: list[str] = []
    if weakest_dim:
        result = await session.execute(
            select(ScenarioDefinition).where(
                ScenarioDefinition.status == ScenarioStatus.PUBLISHED,
                ScenarioDefinition.active.is_(True),
            )
        )
        for s in result.scalars():
            if weakest_dim in (s.twin_dimensions_json or []):
                target_categories.append(s.category)

    # Avoid scenarios attempted within 14 days.
    cutoff = datetime.now(UTC) - timedelta(days=14)
    recent = await session.execute(
        select(ScenarioSession.scenario_id).where(
            ScenarioSession.owner_user_id == owner_user_id,
            ScenarioSession.started_at >= cutoff,
        )
    )
    recent_ids = {row for (row,) in recent.all()}

    # Prefer a scenario at the target difficulty in a target category, not recent.
    candidates_stmt = select(ScenarioDefinition).where(
        ScenarioDefinition.status == ScenarioStatus.PUBLISHED,
        ScenarioDefinition.active.is_(True),
    )
    result = await session.execute(candidates_stmt)
    pool = [
        s
        for s in result.scalars()
        if s.id not in recent_ids
        and (not target_categories or s.category in target_categories)
    ]
    if not pool:
        # Fall back to any non-recent published scenario.
        pool = [s for s in result.scalars() if s.id not in recent_ids]
    if not pool:
        return None

    # Choose closest to target difficulty, then lowest id for determinism.
    pool.sort(key=lambda s: (abs(s.difficulty - target_difficulty), str(s.id)))
    return pool[0]


async def start_session(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    scenario: ScenarioDefinition,
    context: str = "personal",
) -> ScenarioSession:
    sess = ScenarioSession(
        id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        scenario_id=scenario.id,
        context=context,
        started_at=datetime.now(UTC),
    )
    session.add(sess)
    await session.flush()
    return sess


async def record_decision(
    session: AsyncSession,
    sess: ScenarioSession,
    owner_user_id: uuid.UUID,
    step_index: int,
    decision_id: str,
    classification: str,
    latency_ms: int | None,
    indicators_caught: list[str] | None,
) -> ScenarioDecision:
    dec = ScenarioDecision(
        id=uuid.uuid4(),
        session_id=sess.id,
        owner_user_id=owner_user_id,
        step_index=step_index,
        decision_id=decision_id,
        classification=classification,
        latency_ms=latency_ms,
        indicators_caught_json=indicators_caught,
        made_at=datetime.now(UTC),
    )
    session.add(dec)
    await session.flush()
    return dec


async def evaluate_and_complete(
    session: AsyncSession,
    sess: ScenarioSession,
    scenario: ScenarioDefinition,
    owner_user_id: uuid.UUID,
) -> dict:
    """Evaluate the session, write twin evidence, and return a debrief.

    Writes practice evidence (scenario_decision source) for each twin dimension
    the scenario targets. Returns {decision_count, correct_count,
    indicators_caught, indicators_missed, explanation, recommended_dimensions}.
    """
    now = datetime.now(UTC)
    result = await session.execute(
        select(ScenarioDecision).where(ScenarioDecision.session_id == sess.id)
    )
    decisions = list(result.scalars())

    decision_count = len(decisions)
    safe_count = sum(1 for d in decisions if d.classification == "safe")
    indicators_caught: list[str] = []
    for d in decisions:
        indicators_caught.extend(d.indicators_caught_json or [])

    all_indicator_ids = [i.get("id") for i in (scenario.indicators_json or [])]
    indicators_missed = [i for i in all_indicator_ids if i not in indicators_caught]

    # Outcome summary.
    outcome = {
        "decision_count": decision_count,
        "safe_count": safe_count,
        "indicators_caught": indicators_caught,
        "indicators_missed": indicators_missed,
        "difficulty": scenario.difficulty,
    }
    sess.completed_at = now
    sess.outcome_json = outcome

    # Write twin evidence (practice kind) for each targeted dimension.
    evidence_svc = EvidenceService(session)
    # Value reflects how safe the decisions were (safe -> high, unsafe -> low).
    value = int(round(100 * safe_count / decision_count)) if decision_count > 0 else 50
    for dim in scenario.twin_dimensions_json or []:
        if dim not in TWIN_DIMENSIONS:
            continue
        await evidence_svc.record(
            owner_user_id,
            dim,
            EvidenceSource.SCENARIO_DECISION,
            value,
            source_id=sess.id,
            explanation=f"Scenario practice: {scenario.title}",
            occurred_at=now,
            calc_meta={"scenario_slug": scenario.slug, "safe_count": safe_count},
        )

    await session.flush()
    return {
        "session_id": str(sess.id),
        "scenario_slug": scenario.slug,
        "outcome": outcome,
        "explanation": scenario.explanation,
        "correct_action": scenario.correct_action,
        "recommended_dimensions": scenario.twin_dimensions_json,
    }


async def personal_sessions(
    session: AsyncSession, owner_user_id: uuid.UUID
) -> list[ScenarioSession]:
    result = await session.execute(
        select(ScenarioSession)
        .where(ScenarioSession.owner_user_id == owner_user_id)
        .order_by(ScenarioSession.started_at.desc())
    )
    return list(result.scalars())
