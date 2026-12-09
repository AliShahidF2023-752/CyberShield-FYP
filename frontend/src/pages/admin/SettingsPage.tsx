/**
 * Company settings page (M15, UC-10/US-08; admin).
 *
 * Versioned settings: timezone, retention, risk thresholds, approval
 * policy, frequency limits, approved domains, extension policy, flags.
 * AC2: invalid values → 422 shown per-field, nothing stored.
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface Settings {
  id: string;
  version: number;
  timezone: string;
  retention_days: number;
  risk_thresholds: Record<string, number>;
  approval_policy: Record<string, boolean>;
  frequency_limits: Record<string, number>;
  approved_domains: string[];
  extension_policy: Record<string, string | boolean>;
  feature_flags: Record<string, boolean>;
  change_reason: string | null;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [retentionDays, setRetentionDays] = useState(365);
  const [timezone, setTimezone] = useState("Asia/Karachi");
  const [domains, setDomains] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    void load();
  }, []);

  async function load() {
    try {
      const response = await api.get<Settings>("/settings");
      setSettings(response.data);
      setRetentionDays(response.data.retention_days);
      setTimezone(response.data.timezone);
      setDomains((response.data.approved_domains || []).join("\n"));
    } catch {
      // ignore
    }
  }

  async function save() {
    setSaving(true);
    setErrors({});
    setMessage(null);
    try {
      const response = await api.put<Settings>("/settings", {
        retention_days: retentionDays,
        timezone,
        approved_domains: domains.split("\n").map((d) => d.trim()).filter(Boolean),
        change_reason: reason || undefined,
      });
      setSettings(response.data);
      setMessage(`Saved — settings version ${response.data.version}`);
      setReason("");
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: { errors?: Array<{ loc?: string[]; msg?: string }> } } } }).response?.data?.detail;
      if (detail?.errors) {
        const fieldErrors: Record<string, string> = {};
        for (const err of detail.errors) {
          const field = err.loc?.join(".") || "form";
          fieldErrors[field] = err.msg || "Invalid";
        }
        setErrors(fieldErrors); // AC2: field-highlighted, nothing stored
      } else {
        setMessage("Save failed");
      }
    } finally {
      setSaving(false);
    }
  }

  if (!settings) {
    return <div className="p-6 text-sm text-[var(--muted-foreground)]">Loading settings…</div>;
  }

  return (
    <div className="mx-auto max-w-2xl px-6 py-8">
      <h1 className="text-xl font-semibold text-[var(--foreground)]">⚙️ Company Settings</h1>
      <p className="mb-6 text-sm text-[var(--muted-foreground)]">
        Version {settings.version} — every change creates a new audited version
      </p>

      <div className="space-y-4 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <div>
          <label className="mb-1 block text-sm font-medium">Timezone</label>
          <input
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          />
          {errors.timezone && <p className="mt-1 text-xs text-red-600">{errors.timezone}</p>}
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium">
            Data retention (days) — {retentionDays}
          </label>
          <input
            type="number"
            min={30}
            max={2555}
            value={retentionDays}
            onChange={(e) => setRetentionDays(Number(e.target.value))}
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          />
          {errors.retention_days && (
            <p className="mt-1 text-xs text-red-600">{errors.retention_days}</p>
          )}
          <p className="mt-1 text-xs text-[var(--muted-foreground)]">
            30–2555 days. Audit logs are kept 7 years regardless.
          </p>
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium">
            Approved simulation domains (one per line)
          </label>
          <textarea
            value={domains}
            onChange={(e) => setDomains(e.target.value)}
            rows={3}
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          />
          {errors.approved_domains && (
            <p className="mt-1 text-xs text-red-600">{errors.approved_domains}</p>
          )}
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium">Change reason (optional)</label>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why is this change being made?"
            className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
          />
        </div>

        <button
          onClick={() => void save()}
          disabled={saving}
          className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-foreground)] disabled:opacity-50"
        >
          {saving ? "Saving…" : "Save (new version)"}
        </button>

        {message && <p className="text-sm text-green-600">{message}</p>}
      </div>

      {/* Read-only policy summaries */}
      <div className="mt-6 grid grid-cols-2 gap-4 text-sm">
        <div className="rounded-lg border border-[var(--border)] p-4">
          <h3 className="mb-2 font-medium">Risk thresholds</h3>
          <pre className="text-xs text-[var(--muted-foreground)]">
            {JSON.stringify(settings.risk_thresholds, null, 2)}
          </pre>
        </div>
        <div className="rounded-lg border border-[var(--border)] p-4">
          <h3 className="mb-2 font-medium">Feature flags</h3>
          <pre className="text-xs text-[var(--muted-foreground)]">
            {JSON.stringify(settings.feature_flags, null, 2)}
          </pre>
        </div>
      </div>
    </div>
  );
}
