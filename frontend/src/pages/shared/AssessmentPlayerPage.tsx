/**
 * AssessmentPlayerPage (W-46) — N15/N16.
 *
 * Takes one assessment: start an attempt (server returns the questions WITHOUT
 * the answer key), answer them, submit, and see the result (score, pass/fail,
 * per-dimension breakdown). The server scores; the client never receives the
 * key. The baseline is labelled a starting snapshot, never a comprehensive
 * evaluation (spec 5.2).
 *
 * Route: /my/assessments/:slug
 */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";

interface Question {
  id: string;
  stem: string;
  type: string;
  options: string[];
  difficulty: number;
}
interface Attempt {
  attempt_id: string;
  assessment_slug: string;
  questions: Question[];
  time_limit_minutes: number | null;
}
interface Result {
  attempt_id: string;
  assessment_slug: string;
  score: number;
  passed: boolean;
  correct_count: number;
  total_count: number;
  per_dimension: Record<string, number | { correct: number; total: number }>;
  is_best: boolean;
}
interface AssessmentSummary {
  id: string;
  name: string;
  slug: string;
  type: string;
  description: string;
  pass_mark?: number;
}

type Phase = "loading" | "answering" | "result" | "error";

export default function AssessmentPlayerPage() {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();

  const [phase, setPhase] = useState<Phase>("loading");
  const [summary, setSummary] = useState<AssessmentSummary | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Parallel forms A/B (study mode): each form draws its own reviewed bank
  // questions; default NONE draws from both. The choice is recorded with the
  // attempt so A/B equivalence can be measured.
  const [form, setForm] = useState<"A" | "B">("A");

  // Load the assessment summary + start an attempt.
  useEffect(() => {
    void (async () => {
      try {
        const s = await api.get<AssessmentSummary>(`/assessments/${slug}`);
        setSummary(s.data);
        const a = await api.post<Attempt>(`/assessments/${slug}/start`, { form });
        setAttempt(a.data);
        setPhase("answering");
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not start this assessment");
        setPhase("error");
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, form]);

  async function submit() {
    if (!attempt || busy) return;
    setBusy(true);
    try {
      const r = await api.post<Result>(`/assessments/attempts/${attempt.attempt_id}/submit`, {
        answers,
      });
      setResult(r.data);
      setPhase("result");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not submit your answers");
    } finally {
      setBusy(false);
    }
  }

  if (phase === "loading")
    return <div className="p-6 text-[var(--muted-foreground)]">Starting assessment…</div>;
  if (phase === "error")
    return (
      <div className="mx-auto max-w-2xl p-6" role="alert">
        <p className="text-error">{err}</p>
        <button
          onClick={() => navigate("/my/assessments")}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white"
        >
          Back to Assessments
        </button>
      </div>
    );

  if (phase === "result" && result && summary) {
    const dims = Object.entries(result.per_dimension || {});
    return (
      <div className="mx-auto max-w-2xl p-6">
        <h1 className="text-2xl font-semibold text-navy">Result — {summary.name}</h1>
        <div className="mt-4 rounded-card border border-border bg-card p-5">
          <p className="text-3xl font-semibold text-navy">{result.score}</p>
          <p className="mt-1 text-sm text-[var(--muted-foreground)]">
            {result.correct_count} of {result.total_count} correct ·{" "}
            {result.passed ? "Passed" : "Not passed"}
            {result.is_best ? " · best attempt" : ""}
          </p>
        </div>

        {dims.length > 0 && (
          <div className="mt-4 rounded-card border border-border bg-card p-5">
            <h2 className="text-sm font-semibold text-navy">By dimension</h2>
            <ul className="mt-2 space-y-1">
              {dims.map(([dim, score]) => (
                <li key={dim} className="flex items-center justify-between text-sm">
                  <span className="text-foreground">{dim.replace(/_/g, " ")}</span>
                  <span className="font-medium text-navy">
                    {typeof score === "object" && score !== null
                      ? `${(score as { correct?: number }).correct ?? 0} of ${(score as { total?: number }).total ?? 0}`
                      : String(score)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <p className="mt-4 text-xs text-[var(--muted-foreground)]">
          Illustrative readiness based on this assessment. It is not a verified security rating.
        </p>

        <div className="mt-6 flex gap-3">
          <button
            onClick={() => navigate("/my/assessments")}
            className="rounded bg-navy px-4 py-2 text-sm font-medium text-white"
          >
            Back to Assessments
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

  if (!attempt || !summary) return null;
  const answered = Object.keys(answers).length;

  return (
    <div className="mx-auto max-w-2xl p-6">
      <h1 className="text-2xl font-semibold text-navy">{summary.name}</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">{summary.description}</p>
      {/* Parallel forms A/B: switching restarts the attempt with that form's
          question set (study mode equivalence). */}
      <div className="mt-4 flex items-center gap-2 text-sm">
        <span className="text-[var(--muted-foreground)]">Form:</span>
        {(["A", "B"] as const).map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => setForm(f)}
            aria-pressed={form === f}
            className={`rounded border px-3 py-1 font-medium ${
              form === f
                ? "border-navy bg-navy text-white"
                : "border-border text-foreground"
            }`}
          >
            Form {f}
          </button>
        ))}
      </div>
      {summary.type === "baseline" && (
        <p className="mt-2 rounded bg-canvas p-3 text-xs text-[var(--muted-foreground)]">
          This is a starting snapshot from a short questionnaire — not a comprehensive evaluation of
          your cybersecurity capabilities. Confidence is Low until more evidence exists.
        </p>
      )}

      <div className="mt-4 space-y-4">
        {attempt.questions.map((q, i) => (
          <div key={q.id} className="rounded-card border border-border bg-card p-4">
            <p className="text-sm font-medium text-foreground">
              {i + 1}. {q.stem}
            </p>
            <div className="mt-2 space-y-1">
              {q.options.map((opt, oi) => (
                <label key={oi} className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name={q.id}
                    checked={answers[q.id] === oi}
                    onChange={() => setAnswers({ ...answers, [q.id]: oi })}
                  />
                  <span className="text-foreground">{opt}</span>
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6">
        <button
          disabled={busy || answered < attempt.questions.length}
          onClick={submit}
          className="rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {answered < attempt.questions.length
            ? `Answer all questions (${answered}/${attempt.questions.length})`
            : "Submit answers"}
        </button>
      </div>

      {err && (
        <p className="mt-3 text-sm text-error" role="alert">
          {err}
        </p>
      )}
    </div>
  );
}