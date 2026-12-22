"""Platform administration service (N12 — Part 6.7).

Subscription stub (plans, no payments), AI configuration (provider/endpoints/models/
connection test/feature flags), security settings, content review workflow, and
platform analytics (aggregates only — no personal data).

Super-admin only. Never exposes personal or org-private data.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import QuestionBank, QuestionStatus
from app.models.company import Company
from app.models.gamification import Certificate
from app.models.incident import IncidentPlaybook, IncidentReport
from app.models.learning import ContentStatus, Course, LearningPath, Lesson
from app.models.platform_admin import (
    ContentReviewItem,
    PlanTier,
    PlatformAIConfig,
    PlatformPlan,
    PlatformSecuritySettings,
    PlatformSubscription,
    ReviewItemType,
    ReviewStatus,
    SubscriptionStatus,
)
from app.models.scenario import ScenarioDefinition, ScenarioStatus
from app.models.user_account import UserAccount

# Default plans (seeded). price_per_seat is informational; no payment is taken.
DEFAULT_PLANS: list[dict] = [
    {
        "tier": PlanTier.FREE,
        "name": "Free",
        "price_per_seat": 0,
        "max_members": 10,
        "features_json": {"assistant": True, "analysers": True, "twin": False},
    },
    {
        "tier": PlanTier.STARTER,
        "name": "Starter",
        "price_per_seat": 5,
        "max_members": 50,
        "features_json": {"assistant": True, "analysers": True, "twin": True},
    },
    {
        "tier": PlanTier.PROFESSIONAL,
        "name": "Professional",
        "price_per_seat": 12,
        "max_members": 200,
        "features_json": {"assistant": True, "analysers": True, "twin": True, "scenarios": True},
    },
    {
        "tier": PlanTier.ENTERPRISE,
        "name": "Enterprise",
        "price_per_seat": 0,
        "max_members": None,
        "features_json": {
            "assistant": True,
            "analysers": True,
            "twin": True,
            "scenarios": True,
            "sso": True,
        },
    },
]


class PlatformAdminError(Exception):
    """Raised on an invalid platform-admin operation."""


class PlatformAdminService:
    """Owns platform plans/subscriptions, AI config, security settings, review."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ─── Plans (STUB) ───────────────────────────────────────────────────

    async def seed_plans(self) -> int:
        """Seed the default plans (idempotent). Returns count added."""
        result = await self._session.execute(select(PlatformPlan).limit(1))
        if result.scalar_one_or_none() is not None:
            return 0
        for p in DEFAULT_PLANS:
            self._session.add(PlatformPlan(**p, active=True))
        await self._session.flush()
        return len(DEFAULT_PLANS)

    async def list_plans(self) -> list[dict]:
        result = await self._session.execute(
            select(PlatformPlan)
            .where(PlatformPlan.active.is_(True))
            .order_by(PlatformPlan.price_per_seat)
        )
        return [
            {
                "id": str(p.id),
                "tier": p.tier.value,
                "name": p.name,
                "price_per_seat": p.price_per_seat,
                "max_members": p.max_members,
                "features": p.features_json,
            }
            for p in result.scalars().all()
        ]

    async def subscribe_company(
        self, company_id: uuid.UUID, tier: PlanTier, seats: int
    ) -> PlatformSubscription:
        """Subscribe a company to a plan (STUB — no payment)."""
        plan_result = await self._session.execute(
            select(PlatformPlan).where(PlatformPlan.tier == tier, PlatformPlan.active.is_(True))
        )
        plan = plan_result.scalar_one_or_none()
        if plan is None:
            raise PlatformAdminError(f"Unknown or inactive plan: {tier.value}")

        # Enforce max_members (None = unlimited).
        if plan.max_members is not None and seats > plan.max_members:
            raise PlatformAdminError(
                f"Seats ({seats}) exceed the {plan.name} plan limit ({plan.max_members})"
            )

        existing = await self._session.execute(
            select(PlatformSubscription).where(PlatformSubscription.company_id == company_id)
        )
        sub = existing.scalar_one_or_none()
        if sub is None:
            sub = PlatformSubscription(
                id=uuid.uuid4(),
                company_id=company_id,
                plan_id=plan.id,
                status=SubscriptionStatus.ACTIVE,
                seats=seats,
                started_at=datetime.now(UTC),
            )
            self._session.add(sub)
        else:
            sub.plan_id = plan.id
            sub.seats = seats
            sub.status = SubscriptionStatus.ACTIVE
        await self._session.flush()
        return sub

    async def get_subscription(self, company_id: uuid.UUID) -> dict | None:
        result = await self._session.execute(
            select(PlatformSubscription, PlatformPlan)
            .join(PlatformPlan, PlatformSubscription.plan_id == PlatformPlan.id)
            .where(PlatformSubscription.company_id == company_id)
        )
        row = result.first()
        if row is None:
            return None
        sub, plan = row
        return {
            "plan": plan.name,
            "tier": plan.tier.value,
            "status": sub.status.value,
            "seats": sub.seats,
            "started_at": sub.started_at.isoformat() if sub.started_at else None,
        }

    # ─── AI configuration ───────────────────────────────────────────────

    async def get_ai_config(self) -> dict:
        result = await self._session.execute(select(PlatformAIConfig).limit(1))
        config = result.scalar_one_or_none()
        if config is None:
            config = PlatformAIConfig(id=uuid.uuid4())
            self._session.add(config)
            await self._session.flush()
        return {
            "provider": config.provider,
            "base_url": config.base_url,
            "chat_model": config.chat_model,
            "embed_model": config.embed_model,
            "feature_flags": config.feature_flags,
            "last_connection_ok": config.last_connection_ok,
            "last_connection_at": (
                config.last_connection_at.isoformat() if config.last_connection_at else None
            ),
            "last_connection_error": config.last_connection_error,
        }

    async def update_ai_config(
        self,
        provider: str | None = None,
        base_url: str | None = None,
        chat_model: str | None = None,
        embed_model: str | None = None,
        feature_flags: dict | None = None,
    ) -> dict:
        result = await self._session.execute(select(PlatformAIConfig).limit(1))
        config = result.scalar_one_or_none()
        if config is None:
            config = PlatformAIConfig(id=uuid.uuid4())
            self._session.add(config)
            await self._session.flush()
        if provider is not None:
            if provider not in ("openai_compatible", "ollama"):
                raise PlatformAdminError("Provider must be 'openai_compatible' or 'ollama'")
            config.provider = provider
        if base_url is not None:
            config.base_url = base_url
        if chat_model is not None:
            config.chat_model = chat_model
        if embed_model is not None:
            config.embed_model = embed_model
        if feature_flags is not None:
            config.feature_flags = feature_flags
        await self._session.flush()
        return await self.get_ai_config()

    async def test_ai_connection(self) -> dict:
        """Test the configured AI provider connection. Never blocks the app when
        down (N-3): returns ok:false with the error instead of raising."""
        config_result = await self._session.execute(select(PlatformAIConfig).limit(1))
        config = config_result.scalar_one_or_none()
        if config is None:
            return {"ok": False, "error": "No AI configuration"}

        ok = False
        error = None
        try:
            import urllib.request
            from urllib.parse import urlparse

            # Probe the base URL (Ollama /api/tags or OpenAI-compatible /v1/models).
            # Restrict to http/https only (never file:/ or custom schemes).
            from app.core.config import get_settings

            url = config.base_url.rstrip("/")
            if config.provider == "ollama":
                url += "/api/tags"
            else:
                if not url.endswith("/v1"):
                    url += "/v1"
                url += "/models"
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                raise PlatformAdminError("AI base_url must be an http(s) URL")
            headers = {}
            settings = get_settings()
            if config.provider != "ollama" and settings.llm_api_key:
                headers["Authorization"] = f"Bearer {settings.llm_api_key}"
            req = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:  # nosec B310 — scheme validated above
                ok = resp.status == 200
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"

        config.last_connection_ok = ok
        config.last_connection_at = datetime.now(UTC)
        config.last_connection_error = error
        await self._session.flush()
        return {"ok": ok, "error": error, "provider": config.provider, "base_url": config.base_url}

    # ─── Security settings ──────────────────────────────────────────────

    async def get_security_settings(self) -> dict:
        result = await self._session.execute(select(PlatformSecuritySettings).limit(1))
        settings = result.scalar_one_or_none()
        if settings is None:
            settings = PlatformSecuritySettings(id=uuid.uuid4())
            self._session.add(settings)
            await self._session.flush()
        return {
            "allow_individual_registration": settings.allow_individual_registration,
            "require_email_verification": settings.require_email_verification,
            "mfa_required_for_admins": settings.mfa_required_for_admins,
            "rate_limit_per_minute": settings.rate_limit_per_minute,
            "external_lookups_default": settings.external_lookups_default,
        }

    async def update_security_settings(self, **updates: object) -> dict:
        result = await self._session.execute(select(PlatformSecuritySettings).limit(1))
        settings = result.scalar_one_or_none()
        if settings is None:
            settings = PlatformSecuritySettings(id=uuid.uuid4())
            self._session.add(settings)
            await self._session.flush()
        for key, value in updates.items():
            if value is not None and hasattr(settings, key):
                setattr(settings, key, value)
        await self._session.flush()
        return await self.get_security_settings()

    # ─── Content review workflow ────────────────────────────────────────

    async def submit_for_review(
        self, item_type: ReviewItemType, content_id: uuid.UUID, title: str, submitted_by: str
    ) -> ContentReviewItem:
        item = ContentReviewItem(
            id=uuid.uuid4(),
            item_type=item_type,
            content_id=content_id,
            title=title,
            status=ReviewStatus.PENDING,
            submitted_by=submitted_by,
        )
        self._session.add(item)
        await self._session.flush()
        return item

    async def list_review_queue(self, status: ReviewStatus | None = None) -> list[dict]:
        q = select(ContentReviewItem).order_by(ContentReviewItem.created_at.desc())
        if status is not None:
            q = q.where(ContentReviewItem.status == status)
        result = await self._session.execute(q)
        return [
            {
                "id": str(i.id),
                "item_type": i.item_type.value,
                "content_id": str(i.content_id),
                "title": i.title,
                "status": i.status.value,
                "submitted_by": i.submitted_by,
                "reviewed_by": i.reviewed_by,
                "review_note": i.review_note,
                "reviewed_at": i.reviewed_at.isoformat() if i.reviewed_at else None,
            }
            for i in result.scalars().all()
        ]

    async def review_item(
        self, item_id: uuid.UUID, status: ReviewStatus, reviewed_by: str, note: str | None = None
    ) -> ContentReviewItem:
        result = await self._session.execute(
            select(ContentReviewItem).where(ContentReviewItem.id == item_id)
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise PlatformAdminError("Review item not found")
        item.status = status
        item.reviewed_by = reviewed_by
        item.review_note = note
        item.reviewed_at = datetime.now(UTC)
        if status == ReviewStatus.APPROVED:
            await self._publish_approved_content(item)
        await self._session.flush()
        return item

    async def _publish_approved_content(self, item: ContentReviewItem) -> None:
        """Publish the reviewed content when its review item is approved.

        Draft/in-review content stays hidden from learners until this runs.
        Missing targets are tolerated (review queue items may reference content
        that was removed or created elsewhere).
        """
        content_id = item.content_id
        if item.item_type == ReviewItemType.COURSE:
            row = await self._session.get(Course, content_id)
            if row is not None:
                row.status = ContentStatus.PUBLISHED
        elif item.item_type == ReviewItemType.LESSON:
            row_lesson = await self._session.get(Lesson, content_id)
            if row_lesson is not None:
                row_lesson.status = ContentStatus.PUBLISHED
        elif item.item_type == ReviewItemType.PATH:
            row_path = await self._session.get(LearningPath, content_id)
            if row_path is not None:
                row_path.status = ContentStatus.PUBLISHED
        elif item.item_type == ReviewItemType.QUESTION:
            row_question = await self._session.get(QuestionBank, content_id)
            if row_question is not None:
                row_question.status = QuestionStatus.REVIEWED
        elif item.item_type == ReviewItemType.SCENARIO:
            row_scenario = await self._session.get(ScenarioDefinition, content_id)
            if row_scenario is not None:
                row_scenario.status = ScenarioStatus.PUBLISHED
        elif item.item_type == ReviewItemType.PLAYBOOK:
            row_playbook = await self._session.get(IncidentPlaybook, content_id)
            if row_playbook is not None:
                row_playbook.active = True

    # ─── Platform analytics (aggregates only — no personal data) ────────

    async def platform_analytics(self) -> dict:
        """Platform-wide aggregates. NO personal data (US-33 AC1)."""
        org_count = await self._session.execute(select(func.count(Company.id)))
        active_users = await self._session.execute(
            select(func.count(UserAccount.id)).where(UserAccount.active.is_(True))
        )
        course_count = await self._session.execute(select(func.count(Course.id)))
        scenario_count = await self._session.execute(select(func.count(ScenarioDefinition.id)))
        cert_count = await self._session.execute(select(func.count(Certificate.id)))
        incident_count = await self._session.execute(select(func.count(IncidentReport.id)))

        return {
            "organisations": org_count.scalar() or 0,
            "active_users": active_users.scalar() or 0,
            "courses": course_count.scalar() or 0,
            "scenarios": scenario_count.scalar() or 0,
            "certificates_issued": cert_count.scalar() or 0,
            "incident_reports": incident_count.scalar() or 0,
            "note": "Aggregates only — no personal data is exposed here.",
        }
