"""Property-based tests for the Twin scoring engine (Part 4.4).

Uses Hypothesis to verify the invariants promised in the spec: determinism,
bounded 0-100 scores, a lower-valued new item never increases a score,
evidence decay lowers an old item's influence, and little evidence keeps a
score close to the neutral prior (50).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from app.models.twin import EvidenceKind
from app.services.twin import (
    HALF_LIFE_DAYS,
    PRIOR_VALUE,
    _kind_score,
    dimension_score_from_kinds,
    effective_weight,
)

WEIGHTS = st.floats(min_value=0.05, max_value=5.0, allow_nan=False, allow_infinity=False)
VALUES = st.integers(min_value=0, max_value=100)
SCORES = st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)
AGE_DAYS = st.floats(min_value=0.0, max_value=3650.0, allow_nan=False, allow_infinity=False)
KINDS = st.sampled_from([k.value for k in (EvidenceKind.KNOWLEDGE, EvidenceKind.BEHAVIOUR, EvidenceKind.PRACTICE)])


@settings(max_examples=200, deadline=None)
@given(value=VALUES, weight=WEIGHTS)
def test_single_item_score_is_bounded_and_pulled_toward_prior(
    value: int, weight: float
) -> None:
    """Bounds 0-100, and little evidence keeps the score near the 50 prior."""
    score = _kind_score([(weight, value)])
    assert score is not None
    assert 0.0 <= score <= 100.0
    assert min(value, PRIOR_VALUE) - 1e-9 <= score <= max(value, PRIOR_VALUE) + 1e-9
    # With only one item the result is closer to 50 than the raw value (unless
    # the value already is 50).
    assert abs(score - PRIOR_VALUE) <= abs(value - PRIOR_VALUE) + 1e-9
    if value != PRIOR_VALUE:
        assert abs(score - PRIOR_VALUE) < abs(value - PRIOR_VALUE)


@settings(max_examples=200, deadline=None)
@given(
    items=st.lists(st.tuples(WEIGHTS, VALUES), min_size=1, max_size=12),
)
def test_kind_score_is_bounded_for_any_evidence_mix(
    items: list[tuple[float, int]],
) -> None:
    score = _kind_score(items)
    assert score is not None
    assert 0.0 <= score <= 100.0
    assert _kind_score(items) == score  # determinism


@settings(max_examples=200, deadline=None)
@given(
    existing=st.lists(st.tuples(WEIGHTS, VALUES), min_size=1, max_size=10),
    new_weight=WEIGHTS,
    new_value=VALUES,
)
def test_lower_valued_new_item_never_increases_score(
    existing: list[tuple[float, int]], new_weight: float, new_value: int
) -> None:
    """Adding an item valued below the current score cannot raise the score."""
    before = _kind_score(existing)
    assert before is not None
    if new_value > before:
        new_value = int(before)
    after = _kind_score([*existing, (new_weight, new_value)])
    assert after is not None
    assert after <= before + 1e-9


@settings(max_examples=200, deadline=None)
@given(
    weight=WEIGHTS,
    age_recent=AGE_DAYS,
    age_old=AGE_DAYS,
)
def test_decay_lowers_an_old_items_influence(
    weight: float, age_recent: float, age_old: float
) -> None:
    now = datetime.now(UTC)
    recent_at = now - timedelta(days=age_recent)
    old_at = now - timedelta(days=max(age_recent, age_old))
    recent = effective_weight(weight, recent_at, now)
    old = effective_weight(weight, old_at, now)
    assert recent > 0
    assert old > 0
    assert old <= recent + 1e-12
    assert old <= weight + 1e-9


@settings(max_examples=100, deadline=None)
@given(weight=WEIGHTS)
def test_half_life_halves_effective_weight(weight: float) -> None:
    now = datetime.now(UTC)
    fresh = effective_weight(weight, now, now)
    aged = effective_weight(weight, now - timedelta(days=HALF_LIFE_DAYS), now)
    assert abs(fresh - weight) < 1e-9
    assert abs(aged - weight / 2.0) < 1e-6


@settings(max_examples=200, deadline=None)
@given(
    kind_scores=st.dictionaries(KINDS, SCORES, min_size=1, max_size=3),
)
def test_dimension_score_is_bounded_and_deterministic(
    kind_scores: dict[str, float],
) -> None:
    """Combining observed kinds stays in 0-100; renormalised mean is bounded."""
    score = dimension_score_from_kinds(kind_scores)
    assert 0 <= score <= 100
    assert dimension_score_from_kinds(dict(kind_scores)) == score
    # The combined score never exceeds the best observed kind (after rounding).
    assert score <= round(max(kind_scores.values()))
    assert score >= round(min(kind_scores.values()))


@settings(max_examples=200, deadline=None)
@given(
    base_items=st.lists(st.tuples(WEIGHTS, VALUES), min_size=1, max_size=8),
    new_item=st.tuples(WEIGHTS, VALUES),
    other_kind=st.tuples(KINDS, SCORES),
)
def test_lower_item_never_increases_dimension_score(
    base_items: list[tuple[float, int]],
    new_item: tuple[float, int],
    other_kind: tuple[str, float],
) -> None:
    """A lower-valued new item cannot raise the kind OR the dimension score."""
    old_kind = _kind_score(base_items)
    assert old_kind is not None
    lowered = new_item[1] if new_item[1] <= old_kind else int(old_kind)
    assert lowered <= old_kind
    new_kind = _kind_score([*base_items, (new_item[0], lowered)])
    assert new_kind is not None
    assert new_kind <= old_kind + 1e-9

    before = dimension_score_from_kinds(
        {EvidenceKind.KNOWLEDGE.value: old_kind, other_kind[0]: other_kind[1]}
    )
    after = dimension_score_from_kinds(
        {EvidenceKind.KNOWLEDGE.value: new_kind, other_kind[0]: other_kind[1]}
    )
    assert after <= before
