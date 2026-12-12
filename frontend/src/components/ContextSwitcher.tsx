/**
 * ContextSwitcher (N15 — Personal ↔ Organisation context switch).
 *
 * Shows the user's active organisation memberships and lets them switch the
 * active context. The backend re-authenticates with the password for safety
 * (see /identity/switch-context), so switching prompts for the password.
 *
 * Additive: renders nothing for personal-only users (no memberships), so it
 * never interferes with the existing single-context flow.
 */

import { useEffect, useState } from "react";
import {
  getMemberships,
  getStoredUser,
  switchToOrganisation,
  type Membership,
} from "../lib/auth";

export function ContextSwitcher() {
  const user = getStoredUser();
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [selected, setSelected] = useState<Membership | null>(null);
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

  const doSwitch = async () => {
    if (!selected) return;
    setErr(null);
    setBusy(true);
    try {
      await switchToOrganisation(user.email, password, selected.company_id);
      // Reload so the whole app picks up the new context + token.
      window.location.href = "/";
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not switch context");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mb-3">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-2 rounded-card px-4 py-2 text-sm text-on-surface-variant hover:bg-canvas hover:text-navy"
        aria-haspopup="dialog"
        aria-expanded={open}
      >
        <span className="material-symbols-outlined text-[18px]">swap_horiz</span>
        Switch context
      </button>

      {open && (
        <div
          className="mt-2 rounded-card border border-border bg-canvas p-3"
          role="dialog"
          aria-label="Switch context"
        >
          <p className="mb-2 text-xs text-on-surface-variant">
            Choose an organisation to switch to. You'll be asked to confirm your
            password.
          </p>
          <div className="mb-2 space-y-1">
            {memberships.map((m) => (
              <button
                key={m.membership_id}
                onClick={() => setSelected(m)}
                className={`w-full rounded px-3 py-2 text-left text-sm ${
                  selected?.membership_id === m.membership_id
                    ? "bg-primary-container text-on-primary-container"
                    : "hover:bg-surface"
                }`}
              >
                <span className="block font-medium">{m.company_name}</span>
                <span className="block text-xs text-on-surface-variant">
                  {m.role.replace("_", " ")}
                </span>
              </button>
            ))}
          </div>

          {selected && (
            <>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Confirm password"
                aria-label="Confirm password to switch context"
                className="mb-2 w-full rounded border border-border px-3 py-2 text-sm focus:border-navy focus:outline-none"
              />
              {err && <p className="mb-2 text-xs text-error">{err}</p>}
              <button
                onClick={() => void doSwitch()}
                disabled={busy || !password}
                className="w-full rounded bg-navy px-3 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
              >
                {busy ? "Switching…" : `Switch to ${selected.company_name}`}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}