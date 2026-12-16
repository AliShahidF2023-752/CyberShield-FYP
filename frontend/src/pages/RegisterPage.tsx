/**
 * Register page (N15 — W-36).
 *
 * Public. Two tabs: individual self-registration and organisation registration.
 * Uses the /identity/register and /identity/register-organisation endpoints.
 */

import { useState } from "react";
import { Link } from "react-router-dom";
import api, { apiErrorMessage } from "../lib/api";

type Tab = "individual" | "organisation";

export default function RegisterPage() {
  const [tab, setTab] = useState<Tab>("individual");
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Individual fields.
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");

  // Organisation fields.
  const [companyName, setCompanyName] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");

  const submit = async () => {
    setErr(null);
    setDone(null);
    setBusy(true);
    try {
      if (tab === "individual") {
        await api.post("/identity/register", {
          email,
          password,
          display_name: displayName,
        });
        setDone(
          "If that email is available, registration succeeded. Check your inbox to verify your email."
        );
      } else {
        await api.post("/identity/register-organisation", {
          company_name: companyName,
          admin_email: adminEmail,
          admin_password: adminPassword,
          admin_name: adminName,
        });
        setDone("Organisation registered. The admin can now sign in.");
      }
    } catch (e) {
      setErr(apiErrorMessage(e, "Registration failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--color-canvas,#F9F9FD)] px-4">
      <div className="w-full max-w-md rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8 shadow-sm">
        <div className="mb-6 text-center">
          <span className="material-symbols-outlined text-4xl text-[#1F4E79]">shield</span>
          <h1 className="mt-2 text-xl font-bold text-[#1F4E79]">Create your account</h1>
          <p className="text-sm text-slate-500">
            CyberShield — Beyond Awareness. Towards Cyber Resilience.
          </p>
        </div>

        {/* Tabs */}
        <div className="mb-5 flex rounded-lg bg-slate-100 p-1">
          {(["individual", "organisation"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`flex-1 rounded-md py-2 text-sm font-medium capitalize ${
                tab === t ? "bg-white text-[#1F4E79] shadow-sm" : "text-slate-500"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {err && (
          <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
            {err}
          </div>
        )}
        {done && (
          <div className="mb-4 rounded border border-green-300 bg-green-50 p-3 text-sm text-green-700">
            {done}
          </div>
        )}

        {tab === "individual" ? (
          <div className="space-y-3">
            <Field label="Display name" value={displayName} onChange={setDisplayName} />
            <Field label="Email" type="email" value={email} onChange={setEmail} />
            <Field
              label="Password"
              type="password"
              value={password}
              onChange={setPassword}
              hint="At least 8 characters"
            />
          </div>
        ) : (
          <div className="space-y-3">
            <Field label="Company name" value={companyName} onChange={setCompanyName} />
            <Field label="Admin name" value={adminName} onChange={setAdminName} />
            <Field label="Admin email" type="email" value={adminEmail} onChange={setAdminEmail} />
            <Field
              label="Admin password"
              type="password"
              value={adminPassword}
              onChange={setAdminPassword}
              hint="At least 8 characters"
            />
          </div>
        )}

        <button
          onClick={() => void submit()}
          disabled={busy}
          className="mt-5 w-full rounded-lg bg-[#1F4E79] py-2.5 font-medium text-white hover:bg-[#163a5c] disabled:opacity-50"
        >
          {busy ? "Creating…" : tab === "individual" ? "Create account" : "Register organisation"}
        </button>

        <p className="mt-4 text-center text-sm text-slate-500">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-[#1F4E79]">
            Sign in
          </Link>
        </p>
        <p className="mt-2 text-center text-sm">
          <Link to="/" className="text-slate-400 hover:text-slate-600">
            ← Back to home
          </Link>
        </p>
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  hint,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  hint?: string;
}) {
  // WCAG 2.1 AA: associate the label with the input via htmlFor/id so screen
  // readers announce the label, and link the hint via aria-describedby.
  const id = `field-${label.toLowerCase().replace(/\s+/g, "-")}`;
  const hintId = hint ? `${id}-hint` : undefined;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby={hintId}
        className="w-full rounded-lg border border-[var(--border,#D5DAE2)] px-3 py-2 text-sm focus:border-[#1F4E79] focus:outline-none"
      />
      {hint && (
        <p id={hintId} className="mt-1 text-xs text-slate-400">
          {hint}
        </p>
      )}
    </div>
  );
}