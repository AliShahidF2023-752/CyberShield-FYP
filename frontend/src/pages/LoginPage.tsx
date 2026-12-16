/**
 * W-01: Login page — email + password, error handling, redirect to role home.
 * N-9: when the account has MFA enabled, the backend returns mfa_required and
 * a second-factor (TOTP / recovery code) step is shown before tokens issue.
 */

import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { login, mfaChallenge, homeForRole, roleAllows } from "../lib/auth";

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string })?.from;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // N-9 MFA second step.
  const [mfaRequired, setMfaRequired] = useState(false);
  const [mfaToken, setMfaToken] = useState("");

  function finishLogin(result: { redirect?: string; user: { role: string } }) {
    const target =
      from && roleAllows(from, result.user.role as never)
        ? from
        : result.redirect ?? homeForRole(result.user.role as never);
    navigate(target, { replace: true });
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const result = await login(email, password);
      if (result.mfa_required) {
        // Password accepted; collect the second factor next.
        setMfaRequired(true);
        return;
      }
      finishLogin(result);
    } catch (err: unknown) {
      const response = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
      const detail = response?.data?.detail;
      const status = response?.status;
      // detail can be a string (HTTPException) or an array (Pydantic 422 validation errors)
      let message: string;
      if (status === 429) {
        message = "Too many login attempts. Please wait a few minutes and try again.";
      } else if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        message = detail.map((d: { msg?: string }) => d.msg ?? "Validation error").join("; ");
      } else {
        message = "Login failed. Please check your credentials.";
      }
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  async function handleMfaSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const result = await mfaChallenge(email, password, mfaToken.trim());
      finishLogin(result);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Invalid authentication code. Try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas">
      <div className="w-full max-w-md p-8 bg-surface rounded-card shadow-sm border border-border">
        <div className="text-center mb-8">
          <h1 className="text-2xl font-bold text-navy">CyberShield</h1>
          <p className="text-sm text-slate-500 mt-1">
            Beyond Awareness. Towards Cyber Resilience.
          </p>
        </div>

        {error && (
          <div className="mb-4 p-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded">
            {error}
          </div>
        )}

        {mfaRequired ? (
          <form onSubmit={handleMfaSubmit} className="space-y-4" data-testid="mfa-form">
            <div className="p-3 text-sm text-slate-600 bg-canvas border border-border rounded">
              This account uses multi-factor authentication. Enter the 6-digit code
              from your authenticator app, or one of your recovery codes.
            </div>
            <div>
              <label htmlFor="mfa-token" className="block text-sm font-medium text-slate-700 mb-1">
                Authentication code
              </label>
              <input
                id="mfa-token"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={mfaToken}
                onChange={(e) => setMfaToken(e.target.value)}
                required
                maxLength={12}
                className="w-full px-3 py-2 border border-border rounded focus:outline-none focus:ring-2 focus:ring-navy font-mono tracking-widest"
                placeholder="123456"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full py-2 px-4 bg-navy text-white rounded font-medium hover:bg-navy-dark disabled:opacity-50 transition-colors"
            >
              {loading ? "Verifying…" : "Verify and sign in"}
            </button>
            <button
              type="button"
              onClick={() => { setMfaRequired(false); setMfaToken(""); setError(null); }}
              className="w-full py-2 px-4 text-sm text-slate-500 hover:text-slate-700"
            >
              Back
            </button>
          </form>
        ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-slate-700 mb-1">
              Email
            </label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
              className="w-full px-3 py-2 border border-border rounded focus:outline-none focus:ring-2 focus:ring-navy"
              placeholder="you@company.com"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label htmlFor="password" className="block text-sm font-medium text-slate-700">
                Password
              </label>
              <Link
                to="/reset-password"
                className="text-sm text-navy hover:underline"
              >
                Forgot password?
              </Link>
            </div>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              className="w-full px-3 py-2 border border-border rounded focus:outline-none focus:ring-2 focus:ring-navy"
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2 px-4 bg-navy text-white rounded font-medium hover:bg-navy-dark disabled:opacity-50 transition-colors"
          >
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
        )}

        <p className="mt-4 text-center text-sm text-slate-500">
          Sign in with your business (admin, manager, employee) or personal credentials.
        </p>
        <p className="mt-2 text-center text-sm text-slate-500">
          No account?{" "}
          <Link to="/register?tab=individual" className="font-medium text-navy hover:underline">
            Create personal
          </Link>{" "}
          ·{" "}
          <Link to="/register?tab=organisation" className="font-medium text-navy hover:underline">
            Register business
          </Link>
        </p>
        <p className="mt-2 text-center text-xs">
          <Link to="/product" className="text-slate-400 hover:text-slate-600">
            ← Back to product website
          </Link>
        </p>

        <p className="mt-6 text-xs text-center text-slate-400">
          Local AI only — no company data leaves this machine.
        </p>
      </div>
    </div>
  );
}