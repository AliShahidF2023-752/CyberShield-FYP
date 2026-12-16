/**
 * LessonPlayerPage (W-44) — N15/N16.
 *
 * Opens a course (lesson list), then plays a lesson: its blocks (text /
 * callout / interactive example / video link), an optional knowledge check
 * (questions shown without the answer — scored server-side), and a "mark
 * complete" action that records progress. PLATFORM-scoped content.
 *
 * Route: /my/learning/:slug  (slug = course slug)
 */

import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { api, apiErrorMessage } from "../../lib/api"

interface LessonSummary {
  id: string
  title: string
  slug: string
  sort_order: number
  difficulty: number
  estimated_minutes: number
  status: string
}
interface CourseDetail {
  id: string
  title: string
  slug: string
  summary: string
  category?: string
  difficulty?: number
  estimated_minutes?: number
  lessons: LessonSummary[]
}
interface Block {
  kind: string
  body: Record<string, string>
  sort_order: number
}
interface CheckQuestion {
  id: string
  stem: string
  options: string[]
  difficulty: number
  sort_order: number
}
interface KnowledgeCheck {
  id: string
  title: string
  pass_mark: number
  questions: CheckQuestion[]
}
interface LessonDetail {
  id: string
  title: string
  slug: string
  difficulty: number
  estimated_minutes: number
  blocks: Block[]
  knowledge_check: KnowledgeCheck | null
}

interface KnowledgeCheckResult {
  score: number
  passed: boolean
  pass_mark: number
  correct_count: number
  total_count: number
  results: { question_id: string; correct: boolean; explanation: string | null }[]
}

type Phase = "loading" | "course" | "lesson" | "error"

export default function LessonPlayerPage() {
  const { slug } = useParams<{ slug: string }>()
  const navigate = useNavigate()

  const [phase, setPhase] = useState<Phase>("loading")
  const [course, setCourse] = useState<CourseDetail | null>(null)
  const [lesson, setLesson] = useState<LessonDetail | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [checkResult, setCheckResult] = useState<KnowledgeCheckResult | null>(null)
  const [completed, setCompleted] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Load the course detail.
  useEffect(() => {
    void (async () => {
      try {
        const r = await api.get<CourseDetail>(`/learning/courses/${slug}`)
        setCourse(r.data)
        setPhase("course")
      } catch (e) {
        setErr(apiErrorMessage(e, "Could not load this course"))
        setPhase("error")
      }
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug])

  async function openLesson(lessonSlug: string) {
    setBusy(true)
    setErr(null)
    try {
      const r = await api.get<LessonDetail>(`/learning/lessons/${lessonSlug}`)
      setLesson(r.data)
      setAnswers({})
      setCheckResult(null)
      setCompleted(false)
      setPhase("lesson")
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not open this lesson"))
    } finally {
      setBusy(false)
    }
  }

  async function submitKnowledgeCheck() {
    if (!lesson || busy) return
    setBusy(true)
    setErr(null)
    try {
      const r = await api.post<KnowledgeCheckResult>(
        `/learning/lessons/${lesson.slug}/knowledge-check`,
        { answers },
      )
      setCheckResult(r.data)
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not grade the knowledge check"))
    } finally {
      setBusy(false)
    }
  }

  async function completeLesson() {
    if (!lesson || busy) return
    setBusy(true)
    setErr(null)
    try {
      await api.post(`/learning/lessons/${lesson.slug}/progress`, {
        last_block_sort_order: lesson.blocks.length,
        completed: true,
      })
      setCompleted(true)
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not record completion"))
    } finally {
      setBusy(false)
    }
  }

  if (phase === "loading")
    return <div className="p-6 text-[var(--muted-foreground)]">Loading course…</div>
  if (phase === "error")
    return (
      <div className="mx-auto max-w-2xl p-6" role="alert">
        <p className="text-error">{err}</p>
        <button
          onClick={() => navigate("/my/learning")}
          className="mt-4 rounded bg-navy px-4 py-2 text-sm font-medium text-white"
        >
          Back to Learning Center
        </button>
      </div>
    )

  // Course view: lesson list.
  if (phase === "course" && course) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <h1 className="text-2xl font-semibold text-navy">{course.title}</h1>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">{course.summary}</p>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">
          {course.lessons.length} lessons
          {course.estimated_minutes != null ? ` · ~${course.estimated_minutes} min` : ""}
        </p>

        <div className="mt-4 space-y-2">
          {course.lessons.map((l, i) => (
            <div
              key={l.id}
              className="flex items-center justify-between rounded-card border border-border bg-card p-4"
            >
              <div>
                <span className="font-medium text-navy">
                  {i + 1}. {l.title}
                </span>
                <p className="mt-1 text-xs text-[var(--muted-foreground)]">
                  ~{l.estimated_minutes} min · difficulty {l.difficulty}/5
                </p>
              </div>
              <button
                disabled={busy}
                onClick={() => openLesson(l.slug)}
                className="ml-4 shrink-0 rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Open
              </button>
            </div>
          ))}
          {course.lessons.length === 0 && (
            <p className="text-sm text-[var(--muted-foreground)]">No lessons yet.</p>
          )}
        </div>

        <button
          onClick={() => navigate("/my/learning")}
          className="mt-6 text-sm text-[var(--muted-foreground)] underline"
        >
          Back to Learning Center
        </button>
      </div>
    )
  }

  // Lesson view: blocks + knowledge check + complete.
  if (phase === "lesson" && lesson) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <button
          onClick={() => setPhase("course")}
          className="text-sm text-[var(--muted-foreground)] underline"
        >
          ← Back to course
        </button>
        <h1 className="mt-2 text-2xl font-semibold text-navy">{lesson.title}</h1>

        {/* Blocks */}
        <div className="mt-4 space-y-3">
          {lesson.blocks.map((b) => (
            <div key={b.sort_order} className="rounded-card border border-border bg-card p-4">
              <BlockView block={b} />
            </div>
          ))}
        </div>

        {/* Knowledge check */}
        {lesson.knowledge_check && lesson.knowledge_check.questions.length > 0 && (
          <div className="mt-4 rounded-card border border-border bg-card p-5">
            <h2 className="text-sm font-semibold text-navy">
              {lesson.knowledge_check.title}
            </h2>
            <p className="mt-1 text-xs text-[var(--muted-foreground)]">
              Answer to check your understanding (pass mark{" "}
              {lesson.knowledge_check.pass_mark}%).
            </p>
            <div className="mt-3 space-y-4">
              {lesson.knowledge_check.questions.map((q, qi) => {
                const qRes = checkResult?.results.find((r) => r.question_id === q.id)
                return (
                  <div key={q.id}>
                    <p className="text-sm font-medium text-foreground">
                      {qi + 1}. {q.stem}
                    </p>
                    <div className="mt-2 space-y-1">
                      {q.options.map((opt) => (
                        <label key={opt} className="flex items-center gap-2 text-sm">
                          <input
                            type="radio"
                            name={q.id}
                            checked={answers[q.id] === opt}
                            onChange={() => setAnswers({ ...answers, [q.id]: opt })}
                          />
                          <span className="text-foreground">{opt}</span>
                        </label>
                      ))}
                    </div>
                    {qRes && (
                      <div
                        className={`mt-2 rounded px-3 py-2 text-xs ${
                          qRes.correct
                            ? "bg-risk-low-container text-risk-low"
                            : "bg-error-container text-on-error-container"
                        }`}
                      >
                        <span className="font-semibold">
                          {qRes.correct ? "Correct" : "Incorrect"}
                        </span>
                        {qRes.explanation ? ` — ${qRes.explanation}` : ""}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                disabled={
                  busy || Object.keys(answers).length < lesson.knowledge_check.questions.length
                }
                onClick={() => void submitKnowledgeCheck()}
                className="rounded border border-navy px-4 py-2 text-sm font-medium text-navy hover:bg-canvas disabled:opacity-50"
              >
                {Object.keys(answers).length < lesson.knowledge_check.questions.length
                  ? `Answer all (${Object.keys(answers).length}/${lesson.knowledge_check.questions.length})`
                  : "Check answers"}
              </button>
              {checkResult && (
                <span
                  className={`rounded px-3 py-1 text-xs font-medium ${
                    checkResult.passed
                      ? "bg-risk-low-container text-risk-low"
                      : "bg-risk-medium-container text-risk-medium"
                  }`}
                >
                  Score: {checkResult.score}% ({checkResult.correct_count}/
                  {checkResult.total_count}) · {checkResult.passed ? "Passed" : "Try again"}
                </span>
              )}
            </div>
          </div>
        )}

        {/* Complete */}
        <div className="mt-6">
          {completed ? (
            <p className="rounded bg-success/15 px-4 py-2 text-sm font-medium text-success">
              Lesson completed — nice work. Your Twin has been updated.
            </p>
          ) : (
            <button
              disabled={busy}
              onClick={completeLesson}
              className="rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              Mark lesson complete
            </button>
          )}
        </div>

        {err && (
          <p className="mt-3 text-sm text-error" role="alert">
            {err}
          </p>
        )}
      </div>
    )
  }

  return null
}

/** Render one lesson block by kind. */
function BlockView({ block }: { block: Block }) {
  const b = block.body || {}
  switch (block.kind) {
    case "TEXT":
      return <p className="whitespace-pre-wrap text-sm text-foreground">{b.text}</p>
    case "CALLOUT":
      return (
        <div className="rounded border-l-4 border-navy bg-canvas p-3 text-sm text-foreground">
          {b.text}
        </div>
      )
    case "INTERACTIVE_EXAMPLE":
      return (
        <div className="rounded border border-border bg-canvas p-3 text-sm text-foreground">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
            Try it
          </p>
          {b.text}
        </div>
      )
    case "VIDEO_LINK":
      return (
        <a
          href={b.url}
          target="_blank"
          rel="noreferrer"
          className="text-sm text-navy underline"
        >
          {b.text || b.url}
        </a>
      )
    case "IMAGE":
      return b.url ? (
        <img src={b.url} alt={b.alt || ""} className="rounded border border-border" />
      ) : (
        <p className="text-sm text-[var(--muted-foreground)]">{b.text}</p>
      )
    default:
      return <p className="text-sm text-foreground">{b.text}</p>
  }
}