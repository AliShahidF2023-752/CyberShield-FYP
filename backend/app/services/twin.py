"""Personal Cybersecurity Twin scoring engine (direction update N4 — Part 4.4).

Deterministic. Same inputs always give the same output. No module computes a
score itself — this is the single scoring path, and EvidenceService is the only
way evidence is written (Part 1.2a).

Formula (calc_version "twin-v1"):
- effective weight w_i = weight_i * 0.5^(age_days / 180)   (180-day half-life)
- prior pseudo-evidence: value 50, weight 1.0
- per kind k in {knowledge, behaviour, practice}:
    Score_k = (sum(w_i*value_i) + 50*1.0) / (sum(w_i) + 1.0)
  A kind with no evidence is "Not observed".
- dimension score = weighted mean of observed kinds with default kind weights
  knowledge 0.4, behaviour 0.3, practice 0.3, renormalised over observed kinds.
- confidence by sum of effective weights: < 3 Low, 3..8 Medium, > 8 High.
- a dimension with zero evidence is "Not assessed" (no number).
- overall index = mean of assessed dimensions (equal importance by default).
- trend = score now minus score 30 days ago (null if no earlier snapshot).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.twin import (
    PERSONAL_ORIGIN,
    TWIN_DIMENSIONS,
    EvidenceKind,
    TwinEvidence,
    TwinSnapshot,
    normalize_origin,
)

CALC_VERSION = "twin-v1"
HALF_LIFE_DAYS = 180.0
PRIOR_VALUE = 50.0
PRIOR_WEIGHT = 1.0
DEFAULT_KIND_WEIGHTS = {
    EvidenceKind.KNOWLEDGE: 0.4,
    EvidenceKind.BEHAVIOUR: 0.3,
    EvidenceKind.PRACTICE: 0.3,
}
# verified_technical findings never enter the readiness index (Part 4.2).
OBSERVED_KINDS = (EvidenceKind.KNOWLEDGE, EvidenceKind.BEHAVIOUR, EvidenceKind.PRACTICE)


def effective_weight(weight: float, occurred_at: datetime, now: datetime) -> float:
    """w_i = weight_i * 0.5^(age_days / half_life)."""
    age_days = max(0.0, (now - occurred_at).total_seconds() / 86400.0)
    return float(weight * (0.5 ** (age_days / HALF_LIFE_DAYS)))


def confidence_for(total_effective_weight: float) -> str:
    """< 3 Low, 3..8 Medium, > 8 High."""
    if total_effective_weight < 3.0:
        return "low"
    if total_effective_weight <= 8.0:
        return "medium"
    return "high"


def _kind_score(items: list[tuple[float, int]]) -> float | None:
    """Weighted mean of one kind's items with the prior pseudo-evidence.

    Returns None when the kind has no evidence ("Not observed").
    """
    if not items:
        return None
    weighted_sum = sum(w * v for w, v in items)
    weight_sum = sum(w for w, _ in items)
    return (weighted_sum + PRIOR_VALUE * PRIOR_WEIGHT) / (weight_sum + PRIOR_WEIGHT)


def dimension_score_from_kinds(kind_scores: dict[str, float]) -> int:
    """Combine observed per-kind scores into one dimension score (0-100).

    The default kind weights are renormalised over the observed kinds only, so
    a dimension backed only by knowledge is not dragged down by missing
    behaviour/practice observations (those stay visible as ``kinds_missing``).
    """
    if not kind_scores:
        return 50
    num = sum(
        score * DEFAULT_KIND_WEIGHTS[EvidenceKind(kind)] for kind, score in kind_scores.items()
    )
    den = sum(DEFAULT_KIND_WEIGHTS[EvidenceKind(kind)] for kind in kind_scores)
    return int(round(num / den)) if den else 50


async def compute_twin(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    now: datetime | None = None,
    *,
    origin: str = PERSONAL_ORIGIN,
) -> dict:
    """Compute the current Twin profile for a user + origin. Returns a snapshot dict.

    ``origin`` is ``personal`` or ``org:<company_id>``. Only evidence recorded
    in that origin is included, so org-context evidence never leaks into the
    personal Twin (and vice versa).

    The dict carries per-dimension score/confidence/trend/evidence_count/kinds
    observed+missing/top_evidence, the overall index, and how many of the 13
    dimensions are assessed. verified_technical evidence is excluded from the
    index (it describes the submitted item, not the user).
    """
    now = now or datetime.now(UTC)
    origin = normalize_origin(origin)

    result = await session.execute(
        select(TwinEvidence).where(
            TwinEvidence.owner_user_id == owner_user_id,
            TwinEvidence.origin == origin,
            TwinEvidence.kind.in_(OBSERVED_KINDS),  # exclude verified_technical
        )
    )
    evidence_rows = list(result.scalars())

    # Group by dimension -> kind -> items.
    by_dim_kind: dict[str, dict[EvidenceKind, list[tuple[float, int, TwinEvidence]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for ev in evidence_rows:
        w = effective_weight(ev.weight, ev.occurred_at, now)
        by_dim_kind[ev.dimension][ev.kind].append((w, ev.value, ev))

    per_dimension: dict[str, dict] = {}
    assessed_count = 0
    overall_scores: list[float] = []

    for dimension in TWIN_DIMENSIONS:
        kind_map = by_dim_kind.get(dimension, {})
        # Does this dimension have ANY evidence of an observed kind?
        has_any = any(kind_map.get(k) for k in OBSERVED_KINDS)
        if not has_any:
            per_dimension[dimension] = {
                "score": None,
                "confidence": "none",
                "trend": None,
                "evidence_count": 0,
                "kinds_observed": [],
                "kinds_missing": [k.value for k in OBSERVED_KINDS],
                "top_evidence": [],
                "status": "not_assessed",
            }
            continue

        assessed_count += 1
        kind_scores: dict[str, float] = {}
        kind_weights: dict[str, float] = {}
        total_weight = 0.0
        evidence_count = 0
        all_items: list[tuple[float, int, TwinEvidence]] = []

        for kind in OBSERVED_KINDS:
            items = kind_map.get(kind, [])
            if not items:
                continue
            ks = _kind_score([(w, v) for w, v, _ in items])
            if ks is not None:
                kind_scores[kind.value] = round(ks, 1)
                kind_weights[kind.value] = DEFAULT_KIND_WEIGHTS[kind]
                total_weight += sum(w for w, _, _ in items)
                evidence_count += len(items)
                all_items.extend(items)

        # Dimension score = weighted mean of observed kinds, renormalised.
        dim_score = dimension_score_from_kinds(kind_scores)

        overall_scores.append(float(dim_score))
        per_dimension[dimension] = {
            "score": int(dim_score),
            "confidence": confidence_for(total_weight),
            "trend": None,  # filled by the caller using prior snapshots
            "evidence_count": evidence_count,
            "kinds_observed": list(kind_scores.keys()),
            "kinds_missing": [k.value for k in OBSERVED_KINDS if k.value not in kind_scores],
            "top_evidence": _top_evidence(all_items, 3),
            "kind_scores": kind_scores,
            "status": "assessed",
        }

    overall_index = int(round(sum(overall_scores) / len(overall_scores))) if overall_scores else 0

    return {
        "calc_version": CALC_VERSION,
        "origin": origin,
        "overall_index": overall_index,
        "per_dimension": per_dimension,
        "assessed_dimensions": assessed_count,
        "total_dimensions": len(TWIN_DIMENSIONS),
        "evidence_count": len(evidence_rows),
        "computed_at": now,
    }


def _top_evidence(items: list[tuple[float, int, TwinEvidence]], n: int) -> list[dict]:
    """The n most influential evidence items (by effective weight * |value-50|)."""
    scored = sorted(
        items,
        key=lambda t: t[0] * abs(t[1] - 50.0),
        reverse=True,
    )
    out = []
    for w, v, ev in scored[:n]:
        out.append(
            {
                "dimension": ev.dimension,
                "kind": ev.kind.value,
                "value": v,
                "weight": round(w, 2),
                "explanation": ev.explanation,
                "occurred_at": ev.occurred_at.isoformat(),
            }
        )
    return out


async def compute_trend(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    dimension: str,
    current_score: float | None,
    now: datetime,
    *,
    origin: str = PERSONAL_ORIGIN,
) -> float | None:
    """score now minus score ~30 days ago (null if no earlier snapshot)."""
    if current_score is None:
        return None
    origin = normalize_origin(origin)
    cutoff = now - timedelta(days=30)
    result = await session.execute(
        select(TwinSnapshot)
        .where(
            TwinSnapshot.owner_user_id == owner_user_id,
            TwinSnapshot.origin == origin,
            TwinSnapshot.taken_at <= cutoff,
        )
        .order_by(TwinSnapshot.taken_at.desc())
    )
    prior = result.scalars().first()
    if prior is None:
        return None
    prior_dim = (prior.per_dimension_json or {}).get(dimension, {})
    prior_score = prior_dim.get("score")
    if prior_score is None:
        return None
    return round(float(current_score) - float(prior_score), 1)


async def record_snapshot(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    profile: dict,
    reason: str | None = None,
    *,
    origin: str | None = None,
) -> TwinSnapshot:
    """Persist an append-only snapshot of a computed profile for its origin."""
    # The origin comes from the caller, else from the computed profile, else
    # personal. Trends are computed against prior snapshots of the same origin.
    resolved_origin = normalize_origin(
        origin if origin is not None else profile.get("origin", PERSONAL_ORIGIN)
    )
    now = profile["computed_at"]
    for dim, data in profile["per_dimension"].items():
        data["trend"] = await compute_trend(
            session, owner_user_id, dim, data.get("score"), now, origin=resolved_origin
        )

    snapshot = TwinSnapshot(
        id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        origin=resolved_origin,
        taken_at=now,
        calc_version=profile["calc_version"],
        overall_index=profile["overall_index"],
        per_dimension_json=profile["per_dimension"],
        assessed_dimensions=profile["assessed_dimensions"],
        reason=reason,
    )
    session.add(snapshot)
    await session.flush()
    return snapshot
