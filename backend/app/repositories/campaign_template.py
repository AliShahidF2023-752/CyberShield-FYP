"""Campaign template repository — tenant-scoped CRUD + version history."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.campaign_template import ApprovalStatus, CampaignTemplate
from app.models.template_version import TemplateVersion
from app.repositories.base import TenantScopedRepository


class CampaignTemplateRepository(TenantScopedRepository):
    """Tenant-scoped repository for campaign templates."""

    model = CampaignTemplate

    def __init__(self, session: AsyncSession, company_id: uuid.UUID):
        super().__init__(session, company_id)

    async def get_by_id(self, template_id: uuid.UUID) -> CampaignTemplate | None:
        """Get template by ID (tenant-scoped)."""
        result = await self.session.execute(
            select(CampaignTemplate).where(
                CampaignTemplate.id == template_id,
                CampaignTemplate.company_id == self.company_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_all(
        self,
        approval_status: ApprovalStatus | None = None,
        scenario_type: str | None = None,
    ) -> list[CampaignTemplate]:
        """List templates, optionally filtered by status/scenario."""
        query = select(CampaignTemplate).where(CampaignTemplate.company_id == self.company_id)
        if approval_status:
            query = query.where(CampaignTemplate.approval_status == approval_status)
        if scenario_type:
            query = query.where(CampaignTemplate.scenario_type == scenario_type)
        query = query.order_by(CampaignTemplate.created_at.desc())

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        name: str,
        scenario_type: str,
        subject: str,
        body_html: str,
        body_text: str | None = None,
        difficulty: int = 3,
        created_by: uuid.UUID | None = None,
        llm_generated: bool = False,
        prompt_version: str | None = None,
        attack_vector: str | None = None,
        display_link_text: str | None = None,
        educational_summary: str | None = None,
    ) -> CampaignTemplate:
        """Create a new template (always starts as DRAFT)."""
        template = CampaignTemplate(
            company_id=self.company_id,
            name=name,
            scenario_type=scenario_type,
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            difficulty=difficulty,
            created_by=created_by,
            llm_generated=llm_generated,
            prompt_version=prompt_version,
            attack_vector=attack_vector,
            display_link_text=display_link_text,
            educational_summary=educational_summary,
            approval_status=ApprovalStatus.DRAFT,
        )
        self.session.add(template)
        await self.session.flush()

        # Create initial version record
        version = TemplateVersion(
            company_id=self.company_id,
            template_id=template.id,
            version_number=1,
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            edited_by=created_by,
            change_reason="Initial creation",
        )
        self.session.add(version)
        await self.session.flush()

        return template

    async def update_content(
        self,
        template: CampaignTemplate,
        *,
        subject: str | None = None,
        body_html: str | None = None,
        body_text: str | None = None,
        change_reason: str,
        edited_by: uuid.UUID | None = None,
    ) -> CampaignTemplate:
        """Update template content + create new version record (UC-12)."""
        if subject is not None:
            template.subject = subject
        if body_html is not None:
            template.body_html = body_html
        if body_text is not None:
            template.body_text = body_text

        # Get next version number
        result = await self.session.execute(
            select(func.max(TemplateVersion.version_number)).where(
                TemplateVersion.template_id == template.id
            )
        )
        max_version = result.scalar() or 0

        version = TemplateVersion(
            company_id=self.company_id,
            template_id=template.id,
            version_number=max_version + 1,
            subject=template.subject,
            body_html=template.body_html,
            body_text=template.body_text,
            edited_by=edited_by,
            change_reason=change_reason,
        )
        self.session.add(version)
        await self.session.flush()

        return template

    async def set_approval_status(
        self, template: CampaignTemplate, status: ApprovalStatus
    ) -> CampaignTemplate:
        """Transition approval status: draft → approved → archived."""
        template.approval_status = status
        await self.session.flush()
        return template

    async def count_campaign_references(self, template_id: uuid.UUID) -> int:
        """Count non-draft campaigns referencing this template (US-09 AC2)."""
        from app.models.campaign import Campaign, CampaignStatus

        result = await self.session.execute(
            select(func.count(Campaign.id)).where(
                Campaign.template_id == template_id,
                Campaign.company_id == self.company_id,
                Campaign.status != CampaignStatus.DRAFT,
            )
        )
        return result.scalar() or 0

    async def get_versions(self, template_id: uuid.UUID) -> list[TemplateVersion]:
        """Get version history for a template."""
        result = await self.session.execute(
            select(TemplateVersion)
            .where(
                TemplateVersion.template_id == template_id,
                TemplateVersion.company_id == self.company_id,
            )
            .order_by(TemplateVersion.version_number.desc())
        )
        return list(result.scalars().all())
