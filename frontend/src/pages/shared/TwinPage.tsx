/**
 * TwinPage (W-41 Personal dashboard / W-42 Twin detail) — N15/N16.
 *
 * Shows the Personal Cybersecurity Twin: overall readiness index (with the
 * mandatory illustrative-index disclaimer), the 13 dimensions with per-kind
 * (knowledge/behaviour/practice) scores + confidence, strengths/weaknesses, and
 * the adaptive recommendations (each with its reason).
 *
 * Never shows a single number that could be read as "technically secure" — the
 * per-kind breakdown and confidence are always visible (spec 4.6).
 */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiErrorMessage } from "../../lib/api";

interface Dimension {
  dimension: string;
  score: number | null;
  confidence: string;
  trend: number | null;
  evidence_count: number;
  kinds_observed: string[];
  kinds_missing: string[];
  status: string;
  // kind_scores is a dict {kind: score} from the backend (twin.py kind_scores: dict[str, float]).
  kind_scores: Record<string, number> | null;
  top_evidence?: { explanation?: string; value?: number; kind?: string }[];
}
interface TwinProfile {
  overall_index: number | null;
  assessed_dimensions: number;
  total_dimensions: number;
  evidence_count: number;
  calc_version: string;
  disclaimer: string;
  per_dimension: Dimension[];
}
interface Recommendation {
  dimension: string;
  kind: string;
  reason: string;
  title?: string;
  href?: string;
}

const DIM_LABELS: Record<string, string> = {
  phishing_recognition: "Phishing recognition",
  social_engineering_awareness: "Social engineering",
  password_security: "Password security",
  authentication_mfa: "Authentication / MFA",
  email_security: "Email security",
  mobile_security: "Mobile security",
  browser_web_safety: "Browser / web safety",
  privacy_social_media: "Privacy / social media",
  financial_fraud_awareness: "Financial fraud",
  cloud_account_security: "Cloud account security",
  ai_deepfake_threat_awareness: "AI / deepfake threats",
  incident_response_preparedness: "Incident response",
  backup_recovery: "Backup / recovery",
};

// Readiness band boundaries per spec 1.4 / backend READINESS_TIERS.
const READINESS_DEVELOPING_MIN = 60;

function readinessLabel(score: number | null): string {
  if (score === null) return "Not assessed";
  if (score < 40) return "Needs focus";
  if (score < 60) return "Building";
  if (score < 75) return "Developing";
  if (score < 90) return "Strong";
  return "Resilient";
}

export default function TwinPage() {
  const [profile, setProfile] = useState<TwinProfile | null>(null);
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Spec 4.x: the user can export their Twin evidence. Pull the raw evidence
  // rows and download them as JSON, entirely client-side.
  async function exportEvidence() {
    try {
      const r = await api.get("/twin/evidence");
      const blob = new Blob([JSON.stringify(r.data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cybershield-twin-evidence-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not export your Twin evidence");
    }
  }

  useEffect(() => {
    void (async () => {
      try {
        const [p, r] = await Promise.all([
          api.get<TwinProfile>("/twin"),
          api.get<Recommendation[]>("/twin/recommendations").catch(() => ({ data: [] })),
        ]);
        setProfile(p.data);
        setRecs(r.data || []);
      } catch (e) {
        setErr(apiErrorMessage(e, "Could not load your Twin"));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading your Twin…</div>;
  if (err)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err}</p>
      </div>
    );
  if (!profile) return null;

  const assessed = profile.per_dimension.filter((d) => d.status === "assessed");
  // A dimension counts as a real strength only when it is in the Developing
  // band or above AND we have more than low confidence in it. Low-confidence
  // signals are surfaced separately so the same dimension never appears under
  // both Strengths and Needs focus.
  const ranked = [...assessed].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const strengths = ranked
    .filter((d) => (d.score ?? 0) >= READINESS_DEVELOPING_MIN && d.confidence !== "low")
    .slice(0, 3);
  const emerging = ranked
    .filter((d) => (d.score ?? 0) >= READINESS_DEVELOPING_MIN && d.confidence === "low")
    .slice(0, 3);
  const weaknesses = [...assessed]
    .sort((a, b) => (a.score ?? 0) - (b.score ?? 0))
    .filter((d) => (d.score ?? 0) < READINESS_DEVELOPING_MIN)
    .slice(0, 3);

  return (
    <div className="mx-auto max-w-5xl p-6">
      <h1 className="text-2xl font-semibold text-navy">Your Cybersecurity Twin</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        {profile.assessed_dimensions} of {profile.total_dimensions} dimensions assessed ·{" "}
        {profile.evidence_count} evidence items
      </p>
      <button
        onClick={() => void exportEvidence()}
        className="mt-3 rounded border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-canvas"
      >
        Export my Twin evidence (JSON)
      </button>

      {/* Overall index + mandatory disclaimer */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <div className="flex items-baseline gap-3">
          <span className="text-4xl font-bold text-navy">
            {profile.overall_index ?? "—"}
          </span>
          <span className="text-sm text-[var(--muted-foreground)]">
            {readinessLabel(profile.overall_index)}
          </span>
        </div>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">{profile.disclaimer}</p>
      </div>

      {/* Visual dimension profile (accessible horizontal bar chart with confidence markers) */}
      {assessed.length > 0 && (
        <div className="mt-4 rounded-card border border-border bg-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-navy">
            Readiness profile across assessed dimensions
          </h2>
          <div className="space-y-2.5">
            {assessed.map((d) => {
              const score = d.score ?? 0;
              const barColor =
                score >= 75
                  ? "bg-risk-low"
                  : score >= 60
                    ? "bg-navy"
                    : score >= 40
                      ? "bg-risk-medium"
                      : "bg-risk-high";
              return (
                <div key={d.dimension} className="grid grid-cols-12 items-center gap-2 text-xs">
                  <div className="col-span-5 truncate font-medium text-foreground sm:col-span-4">
                    {DIM_LABELS[d.dimension] ?? d.dimension}
                  </div>
                  <div className="col-span-5 h-3 overflow-hidden rounded-full bg-canvas sm:col-span-6">
                    <div
                      className={`h-full rounded-full transition-all ${barColor}`}
                      style={{ width: `${Math.max(2, Math.min(100, score))}%` }}
                      role="progressbar"
                      aria-valuenow={score}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`${DIM_LABELS[d.dimension] ?? d.dimension} readiness`}
                    />
                  </div>
                  <div className="col-span-2 text-right font-semibold tabular-nums text-navy">
                    {score} · {d.confidence}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Strengths / needs focus */}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div className="rounded-card border border-border bg-card p-4">
          <h2 className="text-sm font-semibold text-navy">Strengths</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {strengths.map((d) => (
              <li key={d.dimension}>
                {DIM_LABELS[d.dimension] ?? d.dimension} — {d.score} ({d.confidence} confidence)
              </li>
            ))}
            {strengths.length === 0 && (
              <li className="text-[var(--muted-foreground)]">
                No confirmed strengths yet — keep practising to build confidence.
              </li>
            )}
          </ul>
          {emerging.length > 0 && (
            <p className="mt-3 border-t border-border pt-2 text-xs text-[var(--muted-foreground)]">
              Building confidence (low confidence):{" "}
              {emerging
                .map((d) => `${DIM_LABELS[d.dimension] ?? d.dimension} — ${d.score}`)
                .join("; ")}
            </p>
          )}
        </div>
        <div className="rounded-card border border-border bg-card p-4">
          <h2 className="text-sm font-semibold text-navy">Needs focus</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {weaknesses.map((d) => (
              <li key={d.dimension}>
                {DIM_LABELS[d.dimension] ?? d.dimension} — {d.score} ({d.confidence} confidence)
              </li>
            ))}
            {weaknesses.length === 0 && (
              <li className="text-[var(--muted-foreground)]">
                No assessed dimensions below the Developing band.
              </li>
            )}
          </ul>
        </div>
      </div>

      {/* All 13 dimensions with per-kind breakdown (each links to its detail page) */}
      <h2 className="mt-6 text-lg font-semibold text-navy">Dimensions</h2>
      <div className="mt-2 space-y-3">
        {profile.per_dimension.map((d) => (
          <Link
            key={d.dimension}
            to={`/my/twin/${d.dimension}`}
            className="block w-full rounded-card border border-border bg-card p-4 text-left transition hover:border-navy"
          >
            <div className="flex items-center justify-between">
              <span className="font-medium text-navy">
                {DIM_LABELS[d.dimension] ?? d.dimension}
              </span>
              <span className="text-sm text-[var(--muted-foreground)]">
                {d.status === "assessed" ? `${d.score} · ${readinessLabel(d.score)}` : "Not assessed"}
              </span>
            </div>
            {d.status === "assessed" && (
              <div className="mt-2 flex flex-wrap gap-2 text-xs">
                {(["knowledge", "behaviour", "practice"] as const).map((kind) => {
                  const ksScore = d.kind_scores ? d.kind_scores[kind] : undefined;
                  const observed = d.kinds_observed.includes(kind);
                  return (
                    <span
                      key={kind}
                      className={`rounded px-2 py-0.5 ${
                        observed
                          ? "bg-primary-container text-on-primary-container"
                          : "bg-canvas text-[var(--muted-foreground)]"
                      }`}
                    >
                      {kind}: {observed && ksScore !== undefined ? ksScore : "Not observed"}
                    </span>
                  );
                })}
                <span className="text-[var(--muted-foreground)]">confidence: {d.confidence}</span>
              </div>
            )}
          </Link>
        ))}
      </div>

      {/* Recommendations with reasons */}
      {recs.length > 0 && (
        <>
          <h2 className="mt-6 text-lg font-semibold text-navy">Recommended next actions</h2>
          <div className="mt-2 space-y-2">
            {recs.map((r, i) => (
              <div key={i} className="rounded-card border border-border bg-card p-3 text-sm">
                <Link
                  to={r.href ?? `/my/twin/${r.dimension}`}
                  className="font-medium text-navy underline hover:text-navy-dark"
                >
                  {DIM_LABELS[r.dimension] ?? r.dimension}
                  {r.title ? ` — ${r.title}` : ""}
                </Link>
                <p className="mt-1 text-xs text-[var(--muted-foreground)]">{r.reason}</p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}