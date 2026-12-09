/**
 * Campaign policy page (M15 admin).
 *
 * Frequency limits + approval policy summary (read-only; edits via
 * versioned settings API).
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface Settings {
  version: number;
  frequency_limits: Record<string, number>;
  approval_policy: Record<string, boolean>;
}

export default function CampaignPolicyPage() {
  const [settings, setSettings] = useState<Settings | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const response = await api.get<Settings>("/settings");
        setSettings(response.data);
      } catch {
        // ignore
      }
    })();
  }, []);

  return (
    <div className="mx-auto max-w-2xl px-6 py-8">
      <h1 className="text-xl font-semibold text-[var(--foreground)]">📋 Campaign Policy</h1>
      <p className="mb-6 text-sm text-[var(--muted-foreground)]">
        Frequency limits and approval requirements (settings version {settings?.version ?? "…"})
      </p>

      <div className="space-y-4">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h2 className="mb-2 text-sm font-semibold">Frequency limits</h2>
          <ul className="text-sm text-[var(--muted-foreground)]">
            <li>
              Max campaigns per week:{" "}
              <strong>{settings?.frequency_limits?.max_campaigns_per_week ?? 2}</strong>
            </li>
          </ul>
        </div>

        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <h2 className="mb-2 text-sm font-semibold">Approval policy</h2>
          <ul className="text-sm text-[var(--muted-foreground)]">
            <li>
              Dual approval required:{" "}
              <strong>
                {settings?.approval_policy?.require_dual_approval ? "Yes" : "No"}
              </strong>
            </li>
          </ul>
          <p className="mt-2 text-xs">
            Every launch requires the authorisation checkbox (audited with actor, time,
            version). Simulated emails go only to consenting employees on the closed roster.
          </p>
        </div>
      </div>
    </div>
  );
}
