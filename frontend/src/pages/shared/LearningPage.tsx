/**
 * LearningPage (W-43 Learning Center catalogue) — N15/N16.
 *
 * Lists the 9 learning categories and the course catalogue with filters. Each
 * course links into the lesson player (W-44). Content is PLATFORM-scoped.
 */

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

interface Category {
  code: string;
  name: string;
  description: string;
  course_count: number;
}
interface Course {
  id: string;
  title: string;
  slug: string;
  summary: string;
  category_code?: string | null;
  category_name?: string | null;
  difficulty?: number;
  estimated_minutes?: number;
}

export default function LearningPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const [c, co] = await Promise.all([
          api.get<Category[]>("/learning/categories"),
          api.get<Course[]>("/learning/courses"),
        ]);
        setCategories(c.data || []);
        setCourses(co.data || []);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not load the Learning Center");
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

  const filtered = filter
    ? courses.filter((c) => (c.category_code || "").toUpperCase() === filter.toUpperCase())
    : courses;

  return (
    <div className="mx-auto max-w-5xl p-6">
      <h1 className="text-2xl font-semibold text-navy">Learning Center</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        {categories.length} categories · {courses.length} courses{" "}
        <button
          onClick={() => (window.location.href = "/my/learning/paths")}
          className="ml-2 text-navy underline"
        >
          or follow a learning path →
        </button>
      </p>

      {/* Category filter */}
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          onClick={() => setFilter("")}
          className={`rounded px-3 py-1 text-sm ${!filter ? "bg-navy text-white" : "bg-canvas text-[var(--muted-foreground)]"}`}
        >
          All
        </button>
        {categories.map((cat) => (
          <button
            key={cat.code}
            onClick={() => setFilter(cat.code)}
            className={`rounded px-3 py-1 text-sm ${filter === cat.code ? "bg-navy text-white" : "bg-canvas text-[var(--muted-foreground)]"}`}
            title={cat.description}
          >
            {cat.code} · {cat.name}
          </button>
        ))}
      </div>

      {/* Course catalogue */}
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {filtered.map((course) => (
          <div
            key={course.id}
            className="flex flex-col rounded-card border border-border bg-card p-4"
          >
            <h2 className="font-medium text-navy">{course.title}</h2>
            {course.category_name && (
              <p className="mt-0.5 text-xs uppercase tracking-wide text-[var(--muted-foreground)]">
                {course.category_name}
              </p>
            )}
            <p className="mt-1 flex-1 text-sm text-[var(--muted-foreground)]">{course.summary}</p>
            {course.estimated_minutes != null && (
              <p className="mt-2 text-xs text-[var(--muted-foreground)]">
                ~{course.estimated_minutes} min
                {course.difficulty != null ? ` · difficulty ${course.difficulty}/5` : ""}
              </p>
            )}
            <button
              onClick={() => (window.location.href = `/my/learning/${course.slug}`)}
              className="mt-3 self-start rounded bg-navy px-4 py-2 text-sm font-medium text-white"
            >
              Open course
            </button>
          </div>
        ))}
        {filtered.length === 0 && (
          <p className="text-sm text-[var(--muted-foreground)]">No courses in this category yet.</p>
        )}
      </div>
    </div>
  );
}