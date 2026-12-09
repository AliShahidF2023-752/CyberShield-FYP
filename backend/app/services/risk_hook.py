"""Risk recalculation wiring (M10).

EventService calls on_event() after recording an event. The hook dispatches
the Celery recalculation task (app.tasks.risk.recalculate_risk), which runs
RiskEngine.calculate() in its own session, appends score history, sends
alerts, and triggers adaptive training for flagged employees.
"""

from __future__ import annotations

import logging
import uuid

from app.models.security_event import SecurityEvent

logger = logging.getLogger(__name__)


def on_event(event: SecurityEvent) -> None:
    """
    Hook called after every security event is recorded.

    Dispatches the async risk recalculation via Celery (eager in dev/test).
    """
    from app.tasks.risk import recalculate_risk

    try:
        recalculate_risk.delay(str(event.employee_id))
        logger.info(
            "Risk hook: event %s for employee %s — recalc dispatched",
            event.event_type.value,
            event.employee_id,
        )
    except Exception:
        # Never let a recalc dispatch failure break the event pipeline.
        logger.exception(
            "Risk hook: failed to dispatch recalc for employee %s",
            event.employee_id,
        )


def schedule_recalculation(employee_id: uuid.UUID) -> None:
    """Queue an async risk recalculation (called by event pipeline)."""
    from app.tasks.risk import recalculate_risk

    try:
        recalculate_risk.delay(str(employee_id))
    except Exception:
        logger.exception(
            "Risk recalculation dispatch failed for employee %s", employee_id
        )
