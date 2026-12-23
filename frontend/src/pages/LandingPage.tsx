import { type CSSProperties, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

interface JourneyStage {
  key: string;
  label: string;
  icon: string;
  headline: string;
  detail: string;
  score: number;
}

const JOURNEY_STAGES: JourneyStage[] = [
  { key: "discover", label: "Discover", icon: "sms", headline: "Bank SMS submitted", detail: "Urgency cue and a lookalike verification domain detected.", score: 62 },
  { key: "analyse", label: "Analyse", icon: "fact_check", headline: "Evidence separated from inference", detail: "Verified indicators are shown before any AI explanation.", score: 64 },
  { key: "teach", label: "Teach", icon: "school", headline: "Targeted lesson unlocked", detail: "A short lesson explains the attack pattern in plain language.", score: 69 },
  { key: "practise", label: "Practise", icon: "science", headline: "Related sandbox drill ready", detail: "A different pretext builds transferable judgement, not memorisation.", score: 74 },
  { key: "defend", label: "Defend", icon: "shield_lock", headline: "Guided response prepared", detail: "The next safest action is clear, without asking for credentials.", score: 76 },
  { key: "improve", label: "Improve", icon: "trending_up", headline: "Cybersecurity Twin updated", detail: "Knowledge, behaviour, and practice evidence move together.", score: 78 },
];

const CAPABILITIES = [
  { icon: "medical_services", eyebrow: "INCIDENT COMPANION", title: "11 guided playbooks when someone actually clicks.", description: "From a fake SSO page to a lost device, people get calm next steps for containment, recovery, and an exportable timeline.", chips: ["Fake login", "Clicked link", "Account takeover"], tone: "teal" },
  { icon: "visibility_off", eyebrow: "PRIVACY BOUNDARY", title: "Personal stays personal. Even at work.", description: "Personal submissions remain private by default. Organisation insights use explicit sharing and k-anonymity suppression.", chips: ["k ≥ 5", "Explicit share grants"], tone: "indigo" },
  { icon: "build", eyebrow: "DEFENSE TOOLKIT", title: "10 tools for the moments that matter.", description: "Analyse a message, inspect a domain, understand MFA, and check password strength without sending the password anywhere.", chips: ["Email + SMS", "Domain / TLS", "Client-side check"], tone: "amber" },
];

const DEMO_STEPS = [
  { number: "01", title: "Suspicious message", detail: "A bank SMS contains an urgency cue and a lookalike verification domain.", icon: "sms", tone: "teal" },
  { number: "02", title: "Evidence verified", detail: "Deterministic checks separate observed indicators from AI inference.", icon: "verified_user", tone: "indigo" },
  { number: "03", title: "Coaching delivered", detail: "A targeted lesson and related practice scenario build transferable judgement.", icon: "school", tone: "amber" },
  { number: "04", title: "Readiness improved", detail: "Evidence updates the personal Twin and privacy-safe organisation view.", icon: "trending_up", tone: "teal" },
];

const FAQS = [
  ["Is this an AI-only security product?", "No. CyberShield uses deterministic technical analysers first. Local AI explains verified evidence and states uncertainty when evidence is missing."],
  ["Can employees keep personal checks private?", "Yes. Personal submissions stay private by default. Organisation visibility uses explicit sharing grants and k-anonymity suppression."],
  ["Can CyberShield be self-hosted?", "Yes. The platform supports a self-hosted deployment model with local Ollama models, so your data boundary can remain inside your infrastructure."],
  ["Does this replace incident responders or security tools?", "No. CyberShield is a learning, assessment, simulation and guidance platform. It does not replace professional responders, EDR, SIEM, or antivirus tools."],
];

function delayStyle(ms: number): CSSProperties {
  return { "--cs-delay": `${ms}ms` } as CSSProperties;
}

function Icon({ name, className = "" }: { name: string; className?: string }) {
  return <span className={`material-symbols-outlined ${className}`} aria-hidden="true">{name}</span>;
}

function SectionLabel({ children }: { children: string }) {
  return <p className="cs-eyebrow flex items-center gap-2 text-[11px] font-bold tracking-[0.2em] text-[#5eead4]"><span className="h-px w-6 bg-current" aria-hidden="true" />{children}</p>;
}

interface Ripple {
  x: number;
  y: number;
  age: number;
}

/**
 * Resonance-inspired lattice field, adapted for the web from OpenCode Android's MIT-licensed
 * ResonanceFieldCells/ResonanceFieldRenderer implementation:
 * https://github.com/anomalyco/opencode-android/tree/dev/feature/settings/src/main/kotlin/ai/opencode/feature/settings/onboarding
 */
function FingerField() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const surface = canvas?.parentElement;
    if (!canvas || !surface) return;

    const context = canvas.getContext("2d");
    if (!context) return;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const pointer = { x: 0.52, y: 0.53 };
    const target = { x: 0.52, y: 0.53 };
    const ripples: Ripple[] = [];
    let width = 0;
    let height = 0;
    let pixelRatio = 1;
    let animationFrame = 0;
    let lastTime = performance.now();
    let hasPointer = false;
    const noise = (x: number, y: number) => {
      const value = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453;
      return value - Math.floor(value);
    };

    const resize = () => {
      const rect = surface.getBoundingClientRect();
      width = Math.max(1, rect.width);
      height = Math.max(1, rect.height);
      pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.floor(width * pixelRatio);
      canvas.height = Math.floor(height * pixelRatio);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    };

    const setPointer = (event: PointerEvent) => {
      const rect = surface.getBoundingClientRect();
      target.x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      target.y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
      hasPointer = true;
    };

    const handlePointerMove = (event: PointerEvent) => setPointer(event);
    const handlePointerDown = (event: PointerEvent) => {
      setPointer(event);
      ripples.push({ x: target.x, y: target.y, age: 0 });
      if (ripples.length > 5) ripples.shift();
    };
    const handlePointerLeave = () => { hasPointer = false; };

    const draw = (time: number) => {
      const delta = Math.min(40, time - lastTime);
      lastTime = time;
      if (!hasPointer && !reducedMotion) {
        target.x = 0.5 + Math.sin(time * 0.00018) * 0.16;
        target.y = 0.52 + Math.cos(time * 0.00015) * 0.12;
      }
      pointer.x += (target.x - pointer.x) * (reducedMotion ? 1 : 0.075);
      pointer.y += (target.y - pointer.y) * (reducedMotion ? 1 : 0.075);

      context.clearRect(0, 0, width, height);
      const spacing = width < 640 ? 5.5 : 8;
      const centerX = pointer.x * width;
      const centerY = pointer.y * height;
      const fieldCenterX = width * 0.5;
      const fieldCenterY = width < 640 ? Math.min(270, height * 0.29) : Math.min(360, height * 0.34);
      const phase = reducedMotion ? 0 : time * 0.0014;
      const radius = Math.min(width * 0.48, height * 0.42);
      const top = Math.max(0, fieldCenterY - radius * 0.86);
      const bottom = Math.min(height, fieldCenterY + radius * 0.92);
      const lineBuckets = Array.from({ length: 7 }, () => new Path2D());

      for (let y = -spacing; y < height + spacing; y += spacing) {
        for (let x = -spacing; x < width + spacing; x += spacing) {
          const centerDx = x - fieldCenterX;
          const centerDy = y - fieldCenterY;
          const centerDistance = Math.hypot(centerDx, centerDy) + 0.001;
          const centerNormalX = centerDx / centerDistance;
          const centerNormalY = centerDy / centerDistance;
          const pointerDx = x - centerX;
          const pointerDy = y - centerY;
          const pointerDistance = Math.hypot(pointerDx, pointerDy) + 0.001;
          const pointerNormalX = pointerDx / pointerDistance;
          const pointerNormalY = pointerDy / pointerDistance;
          const radialMask = 1 - Math.min(1, Math.max(0, (centerDistance - radius * 0.52) / (radius * 0.48)));
          const verticalMask = Math.min(1, Math.max(0, (y - top) / 72)) * Math.min(1, Math.max(0, (bottom - y) / 104));
          const mask = Math.pow(Math.max(0, radialMask), 1.2) * verticalMask;
          if (mask < 0.01) continue;

          const centerEnvelope = Math.exp(-centerDistance / (width < 640 ? 190 : 285));
          const fingerEnvelope = Math.exp(-pointerDistance / (width < 640 ? 106 : 150));
          const grain = noise(Math.round(x / spacing), Math.round(y / spacing));
          const centerPhase = centerDistance * 0.18 - phase * 1.5 + (grain - 0.5) * 0.45;
          const fingerPhase = pointerDistance * 0.17 - phase * 2.7;
          const fingerCrest = Math.pow(Math.max(0, Math.sin(fingerPhase) * 0.5 + 0.5), 2.4);
          let centerWaveX = Math.cos(centerPhase) * centerEnvelope;
          let centerWaveY = Math.sin(centerPhase) * centerEnvelope;
          let fingerWaveX = Math.cos(fingerPhase) * fingerEnvelope;
          let fingerWaveY = Math.sin(fingerPhase) * fingerEnvelope;
          let touchImpact = 0;
          let touchWaveX = 0;
          let touchWaveY = 0;
          for (const ripple of ripples) {
            const rippleRadius = ripple.age * Math.min(width, height) * 0.72;
            const rippleDx = x - ripple.x * width;
            const rippleDy = y - ripple.y * height;
            const rippleDistance = Math.hypot(rippleDx, rippleDy);
            const rippleBand = Math.exp(-Math.abs(rippleDistance - rippleRadius) / (width < 640 ? 13 : 24));
            const rippleStrength = rippleBand * (1 - ripple.age) * 1.2;
            touchImpact += rippleStrength;
            if (rippleDistance > 0.001) {
              touchWaveX += (rippleDx / rippleDistance) * rippleStrength;
              touchWaveY += (rippleDy / rippleDistance) * rippleStrength;
            }
          }
          const waveX = centerWaveX + fingerWaveX * 0.88 + touchWaveX;
          const waveY = centerWaveY + fingerWaveY * 0.88 + touchWaveY;
          const fingerHighlight = fingerEnvelope * (0.16 + fingerCrest * 0.94);
          const waveEnergy = Math.min(1, Math.hypot(waveX, waveY) * 1.08 + fingerHighlight * 0.48 + touchImpact * 0.42);
          const centerWeight = centerEnvelope + 0.001;
          const pointerWeight = fingerEnvelope * 0.88;
          const gradientX = centerNormalX * centerWeight + pointerNormalX * pointerWeight;
          const gradientY = centerNormalY * centerWeight + pointerNormalY * pointerWeight;
          const gradientLength = Math.hypot(gradientX, gradientY) || 1;
          const tangentX = -gradientY / gradientLength;
          const tangentY = gradientX / gradientLength;
          const jitter = (grain - 0.5) * 0.26;
          const lineX = tangentX * Math.cos(jitter) - tangentY * Math.sin(jitter);
          const lineY = tangentY * Math.cos(jitter) + tangentX * Math.sin(jitter);
          const coherence = Math.min(1, Math.hypot(centerWaveX + fingerWaveX, centerWaveY + fingerWaveY) / (centerWeight + pointerWeight));
          const energy = Math.min(1, waveEnergy * (0.78 + 0.22 * coherence));
          const displacement = (Math.sin(centerDistance * 0.11 - phase) * centerEnvelope * 2.5 + Math.sin(fingerPhase) * fingerEnvelope * 11 + touchImpact * 5.5) * mask;
          const drawX = x + centerNormalX * displacement + pointerNormalX * touchImpact * 2.5;
          const drawY = y + centerNormalY * displacement + pointerNormalY * touchImpact * 2.5;
          const halfLength = spacing * (0.04 + 0.42 * Math.pow(energy, 0.78)) * (0.46 + 0.54 * coherence);
          const alpha = Math.min(1, (0.1 + 1.05 * Math.pow(energy, 0.6)) * mask);
          const bucket = Math.min(6, Math.max(0, Math.floor(alpha * 7)));

          lineBuckets[bucket].moveTo(drawX - lineX * halfLength, drawY - lineY * halfLength);
          lineBuckets[bucket].lineTo(drawX + lineX * halfLength, drawY + lineY * halfLength);
        }
      }

      context.lineCap = "round";
      context.lineWidth = width < 640 ? 0.7 : 0.82;
      for (let bucket = 0; bucket < lineBuckets.length; bucket += 1) {
        const intensity = bucket / (lineBuckets.length - 1);
        const red = Math.round(20 + intensity * 48);
        const green = Math.round(126 + intensity * 116);
        const blue = Math.round(108 + intensity * 104);
        const alpha = 0.05 + intensity * 0.78;
        context.strokeStyle = `rgba(${red}, ${green}, ${blue}, ${alpha})`;
        context.stroke(lineBuckets[bucket]);
      }

      for (let index = ripples.length - 1; index >= 0; index -= 1) {
        const ripple = ripples[index];
        ripple.age += delta / 1700;
        if (ripple.age >= 1) {
          ripples.splice(index, 1);
          continue;
        }
      }

      if (!reducedMotion) animationFrame = window.requestAnimationFrame(draw);
    };

    resize();
    surface.addEventListener("pointermove", handlePointerMove, { passive: true });
    surface.addEventListener("pointerdown", handlePointerDown, { passive: true });
    surface.addEventListener("pointerleave", handlePointerLeave, { passive: true });
    window.addEventListener("resize", resize);
    draw(performance.now());

    return () => {
      window.cancelAnimationFrame(animationFrame);
      surface.removeEventListener("pointermove", handlePointerMove);
      surface.removeEventListener("pointerdown", handlePointerDown);
      surface.removeEventListener("pointerleave", handlePointerLeave);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="cs-finger-field" aria-hidden="true" />;
}

function LandingPage() {
  const [activeStageIndex, setActiveStageIndex] = useState(0);
  const [motionPaused, setMotionPaused] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [scrollProgress, setScrollProgress] = useState(0);
  const currentStage = JOURNEY_STAGES[activeStageIndex];

  useEffect(() => {
    const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (motionPaused || prefersReducedMotion) return;
    const timer = window.setInterval(() => setActiveStageIndex((index) => (index + 1) % JOURNEY_STAGES.length), 3600);
    return () => window.clearInterval(timer);
  }, [motionPaused]);

  useEffect(() => {
    const elements = Array.from(document.querySelectorAll<HTMLElement>(".cs-scroll-reveal"));
    if (elements.length === 0) return;
    const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReducedMotion || typeof IntersectionObserver === "undefined") {
      elements.forEach((element) => { element.dataset.reveal = "visible"; });
      return;
    }
    elements.forEach((element) => { element.dataset.reveal = "hidden"; });
    const observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (entry.isIntersecting) {
        (entry.target as HTMLElement).dataset.reveal = "visible";
        observer.unobserve(entry.target);
      }
    }), { threshold: 0.12 });
    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let frame = 0;
    const updateProgress = () => {
      const scrollable = document.documentElement.scrollHeight - window.innerHeight;
      setScrollProgress(scrollable > 0 ? (window.scrollY / scrollable) * 100 : 0);
      frame = 0;
    };
    const handleScroll = () => {
      if (frame === 0) frame = window.requestAnimationFrame(updateProgress);
    };
    updateProgress();
    window.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("resize", handleScroll);
    return () => {
      window.removeEventListener("scroll", handleScroll);
      window.removeEventListener("resize", handleScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div className="cs-site min-h-screen overflow-x-hidden bg-[#06070b] text-[#f8fafc]">
      <header className="cs-site-header sticky top-0 z-50 border-b border-white/[0.08] bg-[#06070b]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-8 lg:px-10">
          <Link to="/" className="group flex items-center gap-2.5" aria-label="CyberShield home"><span className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#2dd4bf]/30 bg-[#2dd4bf]/10 text-[#5eead4] transition-transform duration-300 group-hover:rotate-6"><Icon name="shield" className="text-[19px]" /></span><span className="font-mono text-sm font-semibold tracking-tight text-white">CyberShield<span className="text-[#2dd4bf]">_</span></span></Link>
          <nav className="hidden items-center gap-7 text-xs font-medium text-slate-400 lg:flex" aria-label="Primary navigation"><a className="transition-colors hover:text-white" href="#engine">6-Stage Engine</a><a className="transition-colors hover:text-white" href="#twin">Cybersecurity Twin</a><a className="transition-colors hover:text-white" href="#demo">See it in action</a><a className="transition-colors hover:text-white" href="#deploy">Deploy</a></nav>
          <div className="hidden items-center gap-2 sm:flex"><Link to="/login" className="rounded-lg px-3.5 py-2 text-xs font-semibold text-slate-300 transition-colors hover:bg-white/[0.06] hover:text-white">Sign in</Link><Link to="/register?tab=organisation" className="cs-button-primary rounded-lg px-4 py-2.5 text-xs font-bold">Book a walkthrough <Icon name="arrow_forward" className="ml-1 align-middle text-[15px]" /></Link></div>
          <button type="button" aria-label="Toggle navigation" aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen((open) => !open)} className="rounded-lg border border-white/10 p-2 text-slate-300 sm:hidden"><Icon name={mobileMenuOpen ? "close" : "menu"} className="text-[20px]" /></button>
        </div>
        {mobileMenuOpen && <nav className="border-t border-white/[0.08] px-5 py-4 sm:hidden" aria-label="Mobile navigation"><div className="flex flex-col gap-3 text-sm text-slate-300"><a href="#engine" onClick={() => setMobileMenuOpen(false)}>6-Stage Engine</a><a href="#twin" onClick={() => setMobileMenuOpen(false)}>Cybersecurity Twin</a><a href="#demo" onClick={() => setMobileMenuOpen(false)}>See it in action</a><a href="#deploy" onClick={() => setMobileMenuOpen(false)}>Deploy</a><Link to="/login">Sign in</Link><Link to="/register?tab=organisation" className="cs-button-primary mt-1 w-fit rounded-lg px-4 py-2.5 text-xs font-bold">Book a walkthrough</Link></div></nav>}
      </header>
      <div className="cs-scroll-progress" aria-hidden="true"><span style={{ width: `${scrollProgress}%` }} /></div>

      <main>
        <section className="cs-hero relative overflow-hidden border-b border-white/[0.08]"><FingerField /><div className="pointer-events-none absolute -left-32 top-10 h-96 w-96 rounded-full bg-[#2dd4bf]/10 blur-[120px]" aria-hidden="true" /><div className="pointer-events-none absolute right-0 top-24 h-[32rem] w-[32rem] rounded-full bg-[#818cf8]/10 blur-[140px]" aria-hidden="true" />
          <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-5 py-20 sm:px-8 lg:grid-cols-12 lg:px-10 lg:py-28">
            <div className="lg:col-span-6"><div className="cs-hero-in inline-flex items-center gap-2 rounded-full border border-[#2dd4bf]/25 bg-[#2dd4bf]/[0.08] px-3 py-1.5 font-mono text-[10px] font-medium tracking-wide text-[#99f6e4]" style={delayStyle(0)}><span className="cs-live-dot h-1.5 w-1.5 rounded-full bg-[#5eead4]" aria-hidden="true" />BEYOND AWARENESS · CYBER RESILIENCE PLATFORM</div><h1 className="cs-hero-in mt-7 max-w-2xl text-5xl font-bold leading-[0.98] tracking-[-0.05em] text-white sm:text-6xl lg:text-[5.4rem]" style={delayStyle(80)}>Beyond awareness. <span className="cs-gradient-text">Towards cyber resilience.</span></h1><p className="cs-hero-in mt-7 max-w-xl text-base leading-7 text-slate-400 sm:text-lg" style={delayStyle(160)}>Attacks are inevitable. Make your team unshakeable. CyberShield turns every suspicious moment into a six-stage resilience loop for individuals and organisations.</p><div className="cs-hero-in mt-8 flex flex-wrap items-center gap-3" style={delayStyle(240)}><Link to="/register?tab=organisation" className="cs-button-primary inline-flex items-center rounded-lg px-5 py-3 text-sm font-bold">Book executive demo <Icon name="arrow_forward" className="ml-2 text-[18px]" /></Link><a href="#engine" className="inline-flex items-center rounded-lg border border-white/15 bg-white/[0.03] px-5 py-3 text-sm font-semibold text-white transition-colors hover:border-[#2dd4bf]/50 hover:bg-white/[0.07]">Try live engine <Icon name="play_arrow" className="ml-2 text-[18px] text-[#5eead4]" /></a></div><div className="cs-hero-in mt-12 grid max-w-xl grid-cols-3 gap-4 border-t border-white/10 pt-6" style={delayStyle(320)}><div><div className="font-mono text-2xl font-bold text-[#5eead4]">13</div><div className="mt-1 text-[11px] text-slate-500">Twin dimensions</div></div><div><div className="font-mono text-2xl font-bold text-[#818cf8]">100%</div><div className="mt-1 text-[11px] text-slate-500">Local AI processing</div></div><div><div className="font-mono text-2xl font-bold text-[#f5b747]">11</div><div className="mt-1 text-[11px] text-slate-500">Guided playbooks</div></div></div></div>
            <div id="engine" className="cs-hero-in relative lg:col-span-6" style={delayStyle(180)}><div className="cs-engine-card relative overflow-hidden rounded-2xl border border-white/[0.12] bg-[#0d1017]/90 p-4 shadow-[0_30px_100px_rgba(0,0,0,0.45)] sm:p-6"><div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#2dd4bf] to-transparent opacity-80" aria-hidden="true" /><div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-4"><div className="flex items-center gap-2.5"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#2dd4bf]/10 text-[#5eead4]"><Icon name="radar" className="text-[18px]" /></span><div><p className="text-xs font-bold text-white">Threat-to-Resilience Engine</p><p className="font-mono text-[9px] text-slate-500">LIVE SIMULATION · LOCAL MODEL</p></div></div><button type="button" aria-pressed={motionPaused} onClick={() => setMotionPaused((paused) => !paused)} className="rounded-full border border-white/10 px-2.5 py-1 font-mono text-[10px] text-slate-400 transition-colors hover:border-[#2dd4bf]/40 hover:text-white"><Icon name={motionPaused ? "play_arrow" : "pause"} className="mr-1 align-middle text-[13px]" />{motionPaused ? "Play" : "Pause"}</button></div><div className="mt-5 grid grid-cols-3 gap-1.5 sm:grid-cols-6">{JOURNEY_STAGES.map((stage, index) => <button type="button" key={stage.key} aria-pressed={index === activeStageIndex} onClick={() => { setActiveStageIndex(index); setMotionPaused(true); }} className={`rounded-md px-1 py-2 font-mono text-[9px] transition-all ${index === activeStageIndex ? "bg-[#2dd4bf] font-bold text-[#061015] shadow-[0_0_18px_rgba(45,212,191,0.28)]" : index < activeStageIndex ? "bg-[#2dd4bf]/10 text-[#5eead4]" : "bg-white/[0.04] text-slate-500 hover:bg-white/[0.08] hover:text-slate-300"}`}><span className="block text-[8px] opacity-70">0{index + 1}</span>{stage.label}</button>)}</div><div key={currentStage.key} className="cs-stage-swap mt-5 rounded-xl border border-white/[0.08] bg-[#141824] p-5"><div className="flex items-start gap-3"><span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#2dd4bf]/10 text-[#5eead4]"><Icon name={currentStage.icon} className="text-[21px]" /></span><div className="min-w-0"><p className="font-mono text-[10px] font-bold tracking-wide text-[#5eead4]">0{activeStageIndex + 1} · {currentStage.label.toUpperCase()}</p><h2 className="mt-1.5 text-base font-bold text-white">{currentStage.headline}</h2><p className="mt-1.5 text-sm leading-6 text-slate-400">{currentStage.detail}</p></div></div><div className="mt-5 rounded-lg border border-white/[0.08] bg-[#0d1017] p-3.5"><div className="flex items-center justify-between gap-3 text-[10px]"><span className="font-mono text-slate-500">ILLUSTRATIVE TWIN SNAPSHOT</span><span className="font-mono font-bold text-[#5eead4]">{currentStage.score}/100 · DEVELOPING</span></div><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-gradient-to-r from-[#818cf8] to-[#2dd4bf] transition-[width] duration-700" style={{ width: `${currentStage.score}%` }} /></div></div></div><div className="mt-4 flex items-center justify-between gap-4 font-mono text-[10px] text-slate-500"><span>Every verdict starts an improvement journey.</span><Link to="/register" className="shrink-0 text-[#5eead4] hover:underline">Open engine <Icon name="arrow_forward" className="align-middle text-[13px]" /></Link></div></div></div>
          </div>
        </section>

        <section id="workflow" className="border-y border-white/[0.08] bg-[#0a0d13]"><div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-end"><div><SectionLabel>THE SIX-STAGE ENGINE</SectionLabel><h2 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-5xl">Every incident becomes an opportunity to improve.</h2></div><p className="max-w-xl text-base leading-7 text-slate-400">A real journey does not stop at “phishing”. Follow one suspicious bank message from discovery through evidence, coaching, defence, and a measurable readiness update.</p></div><div className="cs-scroll-reveal mt-12 grid gap-8 lg:grid-cols-[0.9fr_1.1fr]"><div className="relative rounded-2xl border border-white/10 bg-[#0d1017] p-5 sm:p-7"><div className="absolute bottom-10 left-[2.05rem] top-10 w-px bg-gradient-to-b from-[#2dd4bf] via-[#818cf8] to-[#f5b747] opacity-40" aria-hidden="true" />{JOURNEY_STAGES.map((stage, index) => <button key={stage.key} type="button" onClick={() => { setActiveStageIndex(index); setMotionPaused(true); }} aria-pressed={index === activeStageIndex} className={`relative flex w-full items-center gap-4 rounded-xl p-3 text-left transition-colors ${index === activeStageIndex ? "bg-white/[0.08]" : "hover:bg-white/[0.04]"}`}><span className={`z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border font-mono text-[10px] ${index === activeStageIndex ? "border-[#2dd4bf] bg-[#2dd4bf] font-bold text-[#061015]" : "border-white/15 bg-[#0d1017] text-slate-500"}`}>0{index + 1}</span><span><span className={`block text-sm font-bold ${index === activeStageIndex ? "text-white" : "text-slate-400"}`}>{stage.label}</span><span className="mt-0.5 block text-[11px] text-slate-600">{stage.headline}</span></span></button>)}</div><div key={`workflow-${currentStage.key}`} className="cs-stage-swap rounded-2xl border border-[#2dd4bf]/20 bg-[#0d181a] p-6 sm:p-8"><div className="flex items-start justify-between gap-4"><div><p className="font-mono text-[10px] font-bold tracking-[0.18em] text-[#5eead4]">LIVE EXAMPLE · STAGE 0{activeStageIndex + 1}</p><h3 className="mt-4 text-2xl font-bold text-white sm:text-3xl">{currentStage.headline}</h3></div><span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[#2dd4bf]/10 text-[#5eead4]"><Icon name={currentStage.icon} className="text-[25px]" /></span></div><p className="mt-5 max-w-lg text-base leading-7 text-slate-400">{currentStage.detail} This evidence is retained as part of a transparent improvement journey, not a punitive label.</p><div className="mt-10 rounded-xl border border-white/10 bg-[#0d1017] p-4"><div className="flex items-center justify-between gap-3 text-xs"><span className="font-mono text-slate-500">READINESS EVIDENCE</span><span className="font-mono font-bold text-[#5eead4]">{currentStage.score}/100</span></div><div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-gradient-to-r from-[#818cf8] to-[#2dd4bf] transition-[width] duration-700" style={{ width: `${currentStage.score}%` }} /></div><p className="mt-3 text-[11px] leading-5 text-slate-600">Illustrative only. CyberShield does not claim that a score guarantees safety.</p></div><Link to="/register?tab=individual" className="mt-7 inline-flex items-center text-sm font-bold text-[#5eead4] hover:underline">Explore the real journey <Icon name="arrow_forward" className="ml-2 text-[17px]" /></Link></div></div></div></section>

        <section id="why" className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal mb-10 max-w-2xl"><SectionLabel>SIGNATURE DIFFERENCE</SectionLabel><h2 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-5xl">A detection result never ends with a verdict.</h2><p className="mt-5 text-base leading-7 text-slate-400">Most tools say “phishing” and stop. CyberShield turns every check into a personalised lesson, cross-channel drill, and measurable Twin upgrade.</p></div><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"><div className="cs-scroll-reveal cs-bento-card cs-bento-card-large rounded-2xl border border-[#2dd4bf]/20 bg-[#0d181a] p-6 sm:col-span-2 lg:row-span-2"><div className="flex items-center justify-between"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#2dd4bf]/10 text-[#5eead4]"><Icon name="psychology" /></span><span className="cs-tag">13-AXIS TWIN</span></div><h3 className="mt-12 max-w-sm text-2xl font-bold text-white">Personal Cybersecurity Twin</h3><p className="mt-3 max-w-sm text-sm leading-6 text-slate-400">Knowledge, Behaviour, and Practice—measured transparently and coached without shame.</p><div className="mt-10 grid grid-cols-3 gap-2">{["Knowledge", "Behaviour", "Practice"].map((item, index) => <div key={item} className="rounded-lg border border-white/10 bg-black/20 p-3"><div className="font-mono text-lg font-bold text-[#5eead4]">{["78", "64", "52"][index]}</div><div className="mt-1 text-[10px] text-slate-500">{item}</div></div>)}</div></div><div className="cs-scroll-reveal cs-bento-card rounded-2xl border border-[#818cf8]/20 bg-[#111323] p-6"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#818cf8]/10 text-[#a78bfa]"><Icon name="psychology" /></span><h3 className="mt-8 text-xl font-bold text-white">100% local AI</h3><p className="mt-2 text-sm leading-6 text-slate-400">Zero cloud data egress. Explanations run on your deployment’s own model.</p></div><div className="cs-scroll-reveal cs-bento-card rounded-2xl border border-[#f5b747]/20 bg-[#19150c] p-6"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#f5b747]/10 text-[#f5b747]"><Icon name="verified_user" /></span><h3 className="mt-8 text-xl font-bold text-white">Evidence first</h3><p className="mt-2 text-sm leading-6 text-slate-400">Deterministic checks inspect technical signals before AI explains them.</p></div><div className="cs-scroll-reveal cs-bento-card rounded-2xl border border-white/10 bg-[#0d1017] p-6 sm:col-span-2"><div className="flex items-center justify-between"><h3 className="text-xl font-bold text-white">Built for real threats</h3><Icon name="bolt" className="text-[#5eead4]" /></div><div className="mt-6 flex flex-wrap gap-2">{["AI deepfakes", "Invoice fraud", "Lookalike domains", "Urgent WhatsApp", "Voice scams"].map((item) => <span key={item} className="cs-tag">{item}</span>)}</div></div></div></section>

        <section id="twin" className="border-y border-white/[0.08] bg-[#0a0d13]"><div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-end"><div><SectionLabel>YOUR CYBERSECURITY TWIN</SectionLabel><h2 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-5xl">Your evolving security posture, made understandable.</h2></div><p className="max-w-xl text-base leading-7 text-slate-400">The Twin connects what someone knows, how they respond, and what they can practically do. A completed journey adds evidence and points to the next useful practice.</p></div><div className="cs-scroll-reveal mt-12 grid gap-4 lg:grid-cols-[1.05fr_0.95fr]"><div className="rounded-2xl border border-[#2dd4bf]/20 bg-[#0d181a] p-6 sm:p-8"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="font-mono text-[10px] tracking-[0.16em] text-[#5eead4]">ILLUSTRATIVE PROFILE</p><h3 className="mt-2 text-xl font-bold text-white">Improvement after targeted coaching</h3></div><span className="cs-tag">NOT A SECURITY RATING</span></div><div className="mt-8 space-y-6">{[["Knowledge", "Understanding phishing indicators", 78, "#2dd4bf"], ["Behaviour", "Response to suspicious messages", 64, "#818cf8"], ["Practice", "Ability to verify suspicious links", 52, "#f5b747"]].map(([label, detail, value, color]) => <div key={label as string}><div className="flex items-end justify-between gap-3"><div><p className="text-sm font-bold text-white">{label}</p><p className="mt-1 text-xs text-slate-500">{detail}</p></div><span className="font-mono text-sm font-bold" style={{ color: color as string }}>{value}/100</span></div><div className="mt-3 h-2 rounded-full bg-white/[0.08]"><div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${value}%`, background: color as string }} /></div></div>)}</div><p className="mt-8 border-t border-white/[0.08] pt-4 text-[11px] leading-5 text-slate-600">Example values shown for explanation only. The product reports evidence and trends from completed learning, practice, and journeys.</p></div><div className="rounded-2xl border border-white/10 bg-[#0d1017] p-6 sm:p-8"><div className="flex items-center gap-3"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#818cf8]/10 text-[#a78bfa]"><Icon name="timeline" /></span><div><p className="font-mono text-[10px] tracking-[0.16em] text-slate-500">WHAT CHANGES</p><h3 className="mt-1 text-xl font-bold text-white">An incident becomes useful evidence.</h3></div></div><div className="mt-8 space-y-5">{[["Before", "Suspicious bank SMS", "Observed indicators recorded"], ["During", "Targeted lesson + drill", "Knowledge and behaviour practised"], ["After", "Twin evidence appended", "Next practice becomes visible"]].map(([phase, title, detail], index) => <div key={phase} className="flex gap-4"><span className="font-mono text-[10px] text-[#5eead4]">0{index + 1}</span><div><p className="text-sm font-bold text-white">{title}</p><p className="mt-1 text-xs leading-5 text-slate-500">{detail}</p></div></div>)}</div><Link to="/register?tab=individual" className="mt-8 inline-flex items-center text-sm font-bold text-[#5eead4] hover:underline">Build your personal Twin <Icon name="arrow_forward" className="ml-2 text-[17px]" /></Link></div></div></div></section>

        <section className="border-y border-white/[0.08] bg-[#0a0d13]"><div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal mb-10 flex flex-wrap items-end justify-between gap-5"><div><SectionLabel>THE PLATFORM</SectionLabel><h2 className="mt-5 text-3xl font-bold text-white sm:text-5xl">Security culture that feels human.</h2></div><p className="max-w-md text-sm leading-6 text-slate-400">The tools people reach for when the pressure is real—not another checkbox course nobody remembers.</p></div><div className="grid gap-4 lg:grid-cols-3">{CAPABILITIES.map((item, index) => <article key={item.title} className={`cs-scroll-reveal cs-capability cs-capability-${item.tone} rounded-2xl border p-6 sm:p-7`} style={delayStyle(index * 80)}><div className="flex items-center justify-between"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/[0.07]"><Icon name={item.icon} /></span><span className="font-mono text-[10px] tracking-[0.15em] text-slate-500">0{index + 1}</span></div><p className="mt-8 font-mono text-[10px] font-bold tracking-[0.16em] text-slate-500">{item.eyebrow}</p><h3 className="mt-3 text-2xl font-bold leading-tight text-white">{item.title}</h3><p className="mt-4 text-sm leading-6 text-slate-400">{item.description}</p><div className="mt-7 flex flex-wrap gap-2">{item.chips.map((chip) => <span key={chip} className="cs-tag">{chip}</span>)}</div></article>)}</div></div></section>

        <section id="demo" className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal flex flex-wrap items-end justify-between gap-6"><div><SectionLabel>SEE CYBERSHIELD IN ACTION</SectionLabel><h2 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-5xl">A real product workflow, not a promise.</h2></div><p className="max-w-md text-sm leading-6 text-slate-400">Explore the same product surfaces your users will work with. Sign in or create a personal account to run the live tools.</p></div><div className="mt-10 grid gap-4 lg:grid-cols-3">{DEMO_STEPS.slice(0, 3).map((step) => <article key={step.number} className={`cs-scroll-reveal cs-capability cs-capability-${step.tone} rounded-2xl border p-6 sm:p-7`}><div className="flex items-center justify-between"><span className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/[0.07] text-[#5eead4]"><Icon name={step.icon} /></span><span className="font-mono text-[10px] text-slate-500">{step.number}</span></div><h3 className="mt-8 text-xl font-bold text-white">{step.title}</h3><p className="mt-3 text-sm leading-6 text-slate-400">{step.detail}</p><Link to={step.number === "01" ? "/register?tab=individual" : "/login"} className="mt-7 inline-flex items-center text-xs font-bold text-[#5eead4] hover:underline">Open live workspace <Icon name="arrow_forward" className="ml-2 text-[15px]" /></Link></article>)}</div></section>

        <section className="mx-auto grid max-w-7xl gap-12 px-5 py-20 sm:px-8 lg:grid-cols-12 lg:px-10 lg:py-28"><div className="cs-scroll-reveal lg:col-span-5"><SectionLabel>13-AXIS PERSONAL &amp; ORG TWIN</SectionLabel><h2 className="mt-5 text-3xl font-bold tracking-tight text-white sm:text-5xl">Readiness bands that coach people—never shame them.</h2><p className="mt-5 text-base leading-7 text-slate-400">Forget punitive “High Risk” labels. CyberShield shows teams exactly what to practise next while protecting the person behind the evidence.</p><Link to="/register?tab=organisation" className="mt-8 inline-flex items-center text-sm font-bold text-[#5eead4] hover:underline">Explore organisation readiness <Icon name="arrow_forward" className="ml-2 text-[17px]" /></Link></div><div className="cs-scroll-reveal rounded-2xl border border-white/10 bg-[#0d1017] p-5 sm:p-7 lg:col-span-7"><div className="flex items-center justify-between border-b border-white/[0.08] pb-4"><div><p className="font-mono text-[10px] text-slate-500">DEPARTMENT READINESS</p><p className="mt-1 text-sm font-bold text-white">Illustrative organisation view</p></div><span className="cs-tag">k ≥ 5 ACTIVE</span></div><div className="mt-6 space-y-5">{[["Engineering", "Strong", 84, "#2dd4bf"], ["Finance", "Building", 58, "#f5b747"], ["Operations", "Developing", 71, "#818cf8"], ["Legal", "Suppressed", 0, "#64748b"]].map(([name, band, value, color]) => <div key={name as string}><div className="flex items-center justify-between gap-3 text-xs"><span className="font-medium text-slate-300">{name}</span><span className="font-mono" style={{ color: color as string }}>{band}{value ? ` · ${value}` : ""}</span></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-white/[0.07]"><div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${value}%`, background: color as string }} /></div></div>)}</div><p className="mt-6 border-t border-white/[0.08] pt-4 text-[10px] leading-5 text-slate-600">Illustrative readiness index based on training and practice. It is not a verified security rating.</p></div></section>

        <section className="border-t border-white/[0.08] bg-[#0a0d13]"><div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal mb-10 max-w-2xl"><SectionLabel>WHY CYBERSHIELD</SectionLabel><h2 className="mt-5 text-3xl font-bold text-white sm:text-5xl">Traditional awareness stops at detection. CyberShield focuses on what happens next.</h2><p className="mt-5 text-sm leading-6 text-slate-400">This is a product-positioning comparison, not a claim that every other platform lacks a capability.</p></div><div className="cs-scroll-reveal overflow-x-auto rounded-2xl border border-white/10 bg-[#0d1017]"><table className="min-w-[680px] w-full border-collapse text-left text-sm"><thead><tr className="border-b border-white/10 text-xs text-slate-500"><th className="p-5 font-mono font-normal">CAPABILITY</th><th className="p-5 font-mono font-normal">TRADITIONAL AWARENESS</th><th className="p-5 font-mono font-normal text-[#5eead4]">CYBERSHIELD VISION</th></tr></thead><tbody>{[["Phishing simulation", "Common", "Yes"], ["Incident explanation", "Varies", "Evidence-first"], ["Personalised learning", "Often limited", "Journey-linked"], ["Knowledge measurement", "Common", "Yes"], ["Behaviour + practice", "Varies", "Yes"], ["Evolving personal profile", "Not typical", "Cybersecurity Twin"], ["Organisational readiness", "Varies", "Integrated"], ["Self-hosted AI", "Varies", "Supported model"]].map(([capability, traditional, cyber]) => <tr key={capability} className="border-b border-white/[0.06] last:border-0"><td className="p-5 font-medium text-slate-300">{capability}</td><td className="p-5 text-slate-500">{traditional}</td><td className="p-5 font-semibold text-[#99f6e4]">{cyber}</td></tr>)}</tbody></table></div></div></section>

        <section id="deploy" className="border-t border-white/[0.08] bg-[#0a0d13]"><div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal mb-10 max-w-xl"><SectionLabel>DEPLOY CYBERSHIELD</SectionLabel><h2 className="mt-5 text-3xl font-bold text-white sm:text-5xl">Built for individuals. Ready for enterprise.</h2><p className="mt-5 text-base leading-7 text-slate-400">Start with a 14-day team pilot or deploy Sovereign Self-Hosted on your own Linux VPC with local Ollama models.</p></div><div className="grid gap-4 md:grid-cols-3"><div className="cs-scroll-reveal rounded-2xl border border-[#2dd4bf]/25 bg-[#0d181a] p-6"><p className="font-mono text-[10px] tracking-[0.16em] text-[#5eead4]">GROWTH TEAM PILOT</p><h3 className="mt-4 text-xl font-bold text-white">14-day pilot</h3><p className="mt-2 text-sm text-slate-400">Up to 100 seats · 13 scenario categories &amp; Learning Center.</p></div><div className="cs-scroll-reveal rounded-2xl border border-[#818cf8]/25 bg-[#111323] p-6"><p className="font-mono text-[10px] tracking-[0.16em] text-[#a78bfa]">ENTERPRISE</p><h3 className="mt-4 text-xl font-bold text-white">Culture intelligence</h3><p className="mt-2 text-sm text-slate-400">Department insights, campaigns, audit logs, and k-anonymity protection.</p></div><div className="cs-scroll-reveal rounded-2xl border border-[#f5b747]/25 bg-[#19150c] p-6"><p className="font-mono text-[10px] tracking-[0.16em] text-[#f5b747]">SOVEREIGN</p><h3 className="mt-4 text-xl font-bold text-white">Self-hosted AI</h3><p className="mt-2 text-sm text-slate-400">Your VPC, your model, your data boundary. No forced cloud dependency.</p></div></div></div></section>

        <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal grid gap-10 lg:grid-cols-[0.75fr_1.25fr]"><div><SectionLabel>FAQ</SectionLabel><h2 className="mt-5 text-3xl font-bold text-white sm:text-5xl">Everything you need to know.</h2><p className="mt-5 text-sm leading-6 text-slate-400">Straight answers about privacy, AI, deployment, and scope.</p></div><div className="divide-y divide-white/10 rounded-2xl border border-white/10 bg-[#0d1017] px-5">{FAQS.map(([question, answer]) => <details key={question} className="group py-5"><summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-bold text-white"><span>{question}</span><Icon name="add" className="text-[#5eead4] transition-transform duration-200 group-open:rotate-45" /></summary><p className="mt-3 max-w-2xl text-sm leading-6 text-slate-400">{answer}</p></details>)}</div></div></section>

        <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-10 lg:py-28"><div className="cs-scroll-reveal relative overflow-hidden rounded-3xl border border-[#2dd4bf]/25 bg-gradient-to-br from-[#0d181a] via-[#0d1017] to-[#111323] p-8 sm:p-12"><div className="pointer-events-none absolute -right-20 -top-24 h-80 w-80 rounded-full bg-[#2dd4bf]/10 blur-[90px]" aria-hidden="true" /><div className="relative flex flex-wrap items-end justify-between gap-8"><div><SectionLabel>TAKE THE NEXT STEP</SectionLabel><h2 className="mt-5 max-w-2xl text-3xl font-bold text-white sm:text-5xl">Ready to make your team unshakeable?</h2><p className="mt-4 max-w-xl text-sm leading-6 text-slate-400">See how CyberShield turns awareness into measurable resilience in a 15-minute walkthrough.</p></div><div className="flex flex-wrap gap-3"><Link to="/register?tab=organisation" className="cs-button-primary inline-flex items-center rounded-lg px-5 py-3 text-sm font-bold">Book a 15-minute walkthrough <Icon name="arrow_forward" className="ml-2 text-[18px]" /></Link><Link to="/register?tab=individual" className="inline-flex items-center rounded-lg border border-white/15 px-5 py-3 text-sm font-semibold text-white hover:bg-white/[0.06]">Try as an individual</Link></div></div></div></section>
      </main>

      <footer className="border-t border-white/[0.08] bg-[#06070b]"><div className="mx-auto grid max-w-7xl gap-8 px-5 py-10 sm:px-8 md:grid-cols-[1.5fr_1fr_1fr_1fr] lg:px-10"><div><div className="flex items-center gap-2"><span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#2dd4bf]/10 text-[#5eead4]"><Icon name="shield" className="text-[17px]" /></span><span className="font-mono text-sm font-semibold text-white">CyberShield<span className="text-[#2dd4bf]">_</span></span></div><p className="mt-4 max-w-xs text-xs leading-5 text-slate-600">A continuous cyber resilience platform for people and organisations.</p></div><div><p className="font-mono text-[10px] tracking-[0.16em] text-slate-500">PRODUCT</p><div className="mt-4 flex flex-col gap-3 text-xs text-slate-500"><a href="#workflow" className="hover:text-white">Six-stage engine</a><a href="#twin" className="hover:text-white">Cybersecurity Twin</a><a href="#demo" className="hover:text-white">See it in action</a></div></div><div><p className="font-mono text-[10px] tracking-[0.16em] text-slate-500">GET STARTED</p><div className="mt-4 flex flex-col gap-3 text-xs text-slate-500"><Link to="/login" className="hover:text-white">Sign in</Link><Link to="/register?tab=organisation" className="hover:text-white">Business sign up</Link><Link to="/register?tab=individual" className="hover:text-white">Personal sign up</Link></div></div><div><p className="font-mono text-[10px] tracking-[0.16em] text-slate-500">SCOPE</p><p className="mt-4 text-xs leading-5 text-slate-600">Guidance and learning only. Not antivirus, EDR/XDR, SIEM, or a replacement for professional incident responders.</p></div></div><div className="border-t border-white/[0.08]"><div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-8 lg:px-10"><span className="font-mono text-[10px] text-slate-600">CYBERSHIELD · BEYOND AWARENESS. TOWARDS CYBER RESILIENCE.</span><span className="text-[10px] text-slate-700">Product showcase · FYP build</span></div></div></footer>
    </div>
  );
}

export default LandingPage;
