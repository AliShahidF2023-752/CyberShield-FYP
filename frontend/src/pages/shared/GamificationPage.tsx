/**
 * Gamification & Certificates page (N10 — Parts 5.4, 5.5).
 *
 * Shows the user's points, level, streak, badges, challenges and certificates.
 * Points reward demonstrated learning/improvement (never speed/volume). Badges
 * and certificates are personal. Public certificate verification is at
 * /verify/{code} (a separate, unauthenticated route).
 */

import { useCallback, useEffect, useState } from "react";
import api, { apiErrorMessage } from "../../lib/api";

interface LevelInfo {
  level: number;
  name: string;
  points: number;
  next_threshold: number | null;
}

interface StreakInfo {
  current: number;
  longest: number;
  freezes_available_this_week: number;
}

interface BadgeInfo {
  key: string;
  name: string;
  description: string;
  icon: string | null;
  color: string | null;
  earned: boolean;
}

interface ChallengeInfo {
  key: string;
  name: string;
  description: string;
  reward_points: number;
  progress: number;
  target: number;
  completed: boolean;
}

interface CertificateInfo {
  id: string;
  type: string;
  title: string | null;
  issued_at: string;
  verification_code: string;
  revoked: boolean;
  allow_public_name: boolean;
}

interface Summary {
  points: number;
  level: LevelInfo;
  streak: StreakInfo;
  badges_earned: number;
  badges_total: number;
  challenges: ChallengeInfo[];
}

export default function GamificationPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [badges, setBadges] = useState<BadgeInfo[]>([]);
  const [certificates, setCertificates] = useState<CertificateInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<"progress" | "badges" | "certificates">("progress");

  // Certificate issuance form.
  const [certTitle, setCertTitle] = useState("");
  const [certType, setCertType] = useState("course");
  const [allowPublic, setAllowPublic] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const [issuedCode, setIssuedCode] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    try {
      const [sumResp, badgeResp, certResp] = await Promise.all([
        api.get("/gamification/summary"),
        api.get("/gamification/badges"),
        api.get("/gamification/certificates"),
      ]);
      setSummary(sumResp.data);
      setBadges(badgeResp.data);
      setCertificates(certResp.data);
    } catch (e) {
      setErr(apiErrorMessage(e, "Failed to load gamification data"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const issueCertificate = async () => {
    if (!certTitle.trim()) return;
    setIssuing(true);
    setErr(null);
    try {
      const resp = await api.post("/gamification/certificates", {
        type: certType,
        reference_title: certTitle.trim(),
        allow_public_name: allowPublic,
      });
      setIssuedCode(resp.data.verification_code);
      setCertTitle("");
      await load();
    } catch (e) {
      setErr(apiErrorMessage(e, "Failed to issue certificate"));
    } finally {
      setIssuing(false);
    }
  };

  if (loading) {
    return <div className="p-6 text-sm text-[var(--muted-foreground)]">Loading…</div>;
  }

  const levelPct = summary?.level.next_threshold
    ? Math.min(
        100,
        Math.round((summary.level.points / summary.level.next_threshold) * 100),
      )
    : 100;

  return (
    <div className="mx-auto max-w-4xl p-6">
      <h2 className="mb-1 text-xl font-semibold">My Progress</h2>
      <p className="mb-4 text-sm text-[var(--muted-foreground)]">
        Points reward demonstrated learning and improvement — not speed or volume.
      </p>

      {err && (
        <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {err}
        </div>
      )}

      {/* Tabs */}
      <div className="mb-5 flex gap-2 border-b border-[var(--border)]">
        {(["progress", "badges", "certificates"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium capitalize ${
              tab === t
                ? "border-[var(--accent)] text-[var(--accent)]"
                : "border-transparent text-[var(--muted-foreground)]"
            }`}
          >
            {t === "progress" ? "Progress" : t}
          </button>
        ))}
      </div>

      {tab === "progress" && summary && (
        <div className="space-y-5">
          {/* Level + points */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-2 flex items-center justify-between">
              <div>
                <div className="text-lg font-semibold">
                  Level {summary.level.level} — {summary.level.name}
                </div>
                <div className="text-sm text-[var(--muted-foreground)]">
                  {summary.level.points} lifetime points
                </div>
              </div>
              <span className="material-symbols-outlined text-3xl text-navy">emoji_events</span>
            </div>
            {summary.level.next_threshold !== null && (
              <>
                <div className="h-2 w-full overflow-hidden rounded bg-[var(--border)]">
                  <div
                    className="h-full rounded bg-[var(--accent)]"
                    style={{ width: `${levelPct}%` }}
                  />
                </div>
                <div className="mt-1 text-xs text-[var(--muted-foreground)]">
                  {summary.level.next_threshold - summary.level.points} points to level{" "}
                  {summary.level.level + 1}
                </div>
              </>
            )}
          </div>

          {/* Streak */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="flex items-center gap-4">
              <span className="material-symbols-outlined text-3xl text-amber-600">
                local_fire_department
              </span>
              <div>
                <div className="text-lg font-semibold">
                  {summary.streak.current}-day streak
                </div>
                <div className="text-sm text-[var(--muted-foreground)]">
                  Longest: {summary.streak.longest} days ·{" "}
                  {summary.streak.freezes_available_this_week} freeze(s) available this week
                </div>
              </div>
            </div>
          </div>

          {/* Challenges */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-3 text-sm font-semibold">Challenges</div>
            <div className="space-y-3">
              {summary.challenges.map((c) => (
                <div key={c.key} className="flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-1.5 text-sm font-medium">
                      {c.completed && (
                        <span className="material-symbols-outlined text-[16px] text-green-600">
                          check_circle
                        </span>
                      )}
                      {c.name}
                    </div>
                    <div className="text-xs text-[var(--muted-foreground)]">
                      {c.description} · +{c.reward_points} pts
                    </div>
                  </div>
                  <div className="text-xs text-[var(--muted-foreground)]">
                    {c.progress}/{c.target}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "badges" && (
        <div>
          <div className="mb-3 text-sm text-[var(--muted-foreground)]">
            {summary ? `${summary.badges_earned} of ${summary.badges_total} earned` : ""}
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {badges.map((b) => (
              <div
                key={b.key}
                className={`rounded-lg border p-4 ${
                  b.earned
                    ? "border-[var(--accent)] bg-[var(--card)]"
                    : "border-[var(--border)] opacity-50"
                }`}
              >
                <span
                  className={`material-symbols-outlined mb-1 block text-2xl ${
                    b.earned ? "text-navy" : "text-[var(--muted-foreground)]"
                  }`}
                >
                  {b.earned ? "military_tech" : "lock"}
                </span>
                <div className="text-sm font-semibold">{b.name}</div>
                <div className="text-xs text-[var(--muted-foreground)]">
                  {b.description}
                </div>
                {b.earned && (
                  <div className="mt-1 text-xs font-medium text-green-600">Earned</div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "certificates" && (
        <div className="space-y-5">
          {/* Issue a certificate */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-2 text-sm font-semibold">Request a certificate</div>
            <p className="mb-3 text-xs text-[var(--muted-foreground)]">
              Certificates are verified server-side. Enter the exact title (or slug) of a course
              whose lessons you have completed, a learning path you have finished, or an assessment
              you have passed.
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              <select
                value={certType}
                onChange={(e) => setCertType(e.target.value)}
                className="rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              >
                <option value="course">Course</option>
                <option value="path">Learning path</option>
                <option value="competency">Competency</option>
              </select>
              <input
                value={certTitle}
                onChange={(e) => setCertTitle(e.target.value)}
                placeholder="Certificate title (e.g. Phishing Fundamentals)"
                className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              />
              <button
                onClick={() => void issueCertificate()}
                disabled={issuing || !certTitle.trim()}
                className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {issuing ? "Issuing…" : "Issue"}
              </button>
            </div>
            <label className="mt-2 flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
              <input
                type="checkbox"
                checked={allowPublic}
                onChange={(e) => setAllowPublic(e.target.checked)}
              />
              Allow my name to be shown on the public verification page
            </label>
            {issuedCode && (
              <div className="mt-3 rounded border border-green-300 bg-green-50 p-3 text-sm">
                <div className="font-medium text-green-800">Certificate issued!</div>
                <div className="mt-1 text-xs text-green-700">
                  Verification code: <code className="font-mono">{issuedCode}</code>
                </div>
                <div className="mt-1 text-xs text-green-700">
                  Anyone can verify it at /verify/{issuedCode}
                </div>
              </div>
            )}
          </div>

          {/* Existing certificates */}
          <div className="space-y-3">
            {certificates.length === 0 && (
              <div className="text-sm text-[var(--muted-foreground)]">
                No certificates yet. Complete training to earn one.
              </div>
            )}
            {certificates.map((c) => (
              <div
                key={c.id}
                className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-sm font-semibold">
                      {c.revoked ? "⛔ " : "📜 "}
                      {c.title}
                    </div>
                    <div className="text-xs text-[var(--muted-foreground)]">
                      {c.type} · issued {new Date(c.issued_at).toLocaleDateString()}
                      {c.revoked && " · REVOKED"}
                    </div>
                  </div>
                  <div className="text-right text-xs">
                    <div className="font-mono text-[var(--muted-foreground)]">
                      {c.verification_code.slice(0, 12)}…
                    </div>
                    {!c.revoked && (
                      <a
                        href={`/verify/${c.verification_code}`}
                        className="text-[var(--accent)] hover:underline"
                      >
                        Verify page →
                      </a>
                    )}
                  </div>
                </div>
              </div>
            ))}
            {/* N-8: certificates state exactly what was completed; they never imply
                professional accreditation. Shown on the list too, not only /verify. */}
            {certificates.length > 0 && (
              <p className="mt-3 text-xs text-[var(--muted-foreground)]">
                These certificates record completion of CyberShield training. They are not a
                professional accreditation.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}