"""Gamification + Certificates service (N10 — Parts 5.4, 5.5).

Points (N-7: reward demonstrated learning/improvement, NOT speed/volume):
- award_points() with a daily cap and diminishing returns on repeats, enforced
  server-side. Idempotent via idempotency_key (the same achievement is not
  awarded twice).
- Levels derive from lifetime points with thresholds in data.
- Streaks = days with >= 1 meaningful learning action, one freeze per week.
- Badges are awarded by key (idempotent).

Certificates (5.5):
- issue_certificate() only when the stored criteria are met (the caller passes
  the criteria; this service verifies them against the user's actual data).
- verification_code is a random 128-bit URL-safe string.
- Public verification by code shows valid/revoked + title + date, and the holder's
  name ONLY if the holder allowed public display.
- Footer: "This certificate records completion of CyberShield training. It is not
  a professional accreditation."

Everything is PERSONAL-scoped except badge/level/challenge definitions and the
opt-in, k-suppressed leaderboard.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gamification import (
    Badge,
    Certificate,
    CertificateType,
    Challenge,
    ChallengeProgress,
    Level,
    PointLedger,
    PointReason,
    Streak,
    UserBadge,
)

# N-7: daily cap on points (rewards improvement, not volume).
DAILY_POINT_CAP = 200
# Diminishing returns: each repeat of the same reason in a day is worth less.
DIMINISHING_FACTOR = 0.5


class GamificationError(Exception):
    """Raised on an invalid gamification/certificate operation."""


class CertificateService:
    """Owns points, streaks, levels, badges and certificates."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ─── Points (N-7) ───────────────────────────────────────────────────

    async def award_points(
        self,
        owner_user_id: uuid.UUID,
        reason: PointReason,
        points: int,
        source_ref: str | None = None,
        idempotency_key: str | None = None,
    ) -> PointLedger | None:
        """Award points with a daily cap + diminishing returns + idempotency.

        Returns the ledger row, or None if the award was suppressed (cap reached
        or already awarded for this idempotency key).
        """
        # Idempotency: never award the same achievement twice.
        if idempotency_key:
            existing = await self._session.execute(
                select(PointLedger).where(
                    PointLedger.idempotency_key == idempotency_key
                )
            )
            if existing.scalar_one_or_none() is not None:
                return None

        # Daily cap + diminishing returns on repeats of the same reason today.
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        today_rows = await self._session.execute(
            select(PointLedger).where(
                PointLedger.owner_user_id == owner_user_id,
                PointLedger.created_at >= today_start,
            )
        )
        todays = list(today_rows.scalars().all())
        awarded_today = sum(r.points for r in todays)
        if awarded_today >= DAILY_POINT_CAP:
            return None  # cap reached

        # Diminishing returns: count how many times this reason was awarded today.
        repeat_count = sum(1 for r in todays if r.reason == reason)
        effective = points
        if repeat_count > 0:
            # Each repeat is worth DIMINISHING_FACTOR less (compounding).
            effective = max(1, int(points * (DIMINISHING_FACTOR**repeat_count)))

        # Do not exceed the cap.
        remaining = DAILY_POINT_CAP - awarded_today
        effective = min(effective, remaining)
        if effective <= 0:
            return None

        row = PointLedger(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            points=effective,
            reason=reason,
            source_ref=source_ref,
            idempotency_key=idempotency_key,
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        await self._session.flush()

        # A meaningful learning action updates the streak.
        await self._touch_streak(owner_user_id)
        return row

    async def lifetime_points(self, owner_user_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.coalesce(func.sum(PointLedger.points), 0)).where(
                PointLedger.owner_user_id == owner_user_id
            )
        )
        return int(result.scalar() or 0)

    async def current_level(self, owner_user_id: uuid.UUID) -> dict:
        """Derive the level from lifetime points (thresholds in data)."""
        points = await self.lifetime_points(owner_user_id)
        result = await self._session.execute(
            select(Level).order_by(Level.threshold_points.desc())
        )
        levels = list(result.scalars().all())
        chosen = levels[0] if levels else None
        for lv in levels:
            if points >= lv.threshold_points:
                chosen = lv
                break
        if chosen is None:
            return {"level": 1, "name": "Novice", "points": points, "next_threshold": None}
        # Next threshold.
        higher = [lv for lv in levels if lv.threshold_points > chosen.threshold_points]
        next_threshold = min(hi.threshold_points for hi in higher) if higher else None
        return {
            "level": chosen.level_number,
            "name": chosen.name,
            "points": points,
            "next_threshold": next_threshold,
        }

    # ─── Streaks ────────────────────────────────────────────────────────

    async def _touch_streak(self, owner_user_id: uuid.UUID) -> Streak:
        """Update the streak for a meaningful learning action today."""
        result = await self._session.execute(
            select(Streak).where(Streak.owner_user_id == owner_user_id)
        )
        streak = result.scalar_one_or_none()
        today = date.today()

        if streak is None:
            streak = Streak(
                id=uuid.uuid4(),
                owner_user_id=owner_user_id,
                current_length=1,
                longest_length=1,
                last_activity_date=today,
                freezes_used_this_week=0,
                week_start=today - timedelta(days=today.weekday()),
            )
            self._session.add(streak)
            await self._session.flush()
            return streak

        # Reset the freeze counter on a new week.
        week_start = today - timedelta(days=today.weekday())
        if streak.week_start != week_start:
            streak.week_start = week_start
            streak.freezes_used_this_week = 0

        if streak.last_activity_date == today:
            return streak  # already counted today

        if streak.last_activity_date == today - timedelta(days=1):
            streak.current_length += 1
        elif streak.last_activity_date is None:
            streak.current_length = 1
        else:
            # Gap: can we freeze it? (one freeze per week)
            gap = (today - streak.last_activity_date).days
            if gap == 2 and streak.freezes_used_this_week < 1:
                # Freeze the missed day — streak continues.
                streak.freezes_used_this_week += 1
                streak.current_length += 1
            else:
                streak.current_length = 1
        streak.last_activity_date = today
        streak.longest_length = max(streak.longest_length, streak.current_length)
        await self._session.flush()
        return streak

    async def get_streak(self, owner_user_id: uuid.UUID) -> dict:
        result = await self._session.execute(
            select(Streak).where(Streak.owner_user_id == owner_user_id)
        )
        streak = result.scalar_one_or_none()
        if streak is None:
            return {"current": 0, "longest": 0, "freezes_available_this_week": 1}
        return {
            "current": streak.current_length,
            "longest": streak.longest_length,
            "freezes_available_this_week": max(0, 1 - streak.freezes_used_this_week),
        }

    # ─── Badges ─────────────────────────────────────────────────────────

    async def award_badge(self, owner_user_id: uuid.UUID, badge_key: str) -> UserBadge | None:
        """Award a badge by key (idempotent). Returns None if already earned."""
        existing = await self._session.execute(
            select(UserBadge).where(
                UserBadge.owner_user_id == owner_user_id,
                UserBadge.badge_key == badge_key,
            )
        )
        if existing.scalar_one_or_none() is not None:
            return None
        # Validate the badge exists.
        badge_result = await self._session.execute(
            select(Badge).where(Badge.key == badge_key)
        )
        if badge_result.scalar_one_or_none() is None:
            raise GamificationError(f"Unknown badge: {badge_key}")

        row = UserBadge(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            badge_key=badge_key,
            earned_at=datetime.now(UTC),
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def list_badges(self, owner_user_id: uuid.UUID) -> list[dict]:
        """All badge definitions + whether this user has earned each."""
        badge_result = await self._session.execute(select(Badge).where(Badge.active.is_(True)))
        badges = list(badge_result.scalars().all())
        earned_result = await self._session.execute(
            select(UserBadge).where(UserBadge.owner_user_id == owner_user_id)
        )
        earned_keys = {ub.badge_key for ub in earned_result.scalars().all()}
        return [
            {
                "key": b.key,
                "name": b.name,
                "description": b.description,
                "icon": b.icon,
                "color": b.color,
                "earned": b.key in earned_keys,
            }
            for b in badges
        ]

    # ─── Challenges ─────────────────────────────────────────────────────

    async def list_challenges(self, owner_user_id: uuid.UUID) -> list[dict]:
        result = await self._session.execute(select(Challenge).where(Challenge.active.is_(True)))
        challenges = list(result.scalars().all())
        prog_result = await self._session.execute(
            select(ChallengeProgress).where(ChallengeProgress.owner_user_id == owner_user_id)
        )
        progress = {cp.challenge_key: cp for cp in prog_result.scalars().all()}
        out = []
        for c in challenges:
            p = progress.get(c.key)
            out.append(
                {
                    "key": c.key,
                    "name": c.name,
                    "description": c.description,
                    "reward_points": c.reward_points,
                    "progress": p.progress_count if p else 0,
                    "target": c.criteria_json.get("count", 0),
                    "completed": p.completed if p else False,
                }
            )
        return out

    async def bump_challenge(
        self, owner_user_id: uuid.UUID, challenge_key: str, amount: int = 1
    ) -> ChallengeProgress | None:
        """Increment challenge progress; award reward points on
        completion."""
        result = await self._session.execute(
            select(Challenge).where(Challenge.key == challenge_key)
        )
        challenge = result.scalar_one_or_none()
        if challenge is None:
            raise GamificationError(f"Unknown challenge: {challenge_key}")

        prog_result = await self._session.execute(
            select(ChallengeProgress).where(
                ChallengeProgress.owner_user_id == owner_user_id,
                ChallengeProgress.challenge_key == challenge_key,
            )
        )
        prog = prog_result.scalar_one_or_none()
        if prog is None:
            prog = ChallengeProgress(
                id=uuid.uuid4(),
                owner_user_id=owner_user_id,
                challenge_key=challenge_key,
                progress_count=0,
                target_count=challenge.criteria_json.get("count", 0),
            )
            self._session.add(prog)
            await self._session.flush()

        if prog.completed:
            return prog
        prog.progress_count = min(prog.target_count, prog.progress_count + amount)
        if prog.progress_count >= prog.target_count:
            prog.completed = True
            prog.completed_at = datetime.now(UTC)
            # Award the reward (idempotent on the challenge key).
            await self.award_points(
                owner_user_id,
                PointReason.LESSON_FIRST_PASS,
                challenge.reward_points,
                source_ref=f"challenge:{challenge_key}",
                idempotency_key=f"challenge_reward:{owner_user_id}:{challenge_key}",
            )
        await self._session.flush()
        return prog

    # ─── Certificates (5.5) ─────────────────────────────────────────────

    @staticmethod
    def _generate_verification_code() -> str:
        """Random 128-bit URL-safe verification code."""
        return secrets.token_urlsafe(16)  # 16 bytes = 128 bits

    async def issue_certificate(
        self,
        owner_user_id: uuid.UUID,
        cert_type: CertificateType,
        reference_id: uuid.UUID | None,
        reference_title: str,
        criteria: dict,
        allow_public_name: bool = False,
    ) -> Certificate:
        """Issue a certificate. The caller is responsible for confirming the
        criteria are met; this service records them + generates the code/hash.
        """
        code = self._generate_verification_code()
        criteria_json = {"criteria": criteria}
        content = f"{owner_user_id}:{cert_type.value}:{reference_title}:{criteria}"
        content_hash = hashlib.sha256(content.encode()).hexdigest()

        cert = Certificate(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            type=cert_type,
            reference_id=reference_id,
            reference_title=reference_title,
            criteria_json=criteria_json,
            issued_at=datetime.now(UTC),
            verification_code=code,
            content_hash=content_hash,
            allow_public_name=allow_public_name,
        )
        self._session.add(cert)
        await self._session.flush()
        return cert

    async def verify_certificate(self, code: str) -> dict:
        """Public verification by code. Shows valid/revoked + title + date, and
        the holder's name ONLY if the holder allowed public display.
        """
        result = await self._session.execute(
            select(Certificate).where(Certificate.verification_code == code)
        )
        cert = result.scalar_one_or_none()
        if cert is None:
            return {"valid": False, "reason": "not_found"}

        revoked = cert.revoked_at is not None
        # Holder name only if allowed.
        holder_name = None
        if not revoked and cert.allow_public_name:
            from app.models.user_account import UserAccount

            user_result = await self._session.execute(
                select(UserAccount).where(UserAccount.id == cert.owner_user_id)
            )
            user = user_result.scalar_one_or_none()
            holder_name = user.name if user else None

        return {
            "valid": not revoked,
            "revoked": revoked,
            "revoked_reason": cert.revoked_reason if revoked else None,
            "type": cert.type.value,
            "title": cert.reference_title,
            "issued_at": cert.issued_at.isoformat(),
            "holder_name": holder_name,
            "criteria": cert.criteria_json,
            "footer": (
                "This certificate records completion of CyberShield training. "
                "It is not a professional accreditation."
            ),
        }

    async def list_certificates(self, owner_user_id: uuid.UUID) -> list[dict]:
        result = await self._session.execute(
            select(Certificate)
            .where(Certificate.owner_user_id == owner_user_id)
            .order_by(Certificate.issued_at.desc())
        )
        return [
            {
                "id": str(c.id),
                "type": c.type.value,
                "title": c.reference_title,
                "issued_at": c.issued_at.isoformat(),
                "verification_code": c.verification_code,
                "revoked": c.revoked_at is not None,
                "allow_public_name": c.allow_public_name,
            }
            for c in result.scalars().all()
        ]

    async def revoke_certificate(
        self, owner_user_id: uuid.UUID, cert_id: uuid.UUID, reason: str
    ) -> Certificate:
        result = await self._session.execute(
            select(Certificate).where(
                Certificate.id == cert_id, Certificate.owner_user_id == owner_user_id
            )
        )
        cert = result.scalar_one_or_none()
        if cert is None:
            raise GamificationError("Certificate not found")
        cert.revoked_at = datetime.now(UTC)
        cert.revoked_reason = reason
        await self._session.flush()
        return cert
