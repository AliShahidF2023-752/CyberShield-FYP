/**
 * Public Landing / About page (N15 — W-35).
 *
 * Public (no auth). Shows the product tagline, what CyberShield is and is not
 * (spec 1.4 / 1.5), and entry points to sign in / register.
 */

import { Link } from "react-router-dom";

const IS_NOT = [
  "Not antivirus",
  "Not EDR / XDR",
  "Not a SIEM",
  "Not a penetration-testing framework",
  "Not a vulnerability exploitation toolkit",
  "Not a network monitoring platform",
  "Not a replacement for professional incident responders",
  "No guarantee that anyone will never be compromised",
];

const IS = [
  "A continuous cyber resilience platform",
  "Learning, assessment, simulation and guidance in one place",
  "For individuals AND organisations",
  "Privacy-first: personal data stays personal",
  "Local AI — processed on this deployment's own model",
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--color-canvas,#F9F9FD)]">
      {/* Header */}
      <header className="border-b border-[var(--border,#D5DAE2)] bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[#1F4E79]">shield</span>
            <span className="text-lg font-bold text-[#1F4E79]">CyberShield</span>
          </div>
          <nav className="flex items-center gap-3">
            <Link
              to="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-[#1F4E79] hover:bg-slate-100"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="rounded-lg bg-[#1F4E79] px-4 py-2 text-sm font-medium text-white hover:bg-[#163a5c]"
            >
              Get started
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-5xl px-6 py-16 text-center">
        <h1 className="mb-4 text-4xl font-bold text-[#1F4E79]">
          Beyond Awareness. Towards Cyber Resilience.
        </h1>
        <p className="mx-auto mb-8 max-w-2xl text-lg text-slate-600">
          CyberShield is a continuous cyber resilience platform. Learn, understand,
          anticipate, defend and evolve — for individuals and organisations.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Link
            to="/register"
            className="rounded-lg bg-[#1F4E79] px-6 py-3 font-medium text-white hover:bg-[#163a5c]"
          >
            Create an account
          </Link>
          <Link
            to="/login"
            className="rounded-lg border border-[#1F4E79] px-6 py-3 font-medium text-[#1F4E79] hover:bg-blue-50"
          >
            Sign in
          </Link>
        </div>
      </section>

      {/* Core pillars */}
      <section className="mx-auto max-w-5xl px-6 pb-12">
        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-5">
            <span className="material-symbols-outlined text-[#1F4E79]">route</span>
            <h2 className="mt-2 text-base font-semibold text-[#1F4E79]">
              Threat-to-Resilience Engine
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Bring a suspicious email, link, or SMS. Discover, Analyse, Teach, Practise,
              Defend, and Improve — every verdict starts a learning journey.
            </p>
          </div>
          <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-5">
            <span className="material-symbols-outlined text-[#1F4E79]">monitoring</span>
            <h2 className="mt-2 text-base font-semibold text-[#1F4E79]">
              Personal Cybersecurity Twin
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Transparent readiness tracking across 13 dimensions separating Knowledge,
              Behaviour, and Practice — never a hidden surveillance score.
            </p>
          </div>
          <div className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-5">
            <span className="material-symbols-outlined text-[#1F4E79]">diversity_3</span>
            <h2 className="mt-2 text-base font-semibold text-[#1F4E79]">
              Individuals &amp; Organisations
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Personal submissions stay strictly private. Organisations see k-anonymity
              protected culture readiness and authorised simulation outcomes.
            </p>
          </div>
        </div>
      </section>

      {/* What it is / is not */}
      <section className="mx-auto max-w-5xl px-6 pb-16">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-green-200 bg-green-50 p-6">
            <h2 className="mb-3 text-lg font-semibold text-green-800">
              What CyberShield is
            </h2>
            <ul className="space-y-2 text-sm text-green-900">
              {IS.map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <span className="material-symbols-outlined text-[18px] text-green-700" aria-hidden="true">
                    check_circle
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl border border-red-200 bg-red-50 p-6">
            <h2 className="mb-3 text-lg font-semibold text-red-800">
              What CyberShield is NOT
            </h2>
            <ul className="space-y-2 text-sm text-red-900">
              {IS_NOT.map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <span className="material-symbols-outlined text-[18px] text-red-700" aria-hidden="true">
                    cancel
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Tagline footer */}
      <footer className="border-t border-[var(--border,#D5DAE2)] bg-white">
        <div className="mx-auto max-w-5xl px-6 py-6 text-center text-sm text-slate-500">
          CyberShield: A Continuous Cyber Resilience Platform. Beyond Awareness.
          Towards Cyber Resilience.
        </div>
      </footer>
    </div>
  );
}