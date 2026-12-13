"""Adaptive Recommendation Engine (direction update N4 — Part 4.5).

Deterministic first; the LLM may only reword, never decide. Inputs: a Twin
profile, completed content, recent cases. Rules:
- rank assessed dimensions by (50 - score + low-confidence bonus)
- for the top 3 recommend, in order:
    (a) a lesson/course tagged to the dimension and not yet completed,
    (b) a scenario at difficulty = band(score) not yet attempted,
    (c) a toolkit tool or checklist if relevant,
    (d) an incident playbook to read if incident_response_preparedness is low.
- unassessed dimensions get "Take the short topic assessment".
Every recommendation stores a `reason` (explainable).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import ContentStatus, Lesson


# Difficulty band from a dimension score (Part 5.3 adaptive selector bands).
def difficulty_band(score: int | None) -> int:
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


# Dimension -> relevant toolkit tool/checklist (Part 4.5c, Part 6.5).
DIMENSION_TOOLKIT: dict[str, str] = {
    "password_security": "Password Strength Education",
    "authentication_mfa": "MFA Security Guide",
    "mobile_security": "Mobile Security Checklist",
    "privacy_social_media": "Privacy Assessment",
    "cloud_account_security": "Account Security Checklist",
}


def _rank_dimensions(profile: dict) -> list[tuple[str, float]]:
    """Rank assessed dimensions by (50 - score + low-confidence bonus), descending."""
    ranked: list[tuple[str, float]] = []
    for dim, data in profile["per_dimension"].items():
        score = data.get("score")
        if score is None:
            continue  # unassessed handled separately
        confidence = data.get("confidence", "low")
        bonus = 5.0 if confidence == "low" else (2.0 if confidence == "medium" else 0.0)
        priority = (50.0 - float(score)) + bonus
        ranked.append((dim, priority))
    ranked.sort(key=lambda t: t[1], reverse=True)
    return ranked


async def _completed_lesson_ids(session: AsyncSession, owner_user_id: uuid.UUID) -> set[uuid.UUID]:
    from app.models.learning import LessonProgress

    result = await session.execute(
        select(LessonProgress.lesson_id).where(
            LessonProgress.owner_user_id == owner_user_id,
            LessonProgress.completed.is_(True),
        )
    )
    return {row for (row,) in result.all()}


def _recommendation_href(kind: str, target_id: str | None) -> str | None:
    """Map a recommendation kind to a learner-facing route (spec 1.2a: every
    recommendation links to its target so it is actionable, not just informative)."""
    if kind == "assessment":
        return "/my/assessments"
    if kind == "lesson":
        return f"/my/learning?dimension={target_id}" if target_id else "/my/learning"
    if kind == "toolkit":
        return "/my/toolkit"
    if kind == "playbook":
        return "/my/incidents"
    if kind == "scenario":
        return "/my/scenarios"
    return None


async def recommend(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    profile: dict,
    *,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Produce explainable recommendations for the top-ranked weak dimensions."""
    recommendations: list[dict[str, Any]] = []
    completed = await _completed_lesson_ids(session, owner_user_id)
    ranked = _rank_dimensions(profile)

    # Unassessed dimensions get the assessment nudge first.
    unassessed = [
        dim for dim, data in profile["per_dimension"].items() if data.get("score") is None
    ]
    for dim in unassessed[:1]:
        recommendations.append(
            {
                "dimension": dim,
                "kind": "assessment",
                "title": "Take the short topic assessment",
                "reason": f"Your {dim.replace('_', ' ')} dimension has not been assessed yet; "
                "a short assessment establishes a baseline.",
                "priority": 60.0,
                "href": _recommendation_href("assessment", None),
            }
        )

    for dim, priority in ranked[:limit]:
        data = profile["per_dimension"][dim]
        score = data.get("score")
        band = difficulty_band(score)

        # (a) a lesson tagged to this dimension, not yet completed.
        lesson = await _find_lesson(session, dim, completed, band)
        if lesson is not None:
            recommendations.append(
                {
                    "dimension": dim,
                    "kind": "lesson",
                    "title": lesson.title,
                    "target_id": str(lesson.id),
                    "reason": f"Your {dim.replace('_', ' ')} score ({score}) is below target; "
                    f"this lesson targets it at difficulty {band}.",
                    "priority": priority,
                    "href": _recommendation_href("lesson", str(lesson.id)),
                }
            )
            continue

        # (c) a toolkit tool if relevant.
        tool = DIMENSION_TOOLKIT.get(dim)
        if tool is not None:
            recommendations.append(
                {
                    "dimension": dim,
                    "kind": "toolkit",
                    "title": tool,
                    "reason": f"Use the {tool} to strengthen {dim.replace('_', ' ')}.",
                    "priority": priority,
                    "href": _recommendation_href("toolkit", None),
                }
            )
            continue

        # (d) incident playbook if incident_response_preparedness is low.
        if dim == "incident_response_preparedness" and score is not None and score < 55:
            recommendations.append(
                {
                    "dimension": dim,
                    "kind": "playbook",
                    "title": "Incident response playbook",
                    "reason": "Your incident-response preparedness is low; read a playbook "
                    "so you know what to do if something goes wrong.",
                    "priority": priority,
                    "href": _recommendation_href("playbook", None),
                }
            )

    return recommendations


async def _find_lesson(
    session: AsyncSession,
    dimension: str,
    completed: set[uuid.UUID],
    band: int,
) -> Lesson | None:
    """Find a published lesson tagged to the dimension, not completed, near the band.

    Lessons carry twin dimensions in their metadata; we match by a subject tag or
    the course category. For now we match lessons whose slug/title references the
    dimension keywords, preferring the closest difficulty band.
    """
    # Map twin dimension -> search keywords used in lesson titles/slugs.
    keywords = _DIMENSION_KEYWORDS.get(dimension, [dimension.replace("_", " ")])
    result = await session.execute(
        select(Lesson)
        .where(Lesson.status == ContentStatus.PUBLISHED, Lesson.active.is_(True))
        .order_by(Lesson.difficulty, Lesson.id)
    )
    candidates = []
    for lesson in result.scalars():
        if lesson.id in completed:
            continue
        text = f"{lesson.title} {lesson.slug}".lower()
        if any(kw in text for kw in keywords):
            candidates.append(lesson)
    if not candidates:
        return None
    # Prefer the one closest to the target band.
    candidates.sort(key=lambda ls: abs(ls.difficulty - band))
    return candidates[0]


# Twin dimension -> lesson-title/slug keywords (learning content tagging).
_DIMENSION_KEYWORDS: dict[str, list[str]] = {
    "phishing_recognition": ["phishing", "scam", "fraud"],
    "social_engineering_awareness": ["social engineering", "manipulation", "pretexting"],
    "password_security": ["password", "passphrase", "credential"],
    "authentication_mfa": ["mfa", "multi-factor", "two-factor", "passkey", "authentication"],
    "email_security": ["email", "spoofing", "dmarc", "spf"],
    "mobile_security": ["mobile", "phone", "app", "android", "ios"],
    "browser_web_safety": ["browser", "web", "https", "extension"],
    "privacy_social_media": ["privacy", "social", "footprint", "identity"],
    "financial_fraud_awareness": ["bank", "financial", "payment", "invoice", "fraud"],
    "cloud_account_security": ["cloud", "account", "oauth"],
    "ai_deepfake_threat_awareness": ["deepfake", "ai", "voice", "synthetic"],
    "incident_response_preparedness": ["incident", "response", "breach", "containment"],
    "backup_recovery": ["backup", "recovery", "restore", "ransomware"],
}
