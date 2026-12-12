"""Risk engine constants (M10) — spec §8 / Part H, implemented verbatim."""

from __future__ import annotations

# Dimension weights (%, Part H) — sum to 100
DIMENSIONS: dict[str, int] = {
    "link_verification": 20,
    "credential_hygiene": 20,
    "attachment_safety": 10,
    "urgency_resistance": 10,
    "authority_resistance": 10,
    "warning_compliance": 10,
    "threat_reporting": 10,
    "safe_browsing": 5,
    "training_engagement": 5,
}

# Per-event point effects (spec §8 / Part H)
EFFECTS: dict[str, int] = {
    "clicked": -12,
    "credential_form_submitted": -18,
    "attachment_opened": -16,
    "qr_opened": -12,
    "warning_ignored": -10,
    "threat_reported": 8,
    "safe_decision": 4,
    "training_completed": 5,
    "quiz_passed": 5,
    "quiz_failed": -2,
    "no_risky_interaction": 2,
}

# Event → dimension mapping
EVENT_DIMENSION: dict[str, str] = {
    "clicked": "link_verification",
    "credential_form_submitted": "credential_hygiene",
    "attachment_opened": "attachment_safety",
    "qr_opened": "link_verification",
    "warning_ignored": "warning_compliance",
    "threat_reported": "threat_reporting",
    "safe_decision": "safe_browsing",
    "training_completed": "training_engagement",
    "quiz_passed": "training_engagement",
    "quiz_failed": "training_engagement",
}

START_SCORE = 85

# Recurrence multipliers: occurrence index within 90-day window
RECURRENCE: list[tuple[int, float]] = [(0, 1.00), (1, 1.15), (2, 1.30), (3, 1.50)]

# Decay half-lives (days)
HALF_LIFE_NEGATIVE_DAYS = 120
HALF_LIFE_POSITIVE_DAYS = 180

# Tiers: (low, high, name)
TIERS: list[tuple[int, int, str]] = [
    (0, 39, "Critical"),
    (40, 59, "High Risk"),
    (60, 74, "At Risk"),
    (75, 89, "Developing"),
    (90, 100, "Aware"),
]

# ── N11 / spec 1.4: readiness presentation mapping ──────────────────────
# User-facing wording replaces "Critical / High Risk / At Risk" with readiness
# levels. The OLD enum values stay in the database and old reports for
# compatibility; this is a presentation-only mapping layer (recorded in
# DECISIONS.md). Bands match TIERS exactly so scores map 1:1.
READINESS_TIERS: list[tuple[int, int, str]] = [
    (0, 39, "Needs focus"),
    (40, 59, "Building"),
    (60, 74, "Developing"),
    (75, 89, "Strong"),
    (90, 100, "Resilient"),
]

READINESS_DISCLAIMER = (
    "Illustrative readiness index based on your training and practice. "
    "It is not a verified security rating."
)


def readiness_label(score: int) -> str:
    """Map a 0-100 readiness score to its presentation label (spec 1.4)."""
    for low, high, name in READINESS_TIERS:
        if low <= score <= high:
            return name
    return "Needs focus"


CALCULATION_VERSION = "v1"


def confidence(n_events: int) -> str:
    """Confidence band from total event count."""
    if n_events <= 1:
        return "Low"
    if n_events <= 4:
        return "Medium"
    return "High"


def decay_factor(days_ago: float, positive: bool) -> float:
    """Exponential decay: 0.5^(days/half_life)."""
    hl: float = HALF_LIFE_POSITIVE_DAYS if positive else HALF_LIFE_NEGATIVE_DAYS
    factor: float = 0.5 ** (days_ago / hl)
    return factor


def recurrence_multiplier(occurrence_index: int) -> float:
    """
    Recurrence multiplier for same-dimension negative events within 90 days.

    occurrence_index: 0-based count of prior same-dimension negative events.
    """
    for threshold, mult in reversed(RECURRENCE):
        if occurrence_index >= threshold:
            return mult
    return 1.00


def tier_for_score(score: int) -> str:
    """Map a 0-100 score to its tier name."""
    for low, high, name in TIERS:
        if low <= score <= high:
            tier_name: str = name
            return tier_name
    return "Unknown"


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> int:
    """Clamp to [low, high] and round to int."""
    return int(max(low, min(high, round(value))))
