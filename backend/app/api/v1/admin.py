"""Admin API routes — departments, managers, employees, CSV import, consent.

UC-05..09: Organisation management for company admins.
"""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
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


@router.get("/departments", response_model=list[DepartmentResponse])
async def list_departments(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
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
    # TODO M5: add require_role("company_admin") dependency
) -> DepartmentResponse:
    """Create a new department (UC-05)."""
    # TODO M5: extract company_id from token claims
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

    try:
        dept = await service.create_department(body.name, body.description)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    return DepartmentResponse.model_validate(dept)


@router.post("/departments/{department_id}/deactivate", status_code=200)
async def deactivate_department(
    department_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Deactivate a department (UC-05). Blocked if it has users."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

    success, error = await service.deactivate_department(department_id)
    if not success:
        raise HTTPException(status_code=409, detail=error)

    return {"message": "Department deactivated"}


# ---------------------------------------------------------------------------
# Managers (UC-06)
# ---------------------------------------------------------------------------


@router.post("/managers/invite", response_model=ManagerResponse, status_code=201)
async def invite_manager(
    body: ManagerInvite,
    session: AsyncSession = Depends(get_session),
) -> ManagerResponse:
    """Invite a manager: create account + send invitation email (UC-06)."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

    try:
        role = (
            UserRole.DEPARTMENT_MANAGER
            if body.role == "department_manager"
            else UserRole.TEAM_MANAGER
        )
        user, _token = await service.invite_manager(
            name=body.name,
            email=body.email,
            role=role,
            department_id=body.department_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    return ManagerResponse.model_validate(user)


@router.post("/managers/{user_id}/deactivate", status_code=200)
async def deactivate_manager(
    user_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Deactivate a manager account (UC-06). Blocked if has direct reports."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

    success, error = await service.deactivate_manager(user_id)
    if not success:
        raise HTTPException(status_code=409, detail=error)

    return {"message": "Manager deactivated"}


# ---------------------------------------------------------------------------
# Employees (UC-07)
# ---------------------------------------------------------------------------


@router.post("/employees", response_model=EmployeeResponse, status_code=201)
async def create_employee(
    body: EmployeeCreate,
    session: AsyncSession = Depends(get_session),
) -> EmployeeResponse:
    """Create an employee (UC-07). Validates domain approval + duplicate."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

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

    return EmployeeResponse.model_validate(employee)


# ---------------------------------------------------------------------------
# Consent (UC-09)
# ---------------------------------------------------------------------------


@router.put("/employees/{employee_id}/consent", response_model=ConsentResponse)
async def set_consent(
    employee_id: uuid.UUID,
    body: ConsentUpdate,
    session: AsyncSession = Depends(get_session),
) -> ConsentResponse:
    """Set employee consent status (UC-09)."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = OrgService(session, company_id)

    employee, error = await service.set_consent(
        employee_id=employee_id,
        status=body.status,
        policy_version=body.policy_version,
    )
    if error or employee is None:
        raise HTTPException(status_code=404, detail=error or "Employee not found")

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
) -> CsvPreviewResponse:
    """Preview CSV import: validate rows without writing (UC-08)."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = CsvImportService(session, company_id)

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
) -> CsvImportResult:
    """Confirm CSV import: write valid rows, skip duplicates (UC-08)."""
    company_id = uuid.UUID("00000000-0000-0000-0000-000000000001")  # placeholder
    service = CsvImportService(session, company_id)

    content = await file.read()
    try:
        result = await service.confirm(content, file.filename or "upload.csv")
    except CsvImportError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e

    return CsvImportResult(**result)
