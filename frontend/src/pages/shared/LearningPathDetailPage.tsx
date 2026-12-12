/**
 * LearningPathDetailPage (W-45) — N15/N16.
 *
 * Shows one learning path's ordered items (courses and lessons), lets the
 * learner enrol, and links each item into the lesson player / course player.
 */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";

interface PathItem {
  sort_order: number;
  course?: { title: string; slug: string };
  lesson?: { title: string; slug: string };
}
interface PathDetail {
  id: string;
  title: string;
  slug: string;
  summary: string;
  audience: string;
  status: string;
  item_count: number;
  items: PathItem[];
}

export default function LearningPathDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();

  const [path, setPath] = useState<PathDetail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [enrolled, setEnrolled] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const r = await api.get<PathDetail>(`/learning/paths/${slug}`);
        setPath(r.data);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not load this path");
      } finally {
        setLoading(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  async function enroll() {
    if (!path || busy) return;
    setBusy(true);
    try {
      await api.post("/learning/enroll", { path_slug: path.slug });
      setEnrolled(true);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not enrol");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;
  if (err || !path)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err ?? "Path not found"}</p>
        <button
          onClick={() => navigate("/my/learning/paths")}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white"
        >
          Back to learning paths
        </button>
      </div>
    );

  return (
    <div className="mx-auto max-w-3xl p-6">
      <button
        onClick={() => navigate("/my/learning/paths")}
        className="text-sm text-[var(--muted-foreground)] underline"
      >
        ← Back to learning paths
      </button>
      <h1 className="mt-2 text-2xl font-semibold text-navy">{path.title}</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">{path.summary}</p>

      <div className="mt-4">
        {enrolled ? (
          <p className="rounded bg-success/15 px-4 py-2 text-sm font-medium text-success">
            Enrolled in this path.
          </p>
        ) : (
          <button
            disabled={busy}
            onClick={() => void enroll()}
            className="rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Enrolling…" : "Enrol in this path"}
          </button>
        )}
      </div>

      <h2 className="mt-6 text-sm font-semibold text-navy">
        Items ({path.items.length})
      </h2>
      <ol className="mt-2 space-y-2">
        {path.items.map((item, i) => (
          <li
            key={i}
            className="flex items-center justify-between rounded-card border border-border bg-card p-3"
          >
            <span className="text-sm text-foreground">
              {i + 1}.{" "}
              {item.course
                ? `Course: ${item.course.title}`
                : item.lesson
                  ? `Lesson: ${item.lesson.title}`
                  : "Empty item"}
            </span>
            {item.lesson && (
              <button
                onClick={() => (window.location.href = `/my/learning/${item.lesson!.slug}`)}
                className="ml-3 shrink-0 rounded border border-border px-3 py-1 text-xs font-medium text-foreground hover:bg-canvas"
              >
                Open
              </button>
            )}
            {item.course && !item.lesson && (
              <button
                onClick={() => (window.location.href = `/my/learning/${item.course!.slug}`)}
                className="ml-3 shrink-0 rounded border border-border px-3 py-1 text-xs font-medium text-foreground hover:bg-canvas"
              >
                Open
              </button>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}