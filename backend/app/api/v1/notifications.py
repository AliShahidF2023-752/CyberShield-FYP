"""Notifications API (M15, UC-33; US-32).

GET /notifications — list (unread filter).
POST /notifications/{id}/read — mark read.
POST /notifications/read-all — mark all read.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.services.notifications import (
    list_notifications,
    mark_all_read,
    mark_read,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    id: uuid.UUID
    notification_type: str
    title: str
    body: str | None
    read_at: object
    resource_type: str | None
    resource_id: uuid.UUID | None
    created_at: object

    model_config = {"from_attributes": True}


@router.get("", response_model=list[NotificationResponse])
async def get_notifications(
    unread_only: bool = False,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[NotificationResponse]:
    """List notifications for the current user."""
    effective_company_id = user.company_id or uuid.UUID(int=0)
    notifications = await list_notifications(
        db, user.id, effective_company_id, unread_only=unread_only
    )
    return [
        NotificationResponse(
            id=n.id,
            notification_type=n.notification_type.value,
            title=n.title,
            body=n.body,
            read_at=n.read_at,
            resource_type=n.resource_type,
            resource_id=n.resource_id,
            created_at=n.created_at,
        )
        for n in notifications
    ]


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Mark a notification as read."""
    effective_company_id = user.company_id or uuid.UUID(int=0)
    success = await mark_read(db, notification_id, user.id, effective_company_id)
    if not success:
        raise HTTPException(status_code=404, detail="Notification not found")
    await db.commit()
    return {"status": "read"}


@router.post("/read-all")
async def mark_all_notifications_read(
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Mark all notifications as read."""
    effective_company_id = user.company_id or uuid.UUID(int=0)
    count = await mark_all_read(db, user.id, effective_company_id)
    await db.commit()
    return {"status": "all_read", "count": count}
