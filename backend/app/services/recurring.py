"""Recurring campaign schedules (P2-3, US-15).

A recurrence policy on a campaign: weekly / monthly / quarterly with a
maximum number of runs. When a campaign completes, the scheduler creates
the next run (same template, same targets snapshot) as a new draft that
still requires approval — the approval policy is never bypassed.

US-15 AC1: manager sets recurrence weekly/monthly/quarterly + max runs.
US-15 AC2: system creates next run after completion (respecting the cap).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from enum import Enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import ActorType, AuditLog
from app.models.campaign import Campaign, CampaignStatus


class RecurrenceInterval(str, Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


# Mapping interval → days between runs
INTERVAL_DAYS: dict[RecurrenceInterval, int] = {
    RecurrenceInterval.WEEKLY: 7,
    RecurrenceInterval.MONTHLY: 30,
    RecurrenceInterval.QUARTERLY: 91,
}

MAX_RUNS_CAP = 52  # hard ceiling so a forgotten policy can't loop forever


class RecurringCampaignService:
    """Creates the next run of a recurring campaign after completion."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def schedule_next_run(
        self,
        completed_campaign: Campaign,
        recurrence: RecurrenceInterval,
        max_runs: int,
        actor_id: uuid.UUID | None = None,
    ) -> Campaign | None:
        """Create the next draft run if the cap allows. Returns None if capped.

        US-15 AC2: the new run is a DRAFT — it still needs approval before
        launch (the approval policy is never bypassed by recurrence).
        """
        max_runs = min(max_runs, MAX_RUNS_CAP)

        # Count existing runs in this series (same template + name prefix)
        series_name = completed_campaign.name
        result = await self.session.execute(
            select(Campaign).where(
                Campaign.company_id == completed_campaign.company_id,
                Campaign.template_id == completed_campaign.template_id,
                Campaign.name.like(f"{series_name}%"),
            )
        )
        existing_runs = result.scalars().all()
        if len(existing_runs) >= max_runs:
            return None  # cap reached

        next_send = self._next_send_time(completed_campaign, recurrence)

        new_campaign = Campaign(
            company_id=completed_campaign.company_id,
            department_id=completed_campaign.department_id,
            manager_id=completed_campaign.manager_id,
            template_id=completed_campaign.template_id,
            name=f"{series_name} (run {len(existing_runs) + 1})",
            description=completed_campaign.description,
            status=CampaignStatus.DRAFT,
            scheduled_send_at=next_send,
            delivery_channel=completed_campaign.delivery_channel,
            target_snapshot_json=completed_campaign.target_snapshot_json,
        )
        self.session.add(new_campaign)

        # Audit: recurrence scheduled (append-only)
        self.session.add(
            AuditLog(
                company_id=completed_campaign.company_id,
                actor_type=ActorType.SYSTEM,
                actor_id=actor_id,
                action="campaign_recurrence_scheduled",
                resource_type="campaign",
                resource_id=new_campaign.id,
                detail_json={
                    "recurrence": recurrence.value,
                    "max_runs": max_runs,
                    "run_number": len(existing_runs) + 1,
                    "parent_campaign_id": str(completed_campaign.id),
                    "next_send_at": next_send.isoformat() if next_send else None,
                },
                occurred_at=datetime.now(UTC),
            )
        )

        await self.session.flush()
        return new_campaign

    @staticmethod
    def _next_send_time(completed: Campaign, recurrence: RecurrenceInterval) -> datetime | None:
        """Next send time = original scheduled time + interval days."""
        if completed.scheduled_send_at is None:
            # No original schedule — use now + interval
            return datetime.now(UTC) + timedelta(days=INTERVAL_DAYS[recurrence])
        return completed.scheduled_send_at + timedelta(days=INTERVAL_DAYS[recurrence])


async def maybe_schedule_next(
    session: AsyncSession,
    completed_campaign: Campaign,
    actor_id: uuid.UUID | None = None,
) -> Campaign | None:
    """Called when a campaign completes. Reads recurrence settings from the
    campaign's metadata (stored in target_snapshot_json under 'recurrence').
    """
    meta = completed_campaign.target_snapshot_json or {}
    recurrence_str = meta.get("recurrence")
    max_runs = meta.get("max_runs", 4)

    if not recurrence_str:
        return None

    try:
        recurrence = RecurrenceInterval(recurrence_str)
    except ValueError:
        return None

    service = RecurringCampaignService(session)
    return await service.schedule_next_run(completed_campaign, recurrence, max_runs, actor_id)
