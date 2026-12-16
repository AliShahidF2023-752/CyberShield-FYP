/**
 * W-05: Manager dashboard — department / team scoped security overview.
 *
 * Shows the signed-in manager's scope KPIs (department or team): employees,
 * flagged employees, average risk score, click / credential / reporting rates,
 * and pending approvals (department managers). Scope is derived server-side
 * from the role — no scope parameters are sent.
 */

import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import api from "../lib/api";

interface ScopedOverview {
  scope: string;
  scope_name: string;
  total_employees: number;
  employees_tested: number;
  flagged_employees: number;
  average_score: number;
  click_rate: number;
  credential_submission_rate: number;
  reporting_rate: number;
  pending_approvals: number;
}

function scoreTone(score: number): "low" | "medium" | "high" {
  if (score >= 75) return "low";
  if (score >= 55) return "medium";
  return "high";
}

export default function ManagerDashboardPage() {
  const [data, setData] = useState<ScopedOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const response = await api.get<ScopedOverview>("/dashboard/overview-scoped");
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

  const isDept = data.scope === "department";
  const isCompany = data.scope === "company";
  const title = isDept
    ? "Department Dashboard"
    : isCompany
      ? "Organisation Dashboard"
      : "Team Dashboard";

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-bold text-navy">{title}</h1>
          <p className="text-sm text-on-surface-variant mt-1">
            {isDept ? "Department: " : isCompany ? "Scope: " : "Team: "}
            <span className="font-medium text-navy">{data.scope_name}</span>
          </p>
          <p className="text-xs text-on-surface-variant mt-1">
            Scores are illustrative resilience indicators derived from training and simulated
            activity — not a verified security rating.
          </p>
        </div>
        {isDept && (
          <Link
            to="/department/campaigns"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-card bg-navy text-white font-medium hover:bg-navy-dark transition-colors"
          >
            <span className="material-symbols-outlined text-[18px]">campaign</span>
            Manage campaigns
          </Link>
        )}
      </div>

      {/* Pending approvals banner (department managers) */}
      {isDept && data.pending_approvals > 0 && (
        <div className="flex items-center gap-3 bg-amber-50 border border-amber-200 rounded-card px-5 py-4">
          <span className="material-symbols-outlined text-amber-600">pending_actions</span>
          <p className="text-sm text-amber-800">
            <span className="font-semibold">{data.pending_approvals}</span> campaign
            {data.pending_approvals === 1 ? "" : "s"} awaiting your approval.
          </p>
          <Link
            to="/department/campaigns"
            className="ml-auto text-sm font-medium text-amber-800 hover:underline"
          >
            Review
          </Link>
        </div>
      )}

      {/* KPI cards */}
      <section aria-label="Key metrics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          label="Employees"
          value={data.total_employees}
          sublabel={`${data.employees_tested} tested in simulations`}
          icon="group"
        />
        <KPICard
          label="Needs focus"
          value={data.flagged_employees}
          sublabel="Below score 55 with 2+ clicks"
          icon="flag"
          tone={data.flagged_employees > 0 ? "high" : "low"}
        />
        <KPICard
          label="Average resilience score"
          value={data.average_score}
          sublabel="Higher is more resilient"
          icon="monitoring"
          tone={scoreTone(data.average_score)}
        />
        <KPICard
          label="Click rate"
          value={`${data.click_rate}%`}
          sublabel="Of emails sent"
          icon="ads_click"
          tone={data.click_rate > 20 ? "high" : data.click_rate > 10 ? "medium" : "low"}
        />
      </section>

      {/* Secondary metrics */}
      <section className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <article className="bg-surface border border-border rounded-card p-5 flex items-center justify-between">
          <div>
            <h3 className="text-xs font-medium text-on-surface-variant uppercase tracking-wide">
              Credential submission
            </h3>
            <p className="text-2xl font-bold tabular-nums text-navy mt-1">
              {data.credential_submission_rate}%
            </p>
          </div>
          <span className="material-symbols-outlined text-[28px] text-navy">lock</span>
        </article>
        <article className="bg-surface border border-border rounded-card p-5 flex items-center justify-between">
          <div>
            <h3 className="text-xs font-medium text-on-surface-variant uppercase tracking-wide">
              Reporting rate
            </h3>
            <p className="text-2xl font-bold tabular-nums text-risk-low mt-1">
              {data.reporting_rate}%
            </p>
          </div>
          <span className="material-symbols-outlined text-[28px] text-risk-low">flag</span>
        </article>
      </section>

      {/* Quick links */}
      <section className="bg-surface border border-border rounded-card">
        <header className="px-6 py-4 border-b border-border">
          <h2 className="text-base font-semibold text-navy">Quick actions</h2>
        </header>
        <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-border">
          <QuickLink
            to={
              isDept
                ? "/department/campaigns"
                : isCompany
                  ? "/admin/campaigns"
                  : "/team/campaigns"
            }
            icon="campaign"
            label="Campaigns"
          />
          {isDept && <QuickLink to="/department/reports" icon="description" label="Reports" />}
          <QuickLink
            to={
              isDept
                ? "/department/org-culture"
                : isCompany
                  ? "/admin/org-culture"
                  : "/team/org-culture"
            }
            icon="diversity_3"
            label="Security culture"
          />
        </div>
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

function QuickLink({ to, icon, label }: { to: string; icon: string; label: string }) {
  return (
    <Link to={to} className="flex items-center gap-3 px-6 py-4 hover:bg-canvas transition-colors">
      <span className="material-symbols-outlined text-[20px] text-navy">{icon}</span>
      <span className="text-sm font-medium text-navy">{label}</span>
    </Link>
  );
}