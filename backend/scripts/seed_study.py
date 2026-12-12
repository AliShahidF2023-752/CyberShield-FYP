"""Seed a clearly-labelled SYNTHETIC demo study (N14).

This is for the UI only. It is marked is_synthetic=True and is EXCLUDED from any
results file (analyze_study.py refuses synthetic protocols). The measurements are
clearly labelled synthetic and must never be presented as real study findings.
"""

from __future__ import annotations

import asyncio
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta

sys.path.insert(0, ".")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.models.study import (
    ConsentStatus,
    StudyArm,
    StudyMeasurement,
    StudyParticipant,
    StudyProtocol,
    StudyStatus,
)

SLUG = "demo-synthetic-study"
TITLE = "Demo Synthetic Study (UI only — NOT real data)"


async def seed() -> None:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        existing = (
            await session.execute(select(StudyProtocol).where(StudyProtocol.slug == SLUG))
        ).scalar_one_or_none()
        if existing is not None:
            print("Synthetic demo study already seeded.")
            return

        protocol = StudyProtocol(
            id=uuid.uuid4(),
            title=TITLE,
            slug=SLUG,
            research_question=(
                "DEMO ONLY: can an adaptive, AI-assisted platform improve recognition, "
                "avoidance and response compared with conventional static awareness "
                "training? (This is a synthetic demo study for the UI — not real data.)"
            ),
            status=StudyStatus.ACTIVE,
            random_seed=2026,
            retention_days=14,
            is_synthetic=True,
            ethics_notes=(
                "Synthetic demo study. Marked is_synthetic=True. Excluded from any "
                "results file. Measurements below are fabricated for UI demonstration "
                "only and must never be presented as real findings."
            ),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        session.add(protocol)
        await session.flush()

        rng = random.Random(protocol.random_seed)
        n_participants = 12
        for i in range(1, n_participants + 1):
            code = f"DEMO-{i:04d}"
            arm = StudyArm.CONTROL if i % 2 == 0 else StudyArm.TREATMENT
            participant = StudyParticipant(
                id=uuid.uuid4(),
                protocol_id=protocol.id,
                participant_code=code,
                owner_user_id=None,
                arm=arm,
                consent_status=ConsentStatus.CONSENTED,
                consent_policy_version="demo-1",
                consented_at=datetime.now(UTC),
                block_number=(i % 6) + 1,
                retention_due_at=datetime.now(UTC) + timedelta(days=protocol.retention_days),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            session.add(participant)
            await session.flush()

            # Synthetic measurements (clearly labelled via the protocol flag).
            base = 50 + (arm == StudyArm.TREATMENT) * 5
            for measure, delta in (
                ("phishing_recognition_accuracy", rng.uniform(-8, 12)),
                ("social_engineering_recognition_accuracy", rng.uniform(-8, 12)),
                ("safe_decision_rate", rng.uniform(-5, 15)),
                ("incident_response_knowledge", rng.uniform(-5, 10)),
                ("completion", rng.uniform(60, 100)),
                ("satisfaction", rng.uniform(50, 95)),
                (
                    "ai_explanation_usefulness",
                    rng.uniform(40, 90) if arm == StudyArm.TREATMENT else 0,
                ),
            ):
                session.add(
                    StudyMeasurement(
                        id=uuid.uuid4(),
                        participant_id=participant.id,
                        measure=measure,
                        value=round(base + delta, 2),
                        instrument="synthetic_demo",
                        recorded_at=datetime.now(UTC),
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                    )
                )
        await session.commit()
        print(f"Seeded synthetic demo study '{SLUG}' with {n_participants} participants.")
        print("NOTE: this study is is_synthetic=True and is EXCLUDED from results.")


if __name__ == "__main__":
    asyncio.run(seed())
