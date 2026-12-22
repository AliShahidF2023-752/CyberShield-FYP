"""Legacy risk-engine -> Twin evidence backfill (direction update N4 — Part 4.3).

Idempotent: converts each legacy SecurityEvent into twin_evidence rows via the
EvidenceService mapping, skipping events already converted (tracked by
source_id = the legacy event id). Run after N4 migration:

    python -m scripts.backfill_twin_evidence
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.core.db import async_session_factory
from app.models.security_event import SecurityEvent
from app.models.twin import EvidenceSource, TwinEvidence
from app.risk.constants import EVENT_DIMENSION
from app.services.evidence import (
    EvidenceService,
    legacy_event_to_evidence_kwargs,
)


async def backfill() -> None:
    async with async_session_factory() as session:
        evidence_svc = EvidenceService(session)

        # Idempotency: set of legacy event ids already converted.
        already = set()
        result = await session.execute(
            select(TwinEvidence.source_id).where(
                TwinEvidence.source_type == EvidenceSource.LEGACY_RISK_EVENT,
                TwinEvidence.source_id.isnot(None),
            )
        )
        for (sid,) in result.all():
            if sid is not None:
                already.add(sid)

        # Map legacy employee -> user_account (legacy events key on employee_id;
        # the Twin keys on owner_user_id). Join through employees.user_id.
        from app.models.employee import Employee

        emp_result = await session.execute(select(Employee.id, Employee.user_id))
        emp_to_user = {eid: uid for eid, uid in emp_result.all() if uid is not None}

        events_result = await session.execute(select(SecurityEvent))
        converted = 0
        skipped_no_user = 0
        for ev in events_result.scalars():
            if ev.id in already:
                continue
            event_type = ev.event_type.value
            legacy_dim = EVENT_DIMENSION.get(event_type)
            if legacy_dim is None:
                continue  # not a scoring event

            user_id = emp_to_user.get(ev.employee_id)
            if user_id is None:
                skipped_no_user += 1
                continue

            kwargs_list = legacy_event_to_evidence_kwargs(
                event_type, legacy_dim, ev.occurred_at, company_id=ev.company_id
            )
            for kw in kwargs_list:
                await evidence_svc.record(
                    owner_user_id=user_id,
                    source_id=ev.id,  # idempotency key
                    **kw,
                )
                converted += 1

        await session.commit()
        print(
            f"Backfill complete: {converted} evidence rows created from legacy events "
            f"({skipped_no_user} events skipped — employee has no linked user account)."
        )


def main() -> None:
    asyncio.run(backfill())


if __name__ == "__main__":
    main()
