/**
 * JourneyPage (W-49/W-50/W-51 Resilience Journey) — the signature innovation.
 *
 * Discover: submit a suspicious email/URL/SMS/message/incident.
 * Analyse: deterministic analyser result (verdict never "Safe"; verified vs
 * assumed evidence; uncertainty; safe-verification steps).
 * Teach/Practise/Defend/Improve: stage stepper (server-enforced order).
 *
 * N-4 honesty: the result separates verified evidence from assumptions and
 * states uncertainty. A detection starts an improvement journey, not a verdict.
 */

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, apiErrorMessage } from "../../lib/api";

interface Indicator {
  id: string;
  description: string;
  basis?: string; // verified | assumed
  snippet?: string;
}
interface AnalysisResult {
  verdict: string;
  confidence: string;
  indicators: Indicator[];
  missing_evidence: string[];
  verify_safely: string[];
  recommended_actions: string[];
  limitations: string[];
  analyzer_version: string;
}
interface CaseOut {
  id: string;
  stage: string;
  status: string;
  input_type: string;
  summary?: string;
}
interface Journey {
  case: CaseOut;
  steps: { stage: string; actor?: string; created_at?: string }[];
  analysis?: { result: AnalysisResult } | null;
  recommendations?: { dimension?: string; reason?: string }[];
}

const STAGES = ["discover", "analyse", "teach", "practise", "defend", "improve"] as const;
const INPUT_TYPES = [
  { value: "sms", label: "SMS / chat message" },
  { value: "email", label: "Email" },
  { value: "url", label: "URL" },
  { value: "message", label: "Other message" },
  { value: "incident_description", label: "Describe an incident" },
];

const VERDICT_LABEL: Record<string, string> = {
  likely_malicious: "Likely malicious",
  LIKELY_MALICIOUS: "Likely malicious",
  suspicious: "Suspicious",
  SUSPICIOUS: "Suspicious",
  no_strong_indicators: "No strong indicators found",
  NO_STRONG_INDICATORS: "No strong indicators found",
  insufficient_evidence: "Insufficient evidence",
  INSUFFICIENT_EVIDENCE: "Insufficient evidence",
};

export default function JourneyPage() {
  const [searchParams] = useSearchParams();
  const [inputType, setInputType] = useState("sms");
  const [content, setContent] = useState("");
  const [journey, setJourney] = useState<Journey | null>(null);
  const [cases, setCases] = useState<CaseOut[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [improveResult, setImproveResult] = useState<{
    overall_index_before: number;
    overall_index_after: number;
    disclaimer: string;
  } | null>(null);

  // Spec 1.2a reachability: analyser/tool result pages link here with the item
  // (?url= or ?text=) so the journey starts pre-filled with the submitted threat.
  useEffect(() => {
    const url = searchParams.get("url");
    const text = searchParams.get("text");
    if (url) {
      setInputType("url");
      setContent(url);
    } else if (text) {
      setContent(text);
    }
  }, [searchParams]);

  const loadCases = async () => {
    try {
      const r = await api.get<CaseOut[]>("/cases");
      setCases(r.data || []);
    } catch {
      /* list is optional */
    }
  };

  useEffect(() => {
    void (async () => {
      await loadCases();
      setLoading(false);
    })();
  }, []);

  const openCase = async (id: string) => {
    setErr(null);
    try {
      const r = await api.get<Journey>(`/cases/${id}`);
      setJourney(r.data);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not open the journey");
    }
  };

  const submit = async () => {
    setErr(null);
    setBusy(true);
    try {
      const created = await api.post<CaseOut>("/cases", {
        input_type: inputType,
        content,
      });
      // Analyse immediately (Discover → Analyse).
      await api.post(`/cases/${created.data.id}/analyse`, {});
      const j = await api.get<Journey>(`/cases/${created.data.id}`);
      setJourney(j.data);
      setContent("");
      await loadCases();
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not submit the threat"));
    } finally {
      setBusy(false);
    }
  };

  const advance = async (stage: string) => {
    if (!journey) return;
    setErr(null);
    try {
      await api.post(`/cases/${journey.case.id}/stage`, { target_stage: stage });
      const j = await api.get<Journey>(`/cases/${journey.case.id}`);
      setJourney(j.data);
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not advance the stage"));
    }
  };

  // IMPROVE: write twin evidence, snapshot, close, and show "What changed".
  const completeJourney = async () => {
    if (!journey) return;
    setErr(null);
    setBusy(true);
    try {
      const r = await api.post<{
        overall_index_before: number;
        overall_index_after: number;
        disclaimer: string;
      }>(`/cases/${journey.case.id}/improve`);
      setImproveResult(r.data);
      const j = await api.get<Journey>(`/cases/${journey.case.id}`);
      setJourney(j.data);
      await loadCases();
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not complete the journey"));
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;

  const analysis = journey?.analysis?.result;
  const currentStage = journey?.case.stage;

  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="text-2xl font-semibold text-navy">Resilience Journey</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        Bring a suspicious experience. CyberShield helps you discover, analyse, learn, practise,
        defend and improve. A result never ends with a verdict — it starts an improvement journey.
      </p>

      {/* Discover form */}
      {!journey && (
        <div className="mt-4 rounded-card border border-border bg-card p-5">
          <label className="block text-sm font-medium text-navy" htmlFor="itype">
            What did you receive?
          </label>
          <select
            id="itype"
            value={inputType}
            onChange={(e) => setInputType(e.target.value)}
            className="mt-1 w-full rounded border border-border px-3 py-2 text-sm"
          >
            {INPUT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
          <label className="mt-3 block text-sm font-medium text-navy" htmlFor="content">
            Paste the content
          </label>
          <textarea
            id="content"
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={5}
            placeholder="Paste the message, URL or describe what happened…"
            className="mt-1 w-full rounded border border-border px-3 py-2 text-sm"
          />
          {err && (
            <p className="mt-2 text-sm text-error" role="alert">
              {err}
            </p>
          )}
          <button
            onClick={() => void submit()}
            disabled={busy || !content.trim()}
            className="mt-3 rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
          >
            {busy ? "Analysing…" : "Check something suspicious"}
          </button>
        </div>
      )}

      {/* Open existing cases */}
      {!journey && cases.length > 0 && (
        <div className="mt-4">
          <h2 className="text-sm font-semibold text-navy">Your journeys</h2>
          <div className="mt-2 space-y-2">
            {cases.map((c) => (
              <button
                key={c.id}
                onClick={() => void openCase(c.id)}
                className="w-full rounded-card border border-border bg-card p-3 text-left text-sm hover:bg-canvas"
              >
                <span className="font-medium text-navy">{c.input_type}</span> · {c.stage} ·{" "}
                {c.status}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Journey stepper + analysis */}
      {journey && (
        <>
          <div className="mt-4 flex flex-wrap gap-2" role="progressbar" aria-label="Journey stage">
            {STAGES.map((s) => {
              const idx = STAGES.indexOf(s);
              const curIdx = STAGES.indexOf(currentStage as (typeof STAGES)[number]);
              const done = curIdx > idx;
              const active = curIdx === idx;
              return (
                <span
                  key={s}
                  className={`rounded px-2 py-1 text-xs ${
                    active
                      ? "bg-navy text-white"
                      : done
                        ? "bg-primary-container text-on-primary-container"
                        : "bg-canvas text-[var(--muted-foreground)]"
                  }`}
                >
                  {s}
                </span>
              );
            })}
          </div>

          {err && (
            <p className="mt-2 text-sm text-error" role="alert">
              {err}
            </p>
          )}

          {/* Analysis result (W-50) */}
          {analysis && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-navy">Analysis</h2>
                <span className="rounded bg-canvas px-2 py-1 text-sm font-medium text-navy">
                  {VERDICT_LABEL[analysis.verdict] ?? analysis.verdict} · {analysis.confidence}{" "}
                  confidence
                </span>
              </div>

              {analysis.indicators.length > 0 && (
                <>
                  <h3 className="mt-3 text-sm font-semibold text-navy">Indicators</h3>
                  <ul className="mt-1 space-y-1 text-sm">
                    {analysis.indicators.map((ind) => (
                      <li key={ind.id}>
                        <span
                          className={`rounded px-1.5 py-0.5 text-xs ${
                            ind.basis === "verified"
                              ? "bg-primary-container text-on-primary-container"
                              : "bg-canvas text-[var(--muted-foreground)]"
                          }`}
                        >
                          {ind.basis ?? "?"}
                        </span>{" "}
                        {ind.description}
                      </li>
                    ))}
                  </ul>
                </>
              )}

              {analysis.missing_evidence.length > 0 && (
                <p className="mt-3 text-xs text-[var(--muted-foreground)]">
                  Missing evidence: {analysis.missing_evidence.join(", ")}
                </p>
              )}
              {analysis.verify_safely.length > 0 && (
                <div className="mt-3">
                  <h3 className="text-sm font-semibold text-navy">Verify safely</h3>
                  <ul className="mt-1 list-disc pl-5 text-sm">
                    {analysis.verify_safely.map((v, i) => (
                      <li key={i}>{v}</li>
                    ))}
                  </ul>
                </div>
              )}
              {analysis.limitations.length > 0 && (
                <p className="mt-3 text-xs text-[var(--muted-foreground)]">
                  Limitations: {analysis.limitations.join(" ")}
                </p>
              )}
            </div>
          )}

          {/* Stage advance + recommendations */}
          <div className="mt-4 flex flex-wrap gap-2">
            {currentStage !== "closed" &&
              STAGES.filter((s) => STAGES.indexOf(s) > STAGES.indexOf(currentStage as never)).map(
                (s) => (
                  <button
                    key={s}
                    onClick={() => void advance(s)}
                    className="rounded border border-border bg-card px-3 py-1.5 text-sm hover:bg-canvas"
                  >
                    Go to {s}
                  </button>
                ),
              )}
            {currentStage === "closed" && (
              <p className="text-sm text-[var(--muted-foreground)]">
                This journey is complete. Start a new one to keep improving.
              </p>
            )}
            {/* IMPROVE stage: complete the journey (write evidence + close) */}
            {currentStage === "improve" && !improveResult && (
              <button
                onClick={() => void completeJourney()}
                disabled={busy}
                className="rounded bg-navy px-4 py-1.5 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
              >
                {busy ? "Completing…" : "Complete journey"}
              </button>
            )}
            <button
              onClick={() => {
                setJourney(null);
                setImproveResult(null);
              }}
              className="rounded px-3 py-1.5 text-sm text-[var(--muted-foreground)] hover:underline"
            >
              New journey
            </button>
          </div>

          {/* What changed (IMPROVE result) */}
          {improveResult && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <h3 className="text-sm font-semibold text-navy">What changed</h3>
              <p className="mt-2 text-sm text-foreground">
                Your readiness index moved from{" "}
                <span className="font-semibold">{improveResult.overall_index_before}</span> to{" "}
                <span className="font-semibold text-navy">
                  {improveResult.overall_index_after}
                </span>{" "}
                after completing this journey. The affected dimensions were updated in your Twin.
              </p>
              <p className="mt-2 text-xs text-[var(--muted-foreground)]">
                {improveResult.disclaimer}
              </p>
            </div>
          )}

          {journey.recommendations && journey.recommendations.length > 0 && (
            <div className="mt-4">
              <h3 className="text-sm font-semibold text-navy">What this means for you</h3>
              <ul className="mt-1 space-y-1 text-sm">
                {journey.recommendations.map((r, i) => (
                  <li key={i} className="text-[var(--muted-foreground)]">
                    {r.dimension}: {r.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}