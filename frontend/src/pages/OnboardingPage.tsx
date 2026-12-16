/**
 * Onboarding page (N15 — W-40).
 *
 * Guided first-run experience for a new user:
 *   1. Welcome + what to expect
 *   2. Baseline assessment (starting snapshot — skippable but nudged)
 *   3. First Twin snapshot / next steps
 *
 * The baseline assessment is labelled "Starting snapshot from a short
 * questionnaire" and never presented as a comprehensive evaluation (spec 5.2).
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { apiErrorMessage } from "../lib/api";

type Step = "welcome" | "assessment" | "results" | "done";

interface Question {
  id: string;
  stem: string;
  type: string;
  options: { text: string }[] | string[];
  difficulty: number;
}

interface Attempt {
  attempt_id: string;
  assessment_slug: string;
  questions: Question[];
  time_limit_minutes: number | null;
}

interface Result {
  score: number;
  passed: boolean;
  correct_count: number;
  total_count: number;
  per_dimension: Record<string, number>;
}

const BASELINE_SLUG = "baseline-starting-snapshot";

export default function OnboardingPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>("welcome");
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, number | number[]>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [qIndex, setQIndex] = useState(0);

  // Start the baseline assessment.
  const startBaseline = async () => {
    setErr(null);
    setBusy(true);
    try {
      const resp = await api.post<Attempt>(`/assessments/${BASELINE_SLUG}/start`);
      setAttempt(resp.data);
      setAnswers({});
      setQIndex(0);
      setStep("assessment");
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not start the assessment"));
    } finally {
      setBusy(false);
    }
  };

  // Submit the answers.
  const submit = async () => {
    if (!attempt) return;
    setErr(null);
    setBusy(true);
    try {
      const resp = await api.post<Result>(`/assessments/attempts/${attempt.attempt_id}/submit`, {
        answers,
      });
      setResult(resp.data);
      setStep("results");
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not submit the assessment"));
    } finally {
      setBusy(false);
    }
  };

  const question = attempt?.questions[qIndex];
  const optionText = (o: Question["options"][number]): string =>
    typeof o === "string" ? o : o.text;

  return (
    <div className="mx-auto max-w-2xl px-4 py-10">
      {/* Progress indicator */}
      <div className="mb-8 flex items-center justify-center gap-2">
        {(["welcome", "assessment", "results", "done"] as Step[]).map((s, i) => (
          <div
            key={s}
            className={`h-2 w-16 rounded-full ${
              ["welcome", "assessment", "results", "done"].indexOf(step) >= i
                ? "bg-[#1F4E79]"
                : "bg-slate-200"
            }`}
          />
        ))}
      </div>

      {err && (
        <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {err}
        </div>
      )}

      {/* ── Step 1: Welcome ── */}
      {step === "welcome" && (
        <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8 text-center">
          <span className="material-symbols-outlined text-4xl text-[#1F4E79]">waving_hand</span>
          <h1 className="mt-3 text-2xl font-bold text-[#1F4E79]">Welcome to CyberShield</h1>
          <p className="mx-auto mt-3 max-w-md text-slate-600">
            Let's get you started. We'll begin with a short questionnaire that gives you a{" "}
            <strong>starting snapshot</strong> of your cybersecurity awareness. It's not a test —
            it helps us personalise your learning.
          </p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-center">
            <button
              onClick={() => void startBaseline()}
              disabled={busy}
              className="rounded-lg bg-[#1F4E79] px-6 py-3 font-medium text-white hover:bg-[#163a5c] disabled:opacity-50"
            >
              {busy ? "Starting…" : "Take the starting snapshot"}
            </button>
            <button
              onClick={() => setStep("done")}
              className="rounded-lg border border-[var(--border,#D5DAE2)] px-6 py-3 font-medium text-slate-600 hover:bg-slate-50"
            >
              Skip for now
            </button>
          </div>
          <p className="mt-4 text-xs text-slate-400">
            You can take the snapshot any time from your dashboard.
          </p>
        </div>
      )}

      {/* ── Step 2: Assessment player ── */}
      {step === "assessment" && attempt && question && (
        <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8">
          <div className="mb-2 flex items-center justify-between text-sm text-slate-500">
            <span aria-live="polite">
              Question {qIndex + 1} of {attempt.questions.length}
            </span>
            <span>Starting snapshot</span>
          </div>
          <div
            className="mb-6 h-1.5 w-full rounded-full bg-slate-100"
            role="progressbar"
            aria-valuenow={qIndex + 1}
            aria-valuemin={1}
            aria-valuemax={attempt.questions.length}
            aria-label="Assessment progress"
          >
            <div
              className="h-1.5 rounded-full bg-[#1F4E79]"
              style={{ width: `${((qIndex + 1) / attempt.questions.length) * 100}%` }}
            />
          </div>

          {/* WCAG: fieldset/legend groups the question with its options. */}
          <fieldset>
            <legend className="mb-5 text-lg font-medium text-slate-800">{question.stem}</legend>

          <div className="space-y-2">
            {question.options.map((opt, i) => {
              const selected =
                question.type === "multi"
                  ? Array.isArray(answers[question.id]) && (answers[question.id] as number[]).includes(i)
                  : answers[question.id] === i;
              return (
                <button
                  key={i}
                  onClick={() => {
                    setAnswers((prev) => {
                      if (question.type === "multi") {
                        const cur = Array.isArray(prev[question.id]) ? (prev[question.id] as number[]) : [];
                        const next = cur.includes(i) ? cur.filter((x) => x !== i) : [...cur, i];
                        return { ...prev, [question.id]: next };
                      }
                      return { ...prev, [question.id]: i };
                    });
                  }}
                  aria-pressed={selected}
                  className={`w-full rounded-lg border px-4 py-3 text-left text-sm transition-colors ${
                    selected
                      ? "border-[#1F4E79] bg-blue-50 text-[#1F4E79]"
                      : "border-[var(--border,#D5DAE2)] hover:bg-slate-50"
                  }`}
                >
                  {optionText(opt)}
                </button>
              );
            })}
          </div>
          </fieldset>

          <div className="mt-6 flex justify-between">
            <button
              onClick={() => setQIndex((i) => Math.max(0, i - 1))}
              disabled={qIndex === 0}
              className="rounded-lg border border-[var(--border,#D5DAE2)] px-4 py-2 text-sm font-medium text-slate-600 disabled:opacity-40"
            >
              ← Back
            </button>
            {qIndex < attempt.questions.length - 1 ? (
              <button
                onClick={() => setQIndex((i) => i + 1)}
                className="rounded-lg bg-[#1F4E79] px-5 py-2 text-sm font-medium text-white hover:bg-[#163a5c]"
              >
                Next →
              </button>
            ) : (
              <button
                onClick={() => void submit()}
                disabled={busy}
                className="rounded-lg bg-green-600 px-5 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                {busy ? "Submitting…" : "Finish"}
              </button>
            )}
          </div>
        </div>
      )}

      {/* ── Step 3: Results ── */}
      {step === "results" && result && (
        <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8 text-center">
          <span className="material-symbols-outlined text-4xl text-[#1F4E79]">target</span>
          <h1 className="mt-3 text-2xl font-bold text-[#1F4E79]">Your starting snapshot</h1>
          <p className="mt-2 text-slate-600">
            You answered {result.correct_count} of {result.total_count} correctly.
          </p>
          <div className="mx-auto mt-6 max-w-sm rounded-lg bg-blue-50 p-4">
            <p className="text-sm text-slate-600">
              This is an <strong>illustrative readiness index</strong> based on your training and
              practice. It is not a verified security rating. Confidence is low until you build more
              evidence.
            </p>
          </div>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-center">
            <button
              onClick={() => navigate("/my/dashboard")}
              className="rounded-lg bg-[#1F4E79] px-6 py-3 font-medium text-white hover:bg-[#163a5c]"
            >
              Go to my dashboard
            </button>
            <button
              onClick={() => navigate("/my/progress")}
              className="rounded-lg border border-[#1F4E79] px-6 py-3 font-medium text-[#1F4E79] hover:bg-blue-50"
            >
              View my progress
            </button>
          </div>
        </div>
      )}

      {/* ── Step 4: Done (skipped) ── */}
      {step === "done" && (
        <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8 text-center">
          <span className="material-symbols-outlined text-4xl text-[#1F4E79]">rocket_launch</span>
          <h1 className="mt-3 text-2xl font-bold text-[#1F4E79]">You're all set</h1>
          <p className="mt-2 text-slate-600">
            Head to your dashboard to explore. You can take the starting snapshot any time.
          </p>
          <button
            onClick={() => navigate("/my/dashboard")}
            className="mt-6 rounded-lg bg-[#1F4E79] px-6 py-3 font-medium text-white hover:bg-[#163a5c]"
          >
            Go to my dashboard
          </button>
        </div>
      )}
    </div>
  );
}