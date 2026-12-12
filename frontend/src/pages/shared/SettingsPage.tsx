/**
 * SettingsPage (W-60 personal settings) — N15/N16.
 *
 * Profile, MFA setup (TOTP — the secret is shown once for QR enrollment and
 * recovery codes are stored by the user), privacy links ("What my organisation
 * can see"), context switch, and a personal data export (Twin evidence +
 * assessment results as JSON). N-9: MFA available to every account.
 *
 * Route: /my/settings
 */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { getStoredUser } from "../../lib/auth";

interface MfaSetup {
  secret: string;
  provisioning_uri: string;
  recovery_codes: string[];
}

export default function SettingsPage() {
  const user = getStoredUser();

  const [mfa, setMfa] = useState<MfaSetup | null>(null);
  const [mfaBusy, setMfaBusy] = useState(false);
  const [mfaMsg, setMfaMsg] = useState<string | null>(null);
  const [exportBusy, setExportBusy] = useState(false);
  const [exportErr, setExportErr] = useState<string | null>(null);

  useEffect(() => {
    // Nothing to auto-load; MFA setup is on-demand.
  }, []);

  async function setupMfa() {
    setMfaBusy(true);
    setMfaMsg(null);
    try {
      const r = await api.get<MfaSetup>("/identity/mfa/setup");
      setMfa(r.data);
    } catch (e) {
      setMfaMsg(e instanceof Error ? e.message : "Could not start MFA setup");
    } finally {
      setMfaBusy(false);
    }
  }

  async function exportData() {
    setExportBusy(true);
    setExportErr(null);
    try {
      const [evidence, results] = await Promise.all([
        api.get<unknown[]>("/twin/evidence").catch(() => ({ data: [] })),
        api.get<unknown[]>("/assessments/me/results").catch(() => ({ data: [] })),
      ]);
      const payload = {
        exported_at: new Date().toISOString(),
        account: user,
        twin_evidence: evidence.data,
        assessment_results: results.data,
        note: "Personal data export. Your organisation never sees this data unless you share a specific item.",
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "cybershield-personal-data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setExportErr(e instanceof Error ? e.message : "Could not export your data");
    } finally {
      setExportBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl p-6">
      <h1 className="text-2xl font-semibold text-navy">Settings</h1>

      {/* Profile */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <h2 className="text-sm font-semibold text-navy">Profile</h2>
        <p className="mt-2 text-sm text-foreground">
          <span className="font-medium">{user?.name ?? "—"}</span>
          <span className="ml-2 text-[var(--muted-foreground)]">({user?.role})</span>
        </p>
        {user?.email && (
          <p className="mt-1 text-sm text-[var(--muted-foreground)]">{user.email}</p>
        )}
      </div>

      {/* MFA (N-9) */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <h2 className="text-sm font-semibold text-navy">Two-factor authentication (TOTP)</h2>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">
          Add an authenticator app for an extra login step. Available to every account.
        </p>
        {!mfa ? (
          <button
            disabled={mfaBusy}
            onClick={() => void setupMfa()}
            className="mt-3 rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {mfaBusy ? "Starting…" : "Set up MFA"}
          </button>
        ) : (
          <div className="mt-3 space-y-3 text-sm">
            <p className="text-[var(--muted-foreground)]">
              Add this secret to your authenticator app (shown once):
            </p>
            <p className="rounded bg-canvas p-2 font-mono text-xs">{mfa.secret}</p>
            <p className="break-all text-xs text-[var(--muted-foreground)]">
              {mfa.provisioning_uri}
            </p>
            <div>
              <p className="font-medium text-navy">Recovery codes (store them safely):</p>
              <ul className="mt-1 grid grid-cols-2 gap-1 font-mono text-xs">
                {mfa.recovery_codes.map((c) => (
                  <li key={c} className="rounded bg-canvas px-2 py-1">
                    {c}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
        {mfaMsg && (
          <p className="mt-2 text-sm text-error" role="alert">
            {mfaMsg}
          </p>
        )}
      </div>

      {/* Privacy */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <h2 className="text-sm font-semibold text-navy">Privacy</h2>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">
          See exactly what your organisation can see, and export or review your personal data.
        </p>
        <div className="mt-3 flex flex-wrap gap-3">
          <Link
            to="/my/visibility"
            className="rounded border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-canvas"
          >
            What my organisation can see
          </Link>
          <button
            disabled={exportBusy}
            onClick={() => void exportData()}
            className="rounded border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-canvas disabled:opacity-50"
          >
            {exportBusy ? "Exporting…" : "Export my data"}
          </button>
        </div>
        {exportErr && (
          <p className="mt-2 text-sm text-error" role="alert">
            {exportErr}
          </p>
        )}
      </div>

      {/* Context */}
      <div className="mt-4 rounded-card border border-border bg-card p-5">
        <h2 className="text-sm font-semibold text-navy">Context</h2>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">
          Use the “Switch context” control in the sidebar to move between your personal workspace
          and any organisation you belong to.
        </p>
      </div>
    </div>
  );
}