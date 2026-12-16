/**
 * Organisation People, Departments & Credentials Console (W-09 / Business Setup).
 *
 * Allows Company Admins to:
 * - Add/import employees and generate or reset login credentials
 * - Add/invite department and team managers and generate or reset credentials
 * - Create and manage departments
 */

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { apiErrorMessage } from "../../lib/api";

interface Employee {
  id: string;
  name: string;
  email: string;
  department_id: string | null;
  job_title: string | null;
  consent_status: string;
  active: boolean;
  has_login?: boolean;
  temporary_password?: string | null;
  invitation_url?: string | null;
  existing_account?: boolean;
}

interface Manager {
  id: string;
  name: string;
  email: string;
  role: string;
  department_id: string | null;
  active: boolean;
  temporary_password?: string | null;
  existing_account?: boolean;
}

interface Department {
  id: string;
  name: string;
  description?: string | null;
  active: boolean;
}

interface GeneratedCredentialCard {
  name: string;
  email: string;
  role: string;
  temporaryPassword?: string | null;
  invitationUrl?: string | null;
  existingAccount?: boolean;
  note?: string;
}

const CONSENT_BADGES: Record<string, { label: string; className: string }> = {
  granted: { label: "Consent granted", className: "bg-risk-low-container text-risk-low" },
  pending: { label: "Pending", className: "bg-tertiary-container text-tertiary" },
  declined: { label: "Declined", className: "bg-error-container text-on-error-container" },
};

type Tab = "employees" | "managers" | "departments";

export default function EmployeesPage() {
  const [tab, setTab] = useState<Tab>("employees");
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [managers, setManagers] = useState<Manager[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [deptFilter, setDeptFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [credCard, setCredCard] = useState<GeneratedCredentialCard | null>(null);
  const [copied, setCopied] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Add employee form
  const [showAddEmp, setShowAddEmp] = useState(false);
  const [empName, setEmpName] = useState("");
  const [empEmail, setEmpEmail] = useState("");
  const [empDeptId, setEmpDeptId] = useState("");
  const [empJobTitle, setEmpJobTitle] = useState("");
  const [empGenCreds, setEmpGenCreds] = useState(true);
  const [submittingEmp, setSubmittingEmp] = useState(false);

  // Add manager form
  const [showAddMgr, setShowAddMgr] = useState(false);
  const [mgrName, setMgrName] = useState("");
  const [mgrEmail, setMgrEmail] = useState("");
  const [mgrRole, setMgrRole] = useState<"department_manager" | "team_manager">("department_manager");
  const [mgrDeptId, setMgrDeptId] = useState("");
  const [mgrGenCreds, setMgrGenCreds] = useState(true);
  const [submittingMgr, setSubmittingMgr] = useState(false);

  // Add department form
  const [deptNameInput, setDeptNameInput] = useState("");
  const [deptDescInput, setDeptDescInput] = useState("");
  const [submittingDept, setSubmittingDept] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = deptFilter ? { department_id: deptFilter } : {};
      const [e, m, d] = await Promise.all([
        api.get<Employee[]>("/admin/employees", { params }),
        api.get<Manager[]>("/admin/managers"),
        api.get<Department[]>("/admin/departments"),
      ]);
      setEmployees(e.data);
      setManagers(m.data);
      setDepartments(d.data);
      if (d.data.length > 0) {
        setEmpDeptId((prev) => prev || d.data[0].id);
        setMgrDeptId((prev) => prev || d.data[0].id);
      }
    } catch (err) {
      setError(apiErrorMessage(err, "Could not load organisation directory."));
    } finally {
      setLoading(false);
    }
  }, [deptFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function addEmployee(ev: React.FormEvent) {
    ev.preventDefault();
    setSubmittingEmp(true);
    setActionMsg(null);
    setCopied(false);
    try {
      const res = await api.post<Employee>("/admin/employees", {
        name: empName.trim(),
        email: empEmail.trim(),
        department_id: empDeptId,
        job_title: empJobTitle.trim() || null,
        generate_credentials: empGenCreds,
      });
      setEmpName("");
      setEmpEmail("");
      setEmpJobTitle("");
      setShowAddEmp(false);
      if (res.data.temporary_password || res.data.invitation_url) {
        setCredCard({
          name: res.data.name,
          email: res.data.email,
          role: "employee",
          temporaryPassword: res.data.temporary_password,
          invitationUrl: res.data.invitation_url,
          existingAccount: res.data.existing_account,
        });
      }
      setActionMsg(`Employee ${res.data.name} added.`);
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, "Failed to create employee."));
    } finally {
      setSubmittingEmp(false);
    }
  }

  async function addManager(ev: React.FormEvent) {
    ev.preventDefault();
    setSubmittingMgr(true);
    setActionMsg(null);
    setCopied(false);
    try {
      const res = await api.post<Manager>("/admin/managers/invite", {
        name: mgrName.trim(),
        email: mgrEmail.trim(),
        role: mgrRole,
        department_id: mgrDeptId,
        generate_credentials: mgrGenCreds,
      });
      setMgrName("");
      setMgrEmail("");
      setShowAddMgr(false);
      if (res.data.temporary_password) {
        setCredCard({
          name: res.data.name,
          email: res.data.email,
          role: res.data.role,
          temporaryPassword: res.data.temporary_password,
        });
      }
      setActionMsg(`Manager ${res.data.name} added.`);
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, "Failed to invite manager."));
    } finally {
      setSubmittingMgr(false);
    }
  }

  async function createDepartment(ev: React.FormEvent) {
    ev.preventDefault();
    if (!deptNameInput.trim()) return;
    setSubmittingDept(true);
    setActionMsg(null);
    try {
      await api.post("/admin/departments", {
        name: deptNameInput.trim(),
        description: deptDescInput.trim() || null,
      });
      setActionMsg(`Department "${deptNameInput.trim()}" created.`);
      setDeptNameInput("");
      setDeptDescInput("");
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, "Could not create department."));
    } finally {
      setSubmittingDept(false);
    }
  }

  async function deactivateDepartment(id: string, name: string) {
    setBusyId(id);
    setActionMsg(null);
    try {
      await api.post(`/admin/departments/${id}/deactivate`);
      setActionMsg(`Department "${name}" deactivated.`);
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, `Could not deactivate ${name}.`));
    } finally {
      setBusyId(null);
    }
  }

  async function runAction(
    id: string,
    action: "deactivate" | "reactivate" | "generate-credentials",
    label: string,
    email?: string,
  ) {
    setBusyId(id);
    setActionMsg(null);
    setCopied(false);
    try {
      const res = await api.post(`/admin/employees/${id}/${action}`);
      if (action === "generate-credentials") {
        setCredCard({
          name: label,
          email: res.data?.email || email || "",
          role: "employee",
          temporaryPassword: res.data?.temporary_password,
          invitationUrl: res.data?.invitation_url,
          existingAccount: res.data?.existing_account,
          note: res.data?.message,
        });
      } else {
        setActionMsg(`${label} ${action === "deactivate" ? "deactivated" : "reactivated"}.`);
      }
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, `Failed to ${action} ${label}.`));
    } finally {
      setBusyId(null);
    }
  }

  async function resetManagerPassword(mgr: Manager) {
    setBusyId(mgr.id);
    setActionMsg(null);
    setCopied(false);
    try {
      const res = await api.post(`/admin/managers/${mgr.id}/reset-password`);
      setCredCard({
        name: mgr.name,
        email: mgr.email,
        role: mgr.role,
        temporaryPassword: res.data?.temporary_password,
        note: res.data?.message,
      });
    } catch (err) {
      setActionMsg(apiErrorMessage(err, `Failed to reset credentials for ${mgr.name}.`));
    } finally {
      setBusyId(null);
    }
  }

  async function deactivateManager(mgr: Manager) {
    setBusyId(mgr.id);
    setActionMsg(null);
    try {
      await api.post(`/admin/managers/${mgr.id}/deactivate`);
      setActionMsg(`Manager ${mgr.name} deactivated.`);
      void load();
    } catch (err) {
      setActionMsg(apiErrorMessage(err, `Failed to deactivate ${mgr.name}.`));
    } finally {
      setBusyId(null);
    }
  }

  function deptName(id: string | null): string {
    if (!id) return "—";
    return departments.find((d) => d.id === id)?.name ?? "—";
  }

  async function copyCredentials() {
    if (!credCard) return;
    const loginLink = `${window.location.origin}/login`;
    const text = credCard.temporaryPassword
      ? `CyberShield Login\nURL: ${loginLink}\nEmail: ${credCard.email}\nRole: ${credCard.role.replace(/_/g, " ")}\nTemporary password: ${credCard.temporaryPassword}`
      : `${window.location.origin}${credCard.invitationUrl ?? "/login"}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      /* ignore clipboard error */
    }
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
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-navy">People, Managers &amp; Credentials</h1>
          <p className="mt-1 text-sm text-on-surface-variant">
            Manage departments, invite managers, onboard employees, and generate web login credentials.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/admin/employees/import"
            className="flex items-center gap-2 rounded-card border border-border bg-surface px-4 py-2 text-sm font-medium text-on-surface hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[18px]">upload_file</span>
            Import CSV
          </Link>
          <Link
            to="/admin/settings"
            className="flex items-center gap-2 rounded-card border border-border bg-surface px-4 py-2 text-sm font-medium text-on-surface hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[18px]">settings</span>
            Business config
          </Link>
        </div>
      </div>

      {/* Generated credentials callout */}
      {credCard && (
        <div
          className="rounded-card border-2 border-navy bg-surface p-5 shadow-sm"
          role="region"
          aria-label="Generated credentials"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-sm font-semibold text-navy">
                <span className="material-symbols-outlined text-[20px]">key</span>
                {credCard.existingAccount
                  ? `Existing CyberShield account — ${credCard.name}`
                  : `Generated login credentials — ${credCard.name}`}
              </div>
              <p className="mt-1 text-xs text-on-surface-variant">
                {credCard.note ||
                  "Shown once. Share securely — the user can sign in immediately via the web login page."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setCredCard(null)}
              className="text-xs text-on-surface-variant hover:text-navy"
            >
              Dismiss
            </button>
          </div>
          <div className="mt-3 grid gap-2 rounded border border-border bg-canvas p-3 text-sm sm:grid-cols-2">
            <div>
              <span className="text-xs text-on-surface-variant">Email: </span>
              <span className="font-mono font-medium">{credCard.email}</span>
            </div>
            <div>
              <span className="text-xs text-on-surface-variant">Role: </span>
              <span className="font-medium capitalize">{credCard.role.replace(/_/g, " ")}</span>
            </div>
            {credCard.temporaryPassword && (
              <div className="sm:col-span-2">
                <span className="text-xs text-on-surface-variant">Temporary password: </span>
                <code className="rounded bg-white px-2 py-0.5 font-mono font-semibold text-navy">
                  {credCard.temporaryPassword}
                </code>
              </div>
            )}
            {credCard.invitationUrl && (
              <div className="sm:col-span-2">
                <span className="text-xs text-on-surface-variant">Invitation link: </span>
                <code className="break-all font-mono text-xs text-navy">
                  {window.location.origin}
                  {credCard.invitationUrl}
                </code>
              </div>
            )}
            <div className="sm:col-span-2 text-xs text-on-surface-variant">
              Login URL: <span className="font-mono">{window.location.origin}/login</span>
            </div>
          </div>
          <div className="mt-3 flex items-center gap-3">
            <button
              type="button"
              onClick={() => void copyCredentials()}
              className="rounded bg-navy px-3 py-1.5 text-xs font-medium text-white hover:bg-navy-dark"
            >
              {copied ? "Copied!" : credCard.temporaryPassword ? "Copy login details" : "Copy invite link"}
            </button>
          </div>
        </div>
      )}

      {actionMsg && (
        <div className="rounded-card border border-border bg-canvas px-4 py-3 text-sm text-on-surface">
          {actionMsg}
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border">
        {(
          [
            ["employees", `Employees (${employees.length})`],
            ["managers", `Managers (${managers.length})`],
            ["departments", `Departments (${departments.length})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === key
                ? "border-navy text-navy"
                : "border-transparent text-on-surface-variant hover:text-navy"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: EMPLOYEES */}
      {tab === "employees" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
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
                  type="button"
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
            <button
              type="button"
              onClick={() => setShowAddEmp((s) => !s)}
              className="flex items-center gap-1.5 rounded-card bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              <span className="material-symbols-outlined text-[18px]">person_add</span>
              {showAddEmp ? "Close form" : "Add employee"}
            </button>
          </div>

          {showAddEmp && (
            <form
              onSubmit={(e) => void addEmployee(e)}
              className="rounded-card border border-border bg-surface p-5 space-y-4"
            >
              <h2 className="text-base font-semibold text-navy">Add employee</h2>
              {departments.length === 0 ? (
                <p className="text-sm text-error">
                  Create a department first under the Departments tab.
                </p>
              ) : (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Full name</label>
                      <input
                        required
                        value={empName}
                        onChange={(e) => setEmpName(e.target.value)}
                        placeholder="Sara Khan"
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Email</label>
                      <input
                        required
                        type="email"
                        value={empEmail}
                        onChange={(e) => setEmpEmail(e.target.value)}
                        placeholder="sara@company.com"
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Department</label>
                      <select
                        value={empDeptId}
                        onChange={(e) => setEmpDeptId(e.target.value)}
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      >
                        {departments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">
                        Job title (optional)
                      </label>
                      <input
                        value={empJobTitle}
                        onChange={(e) => setEmpJobTitle(e.target.value)}
                        placeholder="Operations Analyst"
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                  <label className="flex items-center gap-2 text-sm text-on-surface">
                    <input
                      type="checkbox"
                      checked={empGenCreds}
                      onChange={(e) => setEmpGenCreds(e.target.checked)}
                    />
                    Generate web login credentials immediately
                  </label>
                  <button
                    type="submit"
                    disabled={submittingEmp}
                    className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
                  >
                    {submittingEmp ? "Saving…" : "Create employee"}
                  </button>
                </>
              )}
            </form>
          )}

          <div className="overflow-x-auto rounded-card border border-border bg-surface">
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
                    Access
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
                        {employee.job_title && (
                          <div className="text-xs text-on-surface-variant">{employee.job_title}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-sm text-on-surface">
                        {deptName(employee.department_id)}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            employee.has_login
                              ? "bg-primary-container text-on-primary-container"
                              : "bg-canvas text-on-surface-variant"
                          }`}
                        >
                          {employee.has_login ? "Login active" : "Roster only"}
                        </span>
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
                          <button
                            type="button"
                            onClick={() =>
                              void runAction(
                                employee.id,
                                "generate-credentials",
                                employee.name,
                                employee.email,
                              )
                            }
                            disabled={busyId === employee.id}
                            className="rounded-card px-2 py-1 text-xs font-medium text-navy hover:bg-canvas disabled:opacity-50"
                          >
                            {employee.has_login ? "Reset password" : "Generate credentials"}
                          </button>
                          {employee.active ? (
                            <button
                              type="button"
                              onClick={() => void runAction(employee.id, "deactivate", employee.name)}
                              disabled={busyId === employee.id}
                              className="rounded-card px-2 py-1 text-xs font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50"
                            >
                              Deactivate
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => void runAction(employee.id, "reactivate", employee.name)}
                              disabled={busyId === employee.id}
                              className="rounded-card px-2 py-1 text-xs font-medium text-primary hover:bg-canvas disabled:opacity-50"
                            >
                              Reactivate
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {employees.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-sm text-on-surface-variant">
                      No employees yet. Click &ldquo;Add employee&rdquo; or &ldquo;Import CSV&rdquo;.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 2: MANAGERS */}
      {tab === "managers" && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setShowAddMgr((s) => !s)}
              className="flex items-center gap-1.5 rounded-card bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              <span className="material-symbols-outlined text-[18px]">person_add</span>
              {showAddMgr ? "Close form" : "Add / invite manager"}
            </button>
          </div>

          {showAddMgr && (
            <form
              onSubmit={(e) => void addManager(e)}
              className="rounded-card border border-border bg-surface p-5 space-y-4"
            >
              <h2 className="text-base font-semibold text-navy">Invite manager</h2>
              {departments.length === 0 ? (
                <p className="text-sm text-error">
                  Create a department first under the Departments tab.
                </p>
              ) : (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Full name</label>
                      <input
                        required
                        value={mgrName}
                        onChange={(e) => setMgrName(e.target.value)}
                        placeholder="Tariq Mahmood"
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Email</label>
                      <input
                        required
                        type="email"
                        value={mgrEmail}
                        onChange={(e) => setMgrEmail(e.target.value)}
                        placeholder="tariq@company.com"
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Role</label>
                      <select
                        value={mgrRole}
                        onChange={(e) =>
                          setMgrRole(e.target.value as "department_manager" | "team_manager")
                        }
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      >
                        <option value="department_manager">Department manager</option>
                        <option value="team_manager">Team manager</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-navy">Department</label>
                      <select
                        value={mgrDeptId}
                        onChange={(e) => setMgrDeptId(e.target.value)}
                        className="w-full rounded border border-border bg-canvas px-3 py-2 text-sm"
                      >
                        {departments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <label className="flex items-center gap-2 text-sm text-on-surface">
                    <input
                      type="checkbox"
                      checked={mgrGenCreds}
                      onChange={(e) => setMgrGenCreds(e.target.checked)}
                    />
                    Generate temporary password right now (in addition to email invite)
                  </label>
                  <button
                    type="submit"
                    disabled={submittingMgr}
                    className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
                  >
                    {submittingMgr ? "Inviting…" : "Create manager"}
                  </button>
                </>
              )}
            </form>
          )}

          <div className="overflow-x-auto rounded-card border border-border bg-surface">
            <table className="w-full">
              <thead className="border-b border-border bg-canvas">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                    Manager
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                    Role
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                    Department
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
                {managers.map((m) => (
                  <tr key={m.id} className="hover:bg-canvas">
                    <td className="px-4 py-3">
                      <div className="font-medium text-navy">{m.name}</div>
                      <div className="text-sm text-on-surface-variant">{m.email}</div>
                    </td>
                    <td className="px-4 py-3 text-sm capitalize text-on-surface">
                      {m.role.replace(/_/g, " ")}
                    </td>
                    <td className="px-4 py-3 text-sm text-on-surface">
                      {deptName(m.department_id)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          m.active
                            ? "bg-risk-low-container text-risk-low"
                            : "bg-error-container text-on-error-container"
                        }`}
                      >
                        {m.active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => void resetManagerPassword(m)}
                          disabled={busyId === m.id}
                          className="rounded-card px-2 py-1 text-xs font-medium text-navy hover:bg-canvas disabled:opacity-50"
                        >
                          Generate credentials
                        </button>
                        {m.active && (
                          <button
                            type="button"
                            onClick={() => void deactivateManager(m)}
                            disabled={busyId === m.id}
                            className="rounded-card px-2 py-1 text-xs font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50"
                          >
                            Deactivate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {managers.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-sm text-on-surface-variant">
                      No managers invited yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: DEPARTMENTS */}
      {tab === "departments" && (
        <div className="space-y-4">
          <form
            onSubmit={(e) => void createDepartment(e)}
            className="rounded-card border border-border bg-surface p-5 space-y-3"
          >
            <h2 className="text-base font-semibold text-navy">Create department</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                required
                value={deptNameInput}
                onChange={(e) => setDeptNameInput(e.target.value)}
                placeholder="Department name (e.g. Finance)"
                className="rounded border border-border bg-canvas px-3 py-2 text-sm"
              />
              <input
                value={deptDescInput}
                onChange={(e) => setDeptDescInput(e.target.value)}
                placeholder="Description (optional)"
                className="rounded border border-border bg-canvas px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={submittingDept || !deptNameInput.trim()}
              className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
            >
              {submittingDept ? "Creating…" : "Create department"}
            </button>
          </form>

          <div className="divide-y divide-border rounded-card border border-border bg-surface">
            {departments.map((d) => (
              <div key={d.id} className="flex items-center justify-between gap-4 px-5 py-3">
                <div>
                  <p className="font-medium text-navy">{d.name}</p>
                  {d.description && (
                    <p className="text-xs text-on-surface-variant">{d.description}</p>
                  )}
                </div>
                <button
                  type="button"
                  disabled={busyId === d.id}
                  onClick={() => void deactivateDepartment(d.id, d.name)}
                  className="rounded px-3 py-1 text-xs font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50"
                >
                  Deactivate
                </button>
              </div>
            ))}
            {departments.length === 0 && (
              <p className="px-5 py-6 text-center text-sm text-on-surface-variant">
                No departments configured yet.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
