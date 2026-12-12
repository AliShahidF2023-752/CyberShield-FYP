"""Seed the 11 incident playbooks (N8 — Part 6.4). Idempotent + additive."""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.data.playbooks.incident_playbooks_v1 import (
    INCIDENT_CATEGORIES,
    PLAYBOOKS,
    validate_playbooks,
)
from app.models.incident import IncidentPlaybook


async def seed_playbooks() -> None:
    # Validate first.
    problems = validate_playbooks()
    if problems:
        print("Playbook validation FAILED:")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    print(f"All {len(PLAYBOOKS)} playbooks validated ({len(INCIDENT_CATEGORIES)} categories).")

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        # Idempotent: skip if playbooks already exist.
        result = await session.execute(select(IncidentPlaybook).limit(1))
        if result.scalar_one_or_none() is not None:
            print("Incident playbooks already seeded. Skipping.")
            return

        for pb in PLAYBOOKS:
            session.add(
                IncidentPlaybook(
                    category=pb["category"],
                    title=pb["title"],
                    urgency=pb["urgency"],
                    body_json=pb,
                    version=pb["version"],
                    active=True,
                )
            )
        await session.commit()
        print(f"Seeded {len(PLAYBOOKS)} incident playbooks.")


if __name__ == "__main__":
    asyncio.run(seed_playbooks())
