/**
 * JourneyPage (W-49/W-50/W-51 Resilience Journey) — the signature innovation.
 *
 * Discover: submit a suspicious email/URL/SMS/message/QR/incident.
 * Analyse: deterministic analyser result (verdict never "Safe"; verified vs
 * assumed evidence; uncertainty; safe-verification steps).
 * Teach/Practise/Defend/Improve: server-enforced stage stepper connecting
 * Learning Center, Simulation Lab, Incident Companion, and Twin updates.
 *
 * N-4 honesty: the result separates verified evidence from assumptions and
 * states uncertainty. A detection starts an improvement journey, not a verdict.
 */

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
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
  created_at?: string;
}
interface CaseRecommendation {
  id?: string;
  kind?: string;
  reference_id?: string | null;
  reason?: string;
  caused_by?: string | null;
}
interface Journey {
  case: CaseOut;
  steps: { stage: string; actor?: string; created_at?: string }[];
  analysis?: { result: AnalysisResult } | null;
  recommendations?: CaseRecommendation[];
}
interface AdaptiveScenario {
  slug: string;
  title: string;
  category: string;
  difficulty: number;
  channel: string;
}

const STAGES = ["discover", "analyse", "teach", "practise", "defend", "improve"] as const;
const STAGE_LABELS: Record<string, string> = {
  discover: "1. Discover",
  analyse: "2. Analyse",
  teach: "3. Teach",
  practise: "4. Practise",
  defend: "5. Defend",
  improve: "6. Improve",
};
const INPUT_TYPES = [
  { value: "sms", label: "SMS / chat message" },
  { value: "email", label: "Email" },
  { value: "url", label: "URL" },
  { value: "qr_text", label: "QR-code link / text" },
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

const VERDICT_STYLE: Record<string, string> = {
  likely_malicious: "bg-risk-high-container text-risk-high",
  LIKELY_MALICIOUS: "bg-risk-high-container text-risk-high",
  suspicious: "bg-risk-medium-container text-risk-medium",
  SUSPICIOUS: "bg-risk-medium-container text-risk-medium",
  no_strong_indicators: "bg-risk-low-container text-risk-low",
  NO_STRONG_INDICATORS: "bg-risk-low-container text-risk-low",
  insufficient_evidence: "bg-canvas text-[var(--muted-foreground)]",
  INSUFFICIENT_EVIDENCE: "bg-canvas text-[var(--muted-foreground)]",
};

export default function JourneyPage() {
  const [searchParams] = useSearchParams();
  const [inputType, setInputType] = useState("sms");
  const [content, setContent] = useState("");
  const [journey, setJourney] = useState<Journey | null>(null);
  const [cases, setCases] = useState<CaseOut[]>([]);
  const [practiceScenario, setPracticeScenario] = useState<AdaptiveScenario | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [improveResult, setImproveResult] = useState<{
    overall_index_before: number | null;
    overall_index_after: number | null;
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

  useEffect(() => {
    if (!journey) {
      setPracticeScenario(null);
      return;
    }
    if (journey.case.stage === "practise" || journey.case.stage === "teach") {
      void api
        .get<AdaptiveScenario>("/scenarios/adaptive")
        .then((r) => setPracticeScenario(r.data))
        .catch(() => setPracticeScenario(null));
    }
  }, [journey]);

  const openCase = async (id: string) => {
    setErr(null);
    setImproveResult(null);
    try {
      const r = await api.get<Journey>(`/cases/${id}`);
      setJourney(r.data);
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not open the journey"));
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

  const advance = async (stage: string, note?: string) => {
    if (!journey) return;
    setErr(null);
    setBusy(true);
    try {
      await api.post(`/cases/${journey.case.id}/stage`, { target_stage: stage, note });
      const j = await api.get<Journey>(`/cases/${journey.case.id}`);
      setJourney(j.data);
      await loadCases();
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not advance the stage"));
    } finally {
      setBusy(false);
    }
  };

  // IMPROVE: write twin evidence, snapshot, close, and show "What changed".
  const completeJourney = async () => {
    if (!journey) return;
    setErr(null);
    setBusy(true);
    try {
      const r = await api.post<{
        overall_index_before: number | null;
        overall_index_after: number | null;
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
  const curIdx = currentStage ? STAGES.indexOf(currentStage as (typeof STAGES)[number]) : -1;
  const nextStage = curIdx >= 0 && curIdx < STAGES.length - 1 ? STAGES[curIdx + 1] : null;

  return (
    <div className="mx-auto max-w-3xl p-4 sm:p-6">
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
            className="mt-1 w-full rounded border border-border bg-surface px-3 py-2 text-sm"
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
            className="mt-1 w-full rounded border border-border bg-surface px-3 py-2 text-sm"
          />
          {err && (
            <p className="mt-2 text-sm text-error" role="alert">
              {err}
            </p>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              onClick={() => void submit()}
              disabled={busy || !content.trim()}
              className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
            >
              {busy ? "Analysing…" : "Check something suspicious"}
            </button>
            <button
              type="button"
              onClick={() => {
                setInputType("sms");
                setContent(
                  "URGENT: Your bank account has been temporarily restricted. Verify immediately at http://secure-bank-verify.example/login to avoid suspension.",
                );
              }}
              className="text-xs text-navy underline hover:opacity-80"
            >
              Try sample banking SMS
            </button>
          </div>
        </div>
      )}

      {/* Open existing cases */}
      {!journey && cases.length > 0 && (
        <div className="mt-6">
          <h2 className="text-sm font-semibold text-navy">
            Your journeys ({cases.length})
          </h2>
          <div className="mt-2 space-y-2">
            {cases.slice(0, 15).map((c) => (
              <button
                key={c.id}
                onClick={() => void openCase(c.id)}
                className="flex w-full items-center justify-between gap-3 rounded-card border border-border bg-card p-3 text-left text-sm transition hover:border-navy"
              >
                <div className="min-w-0 flex-1">
                  <span className="font-medium uppercase text-navy">
                    {c.input_type.replace(/_/g, " ")}
                  </span>
                  {c.summary && (
                    <p className="mt-0.5 truncate text-xs text-[var(--muted-foreground)]">
                      {c.summary}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-2 text-xs">
                  <span className="rounded bg-canvas px-2 py-0.5 font-medium text-navy">
                    {c.stage}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 font-medium ${
                      c.status === "closed"
                        ? "bg-risk-low-container text-risk-low"
                        : "bg-primary-container text-on-primary-container"
                    }`}
                  >
                    {c.status}
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Journey stepper + analysis */}
      {journey && (
        <>
          <div
            className="mt-4 flex flex-wrap gap-2"
            role="progressbar"
            aria-label="Journey stage"
          >
            {STAGES.map((s) => {
              const idx = STAGES.indexOf(s);
              const done = currentStage === "closed" || curIdx > idx;
              const active = curIdx === idx;
              return (
                <span
                  key={s}
                  className={`rounded px-2.5 py-1 text-xs font-medium ${
                    active
                      ? "bg-navy text-white"
                      : done
                        ? "bg-primary-container text-on-primary-container"
                        : "bg-canvas text-[var(--muted-foreground)]"
                  }`}
                >
                  {STAGE_LABELS[s] ?? s}
                </span>
              );
            })}
          </div>

          {err && (
            <p className="mt-3 text-sm text-error" role="alert">
              {err}
            </p>
          )}

          {/* Analysis result (W-50) */}
          {analysis && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-semibold text-navy">Analysis</h2>
                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    VERDICT_STYLE[analysis.verdict] ?? "bg-canvas text-navy"
                  }`}
                >
                  {VERDICT_LABEL[analysis.verdict] ?? analysis.verdict} · {analysis.confidence}{" "}
                  confidence
                </span>
              </div>

              {analysis.indicators.length > 0 && (
                <>
                  <h3 className="mt-3 text-sm font-semibold text-navy">Indicators</h3>
                  <ul className="mt-1 space-y-1.5 text-sm">
                    {analysis.indicators.map((ind) => (
                      <li key={ind.id} className="flex items-start gap-2">
                        <span
                          className={`mt-0.5 shrink-0 rounded px-1.5 py-0.5 text-xs ${
                            ind.basis === "verified"
                              ? "bg-primary-container text-on-primary-container"
                              : "bg-canvas text-[var(--muted-foreground)]"
                          }`}
                        >
                          {ind.basis ?? "observed"}
                        </span>
                        <div>
                          <span>{ind.description}</span>
                          {ind.snippet && (
                            <span className="ml-1 font-mono text-xs text-[var(--muted-foreground)]">
                              ({ind.snippet})
                            </span>
                          )}
                        </div>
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

          {/* Stage-specific interactive panels */}
          {currentStage === "teach" && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <h3 className="text-base font-semibold text-navy">Stage 3 — Learn why this works</h3>
              <p className="mt-1 text-sm text-[var(--muted-foreground)]">
                Review the targeted lesson below to strengthen the skills linked to this threat.
              </p>
              {journey.recommendations && journey.recommendations.length > 0 ? (
                <ul className="mt-3 space-y-2">
                  {journey.recommendations.map((r, i) => (
                    <li
                      key={i}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-canvas p-3 text-sm"
                    >
                      <span>{r.reason}</span>
                      <Link
                        to={r.reference_id ? `/my/learning/${r.reference_id}` : "/my/learning"}
                        className="shrink-0 font-medium text-navy underline"
                      >
                        Open lesson →
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Link to="/my/learning" className="mt-3 inline-block text-sm text-navy underline">
                  Browse Learning Center →
                </Link>
              )}
            </div>
          )}

          {currentStage === "practise" && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <h3 className="text-base font-semibold text-navy">
                Stage 4 — Practise a related scenario
              </h3>
              <p className="mt-1 text-sm text-[var(--muted-foreground)]">
                Apply what you learned in a safe, fictional sandbox scenario before moving on (or
                skip straight to Defend).
              </p>
              {practiceScenario ? (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded border border-border bg-canvas p-3">
                  <div>
                    <p className="text-sm font-medium text-navy">{practiceScenario.title}</p>
                    <p className="text-xs text-[var(--muted-foreground)]">
                      {practiceScenario.channel} · difficulty {practiceScenario.difficulty}/5
                    </p>
                  </div>
                  <Link
                    to={`/my/scenarios/${practiceScenario.slug}`}
                    className="rounded bg-navy px-3 py-1.5 text-sm font-medium text-white hover:bg-navy-dark"
                  >
                    Play scenario →
                  </Link>
                </div>
              ) : (
                <Link to="/my/scenarios" className="mt-3 inline-block text-sm text-navy underline">
                  Open Simulation Laboratory →
                </Link>
              )}
            </div>
          )}

          {currentStage === "defend" && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <h3 className="text-base font-semibold text-navy">Stage 5 — Defend yourself</h3>
              <p className="mt-1 text-sm text-[var(--muted-foreground)]">
                If you did not interact with the threat, block the sender and report it. If you
                already clicked a link, entered credentials, installed something, or paid, use the
                guided Incident Companion now.
              </p>
              {analysis && analysis.recommended_actions.length > 0 && (
                <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
                  {analysis.recommended_actions.map((act, i) => (
                    <li key={i}>{act}</li>
                  ))}
                </ul>
              )}
              <div className="mt-4 flex flex-wrap gap-3">
                <Link
                  to="/my/incidents"
                  className="rounded border border-navy px-3 py-1.5 text-sm font-medium text-navy hover:bg-canvas"
                >
                  I clicked or shared info — open Incident Companion →
                </Link>
              </div>
            </div>
          )}

          {/* Stage advance controls */}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {currentStage !== "closed" && nextStage && currentStage !== "improve" && (
              <button
                onClick={() => void advance(nextStage)}
                disabled={busy}
                className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
              >
                {busy ? "Advancing…" : `Continue to ${nextStage} →`}
              </button>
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
                className="rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
              >
                {busy ? "Completing…" : "Complete journey & update Twin"}
              </button>
            )}
            <button
              onClick={() => {
                setJourney(null);
                setImproveResult(null);
                setErr(null);
              }}
              className="rounded px-3 py-1.5 text-sm text-[var(--muted-foreground)] hover:underline"
            >
              Back to all journeys
            </button>
          </div>

          {/* What changed (IMPROVE result) */}
          {improveResult && (
            <div className="mt-4 rounded-card border border-border bg-card p-5">
              <h3 className="text-sm font-semibold text-navy">What changed</h3>
              <p className="mt-2 text-sm text-foreground">
                Your readiness index moved from{" "}
                <span className="font-semibold">
                  {improveResult.overall_index_before ?? "Not assessed"}
                </span>{" "}
                to{" "}
                <span className="font-semibold text-navy">
                  {improveResult.overall_index_after ?? "—"}
                </span>{" "}
                after completing this journey. The affected dimensions were updated in your Twin.
              </p>
              <p className="mt-2 text-xs text-[var(--muted-foreground)]">
                {improveResult.disclaimer}
              </p>
              <Link to="/my/twin" className="mt-3 inline-block text-sm font-medium text-navy underline">
                View updated Cybersecurity Twin →
              </Link>
            </div>
          )}

          {journey.recommendations &&
            journey.recommendations.length > 0 &&
            currentStage !== "teach" && (
              <div className="mt-4">
                <h3 className="text-sm font-semibold text-navy">What this means for you</h3>
                <ul className="mt-1 space-y-1 text-sm">
                  {journey.recommendations.map((r, i) => (
                    <li key={i} className="text-[var(--muted-foreground)]">
                      {r.caused_by ? `${r.caused_by.replace(/_/g, " ")}: ` : ""}
                      {r.reason}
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