/**
 * ContextSwitcher (N15 — Personal ↔ Organisation context switch).
 *
 * Shows the user's active organisation memberships plus Personal workspace
 * and lets them switch the active context. The backend re-authenticates with
 * the password for safety (/identity/switch-context).
 */

import { useEffect, useState } from "react";
import { apiErrorMessage } from "../lib/api";
import {
  getMemberships,
  getStoredUser,
  switchContext,
  type Membership,
} from "../lib/auth";

export function ContextSwitcher() {
  const user = getStoredUser();
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [target, setTarget] = useState<{ companyId: string | null; label: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Load memberships once. Personal-only users get [] and see nothing.
  useEffect(() => {
    let cancelled = false;
    void getMemberships().then((m) => {
      if (!cancelled) setMemberships(m);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!user || memberships.length === 0) return null;

  const isPersonal = !user.company_id || user.ctx === "personal";

  const doSwitch = async () => {
    if (!target) return;
    setErr(null);
    setBusy(true);
    try {
      const result = await switchContext(user.email, password, target.companyId);
      window.location.href = result.redirect || "/";
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not switch context"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mb-3">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-2 rounded-card px-4 py-2 text-sm text-on-surface-variant hover:bg-canvas hover:text-navy"
        aria-haspopup="dialog"
        aria-expanded={open}
      >
        <span className="flex items-center gap-2">
          <span className="material-symbols-outlined text-[18px]">swap_horiz</span>
          Switch context
        </span>
        <span className="rounded bg-canvas px-1.5 py-0.5 text-[10px] font-medium text-navy">
          {isPersonal ? "Personal" : "Org"}
        </span>
      </button>

      {open && (
        <div
          className="mt-2 rounded-card border border-border bg-canvas p-3"
          role="dialog"
          aria-label="Switch context"
        >
          <p className="mb-2 text-xs text-on-surface-variant">
            Choose a workspace. Confirm your password to switch.
          </p>
          <div className="mb-2 space-y-1">
            {!isPersonal && (
              <button
                onClick={() => setTarget({ companyId: null, label: "Personal workspace" })}
                className={`w-full rounded px-3 py-2 text-left text-sm ${
                  target?.companyId === null
                    ? "bg-primary-container text-on-primary-container"
                    : "hover:bg-surface"
                }`}
              >
                <span className="block font-medium">Personal workspace</span>
                <span className="block text-xs text-on-surface-variant">
                  Private learning, Twin &amp; tools
                </span>
              </button>
            )}
            {memberships.map((m) => (
              <button
                key={m.membership_id}
                onClick={() => setTarget({ companyId: m.company_id, label: m.company_name })}
                className={`w-full rounded px-3 py-2 text-left text-sm ${
                  target?.companyId === m.company_id
                    ? "bg-primary-container text-on-primary-container"
                    : "hover:bg-surface"
                }`}
              >
                <span className="block font-medium">{m.company_name}</span>
                <span className="block text-xs text-on-surface-variant">
                  {m.role.replace(/_/g, " ")}
                </span>
              </button>
            ))}
          </div>

          {target && (
            <>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && password && void doSwitch()}
                placeholder="Confirm password"
                aria-label="Confirm password to switch context"
                className="mb-2 w-full rounded border border-border bg-surface px-3 py-2 text-sm focus:border-navy focus:outline-none"
              />
              {err && <p className="mb-2 text-xs text-error">{err}</p>}
              <button
                onClick={() => void doSwitch()}
                disabled={busy || !password}
                className="w-full rounded bg-navy px-3 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
              >
                {busy ? "Switching…" : `Switch to ${target.label}`}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}