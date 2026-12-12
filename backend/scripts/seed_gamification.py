"""Gamification seed data (N10 — Parts 5.4, 5.5).

>= 12 badges, level thresholds, and challenges. PLATFORM-scoped content.
Idempotent (skips if already seeded). Original authored content.
"""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.models.gamification import Badge, Challenge, Level

# >= 12 badges (spec 5.4: first baseline, 7-day streak, category mastery,
# first resilience journey, incident drill, etc.).
BADGES: list[dict] = [
    {"key": "first_baseline", "name": "First Steps", "description": "Completed your first baseline assessment.", "icon": "flag", "color": "#1F4E79"},
    {"key": "streak_7", "name": "Week Warrior", "description": "Maintained a 7-day learning streak.", "icon": "local_fire_department", "color": "#ea580c"},
    {"key": "streak_30", "name": "Monthly Master", "description": "Maintained a 30-day learning streak.", "icon": "whatshot", "color": "#dc2626"},
    {"key": "category_mastery", "name": "Category Master", "description": "Scored 80+ with High confidence in a learning category.", "icon": "school", "color": "#16a34a"},
    {"key": "first_journey", "name": "Journey Begins", "description": "Completed your first Threat-to-Resilience journey.", "icon": "travel_explore", "color": "#7c3aed"},
    {"key": "incident_drill", "name": "Cool Under Pressure", "description": "Completed an incident drill in the Incident Companion.", "icon": "medical_services", "color": "#0891b2"},
    {"key": "phishing_slayer", "name": "Phishing Slayer", "description": "Correctly identified 10 phishing attempts.", "icon": "verified", "color": "#16a34a"},
    {"key": "password_pro", "name": "Password Pro", "description": "Used the password strength tool and improved your habits.", "icon": "key", "color": "#d97706"},
    {"key": "checklist_complete", "name": "Locked Down", "description": "Completed an account or mobile security checklist.", "icon": "lock", "color": "#1F4E79"},
    {"key": "privacy_aware", "name": "Privacy Aware", "description": "Completed the privacy assessment.", "icon": "privacy_tip", "color": "#0d9488"},
    {"key": "first_certificate", "name": "Certified", "description": "Earned your first certificate.", "icon": "workspace_premium", "color": "#ca8a04"},
    {"key": "top_learner", "name": "Top Learner", "description": "Reached level 5.", "icon": "emoji_events", "color": "#eab308"},
    {"key": "reporter", "name": "Good Reporter", "description": "Reported a real suspicious item through the engine.", "icon": "report", "color": "#dc2626"},
    {"key": "scenario_ace", "name": "Scenario Ace", "description": "Made correct decisions in 5 harder scenarios.", "icon": "psychology", "color": "#7c3aed"},
]

# Levels derive from lifetime points with thresholds in data (spec 5.4).
LEVELS: list[dict] = [
    {"level_number": 1, "name": "Novice", "threshold_points": 0},
    {"level_number": 2, "name": "Apprentice", "threshold_points": 100},
    {"level_number": 3, "name": "Practitioner", "threshold_points": 300},
    {"level_number": 4, "name": "Specialist", "threshold_points": 600},
    {"level_number": 5, "name": "Expert", "threshold_points": 1000},
    {"level_number": 6, "name": "Guardian", "threshold_points": 1600},
    {"level_number": 7, "name": "Champion", "threshold_points": 2400},
]

# Challenges (spec 5.4).
CHALLENGES: list[dict] = [
    {"key": "complete_5_lessons", "name": "Learning Streak Starter", "description": "Complete 5 lessons.", "criteria_json": {"type": "complete_lessons", "count": 5}, "reward_points": 50},
    {"key": "use_3_tools", "name": "Toolbox Tour", "description": "Use 3 different Defense Toolkit tools.", "criteria_json": {"type": "use_tools", "count": 3}, "reward_points": 40},
    {"key": "complete_journey", "name": "First Journey", "description": "Complete one Threat-to-Resilience journey.", "criteria_json": {"type": "complete_journey", "count": 1}, "reward_points": 60},
    {"key": "start_incident", "name": "Incident Ready", "description": "Start and complete an incident workflow.", "criteria_json": {"type": "complete_incident", "count": 1}, "reward_points": 50},
]


async def seed_gamification() -> None:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        # Badges (idempotent).
        result = await session.execute(select(Badge).limit(1))
        if result.scalar_one_or_none() is None:
            for b in BADGES:
                session.add(Badge(**b, active=True))
            print(f"Seeded {len(BADGES)} badges.")
        else:
            print("Badges already seeded.")

        # Levels (idempotent).
        result = await session.execute(select(Level).limit(1))
        if result.scalar_one_or_none() is None:
            for lv in LEVELS:
                session.add(Level(**lv))
            print(f"Seeded {len(LEVELS)} levels.")
        else:
            print("Levels already seeded.")

        # Challenges (idempotent).
        result = await session.execute(select(Challenge).limit(1))
        if result.scalar_one_or_none() is None:
            for c in CHALLENGES:
                session.add(Challenge(**c, active=True))
            print(f"Seeded {len(CHALLENGES)} challenges.")
        else:
            print("Challenges already seeded.")

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_gamification())
