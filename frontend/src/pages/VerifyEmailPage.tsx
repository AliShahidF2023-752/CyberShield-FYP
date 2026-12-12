/**
 * VerifyEmailPage (W-37 Verify email) — N15/N16.
 *
 * Public page that verifies an individual-registration email token. Reads
 * ?token=*** from the URL (the verification link emailed at registration),
 * POSTs it to /identity/verify-email, and shows the result.
 *
 * Route: /verify-email?token=***
 */

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, apiErrorMessage } from "../lib/api";

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";

  const [state, setState] = useState<"idle" | "working" | "ok" | "error">("idle");
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setState("error");
      setMessage("This verification link is missing its token.");
      return;
    }
    void (async () => {
      setState("working");
      try {
        const r = await api.post<{ message: string }>("/identity/verify-email", { token });
        setState("ok");
        setMessage(r.data.message);
      } catch (e) {
        setState("error");
        setMessage(
          apiErrorMessage(e, "Invalid or expired verification token.")
        );
      }
    })();
  }, [token]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
      <div className="w-full max-w-md rounded-card border border-border bg-card p-8 text-center">
        <h1 className="text-xl font-semibold text-navy">Verify your email</h1>
        {state === "working" && (
          <p className="mt-4 text-sm text-[var(--muted-foreground)]">Verifying…</p>
        )}
        {state === "ok" && (
          <>
            <p className="mt-4 text-sm text-success" role="status">
              ✓ {message}
            </p>
            <Link
              to="/login"
              className="mt-6 inline-block rounded bg-navy px-4 py-2 text-sm font-medium text-white"
            >
              Go to sign in
            </Link>
          </>
        )}
        {state === "error" && (
          <>
            <p className="mt-4 text-sm text-error" role="alert">
              {message}
            </p>
            <Link
              to="/login"
              className="mt-6 inline-block rounded border border-border px-4 py-2 text-sm font-medium text-foreground"
            >
              Back to sign in
            </Link>
          </>
        )}
      </div>
    </div>
  );
}