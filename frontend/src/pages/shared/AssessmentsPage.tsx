/**
 * AssessmentsPage (W-46 Assessment player + results entry) — N15/N16.
 *
 * Lists the available assessments (baseline "Starting snapshot", topic exams).
 * The baseline is labelled a starting snapshot and never presented as a
 * comprehensive evaluation (spec 5.2). The player itself submits to the server,
 * which scores (the client never receives the key).
 */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiErrorMessage } from "../../lib/api";

interface Assessment {
  id: string;
  name: string;
  slug: string;
  type: string;
  description: string;
}

const TYPE_LABELS: Record<string, string> = {
  baseline: "Starting snapshot",
  topic: "Topic exam",
  post_training: "Post-training",
  periodic: "Periodic reassessment",
  certification: "Certification",
};

export default function AssessmentsPage() {
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const r = await api.get<Assessment[]>("/assessments");
        setAssessments(r.data || []);
      } catch (e) {
        setErr(apiErrorMessage(e, "Could not load assessments"));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;
  if (err)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err}</p>
      </div>
    );

  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="text-2xl font-semibold text-navy">Assessments</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        The server scores every assessment — you never see the answer key before submitting.
      </p>

      <div className="mt-4 space-y-3">
        {assessments.map((a) => (
          <div
            key={a.id}
            className="flex items-center justify-between rounded-card border border-border bg-card p-4"
          >
            <div>
              <div className="flex items-center gap-2">
                <span className="font-medium text-navy">{a.name}</span>
                <span className="rounded bg-canvas px-2 py-0.5 text-xs text-[var(--muted-foreground)]">
                  {TYPE_LABELS[a.type] ?? a.type}
                </span>
              </div>
              <p className="mt-1 text-sm text-[var(--muted-foreground)]">{a.description}</p>
              {a.type === "baseline" && (
                <p className="mt-2 text-xs text-[var(--muted-foreground)]">
                  A starting snapshot from a short questionnaire — not a comprehensive evaluation of
                  your cybersecurity capabilities.
                </p>
              )}
            </div>
            <Link
              to={`/my/assessments/${a.slug}`}
              className="ml-4 shrink-0 rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              Take assessment
            </Link>
          </div>
        ))}
        {assessments.length === 0 && (
          <p className="text-sm text-[var(--muted-foreground)]">No assessments available yet.</p>
        )}
      </div>
    </div>
  );
}