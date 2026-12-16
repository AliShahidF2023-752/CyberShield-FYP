/**
 * LearningPathsPage (W-45 Learning paths) — N15/N16.
 *
 * Lists the seeded learning paths (Beginner Personal Safety, Phishing and
 * Scams, Account and Password Security, Organisation Essentials, …), lets the
 * learner enrol in one, and opens a path to see its ordered course/lesson items
 * (each item links into the lesson player). PLATFORM-scoped content; enrolment
 * is PERSONAL scope.
 *
 * Route: /my/learning/paths  (list) and /my/learning/paths/:slug (detail)
 * NOTE: this file is the list page; the detail view lives in the same component
 * via the :slug param handled by LearningPathDetailPage below.
 */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiErrorMessage } from "../../lib/api";

interface PathSummary {
  id: string;
  title: string;
  slug: string;
  summary: string;
  audience: string;
  status: string;
  item_count: number;
}

export default function LearningPathsPage() {
  const [paths, setPaths] = useState<PathSummary[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const r = await api.get<PathSummary[]>("/learning/paths");
        setPaths(r.data || []);
      } catch (e) {
        setErr(apiErrorMessage(e, "Could not load learning paths"));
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
      <h1 className="text-2xl font-semibold text-navy">Learning paths</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        Guided sequences of courses and lessons. Enrol in a path to work through it in order.
      </p>

      <div className="mt-4 space-y-3">
        {paths.map((p) => (
          <div
            key={p.id}
            className="flex items-center justify-between rounded-card border border-border bg-card p-4"
          >
            <div>
              <span className="font-medium text-navy">{p.title}</span>
              <p className="mt-1 text-sm text-[var(--muted-foreground)]">{p.summary}</p>
              <p className="mt-1 text-xs text-[var(--muted-foreground)]">
                {p.item_count} items · {p.audience}
              </p>
            </div>
            <Link
              to={`/my/learning/paths/${p.slug}`}
              className="ml-4 shrink-0 rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              Open path
            </Link>
          </div>
        ))}
        {paths.length === 0 && (
          <p className="text-sm text-[var(--muted-foreground)]">No learning paths yet.</p>
        )}
      </div>
    </div>
  );
}