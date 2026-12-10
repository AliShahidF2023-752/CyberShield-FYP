/**
 * Employees list page (W-09).
 *
 * Tenant-scoped employee roster with consent status and department filter.
 */

import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";

interface Employee {
  id: string;
  name: string;
  email: string;
  department_id: string | null;
  job_title: string | null;
  consent_status: string;
  active: boolean;
}

interface Department {
  id: string;
  name: string;
}

const CONSENT_BADGES: Record<string, { label: string; className: string }> = {
  granted: { label: "Consent granted", className: "bg-risk-low-container text-risk-low" },
  pending: { label: "Pending", className: "bg-tertiary-container text-tertiary" },
  declined: { label: "Declined", className: "bg-error-container text-on-error-container" },
};

export default function EmployeesPage() {
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [deptFilter, setDeptFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = deptFilter ? { department_id: deptFilter } : {};
      const [e, d] = await Promise.all([
        api.get<Employee[]>("/admin/employees", { params }),
        api.get<Department[]>("/admin/departments"),
      ]);
      setEmployees(e.data);
      setDepartments(d.data);
    } catch {
      setError("Could not load employees. Please try again.");
    } finally {
      setLoading(false);
    }
  }, [deptFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runAction(
    id: string,
    action: "deactivate" | "reactivate" | "reset-password",
    label: string,
  ) {
    setBusyId(id);
    setActionMsg(null);
    try {
      const res = await api.post(`/admin/employees/${id}/${action}`);
      if (action === "reset-password" && res.data?.temporary_password) {
        setActionMsg(`Temporary password for ${label}: ${res.data.temporary_password} — share securely.`);
      } else {
        setActionMsg(`${label} ${action === "deactivate" ? "deactivated" : "reactivated"}.`);
      }
      void load();
    } catch {
      setActionMsg(`Failed to ${action} ${label}.`);
    } finally {
      setBusyId(null);
    }
  }

  function deptName(id: string | null): string {
    if (!id) return "—";
    return departments.find((d) => d.id === id)?.name ?? "—";
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <span className="material-symbols-outlined animate-spin text-navy">progress_activity</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-card border border-error-container bg-error-container p-4 text-on-error-container">
        {error}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-navy">Employees</h1>
          <p className="mt-1 text-sm text-on-surface-variant">
            {employees.length} employees · consent required before simulations
          </p>
        </div>
        <Link
          to="/admin/employees/import"
          className="flex items-center gap-2 rounded-card border border-border bg-surface px-4 py-2.5 text-sm font-medium text-on-surface hover:bg-canvas"
        >
          <span className="material-symbols-outlined text-[20px]">upload_file</span>
          Import CSV
        </Link>
      </div>

      {actionMsg && (
        <div className="rounded-card border border-border bg-canvas px-4 py-3 text-sm text-on-surface">
          {actionMsg}
        </div>
      )}

      {/* Department filter */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setDeptFilter("")}
          className={`rounded-card px-3 py-1.5 text-sm font-medium transition-colors ${
            deptFilter === ""
              ? "bg-primary-container text-on-primary-container"
              : "bg-surface text-on-surface-variant hover:bg-canvas"
          }`}
        >
          All
        </button>
        {departments.map((d) => (
          <button
            key={d.id}
            onClick={() => setDeptFilter(d.id)}
            className={`rounded-card px-3 py-1.5 text-sm font-medium transition-colors ${
              deptFilter === d.id
                ? "bg-primary-container text-on-primary-container"
                : "bg-surface text-on-surface-variant hover:bg-canvas"
            }`}
          >
            {d.name}
          </button>
        ))}
      </div>

      {/* Employee table */}
      <div className="overflow-hidden rounded-card border border-border bg-surface">
        <table className="w-full">
          <thead className="border-b border-border bg-canvas">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Employee
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Department
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Job title
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Consent
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Status
              </th>
              <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {employees.map((employee) => {
              const badge = CONSENT_BADGES[employee.consent_status] || CONSENT_BADGES.pending;
              return (
                <tr key={employee.id} className="hover:bg-canvas">
                  <td className="px-4 py-3">
                    <div className="font-medium text-navy">{employee.name}</div>
                    <div className="text-sm text-on-surface-variant">{employee.email}</div>
                  </td>
                  <td className="px-4 py-3 text-sm text-on-surface">
                    {deptName(employee.department_id)}
                  </td>
                  <td className="px-4 py-3 text-sm text-on-surface-variant">
                    {employee.job_title || "—"}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${badge.className}`}>
                      {badge.label}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        employee.active
                          ? "bg-risk-low-container text-risk-low"
                          : "bg-error-container text-on-error-container"
                      }`}
                    >
                      {employee.active ? "Active" : "Deactivated"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-1">
                      {employee.active ? (
                        <button
                          onClick={() => void runAction(employee.id, "deactivate", employee.name)}
                          disabled={busyId === employee.id}
                          className="rounded-card px-2 py-1 text-xs font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50"
                          title="Deactivate"
                        >
                          Deactivate
                        </button>
                      ) : (
                        <button
                          onClick={() => void runAction(employee.id, "reactivate", employee.name)}
                          disabled={busyId === employee.id}
                          className="rounded-card px-2 py-1 text-xs font-medium text-primary hover:bg-canvas disabled:opacity-50"
                          title="Reactivate"
                        >
                          Reactivate
                        </button>
                      )}
                      <button
                        onClick={() => void runAction(employee.id, "reset-password", employee.name)}
                        disabled={busyId === employee.id}
                        className="rounded-card px-2 py-1 text-xs font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50"
                        title="Reset password"
                      >
                        Reset password
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}