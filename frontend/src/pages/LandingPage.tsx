/**
 * Public Business & Product Website (N15 — W-35).
 *
 * Interactive showcase for Businesses & Organisations and Individuals:
 * - Animated hero with interactive 6-stage Threat-to-Resilience Engine preview
 *   and WCAG-compliant Pause/Play toggle
 * - Role-based portal preview (Company Admin, Manager, Employee, Individual)
 * - 4-step business registration, provisioning & credential setup flow
 * - Scroll-reveal animations on compositor properties + reduced-motion support
 * - Mandatory spec 1.4 / 1.5 positioning & honesty disclaimers
 */

import { type CSSProperties, useEffect, useState } from "react";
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

interface JourneyPreviewStage {
  key: string;
  num: string;
  label: string;
  icon: string;
  headline: string;
  detail: string;
  badge: string;
  twinScore: number;
  twinLabel: string;
}

const JOURNEY_STAGES: JourneyPreviewStage[] = [
  {
    key: "discover",
    num: "01",
    label: "Discover",
    icon: "troubleshoot",
    headline: "Suspicious SMS submitted",
    detail:
      "“URGENT: Your bank account will be restricted in 24h. Verify at http://secure-bank-verify.example”",
    badge: "Personal workspace · Encrypted AES-256-GCM",
    twinScore: 62,
    twinLabel: "Developing",
  },
  {
    key: "analyse",
    num: "02",
    label: "Analyse",
    icon: "fact_check",
    headline: "Suspicious — verified vs. assumed evidence",
    detail:
      "Verified: lookalike verification URL & urgency trigger. Missing: sender verification via official bank channel.",
    badge: "Deterministic analyser · Never labelled 'Safe'",
    twinScore: 62,
    twinLabel: "Developing",
  },
  {
    key: "teach",
    num: "03",
    label: "Teach",
    icon: "school",
    headline: "Targeted lesson: Banking Impersonation Scams",
    detail:
      "Interactive breakdown of urgency framing and domain inspection with a 3-question server-graded check.",
    badge: "Learning Center · +Knowledge evidence",
    twinScore: 69,
    twinLabel: "Developing",
  },
  {
    key: "practise",
    num: "04",
    label: "Practise",
    icon: "science",
    headline: "Related sandbox drill: Fake Bank Email",
    detail:
      "Different pretext, same attack family. Safe interactive decision lab with indicator debrief.",
    badge: "Adaptive Simulation Lab · +Practice evidence",
    twinScore: 74,
    twinLabel: "Developing",
  },
  {
    key: "defend",
    num: "05",
    label: "Defend",
    icon: "shield_lock",
    headline: "Verification & Incident Companion ready",
    detail:
      "No interaction reported: block sender & verify directly via bank app. Clicked or paid? Launch Playbook.",
    badge: "Guidance only · Never requests credentials",
    twinScore: 76,
    twinLabel: "Strong",
  },
  {
    key: "improve",
    num: "06",
    label: "Improve",
    icon: "trending_up",
    headline: "Cybersecurity Twin updated (+14 points)",
    detail:
      "Financial Fraud Awareness and Phishing Recognition evidence appended with plain-language reasons.",
    badge: "Journey completed · Knowledge / Behaviour / Practice",
    twinScore: 78,
    twinLabel: "Strong",
  },
];

const BUSINESS_STEPS = [
  {
    step: "01",
    icon: "domain_add",
    title: "Register business & policy",
    desc: "Set company timezone, approved domains, k-anonymity threshold (3–10), and member visibility rules at sign-up.",
  },
  {
    step: "02",
    icon: "account_tree",
    title: "Add departments & managers",
    desc: "Structure teams and provision Department Managers and Team Managers with role-scoped oversight.",
  },
  {
    step: "03",
    icon: "badge",
    title: "Provision staff & credentials",
    desc: "Add employees individually or via CSV, generate web login credentials, or send consent-backed invite links.",
  },
  {
    step: "04",
    icon: "login",
    title: "Everyone logs in on the web",
    desc: "Admins, managers, and employees sign in via /login and switch between Personal and Org workspaces.",
  },
];

interface RoleTab {
  id: "admin" | "manager" | "employee" | "individual";
  label: string;
  icon: string;
  title: string;
  home: string;
  highlights: string[];
  ctaText: string;
  ctaLink: string;
}

const ROLE_TABS: RoleTab[] = [
  {
    id: "admin",
    label: "Company Admin",
    icon: "admin_panel_settings",
    title: "Run campaigns, configure privacy & issue team logins",
    home: "/admin/dashboard",
    highlights: [
      "Create departments, invite managers, onboard employees & generate credentials",
      "Launch consented email phishing campaigns & review audit logs",
      "Track k-anonymity protected Security Culture & export Org V2 reports",
    ],
    ctaText: "Register a business",
    ctaLink: "/register?tab=organisation",
  },
  {
    id: "manager",
    label: "Dept / Team Manager",
    icon: "supervisor_account",
    title: "Monitor team readiness without breaching personal privacy",
    home: "/team/dashboard",
    highlights: [
      "View team/department readiness levels (Needs focus → Resilient)",
      "Inspect weak knowledge areas with k-anonymity suppression (k ≥ 5)",
      "Track organisational campaign participation & training progress",
    ],
    ctaText: "Sign in as manager",
    ctaLink: "/login",
  },
  {
    id: "employee",
    label: "Business Employee",
    icon: "badge",
    title: "Personal Cybersecurity Twin + transparent org workspace",
    home: "/my/dashboard",
    highlights: [
      "Personal Threat-to-Resilience journeys stay invisible to your employer",
      "See exactly what your org sees on 'What my organisation can see'",
      "Switch smoothly between your Company and Personal workspaces",
    ],
    ctaText: "Sign in as employee",
    ctaLink: "/login",
  },
  {
    id: "individual",
    label: "Individual",
    icon: "person",
    title: "Private learning, threat analysis & guided defence",
    home: "/my/twin",
    highlights: [
      "Check suspicious emails, URLs, SMS, or QR codes anytime",
      "Practise in 26 adaptive sandbox scenarios across 13 threat categories",
      "Use 10 Defense Toolkit utilities & 11 Incident Companion playbooks",
    ],
    ctaText: "Create personal account",
    ctaLink: "/register?tab=individual",
  },
];

const PLATFORM_CAPABILITIES = [
  {
    icon: "route",
    title: "Threat-to-Resilience Engine",
    desc: "Turn any suspicious message or link into a structured 6-stage learning and defence journey.",
  },
  {
    icon: "monitoring",
    title: "Personal Cybersecurity Twin",
    desc: "13 readiness dimensions separating Knowledge, Behaviour, and Practice — transparent & exportable.",
  },
  {
    icon: "science",
    title: "Adaptive Simulation Lab",
    desc: "Sandbox simulations tailored to weak dimensions plus consented corporate email campaigns.",
  },
  {
    icon: "school",
    title: "Learning Center & Certificates",
    desc: "9 structured categories, 4 paths, server-graded checks, and publicly verifiable certificates.",
  },
  {
    icon: "medical_services",
    title: "Incident Companion & Toolkit",
    desc: "11 step-by-step response playbooks, local URL scanner, and client-only password strength education.",
  },
  {
    icon: "diversity_3",
    title: "Security Culture Intelligence",
    desc: "Organisation and department culture metrics with automatic k-anonymity protection.",
  },
];

function delayStyle(ms: number): CSSProperties {
  return { "--cs-delay": `${ms}ms` } as CSSProperties;
}

export default function LandingPage() {
  const [activeStageIdx, setActiveStageIdx] = useState(0);
  const [motionPaused, setMotionPaused] = useState(false);
  const [activeRole, setActiveRole] = useState<RoleTab["id"]>("admin");

  // Auto-advance the interactive hero preview unless paused or user prefers reduced motion.
  useEffect(() => {
    const prefersReduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (motionPaused || prefersReduce) return;
    const id = window.setInterval(() => {
      setActiveStageIdx((i) => (i + 1) % JOURNEY_STAGES.length);
    }, 4200);
    return () => window.clearInterval(id);
  }, [motionPaused]);

  // Progressive fallback for browsers without native CSS animation-timeline: view().
  useEffect(() => {
    const nativeSupported =
      typeof CSS !== "undefined" &&
      CSS.supports("(animation-timeline: view()) and (animation-range: entry)");
    const els = Array.from(document.querySelectorAll<HTMLElement>(".cs-scroll-reveal"));
    if (nativeSupported || els.length === 0) return;

    const prefersReduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduce || typeof IntersectionObserver === "undefined") {
      els.forEach((el) => el.setAttribute("data-reveal", "visible"));
      return;
    }

    els.forEach((el) => el.setAttribute("data-reveal", "hidden"));
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.setAttribute("data-reveal", "visible");
            observer.unobserve(entry.target);
          }
        }
      },
      { threshold: 0.12 },
    );
    els.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  const currentStage = JOURNEY_STAGES[activeStageIdx];
  const currentRole = ROLE_TABS.find((r) => r.id === activeRole) ?? ROLE_TABS[0];

  return (
    <div className="min-h-screen overflow-x-hidden bg-[var(--color-canvas,#F9F9FD)] text-slate-800">
      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#071827]/90 text-white backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <Link to="/" className="group flex items-center gap-2">
            <span className="material-symbols-outlined text-[#7CE7D6] transition-transform duration-300 group-hover:scale-110">
              shield
            </span>
            <span className="text-lg font-bold tracking-tight text-white">CyberShield</span>
          </Link>
          <div className="hidden items-center gap-6 text-sm font-medium text-blue-100/75 md:flex">
            <a href="#for-business" className="transition-colors hover:text-[#7CE7D6]">
              For businesses
            </a>
            <a href="#platform" className="transition-colors hover:text-[#7CE7D6]">
              Platform
            </a>
            <a href="#trust" className="transition-colors hover:text-[#7CE7D6]">
              Trust &amp; scope
            </a>
          </div>
          <nav className="flex flex-wrap items-center gap-2">
            <Link
              to="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-blue-100 transition-colors hover:bg-white/10 hover:text-white"
            >
              Sign in
            </Link>
            <Link
              to="/register?tab=individual"
              className="hidden rounded-lg border border-white/20 px-3.5 py-2 text-sm font-medium text-blue-50 transition-colors hover:border-[#7CE7D6]/60 hover:bg-white/10 sm:inline-block"
            >
              Personal sign up
            </Link>
            <Link
              to="/register?tab=organisation"
              className="rounded-lg bg-[#7CE7D6] px-4 py-2 text-sm font-semibold text-[#071827] shadow-[0_0_24px_rgba(124,231,214,0.18)] transition-all hover:bg-[#a6ffcb] hover:shadow-[0_0_30px_rgba(124,231,214,0.32)]"
            >
              Register business
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero + Live Interactive Journey Preview */}
      <section className="relative overflow-hidden border-b border-white/10 bg-[#071827] text-white">
        <div className="pointer-events-none absolute inset-0 opacity-30 [background-image:linear-gradient(rgba(124,231,214,0.08)_1px,transparent_1px),linear-gradient(90deg,rgba(124,231,214,0.08)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:linear-gradient(to_bottom,black,transparent_82%)]" />
        <div className="pointer-events-none absolute -left-32 top-16 h-96 w-96 rounded-full bg-[#1F4E79]/45 blur-[100px]" />
        <div className="pointer-events-none absolute right-0 top-0 h-[34rem] w-[34rem] rounded-full bg-[#0b5b67]/25 blur-[120px]" />
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 py-14 lg:grid-cols-12 lg:py-20">
          {/* Left hero copy */}
          <div className="lg:col-span-6">
            <div
              className="cs-hero-in inline-flex items-center gap-2 rounded-full border border-[#7CE7D6]/30 bg-[#7CE7D6]/10 px-4 py-1.5 text-xs font-medium text-[#a6ffcb] shadow-[0_0_24px_rgba(124,231,214,0.08)]"
              style={delayStyle(0)}
            >
              <span className="relative flex h-2 w-2" aria-hidden="true">
                <span className="cs-pulse-dot absolute inline-flex h-full w-full rounded-full bg-[#7CE7D6]" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#7CE7D6]" />
              </span>
              AI-Powered Cyber Resilience · Privacy-First · Local Model
            </div>

            <h1
              className="cs-hero-in mt-5 max-w-3xl text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl lg:leading-[1.05]"
              style={delayStyle(80)}
            >
              Beyond awareness. <span className="text-[#7CE7D6]">Towards cyber resilience.</span>
            </h1>

            <p
              className="cs-hero-in mt-4 max-w-xl text-base leading-relaxed text-blue-100/75 sm:text-lg"
              style={delayStyle(160)}
            >
              Learn, understand, anticipate, defend and evolve. Built for businesses running
              consented security culture programmes and individuals protecting themselves online.
            </p>

            <div className="cs-hero-in mt-7 flex flex-wrap gap-3" style={delayStyle(240)}>
              <Link
                to="/register?tab=organisation"
                className="cs-card-spring inline-flex items-center gap-2 rounded-lg bg-[#7CE7D6] px-5 py-3 text-sm font-semibold text-[#071827] shadow-[0_8px_24px_rgba(124,231,214,0.18)] hover:bg-[#a6ffcb]"
              >
                <span className="material-symbols-outlined text-[20px]">business</span>
                Register your business
              </Link>
              <Link
                to="/register?tab=individual"
                className="cs-card-spring inline-flex items-center gap-2 rounded-lg border border-white/20 bg-white/5 px-5 py-3 text-sm font-semibold text-white backdrop-blur-sm hover:border-[#7CE7D6]/60 hover:bg-white/10"
              >
                <span className="material-symbols-outlined text-[20px]">person_add</span>
                Create personal account
              </Link>
              <Link
                to="/login"
                className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-white/5 px-5 py-3 text-sm font-semibold text-blue-100 transition-colors hover:bg-white/10 hover:text-white"
              >
                <span className="material-symbols-outlined text-[20px]">login</span>
                Sign in
              </Link>
            </div>

            <div
              className="cs-hero-in mt-8 grid grid-cols-2 gap-3 border-t border-white/15 pt-6 sm:grid-cols-4"
              style={delayStyle(320)}
            >
              {[
                ["13", "Twin dimensions"],
                ["26+", "Sandbox scenarios"],
                ["11", "Incident playbooks"],
                ["Local", "Zero cloud AI leak"],
              ].map(([stat, label]) => (
                <div key={label}>
                  <div className="font-mono text-xl font-bold text-[#7CE7D6]">{stat}</div>
                  <div className="text-xs text-blue-100/60">{label}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Right interactive live engine preview */}
          <div className="cs-hero-in relative lg:col-span-6" style={delayStyle(180)}>
            <div
              className="cs-float pointer-events-none absolute -top-6 -right-6 -z-10 h-40 w-40 rounded-full bg-[#D4E4FA]/70 blur-2xl"
              aria-hidden="true"
            />
            <div
              className="cs-float pointer-events-none absolute -bottom-8 -left-6 -z-10 h-36 w-36 rounded-full bg-[#E9F1FF] blur-2xl"
              style={delayStyle(800)}
              aria-hidden="true"
            />
            <div className="rounded-2xl border border-white/15 bg-white/[0.08] p-6 shadow-[0_25px_80px_rgba(0,0,0,0.32)] backdrop-blur-xl transition-shadow duration-300 hover:shadow-[0_30px_90px_rgba(0,0,0,0.42)]">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-4">
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[20px] text-[#7CE7D6]">
                    route
                  </span>
                  <span className="text-sm font-semibold text-white">
                    Threat-to-Resilience Engine
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setMotionPaused((p) => !p)}
                  className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-xs font-medium text-blue-100 transition-colors hover:bg-white/15"
                >
                  <span className="material-symbols-outlined text-[14px]">
                    {motionPaused ? "play_arrow" : "pause"}
                  </span>
                  {motionPaused ? "Play preview" : "Pause preview"}
                </button>
              </div>

              {/* 6-Stage clickable pill bar */}
              <div className="mt-4 grid grid-cols-3 gap-1.5 sm:grid-cols-6">
                {JOURNEY_STAGES.map((st, idx) => {
                  const active = idx === activeStageIdx;
                  return (
                    <button
                      key={st.key}
                      type="button"
                      onClick={() => {
                        setActiveStageIdx(idx);
                        setMotionPaused(true);
                      }}
                      className={`rounded-lg px-2 py-1.5 text-center text-xs font-medium transition-all ${
                        active
                          ? "bg-[#1F4E79] text-white shadow-xs"
                          : idx < activeStageIdx
                            ? "bg-[#E9F1FF] text-[#003257]"
                            : "bg-slate-100 text-slate-600 hover:bg-slate-200/70"
                      }`}
                    >
                      <span className="block font-mono text-[10px] opacity-80">{st.num}</span>
                      <span>{st.label}</span>
                    </button>
                  );
                })}
              </div>

              {/* Animated stage card body */}
              <div
                key={currentStage.key}
                className="cs-panel-swap mt-4 rounded-xl border border-slate-200 bg-[var(--color-canvas,#F9F9FD)] p-5"
              >
                <div className="flex items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#E9F1FF] text-[#1F4E79]">
                    <span className="material-symbols-outlined text-[22px]">
                      {currentStage.icon}
                    </span>
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-[#1F4E79]">
                        Stage {currentStage.num} · {currentStage.label}
                      </span>
                      <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-600 border border-slate-200">
                        {currentStage.badge}
                      </span>
                    </div>
                    <h2 className="mt-1.5 text-base font-semibold text-slate-900">
                      {currentStage.headline}
                    </h2>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                      {currentStage.detail}
                    </p>
                  </div>
                </div>

                {/* Live Readiness Bar Preview */}
                <div className="mt-4 rounded-lg border border-slate-200 bg-white p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-600">
                      Illustrative Readiness Index (Twin snapshot)
                    </span>
                    <span className="font-mono font-semibold text-[#1F4E79]">
                      {currentStage.twinScore}/100 · {currentStage.twinLabel}
                    </span>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-[#1F4E79] transition-all duration-700 ease-out"
                      style={{ width: `${currentStage.twinScore}%` }}
                    />
                  </div>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-blue-100/65">
                <span>Every verdict starts an improvement journey, never a dead end.</span>
                <Link to="/register" className="font-semibold text-[#7CE7D6] hover:underline">
                  Try it live →
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* For Businesses: Self-service Registration & Provisioning */}
      <section id="for-business" className="mx-auto max-w-6xl px-6 py-16">
        <div className="cs-scroll-reveal rounded-2xl border border-[var(--border,#D5DAE2)] bg-white p-8 shadow-xs">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1F4E79]">
                For Businesses &amp; Organisations
              </p>
              <h2 className="mt-1 text-2xl font-bold text-[#1F4E79] sm:text-3xl">
                Launch your organisation workspace in 4 steps
              </h2>
              <p className="mt-1.5 max-w-2xl text-sm text-slate-600">
                Register your company with custom policies, add departments, provision managers and
                employees, generate credentials, and let everyone log in via the web portal.
              </p>
            </div>
            <Link
              to="/register?tab=organisation"
              className="cs-card-spring rounded-lg bg-[#1F4E79] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#163a5c]"
            >
              Start business setup →
            </Link>
          </div>

          <div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {BUSINESS_STEPS.map((item) => (
              <div
                key={item.step}
                className="cs-card-spring rounded-xl border border-[var(--border,#D5DAE2)] bg-[var(--color-canvas,#F9F9FD)] p-5 hover:border-[#1F4E79] hover:shadow-md"
              >
                <div className="flex items-center justify-between">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#E9F1FF] text-[#1F4E79]">
                    <span className="material-symbols-outlined text-[20px]">{item.icon}</span>
                  </div>
                  <span className="font-mono text-xs font-semibold text-slate-400">
                    STEP {item.step}
                  </span>
                </div>
                <h3 className="mt-3 text-sm font-semibold text-[#1F4E79]">{item.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>

          {/* Interactive Role Switcher */}
          <div className="mt-8 border-t border-slate-100 pt-7">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-[#1F4E79]">
                Explore each web workspace
              </h3>
              <div className="flex flex-wrap gap-1.5 rounded-xl bg-slate-100 p-1">
                {ROLE_TABS.map((r) => {
                  const selected = r.id === activeRole;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setActiveRole(r.id)}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
                        selected
                          ? "bg-white text-[#1F4E79] shadow-xs"
                          : "text-slate-600 hover:text-[#1F4E79]"
                      }`}
                    >
                      <span className="material-symbols-outlined text-[16px]">{r.icon}</span>
                      {r.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div
              key={currentRole.id}
              className="cs-panel-swap mt-4 flex flex-wrap items-center justify-between gap-6 rounded-xl border border-slate-200 bg-[var(--color-canvas,#F9F9FD)] p-6"
            >
              <div className="max-w-2xl space-y-2">
                <div className="flex items-center gap-2 text-xs font-mono text-slate-500">
                  <span>Portal route: {currentRole.home}</span>
                </div>
                <h4 className="text-lg font-semibold text-[#1F4E79]">{currentRole.title}</h4>
                <ul className="space-y-1.5 text-sm text-slate-600">
                  {currentRole.highlights.map((h) => (
                    <li key={h} className="flex items-start gap-2">
                      <span className="material-symbols-outlined mt-0.5 text-[16px] text-[#1F4E79]">
                        check
                      </span>
                      <span>{h}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Link
                to={currentRole.ctaLink}
                className="cs-card-spring shrink-0 rounded-lg bg-[#1F4E79] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#163a5c]"
              >
                {currentRole.ctaText} →
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Core platform capabilities */}
      <section id="platform" className="mx-auto max-w-6xl px-6 pb-16">
        <div className="cs-scroll-reveal mb-8 text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#1F4E79]">
            Unified Platform
          </p>
          <h2 className="mt-1 text-2xl font-bold text-[#1F4E79] sm:text-3xl">
            Everything inside CyberShield
          </h2>
          <p className="mx-auto mt-2 max-w-xl text-sm text-slate-600">
            One platform connecting threat analysis, personalised education, adaptive practice,
            and privacy-first security culture analytics.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {PLATFORM_CAPABILITIES.map((cap) => (
            <div
              key={cap.title}
              className="cs-scroll-reveal cs-card-spring rounded-xl border border-[var(--border,#D5DAE2)] bg-white p-6 hover:border-[#1F4E79] hover:shadow-md"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#E9F1FF] text-[#1F4E79]">
                <span className="material-symbols-outlined text-[22px]">{cap.icon}</span>
              </div>
              <h3 className="mt-3 text-base font-semibold text-[#1F4E79]">{cap.title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{cap.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* What it is / is not */}
      <section id="trust" className="mx-auto max-w-6xl px-6 pb-16">
        <div className="cs-scroll-reveal grid gap-6 md:grid-cols-2">
          <div className="cs-card-spring rounded-xl border border-green-200 bg-green-50 p-6">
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
          <div className="cs-card-spring rounded-xl border border-red-200 bg-red-50 p-6">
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
        <div className="cs-scroll-reveal flex flex-wrap items-center justify-between gap-6 rounded-2xl bg-[linear-gradient(135deg,#1F4E79_0%,#163a5c_100%)] p-8 text-white shadow-lg">
          <div>
            <h2 className="text-2xl font-bold">Ready to launch your workspace?</h2>
            <p className="mt-1 text-sm text-blue-100">
              Register your business and policies in minutes, or sign in with your company or
              personal credentials.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link
              to="/register?tab=organisation"
              className="cs-card-spring rounded-lg bg-white px-5 py-2.5 text-sm font-semibold text-[#1F4E79] hover:bg-blue-50"
            >
              Register business
            </Link>
            <Link
              to="/login"
              className="cs-card-spring rounded-lg border border-white/60 px-5 py-2.5 text-sm font-semibold text-white hover:bg-white/10"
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
