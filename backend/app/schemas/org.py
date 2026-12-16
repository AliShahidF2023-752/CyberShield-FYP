"""Org management schemas (Pydantic v2)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.employee import ConsentStatus


# Departments
class DepartmentCreate(BaseModel):
    """Create department request."""

    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = None


class DepartmentResponse(BaseModel):
    """Department response."""

    id: uuid.UUID
    name: str
    description: str | None
    active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# Managers
class ManagerInvite(BaseModel):
    """Invite manager request."""

    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    role: str = Field(..., pattern="^(department_manager|team_manager)$")
    department_id: uuid.UUID
    generate_credentials: bool = False


class ManagerResponse(BaseModel):
    """Manager response."""

    id: uuid.UUID
    name: str
    email: str
    role: str
    department_id: uuid.UUID | None
    active: bool
    created_at: datetime
    temporary_password: str | None = None
    login_url: str | None = None
    existing_account: bool = False

    class Config:
        from_attributes = True


# Employees
class EmployeeCreate(BaseModel):
    """Create employee request."""

    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    department_id: uuid.UUID
    manager_id: uuid.UUID | None = None
    job_title: str | None = None
    employee_code: str | None = None
    generate_credentials: bool = False


class EmployeeResponse(BaseModel):
    """Employee response."""

    id: uuid.UUID
    name: str
    email: str
    department_id: uuid.UUID | None
    manager_id: uuid.UUID | None
    job_title: str | None
    employee_code: str | None
    active: bool
    consent_status: ConsentStatus
    consent_recorded_at: datetime | None
    created_at: datetime
    has_login: bool = False
    temporary_password: str | None = None
    login_url: str | None = None
    invitation_url: str | None = None
    existing_account: bool = False

    class Config:
        from_attributes = True


# Consent
class ConsentUpdate(BaseModel):
    """Update consent request."""

    status: ConsentStatus
    policy_version: str = Field(..., min_length=1, max_length=120)


class ConsentResponse(BaseModel):
    """Consent response."""

    employee_id: uuid.UUID
    consent_status: ConsentStatus
    consent_recorded_at: datetime | None
    consent_policy_version: str | None


# CSV import
class CsvPreviewRow(BaseModel):
    """A valid row from CSV preview (before employee creation)."""

    name: str
    email: str
    job_title: str | None
    department: str
    manager_email: str
    department_id: str
    manager_id: str


class CsvPreviewResponse(BaseModel):
    """CSV preview response (UC-08)."""

    valid_rows: list[CsvPreviewRow]
    invalid_rows: list[dict[str, str | int]]  # {row: int, reason: str}
    duplicates: list[dict[str, str | int]]  # {row: int, email: str}
    total_rows: int


class CsvImportConfirm(BaseModel):
    """CSV import confirm request."""

    # In confirm mode, we re-parse and write valid rows
    pass


class CsvImportResult(BaseModel):
    """CSV import result."""

    imported: int
    skipped_duplicates: int
    errors: list[dict[str, str | int]]
    error_csv: str | None  # CSV content of errors (for download)
