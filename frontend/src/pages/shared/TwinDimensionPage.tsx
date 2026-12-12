/**
 * TwinDimensionPage (W-42 Twin dimension detail) — N15/N16.
 *
 * Per-dimension detail (spec 4.6): the three kinds side by side with scores +
 * confidence, the full evidence history for this dimension (the user can see
 * every evidence row — never a hidden surveillance profile), an export button,
 * and next steps (the recommendation targeting this dimension).
 *
 * Route: /my/twin/:dimension
 */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";

interface Dimension {
  dimension: string;
  score: number | null;
  confidence: string;
  trend: number | null;
  evidence_count: number;
  kinds_observed: string[];
  kinds_missing: string[];
  status: string;
  kind_scores: Record<string, number> | null;
  top_evidence?: { explanation?: string; value?: number; kind?: string }[];
}
interface EvidenceRow {
  id: string;
  dimension: string;
  kind: string;
  source_type: string;
  value: number;
  weight: number;
  occurred_at: string;
  explanation: string;
}
interface Recommendation {
  dimension: string;
  kind: string;
  reason: string;
  title?: string;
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

function readinessLabel(score: number | null): string {
  if (score === null) return "Not assessed";
  if (score < 40) return "Needs focus";
  if (score < 60) return "Building";
  if (score < 75) return "Developing";
  if (score < 90) return "Strong";
  return "Resilient";
}

export default function TwinDimensionPage() {
  const { dimension } = useParams<{ dimension: string }>();
  const navigate = useNavigate();

  const [dim, setDim] = useState<Dimension | null>(null);
  const [evidence, setEvidence] = useState<EvidenceRow[]>([]);
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const [d, e, r] = await Promise.all([
          api.get<Dimension>(`/twin/dimensions/${dimension}`),
          api.get<EvidenceRow[]>("/twin/evidence"),
          api
            .get<Recommendation[]>("/twin/recommendations")
            .catch(() => ({ data: [] as Recommendation[] })),
        ]);
        setDim(d.data);
        setEvidence((e.data || []).filter((row) => row.dimension === dimension));
        setRec((r.data || []).find((x) => x.dimension === dimension) || null);
      } catch (x) {
        setErr(x instanceof Error ? x.message : "Could not load this dimension");
      } finally {
        setLoading(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dimension]);

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;
  if (err || !dim)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err ?? "Dimension not found"}</p>
        <button
          onClick={() => navigate("/my/twin")}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white"
        >
          Back to your Twin
        </button>
      </div>
    );

  const label = DIM_LABELS[dimension || ""] ?? dimension;

  function exportEvidence() {
    const rows = evidence.map((e) => ({
      dimension: e.dimension,
      kind: e.kind,
      source_type: e.source_type,
      value: e.value,
      weight: e.weight,
      occurred_at: e.occurred_at,
      explanation: e.explanation,
    }));
    const blob = new Blob([JSON.stringify(rows, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `twin-evidence-${dimension}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-3xl p-6">
      <button
        onClick={() => navigate("/my/twin")}
        className="text-sm text-[var(--muted-foreground)] underline"
      >
        ← Back to your Twin
      </button>
      <h1 className="mt-2 text-2xl font-semibold text-navy">{label}</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        {dim.status === "assessed"
          ? `${dim.score} · ${readinessLabel(dim.score)} · confidence ${dim.confidence}`
          : "Not assessed yet — take the short topic assessment to get a starting signal."}
        {dim.trend !== null && dim.trend !== undefined
          ? ` · trend ${dim.trend > 0 ? "+" : ""}${dim.trend} (30 days)`
          : ""}
      </p>
      <p className="mt-1 text-xs text-[var(--muted-foreground)]">
        Illustrative readiness signal based on your training and practice. It is not a verified
        security rating.
      </p>

      {/* Three kinds side by side (spec 4.6 — never a single misleading number) */}
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        {(["knowledge", "behaviour", "practice"] as const).map((kind) => {
          const observed = dim.kinds_observed.includes(kind);
          const ksScore = dim.kind_scores ? dim.kind_scores[kind] : undefined;
          return (
            <div key={kind} className="rounded-card border border-border bg-card p-4">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                {kind}
              </h2>
              <p className="mt-1 text-lg font-semibold text-navy">
                {observed && ksScore !== undefined ? ksScore : "Not observed"}
              </p>
            </div>
          );
        })}
      </div>

      {/* Next steps */}
      {rec && (
        <div className="mt-4 rounded-card border border-border bg-card p-4">
          <h2 className="text-sm font-semibold text-navy">What improvement would look like</h2>
          <p className="mt-1 text-sm text-foreground">
            {rec.title ? `${rec.title}. ` : ""}
            {rec.reason}
          </p>
        </div>
      )}

      {/* Full evidence history — the user can see every row (spec 4.6) */}
      <div className="mt-4 rounded-card border border-border bg-card p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-navy">
            Evidence history ({evidence.length})
          </h2>
          {evidence.length > 0 && (
            <button
              onClick={exportEvidence}
              className="rounded border border-border px-3 py-1 text-xs font-medium text-foreground hover:bg-canvas"
            >
              Export
            </button>
          )}
        </div>
        {evidence.length === 0 ? (
          <p className="mt-2 text-sm text-[var(--muted-foreground)]">
            No evidence recorded for this dimension yet.
          </p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {evidence.map((e) => (
              <li key={e.id} className="border-b border-border pb-2 last:border-b-0">
                <span className="font-medium text-foreground">{e.explanation}</span>
                <span className="ml-2 text-xs text-[var(--muted-foreground)]">
                  {e.kind} · {e.source_type} · value {e.value} ·{" "}
                  {new Date(e.occurred_at).toLocaleDateString()}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}