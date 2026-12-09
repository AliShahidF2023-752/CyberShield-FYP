"""Risk engine recalculation task (M10).

Called after events are recorded. Runs RiskEngine.calculate() for the
affected employee and appends to risk_score_history.
"""

from __future__ import annotations

import logging
import uuid

from app.core.db import async_session_factory
from app.risk.engine import RiskEngine
from app.risk.recipient import risk_recipient_role, should_notify_managers
from app.services.notifications import send_risk_alert

logger = logging.getLogger(__name__)


async def recalculate_risk(employee_id: uuid.UUID) -> dict:
    """
    Recalculate risk for one employee and send alerts if needed.

    Returns the RiskResult as a dict for logging/testing.
    """
    async with async_session_factory() as session:
        engine = RiskEngine(session)
        result = await engine.calculate(employee_id)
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

        logger.info(
            "Risk recalc complete for %s: score=%d tier=%s flagged=%s",
            employee_id,
            result.overall_score,
            result.tier,
            result.flagged,
        )

        return {
            "employee_id": str(employee_id),
            "overall_score": result.overall_score,
            "tier": result.tier,
            "confidence": result.confidence,
            "flagged": result.flagged,
            "flag_reason": result.flag_reason,
        }
