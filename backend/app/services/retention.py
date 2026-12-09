"""Retention service (M15) — delete/expire data older than retention_days.

Table classes:
- security_events: expire after retention_days
- url_scans: expire after retention_days
- llm_call_logs: short retention (90 days default)
- audit_logs: kept 7 years default (never deleted by retention job)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company
from app.models.company_settings import CompanySettings
from app.models.llm_call_log import LLMCallLog
from app.models.security_event import SecurityEvent
from app.models.url_scan import URLScan

logger = logging.getLogger(__name__)

# Audit logs kept 7 years (regulatory requirement)
AUDIT_RETENTION_YEARS = 7

# LLM call logs short retention
LLM_LOG_RETENTION_DAYS = 90


async def run_retention(session: AsyncSession) -> dict[str, int]:
    """
    Run the retention job across all companies.

    Returns summary of deleted rows per table class.
    """
    summary: dict[str, int] = {}

    # Get all companies
    companies = (await session.execute(select(Company))).scalars().all()

    total_events = 0
    total_scans = 0
    total_llm = 0

    now = datetime.now(UTC)

    for company in companies:
        # Get company retention settings
        settings = (
            await session.execute(
                select(CompanySettings).where(
                    CompanySettings.company_id == company.id,
                    CompanySettings.is_current == True,  # noqa: E712
                )
            )
        ).scalar_one_or_none()

        retention_days = settings.retention_days if settings else 365

        # Expire security_events older than retention_days
        cutoff = now - timedelta(days=retention_days)
        result = await session.execute(
            delete(SecurityEvent).where(
                SecurityEvent.company_id == company.id,
                SecurityEvent.occurred_at < cutoff,
            )
        )
        total_events += result.rowcount

        # Expire url_scans older than retention_days
        result = await session.execute(
            delete(URLScan).where(
                URLScan.company_id == company.id,
                URLScan.submitted_at < cutoff,
            )
        )
        total_scans += result.rowcount

        # LLM call logs: short retention (90 days)
        llm_cutoff = now - timedelta(days=LLM_LOG_RETENTION_DAYS)
        result = await session.execute(
            delete(LLMCallLog).where(
                LLMCallLog.company_id == company.id,
                LLMCallLog.occurred_at < llm_cutoff,
            )
        )
        total_llm += result.rowcount

        # Audit logs: NEVER deleted by retention (7-year regulatory)
        # (No delete executed — documented in code)

    summary["security_events"] = total_events
    summary["url_scans"] = total_scans
    summary["llm_call_logs"] = total_llm
    summary["audit_logs"] = 0  # Never deleted

    await session.commit()

    logger.info("Retention job complete: %s", summary)
    return summary
