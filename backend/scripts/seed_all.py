"""Unified idempotent demo seed runner (M1-M16 + N1-N16).

Runs every CyberShield seed script in dependency order, syncs global identity
(users + memberships + company_settings), ingests the platform RAG knowledge
base (UUID(int=0)) for personal-context users, and creates initial Twin snapshots
from backfilled legacy evidence so all portals render rich data out of the box.

Usage:
    cd backend && PYTHONPATH=. .venv/bin/python scripts/seed_all.py
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select

from app.core.db import async_session_factory
from app.models.company import Company
from app.models.company_settings import CompanySettings
from app.models.identity import (
    LegacyUserMap,
    Membership,
    MembershipRole,
    MembershipStatus,
    PlatformRole,
    PlatformRoleRow,
    User,
    UserStatus,
)
from app.models.twin import TwinEvidence, TwinSnapshot
from app.models.user_account import UserAccount, UserRole
from app.services import twin as twin_service


async def sync_identity_and_settings() -> None:
    """Ensure every seeded UserAccount has a matching User, Membership, and CompanySettings."""
    async with async_session_factory() as session:
        # 1. Ensure every company has a current CompanySettings row.
        companies = (await session.execute(select(Company))).scalars().all()
        for comp in companies:
            existing_settings = (
                await session.execute(
                    select(CompanySettings).where(
                        CompanySettings.company_id == comp.id,
                        CompanySettings.is_current.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if existing_settings is None:
                session.add(
                    CompanySettings(
                        company_id=comp.id,
                        version=1,
                        is_current=True,
                        members_visibility="manager_individual",
                        k_threshold=5,
                    )
                )

        # 2. Mirror UserAccount -> User + Membership (skipping SUPER_ADMIN membership).
        accounts = (await session.execute(select(UserAccount))).scalars().all()
        role_map = {
            UserRole.COMPANY_ADMIN: MembershipRole.COMPANY_ADMIN,
            UserRole.DEPARTMENT_MANAGER: MembershipRole.DEPARTMENT_MANAGER,
            UserRole.TEAM_MANAGER: MembershipRole.TEAM_MANAGER,
            UserRole.EMPLOYEE: MembershipRole.EMPLOYEE,
        }
        created_users = 0
        created_memberships = 0
        now = datetime.now(UTC)

        for acct in accounts:
            u = (
                await session.execute(select(User).where(User.email_lower == acct.email.lower()))
            ).scalar_one_or_none()
            if u is None:
                u = User(
                    id=acct.id,
                    email=acct.email,
                    email_lower=acct.email.lower(),
                    display_name=acct.name,
                    password_hash=acct.password_hash,
                    status=UserStatus.ACTIVE if acct.active else UserStatus.SUSPENDED,
                    email_verified_at=now,
                )
                session.add(u)
                await session.flush()
                created_users += 1

            # Ensure legacy_user_map exists.
            lum = (
                await session.execute(
                    select(LegacyUserMap).where(LegacyUserMap.legacy_user_account_id == acct.id)
                )
            ).scalar_one_or_none()
            if lum is None:
                session.add(LegacyUserMap(legacy_user_account_id=acct.id, user_id=u.id))

            if acct.role == UserRole.SUPER_ADMIN:
                pr = (
                    await session.execute(
                        select(PlatformRoleRow).where(PlatformRoleRow.user_id == u.id)
                    )
                ).scalar_one_or_none()
                if pr is None:
                    session.add(PlatformRoleRow(user_id=u.id, role=PlatformRole.SUPER_ADMIN))

            m_role = role_map.get(acct.role)
            if m_role is not None and acct.company_id != uuid.UUID(int=0):
                existing_m = (
                    await session.execute(
                        select(Membership).where(
                            Membership.user_id == u.id,
                            Membership.company_id == acct.company_id,
                        )
                    )
                ).scalar_one_or_none()
                if existing_m is None:
                    session.add(
                        Membership(
                            user_id=u.id,
                            company_id=acct.company_id,
                            role=m_role,
                            department_id=acct.department_id,
                            status=MembershipStatus.ACTIVE,
                            consent_policy_version="v1",
                            consent_recorded_at=now,
                            joined_at=now,
                        )
                    )
                    created_memberships += 1

        # 3. Ingest platform KB under sentinel UUID(int=0) for personal-context assistant.
        kb_dir = Path(__file__).parent.parent / "data" / "kb"
        if kb_dir.exists():
            from sqlalchemy import text

            kb_count = (
                await session.execute(
                    text("SELECT count(*) FROM document_embeddings WHERE company_id = :cid"),
                    {"cid": str(uuid.UUID(int=0))},
                )
            ).scalar_one()
            if kb_count == 0:
                from app.rag.ingest import ingest_directory

                await ingest_directory(session, uuid.UUID(int=0), kb_dir)
                print("Ingested platform KB for personal-context assistant.")

        await session.commit()
        print(
            f"Identity sync complete: +{created_users} users, +{created_memberships} memberships."
        )


async def ensure_twin_snapshots() -> None:
    """Create initial TwinSnapshot rows per (user, origin) that has evidence.

    Personal and org-context profiles are separate: each origin gets its own
    scoped computation + snapshot, and an existing snapshot of one origin does
    not suppress creating the other.
    """
    from app.models.twin import normalize_origin, org_origin

    async with async_session_factory() as session:
        pairs = (await session.execute(select(TwinEvidence.owner_user_id, TwinEvidence.origin).distinct())).all()
        created = 0
        for uid, origin in pairs:
            if origin == "org":
                # Pre-migration rows: attribute via the owner's company.
                company_id = (
                    await session.execute(
                        select(UserAccount.company_id).where(UserAccount.id == uid)
                    )
                ).scalar_one_or_none()
                if company_id is None:
                    continue
                origin = org_origin(company_id)
            else:
                origin = normalize_origin(origin)
            existing = (
                await session.execute(
                    select(TwinSnapshot)
                    .where(TwinSnapshot.owner_user_id == uid, TwinSnapshot.origin == origin)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue
            profile = await twin_service.compute_twin(session, uid, origin=origin)
            await twin_service.record_snapshot(
                session, uid, profile, reason="initial_seed_backfill", origin=origin
            )
            created += 1
        await session.commit()
        print(f"Twin snapshots ensured: +{created} snapshots created.")


async def run_all() -> None:
    from scripts.backfill_twin_evidence import backfill
    from scripts.create_super_admin import create_super_admin
    from scripts.seed import seed as seed_core
    from scripts.seed_assessments import seed_assessments
    from scripts.seed_campaigns import seed_campaigns
    from scripts.seed_gamification import seed_gamification
    from scripts.seed_incidents import seed_playbooks
    from scripts.seed_learning import _run_all as seed_learning_all
    from scripts.seed_plans import seed_plans
    from scripts.seed_scenarios import seed_scenarios
    from scripts.seed_study import seed as seed_study_demo

    await seed_core()
    await create_super_admin()
    await sync_identity_and_settings()
    await seed_campaigns()
    await seed_learning_all()
    await seed_assessments()
    await seed_scenarios()
    await seed_playbooks()
    await seed_gamification()
    await seed_plans()
    await backfill()
    await ensure_twin_snapshots()
    await seed_study_demo()
    print("=== All CyberShield demo data seeded cleanly ===")


if __name__ == "__main__":
    asyncio.run(run_all())
