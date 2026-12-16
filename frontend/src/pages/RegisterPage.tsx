/**
 * Register page (N15 — W-36).
 *
 * Public. Two tabs: individual self-registration and business/organisation
 * registration with initial configuration (country, timezone, approved domains,
 * visibility policy, k-anonymity threshold, starter department).
 * Uses /identity/register and /identity/register-organisation endpoints.
 */

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { apiErrorMessage } from "../lib/api";

type Tab = "individual" | "organisation";

interface RegisterOrgResp {
  message: string;
  company_slug?: string | null;
  company_name?: string | null;
}

export default function RegisterPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlTab = searchParams.get("tab") === "organisation" ? "organisation" : "individual";
  const [tab, setTab] = useState<Tab>(urlTab);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [createdCompany, setCreatedCompany] = useState<{
    name?: string | null;
    slug?: string | null;
    email?: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);

  // Individual fields.
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");

  // Business / Organisation fields + configuration.
  const [companyName, setCompanyName] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [country, setCountry] = useState("PK");
  const [timezone, setTimezone] = useState("Asia/Karachi");
  const [initialDepartment, setInitialDepartment] = useState("General");
  const [approvedDomains, setApprovedDomains] = useState("");
  const [membersVisibility, setMembersVisibility] = useState("aggregate_only");
  const [kThreshold, setKThreshold] = useState(5);

  useEffect(() => {
    setTab(urlTab);
  }, [urlTab]);

  const switchTab = (next: Tab) => {
    setTab(next);
    setErr(null);
    setDone(null);
    setCreatedCompany(null);
    setSearchParams({ tab: next }, { replace: true });
  };

  const submit = async () => {
    setErr(null);
    setDone(null);
    setCreatedCompany(null);
    setBusy(true);
    try {
      if (tab === "individual") {
        await api.post("/identity/register", {
          email,
          password,
          display_name: displayName,
        });
        setDone(
          "If that email is available, registration succeeded. Check your inbox to verify your email.",
        );
      } else {
        const domainsList = approvedDomains
          .split(/[,\n]/)
          .map((d) => d.trim().toLowerCase())
          .filter(Boolean);
        const res = await api.post<RegisterOrgResp>("/identity/register-organisation", {
          company_name: companyName,
          admin_email: adminEmail,
          admin_password: adminPassword,
          admin_name: adminName,
          country: country.trim() || "PK",
          timezone: timezone.trim() || "Asia/Karachi",
          approved_domains: domainsList,
          members_visibility: membersVisibility,
          k_threshold: kThreshold,
          initial_department: initialDepartment.trim() || "General",
        });
        setDone(res.data.message || "Organisation registered. The admin can now sign in.");
        setCreatedCompany({
          name: res.data.company_name || companyName,
          slug: res.data.company_slug,
          email: adminEmail,
        });
      }
    } catch (e) {
      setErr(apiErrorMessage(e, "Registration failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--color-canvas,#F9F9FD)] px-4 py-10">
      <div className="w-full max-w-lg rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-8 shadow-sm">
        <div className="mb-6 text-center">
          <span className="material-symbols-outlined text-4xl text-[#1F4E79]">shield</span>
          <h1 className="mt-2 text-xl font-bold text-[#1F4E79]">
            {tab === "organisation" ? "Register your business" : "Create your account"}
          </h1>
          <p className="text-sm text-slate-500">
            CyberShield — Beyond Awareness. Towards Cyber Resilience.
          </p>
        </div>

        {/* Tabs */}
        <div className="mb-5 flex rounded-lg bg-slate-100 p-1">
          {(
            [
              ["individual", "Individual"],
              ["organisation", "Business / Organisation"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => switchTab(value)}
              className={`flex-1 rounded-md py-2 text-sm font-medium ${
                tab === value ? "bg-white text-[#1F4E79] shadow-sm" : "text-slate-500"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {err && (
          <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700" role="alert">
            {err}
          </div>
        )}
        {done && (
          <div className="mb-4 rounded border border-green-300 bg-green-50 p-4 text-sm text-green-800" role="status">
            <p className="font-medium">{done}</p>
            {createdCompany && (
              <div className="mt-2 space-y-1 text-xs text-green-900">
                {createdCompany.name && (
                  <p>
                    Workspace: <strong>{createdCompany.name}</strong>
                    {createdCompany.slug ? ` (${createdCompany.slug})` : ""}
                  </p>
                )}
                <p>
                  Sign in as <strong>{createdCompany.email}</strong> to add departments, managers,
                  and employees and generate their credentials.
                </p>
                <Link
                  to="/login"
                  className="mt-2 inline-block rounded bg-[#1F4E79] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#163a5c]"
                >
                  Go to sign in →
                </Link>
              </div>
            )}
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
          <div className="space-y-4">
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

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#1F4E79]">
                Business configuration
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Country" value={country} onChange={setCountry} />
                <Field label="Timezone" value={timezone} onChange={setTimezone} />
                <Field
                  label="Starter department"
                  value={initialDepartment}
                  onChange={setInitialDepartment}
                />
                <div>
                  <label
                    htmlFor="field-k-threshold"
                    className="mb-1 block text-sm font-medium text-slate-700"
                  >
                    k-anonymity threshold
                  </label>
                  <input
                    id="field-k-threshold"
                    type="number"
                    min={3}
                    max={10}
                    value={kThreshold}
                    onChange={(e) => setKThreshold(Number(e.target.value))}
                    className="w-full rounded-lg border border-[var(--border,#D5DAE2)] bg-white px-3 py-2 text-sm focus:border-[#1F4E79] focus:outline-none"
                  />
                </div>
              </div>

              <div className="mt-3 space-y-3">
                <Field
                  label="Approved email domains (optional)"
                  value={approvedDomains}
                  onChange={setApprovedDomains}
                  hint="Comma-separated (e.g. company.com). Leave blank to allow any domain."
                />
                <div>
                  <label
                    htmlFor="field-visibility"
                    className="mb-1 block text-sm font-medium text-slate-700"
                  >
                    Member visibility policy
                  </label>
                  <select
                    id="field-visibility"
                    value={membersVisibility}
                    onChange={(e) => setMembersVisibility(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border,#D5DAE2)] bg-white px-3 py-2 text-sm focus:border-[#1F4E79] focus:outline-none"
                  >
                    <option value="aggregate_only">Aggregate only (recommended privacy default)</option>
                    <option value="manager_individual">Direct manager sees individual org outcomes</option>
                    <option value="admin_individual">Admin sees individual org outcomes</option>
                  </select>
                </div>
              </div>
            </div>
          </div>
        )}

        <button
          type="button"
          onClick={() => void submit()}
          disabled={busy}
          className="mt-5 w-full rounded-lg bg-[#1F4E79] py-2.5 font-medium text-white hover:bg-[#163a5c] disabled:opacity-50"
        >
          {busy ? "Creating…" : tab === "individual" ? "Create account" : "Register business"}
        </button>

        <p className="mt-4 text-center text-sm text-slate-500">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-[#1F4E79]">
            Sign in
          </Link>
        </p>
        <p className="mt-2 text-center text-sm">
          <Link to="/product" className="text-slate-400 hover:text-slate-600">
            ← Back to product website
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
  const id = `field-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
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
        className="w-full rounded-lg border border-[var(--border,#D5DAE2)] bg-white px-3 py-2 text-sm focus:border-[#1F4E79] focus:outline-none"
      />
      {hint && (
        <p id={hintId} className="mt-1 text-xs text-slate-400">
          {hint}
        </p>
      )}
    </div>
  );
}
