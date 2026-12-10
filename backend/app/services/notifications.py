"""Risk alert notifications (M10, BR-06).

SPEC RULE 8: managers see awareness data only — no personal details.
Risk alert email contains: score, tier, explanation, recommended training.
Never includes raw event details beyond aggregate counts.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.models.training import TrainingAssignment
from app.models.user_account import UserAccount, UserRole
from app.risk.engine import RiskResult

logger = logging.getLogger(__name__)


async def send_risk_alert(
    session: AsyncSession,
    employee_id: uuid.UUID,
    result: RiskResult,
    recipient_role: str,
) -> bool:
    """
    Send a risk alert email to the appropriate recipient.

    recipient_role: 'department_manager' | 'company_admin'
    The employee always gets a copy of their own alert.
    """
    # Get employee info
    emp_result = await session.execute(select(Employee).where(Employee.id == employee_id))
    employee = emp_result.scalar_one_or_none()
    if employee is None:
        logger.warning("Cannot send risk alert: employee %s not found", employee_id)
        return False

    # Build alert content (awareness data only, no personal details beyond name)
    subject = f"Security Awareness Alert — {result.tier} Risk Level"
    body = _build_alert_body(employee, result)

    # Send to employee
    from app.core.mailer import get_mail_sender

    mailer = get_mail_sender()
    await mailer.send(
        to=employee.email,
        subject=subject,
        body=body,
    )

    # Send to manager/admin based on recipient_role
    if recipient_role == "company_admin":
        admin_result = await session.execute(
            select(UserAccount)
            .where(
                UserAccount.company_id == employee.company_id,
                UserAccount.role == UserRole.COMPANY_ADMIN,
                UserAccount.active.is_(True),
            )
            .limit(1)
        )
        admin = admin_result.scalar_one_or_none()
        if admin:
            await mailer.send(
                to=admin.email,
                subject=f"[URGENT] {subject} — {employee.name}",
                body=body,
            )

    elif recipient_role == "department_manager":
        # Find the employee's department manager (UserAccount scoped by department)
        mgr_result = await session.execute(
            select(UserAccount)
            .where(
                UserAccount.company_id == employee.company_id,
                UserAccount.department_id == employee.department_id,
                UserAccount.role == UserRole.DEPARTMENT_MANAGER,
                UserAccount.active.is_(True),
            )
            .limit(1)
        )
        manager_user = mgr_result.scalar_one_or_none()
        if manager_user:
            await mailer.send(
                to=manager_user.email,
                subject=subject,
                body=body,
            )

    logger.info(
        "Risk alert sent for employee %s (tier=%s, recipient=%s)",
        employee_id,
        result.tier,
        recipient_role,
    )
    return True


def _build_alert_body(employee: Employee, result: RiskResult) -> str:
    """Build plain-text alert body. Awareness data only (SPEC RULE 8)."""
    lines = [
        f"Security Awareness Alert for {employee.name}",
        "",
        f"Risk Level: {result.tier}",
        f"Overall Score: {result.overall_score}/100",
        f"Confidence: {result.confidence}",
        "",
        "Explanation:",
        result.explanation,
        "",
    ]

    if result.flagged:
        lines.extend(
            [
                "⚠️ FLAGGED FOR PRIORITY TRAINING",
                f"Reason: {result.flag_reason}",
                "",
            ]
        )

    # Weakest dimensions
    weakest = sorted(result.dimensions.values(), key=lambda e: e.score)[:3]
    lines.append("Areas needing attention:")
    for w in weakest:
        lines.append(f"  • {w.dimension.replace('_', ' ')}: {w.score}/100")

    lines.extend(
        [
            "",
            "Recommended training modules have been assigned to your account.",
            "",
            "— CyberShield Security Awareness Platform",
        ]
    )

    return "\n".join(lines)


async def send_training_reminder(
    session: AsyncSession,
    assignment: TrainingAssignment,
    overdue: bool = False,
) -> bool:
    """
    Send a training reminder email (M11 beat task).

    Sent to the employee; manager notified if overdue.
    """
    from app.core.mailer import get_mail_sender
    from app.models.training import TrainingModule

    emp_result = await session.execute(
        select(Employee).where(Employee.id == assignment.employee_id)
    )
    employee = emp_result.scalar_one_or_none()
    if employee is None:
        return False

    mod_result = await session.execute(
        select(TrainingModule).where(TrainingModule.id == assignment.module_id)
    )
    module = mod_result.scalar_one_or_none()
    module_title = module.title if module else "your assigned training"

    if overdue:
        subject = f"OVERDUE: {module_title} training"
        urgency = "This training is OVERDUE. Please complete it as soon as possible."
    else:
        subject = f"Reminder: {module_title} training due soon"
        urgency = "This training is due within 3 days."

    due_str = assignment.due_at.strftime("%Y-%m-%d") if assignment.due_at else "ASAP"
    body = (
        f"Hi {employee.name},\n\n"
        f"{urgency}\n\n"
        f"Module: {module_title}\n"
        f"Due: {due_str}\n\n"
        f"Log in to CyberShield to complete your training.\n\n"
        f"— CyberShield Security Awareness Platform"
    )

    mailer = get_mail_sender()
    await mailer.send(to=employee.email, subject=subject, body=body)

    # Manager notified if overdue
    if overdue and employee.department_id:
        mgr_result = await session.execute(
            select(UserAccount)
            .where(
                UserAccount.company_id == employee.company_id,
                UserAccount.department_id == employee.department_id,
                UserAccount.role == UserRole.DEPARTMENT_MANAGER,
                UserAccount.active.is_(True),
            )
            .limit(1)
        )
        manager = mgr_result.scalar_one_or_none()
        if manager:
            await mailer.send(
                to=manager.email,
                subject=f"[OVERDUE] {employee.name} — {module_title}",
                body=body,
            )

    logger.info(
        "Training reminder sent for assignment %s (overdue=%s)",
        assignment.id,
        overdue,
    )
    return True


# ─── In-app notification centre (M15, UC-33) ───────────────────────────


async def create_notification(
    session: AsyncSession,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    notification_type: str,
    title: str,
    body: str | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
) -> None:
    """
    Create an in-app notification (UC-33).

    Types: campaign_completed, high_risk_employee, overdue_training,
    report_ready, policy_changed.
    """
    from app.models.notification import Notification, NotificationType

    notification = Notification(
        company_id=company_id,
        user_id=user_id,
        notification_type=NotificationType(notification_type),
        title=title,
        body=body,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    session.add(notification)
    await session.flush()
    logger.info("Notification created for user %s: %s", user_id, notification_type)


async def list_notifications(
    session: AsyncSession,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    unread_only: bool = False,
    limit: int = 50,
) -> list:
    """List notifications for a user (newest first)."""
    from app.models.notification import Notification

    query = select(Notification).where(
        Notification.user_id == user_id,
        Notification.company_id == company_id,
    )
    if unread_only:
        query = query.where(Notification.read_at.is_(None))

    query = query.order_by(Notification.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


async def mark_read(
    session: AsyncSession,
    notification_id: uuid.UUID,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
) -> bool:
    """Mark a notification as read. Returns True if found + updated."""
    from datetime import datetime

    from app.models.notification import Notification

    result = await session.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
            Notification.company_id == company_id,
        )
    )
    notification = result.scalar_one_or_none()
    if not notification:
        return False

    notification.read_at = datetime.now(UTC)
    await session.flush()
    return True


async def send_training_assignment_notice(
    session: AsyncSession,
    employee_id: uuid.UUID,
    assignment_links: list[str],
) -> bool:
    """
    Notify an employee about newly assigned training (UC-23/UC-24).

    assignment_links are public token links (/t/{prefix}.{raw}) — the employee
    can complete training without signing in. Links are single-purpose and
    never expire until the assignment is completed.
    """
    from app.core.mailer import get_mail_sender

    emp_result = await session.execute(select(Employee).where(Employee.id == employee_id))
    employee = emp_result.scalar_one_or_none()
    if employee is None:
        logger.warning("Cannot send training notice: employee %s not found", employee_id)
        return False

    if not assignment_links:
        return False

    links_block = "\n".join(f"  • {link}" for link in assignment_links)
    subject = "New training assigned — complete it from the links below"
    body = (
        f"Hi {employee.name},\n\n"
        "Based on recent simulation activity, new security training has been "
        "assigned to you. You can complete it directly from the links below — "
        "no sign-in required:\n\n"
        f"{links_block}\n\n"
        "Each link works once per assignment. If a link doesn't work, log in to "
        "CyberShield and open My dashboard → My training.\n\n"
        "— CyberShield Security Awareness Platform"
    )

    mailer = get_mail_sender()
    sent = await mailer.send(to=employee.email, subject=subject, body=body)
    if sent:
        logger.info(
            "Training assignment notice sent to %s (%d links)",
            employee.email,
            len(assignment_links),
        )
        # In-app notification centre (UC-33): mirror the email so the
        # employee sees it on their Notifications page too. The raw token
        # links are single-purpose and shown once; the in-app copy points
        # to the dashboard instead of re-emitting tokens (spec rule 6).
        user_result = await session.execute(
            select(UserAccount).where(
                UserAccount.email == employee.email,
                UserAccount.company_id == employee.company_id,
            )
        )
        user = user_result.scalar_one_or_none()
        if user is not None:
            await create_notification(
                session,
                user_id=user.id,
                company_id=employee.company_id,
                notification_type="training_assigned",
                title="New training assigned",
                body=(
                    f"{len(assignment_links)} training module(s) were assigned "
                    "based on recent simulation activity. Check your email for "
                    "the one-time completion links, or view the assignments on "
                    "your dashboard."
                ),
                resource_type="training_assignment",
            )
    return sent


async def mark_all_read(
    session: AsyncSession,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
) -> int:
    """Mark all unread notifications as read. Returns count."""
    from datetime import datetime

    from app.models.notification import Notification

    result = await session.execute(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.company_id == company_id,
            Notification.read_at.is_(None),
        )
    )
    notifications = result.scalars().all()

    now = datetime.now(UTC)
    for n in notifications:
        n.read_at = now

    await session.flush()
    return len(notifications)
