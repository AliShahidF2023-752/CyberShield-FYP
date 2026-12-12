/**
 * ScenarioPlayerPage (W-48) — N15/N16.
 *
 * Plays one authored scenario end to end: start a session, walk the steps
 * (rendered mock + decision options), record each decision, then complete and
 * show the debrief (outcome, missed/caught indicators, recommended dimensions).
 *
 * Everything is a rendered mock inside CyberShield — nothing is sent outside,
 * fictional organisations only (spec 5.3). The correct answer / scoring key is
 * never shown to the user before submission.
 */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";

interface Decision {
  id: string;
  text: string;
  value: number;
  classification: string;
}
interface Step {
  screen: { render: string; channel?: string };
  decisions: Decision[];
}
interface Indicator {
  id: string;
  description: string;
  why?: string;
  where?: string;
}
interface ScenarioDetail {
  id: string;
  category: string;
  channel: string;
  title: string;
  slug: string;
  difficulty: number;
  premise: string;
  steps: Step[];
  indicators: Indicator[];
  correct_action: string | null;
  explanation: string | null;
  twin_dimensions?: string[];
}
interface Debrief {
  outcome: {
    decision_count?: number;
    correct_count?: number;
    safe_count?: number;
    indicators_caught?: string[];
    indicators_missed?: string[];
  };
  explanation: string | null;
  correct_action: string | null;
  recommended_dimensions: string[];
}

type Phase = "loading" | "playing" | "done" | "error";

export default function ScenarioPlayerPage() {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();

  const [phase, setPhase] = useState<Phase>("loading");
  const [detail, setDetail] = useState<ScenarioDetail | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [debrief, setDebrief] = useState<Debrief | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Load the scenario detail + start a session.
  useEffect(() => {
    void (async () => {
      try {
        const d = await api.get<ScenarioDetail>(`/scenarios/${slug}`);
        setDetail(d.data);
        const s = await api.post<{ session_id: string }>(`/scenarios/${slug}/start`);
        setSessionId(s.data.session_id);
        setPhase("playing");
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not start this scenario");
        setPhase("error");
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  async function choose(decision: Decision) {
    if (!sessionId || !detail || submitting) return;
    setSubmitting(true);
    try {
      const t0 = performance.now();
      await api.post(`/scenarios/sessions/${sessionId}/decision`, {
        step_index: stepIndex,
        decision_id: decision.id,
        classification: decision.classification,
        latency_ms: Math.round(performance.now() - t0),
        indicators_caught: [],
      });
      if (stepIndex + 1 < detail.steps.length) {
        setStepIndex(stepIndex + 1);
      } else {
        // Last step — complete and show the debrief.
        const r = await api.post<Debrief>(`/scenarios/sessions/${sessionId}/complete`);
        setDebrief(r.data);
        setPhase("done");
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not record that decision");
    } finally {
      setSubmitting(false);
    }
  }

  if (phase === "loading")
    return <div className="p-6 text-[var(--muted-foreground)]">Starting scenario…</div>;
  if (phase === "error")
    return (
      <div className="mx-auto max-w-2xl p-6" role="alert">
        <p className="text-error">{err}</p>
        <button
          onClick={() => navigate("/my/scenarios")}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white"
        >
          Back to Simulation Laboratory
        </button>
      </div>
    );

  if (phase === "done" && detail && debrief) {
    const caught = debrief.outcome.indicators_caught || [];
    return (
      <div className="mx-auto max-w-2xl p-6">
        <h1 className="text-2xl font-semibold text-navy">Debrief — {detail.title}</h1>
        <div className="mt-4 rounded-card border border-border bg-card p-5">
          <p className="text-sm text-[var(--muted-foreground)]">
            {debrief.outcome.correct_count ?? debrief.outcome.safe_count ?? 0} of{" "}
            {debrief.outcome.decision_count ?? detail.steps.length} decisions were safe.
          </p>
          {debrief.explanation && (
            <p className="mt-3 text-sm text-foreground">{debrief.explanation}</p>
          )}
          {debrief.correct_action && (
            <p className="mt-2 text-sm text-foreground">
              <span className="font-medium">Safest action: </span>
              {debrief.correct_action}
            </p>
          )}
        </div>

        {detail.indicators.length > 0 && (
          <div className="mt-4 rounded-card border border-border bg-card p-5">
            <h2 className="text-sm font-semibold text-navy">Indicators in this scenario</h2>
            <ul className="mt-2 space-y-2">
              {detail.indicators.map((ind) => {
                const wasCaught = caught.includes(ind.id);
                return (
                  <li key={ind.id} className="text-sm">
                    <span
                      className={`mr-2 inline-block rounded px-2 py-0.5 text-xs font-medium ${
                        wasCaught
                          ? "bg-success/15 text-success"
                          : "bg-warning/15 text-warning"
                      }`}
                    >
                      {wasCaught ? "caught" : "missed"}
                    </span>
                    <span className="font-medium text-foreground">{ind.description}</span>
                    {ind.why && (
                      <span className="text-[var(--muted-foreground)]"> — {ind.why}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {debrief.recommended_dimensions.length > 0 && (
          <div className="mt-4 rounded-card border border-border bg-card p-5">
            <h2 className="text-sm font-semibold text-navy">Recommended next steps</h2>
            <p className="mt-1 text-sm text-[var(--muted-foreground)]">
              These areas would benefit from more practice:{" "}
              {debrief.recommended_dimensions.join(", ")}.
            </p>
          </div>
        )}

        <div className="mt-6 flex gap-3">
          <button
            onClick={() => navigate("/my/scenarios")}
            className="rounded bg-navy px-4 py-2 text-sm font-medium text-white"
          >
            Back to Simulation Laboratory
          </button>
          <button
            onClick={() => navigate("/my/twin")}
            className="rounded border border-border px-4 py-2 text-sm font-medium text-foreground"
          >
            See your Twin
          </button>
        </div>
      </div>
    );
  }

  if (!detail) return null;
  const step = detail.steps[stepIndex];

  return (
    <div className="mx-auto max-w-2xl p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-navy">{detail.title}</h1>
        <span className="text-xs text-[var(--muted-foreground)]">
          difficulty {detail.difficulty}/5 · {detail.channel}
        </span>
      </div>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        Safe practice — a rendered mock inside CyberShield. Nothing is sent outside.
      </p>

      {/* Premise */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
          Premise
        </h2>
        <p className="mt-1 text-sm text-foreground">{detail.premise}</p>
      </div>

      {/* Current step: rendered mock + decisions */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
            Step {stepIndex + 1} of {detail.steps.length}
          </h2>
          {step.screen.channel && (
            <span className="rounded bg-canvas px-2 py-0.5 text-xs text-[var(--muted-foreground)]">
              {step.screen.channel}
            </span>
          )}
        </div>
        <div className="mt-2 rounded border border-border bg-canvas p-4 text-sm text-foreground">
          {step.screen.render}
        </div>

        <div className="mt-4 space-y-2">
          {step.decisions.map((d) => (
            <button
              key={d.id}
              disabled={submitting}
              onClick={() => choose(d)}
              className="w-full rounded-lg border border-border bg-card px-4 py-3 text-left text-sm text-foreground transition hover:border-navy disabled:opacity-50"
            >
              {d.text}
            </button>
          ))}
        </div>
      </div>

      <button
        onClick={() => navigate("/my/scenarios")}
        className="mt-6 text-sm text-[var(--muted-foreground)] underline"
      >
        Abandon and go back
      </button>
    </div>
  );
}