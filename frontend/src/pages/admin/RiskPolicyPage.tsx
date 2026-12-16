/**
 * Risk policy page (M15 admin; part of settings versioning).
 *
 * Shows current risk thresholds + tier bands (read-only summary).
 * Threshold edits go through the versioned settings API.
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface Settings {
  version: number;
  risk_thresholds: Record<string, number>;
}

// Spec 1.4: readiness bands replace risk bands in the UI (DB enum unchanged).
// Bands mirror backend/app/risk/constants.py READINESS_TIERS exactly.
const TIER_BANDS = [
  { tier: "Needs focus", range: "0–39", color: "#dc2626" },
  { tier: "Building", range: "40–59", color: "#ea580c" },
  { tier: "Developing", range: "60–74", color: "#d97706" },
  { tier: "Strong", range: "75–89", color: "#65a30d" },
  { tier: "Resilient", range: "90–100", color: "#16a34a" },
];

export default function RiskPolicyPage() {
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
      <h1 className="text-2xl font-semibold text-navy">Resilience Policy</h1>
      <p className="mb-1 text-sm text-[var(--muted-foreground)]">
        Scoring tiers and flag threshold (settings version {settings?.version ?? "…"})
      </p>
      <p className="mb-6 text-xs text-[var(--muted-foreground)]">
        Tier scores are illustrative resilience indicators derived from training and simulated
        activity — not a verified security rating.
      </p>

      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <h2 className="mb-3 text-sm font-semibold">Flag threshold</h2>
        <p className="text-sm text-[var(--muted-foreground)]">
          Employees are flagged when: score below threshold{" "}
          <strong>{settings?.risk_thresholds?.flag_threshold ?? 55}</strong> AND 2+ risky clicks
          within 30 days. Flagged employees trigger manager notifications (BR-06).
        </p>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <h2 className="mb-3 text-sm font-semibold">Readiness tiers</h2>
        <table className="w-full text-sm">
          <tbody>
            {TIER_BANDS.map((band) => (
              <tr key={`${band.tier}-${band.range}`} className="border-b border-[var(--border)] last:border-0">
                <td className="py-2">
                  <span
                    className="inline-block h-3 w-3 rounded-full"
                    style={{ background: band.color }}
                  />{" "}
                  {band.tier}
                </td>
                <td className="py-2 text-right text-[var(--muted-foreground)]">{band.range}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-[var(--muted-foreground)]">
          Scores are computed by the deterministic risk engine (never by AI). The local LLM
          only explains scores after they are calculated.
        </p>
      </div>
    </div>
  );
}
