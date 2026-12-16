/**
 * W-05: Admin dashboard — organisation security overview.
 *
 * KPI cards: employees tested, click rate, credential submission rate,
 * reporting rate. Recent campaigns list. Admin-only (route guard + API).
 */

import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";

interface DashboardKPI {
  total_employees: number;
  employees_tested: number;
  click_rate: number;
  credential_submission_rate: number;
  reporting_rate: number;
  active_campaigns: number;
}

interface RecentCampaign {
  id: string;
  name: string;
  status: string;
  launched_at: string | null;
  target_count: number;
}

interface DashboardOverview {
  kpi: DashboardKPI;
  recent_campaigns: RecentCampaign[];
}

const STATUS_COLORS: Record<string, string> = {
  draft: "bg-slate-100 text-slate-700",
  pending_approval: "bg-amber-100 text-amber-800",
  approved: "bg-blue-100 text-blue-800",
  active: "bg-green-100 text-green-800",
  completed: "bg-slate-100 text-slate-700",
  archived: "bg-slate-100 text-slate-600",
};

const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  pending_approval: "Pending approval",
  approved: "Approved",
  active: "Running",
  completed: "Completed",
  archived: "Archived",
};

export default function AdminDashboardPage() {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const response = await api.get<DashboardOverview>("/dashboard/overview");
        setData(response.data);
      } catch {
        setError("Could not load dashboard data.");
      }
    })();
  }, []);

  if (error) {
    return (
      <div className="p-8">
        <p className="text-sm text-red-600">{error}</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="p-8">
        <p className="text-sm text-on-surface-variant">Loading…</p>
      </div>
    );
  }

  const { kpi, recent_campaigns } = data;

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-bold text-navy">Security overview</h1>
          <p className="text-sm text-on-surface-variant mt-1">
            Organisation-wide phishing resilience and training completion.
          </p>
        </div>
        <Link
          to="/admin/campaigns/new"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-card bg-navy text-white font-medium hover:bg-navy-dark transition-colors"
        >
          <span className="material-symbols-outlined text-[18px]">add</span>
          New campaign
        </Link>
      </div>

      {/* KPI cards */}
      <section aria-label="Key metrics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          label="Employees tested"
          value={kpi.employees_tested}
          sublabel={`${Math.round((kpi.employees_tested / Math.max(kpi.total_employees, 1)) * 100)}% of active`}
          icon="group"
        />
        <KPICard
          label="Click rate"
          value={`${kpi.click_rate}%`}
          sublabel="Of emails sent"
          icon="ads_click"
          tone={kpi.click_rate > 20 ? "high" : kpi.click_rate > 10 ? "medium" : "low"}
        />
        <KPICard
          label="Credential submission"
          value={`${kpi.credential_submission_rate}%`}
          sublabel="Of emails sent"
          icon="lock"
          tone={kpi.credential_submission_rate > 5 ? "high" : "low"}
        />
        <KPICard
          label="Reporting rate"
          value={`${kpi.reporting_rate}%`}
          sublabel="Reported phishing"
          icon="flag"
          tone={kpi.reporting_rate > 40 ? "low" : "medium"}
        />
      </section>

      {/* Recent campaigns */}
      <section className="bg-surface border border-border rounded-card">
        <header className="flex items-center justify-between px-6 py-4 border-b border-border">
          <h2 className="text-base font-semibold text-navy">Recent campaigns</h2>
          <Link to="/admin/campaigns" className="text-sm text-navy hover:underline">
            View all
          </Link>
        </header>

        {recent_campaigns.length === 0 ? (
          <div className="px-6 py-10 text-center">
            <span className="material-symbols-outlined text-4xl text-outline mb-2">campaign</span>
            <p className="text-sm text-on-surface-variant">
              No campaigns yet. Create your first campaign to start testing.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {recent_campaigns.map((c) => (
              <li key={c.id}>
                <Link
                  to={`/admin/campaigns/${c.id}`}
                  className="flex items-center justify-between gap-4 px-6 py-4 hover:bg-canvas transition-colors"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-navy truncate">{c.name}</p>
                    <p className="text-xs text-on-surface-variant mt-0.5">
                      {c.target_count} targets
                      {c.launched_at ? ` · Launched ${new Date(c.launched_at).toLocaleDateString()}` : ""}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 px-2.5 py-1 rounded-full text-xs font-medium ${STATUS_COLORS[c.status] ?? "bg-slate-100 text-slate-700"}`}
                  >
                    {STATUS_LABELS[c.status] ?? c.status}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Quick business setup & management actions */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Link
          to="/admin/employees"
          className="flex items-start gap-3 rounded-card border border-border bg-surface p-4 hover:border-navy transition-colors"
        >
          <span className="material-symbols-outlined text-navy">badge</span>
          <div>
            <p className="text-sm font-semibold text-navy">People &amp; Credentials</p>
            <p className="text-xs text-on-surface-variant mt-0.5">
              Add departments, managers, and employees &amp; generate web logins.
            </p>
          </div>
        </Link>
        <Link
          to="/admin/settings"
          className="flex items-start gap-3 rounded-card border border-border bg-surface p-4 hover:border-navy transition-colors"
        >
          <span className="material-symbols-outlined text-navy">settings</span>
          <div>
            <p className="text-sm font-semibold text-navy">Business Configuration</p>
            <p className="text-xs text-on-surface-variant mt-0.5">
              Timezone, data retention, and approved email domains.
            </p>
          </div>
        </Link>
        <Link
          to="/admin/org-culture"
          className="flex items-start gap-3 rounded-card border border-border bg-surface p-4 hover:border-navy transition-colors"
        >
          <span className="material-symbols-outlined text-navy">diversity_3</span>
          <div>
            <p className="text-sm font-semibold text-navy">Culture &amp; Privacy Policy</p>
            <p className="text-xs text-on-surface-variant mt-0.5">
              k-anonymity threshold, member visibility, and security contacts.
            </p>
          </div>
        </Link>
      </section>
    </div>
  );
}

function KPICard({
  label,
  value,
  sublabel,
  icon,
  tone,
}: {
  label: string;
  value: number | string;
  sublabel: string;
  icon: string;
  tone?: "low" | "medium" | "high";
}) {
  const toneColor =
    tone === "high" ? "text-risk-high" : tone === "medium" ? "text-risk-medium" : "text-risk-low";

  return (
    <article className="bg-surface border border-border rounded-card p-5 flex flex-col gap-2">
      <header className="flex items-center justify-between">
        <h3 className="text-xs font-medium text-on-surface-variant uppercase tracking-wide">
          {label}
        </h3>
        <span className="material-symbols-outlined text-[20px] text-navy">{icon}</span>
      </header>
      <p className={`text-3xl font-bold tabular-nums ${tone ? toneColor : "text-navy"}`}>
        {value}
      </p>
      <p className="text-xs text-on-surface-variant">{sublabel}</p>
    </article>
  );
}