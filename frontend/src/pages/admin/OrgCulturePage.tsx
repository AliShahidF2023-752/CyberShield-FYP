/**
 * Organisation Security Culture Intelligence dashboard (N11 — Part 6.6).
 *
 * Readiness-language dashboards (org + department), participation, assessment
 * performance, weak knowledge areas, reporting behaviour, improvement trends,
 * outstanding assignments, and intervention recommendations — all k-suppressed.
 *
 * Org-context only: personal-context data is NEVER shown here (N-1). Manager/admin
 * access is enforced by the route guard + the API.
 */

import { useCallback, useEffect, useState } from "react";
import api from "../../lib/api";
import { getStoredUser } from "../../lib/auth";

interface Readiness {
  value: number | null;
  label?: string;
  suppressed: boolean;
  reason?: string;
  group_size: number;
}

interface Metric {
  value: number | null;
  suppressed: boolean;
  reason?: string;
  group_size: number;
  enrolled?: number;
  total?: number;
  reporters?: number;
}

interface OrgDashboard {
  org_id: string;
  members: number;
  readiness: Readiness;
  participation: Metric;
  assessment_performance: Metric;
  weak_knowledge_areas: { dimension: string; mean_score: number; group_size: number }[];
  reporting_behaviour: Metric;
  improvement_trend: { current_mean: number | null; trend: number | null; note?: string; suppressed?: boolean };
  outstanding_assignments: { value: number | null; suppressed: boolean; group_size: number };
  disclaimer: string;
  k_threshold: number;
}

interface Department {
  id: string;
  name: string;
}

interface Intervention {
  department: string;
  department_id: string;
  members: number;
  recommendations: string[];
}

interface OrgSettings {
  members_visibility: string;
  external_lookups_enabled: boolean;
  security_contact_email: string | null;
  security_contact_name: string | null;
  reporting_links: string[];
  k_threshold: number;
}

const READINESS_COLORS: Record<string, string> = {
  "Needs focus": "bg-red-100 text-red-800",
  Building: "bg-orange-100 text-orange-800",
  Developing: "bg-amber-100 text-amber-800",
  Strong: "bg-blue-100 text-blue-800",
  Resilient: "bg-green-100 text-green-800",
};

function SuppressedBadge({ reason }: { reason?: string }) {
  return (
    <span className="rounded bg-slate-100 px-2 py-1 text-xs text-slate-600">
      Suppressed (k-anonymity){reason ? `: ${reason}` : ""}
    </span>
  );
}

export default function OrgCulturePage() {
  const isAdmin = getStoredUser()?.role === "company_admin";
  const [dashboard, setDashboard] = useState<OrgDashboard | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [selectedDept, setSelectedDept] = useState<string>("");
  const [deptDashboard, setDeptDashboard] = useState<Record<string, unknown> | null>(null);
  const [interventions, setInterventions] = useState<Intervention[]>([]);
  const [settings, setSettings] = useState<OrgSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<"overview" | "departments" | "interventions" | "settings">("overview");

  const load = useCallback(async () => {
    setErr(null);
    try {
      const [dashResp, deptResp, intResp, setResp] = await Promise.all([
        api.get("/org-culture/dashboard"),
        api.get("/org-culture/departments"),
        isAdmin ? api.get("/org-culture/interventions") : Promise.resolve({ data: [] }),
        api.get("/org-culture/settings"),
      ]);
      setDashboard(dashResp.data);
      setDepartments(deptResp.data);
      setInterventions(intResp.data);
      setSettings(setResp.data);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load org culture data");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void load();
  }, [load]);

  const loadDepartment = async (id: string) => {
    setSelectedDept(id);
    if (!id) {
      setDeptDashboard(null);
      return;
    }
    try {
      const resp = await api.get(`/org-culture/department/${id}`);
      setDeptDashboard(resp.data);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load department");
    }
  };

  if (loading) {
    return <div className="p-6 text-sm text-[var(--muted-foreground)]">Loading…</div>;
  }

  return (
    <div className="mx-auto max-w-5xl p-6">
      <h2 className="mb-1 text-xl font-semibold">Security Culture</h2>
      <p className="mb-1 text-sm text-[var(--muted-foreground)]">
        Organisation readiness and training insights. Aggregates are k-anonymity protected.
      </p>
      {dashboard && (
        <p className="mb-4 text-xs text-[var(--muted-foreground)]">{dashboard.disclaimer}</p>
      )}

      {err && (
        <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {err}
        </div>
      )}

      {/* Tabs */}
      <div className="mb-5 flex gap-2 border-b border-[var(--border)]">
        {(
          isAdmin
            ? (["overview", "departments", "interventions", "settings"] as const)
            : (["overview", "departments", "settings"] as const)
        ).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium capitalize ${
              tab === t
                ? "border-[var(--accent)] text-[var(--accent)]"
                : "border-transparent text-[var(--muted-foreground)]"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "overview" && dashboard && (
        <div className="space-y-5">
          {/* Readiness */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-2 text-sm font-semibold">Organisation readiness</div>
            {dashboard.readiness.suppressed ? (
              <SuppressedBadge reason={dashboard.readiness.reason} />
            ) : (
              <div className="flex items-center gap-4">
                <div className="text-4xl font-bold">{dashboard.readiness.value}</div>
                <div>
                  <span
                    className={`rounded px-3 py-1 text-sm font-medium ${
                      READINESS_COLORS[dashboard.readiness.label ?? ""] ?? "bg-slate-100"
                    }`}
                  >
                    {dashboard.readiness.label}
                  </span>
                  <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                    Across {dashboard.readiness.group_size} members
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Metric cards */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <MetricCard
              title="Members"
              value={String(dashboard.members)}
            />
            <MetricCard
              title="Participation"
              metric={dashboard.participation}
              suffix="%"
            />
            <MetricCard
              title="Assessment avg"
              metric={dashboard.assessment_performance}
            />
            <MetricCard
              title="Reporting"
              metric={dashboard.reporting_behaviour}
              suffix="%"
            />
          </div>

          {/* Weak knowledge areas */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-3 text-sm font-semibold">Weak knowledge areas</div>
            {dashboard.weak_knowledge_areas.length === 0 ? (
              <div className="text-sm text-[var(--muted-foreground)]">
                No weak areas detected (or groups too small to report).
              </div>
            ) : (
              <div className="space-y-2">
                {dashboard.weak_knowledge_areas.map((w) => (
                  <div key={w.dimension} className="flex items-center justify-between">
                    <span className="text-sm capitalize">{w.dimension.replace(/_/g, " ")}</span>
                    <span className="text-sm font-medium">{w.mean_score}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Outstanding assignments + trend */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
              <div className="mb-2 text-sm font-semibold">Outstanding assignments</div>
              {dashboard.outstanding_assignments.suppressed ? (
                <SuppressedBadge />
              ) : (
                <div className="text-2xl font-bold">
                  {dashboard.outstanding_assignments.value}
                </div>
              )}
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
              <div className="mb-2 text-sm font-semibold">Improvement trend</div>
              {dashboard.improvement_trend.current_mean !== null ? (
                <div className="text-sm">
                  <div className="text-2xl font-bold">{dashboard.improvement_trend.current_mean}</div>
                  <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                    {dashboard.improvement_trend.note ?? "Current mean readiness"}
                  </div>
                </div>
              ) : (
                <div className="text-sm text-[var(--muted-foreground)]">Not enough history yet.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === "departments" && (
        <div className="space-y-4">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-2 text-sm font-semibold">Select a department</div>
            <select
              value={selectedDept}
              onChange={(e) => void loadDepartment(e.target.value)}
              className="rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
            >
              <option value="">— choose —</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
          {deptDashboard && (
            <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
              <div className="mb-2 text-sm font-semibold">
                {(deptDashboard as Record<string, string>).department_name}
              </div>
              <div className="text-sm text-[var(--muted-foreground)]">
                Members: {(deptDashboard as Record<string, number>).members}
              </div>
              {((deptDashboard as Record<string, Readiness>).readiness?.suppressed) ? (
                <div className="mt-2">
                  <SuppressedBadge reason={(deptDashboard as Record<string, Readiness>).readiness?.reason} />
                </div>
              ) : (
                <div className="mt-2 text-2xl font-bold">
                  {(deptDashboard as Record<string, Readiness>).readiness?.value}
                  <span className="ml-2 text-sm font-normal">
                    {(deptDashboard as Record<string, Readiness>).readiness?.label}
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === "interventions" && (
        <div className="space-y-3">
          {interventions.length === 0 ? (
            <div className="text-sm text-[var(--muted-foreground)]">
              No intervention recommendations (all departments are healthy or groups too small).
            </div>
          ) : (
            interventions.map((iv) => (
              <div key={iv.department_id} className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
                <div className="text-sm font-semibold">{iv.department}</div>
                <div className="text-xs text-[var(--muted-foreground)]">{iv.members} members</div>
                <ul className="mt-2 list-disc pl-5 text-sm">
                  {iv.recommendations.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "settings" && settings && (
        <OrgSettingsEditor settings={settings} onSaved={load} readOnly={!isAdmin} />
      )}
    </div>
  );
}

/** Editable W-65 organisation settings (visibility, external lookups, k, security contact). */
function OrgSettingsEditor({
  settings,
  onSaved,
  readOnly = false,
}: {
  settings: OrgSettings;
  onSaved: () => void;
  readOnly?: boolean;
}) {
  const [membersVisibility, setMembersVisibility] = useState(settings.members_visibility);
  const [externalLookups, setExternalLookups] = useState(settings.external_lookups_enabled);
  const [kThreshold, setKThreshold] = useState(settings.k_threshold);
  const [contactName, setContactName] = useState(settings.security_contact_name ?? "");
  const [contactEmail, setContactEmail] = useState(settings.security_contact_email ?? "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      await api.put("/org-culture/settings", {
        members_visibility: membersVisibility,
        external_lookups_enabled: externalLookups,
        k_threshold: kThreshold,
        security_contact_name: contactName || null,
        security_contact_email: contactEmail || null,
      });
      setMsg("Settings saved — a new audited version was created.");
      onSaved();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save settings");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
      <div className="mb-3 text-sm font-semibold">Organisation settings</div>
      <div className="space-y-4 text-sm">
        <div>
          <label className="mb-1 block text-sm font-medium">Member visibility</label>
          <select
            value={membersVisibility}
            onChange={(e) => setMembersVisibility(e.target.value)}
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          >
            <option value="aggregate_only">Aggregate only (most private)</option>
            <option value="manager_individual">Direct manager sees individual org outcomes</option>
            <option value="admin_individual">Admin sees individual org outcomes</option>
          </select>
          <p className="mt-1 text-xs text-[var(--muted-foreground)]">
            Controls which org-context training/simulation outcomes managers and admins can see.
            Personal-context data is never visible regardless of this setting.
          </p>
        </div>

        <div className="flex items-center justify-between">
          <div>
            <div className="text-sm font-medium">External lookups</div>
            <div className="text-xs text-[var(--muted-foreground)]">
              Threat-intelligence / breach lookups (OFF by default, N-5). Sends only a domain or
              hash, never message content.
            </div>
          </div>
          <input
            type="checkbox"
            checked={externalLookups}
            onChange={(e) => setExternalLookups(e.target.checked)}
            className="h-5 w-5"
          />
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium">
            k-anonymity threshold — {kThreshold}
          </label>
          <input
            type="number"
            min={3}
            max={10}
            value={kThreshold}
            onChange={(e) => setKThreshold(Number(e.target.value))}
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          />
          <p className="mt-1 text-xs text-[var(--muted-foreground)]">
            Aggregates with fewer than k contributors are suppressed (3–10, default 5).
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="mb-1 block text-sm font-medium">Security contact name</label>
            <input
              type="text"
              value={contactName}
              onChange={(e) => setContactName(e.target.value)}
              className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium">Security contact email</label>
            <input
              type="email"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
            />
          </div>
        </div>
      </div>

      {msg && (
        <p className="mt-3 text-sm text-green-700" role="status">
          {msg}
        </p>
      )}
      {err && (
        <p className="mt-3 text-sm text-red-600" role="alert">
          {err}
        </p>
      )}

      {!readOnly && (
        <button
          disabled={busy}
          onClick={() => void save()}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Saving…" : "Save settings"}
        </button>
      )}
      {readOnly && (
        <p className="mt-3 text-xs text-[var(--muted-foreground)]">
          Organisation policy settings can only be changed by a Company Admin.
        </p>
      )}

      <div className="mt-3 rounded bg-amber-50 p-3 text-xs text-amber-800">
        Personal-context data (personal assessments, incidents, toolkit results, assistant chats) is
        NEVER visible to the organisation, regardless of these settings.
      </div>
    </div>
  );
}

function MetricCard({
  title,
  value,
  metric,
  suffix,
}: {
  title: string;
  value?: string;
  metric?: Metric;
  suffix?: string;
}) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
      <div className="text-xs text-[var(--muted-foreground)]">{title}</div>
      {metric ? (
        metric.suppressed ? (
          <div className="mt-1 text-xs text-slate-500">Suppressed</div>
        ) : (
          <div className="text-2xl font-bold">
            {metric.value}
            {suffix}
          </div>
        )
      ) : (
        <div className="text-2xl font-bold">{value}</div>
      )}
    </div>
  );
}