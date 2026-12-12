/**
 * Incident Companion page (N8 — Part 6.4).
 *
 * Guides a user through an incident across eight states: Understand -> Assess
 * -> Prioritise -> Guide -> Secure -> Verify -> Document -> Educate. Backed by
 * 11 authored playbooks. The LLM only rephrases/answers WITHIN a playbook; it
 * cannot invent steps outside it. Every screen carries the N-6 disclaimer.
 *
 * Personal scope: only this user's incidents are visible. Opt-in sharing with
 * the organisation security contact goes through share_grants.
 */

import { useCallback, useEffect, useState } from "react";
import api from "../../lib/api";

interface PlaybookOption {
  id: string;
  text: string;
}

interface TriageQuestion {
  id: string;
  question: string;
  options: PlaybookOption[];
}

interface Playbook {
  category: string;
  title: string;
  urgency: string;
  triage_questions: TriageQuestion[];
  containment_steps: string[];
  securing_steps: Record<string, string[]>;
  verification_checks: string[];
  what_not_to_do: string[];
  escalation: string;
  prevention_lessons: string[];
  disclaimer: string;
  version: number;
}

interface IncidentReport {
  id: string;
  category: string;
  status: string;
  workflow_state: string;
  narrative: string | null;
  created_at: string;
  disclaimer: string;
}

interface IncidentStep {
  workflow_state: string;
  note: string | null;
  recorded_at: string;
}

const WORKFLOW_STATES = [
  "understand",
  "assess",
  "prioritise",
  "guide",
  "secure",
  "verify",
  "document",
  "educate",
] as const;

const STATE_LABELS: Record<string, string> = {
  understand: "Understand",
  assess: "Assess",
  prioritise: "Prioritise",
  guide: "Guide",
  secure: "Secure",
  verify: "Verify",
  document: "Document",
  educate: "Educate",
};

const URGENCY_COLORS: Record<string, string> = {
  low: "#16a34a",
  medium: "#d97706",
  high: "#ea580c",
  critical: "#dc2626",
};

function stateIndex(state: string): number {
  return WORKFLOW_STATES.indexOf(state as (typeof WORKFLOW_STATES)[number]);
}

export default function IncidentPage() {
  const [categories, setCategories] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [playbook, setPlaybook] = useState<Playbook | null>(null);
  const [reports, setReports] = useState<IncidentReport[]>([]);
  const [activeReport, setActiveReport] = useState<IncidentReport | null>(null);
  const [steps, setSteps] = useState<IncidentStep[]>([]);
  const [narrative, setNarrative] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [shared, setShared] = useState(false);

  const loadCategories = useCallback(async () => {
    try {
      const res = await api.get<{ categories: string[] }>("/incidents/categories");
      setCategories(res.data.categories);
    } catch {
      setError("Could not load incident categories.");
    }
  }, []);

  const loadReports = useCallback(async () => {
    try {
      const res = await api.get<IncidentReport[]>("/incidents");
      setReports(res.data);
    } catch {
      // Non-fatal: the list is optional context.
    }
  }, []);

  useEffect(() => {
    void loadCategories();
    void loadReports();
  }, [loadCategories, loadReports]);

  const loadPlaybook = async (category: string) => {
    setSelectedCategory(category);
    setError(null);
    try {
      const res = await api.get<Playbook>(`/incidents/playbooks/${category}`);
      setPlaybook(res.data);
    } catch {
      setError("Could not load this playbook.");
      setPlaybook(null);
    }
  };

  const startIncident = async () => {
    if (!selectedCategory) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.post<IncidentReport>("/incidents", {
        category: selectedCategory,
      });
      setActiveReport(res.data);
      setShared(false);
      await loadReportDetail(res.data.id);
      await loadReports();
    } catch (err: unknown) {
      const msg = extractDetail(err);
      setError(msg || "Could not start the incident.");
    } finally {
      setLoading(false);
    }
  };

  const loadReportDetail = async (reportId: string) => {
    try {
      const res = await api.get<{ incident: IncidentReport; steps: IncidentStep[] }>(
        `/incidents/${reportId}`
      );
      setActiveReport(res.data.incident);
      setSteps(res.data.steps);
      if (res.data.incident.narrative) setNarrative(res.data.incident.narrative);
    } catch {
      setError("Could not load the incident.");
    }
  };

  const advance = async (target: string) => {
    if (!activeReport) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.post<IncidentReport>(`/incidents/${activeReport.id}/advance`, {
        target_state: target,
      });
      setActiveReport(res.data);
      await loadReportDetail(activeReport.id);
      await loadReports();
    } catch (err: unknown) {
      const msg = extractDetail(err);
      setError(msg || "Could not advance the workflow.");
    } finally {
      setLoading(false);
    }
  };

  const saveNarrative = async () => {
    if (!activeReport) return;
    setLoading(true);
    setError(null);
    try {
      await api.post(`/incidents/${activeReport.id}/narrative`, { narrative });
      await loadReportDetail(activeReport.id);
    } catch (err: unknown) {
      const msg = extractDetail(err);
      setError(msg || "Could not save the narrative.");
    } finally {
      setLoading(false);
    }
  };

  const shareIncident = async () => {
    if (!activeReport) return;
    setLoading(true);
    setError(null);
    try {
      await api.post(`/incidents/${activeReport.id}/share`, {
        shared_with_role: "company_admin",
      });
      setShared(true);
    } catch (err: unknown) {
      const msg = extractDetail(err);
      setError(msg || "Could not share the incident.");
    } finally {
      setLoading(false);
    }
  };

  const openIncident = async (reportId: string) => {
    await loadReportDetail(reportId);
    setShared(false);
  };

  const currentIndex = activeReport ? stateIndex(activeReport.workflow_state) : -1;
  const nextTarget =
    currentIndex >= 0 && currentIndex < WORKFLOW_STATES.length - 1
      ? WORKFLOW_STATES[currentIndex + 1]
      : null;

  return (
    <div className="mx-auto max-w-4xl px-6 py-8">
      <h1 className="text-2xl font-semibold text-navy">Incident Companion</h1>
      <p className="mb-2 text-sm text-[var(--muted-foreground)]">
        Something happened? We&apos;ll walk you through it step by step — understand, assess,
        contain, secure, verify, document, and learn.
      </p>
      {/* N-5 local-processing disclosure: the LLM only rephrases/answers WITHIN an
          authored playbook; it never invents steps. Runs on the local model. */}
      <span className="mb-4 inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-xs text-[var(--muted-foreground)]">
        <span className="material-symbols-outlined text-[14px]">public</span>
        Processed on this deployment's local model
      </span>

      {/* N-6 disclaimer — always visible */}
      <div className="mb-6 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
        <strong>Guidance only.</strong> CyberShield does not execute commands, change accounts or
        devices, or ask for credentials. This is not a replacement for professional incident
        response, forensics, or emergency services.
      </div>

      {error && (
        <div className="mb-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Category picker */}
      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <label className="mb-2 block text-sm font-medium" htmlFor="incident-category">
          What happened?
        </label>
        <div className="flex flex-col sm:flex-row gap-2">
          <select
            id="incident-category"
            value={selectedCategory}
            onChange={(e) => void loadPlaybook(e.target.value)}
            className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
          >
            <option value="">Select an incident type…</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {formatCategory(c)}
              </option>
            ))}
          </select>
          <button
            onClick={() => void startIncident()}
            disabled={loading || !selectedCategory}
            className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50 sm:w-auto w-full"
          >
            {loading ? "Starting…" : "Start guided incident"}
          </button>
        </div>
      </div>

      {/* Playbook guidance (shown once a category is picked) */}
      {playbook && !activeReport && (
        <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <div className="mb-3 flex items-center gap-3">
            <h2 className="text-lg font-semibold">{playbook.title}</h2>
            <span
              className="rounded-full px-2 py-0.5 text-xs font-medium text-white"
              style={{ background: URGENCY_COLORS[playbook.urgency] || "#6b7280" }}
            >
              {playbook.urgency}
            </span>
          </div>

          {playbook.containment_steps.length > 0 && (
            <Section title="First, contain it">
              <ol className="list-decimal space-y-1 pl-5 text-sm">
                {playbook.containment_steps.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ol>
            </Section>
          )}

          {playbook.what_not_to_do.length > 0 && (
            <Section title="Do NOT">
              <ul className="list-disc space-y-1 pl-5 text-sm text-red-700">
                {playbook.what_not_to_do.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </Section>
          )}

          {playbook.escalation && (
            <Section title="When to escalate">
              <p className="text-sm text-[var(--muted-foreground)]">{playbook.escalation}</p>
            </Section>
          )}
        </div>
      )}

      {/* Active incident workflow */}
      {activeReport && (
        <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold">
              Guided incident — {formatCategory(activeReport.category)}
            </h2>
            <span className="text-sm text-[var(--muted-foreground)]">
              Status: {activeReport.status}
            </span>
          </div>

          {/* Workflow progress rail */}
          <div className="mb-6 flex flex-wrap gap-1">
            {WORKFLOW_STATES.map((state, i) => {
              const done = i < currentIndex;
              const current = i === currentIndex;
              return (
                <div
                  key={state}
                  className={`rounded px-2 py-1 text-xs font-medium ${
                    current
                      ? "bg-[var(--accent)] text-white"
                      : done
                        ? "bg-green-100 text-green-800"
                        : "bg-[var(--background)] text-[var(--muted-foreground)]"
                  }`}
                >
                  {STATE_LABELS[state]}
                </div>
              );
            })}
          </div>

          {/* State-specific guidance */}
          {playbook && <StateGuidance state={activeReport.workflow_state} playbook={playbook} />}

          {/* Document step: narrative */}
          {activeReport.workflow_state === "document" && (
            <div className="mt-4">
              <label className="mb-2 block text-sm font-medium" htmlFor="narrative">
                What happened? (timeline + actions taken)
              </label>
              <textarea
                id="narrative"
                value={narrative}
                onChange={(e) => setNarrative(e.target.value)}
                rows={4}
                className="w-full rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
                placeholder="Describe what happened, when, and what you did."
              />
              <button
                onClick={() => void saveNarrative()}
                disabled={loading}
                className="mt-2 rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Save narrative
              </button>
            </div>
          )}

          {/* Advance / export / share controls */}
          <div className="mt-6 flex flex-wrap gap-2">
            {nextTarget && (
              <button
                onClick={() => void advance(nextTarget)}
                disabled={loading}
                className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Continue to {STATE_LABELS[nextTarget]}
              </button>
            )}
            <a
              href={`${api.defaults.baseURL}/incidents/${activeReport.id}/export`}
              target="_blank"
              rel="noreferrer"
              className="rounded border border-[var(--border)] px-4 py-2 text-sm font-medium"
            >
              Export record
            </a>
            {!shared && (
              <button
                onClick={() => void shareIncident()}
                disabled={loading}
                className="rounded border border-[var(--border)] px-4 py-2 text-sm font-medium disabled:opacity-50"
              >
                Share with org security (opt-in)
              </button>
            )}
            {shared && (
              <span className="rounded bg-green-100 px-4 py-2 text-sm font-medium text-green-800">
                Shared with org security contact
              </span>
            )}
          </div>

          {activeReport.status === "closed" && (
            <p className="mt-4 text-sm text-green-700">
              Incident closed. The lessons learned are recorded — you can revisit this guidance any
              time.
            </p>
          )}
        </div>
      )}

      {/* Existing incidents */}
      {reports.length > 0 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h3 className="mb-3 text-sm font-semibold">Your incidents</h3>
          <ul className="space-y-2">
            {reports.map((r) => (
              <li key={r.id} className="flex items-center justify-between">
                <span className="text-sm">
                  {formatCategory(r.category)}{" "}
                  <span className="text-[var(--muted-foreground)]">
                    ({STATE_LABELS[r.workflow_state] || r.workflow_state})
                  </span>
                </span>
                <button
                  onClick={() => void openIncident(r.id)}
                  className="text-sm font-medium text-[var(--accent)]"
                >
                  Open
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Workflow step history */}
      {steps.length > 0 && (
        <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h3 className="mb-3 text-sm font-semibold">Timeline</h3>
          <ul className="space-y-1 text-sm text-[var(--muted-foreground)]">
            {steps.map((s, i) => (
              <li key={i}>
                {STATE_LABELS[s.workflow_state] || s.workflow_state} —{" "}
                {new Date(s.recorded_at).toLocaleString()}
                {s.note ? ` (${s.note})` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      {children}
    </div>
  );
}

function StateGuidance({ state, playbook }: { state: string; playbook: Playbook }) {
  switch (state) {
    case "understand":
    case "assess":
      return playbook.triage_questions.length > 0 ? (
        <div className="space-y-3">
          {playbook.triage_questions.map((q) => (
            <div key={q.id}>
              <p className="mb-1 text-sm font-medium">{q.question}</p>
              <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--muted-foreground)]">
                {q.options.map((o) => (
                  <li key={o.id}>{o.text}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-[var(--muted-foreground)]">
          Take a moment to understand what happened before acting.
        </p>
      );
    case "prioritise":
      return (
        <p className="text-sm text-[var(--muted-foreground)]">
          Based on what you&apos;ve described, focus on the most urgent risk first. The containment
          steps below are ordered by priority.
        </p>
      );
    case "guide":
      return (
        <GuidanceList title="Containment steps" items={playbook.containment_steps} ordered />
      );
    case "secure":
      return (
        <div className="space-y-3">
          {Object.entries(playbook.securing_steps).map(([platform, items]) => (
            <GuidanceList key={platform} title={capitalize(platform)} items={items} />
          ))}
        </div>
      );
    case "verify":
      return <GuidanceList title="Verify it worked" items={playbook.verification_checks} />;
    case "document":
      return (
        <p className="text-sm text-[var(--muted-foreground)]">
          Record what happened and what you did. This creates a timeline you can export or share.
        </p>
      );
    case "educate":
      return (
        <div>
          <GuidanceList
            title="Prevention — learn for next time"
            items={playbook.prevention_lessons}
          />
          {/* Spec 1.2a reachability: the Incident Companion offers the journey on
              its Educate (result) stage — turn this incident into a lesson. */}
          <div className="mt-4 border-t border-[var(--border)] pt-3">
            <a
              href="/my/journey"
              className="inline-block rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:opacity-90"
            >
              Start a Resilience Journey from this incident →
            </a>
            <p className="mt-2 text-xs text-[var(--muted-foreground)]">
              A detection never ends with guidance — it starts an improvement journey.
            </p>
          </div>
        </div>
      );
    default:
      return null;
  }
}

function GuidanceList({
  title,
  items,
  ordered = false,
}: {
  title: string;
  items: string[];
  ordered?: boolean;
}) {
  if (items.length === 0) return null;
  const Tag = ordered ? "ol" : "ul";
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <Tag className={ordered ? "list-decimal space-y-1 pl-5 text-sm" : "list-disc space-y-1 pl-5 text-sm"}>
        {items.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </Tag>
    </div>
  );
}

function formatCategory(category: string): string {
  return category
    .split("_")
    .map(capitalize)
    .join(" ");
}

function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function extractDetail(err: unknown): string | null {
  if (err && typeof err === "object" && "response" in err) {
    const response = (err as { response?: { data?: { detail?: string } } }).response;
    return response?.data?.detail ?? null;
  }
  return null;
}