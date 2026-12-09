"""CSV import service — preview + confirm modes (UC-08)."""

import csv
import io
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import Department
from app.models.user_account import UserAccount, UserRole
from app.repositories.department import DepartmentRepository
from app.repositories.employee import EmployeeRepository
from app.repositories.user import UserRepository
from app.services.org import OrgService

MAX_FILE_SIZE = 1 * 1024 * 1024  # 1 MB
MAX_ROWS = 5000
REQUIRED_HEADERS = {"name", "email", "job_title", "department", "manager_email"}


class CsvImportError(Exception):
    """Raised on CSV import failures."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class CsvImportService:
    """CSV import operations (UC-08)."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        self.session = session
        self.company_id = company_id
        self.org_service = OrgService(session, company_id)
        self.dept_repo = DepartmentRepository(session, company_id)
        self.emp_repo = EmployeeRepository(session, company_id)
        self.user_repo = UserRepository(session, company_id)

    async def validate_file(self, content: bytes, filename: str) -> None:
        """Validate uploaded file (size, type, headers)."""
        if len(content) > MAX_FILE_SIZE:
            raise CsvImportError("File too large (max 1 MB)", 413)

        if not filename.endswith(".csv"):
            raise CsvImportError("Only .csv files are accepted", 400)

        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            raise CsvImportError("File must be UTF-8 encoded", 400) from None

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise CsvImportError("CSV has no headers", 400)

        headers = {h.strip().lower() for h in reader.fieldnames}
        missing = REQUIRED_HEADERS - headers
        if missing:
            raise CsvImportError(f"Missing required headers: {', '.join(sorted(missing))}", 400)

    async def preview(self, content: bytes, filename: str) -> dict[str, Any]:
        """Preview mode: validate rows without writing (UC-08).

        Returns {valid_rows, invalid_rows, duplicates, total_rows}.
        """
        await self.validate_file(content, filename)

        text = content.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text))

        valid_rows: list[dict[str, str]] = []
        invalid_rows: list[dict[str, str | int]] = []
        duplicates: list[dict[str, str | int]] = []

        # Cache departments and managers for this import
        dept_cache: dict[str, Department] = {}
        mgr_cache: dict[str, UserAccount] = {}

        for row_num, row in enumerate(reader, start=2):  # Row 1 is headers
            if row_num > MAX_ROWS + 1:
                break

            # Normalize headers
            normalized = {k.strip().lower(): v.strip() for k, v in row.items() if k}

            # Validate required fields
            missing = [h for h in REQUIRED_HEADERS if not normalized.get(h)]
            if missing:
                invalid_rows.append(
                    {
                        "row": row_num,
                        "reason": f"Missing fields: {', '.join(missing)}",
                    }
                )
                continue

            email = normalized["email"].lower()

            # Check duplicate
            existing = await self.emp_repo.get_by_email(email)
            if existing:
                duplicates.append({"row": row_num, "email": email})
                continue

            # Check department exists
            dept_name = normalized["department"]
            if dept_name not in dept_cache:
                dept = await self.dept_repo.get_by_name(dept_name)
                if not dept:
                    invalid_rows.append(
                        {
                            "row": row_num,
                            "reason": f"Department '{dept_name}' not found",
                        }
                    )
                    continue
                dept_cache[dept_name] = dept

            # Check manager exists
            mgr_email = normalized["manager_email"].lower()
            if mgr_email not in mgr_cache:
                mgr = await self.user_repo.get_by_email(mgr_email)
                if not mgr or mgr.role not in (UserRole.TEAM_MANAGER, UserRole.DEPARTMENT_MANAGER):
                    invalid_rows.append(
                        {
                            "row": row_num,
                            "reason": f"Manager '{mgr_email}' not found or not a manager",
                        }
                    )
                    continue
                mgr_cache[mgr_email] = mgr

            # Valid row
            valid_rows.append(
                {
                    "name": normalized["name"],
                    "email": email,
                    "job_title": normalized["job_title"],
                    "department": dept_name,
                    "manager_email": mgr_email,
                    "department_id": str(dept_cache[dept_name].id),
                    "manager_id": str(mgr_cache[mgr_email].id),
                }
            )

        return {
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "duplicates": duplicates,
            "total_rows": len(valid_rows) + len(invalid_rows) + len(duplicates),
        }

    async def confirm(self, content: bytes, filename: str) -> dict[str, Any]:
        """Confirm mode: write valid rows, skip duplicates, return error CSV."""
        preview_result = await self.preview(content, filename)

        imported = 0
        errors: list[dict[str, str | int]] = []

        for row in preview_result["valid_rows"]:
            employee, error = await self.org_service.create_employee(
                name=row["name"],
                email=row["email"],
                department_id=uuid.UUID(row["department_id"]),
                manager_id=uuid.UUID(row["manager_id"]),
                job_title=row["job_title"],
            )
            if error:
                errors.append({"row": 0, "reason": error})  # Row number lost in preview
            else:
                imported += 1

        # Build error CSV
        error_csv = None
        if errors or preview_result["invalid_rows"] or preview_result["duplicates"]:
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=["row", "type", "reason"])
            writer.writeheader()
            for err in preview_result["invalid_rows"]:
                writer.writerow({"row": err["row"], "type": "invalid", "reason": err["reason"]})
            for dup in preview_result["duplicates"]:
                writer.writerow(
                    {
                        "row": dup["row"],
                        "type": "duplicate",
                        "reason": f"Email {dup['email']} already exists",
                    }
                )
            for err in errors:
                writer.writerow({"row": err["row"], "type": "write_error", "reason": err["reason"]})
            error_csv = output.getvalue()

        return {
            "imported": imported,
            "skipped_duplicates": len(preview_result["duplicates"]),
            "errors": errors + preview_result["invalid_rows"],
            "error_csv": error_csv,
        }

    async def _commit(self) -> None:
        """Commit the current transaction after successful import."""
        await self.session.commit()
