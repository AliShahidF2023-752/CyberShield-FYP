"""Audit log API (M15, UC-32/US-31).

GET /audit — viewer with filters (date, actor, action, resource).
GET /audit/export — CSV/JSON export (audited).

IMMUTABILITY (US-31): NO update/delete endpoints exist.
Entries are append-only by construction.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.audit_log import AuditLog
from app.models.user_account import UserAccount

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEntryResponse(BaseModel):
    id: uuid.UUID
    actor_type: str
    actor_id: uuid.UUID | None
    action: str
    resource_type: str | None
    resource_id: uuid.UUID | None
    detail_json: dict | None
    occurred_at: datetime

    model_config = {"from_attributes": True}


@router.get("", response_model=list[AuditEntryResponse])
async def list_audit_logs(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    actor_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    limit: int = Query(default=100, le=1000),
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[AuditEntryResponse]:
    """
    Audit log viewer with filters (US-31 AC1).

    Company-scoped. Managers see their company's logs only.
    """
    query = select(AuditLog).where(AuditLog.company_id == user.company_id)

    if start_date:
        query = query.where(AuditLog.occurred_at >= start_date)
    if end_date:
        query = query.where(AuditLog.occurred_at <= end_date)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if action:
        query = query.where(AuditLog.action == action)
    if resource_type:
        query = query.where(AuditLog.resource_type == resource_type)

    query = query.order_by(AuditLog.occurred_at.desc()).limit(limit)
    result = await db.execute(query)
    logs = result.scalars().all()

    return [
        AuditEntryResponse(
            id=log.id,
            actor_type=log.actor_type.value,
            actor_id=log.actor_id,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            detail_json=log.detail_json,
            occurred_at=log.occurred_at,
        )
        for log in logs
    ]


@router.get("/export", response_class=PlainTextResponse)
async def export_audit_logs(
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    action: str | None = Query(default=None),
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> str:
    """
    Export audit logs (UC-32 AC2).

    CSV or JSON. Export is itself audited (AC1).
    """
    query = select(AuditLog).where(AuditLog.company_id == user.company_id)

    if start_date:
        query = query.where(AuditLog.occurred_at >= start_date)
    if end_date:
        query = query.where(AuditLog.occurred_at <= end_date)
    if action:
        query = query.where(AuditLog.action == action)

    query = query.order_by(AuditLog.occurred_at.desc()).limit(5000)
    result = await db.execute(query)
    logs = result.scalars().all()

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "id",
                "actor_type",
                "actor_id",
                "action",
                "resource_type",
                "resource_id",
                "occurred_at",
            ]
        )
        for log in logs:
            writer.writerow(
                [
                    str(log.id),
                    log.actor_type.value,
                    str(log.actor_id) if log.actor_id else "",
                    log.action,
                    log.resource_type or "",
                    str(log.resource_id) if log.resource_id else "",
                    log.occurred_at.isoformat(),
                ]
            )
        content = output.getvalue()
    else:
        content = json.dumps(
            [
                {
                    "id": str(log.id),
                    "actor_type": log.actor_type.value,
                    "actor_id": str(log.actor_id) if log.actor_id else None,
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": str(log.resource_id) if log.resource_id else None,
                    "detail": log.detail_json,
                    "occurred_at": log.occurred_at.isoformat(),
                }
                for log in logs
            ],
            indent=2,
        )

    # Audit the export itself (AC1)
    from app.models.audit_log import ActorType

    export_audit = AuditLog(
        company_id=user.company_id,
        actor_type=ActorType.USER_ACCOUNT,
        actor_id=user.id,
        action="audit.exported",
        resource_type="audit_logs",
        detail_json={"format": format, "count": len(logs)},
        occurred_at=datetime.now(UTC),
    )
    db.add(export_audit)
    await db.commit()

    return content
