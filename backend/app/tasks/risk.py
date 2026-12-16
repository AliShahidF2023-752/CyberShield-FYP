"""Risk engine recalculation task (M10).

Called after events are recorded. Runs RiskEngine.calculate() for the
affected employee, appends to risk_score_history, sends alerts if needed,
and triggers adaptive training assignment for flagged employees (UC-23).

Exposed as a Celery task (eager in dev/test) so the public simulation
routes can dispatch it without blocking the request.
"""

from __future__ import annotations

import logging
import uuid

from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _recalculate(employee_id: uuid.UUID) -> dict:
    """Core recalculation logic (async, own session)."""
    from app.core.db import task_session
    from app.models.training import AssignmentStatus
    from app.risk.engine import RiskEngine
    from app.risk.recipient import risk_recipient_role, should_notify_managers
    from app.services.assignment import AssignmentEngine
    from app.services.notifications import send_risk_alert, send_training_assignment_notice

    async with task_session() as session:
        engine = RiskEngine(session)
        result = await engine.calculate(employee_id)

        # Adaptive training (UC-23): flagged employees get training for their
        # weakest risk dimensions. The raw token is returned once for the
        # notification email (never stored — only its hash).
        assignment_links: list[str] = []
        if result.flagged:
            from app.core.config import get_settings

            assignment_engine = AssignmentEngine(session)
            ranked = sorted(
                result.dimensions.items(),
                key=lambda kv: kv[1].score,
            )
            for dim_name, _evidence in ranked[:2]:
                created = await assignment_engine.auto_assign(employee_id, dim_name, result.tier)
                if created is not None:
                    assignment, raw = created
                    if assignment.status != AssignmentStatus.ASSIGNED or raw is None:
                        continue
                    settings = get_settings()
                    # Token format is {prefix}.{raw}; prefix = first 8 chars
                    # of the SHA-256 hash stored on the assignment.
                    import hashlib

                    prefix = hashlib.sha256(raw.encode()).hexdigest()[:8]
                    assignment_links.append(
                        f"{settings.platform_scheme}://{settings.platform_domain}/t/{prefix}.{raw}"
                    )

        await session.commit()

        # Send alerts based on tier + credential submission
        credential_submitted = result.dimensions.get("credential_hygiene")
        has_credential_event = False
        if credential_submitted and credential_submitted.negatives:
            has_credential_event = any(
                n["event"] == "credential_form_submitted" for n in credential_submitted.negatives
            )

        recipient_role = risk_recipient_role(result.tier, has_credential_event)
        notify_managers = should_notify_managers(result.tier)

        if notify_managers or recipient_role == "company_admin":
            await send_risk_alert(
                session,
                employee_id,
                result,
                recipient_role,
            )

        # Notify the employee about new training assignments
        if assignment_links:
            await send_training_assignment_notice(session, employee_id, assignment_links)

        # UC-33: in-app notification for flagged employees (high_risk_employee)
        if result.flagged:
            from sqlalchemy import select

            from app.models.employee import Employee
            from app.models.user_account import UserAccount
            from app.services.notifications import create_notification

            emp_result = await session.execute(select(Employee).where(Employee.id == employee_id))
            emp = emp_result.scalar_one_or_none()
            if emp is not None:
                user_result = await session.execute(
                    select(UserAccount).where(
                        UserAccount.email == emp.email,
                        UserAccount.company_id == emp.company_id,
                    )
                )
                emp_user = user_result.scalar_one_or_none()
                if emp_user is not None:
                    await create_notification(
                        session,
                        user_id=emp_user.id,
                        company_id=emp.company_id,
                        notification_type="high_risk_employee",
                        title=f"Your awareness score is {result.overall_score}/100",
                        body=(
                            f"Your score is in the {result.tier} tier. "
                            + (result.flag_reason or "Review your recent activity.")
                        ),
                        resource_type="risk_profile",
                    )

        # Persist any in-app notifications created above (create_notification
        # only flushes; the earlier commit at the top of this function ran
        # before these blocks).
        await session.commit()

        logger.info(
            "Risk recalc complete for %s: score=%d tier=%s flagged=%s training_links=%d",
            employee_id,
            result.overall_score,
            result.tier,
            result.flagged,
            len(assignment_links),
        )

        return {
            "employee_id": str(employee_id),
            "overall_score": result.overall_score,
            "tier": result.tier,
            "confidence": result.confidence,
            "flagged": result.flagged,
            "flag_reason": result.flag_reason,
            "training_assigned": len(assignment_links),
        }


@celery_app.task(name="app.tasks.risk.recalculate_risk")  # type: ignore[misc]
def recalculate_risk(employee_id: str) -> dict:
    """Celery entrypoint: recalculate risk for one employee."""
    import asyncio

    coro = _recalculate(uuid.UUID(employee_id))

    # Same dispatch strategy as delivery.py: a real worker has no running
    # loop (asyncio.run is fine); eager mode inside a request's loop must
    # not block it, so hand the coroutine over and return immediately.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        task = asyncio.ensure_future(coro, loop=loop)
        task.add_done_callback(lambda _t: _t.exception() if not _t.cancelled() else None)
        return {"queued": True, "mode": "eager"}

    return asyncio.run(coro)
