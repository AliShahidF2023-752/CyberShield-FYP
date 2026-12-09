"""Delivery worker task (M8, UC-18, US-16).

Idempotent per-recipient delivery: skip targets with sent_at set.
Renders Jinja2 simulation email, sends via MailSender, batch commits.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select

from app.tasks.celery_app import celery_app

TEMPLATE_DIR = Path(__file__).parent.parent / "templates" / "email"


def get_jinja_env() -> Environment:
    """Jinja2 environment for email templates."""
    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "xml"], default_for_string=False),
    )


@celery_app.task(  # type: ignore[misc]
    name="app.tasks.delivery.send_campaign_emails", bind=True, max_retries=3
)
def send_campaign_emails(self, campaign_id: str, company_id: str) -> dict:  # type: ignore[no-untyped-def]  # noqa: ARG001
    """
    US-16: Deliver simulation emails to all unsent targets.

    Idempotent: skips targets where sent_at is already set (AC2).
    Batch commits per 50 targets.
    """
    import asyncio

    from app.core.db import async_session_factory
    from app.core.mailer import MailpitSender
    from app.models.campaign import Campaign
    from app.models.campaign_target import CampaignTarget
    from app.models.campaign_template import CampaignTemplate
    from app.models.employee import Employee
    from app.services.tracking import build_tracking_link, generate_tracking_token

    async def _run() -> dict:
        campaign_uuid = uuid.UUID(campaign_id)
        company_uuid = uuid.UUID(company_id)

        async with async_session_factory() as session:
            # Get campaign + template
            result = await session.execute(
                select(Campaign).where(
                    Campaign.id == campaign_uuid,
                    Campaign.company_id == company_uuid,
                )
            )
            campaign = result.scalar_one_or_none()
            if campaign is None:
                return {"error": "campaign not found", "sent": 0, "skipped": 0}

            tmpl_result = await session.execute(
                select(CampaignTemplate).where(
                    CampaignTemplate.id == campaign.template_id,
                )
            )
            template: CampaignTemplate | None = tmpl_result.scalar_one_or_none()
            if template is None:
                return {"error": "template not found", "sent": 0, "skipped": 0}

            # Get unsent targets (idempotent: skip sent_at set)
            result = await session.execute(
                select(CampaignTarget, Employee)
                .join(Employee, Employee.id == CampaignTarget.employee_id)
                .where(
                    CampaignTarget.campaign_id == campaign_uuid,
                    CampaignTarget.sent_at.is_(None),  # AC2: skip already-sent
                )
            )
            rows = result.all()

            jinja_env = get_jinja_env()
            email_template = jinja_env.get_template("simulation_email.html.j2")

            sender = MailpitSender()
            sent_count = 0
            skipped_count = 0
            batch = []

            for target, employee in rows:
                # Generate per-recipient tracking token
                raw_token, token_hash, prefix = generate_tracking_token()

                # Build tracking link (platform domain only — spec §2 rule 10)
                from app.core.config import get_settings

                settings = get_settings()
                tracking_link = build_tracking_link(raw_token, prefix, settings.platform_domain)

                # Replace {{TRACKING_URL}} placeholder
                body_html = template.body_html.replace("{{TRACKING_URL}}", tracking_link)

                # Render with simulation header
                html_body = email_template.render(body_html=body_html)

                # Send email
                try:
                    await sender.send(
                        to=employee.email,
                        subject=template.subject,
                        body=html_body,
                    )

                    now = datetime.now(UTC)
                    target.tracking_token_hash = token_hash
                    target.tracking_token_prefix = prefix
                    target.sent_at = now
                    target.delivered_at = now
                    target.expires_at = now.replace(month=now.month)  # placeholder

                    batch.append(target)
                    sent_count += 1

                    # Batch commit per 50 targets
                    if len(batch) >= 50:
                        await session.commit()
                        batch = []

                except Exception:
                    target.delivery_failed = True
                    skipped_count += 1

            # Final commit
            if batch:
                await session.commit()

            return {"sent": sent_count, "failed": skipped_count, "skipped": skipped_count}

    return asyncio.run(_run())
