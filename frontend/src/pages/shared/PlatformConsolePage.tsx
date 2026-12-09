/**
 * Super Admin platform console (P2-2, UC-04/31; W-32/33; US-04/33).
 *
 * Aggregates-only dashboard + company lifecycle (create / suspend /
 * reactivate / invite first admin). No personal data is ever displayed.
 */

import { useState, useEffect, useCallback } from "react";
import api from "../../lib/api";

interface CompanyAggregates {
  id: string;
  name: string;
  active: boolean;
  employee_count: number;
  campaign_count: number;
  click_rate: number | null;
}

interface PlatformOverview {
  total_companies: number;
  active_companies: number;
  suspended_companies: number;
  total_employees: number;
  total_managers: number;
  total_campaigns: number;
  active_campaigns: number;
  avg_click_rate: number | null;
  companies: CompanyAggregates[];
}

interface CompanyResponse {
  id: string;
  name: string;
  slug: string;
  country: string;
  timezone: string;
  active: boolean;
  created_at: string;
}

export default function PlatformConsolePage() {
  const [overview, setOverview] = useState<PlatformOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  // Create-company form
  const [newName, setNewName] = useState("");
  const [newCountry, setNewCountry] = useState("PK");
  const [creating, setCreating] = useState(false);

  // Invite-admin form
  const [inviteFor, setInviteFor] = useState<string | null>(null);
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteResult, setInviteResult] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await api.get<PlatformOverview>("/platform/overview");
      setOverview(r.data);
    } catch {
      setError("Could not load platform overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createCompany() {
    if (newName.trim().length < 2) return;
    setCreating(true);
    setActionMsg(null);
    try {
      await api.post<CompanyResponse>("/platform/companies", {
        name: newName.trim(),
        country: newCountry.trim() || "PK",
        timezone: "Asia/Karachi",
        approved_email_domains: [],
      });
      setActionMsg(`Company "${newName.trim()}" created.`);
      setNewName("");
      void load();
    } catch (e) {
      const status = (e as { response?: { status?: number } })?.response?.status;
      setActionMsg(status === 409 ? "A company with that name already exists." : "Create failed.");
    } finally {
      setCreating(false);
    }
  }

  async function suspendCompany(id: string, name: string) {
    setActionMsg(null);
    try {
      await api.post(`/platform/companies/${id}/suspend`);
      setActionMsg(`"${name}" suspended — users blocked, data retained.`);
      void load();
    } catch {
      setActionMsg("Suspend failed.");
    }
  }

  async function reactivateCompany(id: string, name: string) {
    setActionMsg(null);
    try {
      await api.post(`/platform/companies/${id}/reactivate`);
      setActionMsg(`"${name}" reactivated.`);
      void load();
    } catch {
      setActionMsg("Reactivate failed.");
    }
  }

  async function inviteAdmin() {
    if (!inviteFor || inviteName.trim().length < 2 || !inviteEmail.includes("@")) return;
    setInviteResult(null);
    try {
      const r = await api.post<{ temporary_password: string; email: string }>(
        `/platform/companies/${inviteFor}/invite-admin`,
        { name: inviteName.trim(), email: inviteEmail.trim() }
      );
      setInviteResult(
        `Admin ${r.data.email} created. Temporary password (shown once): ${r.data.temporary_password}`
      );
      setInviteFor(null);
      setInviteName("");
      setInviteEmail("");
    } catch {
      setInviteResult("Invite failed.");
    }
  }

  if (loading) return <div className="p-6 text-slate-500">Loading platform…</div>;
  if (error || !overview) return <div className="p-6 text-red-600">{error ?? "No data"}</div>;

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-800">Platform Console</h1>
        <p className="text-sm text-slate-500 mt-1">
          Aggregates only — no personal data is shown anywhere on this page.
        </p>
      </div>

      {/* Aggregate cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {[
          ["Companies", overview.total_companies, `${overview.active_companies} active · ${overview.suspended_companies} suspended`],
          ["Employees", overview.total_employees, ""],
          ["Campaigns", overview.total_campaigns, `${overview.active_campaigns} active`],
          ["Avg click rate", overview.avg_click_rate !== null ? `${overview.avg_click_rate}%` : "—", "platform-wide"],
        ].map(([label, value, sub]) => (
          <div key={String(label)} className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-2xl font-bold text-slate-800">{value}</div>
            <div className="text-sm text-slate-600 mt-1">{label}</div>
            {sub ? <div className="text-xs text-slate-400 mt-0.5">{sub}</div> : null}
          </div>
        ))}
      </div>

      {actionMsg && (
        <div className="p-3 bg-blue-50 border border-blue-200 rounded text-sm text-blue-800">
          {actionMsg}
        </div>
      )}

      {/* Create company */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-sm font-semibold text-slate-700 mb-3">Create organisation</h2>
        <div className="flex flex-wrap gap-3 items-end">
          <div>
            <label className="block text-xs text-slate-500 mb-1" htmlFor="new-name">Name</label>
            <input
              id="new-name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
              placeholder="Acme Corp"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-500 mb-1" htmlFor="new-country">Country</label>
            <input
              id="new-country"
              value={newCountry}
              onChange={(e) => setNewCountry(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm w-20"
            />
          </div>
          <button
            onClick={() => void createCompany()}
            disabled={creating || newName.trim().length < 2}
            className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
          >
            {creating ? "Creating…" : "Create"}
          </button>
        </div>
      </div>

      {/* Company table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Company</th>
              <th className="text-left px-4 py-3 font-medium">Status</th>
              <th className="text-right px-4 py-3 font-medium">Employees</th>
              <th className="text-right px-4 py-3 font-medium">Campaigns</th>
              <th className="text-right px-4 py-3 font-medium">Click rate</th>
              <th className="text-right px-4 py-3 font-medium">Actions</th>
            </tr>
          </thead>
          <tbody>
            {overview.companies.map((c) => (
              <tr key={c.id} className="border-t border-slate-100">
                <td className="px-4 py-3 font-medium text-slate-800">{c.name}</td>
                <td className="px-4 py-3">
                  <span
                    className={`text-xs font-medium px-2 py-1 rounded ${
                      c.active ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
                    }`}
                  >
                    {c.active ? "Active" : "Suspended"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">{c.employee_count}</td>
                <td className="px-4 py-3 text-right">{c.campaign_count}</td>
                <td className="px-4 py-3 text-right">
                  {c.click_rate !== null ? `${c.click_rate}%` : "—"}
                </td>
                <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                  {c.active ? (
                    <button
                      onClick={() => void suspendCompany(c.id, c.name)}
                      className="text-xs text-red-600 hover:underline"
                    >
                      Suspend
                    </button>
                  ) : (
                    <button
                      onClick={() => void reactivateCompany(c.id, c.name)}
                      className="text-xs text-green-600 hover:underline"
                    >
                      Reactivate
                    </button>
                  )}
                  <button
                    onClick={() => {
                      setInviteFor(c.id);
                      setInviteResult(null);
                    }}
                    className="text-xs text-blue-600 hover:underline"
                  >
                    Invite admin
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Invite admin modal */}
      {inviteFor && (
        <div className="bg-white rounded-xl border border-slate-200 p-6">
          <h2 className="text-sm font-semibold text-slate-700 mb-3">Invite first admin</h2>
          <div className="flex flex-wrap gap-3 items-end">
            <div>
              <label className="block text-xs text-slate-500 mb-1" htmlFor="inv-name">Name</label>
              <input
                id="inv-name"
                value={inviteName}
                onChange={(e) => setInviteName(e.target.value)}
                className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1" htmlFor="inv-email">Email</label>
              <input
                id="inv-email"
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <button
              onClick={() => void inviteAdmin()}
              disabled={inviteName.trim().length < 2 || !inviteEmail.includes("@")}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              Send invite
            </button>
            <button
              onClick={() => setInviteFor(null)}
              className="px-4 py-2 text-sm text-slate-500 hover:underline"
            >
              Cancel
            </button>
          </div>
          {inviteResult && (
            <p className="mt-3 text-sm text-slate-700 bg-amber-50 border border-amber-200 rounded p-3">
              {inviteResult}
            </p>
          )}
        </div>
      )}
    </div>
  );
}