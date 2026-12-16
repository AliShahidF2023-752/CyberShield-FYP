/**
 * Public Business & Product Website (N15 — W-35).
 *
 * Public (no auth). Presents CyberShield for both Organisations & Businesses
 * and Individuals, links directly to Sign In, Personal Sign Up, and Business
 * Registration, and retains the mandatory spec 1.4 / 1.5 honesty statements.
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

const BUSINESS_STEPS = [
  {
    step: "01",
    icon: "domain_add",
    title: "Register your business & policy",
    desc: "Set up your company workspace with timezone, approved email domains, k-anonymity threshold, and visibility controls.",
  },
  {
    step: "02",
    icon: "account_tree",
    title: "Add departments & managers",
    desc: "Create departments and provision Department Managers and Team Managers with role-scoped dashboards.",
  },
  {
    step: "03",
    icon: "badge",
    title: "Onboard staff & generate credentials",
    desc: "Add employees individually or via CSV and generate login credentials or consent-backed invitation links.",
  },
  {
    step: "04",
    icon: "login",
    title: "Everyone signs in on the web",
    desc: "Admins, managers, and employees sign in via the web portal to access campaigns, culture insights, and their Twin.",
  },
];

const PLATFORM_CAPABILITIES = [
  {
    icon: "route",
    title: "Threat-to-Resilience Engine",
    desc: "Bring a suspicious email, link, or SMS. Discover, Analyse, Teach, Practise, Defend, and Improve — every verdict starts a learning journey.",
  },
  {
    icon: "monitoring",
    title: "Personal Cybersecurity Twin",
    desc: "Transparent readiness tracking across 13 dimensions separating Knowledge, Behaviour, and Practice — never a hidden surveillance score.",
  },
  {
    icon: "science",
    title: "Adaptive Simulation Lab",
    desc: "Fictional sandbox exercises across 13 threat categories plus authorised, consented phishing simulations for businesses.",
  },
  {
    icon: "school",
    title: "Learning Center & Certificates",
    desc: "Nine structured categories, guided learning paths, server-graded knowledge checks, and verifiable completion certificates.",
  },
  {
    icon: "medical_services",
    title: "Incident Companion & Toolkit",
    desc: "Step-by-step guided response across 11 incident playbooks, local URL scanner, domain checker, and browser-only password strength check.",
  },
  {
    icon: "diversity_3",
    title: "Security Culture Intelligence",
    desc: "k-anonymity protected department readiness and reporting metrics. Personal submissions remain strictly invisible to employers.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--color-canvas,#F9F9FD)] text-slate-800">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-[var(--border,#D5DAE2)] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <Link to="/" className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[#1F4E79]">shield</span>
            <span className="text-lg font-bold text-[#1F4E79]">CyberShield</span>
          </Link>
          <div className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
            <a href="#for-business" className="hover:text-[#1F4E79]">
              For businesses
            </a>
            <a href="#platform" className="hover:text-[#1F4E79]">
              Platform
            </a>
            <a href="#trust" className="hover:text-[#1F4E79]">
              Trust &amp; scope
            </a>
          </div>
          <nav className="flex flex-wrap items-center gap-2">
            <Link
              to="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-[#1F4E79] hover:bg-slate-100"
            >
              Sign in
            </Link>
            <Link
              to="/register?tab=individual"
              className="hidden rounded-lg border border-[#1F4E79] px-3.5 py-2 text-sm font-medium text-[#1F4E79] hover:bg-blue-50 sm:inline-block"
            >
              Personal sign up
            </Link>
            <Link
              to="/register?tab=organisation"
              className="rounded-lg bg-[#1F4E79] px-4 py-2 text-sm font-medium text-white hover:bg-[#163a5c]"
            >
              Register business
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-6xl px-6 py-14 text-center md:py-20">
        <div className="mx-auto mb-4 inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-4 py-1.5 text-xs font-medium text-[#1F4E79]">
          <span className="material-symbols-outlined text-[16px]">verified_user</span>
          AI-Powered Cyber Resilience · Privacy-First · Local Model
        </div>
        <h1 className="mx-auto mb-4 max-w-4xl text-4xl font-bold tracking-tight text-[#1F4E79] md:text-5xl">
          Beyond Awareness. Towards Cyber Resilience.
        </h1>
        <p className="mx-auto mb-8 max-w-2xl text-lg text-slate-600">
          CyberShield is a continuous cyber resilience platform. Learn, understand,
          anticipate, defend and evolve — built for both businesses managing security
          culture and individuals building personal readiness.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Link
            to="/register?tab=organisation"
            className="inline-flex items-center gap-2 rounded-lg bg-[#1F4E79] px-6 py-3 font-medium text-white hover:bg-[#163a5c]"
          >
            <span className="material-symbols-outlined text-[20px]">business</span>
            Register your business
          </Link>
          <Link
            to="/register?tab=individual"
            className="inline-flex items-center gap-2 rounded-lg border border-[#1F4E79] bg-white px-6 py-3 font-medium text-[#1F4E79] hover:bg-blue-50"
          >
            <span className="material-symbols-outlined text-[20px]">person_add</span>
            Create personal account
          </Link>
          <Link
            to="/login"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-6 py-3 font-medium text-slate-700 hover:bg-slate-50"
          >
            <span className="material-symbols-outlined text-[20px]">login</span>
            Sign in
          </Link>
        </div>
      </section>

      {/* For Businesses: Onboarding & Provisioning */}
      <section id="for-business" className="mx-auto max-w-6xl px-6 pb-16">
        <div className="rounded-2xl border border-[var(--border,#D5DAE2)] bg-white p-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1F4E79]">
                For Businesses &amp; Organisations
              </p>
              <h2 className="mt-1 text-2xl font-bold text-[#1F4E79]">
                Launch your organisation workspace in 4 steps
              </h2>
              <p className="mt-1 max-w-2xl text-sm text-slate-600">
                Register your company, configure privacy and domain policies, provision
                managers and employees with generated credentials, and let everyone sign in
                through one portal.
              </p>
            </div>
            <Link
              to="/register?tab=organisation"
              className="rounded-lg bg-[#1F4E79] px-4 py-2 text-sm font-medium text-white hover:bg-[#163a5c]"
            >
              Start business setup →
            </Link>
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {BUSINESS_STEPS.map((item) => (
              <div
                key={item.step}
                className="rounded-xl border border-[var(--border,#D5DAE2)] bg-[var(--color-canvas,#F9F9FD)] p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="material-symbols-outlined text-[#1F4E79]">{item.icon}</span>
                  <span className="font-mono text-xs font-semibold text-slate-400">
                    STEP {item.step}
                  </span>
                </div>
                <h3 className="mt-3 text-sm font-semibold text-[#1F4E79]">{item.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Core platform capabilities */}
      <section id="platform" className="mx-auto max-w-6xl px-6 pb-16">
        <div className="mb-6 text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#1F4E79]">
            Unified Platform
          </p>
          <h2 className="mt-1 text-2xl font-bold text-[#1F4E79]">
            Everything inside CyberShield
          </h2>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {PLATFORM_CAPABILITIES.map((cap) => (
            <div
              key={cap.title}
              className="rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-5"
            >
              <span className="material-symbols-outlined text-[#1F4E79]">{cap.icon}</span>
              <h3 className="mt-2 text-base font-semibold text-[#1F4E79]">{cap.title}</h3>
              <p className="mt-1 text-sm text-slate-600">{cap.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* What it is / is not */}
      <section id="trust" className="mx-auto max-w-6xl px-6 pb-16">
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-green-200 bg-green-50 p-6">
            <h2 className="mb-3 text-lg font-semibold text-green-800">
              What CyberShield is
            </h2>
            <ul className="space-y-2 text-sm text-green-900">
              {IS.map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <span
                    className="material-symbols-outlined text-[18px] text-green-700"
                    aria-hidden="true"
                  >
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
                  <span
                    className="material-symbols-outlined text-[18px] text-red-700"
                    aria-hidden="true"
                  >
                    cancel
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* CTA Banner */}
      <section className="mx-auto max-w-6xl px-6 pb-16">
        <div className="flex flex-wrap items-center justify-between gap-6 rounded-2xl bg-[#1F4E79] p-8 text-white">
          <div>
            <h2 className="text-2xl font-bold">Ready to get your team started?</h2>
            <p className="mt-1 text-sm text-blue-100">
              Register your business workspace, configure policies, or sign in with your
              issued credentials.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link
              to="/register?tab=organisation"
              className="rounded-lg bg-white px-5 py-2.5 text-sm font-semibold text-[#1F4E79] hover:bg-blue-50"
            >
              Register business
            </Link>
            <Link
              to="/login"
              className="rounded-lg border border-white/60 px-5 py-2.5 text-sm font-semibold text-white hover:bg-white/10"
            >
              Member sign in
            </Link>
          </div>
        </div>
      </section>

      {/* Tagline footer */}
      <footer className="border-t border-[var(--border,#D5DAE2)] bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-6 text-sm text-slate-500">
          <span>
            CyberShield: A Continuous Cyber Resilience Platform. Beyond Awareness.
            Towards Cyber Resilience.
          </span>
          <div className="flex items-center gap-4">
            <Link to="/login" className="text-[#1F4E79] hover:underline">
              Sign in
            </Link>
            <Link to="/register?tab=organisation" className="text-[#1F4E79] hover:underline">
              Business sign up
            </Link>
            <Link to="/register?tab=individual" className="text-[#1F4E79] hover:underline">
              Personal sign up
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
