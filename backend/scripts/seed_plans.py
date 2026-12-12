"""Seed platform subscription plans (N12 — STUB, no payments). Idempotent."""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.services.platform_admin_service import PlatformAdminService


async def seed_plans() -> None:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        svc = PlatformAdminService(session)
        added = await svc.seed_plans()
        await session.commit()
        print(f"Seeded {added} plans." if added else "Plans already seeded.")


if __name__ == "__main__":
    asyncio.run(seed_plans())
