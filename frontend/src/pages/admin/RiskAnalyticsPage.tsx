/**
 * Risk Analytics page (W-11) — organisation-wide risk posture dashboard.
 *
 * Shows aggregate tier distribution, dimension averages, flagged employees,
 * and a score trend chart. Admin-only (enforced by route guard + API).
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface TierDistribution {
  tier: string;
  count: number;
}

interface DimensionAverage {
  dimension: string;
  average_score: number;
}

interface TrendEntry {
  recorded_at: string;
  avg_score: number;
}

interface RiskAnalytics {
  total_employees: number;
  flagged_employees: number;
  average_score: number;
  tier_distribution: TierDistribution[];
  dimension_averages: DimensionAverage[];
  recent_trend: TrendEntry[];
}

const TIER_LABELS: Record<string, string> = {
  critical: "Critical",
  high_risk: "High Risk",
  at_risk: "At Risk",
  developing: "Developing",
  aware: "Aware",
};

const TIER_ICONS: Record<string, string> = {
  critical: "error",
  high_risk: "warning",
  at_risk: "report",
  developing: "trending_up",
  aware: "check_circle",
};

const TIER_BG: Record<string, string> = {
  critical: "bg-risk-high-container text-risk-high",
  high_risk: "bg-risk-high-container text-risk-high",
  at_risk: "bg-risk-medium-container text-risk-medium",
  developing: "bg-risk-low-container text-risk-low",
  aware: "bg-risk-low-container text-risk-low",
};

const DIM_LABELS: Record<string, string> = {
  link_verification: "Link Verification",
  credential_hygiene: "Credential Hygiene",
  attachment_safety: "Attachment Safety",
  urgency_resistance: "Urgency Resistance",
  authority_resistance: "Authority Resistance",
  warning_compliance: "Warning Compliance",
  threat_reporting: "Threat Reporting",
  safe_browsing: "Safe Browsing",
  training_engagement: "Training Engagement",
};

export default function RiskAnalyticsPage() {
  const [data, setData] = useState<RiskAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const response = await api.get<RiskAnalytics>("/risk/analytics");
        setData(response.data);
      } catch {
        setError("Could not load risk analytics.");
      }
    })();
  }, []);

  if (error) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-8">
        <p className="text-sm text-red-600">{error}</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-8">
        <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>
      </div>
    );
  }

  // Simple SVG trend chart
  const trendPoints = data.recent_trend;
  const chartWidth = 400;
  const chartHeight = 120;
  const maxScore = 100;
  const minScore = Math.min(...trendPoints.map((p) => p.avg_score), 60);
  const range = maxScore - minScore || 1;

  const pathD = trendPoints
    .map((p, i) => {
      const x = (i / Math.max(trendPoints.length - 1, 1)) * chartWidth;
      const y = chartHeight - ((p.avg_score - minScore) / range) * chartHeight;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="mx-auto max-w-4xl px-6 py-8">
      <h1 className="text-xl font-semibold text-[var(--foreground)]">📊 Risk Analytics</h1>
      <p className="mb-6 text-sm text-[var(--muted-foreground)]">
        Organisation-wide risk posture — aggregates only, no personal data
      </p>

      {/* KPI cards */}
      <div className="mb-6 grid grid-cols-3 gap-4">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
          <p className="text-2xl font-bold">{data.total_employees}</p>
          <p className="text-xs text-[var(--muted-foreground)]">Employees scored</p>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
          <p className="text-2xl font-bold text-red-600">{data.flagged_employees}</p>
          <p className="text-xs text-[var(--muted-foreground)]">Flagged</p>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
          <p className="text-2xl font-bold">{data.average_score}</p>
          <p className="text-xs text-[var(--muted-foreground)]">Average score</p>
        </div>
      </div>

      {/* Tier distribution — colour + label + icon (a11y: never colour alone) */}
      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <h2 className="mb-3 text-sm font-semibold">Tier distribution</h2>
        <div className="flex flex-wrap gap-3">
          {data.tier_distribution.map((t) => (
            <div
              key={t.tier}
              className={`flex items-center gap-2 rounded-full px-3 py-1 ${TIER_BG[t.tier] ?? "bg-slate-100 text-slate-700"}`}
            >
              <span
                className="material-symbols-outlined text-[16px]"
                aria-hidden="true"
              >
                {TIER_ICONS[t.tier] ?? "circle"}
              </span>
              <span className="text-sm font-medium">
                {TIER_LABELS[t.tier] || t.tier}: <strong className="tabular-nums">{t.count}</strong>
              </span>
            </div>
          ))}
          {data.tier_distribution.length === 0 && (
            <p className="text-sm text-[var(--muted-foreground)]">No profiles yet</p>
          )}
        </div>
      </div>

      {/* Dimension averages */}
      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <h2 className="mb-3 text-sm font-semibold">Dimension averages</h2>
        <div className="space-y-2">
          {data.dimension_averages.map((d) => (
            <div key={d.dimension} className="flex items-center gap-3">
              <span className="w-40 text-sm text-[var(--muted-foreground)]">
                {DIM_LABELS[d.dimension] || d.dimension}
              </span>
              <div className="h-3 flex-1 rounded-full bg-[var(--border)]">
                <div
                  className="h-3 rounded-full bg-[var(--accent)]"
                  style={{ width: `${d.average_score}%` }}
                />
              </div>
              <span className="w-10 text-right text-sm font-medium">{d.average_score}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Trend chart */}
      {trendPoints.length > 1 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h2 className="mb-3 text-sm font-semibold">Score trend (last {trendPoints.length} days)</h2>
          <svg
            viewBox={`0 0 ${chartWidth} ${chartHeight}`}
            className="w-full"
            style={{ maxHeight: 160 }}
          >
            <path d={pathD} fill="none" stroke="var(--accent)" strokeWidth="2" />
            {trendPoints.map((p, i) => {
              const x = (i / Math.max(trendPoints.length - 1, 1)) * chartWidth;
              const y = chartHeight - ((p.avg_score - minScore) / range) * chartHeight;
              return <circle key={i} cx={x} cy={y} r="3" fill="var(--accent)" />;
            })}
          </svg>
          <div className="mt-1 flex justify-between text-xs text-[var(--muted-foreground)]">
            <span>{trendPoints[0]?.recorded_at.slice(0, 10)}</span>
            <span>{trendPoints[trendPoints.length - 1]?.recorded_at.slice(0, 10)}</span>
          </div>
        </div>
      )}
    </div>
  );
}