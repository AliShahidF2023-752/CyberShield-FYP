"""Training reminder beat task (M11, UC-25).

Celery Beat: daily — assignments due in 3 days + overdue → notification.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.db import async_session_factory
from app.models.training import AssignmentStatus, TrainingAssignment
from app.services.notifications import send_training_reminder
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _send_training_reminders() -> dict:
    """
    Find assignments due within 3 days or overdue, send reminders.

    Returns: {sent: int, overdue: int}
    """
    async with async_session_factory() as session:
        now = datetime.now(UTC)
        cutoff = now + timedelta(days=3)

        # Due in 3 days or overdue, still open
        result = await session.execute(
            select(TrainingAssignment).where(
                TrainingAssignment.status.in_(
                    [AssignmentStatus.ASSIGNED, AssignmentStatus.IN_PROGRESS]
                ),
                TrainingAssignment.due_at <= cutoff,
            )
        )
        assignments = list(result.scalars().all())

        sent = 0
        overdue = 0
        for assignment in assignments:
            is_overdue = assignment.due_at is not None and assignment.due_at < now
            if is_overdue:
                overdue += 1
                # In-app notification for overdue training (UC-24).
                from app.services.notifications import create_notification

                await create_notification(
                    session,
                    user_id=assignment.employee_id,
                    company_id=assignment.company_id,
                    notification_type="overdue_training",
                    title="Training overdue",
                    body=(
                        "You have a training assignment that is past its due "
                        "date. Please complete it soon."
                    ),
                    resource_type="training_assignment",
                    resource_id=assignment.id,
                )

            await send_training_reminder(session, assignment, overdue=is_overdue)
            sent += 1

        logger.info("Training reminders sent: %d total (%d overdue)", sent, overdue)
        return {"sent": sent, "overdue": overdue}


@celery_app.task(name="app.tasks.training.send_training_reminders")  # type: ignore[misc]
def send_training_reminders() -> dict:
    """Celery Beat entrypoint: daily training reminders.

    Same dispatch strategy as risk.py / reports.py.
    """
    import asyncio

    coro = _send_training_reminders()

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        task = asyncio.ensure_future(coro, loop=loop)
        task.add_done_callback(lambda _t: _t.exception() if not _t.cancelled() else None)
        return {"queued": True, "mode": "eager"}

    return asyncio.run(coro)
