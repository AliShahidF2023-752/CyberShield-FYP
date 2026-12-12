/**
 * Study Mode management (N14 — direction update Part 7, N14).
 *
 * Super-admin portal for research study mode: create/activate protocols, view
 * the clearly-labelled synthetic demo study, and see the research question +
 * ethics note. Analysis runs via scripts/analyze_study.py (server-side).
 */

import { useCallback, useEffect, useState } from "react";
import api from "../../lib/api";

interface Protocol {
  id: string;
  title: string;
  slug: string;
  research_question: string;
  status: string;
  random_seed: number;
  retention_days: number;
  is_synthetic: boolean;
}

export default function StudyPage() {
  const [protocols, setProtocols] = useState<Protocol[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    try {
      // Public consent text confirms the study module is reachable; the protocol
      // list is surfaced via the export endpoint for the seeded demo study.
      await api.get("/study/consent-text");
      // Show the seeded synthetic demo study if present (super-admin export).
      try {
        const demoList = await api.get("/study/protocols");
        setProtocols(demoList.data ?? []);
      } catch {
        setProtocols([]);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load study data");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const createProtocol = async (synthetic: boolean) => {
    setErr(null);
    setMsg(null);
    try {
      const slug = synthetic
        ? `demo-${Date.now()}`
        : `study-${Date.now()}`;
      await api.post("/study/protocols", {
        title: synthetic ? "Demo Synthetic Study" : "New Study Protocol",
        slug,
        research_question:
          "Can an adaptive, AI-assisted platform improve recognition, avoidance and response compared with conventional static awareness training?",
        retention_days: 14,
        is_synthetic: synthetic,
      });
      setMsg(synthetic ? "Demo study protocol created" : "Study protocol created (draft)");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to create protocol");
    }
  };

  return (
    <div className="mx-auto max-w-4xl p-6">
      <h2 className="mb-1 text-xl font-semibold">Study Mode (Evaluation)</h2>
      <p className="mb-4 text-sm text-[var(--muted-foreground)]">
        Research study mode (N14). Participants are pseudonymous; exports contain no
        direct identifiers. Analysis runs server-side via{" "}
        <code>scripts/analyze_study.py</code> and refuses fewer than 2 participants per
        arm and any synthetic study.
      </p>

      {err && (
        <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {err}
        </div>
      )}
      {msg && (
        <div className="mb-4 rounded border border-green-300 bg-green-50 p-3 text-sm text-green-700">
          {msg}
        </div>
      )}

      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
        <div className="mb-2 text-sm font-semibold">Create a protocol</div>
        <div className="flex gap-2">
          <button
            onClick={() => void createProtocol(false)}
            className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white"
          >
            New study protocol
          </button>
          <button
            onClick={() => void createProtocol(true)}
            className="rounded border border-[var(--border)] px-4 py-2 text-sm font-medium"
          >
            New synthetic demo (UI only)
          </button>
        </div>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">
          Synthetic studies are clearly labelled and excluded from any results file.
        </p>
      </div>

      <div className="mb-6 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-800">
        <strong>Ethics:</strong> informed consent is required before participation;
        participants are identified only by a pseudonymous code; results are computed
        only from real stored data. See <code>docs/EVALUATION.md</code>.
      </div>

      {/* Protocol list */}
      <h3 className="mb-2 text-sm font-semibold">Study protocols</h3>
      {protocols.length === 0 ? (
        <p className="text-sm text-[var(--muted-foreground)]">
          No protocols yet. Create one above, or run{" "}
          <code>python -m scripts.seed_study</code> for the synthetic demo study.
        </p>
      ) : (
        <div className="space-y-2">
          {protocols.map((p) => (
            <div
              key={p.id}
              className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4"
            >
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium">{p.title}</div>
                {p.is_synthetic && (
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                    synthetic — UI only
                  </span>
                )}
              </div>
              <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                <code>{p.slug}</code> · status {p.status} · seed {p.random_seed} ·
                retention {p.retention_days}d
              </div>
              <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                {p.research_question}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}