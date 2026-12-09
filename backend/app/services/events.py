"""Event ingestion service (M9, UC-20).

Append-only events with 5-second dedupe window per (target, event_type).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_ip
from app.models.campaign_target import CampaignTarget
from app.models.security_event import EventSource, EventType, SecurityEvent

DEDUPE_WINDOW_SECONDS = 5


class EventService:
    """Ingest behaviour events with dedupe + target status updates."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID):
        self.session = session
        self.company_id = company_id

    async def record_event(
        self,
        *,
        target_id: uuid.UUID,
        employee_id: uuid.UUID,
        event_type: EventType,
        event_source: EventSource = EventSource.SIMULATION_PAGE,
        client_ip: str | None = None,
        user_agent: str | None = None,
        latency_ms: int | None = None,
        metadata: dict | None = None,
    ) -> SecurityEvent | None:
        """
        UC-20: Record an event with 5-second dedupe.

        Dedupe: if same (target, event_type) occurred within 5 seconds,
        refresh occurred_at only — no new row (AC1).

        Returns the event (new or refreshed), or None if skipped.
        """
        now = datetime.now(UTC)

        # Check dedupe window
        cutoff = now - timedelta(seconds=DEDUPE_WINDOW_SECONDS)
        result = await self.session.execute(
            select(SecurityEvent).where(
                SecurityEvent.campaign_target_id == target_id,
                SecurityEvent.event_type == event_type,
                SecurityEvent.occurred_at >= cutoff,
            )
        )
        existing = result.scalar_one_or_none()

        if existing is not None:
            # AC1: refresh occurred_at, no new row
            existing.occurred_at = now
            await self.session.flush()
            return existing

        # Cap latency (client-sent, server-capped at 60s)
        capped_latency = min(latency_ms, 60000) if latency_ms is not None else None

        # Create new event (append-only)
        event = SecurityEvent(
            company_id=self.company_id,
            campaign_target_id=target_id,
            employee_id=employee_id,
            event_type=event_type,
            event_source=event_source,
            occurred_at=now,
            user_agent=user_agent[:255] if user_agent else None,
            ip_hash=hash_ip(client_ip) if client_ip else None,  # salted, never raw
            latency_ms=capped_latency,
            metadata_json=metadata,  # NEVER contains typed credentials (rule 4)
        )
        self.session.add(event)

        # Update target status columns
        await self._update_target_status(target_id, event_type, now)

        await self.session.flush()
        return event

    async def _update_target_status(
        self, target_id: uuid.UUID, event_type: EventType, now: datetime
    ) -> None:
        """Update campaign_target status columns based on event type."""
        result = await self.session.execute(
            select(CampaignTarget).where(
                CampaignTarget.id == target_id,
                CampaignTarget.company_id == self.company_id,
            )
        )
        target = result.scalar_one_or_none()
        if target is None:
            return

        if event_type == EventType.OPENED and target.opened_at is None:
            target.opened_at = now
        elif event_type == EventType.CLICKED:
            if target.first_clicked_at is None:
                target.first_clicked_at = now
            target.last_clicked_at = now

    async def get_events_for_target(self, target_id: uuid.UUID) -> list[SecurityEvent]:
        """Get all events for a target (for risk engine + results)."""
        result = await self.session.execute(
            select(SecurityEvent)
            .where(
                SecurityEvent.campaign_target_id == target_id,
                SecurityEvent.company_id == self.company_id,
            )
            .order_by(SecurityEvent.occurred_at.asc())
        )
        return list(result.scalars().all())
