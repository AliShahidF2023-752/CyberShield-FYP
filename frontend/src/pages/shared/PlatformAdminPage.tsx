/**
 * Platform Administration Portal (N12 — Part 6.7).
 *
 * Super-admin only. Subscription plans (stub, no payments), AI configuration
 * (provider/endpoints/models/connection test/feature flags), security settings,
 * content review workflow, and platform analytics (aggregates only — no personal
 * data). Org management lives on the existing Platform Console page.
 */

import { useCallback, useEffect, useState } from "react";
import api from "../../lib/api";

interface Plan {
  id: string;
  tier: string;
  name: string;
  price_per_seat: number;
  max_members: number | null;
  features: Record<string, boolean>;
}

interface AIConfig {
  provider: string;
  base_url: string;
  chat_model: string;
  embed_model: string;
  feature_flags: Record<string, boolean>;
  last_connection_ok: boolean | null;
  last_connection_at: string | null;
  last_connection_error: string | null;
}

interface SecuritySettings {
  allow_individual_registration: boolean;
  require_email_verification: boolean;
  mfa_required_for_admins: boolean;
  rate_limit_per_minute: number;
  external_lookups_default: boolean;
}

interface ReviewItem {
  id: string;
  item_type: string;
  content_id: string;
  title: string;
  status: string;
  submitted_by: string | null;
  reviewed_by: string | null;
  review_note: string | null;
}

interface Analytics {
  organisations: number;
  active_users: number;
  courses: number;
  scenarios: number;
  certificates_issued: number;
  incident_reports: number;
  note: string;
}

type Tab = "analytics" | "plans" | "ai" | "security" | "review";

const STATUS_COLORS: Record<string, string> = {
  pending: "bg-amber-100 text-amber-800",
  approved: "bg-green-100 text-green-800",
  changes_requested: "bg-orange-100 text-orange-800",
  rejected: "bg-red-100 text-red-800",
};

export default function PlatformAdminPage() {
  const [tab, setTab] = useState<Tab>("analytics");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [aiConfig, setAIConfig] = useState<AIConfig | null>(null);
  const [security, setSecurity] = useState<SecuritySettings | null>(null);
  const [reviewQueue, setReviewQueue] = useState<ReviewItem[]>([]);

  // AI config edit form.
  const [aiProvider, setAiProvider] = useState("ollama");
  const [aiBaseUrl, setAiBaseUrl] = useState("");
  const [aiChatModel, setAiChatModel] = useState("");
  const [aiSaving, setAiSaving] = useState(false);

  // Review submit form.
  const [reviewType, setReviewType] = useState("course");
  const [reviewTitle, setReviewTitle] = useState("");
  const [reviewId, setReviewId] = useState("");

  const load = useCallback(async () => {
    setErr(null);
    try {
      const [anResp, plResp, aiResp, seResp, rvResp] = await Promise.all([
        api.get("/platform-admin/analytics"),
        api.get("/platform-admin/plans"),
        api.get("/platform-admin/ai-config"),
        api.get("/platform-admin/security-settings"),
        api.get("/platform-admin/review-queue"),
      ]);
      setAnalytics(anResp.data);
      setPlans(plResp.data);
      setAIConfig(aiResp.data);
      setAiProvider(aiResp.data.provider);
      setAiBaseUrl(aiResp.data.base_url);
      setAiChatModel(aiResp.data.chat_model);
      setSecurity(seResp.data);
      setReviewQueue(rvResp.data);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load platform admin data");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const saveAIConfig = async () => {
    setAiSaving(true);
    setErr(null);
    try {
      const resp = await api.put("/platform-admin/ai-config", {
        provider: aiProvider,
        base_url: aiBaseUrl,
        chat_model: aiChatModel,
      });
      setAIConfig(resp.data);
      setMsg("AI configuration saved");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save AI config");
    } finally {
      setAiSaving(false);
    }
  };

  const testAIConnection = async () => {
    setErr(null);
    try {
      const resp = await api.post("/platform-admin/ai-config/test");
      setMsg(
        resp.data.ok
          ? "AI provider connection: OK"
          : `AI provider connection failed: ${resp.data.error ?? "unknown"}`,
      );
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Connection test failed");
    }
  };

  const submitReview = async () => {
    if (!reviewTitle.trim()) return;
    setErr(null);
    try {
      await api.post("/platform-admin/review-queue", {
        item_type: reviewType,
        content_id: reviewId || crypto.randomUUID(),
        title: reviewTitle.trim(),
      });
      setReviewTitle("");
      setReviewId("");
      setMsg("Submitted for review");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to submit for review");
    }
  };

  const decideReview = async (id: string, status: string) => {
    setErr(null);
    try {
      await api.post(`/platform-admin/review-queue/${id}/review`, { status });
      setMsg(`Review item ${status.replace("_", " ")}`);
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to review item");
    }
  };

  const toggleSecurity = async (field: string, value: boolean) => {
    setErr(null);
    try {
      const resp = await api.put("/platform-admin/security-settings", { [field]: value });
      setSecurity(resp.data);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update security settings");
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-6">
      <h2 className="mb-1 text-xl font-semibold">Platform Administration</h2>
      <p className="mb-4 text-sm text-[var(--muted-foreground)]">
        Super-admin portal. Aggregates only — no personal data is exposed here.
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

      {/* Tabs */}
      <div className="mb-5 flex flex-wrap gap-2 border-b border-[var(--border)]">
        {(["analytics", "plans", "ai", "security", "review"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium capitalize ${
              tab === t
                ? "border-[var(--accent)] text-[var(--accent)]"
                : "border-transparent text-[var(--muted-foreground)]"
            }`}
          >
            {t === "ai" ? "AI config" : t === "review" ? "Review queue" : t}
          </button>
        ))}
      </div>

      {tab === "analytics" && analytics && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <StatCard label="Organisations" value={analytics.organisations} />
            <StatCard label="Active users" value={analytics.active_users} />
            <StatCard label="Courses" value={analytics.courses} />
            <StatCard label="Scenarios" value={analytics.scenarios} />
            <StatCard label="Certificates issued" value={analytics.certificates_issued} />
            <StatCard label="Incident reports" value={analytics.incident_reports} />
          </div>
          <div className="rounded bg-slate-50 p-3 text-xs text-slate-600">{analytics.note}</div>
        </div>
      )}

      {tab === "plans" && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {plans.map((p) => (
            <div key={p.id} className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
              <div className="mb-1 text-lg font-semibold">{p.name}</div>
              <div className="mb-2 text-sm text-[var(--muted-foreground)]">
                ${p.price_per_seat}/seat ·{" "}
                {p.max_members === null ? "Unlimited" : `up to ${p.max_members}`} members
              </div>
              <div className="flex flex-wrap gap-1">
                {Object.entries(p.features)
                  .filter(([, v]) => v)
                  .map(([k]) => (
                    <span key={k} className="rounded bg-blue-50 px-2 py-0.5 text-xs text-blue-700">
                      {k}
                    </span>
                  ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "ai" && aiConfig && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
          <div className="mb-3 text-sm font-semibold">AI configuration (local-only)</div>
          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs text-[var(--muted-foreground)]">Provider</label>
              <select
                value={aiProvider}
                onChange={(e) => setAiProvider(e.target.value)}
                className="rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              >
                <option value="ollama">Ollama (native)</option>
                <option value="openai_compatible">OpenAI-compatible</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-[var(--muted-foreground)]">Base URL</label>
              <input
                value={aiBaseUrl}
                onChange={(e) => setAiBaseUrl(e.target.value)}
                className="w-full rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[var(--muted-foreground)]">Chat model</label>
              <input
                value={aiChatModel}
                onChange={(e) => setAiChatModel(e.target.value)}
                className="w-full rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => void saveAIConfig()}
                disabled={aiSaving}
                className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {aiSaving ? "Saving…" : "Save"}
              </button>
              <button
                onClick={() => void testAIConnection()}
                className="rounded border border-[var(--border)] px-4 py-2 text-sm font-medium"
              >
                Test connection
              </button>
            </div>
            {aiConfig.last_connection_at && (
              <div className="text-xs text-[var(--muted-foreground)]">
                Last test: {aiConfig.last_connection_ok ? "OK" : "failed"} at{" "}
                {new Date(aiConfig.last_connection_at).toLocaleString()}
                {aiConfig.last_connection_error ? ` — ${aiConfig.last_connection_error}` : ""}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "security" && security && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
          <div className="mb-3 text-sm font-semibold">Security settings</div>
          <div className="space-y-3">
            <Toggle
              label="Allow individual registration"
              checked={security.allow_individual_registration}
              onChange={(v) => void toggleSecurity("allow_individual_registration", v)}
            />
            <Toggle
              label="Require email verification"
              checked={security.require_email_verification}
              onChange={(v) => void toggleSecurity("require_email_verification", v)}
            />
            <Toggle
              label="MFA required for admins"
              checked={security.mfa_required_for_admins}
              onChange={(v) => void toggleSecurity("mfa_required_for_admins", v)}
            />
            <Toggle
              label="External lookups (default)"
              checked={security.external_lookups_default}
              onChange={(v) => void toggleSecurity("external_lookups_default", v)}
            />
            <div className="text-xs text-[var(--muted-foreground)]">
              Rate limit: {security.rate_limit_per_minute}/min
            </div>
          </div>
        </div>
      )}

      {tab === "review" && (
        <div className="space-y-4">
          {/* Submit form */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-5">
            <div className="mb-2 text-sm font-semibold">Submit content for review</div>
            <div className="flex flex-col gap-2 sm:flex-row">
              <select
                value={reviewType}
                onChange={(e) => setReviewType(e.target.value)}
                className="rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              >
                <option value="course">Course</option>
                <option value="lesson">Lesson</option>
                <option value="path">Path</option>
                <option value="question">Question</option>
                <option value="scenario">Scenario</option>
                <option value="playbook">Playbook</option>
              </select>
              <input
                value={reviewTitle}
                onChange={(e) => setReviewTitle(e.target.value)}
                placeholder="Content title"
                className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              />
              <button
                onClick={() => void submitReview()}
                disabled={!reviewTitle.trim()}
                className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Submit
              </button>
            </div>
          </div>

          {/* Queue */}
          <div className="space-y-2">
            {reviewQueue.length === 0 && (
              <div className="text-sm text-[var(--muted-foreground)]">Review queue is empty.</div>
            )}
            {reviewQueue.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--card)] p-4"
              >
                <div>
                  <div className="text-sm font-medium">{item.title}</div>
                  <div className="text-xs text-[var(--muted-foreground)]">
                    {item.item_type} · {item.submitted_by ?? "unknown"}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded px-2 py-1 text-xs ${STATUS_COLORS[item.status] ?? "bg-slate-100"}`}
                  >
                    {item.status.replace(/_/g, " ")}
                  </span>
                  {item.status === "pending" && (
                    <>
                      <button
                        onClick={() => void decideReview(item.id, "approved")}
                        className="rounded bg-green-600 px-3 py-1 text-xs text-white"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => void decideReview(item.id, "changes_requested")}
                        className="rounded border border-[var(--border)] px-3 py-1 text-xs"
                      >
                        Changes
                      </button>
                      <button
                        onClick={() => void decideReview(item.id, "rejected")}
                        className="rounded bg-red-600 px-3 py-1 text-xs text-white"
                      >
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
      <div className="text-xs text-[var(--muted-foreground)]">{label}</div>
      <div className="text-2xl font-bold">{value}</div>
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between">
      <span className="text-sm">{label}</span>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
}