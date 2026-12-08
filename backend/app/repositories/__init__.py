"""Repositories — tenant-scoped data access layer."""

from app.repositories.base import TenantScopedRepository
from app.repositories.department_scoped import DepartmentScopedRepository
from app.repositories.manager_scoped import ManagerScopedRepository

__all__ = [
    "DepartmentScopedRepository",
    "ManagerScopedRepository",
    "TenantScopedRepository",
]
