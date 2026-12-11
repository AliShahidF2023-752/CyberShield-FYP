"""Admin API routes — departments, managers, employees, CSV import, consent.

UC-05..09: Organisation management for company admins.
"""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.db import get_session
from app.models.user_account import UserAccount, UserRole
from app.schemas.org import (
    ConsentResponse,
    ConsentUpdate,
    CsvImportResult,
    CsvPreviewResponse,
    DepartmentCreate,
    DepartmentResponse,
    EmployeeCreate,
    EmployeeResponse,
    ManagerInvite,
    ManagerResponse,
)
from app.services.csv_import import CsvImportError, CsvImportService
from app.services.org import OrgService

router = APIRouter(prefix="/admin", tags=["admin"])


async def _audit(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    actor_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    detail: dict | None = None,
) -> None:
    """Append an audit entry for a sensitive admin action (best-effort)."""
    try:
        from datetime import UTC, datetime

        from app.models.audit_log import ActorType, AuditLog

        session.add(
            AuditLog(
                company_id=company_id,
                actor_id=actor_id,
                actor_type=ActorType.USER_ACCOUNT,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                detail_json=detail,
                occurred_at=datetime.now(UTC),
            )
        )
        await session.commit()
    except Exception:  # nosec B110 - pragma: no cover - audit must never break the action
        pass


@router.get("/departments", response_model=list[DepartmentResponse])
async def list_departments(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> list:
    """List active departments (tenant-scoped)."""
    from sqlalchemy import select

    from app.models.department import Department

    result = await session.execute(
        select(Department)
        .where(Department.company_id == user.company_id)
        .where(Department.active.is_(True))
        .order_by(Department.name)
    )
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Departments (UC-05)
# ---------------------------------------------------------------------------


@router.post("/departments", response_model=DepartmentResponse, status_code=201)
async def create_department(
    body: DepartmentCreate,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> DepartmentResponse:
    """Create a new department (UC-05)."""
    service = OrgService(session, user.company_id)

    try:
        dept = await service.create_department(body.name, body.description)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    await session.commit()  # Persist the department before best-effort audit
    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="department.created",
        resource_type="department",
        resource_id=dept.id,
        detail={"name": dept.name},
    )

    return DepartmentResponse.model_validate(dept)


@router.post("/departments/{department_id}/deactivate", status_code=200)
async def deactivate_department(
    department_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict[str, str]:
    """Deactivate a department (UC-05). Blocked if it has users."""
    service = OrgService(session, user.company_id)

    success, error = await service.deactivate_department(department_id)
    if not success:
        raise HTTPException(status_code=409, detail=error)

    await session.commit()  # Persist the deactivation before best-effort audit
    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="department.deactivated",
        resource_type="department",
        resource_id=department_id,
    )

    return {"message": "Department deactivated"}


# ---------------------------------------------------------------------------
# Managers (UC-06)
# ---------------------------------------------------------------------------


@router.post("/managers/invite", response_model=ManagerResponse, status_code=201)
async def invite_manager(
    body: ManagerInvite,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> ManagerResponse:
    """Invite a manager: create account + send invitation email (UC-06)."""
    service = OrgService(session, user.company_id)

    try:
        role = (
            UserRole.DEPARTMENT_MANAGER
            if body.role == "department_manager"
            else UserRole.TEAM_MANAGER
        )
        user_account, _token = await service.invite_manager(
            name=body.name,
            email=body.email,
            role=role,
            department_id=body.department_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    await session.commit()  # Persist the invited manager account
    return ManagerResponse.model_validate(user_account)


@router.post("/managers/{user_id}/deactivate", status_code=200)
async def deactivate_manager(
    user_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict[str, str]:
    """Deactivate a manager account (UC-06). Blocked if has direct reports."""
    service = OrgService(session, user.company_id)

    success, error = await service.deactivate_manager(user_id)
    if not success:
        raise HTTPException(status_code=409, detail=error)

    await session.commit()  # Persist the deactivation before best-effort audit
    return {"message": "Manager deactivated"}


# ---------------------------------------------------------------------------
# Employees (UC-07)
# ---------------------------------------------------------------------------


@router.post("/employees", response_model=EmployeeResponse, status_code=201)
async def create_employee(
    body: EmployeeCreate,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> EmployeeResponse:
    """Create an employee (UC-07). Validates domain approval + duplicate."""
    service = OrgService(session, user.company_id)

    employee, error = await service.create_employee(
        name=body.name,
        email=body.email,
        department_id=body.department_id,
        manager_id=body.manager_id,
        job_title=body.job_title,
        employee_code=body.employee_code,
    )
    if error:
        # Domain not approved → 400; duplicate → 409
        status_code = 409 if "already exists" in error else 400
        raise HTTPException(status_code=status_code, detail=error)

    assert employee is not None  # nosec B101 - error is None ⇒ employee is set
    await session.commit()  # Persist the employee before best-effort audit
    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="employee.created",
        resource_type="employee",
        resource_id=employee.id,
        detail={"email": employee.email, "name": employee.name},
    )

    return EmployeeResponse.model_validate(employee)


# ---------------------------------------------------------------------------
# Employee list (UC-07)
# ---------------------------------------------------------------------------


@router.get("/employees", response_model=list[EmployeeResponse])
async def list_employees(
    department_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> list:
    """List employees (tenant-scoped). Optional department filter."""
    from app.models.employee import Employee

    query = select(Employee).where(Employee.company_id == user.company_id)
    if department_id:
        query = query.where(Employee.department_id == department_id)
    query = query.order_by(Employee.name)

    result = await session.execute(query)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Consent (UC-09)
# ---------------------------------------------------------------------------


@router.put("/employees/{employee_id}/consent", response_model=ConsentResponse)
async def set_consent(
    employee_id: uuid.UUID,
    body: ConsentUpdate,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> ConsentResponse:
    """Set employee consent status (UC-09)."""
    service = OrgService(session, user.company_id)

    employee, error = await service.set_consent(
        employee_id=employee_id,
        status=body.status,
        policy_version=body.policy_version,
    )
    if error or employee is None:
        raise HTTPException(status_code=404, detail=error or "Employee not found")

    await session.commit()  # Persist the consent update before best-effort audit
    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="consent.updated",
        resource_type="employee",
        resource_id=employee.id,
        detail={
            "consent_status": str(employee.consent_status),
            "policy_version": employee.consent_policy_version,
        },
    )

    return ConsentResponse(
        employee_id=employee.id,
        consent_status=employee.consent_status,
        consent_recorded_at=employee.consent_recorded_at,
        consent_policy_version=employee.consent_policy_version,
    )


# ---------------------------------------------------------------------------
# CSV Import (UC-08)
# ---------------------------------------------------------------------------


@router.post("/employees/import/preview", response_model=CsvPreviewResponse)
async def preview_csv_import(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> CsvPreviewResponse:
    """Preview CSV import: validate rows without writing (UC-08)."""
    service = CsvImportService(session, user.company_id)

    content = await file.read()
    try:
        result = await service.preview(content, file.filename or "upload.csv")
    except CsvImportError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e

    return CsvPreviewResponse(**result)


@router.post("/employees/import/confirm", response_model=CsvImportResult)
async def confirm_csv_import(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> CsvImportResult:
    """Confirm CSV import: write valid rows, skip duplicates (UC-08)."""
    service = CsvImportService(session, user.company_id)

    content = await file.read()
    try:
        result = await service.confirm(content, file.filename or "upload.csv")
        await service._commit()  # Persist imported employees
    except CsvImportError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e

    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="employee.csv_import",
        resource_type="employee",
        detail={
            "filename": file.filename,
            "imported": result.get("imported", result.get("created", 0)),
            "skipped": result.get("skipped", result.get("duplicates", 0)),
        },
    )

    return CsvImportResult(**result)


# ── Enterprise: Employee Deactivate/Reactivate ─────────────────────────


@router.post("/employees/{employee_id}/deactivate")
async def deactivate_employee(
    employee_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Deactivate an employee (enterprise: suspend access without deleting)."""
    from app.models.employee import Employee

    result = await session.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.company_id == user.company_id,
        )
    )
    emp = result.scalar_one_or_none()
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found")

    emp.active = False
    await session.commit()

    # Also deactivate linked user account if exists
    ua_result = await session.execute(
        select(UserAccount).where(
            UserAccount.email == emp.email,
            UserAccount.company_id == user.company_id,
        )
    )
    ua = ua_result.scalar_one_or_none()
    if ua:
        ua.active = False
        await session.commit()

    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="employee.deactivated",
        resource_type="employee",
        resource_id=employee_id,
        detail={"email": emp.email},
    )

    return {"deactivated": True, "employee_id": employee_id}


@router.post("/employees/{employee_id}/reactivate")
async def reactivate_employee(
    employee_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Reactivate a deactivated employee."""
    from app.models.employee import Employee

    result = await session.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.company_id == user.company_id,
        )
    )
    emp = result.scalar_one_or_none()
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found")

    emp.active = True
    await session.commit()

    # Also reactivate linked user account if exists
    ua_result = await session.execute(
        select(UserAccount).where(
            UserAccount.email == emp.email,
            UserAccount.company_id == user.company_id,
        )
    )
    ua = ua_result.scalar_one_or_none()
    if ua:
        ua.active = True
        await session.commit()

    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="employee.reactivated",
        resource_type="employee",
        resource_id=employee_id,
        detail={"email": emp.email},
    )

    return {"reactivated": True, "employee_id": employee_id}


# ── Enterprise: Admin Password Reset ────────────────────────────────────


@router.post("/employees/{employee_id}/reset-password")
async def admin_reset_employee_password(
    employee_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Admin resets an employee's password (generates temporary password)."""
    import secrets
    import string

    from app.core.security import hash_password
    from app.models.employee import Employee

    result = await session.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.company_id == user.company_id,
        )
    )
    emp = result.scalar_one_or_none()
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Find linked user account
    ua_result = await session.execute(
        select(UserAccount).where(
            UserAccount.email == emp.email,
            UserAccount.company_id == user.company_id,
        )
    )
    ua = ua_result.scalar_one_or_none()
    if ua is None:
        raise HTTPException(
            status_code=404,
            detail="No user account linked to this employee",
        )

    # Generate temporary password
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    temp_password = "Cs" + "".join(secrets.choice(alphabet) for _ in range(10)) + "!1"

    ua.password_hash = hash_password(temp_password)
    await session.commit()

    await _audit(
        session,
        company_id=user.company_id,
        actor_id=user.id,
        action="employee.password_reset",
        resource_type="employee",
        resource_id=employee_id,
        detail={"email": emp.email, "by": "admin"},
    )

    return {
        "reset": True,
        "employee_id": employee_id,
        "temporary_password": temp_password,
        "message": "Share this temporary password securely. User must change it on next login.",
    }
