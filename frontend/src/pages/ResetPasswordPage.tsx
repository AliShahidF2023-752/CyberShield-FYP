/**
 * W-03: Reset password page — request a reset link, then confirm with token.
 *
 * Two-step flow: (1) enter email → send reset link, (2) paste token + new
 * password → confirm. Backend: POST /auth/password-reset/request + /confirm.
 */

import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "../lib/api";

type Step = "request" | "confirm" | "done";

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const urlToken = searchParams.get("token") ?? "";
  const [step, setStep] = useState<Step>(urlToken ? "confirm" : "request");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState(urlToken);
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleRequest(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.post("/auth/password-reset/request", { email });
      setStep("confirm");
    } catch {
      setError("Could not send reset link. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirm(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.post("/auth/password-reset/confirm", {
        token: token.trim(),
        new_password: newPassword,
      });
      setStep("done");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail;
      setError(detail ?? "Invalid or expired reset token.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-md">
        <div className="bg-surface border border-border rounded-card shadow-sm p-8 flex flex-col gap-6">
          {/* Header */}
          <div className="flex flex-col items-center text-center gap-2">
            <div className="w-12 h-12 rounded-card bg-navy flex items-center justify-center text-white">
              <span className="material-symbols-outlined text-[28px]" aria-hidden="true">
                shield_lock
              </span>
            </div>
            <h1 className="text-2xl font-semibold text-on-surface">Reset your password</h1>
            <p className="text-sm text-on-surface-variant">
              {step === "request" &&
                "Enter your work email and we will send you a secure reset link."}
              {step === "confirm" && "Enter the reset token from your email and choose a new password."}
              {step === "done" && "Your password has been updated."}
            </p>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-card border border-risk-high bg-risk-high-container text-on-surface px-4 py-3 text-sm"
            >
              {error}
            </div>
          )}

          {step === "request" && (
            <form onSubmit={handleRequest} className="flex flex-col gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="text-sm font-medium text-on-surface">Email</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  autoComplete="email"
                  placeholder="name@company.com"
                  className="w-full rounded-card border border-border bg-surface px-3.5 py-2.5 text-sm text-on-surface placeholder:text-outline focus:border-navy focus:outline-none focus:ring-2 focus:ring-navy/20 transition-colors"
                />
              </label>
              <button
                type="submit"
                disabled={loading}
                className="w-full px-4 py-2.5 rounded-card bg-navy text-white font-medium hover:opacity-90 disabled:opacity-50 transition-colors"
              >
                {loading ? "Sending…" : "Send reset link"}
              </button>
            </form>
          )}

          {step === "confirm" && (
            <form onSubmit={handleConfirm} className="flex flex-col gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="text-sm font-medium text-on-surface">Reset token</span>
                <input
                  type="text"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  required
                  autoComplete="one-time-code"
                  placeholder="Paste your reset token"
                  className="w-full rounded-card border border-border bg-surface px-3.5 py-2.5 text-sm font-mono text-on-surface placeholder:text-outline focus:border-navy focus:outline-none focus:ring-2 focus:ring-navy/20 transition-colors"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-sm font-medium text-on-surface">New password</span>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                  minLength={8}
                  autoComplete="new-password"
                  placeholder="At least 8 characters"
                  className="w-full rounded-card border border-border bg-surface px-3.5 py-2.5 text-sm text-on-surface placeholder:text-outline focus:border-navy focus:outline-none focus:ring-2 focus:ring-navy/20 transition-colors"
                />
              </label>
              <button
                type="submit"
                disabled={loading}
                className="w-full px-4 py-2.5 rounded-card bg-navy text-white font-medium hover:opacity-90 disabled:opacity-50 transition-colors"
              >
                {loading ? "Updating…" : "Set new password"}
              </button>
            </form>
          )}

          {step === "done" && (
            <div
              role="status"
              className="rounded-card border border-risk-low bg-risk-low-container px-4 py-3 flex items-start gap-2"
            >
              <span className="material-symbols-outlined text-[20px] shrink-0 mt-0.5 text-risk-low" aria-hidden="true">
                check_circle
              </span>
              <p className="text-sm text-on-surface">
                Password reset successfully. You can now sign in with your new password.
              </p>
            </div>
          )}

          {/* Footer */}
          <p className="text-center text-sm text-on-surface-variant">
            Remember your password?{" "}
            <Link to="/login" className="text-navy font-medium hover:underline">
              Back to sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}