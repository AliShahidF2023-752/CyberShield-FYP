/**
 * Employee portal — My Awareness (P2-1, UC-34; W-25; US-25).
 *
 * Own data only: score + tier + plain-language reasons, history chart,
 * assigned training with progress, report-phishing shortcut, consent
 * notice on first login (W-04 pattern).
 */

import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";
import { getStoredUser } from "../../lib/auth";
import ConsentNoticeModal from "../../components/ConsentNoticeModal";

interface ScoreReason {
  dimension: string;
  effect: string;
  detail: string;
}

interface MySummary {
  name: string;
  email: string;
  department: string | null;
  score: number;
  tier: string;
  confidence: string;
  flagged: boolean;
  flag_reason: string | null;
  campaigns_participated: number;
  risky_clicks: number;
  credential_submissions: number;
  threats_reported: number;
  safe_decisions: number;
  training_completed: number;
  quiz_average: number | null;
  last_calculated_at: string | null;
  reasons: ScoreReason[];
}

interface HistoryPoint {
  recorded_at: string;
  overall_score: number;
  tier: string;
  reason: string | null;
}

interface TrainingItem {
  assignment_id: string;
  module_title: string;
  topic: string;
  status: string;
  priority: number;
  assigned_at: string | null;
  due_at: string | null;
  attempt_count: number;
  best_score: number | null;
  trigger_reason: string | null;
}

interface ConsentInfo {
  consent_status: string;
  consent_recorded_at: string | null;
  policy_version: string | null;
  show_notice: boolean;
}

// New-direction (W-41) Twin profile + adaptive recommendation shapes.
interface TwinProfile {
  overall_index: number | null;
  assessed_dimensions: number;
  total_dimensions: number;
  dimensions?: { dimension: string; score: number | null }[];
}
interface Recommendation {
  dimension?: string;
  title?: string;
  reason?: string;
  action?: string;
  href?: string;
  kind?: string;
}

/** Readiness level per spec 1.4 (never "Critical/High Risk/At Risk"). */
function readinessLabel(score: number | null): string {
  if (score === null || score === undefined) return "Not assessed";
  if (score < 40) return "Needs focus";
  if (score < 60) return "Building";
  if (score < 75) return "Developing";
  if (score < 90) return "Strong";
  return "Resilient";
}

const TIER_COLORS: Record<string, string> = {
  critical: "#dc2626",
  high_risk: "#ea580c",
  at_risk: "#d97706",
  developing: "#65a30d",
  aware: "#16a34a",
};

// Spec 1.4 presentation layer: map the legacy DB tier enum to readiness
// language. The DB enum values are unchanged; only the user-facing label differs.
const TIER_READINESS: Record<string, string> = {
  critical: "Needs focus",
  high_risk: "Needs focus",
  at_risk: "Building",
  developing: "Developing",
  aware: "Strong",
};

const STATUS_LABELS: Record<string, string> = {
  assigned: "Assigned",
  in_progress: "In progress",
  completed: "Completed",
  overdue: "Overdue",
};

export default function MyDashboardPage() {
  const [summary, setSummary] = useState<MySummary | null>(null);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [training, setTraining] = useState<TrainingItem[]>([]);
  const [consent, setConsent] = useState<ConsentInfo | null>(null);
  // New-direction (W-41) Twin + recommendations.
  const [twin, setTwin] = useState<TwinProfile | null>(null);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [reportText, setReportText] = useState("");
  const [reportMsg, setReportMsg] = useState<string | null>(null);
  const [extToken, setExtToken] = useState<string | null>(null);
  const [extTokenMsg, setExtTokenMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pwCurrent, setPwCurrent] = useState("");
  const [pwNew, setPwNew] = useState("");
  const [pwConfirm, setPwConfirm] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  const storedUser = getStoredUser();
  const isEmployee = storedUser?.role === "employee";

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tw, rec] = await Promise.all([
        api
          .get<TwinProfile>("/twin")
          .catch(() => ({ data: null as unknown as TwinProfile })),
        api
          .get<Recommendation[]>("/twin/recommendations")
          .catch(() => ({ data: [] as Recommendation[] })),
      ]);
      setTwin(tw.data);
      setRecommendations(rec.data ?? []);

      if (isEmployee) {
        const [s, h, t, c] = await Promise.all([
          api.get<MySummary>("/me/summary"),
          api.get<HistoryPoint[]>("/me/history", { params: { limit: 30 } }),
          api.get<TrainingItem[]>("/me/training"),
          api.get<ConsentInfo>("/me/consent"),
        ]);
        setSummary(s.data);
        setHistory(h.data);
        setTraining(t.data);
        setConsent(c.data);
      } else {
        setSummary(null);
        setHistory([]);
        setTraining([]);
        setConsent(null);
      }
    } catch {
      setError("Could not load your dashboard. Please try again.");
    } finally {
      setLoading(false);
    }
  }, [isEmployee]);

  useEffect(() => {
    void load();
  }, [load]);

  async function submitReport() {
    if (reportText.trim().length < 5) return;
    setReportMsg(null);
    try {
      const r = await api.post<{ recorded: boolean; message: string }>(
        "/me/report",
        { description: reportText.trim() }
      );
      setReportMsg(r.data.message);
      setReportText("");
      void load(); // refresh score reasons
    } catch {
      setReportMsg("Could not record the report. Please try again.");
    }
  }

  async function issueExtensionToken() {
    setExtTokenMsg(null);
    try {
      const r = await api.post<{ token: string; message: string }>("/browser/enrollment-token");
      setExtToken(r.data.token);
      setExtTokenMsg(r.data.message);
    } catch {
      setExtTokenMsg("Could not issue a token. Please try again.");
    }
  }

  async function changePassword() {
    setPwMsg(null);
    if (pwNew !== pwConfirm) {
      setPwMsg("New passwords do not match.");
      return;
    }
    if (pwNew.length < 8) {
      setPwMsg("New password must be at least 8 characters.");
      return;
    }
    setPwBusy(true);
    try {
      await api.post("/me/password", {
        current_password: pwCurrent,
        new_password: pwNew,
      });
      setPwMsg("Password changed successfully.");
      setPwCurrent("");
      setPwNew("");
      setPwConfirm("");
    } catch {
      setPwMsg("Could not change password. Check your current password.");
    } finally {
      setPwBusy(false);
    }
  }

  if (loading) {
    return <div className="p-6 text-slate-500">Loading your dashboard…</div>;
  }
  if (error || (isEmployee && !summary)) {
    return <div className="p-6 text-red-600">{error ?? "No data"}</div>;
  }

  const tierColor = summary ? (TIER_COLORS[summary.tier] ?? "#64748b") : "#64748b";
  const chartPoints = [...history].reverse();
  const maxScore = 100;
  const displayName = summary?.name ?? storedUser?.name ?? "Member";

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      {/* First-login consent notice (W-04) — full modal with accept/decline */}
      {consent?.show_notice && (
        <ConsentNoticeModal
          onResolved={() =>
            setConsent((c) => (c ? { ...c, show_notice: false, consent_status: "granted" } : c))
          }
        />
      )}

      {/* ── New-direction (W-41): primary action + continue-journey + Twin ── */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-800">My Cyber Resilience</h1>
            <p className="mt-1 text-sm text-slate-500">
              {displayName}
              {summary?.department ? ` · ${summary.department}` : ""}
            </p>
          </div>
          <Link
            to="/my/journey"
            className="rounded-lg bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
          >
            Check something suspicious
          </Link>
        </div>

        {twin && (
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 p-4">
              <div className="text-3xl font-bold text-navy">
                {twin.overall_index ?? "—"}
              </div>
              <div className="mt-1 text-sm font-medium text-slate-600">
                {readinessLabel(twin.overall_index)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {twin.assessed_dimensions} of {twin.total_dimensions} dimensions assessed
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-4 sm:col-span-2">
              <Link
                to="/my/twin"
                className="text-sm font-medium text-navy underline"
              >
                View your Cybersecurity Twin →
              </Link>
              <p className="mt-2 text-xs text-slate-400">
                Illustrative readiness index based on your training and practice. It is not a
                verified security rating.
              </p>
            </div>
          </div>
        )}

        {recommendations.length > 0 && (
          <div className="mt-4">
            <div className="mb-2 text-sm font-semibold text-slate-700">
              Recommended next actions
            </div>
            <ul className="space-y-2">
              {recommendations.slice(0, 3).map((r, i) => (
                <li
                  key={i}
                  className="rounded-lg border border-slate-200 p-3 text-sm"
                >
                  {r.href ? (
                    <Link
                      to={r.href}
                      className="font-medium text-navy underline hover:text-navy-dark"
                    >
                      {r.title ?? r.dimension ?? "Recommended action"}
                    </Link>
                  ) : (
                    <span className="font-medium text-slate-800">
                      {r.title ?? r.dimension ?? "Recommended action"}
                    </span>
                  )}
                  {r.reason && (
                    <span className="mt-1 block text-xs text-slate-500">
                      Why: {r.reason}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {summary && (
        <>
          {/* Score card */}
          <div className="bg-white rounded-xl border border-slate-200 p-6">
            <div className="flex items-start justify-between flex-wrap gap-4">
              <div>
                <h1 className="text-xl font-bold text-slate-800">My Awareness</h1>
                <p className="text-sm text-slate-500 mt-1">
                  {summary.name}
                  {summary.department ? ` · ${summary.department}` : ""}
                </p>
              </div>
              <div className="text-center">
                <div
                  className="text-5xl font-bold"
                  style={{ color: tierColor }}
                  aria-label={`Awareness score ${summary.score} out of 100`}
                >
                  {summary.score}
                </div>
                <div
                  className="text-sm font-medium mt-1"
                  style={{ color: tierColor }}
                >
                  {TIER_READINESS[summary.tier] ?? readinessLabel(summary.score)}
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  confidence: {summary.confidence}
                </div>
              </div>
            </div>

            {summary.flagged && (
              <div className="mt-4 flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded text-sm text-red-700">
                <span className="material-symbols-outlined text-[18px] shrink-0">warning</span>
                <span>Flagged for extra training{summary.flag_reason ? `: ${summary.flag_reason}` : ""}</span>
              </div>
            )}

            {/* Score reasons — plain language (US-25) */}
            <div className="mt-5">
              <h2 className="text-sm font-semibold text-slate-700 mb-2">
                Why this score?
              </h2>
              <ul className="space-y-1.5">
                {summary.reasons.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm">
                    <span
                      className={
                        r.effect === "positive"
                          ? "text-green-600"
                          : r.effect === "negative"
                            ? "text-red-500"
                            : "text-slate-400"
                      }
                    >
                      {r.effect === "positive" ? "▲" : r.effect === "negative" ? "▼" : "•"}
                    </span>
                    <span className="text-slate-600">{r.detail}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Counters */}
            <div className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
              {[
                ["Campaigns", summary.campaigns_participated],
                ["Risky clicks", summary.risky_clicks],
                ["Threats reported", summary.threats_reported],
                ["Training done", summary.training_completed],
              ].map(([label, value]) => (
                <div key={String(label)} className="bg-slate-50 rounded-lg p-3">
                  <div className="text-lg font-semibold text-slate-800">{value}</div>
                  <div className="text-xs text-slate-500">{label}</div>
                </div>
              ))}
            </div>
          </div>

          {/* History chart (simple SVG — no chart lib needed) */}
          {chartPoints.length > 1 && (
            <div className="bg-white rounded-xl border border-slate-200 p-6">
              <h2 className="text-sm font-semibold text-slate-700 mb-3">Score history</h2>
              <svg
                viewBox={`0 0 ${chartPoints.length * 30} 120`}
                className="w-full h-32"
                role="img"
                aria-label="Awareness score history chart"
              >
                {chartPoints.map((p, i) => {
                  const x = i * 30 + 15;
                  const y = 110 - (p.overall_score / maxScore) * 100;
                  const color = TIER_COLORS[p.tier] ?? "#64748b";
                  return (
                    <g key={i}>
                      <line x1={x} y1={110} x2={x} y2={y} stroke={color} strokeWidth={3} />
                      <circle cx={x} cy={y} r={4} fill={color} />
                      <text x={x} y={y - 8} textAnchor="middle" fontSize={9} fill="#64748b">
                        {p.overall_score}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          )}

          {/* Assigned training */}
          <div className="bg-white rounded-xl border border-slate-200 p-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-3">My training</h2>
            {training.length === 0 ? (
              <p className="text-sm text-slate-500">
                No training assigned right now — nice work keeping your score up!
              </p>
            ) : (
              <ul className="space-y-3">
                {training.map((t) => (
                  <li
                    key={t.assignment_id}
                    className="flex items-center justify-between p-3 bg-slate-50 rounded-lg"
                  >
                    <div>
                      <div className="text-sm font-medium text-slate-800">{t.module_title}</div>
                      <div className="text-xs text-slate-500 mt-0.5">
                        {t.trigger_reason ? `Why: ${t.trigger_reason} · ` : ""}
                        {t.due_at
                          ? `Due ${new Date(t.due_at).toLocaleDateString()}`
                          : "No due date"}
                        {t.best_score !== null ? ` · best ${t.best_score}%` : ""}
                      </div>
                    </div>
                    <span
                      className={`text-xs font-medium px-2 py-1 rounded ${
                        t.status === "completed"
                          ? "bg-green-100 text-green-700"
                          : t.status === "overdue"
                            ? "bg-red-100 text-red-700"
                            : "bg-amber-100 text-amber-700"
                      }`}
                    >
                      {STATUS_LABELS[t.status] ?? t.status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Report phishing shortcut */}
          <div className="bg-white rounded-xl border border-slate-200 p-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-2">
              Report a phishing attempt
            </h2>
            <p className="text-xs text-slate-500 mb-3">
              Got a suspicious email? Describe it below — reporting builds your awareness
              score and helps your organisation.
            </p>
            <textarea
              value={reportText}
              onChange={(e) => setReportText(e.target.value)}
              rows={3}
              maxLength={2000}
              placeholder="e.g. Email claiming my account will be deleted unless I click a link…"
              className="w-full p-3 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              aria-label="Phishing report description"
            />
            <div className="mt-2 flex items-center gap-3">
              <button
                onClick={() => void submitReport()}
                disabled={reportText.trim().length < 5}
                className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Submit report
              </button>
              {reportMsg && <span className="text-sm text-green-600">{reportMsg}</span>}
            </div>
          </div>

          {/* Browser extension protection */}
          <div className="bg-white rounded-xl border border-slate-200 p-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-2">
              Browser protection extension
            </h2>
            <p className="text-xs text-slate-500 mb-3">
              Install the CyberShield browser extension to get real-time warnings on risky
              sites. Generate a one-time enrolment token below, then paste it into the
              extension popup. Only a hash of the token is stored — never the token itself.
            </p>
            <div className="flex items-center gap-3">
              <button
                onClick={() => void issueExtensionToken()}
                className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700"
              >
                Get protection token
              </button>
              {extTokenMsg && !extToken && (
                <span className="text-sm text-red-600">{extTokenMsg}</span>
              )}
            </div>
            {extToken && (
              <div className="mt-3">
                <div className="flex items-center gap-2">
                  <code className="flex-1 p-2 bg-slate-50 border border-slate-200 rounded text-sm font-mono break-all">
                    {extToken}
                  </code>
                  <button
                    onClick={() => void navigator.clipboard.writeText(extToken)}
                    className="px-3 py-2 text-sm font-medium text-blue-600 border border-blue-200 rounded-lg hover:bg-blue-50"
                  >
                    Copy
                  </button>
                </div>
                <p className="text-xs text-slate-500 mt-2">{extTokenMsg}</p>
              </div>
            )}
          </div>
        </>
      )}

      {/* URL scanner access */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-sm font-semibold text-slate-700 mb-2">Check a link</h2>
        <p className="text-xs text-slate-500">
          Not sure about a link? Use the{" "}
          <Link to="/my/scanner" className="text-navy font-medium hover:underline">
            URL scanner
          </Link>{" "}
          to check it before clicking.
        </p>
      </div>

      {/* Account security — change password */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-sm font-semibold text-slate-700 mb-2">Change password</h2>
        <p className="text-xs text-slate-500 mb-4">
          Use a unique password of at least 8 characters. You will stay signed in on
          other devices.
        </p>
        <div className="space-y-3 max-w-md">
          <input
            type="password"
            value={pwCurrent}
            onChange={(e) => setPwCurrent(e.target.value)}
            placeholder="Current password"
            autoComplete="current-password"
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm"
          />
          <input
            type="password"
            value={pwNew}
            onChange={(e) => setPwNew(e.target.value)}
            placeholder="New password"
            autoComplete="new-password"
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm"
          />
          <input
            type="password"
            value={pwConfirm}
            onChange={(e) => setPwConfirm(e.target.value)}
            placeholder="Confirm new password"
            autoComplete="new-password"
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm"
          />
          <div className="flex items-center gap-3">
            <button
              onClick={() => void changePassword()}
              disabled={pwBusy || !pwCurrent || !pwNew || !pwConfirm}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {pwBusy ? "Changing…" : "Change password"}
            </button>
            {pwMsg && (
              <span className={`text-sm ${pwMsg.includes("success") ? "text-green-600" : "text-red-600"}`}>
                {pwMsg}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}