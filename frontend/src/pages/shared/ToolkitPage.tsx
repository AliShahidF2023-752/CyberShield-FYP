/**
 * Personal Defense Toolkit page (N9 — Part 6.5).
 *
 * A hub of 10 tools: email analyser, URL analyser, domain intelligence,
 * browser-only password strength (zxcvbn — the password never leaves the page),
 * account + mobile checklists, MFA guide, privacy assessment, data-breach
 * decision tree, and the consolidated Digital Safety Checkup.
 *
 * Everything is PERSONAL-scoped. Tool runs store only non-sensitive metadata.
 */

import { useCallback, useEffect, useState } from "react";
import api from "../../lib/api";
// zxcvbn runs ENTIRELY in the browser. The password is never sent to the server.
import zxcvbn from "zxcvbn";

interface ToolMeta {
  id: string;
  name: string;
  description: string;
  kind: string;
  privacy_class: string;
  dimensions: string[];
  inputs: string[];
}

interface ChecklistItem {
  id: string;
  text: string;
}

interface ChecklistData {
  tool_id: string;
  items: ChecklistItem[];
  progress: Record<string, boolean>;
  done: number;
  total: number;
}

interface MfaMethod {
  method: string;
  strength: string;
  detail: string;
}

interface PrivacyQuestion {
  id: string;
  question: string;
  options: { id: string; text: string; score: number }[];
}

interface ToolkitRun {
  id: string;
  tool_id: string;
  status: string;
  outcome_summary: string | null;
  created_at: string;
}

const STRENGTH_COLORS: Record<number, string> = {
  0: "#dc2626",
  1: "#ea580c",
  2: "#d97706",
  3: "#65a30d",
  4: "#16a34a",
};

const STRENGTH_LABELS: Record<number, string> = {
  0: "Very weak",
  1: "Weak",
  2: "Fair",
  3: "Strong",
  4: "Very strong",
};

export default function ToolkitPage() {
  const [tools, setTools] = useState<ToolMeta[]>([]);
  const [activeTool, setActiveTool] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const loadTools = useCallback(async () => {
    try {
      const res = await api.get<{ tools: ToolMeta[] }>("/toolkit/tools");
      setTools(res.data.tools);
    } catch {
      setError("Could not load the toolkit registry.");
    }
  }, []);

  useEffect(() => {
    void loadTools();
  }, [loadTools]);

  return (
    <div className="mx-auto max-w-4xl px-6 py-8">
      <h1 className="text-2xl font-semibold text-navy">Defense Toolkit</h1>
      <p className="mb-2 text-sm text-[var(--muted-foreground)]">
        Ten tools to check, harden and understand your digital life. Everything here is
        private to you — your organisation never sees these results unless you share them.
      </p>
      {/* N-5 local-processing disclosure: the analyser tools run on the deployment's
          local model (with deterministic fallbacks); nothing is sent to a cloud service. */}
      <span className="mb-6 inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-xs text-[var(--muted-foreground)]">
        <span className="material-symbols-outlined text-[14px]">public</span>
        Processed on this deployment's local model
      </span>

      {error && (
        <div className="mb-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Tool hub grid */}
      <div className="mb-6 grid grid-cols-1 sm:grid-cols-2 gap-3">
        {tools.map((t) => (
          <button
            key={t.id}
            onClick={() => {
              setActiveTool(t.id);
              setError(null);
            }}
            className={`rounded-lg border p-4 text-left transition-colors ${
              activeTool === t.id
                ? "border-[var(--accent)] bg-[var(--card)]"
                : "border-[var(--border)] bg-[var(--card)] hover:border-[var(--accent)]"
            }`}
          >
            <div className="mb-1 flex items-center gap-2">
              <span className="text-sm font-semibold text-navy">{t.name}</span>
              {t.privacy_class === "browser_only" && (
                <span className="rounded bg-green-100 px-1.5 py-0.5 text-[10px] font-medium text-green-800">
                  stays in your browser
                </span>
              )}
            </div>
            <p className="text-xs text-[var(--muted-foreground)]">{t.description}</p>
          </button>
        ))}
      </div>

      {/* Active tool panel */}
      {activeTool && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          {activeTool === "email_phishing_analyser" && <EmailTool />}
          {activeTool === "suspicious_url_analyser" && <UrlTool />}
          {activeTool === "domain_intelligence" && <DomainTool />}
          {activeTool === "password_strength" && <PasswordTool />}
          {(activeTool === "account_security_checklist" ||
            activeTool === "mobile_security_checklist") && (
            <ChecklistTool toolId={activeTool} />
          )}
          {activeTool === "mfa_security_guide" && <MfaTool />}
          {activeTool === "privacy_assessment" && <PrivacyTool />}
          {activeTool === "data_breach_response" && <BreachTool />}
          {activeTool === "digital_safety_checkup" && <CheckupTool />}
        </div>
      )}

      <RecentRuns />
    </div>
  );
}

/* ── Email analyser ─────────────────────────────────────────────────────── */

function EmailTool() {
  const [content, setContent] = useState("");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    if (!content.trim()) return;
    setLoading(true);
    setErr(null);
    try {
      const res = await api.post<{ result: Record<string, unknown> }>("/toolkit/email", {
        email_content: content,
      });
      setResult(res.data.result);
    } catch (e: unknown) {
      setErr(detailOf(e) || "Analysis failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Email Phishing Analyser</h2>
      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        rows={6}
        placeholder="Paste the email headers + body here…"
        className="mb-2 w-full rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
      />
      <button
        onClick={() => void run()}
        disabled={loading || !content.trim()}
        className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
      >
        {loading ? "Analysing…" : "Analyse email"}
      </button>
      {err && <p className="mt-2 text-sm text-red-600">{err}</p>}
      {result && <VerdictBlock result={result} />}
    </div>
  );
}

/* ── URL analyser ───────────────────────────────────────────────────────── */

function UrlTool() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    if (!url.trim()) return;
    setLoading(true);
    setErr(null);
    try {
      const res = await api.post<{ result: Record<string, unknown> }>("/toolkit/url", {
        url: url.trim(),
      });
      setResult(res.data.result);
    } catch (e: unknown) {
      setErr(detailOf(e) || "Analysis failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Suspicious URL Analyser</h2>
      <div className="mb-2 flex flex-col sm:flex-row gap-2">
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://example.com/suspicious"
          className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
          onKeyDown={(e) => e.key === "Enter" && void run()}
        />
        <button
          onClick={() => void run()}
          disabled={loading || !url.trim()}
          className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {loading ? "Checking…" : "Check URL"}
        </button>
      </div>
      {err && <p className="mt-2 text-sm text-red-600">{err}</p>}
      {result && <VerdictBlock result={result} />}
    </div>
  );
}

function VerdictBlock({ result }: { result: Record<string, unknown> }) {
  const verdict = String(result.verdict ?? "unknown");
  const confidence = result.confidence as string | undefined;
  // New shared AnalyserResult schema (spec 6.2): indicators with verified/assumed basis.
  const indicators =
    (result.indicators as { id?: string; description?: string; snippet?: string; weight?: number; basis?: string }[]) ||
    [];
  const missingEvidence = (result.missing_evidence as string[]) || [];
  const verifySafely = (result.verify_safely as string[]) || [];
  const recommendedActions = (result.recommended_actions as string[]) || [];
  const limitations = (result.limitations as string[]) || [];
  // Legacy fallback (old risk-engine shape) so old result screens keep working.
  const legacyFindings =
    (result.findings as { feature: string; weight: number; detail: string }[]) || [];

  return (
    <div className="mt-4 rounded border border-[var(--border)] p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold capitalize">
          {verdict === "no_strong_indicators"
            ? "No strong indicators found"
            : verdict.replace(/_/g, " ")}
        </span>
        {confidence && (
          <span className="text-xs text-[var(--muted-foreground)]">
            Confidence: {confidence}
          </span>
        )}
      </div>

      {indicators.length > 0 && (
        <div className="mb-3">
          <div className="mb-1 text-xs font-semibold text-[var(--muted-foreground)]">
            Indicators
          </div>
          <ul className="space-y-1 text-sm">
            {indicators.map((ind, i) => (
              <li key={ind.id ?? i} className="flex items-start gap-2">
                <span
                  className={`mt-0.5 shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${
                    ind.basis === "verified"
                      ? "bg-green-100 text-green-800"
                      : "bg-amber-100 text-amber-800"
                  }`}
                >
                  {ind.basis ?? "assumed"}
                </span>
                <span>
                  {ind.description}
                  {ind.snippet ? (
                    <span className="text-[var(--muted-foreground)]"> — “{ind.snippet}”</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {verifySafely.length > 0 && (
        <div className="mb-3">
          <div className="mb-1 text-xs font-semibold text-[var(--muted-foreground)]">
            Verify safely
          </div>
          <ul className="list-disc space-y-0.5 pl-5 text-sm">
            {verifySafely.map((v, i) => (
              <li key={i}>{v}</li>
            ))}
          </ul>
        </div>
      )}

      {recommendedActions.length > 0 && (
        <div className="mb-3">
          <div className="mb-1 text-xs font-semibold text-[var(--muted-foreground)]">
            Recommended actions
          </div>
          <ul className="list-disc space-y-0.5 pl-5 text-sm">
            {recommendedActions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </div>
      )}

      {missingEvidence.length > 0 && (
        <div className="mb-3">
          <div className="mb-1 text-xs font-semibold text-[var(--muted-foreground)]">
            Missing evidence
          </div>
          <ul className="list-disc space-y-0.5 pl-5 text-sm text-[var(--muted-foreground)]">
            {missingEvidence.map((m, i) => (
              <li key={i}>{m}</li>
            ))}
          </ul>
        </div>
      )}

      {limitations.length > 0 && (
        <p className="mb-2 text-xs text-[var(--muted-foreground)]">
          Limitations: {limitations.join("; ")}
        </p>
      )}

      {/* Legacy findings (old risk-engine shape) — kept for compatibility. */}
      {legacyFindings.length > 0 && (
        <ul className="space-y-1 text-sm">
          {legacyFindings.map((f, i) => (
            <li key={i}>
              <span className="font-medium">{f.feature}</span>{" "}
              <span className="text-[var(--muted-foreground)]">(+{f.weight}) — {f.detail}</span>
            </li>
          ))}
        </ul>
      )}

      {/* Spec 1.2a reachability: every analyser result offers the journey. */}
      <div className="mt-4 border-t border-[var(--border)] pt-3">
        <a
          href="/my/journey"
          className="inline-block rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:opacity-90"
        >
          Start a Resilience Journey →
        </a>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">
          A detection never ends with a verdict — it starts an improvement journey.
        </p>
      </div>
    </div>
  );
}

/* ── Domain intelligence ────────────────────────────────────────────────── */

function DomainTool() {
  const [domain, setDomain] = useState("");
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    if (!domain.trim()) return;
    setLoading(true);
    setErr(null);
    try {
      const res = await api.post<{ report: Record<string, unknown> }>("/toolkit/domain", {
        domain: domain.trim(),
      });
      setReport(res.data.report);
    } catch (e: unknown) {
      setErr(detailOf(e) || "Lookup failed.");
    } finally {
      setLoading(false);
    }
  };

  const fields = (report?.fields as Record<string, Record<string, unknown>>) || {};

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Domain Intelligence Checker</h2>
      <div className="mb-2 flex flex-col sm:flex-row gap-2">
        <input
          value={domain}
          onChange={(e) => setDomain(e.target.value)}
          placeholder="example.com"
          className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
          onKeyDown={(e) => e.key === "Enter" && void run()}
        />
        <button
          onClick={() => void run()}
          disabled={loading || !domain.trim()}
          className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {loading ? "Checking…" : "Check domain"}
        </button>
      </div>
      {err && <p className="mt-2 text-sm text-red-600">{err}</p>}
      {report && (
        <div className="mt-4 space-y-3">
          {Object.entries(fields).map(([name, field]) => (
            <div key={name} className="rounded border border-[var(--border)] p-3">
              <div className="mb-1 text-sm font-semibold capitalize">{name.replace(/_/g, " ")}</div>
              <div className="text-xs text-[var(--muted-foreground)]">
                Source: {String(field.source ?? "unknown")}
              </div>
              <div className="text-sm">
                {field.value !== undefined
                  ? String(field.value)
                  : field.resolves !== undefined
                    ? field.resolves
                      ? `Resolves to ${(field.resolved_ips as string[])?.join(", ")}`
                      : "Does not resolve safely"
                    : field.valid !== undefined
                      ? field.valid
                        ? "Valid TLS"
                        : "No valid TLS"
                      : ""}
              </div>
              {typeof field.note === "string" && field.note ? (
                <div className="mt-1 text-xs text-[var(--muted-foreground)]">{field.note}</div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Password strength (browser-only) ───────────────────────────────────── */

function PasswordTool() {
  const [password, setPassword] = useState("");
  const [result, setResult] = useState<ReturnType<typeof zxcvbn> | null>(null);
  const [recorded, setRecorded] = useState(false);

  // zxcvbn runs entirely in the browser. The password is NEVER sent anywhere.
  const onChange = (value: string) => {
    setPassword(value);
    setRecorded(false);
    if (value) {
      setResult(zxcvbn(value));
    } else {
      setResult(null);
    }
  };

  const recordUse = async () => {
    // Record only that the tool was used — never the password.
    try {
      await api.post("/toolkit/password/used");
      setRecorded(true);
    } catch {
      // Non-fatal.
    }
  };

  const strength = result?.score ?? 0;

  return (
    <div>
      <h2 className="mb-1 text-lg font-semibold">Password Strength Education</h2>
      <p className="mb-3 text-xs text-green-700">
        🔒 This runs entirely in your browser. Your password is never sent to the server, never
        logged, and never given to the AI.
      </p>
      <input
        type="text"
        value={password}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Type a password to test it…"
        autoComplete="new-password"
        className="mb-2 w-full rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
      />
      {result && (
        <div className="mb-3">
          <div className="mb-1 flex items-center gap-2">
            <div className="h-2 flex-1 rounded bg-[var(--border)]">
              <div
                className="h-2 rounded"
                style={{
                  width: `${((strength + 1) / 5) * 100}%`,
                  background: STRENGTH_COLORS[strength],
                }}
              />
            </div>
            <span className="text-sm font-medium" style={{ color: STRENGTH_COLORS[strength] }}>
              {STRENGTH_LABELS[strength]}
            </span>
          </div>
          {result.feedback.warning && (
            <p className="text-sm text-amber-700">{result.feedback.warning}</p>
          )}
          {result.feedback.suggestions.length > 0 && (
            <ul className="mt-1 list-disc pl-5 text-sm text-[var(--muted-foreground)]">
              {result.feedback.suggestions.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {password && !recorded && (
        <button
          onClick={() => void recordUse()}
          className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white"
        >
          Save this check to my toolkit history
        </button>
      )}
      {recorded && (
        <p className="text-sm text-green-700">Saved to your toolkit history (password not stored).</p>
      )}
    </div>
  );
}

/* ── Checklists ─────────────────────────────────────────────────────────── */

function ChecklistTool({ toolId }: { toolId: string }) {
  const [data, setData] = useState<ChecklistData | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<ChecklistData>(`/toolkit/checklists/${toolId}`);
      setData(res.data);
    } catch {
      setErr("Could not load the checklist.");
    }
  }, [toolId]);

  useEffect(() => {
    void load();
  }, [load]);

  const toggle = async (itemId: string, completed: boolean) => {
    try {
      await api.post(`/toolkit/checklists/${toolId}/item`, {
        item_id: itemId,
        completed,
      });
      await load();
    } catch {
      setErr("Could not update the item.");
    }
  };

  if (!data) return <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>;

  return (
    <div>
      <h2 className="mb-1 text-lg font-semibold">
        {toolId === "account_security_checklist" ? "Account Security Checklist" : "Mobile Security Checklist"}
      </h2>
      <p className="mb-3 text-sm text-[var(--muted-foreground)]">
        {data.done} of {data.total} done
      </p>
      {err && <p className="mb-2 text-sm text-red-600">{err}</p>}
      <ul className="space-y-2">
        {data.items.map((item) => {
          const done = data.progress[item.id] ?? false;
          return (
            <li key={item.id} className="flex items-start gap-2">
              <input
                type="checkbox"
                checked={done}
                onChange={(e) => void toggle(item.id, e.target.checked)}
                className="mt-1"
              />
              <span className={`text-sm ${done ? "line-through text-[var(--muted-foreground)]" : ""}`}>
                {item.text}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ── MFA guide ──────────────────────────────────────────────────────────── */

function MfaTool() {
  const [guide, setGuide] = useState<MfaMethod[]>([]);
  useEffect(() => {
    void api
      .get<{ guide: MfaMethod[] }>("/toolkit/mfa-guide")
      .then((r) => setGuide(r.data.guide))
      .catch(() => setGuide([]));
  }, []);

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">MFA Security Guide</h2>
      <div className="space-y-3">
        {guide.map((m, i) => (
          <div key={i} className="rounded border border-[var(--border)] p-3">
            <div className="mb-1 flex items-center gap-2">
              <span className="text-sm font-semibold">{m.method}</span>
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                  m.strength === "Strongest"
                    ? "bg-green-100 text-green-800"
                    : m.strength === "Strong"
                      ? "bg-blue-100 text-blue-800"
                      : "bg-amber-100 text-amber-800"
                }`}
              >
                {m.strength}
              </span>
            </div>
            <p className="text-sm text-[var(--muted-foreground)]">{m.detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ── Privacy assessment ─────────────────────────────────────────────────── */

function PrivacyTool() {
  const [questions, setQuestions] = useState<PrivacyQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [score, setScore] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void api
      .get<{ questionnaire: PrivacyQuestion[] }>("/toolkit/privacy-questionnaire")
      .then((r) => setQuestions(r.data.questionnaire))
      .catch(() => setQuestions([]));
  }, []);

  const submit = async () => {
    setLoading(true);
    try {
      const res = await api.post<{ score: number }>("/toolkit/privacy/submit", { answers });
      setScore(res.data.score);
    } catch {
      // Non-fatal.
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Privacy Assessment</h2>
      <div className="space-y-4">
        {questions.map((q) => (
          <div key={q.id}>
            <p className="mb-1 text-sm font-medium">{q.question}</p>
            <div className="flex flex-col gap-1">
              {q.options.map((o) => (
                <label key={o.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name={q.id}
                    checked={answers[q.id] === o.id}
                    onChange={() => setAnswers((a) => ({ ...a, [q.id]: o.id }))}
                  />
                  {o.text}
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>
      <button
        onClick={() => void submit()}
        disabled={loading || Object.keys(answers).length < questions.length}
        className="mt-4 rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
      >
        {loading ? "Scoring…" : "Get my privacy score"}
      </button>
      {score !== null && (
        <p className="mt-3 text-sm font-medium">
          Your privacy self-assessment score: {score}/100
        </p>
      )}
    </div>
  );
}

/* ── Data breach decision tree ──────────────────────────────────────────── */

function BreachTool() {
  const [tree, setTree] = useState<Record<string, Record<string, unknown>> | null>(null);
  const [node, setNode] = useState<string>("start");
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    void api
      .get<{ tree: Record<string, Record<string, unknown>>; note: string }>("/toolkit/breach-tree")
      .then((r) => {
        setTree(r.data.tree);
        setNote(r.data.note);
      })
      .catch(() => setTree(null));
  }, []);

  if (!tree) return <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>;

  const current = tree[node];
  const choose = (branchKey: string) => {
    const branches = current.branches as Record<string, { goto: string }> | undefined;
    if (branches?.[branchKey]) setNode(branches[branchKey].goto);
  };
  const restart = () => setNode("start");

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Data Breach Response Guidance</h2>
      {note && <p className="mb-3 text-xs text-[var(--muted-foreground)]">{note}</p>}
      {current.guidance ? (
        <div>
          <p className="mb-3 rounded border border-[var(--border)] bg-[var(--background)] p-3 text-sm">
            {String(current.guidance)}
          </p>
          <button
            onClick={restart}
            className="rounded border border-[var(--border)] px-4 py-2 text-sm font-medium"
          >
            Start over
          </button>
        </div>
      ) : (
        <div>
          <p className="mb-2 text-sm font-medium">{String(current.question)}</p>
          <div className="flex flex-col gap-2">
            {Object.entries((current.branches as Record<string, unknown>) || {}).map(([key]) => (
              <button
                key={key}
                onClick={() => choose(key)}
                className="rounded border border-[var(--border)] px-4 py-2 text-left text-sm capitalize hover:border-[var(--accent)]"
              >
                {key.replace(/_/g, " ")}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* ── Digital Safety Checkup ─────────────────────────────────────────────── */

function CheckupTool() {
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);

  const run = async () => {
    setLoading(true);
    try {
      const res = await api.get<Record<string, unknown>>("/toolkit/checkup");
      setReport(res.data);
    } catch {
      // Non-fatal.
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!report) return <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>;

  const twin = report.twin as { overall_index?: number; assessed_dimensions?: number } | undefined;
  const checklists = report.checklists as Record<string, { done: number; total: number }>;

  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Digital Safety Checkup</h2>
      <p className="mb-3 text-xs text-[var(--muted-foreground)]">{String(report.disclaimer)}</p>
      {twin && (
        <div className="mb-4 rounded border border-[var(--border)] p-4">
          <div className="text-sm font-semibold">Your Twin</div>
          <div className="text-sm text-[var(--muted-foreground)]">
            Overall index: {twin.overall_index ?? "—"}/100 · Assessed dimensions:{" "}
            {twin.assessed_dimensions ?? 0}/13
          </div>
        </div>
      )}
      <div className="mb-4 rounded border border-[var(--border)] p-4">
        <div className="mb-2 text-sm font-semibold">Checklists</div>
        {Object.entries(checklists || {}).map(([id, c]) => (
          <div key={id} className="text-sm text-[var(--muted-foreground)]">
            {id.replace(/_/g, " ")}: {c.done}/{c.total}
          </div>
        ))}
      </div>
      <button
        onClick={() => void run()}
        disabled={loading}
        className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
      >
        {loading ? "Refreshing…" : "Refresh checkup"}
      </button>
    </div>
  );
}

/* ── Recent runs ────────────────────────────────────────────────────────── */

function RecentRuns() {
  const [runs, setRuns] = useState<ToolkitRun[]>([]);
  useEffect(() => {
    void api
      .get<ToolkitRun[]>("/toolkit/runs")
      .then((r) => setRuns(r.data))
      .catch(() => setRuns([]));
  }, []);

  if (runs.length === 0) return null;

  return (
    <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
      <h3 className="mb-3 text-sm font-semibold">Recent toolkit activity</h3>
      <ul className="space-y-1 text-sm text-[var(--muted-foreground)]">
        {runs.slice(0, 10).map((r) => (
          <li key={r.id}>
            {r.tool_id.replace(/_/g, " ")} — {r.outcome_summary || "completed"} (
            {new Date(r.created_at).toLocaleDateString()})
          </li>
        ))}
      </ul>
    </div>
  );
}

function detailOf(err: unknown): string | null {
  if (err && typeof err === "object" && "response" in err) {
    const response = (err as { response?: { data?: { detail?: string } } }).response;
    return response?.data?.detail ?? null;
  }
  return null;
}