/**
 * AcceptInvitationPage (W-38 Accept invitation + consent) — N15/N16.
 *
 * Public page for accepting an organisation invitation. Shows the consent
 * screen (N-2: joining requires explicit consent with the policy version) and,
 * on accept, either creates/activates the account (new invitee) or confirms the
 * membership (existing account signs in). POSTs to /identity/accept-invitation.
 *
 * Route: /accept-invitation?email=***&company=...&role=...
 */

import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, apiErrorMessage } from "../lib/api";

const POLICY_VERSION = "v1";

export default function AcceptInvitationPage() {
  const [params] = useSearchParams();
  const email = params.get("email") || "";
  const token = params.get("token") || "";
  const company = params.get("company") || "your organisation";
  const role = params.get("role") || "employee";

  const [inviteEmail, setInviteEmail] = useState(email);
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [consented, setConsented] = useState(false);
  const [state, setState] = useState<"idle" | "working" | "ok" | "error">("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function accept() {
    if (!consented) {
      setMessage("Please read and accept the visibility policy to continue.");
      setState("error");
      return;
    }
    if (!token || !inviteEmail) {
      setMessage("This invitation link is invalid or incomplete.");
      setState("error");
      return;
    }
    setState("working");
    setMessage(null);
    try {
      const r = await api.post<{ message: string }>("/identity/accept-invitation", {
        token,
        email: inviteEmail,
        password: password || null,
        display_name: displayName || null,
      });
      setState("ok");
      setMessage(r.data.message);
    } catch (e) {
      setState("error");
      setMessage(apiErrorMessage(e, "Could not accept the invitation."));
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
      <div className="w-full max-w-lg rounded-card border border-border bg-card p-8">
        <h1 className="text-xl font-semibold text-navy">You&apos;re invited</h1>
        <p className="mt-2 text-sm text-[var(--muted-foreground)]">
          You&apos;ve been invited to join <span className="font-medium">{company}</span> on
          CyberShield as <span className="font-medium">{role.replace(/_/g, " ")}</span>.
        </p>

        {state === "ok" ? (
          <>
            <p className="mt-4 text-sm text-success" role="status">
              ✓ {message}
            </p>
            <Link
              to="/login"
              className="mt-6 inline-block rounded bg-navy px-4 py-2 text-sm font-medium text-white"
            >
              Sign in
            </Link>
          </>
        ) : (
          <>
            {/* Consent screen (N-2) */}
            <div className="mt-4 rounded border border-border bg-canvas p-4 text-sm">
              <h2 className="font-semibold text-navy">
                What my organisation can see (policy {POLICY_VERSION})
              </h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[var(--muted-foreground)]">
                <li>Org training completion — visible to manager, admin</li>
                <li>Org simulation outcomes — visible to manager, admin</li>
                <li>
                  Personal submissions (cases, incidents, chats) — <strong>never</strong> visible
                  to your organisation
                </li>
              </ul>
              <p className="mt-2 text-xs text-[var(--muted-foreground)]">
                Your personal data stays personal. The only way your organisation sees a personal
                item is if you explicitly share that specific item.
              </p>
            </div>

            <label className="mt-4 flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={consented}
                onChange={(e) => setConsented(e.target.checked)}
                className="mt-1"
              />
              <span>
                I have read the visibility policy above and consent to join {company}.
              </span>
            </label>

            {!email && (
              <label className="mt-3 block text-sm">
                <span className="text-[var(--muted-foreground)]">Your email</span>
                <input
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  className="mt-1 w-full rounded border border-border px-3 py-2 text-sm"
                  placeholder="you@example.com"
                />
              </label>
            )}
            <label className="mt-3 block text-sm">
              <span className="text-[var(--muted-foreground)]">Display name (optional)</span>
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="mt-1 w-full rounded border border-border px-3 py-2 text-sm"
              />
            </label>
            <label className="mt-3 block text-sm">
              <span className="text-[var(--muted-foreground)]">
                Password (only if you are new here)
              </span>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded border border-border px-3 py-2 text-sm"
                autoComplete="new-password"
              />
            </label>

            {message && state === "error" && (
              <p className="mt-3 text-sm text-error" role="alert">
                {message}
              </p>
            )}

            <button
              disabled={state === "working"}
              onClick={() => void accept()}
              className="mt-4 w-full rounded bg-navy px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {state === "working" ? "Accepting…" : "Accept invitation"}
            </button>
            <p className="mt-3 text-center text-xs text-[var(--muted-foreground)]">
              Already have an account?{" "}
              <Link to="/login" className="text-navy underline">
                Sign in instead
              </Link>
            </p>
          </>
        )}
      </div>
    </div>
  );
}
