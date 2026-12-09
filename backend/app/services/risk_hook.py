"""Risk hook interface (M9 stub — real engine in M10).

Spec: on_event(event) -> None interface; M9 no-op with log.
"""

from __future__ import annotations

import logging

from app.models.security_event import SecurityEvent

logger = logging.getLogger(__name__)


def on_event(event: SecurityEvent) -> None:
    """
    Hook called after every security event is recorded.

    M9: no-op with log (real risk recalc wired in M10).
    M10: calls risk_engine.recalculate(employee_id).
    M11: also triggers training assignment hooks.
    """
    logger.info(
        "Risk hook (stub): event %s for employee %s — no-op until M10",
        event.event_type.value,
        event.employee_id,
    )
