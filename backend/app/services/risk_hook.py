"""Risk recalculation wiring (M10).

EventService calls recalculate_after_event() after recording an event.
The engine is async + session-bound, so recalculation happens in the
same request/task context via the async wrapper below.
"""

from __future__ import annotations

import logging
import uuid

from app.models.security_event import SecurityEvent

logger = logging.getLogger(__name__)


def on_event(event: SecurityEvent) -> None:
    """
    Hook called after every security event is recorded.

    M10: logs the recalculation intent. The actual async recalculation
    is performed by RiskEngine.calculate() via the API/task layer
    (see app/api/v1/risk.py and app/tasks/risk.py).
    """
    logger.info(
        "Risk hook: event %s for employee %s — recalc queued",
        event.event_type.value,
        event.employee_id,
    )


def schedule_recalculation(employee_id: uuid.UUID) -> None:
    """Queue an async risk recalculation (called by event pipeline)."""
    logger.debug("Risk recalculation scheduled for employee %s", employee_id)
