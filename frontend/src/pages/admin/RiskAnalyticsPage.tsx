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

// Spec 1.4: readiness language replaces risk labels in the UI. The DB tier enum
// is unchanged; only these user-facing labels differ.
const TIER_LABELS: Record<string, string> = {
  critical: "Needs focus",
  high_risk: "Building",
  at_risk: "Developing",
  developing: "Strong",
  aware: "Resilient",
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

  // Simple SVG trend chart — line + area, with a Y-axis scale and reference
  // gridlines so the vertical position of each point is readable.
  const trendPoints = data.recent_trend;
  const chartWidth = 400;
  const chartHeight = 120;
  const maxScore = 100;
  const scores = trendPoints.map((p) => p.avg_score);
  const minScore = Math.min(...scores, 60);
  const range = maxScore - minScore || 1;

  const xFor = (i: number) => (i / Math.max(trendPoints.length - 1, 1)) * chartWidth;
  const yFor = (s: number) => chartHeight - ((s - minScore) / range) * chartHeight;

  const pathD = trendPoints
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.avg_score).toFixed(1)}`)
    .join(" ");
  // Closed area under the line for a filled trend look.
  const areaD =
    trendPoints.length > 0
      ? `${pathD} L${xFor(trendPoints.length - 1).toFixed(1)},${chartHeight} L${xFor(0).toFixed(1)},${chartHeight} Z`
      : "";

  return (
    <div className="mx-auto max-w-4xl px-6 py-8">
      <h1 className="text-2xl font-semibold text-navy">Risk Analytics</h1>
      <p className="mb-1 text-sm text-[var(--muted-foreground)]">
        Organisation-wide resilience posture — aggregates only, no personal data
      </p>
      <p className="mb-6 text-xs text-[var(--muted-foreground)]">
        These figures are illustrative resilience indicators derived from training activity — they
        are not a verified security rating and must not be used as one.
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
          <p className="text-xs text-[var(--muted-foreground)]">
            Score below 55 with 2+ clicks
          </p>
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

      {/* Dimension averages — sorted weakest-first, colour-coded so low
          performers stand out (red < 60, amber 60–74, green ≥ 75). */}
      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <h2 className="mb-3 text-sm font-semibold">Dimension averages</h2>
        <div className="space-y-2">
          {[...data.dimension_averages]
            .sort((a, b) => a.average_score - b.average_score)
            .map((d) => {
              const score = d.average_score;
              const barColor =
                score < 60
                  ? "bg-red-500"
                  : score < 75
                    ? "bg-amber-500"
                    : "bg-emerald-500";
              return (
                <div key={d.dimension} className="flex items-center gap-3">
                  <span className="w-40 text-sm text-[var(--muted-foreground)]">
                    {DIM_LABELS[d.dimension] || d.dimension}
                  </span>
                  <div className="h-3 flex-1 rounded-full bg-[var(--border)]">
                    <div
                      className={`h-3 rounded-full ${barColor}`}
                      style={{ width: `${Math.min(score, 100)}%` }}
                    />
                  </div>
                  <span
                    className={`w-10 text-right text-sm font-medium tabular-nums ${
                      score < 60 ? "text-red-600" : ""
                    }`}
                  >
                    {score.toFixed(1)}
                  </span>
                </div>
              );
            })}
        </div>
      </div>

      {/* Trend chart — only shown once there is at least one data point.
          Includes Y-axis scale labels and reference gridlines. */}
      {trendPoints.length > 0 ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h2 className="mb-3 text-sm font-semibold">
            Average risk score trend
            <span className="ml-2 font-normal text-[var(--muted-foreground)]">
              ({trendPoints.length} recording{trendPoints.length === 1 ? "" : "s"})
            </span>
          </h2>
          <svg
            viewBox={`0 0 ${chartWidth + 30} ${chartHeight + 10}`}
            className="w-full"
            style={{ maxHeight: 180 }}
            role="img"
            aria-label="Average risk score trend chart"
          >
            {/* Horizontal reference gridlines at 60 / 80 / 100 */}
            {[60, 80, 100].map((v) => {
              const y = yFor(v);
              if (y < 0 || y > chartHeight) return null;
              return (
                <g key={v}>
                  <line
                    x1="30"
                    y1={y}
                    x2={chartWidth + 30}
                    y2={y}
                    stroke="var(--border)"
                    strokeWidth="1"
                    strokeDasharray="3 3"
                  />
                  <text x="26" y={y + 3} textAnchor="end" fontSize="9" fill="var(--muted-foreground)">
                    {v}
                  </text>
                </g>
              );
            })}
            {/* Filled area + line */}
            {areaD && <path d={areaD} fill="var(--accent)" opacity="0.12" />}
            <path d={pathD} fill="none" stroke="var(--accent)" strokeWidth="2" />
            {/* Data points */}
            {trendPoints.map((p, i) => (
              <circle key={i} cx={xFor(i) + 30} cy={yFor(p.avg_score)} r="3" fill="var(--accent)" />
            ))}
          </svg>
          <div className="mt-1 flex justify-between text-xs text-[var(--muted-foreground)]">
            <span>{trendPoints[0]?.recorded_at.slice(0, 10)}</span>
            <span>{trendPoints[trendPoints.length - 1]?.recorded_at.slice(0, 10)}</span>
          </div>
          {trendPoints.length < 3 && (
            <p className="mt-2 text-xs text-[var(--muted-foreground)]">
              Trend will develop as more risk scores are recorded over time.
            </p>
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6 text-center">
          <p className="text-sm text-[var(--muted-foreground)]">
            No risk-score history yet. The trend chart will appear once scores are recorded.
          </p>
        </div>
      )}
    </div>
  );
}