# CyberShield — Architecture

**Version:** 1.0 · **Date:** 2026-12-09 · **Spec:** `2_Build_Prompts/CyberShield_Master_Build_Prompt_Extended.md`

## 1. System overview

CyberShield is a multi-tenant cybersecurity awareness platform: authorised phishing simulations → explainable risk scores → adaptive training → evidence reports. All AI runs locally (spec rule 7); no company data leaves the machine.

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser (React 19 + Vite + Tailwind v4)          Port 5173     │
│  W-01..W-34 screens · TanStack Query · axios                    │
└──────────────────────────────┬──────────────────────────────────┘
                               │ REST /api/v1 (JWT bearer)
┌──────────────────────────────▼──────────────────────────────────┐
│  FastAPI (Python 3.12)                            Port 8001     │
│  Routers: auth, admin, campaigns, ai, url_scans,   │
│  browser, reports, notifications, audit, settings, assistant    │
│  Public (no prefix): /s/{token} sim pages, /learn, /report      │
└───────┬──────────────────┬──────────────────┬───────────────────┘
        │                  │                  │
┌───────▼──────┐  ┌────────▼────────┐  ┌──────▼──────────────────┐
│ PostgreSQL 16│  │ Redis 8         │  │ Local LLM (OpenAI-compat)│
│ + pgvector   │  │ (Celery broker, │  │ :1230 chat, :1231 embed  │
│ 26 tables    │  │  rate limits)   │  │ fallback: 15 templates   │
└──────────────┘  └────────┬────────┘  └─────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│  Celery workers + beat                    Mailpit (dev SMTP)    │
│  delivery (50-row batches), risk,         :1025 SMTP / :8025 UI │
│  training reminders, RAG ingest                                  │
└──────────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────────┐
│  Browser extension (MV3, TypeScript + Vite)                     │
│  Consent gate → salted domain hash → verdict → warning page     │
│  Event batching (30 s / 10 events) → /api/v1/browser/events     │
└──────────────────────────────────────────────────────────────────┘
```

## 2. Backend layout (`backend/app/`)

| Package | Responsibility |
|---|---|
| `api/public.py`, `api/public_training.py` | Token-authed sim landing, fake login, learning, quiz (server-rendered Jinja2; the token *is* the authorisation) |
| `api/v1/` | Authenticated REST: auth, admin (org), campaigns, ai, url_scans, browser, reports, notifications, audit, settings, assistant |
| `core/` | config (pydantic-settings), db (async engine/session), security (Argon2id + JWT), crypto (AES-256-GCM), logging (structlog), mailer |
| `models/` | 26 SQLAlchemy 2 models; every company-owned table carries `company_id` (TenantMixin) |
| `repositories/` | Tenant-scoped data access; base repo filters by `company_id`, manager-scoped repos add department/team filters |
| `services/` | Business logic: auth, org, csv_import, campaign, sanitizer (bleach), tracking, launch, delivery, events, public_sim, risk_hook, notifications, browser, url_scan, settings_svc, retention, assignment |
| `risk/` | **Pure deterministic math** (spec rule 7): 9 weighted dimensions, decay, recurrence, tiers, flags — never calls an LLM |
| `urlscan/` | Rule-based URL analyser: normalizer → features → allow/deny lists → SSRF guard → verdict bands |
| `rag/` | Embeddings (768-d, hashed fallback), chunking ingest, pgvector top-k retrieval filtered by company, refusal classifier, cited answers |
| `llm/` | Local LLM client + prompt templates + email generator; any failure ⇒ template fallback (`fallback_used=true`) |
| `reports/` | 8 report types; WeasyPrint PDF when importable, else HTML + banner; CSV/JSON always; every export audited |
| `tasks/` | Celery: delivery, risk, training, rag |

## 3. Data model highlights

- **Tenancy:** `company_id` on every company table; unique `(company_id, email)` for users; cross-tenant access returns **404** (never 403 — avoids existence leaks).
- **Append-only:** `security_events`, `risk_score_history`, `training_attempts`, `audit_logs`, `llm_call_logs`, `browser_events`.
- **Privacy by construction:** tracking tokens stored as SHA-256 hash + 8-char prefix (raw token only in the email link); original simulation URLs encrypted AES-256-GCM; IPs stored as salted hashes; the simulated sign-in page **never** stores typed values — only `{form_submitted: true}`.
- **pgvector:** `document_embeddings.embedding Vector(768)` with cosine (`<=>`) retrieval, filtered by `company_id` in SQL.

## 4. Risk engine (Part H, `app/risk/`)

Nine weighted dimensions (sum 100): link_verification 20, credential_hygiene 20, attachment_safety 10, urgency_resistance 10, authority_resistance 10, warning_compliance 10, threat_reporting 10, safe_browsing 5, training_engagement 5.

- Effects: clicked −12, credential_form_submitted −18, attachment_opened −16, qr_opened −12, warning_ignored −10, threat_reported +8, safe_decision +4, training_completed +5, quiz_passed +5, quiz_failed −2, no_risky_interaction +2 (does not stack with positive events in the same dimension).
- Decay half-lives: 120 d negative / 180 d positive. Recurrence multipliers 1.00/1.15/1.30/1.50 over a 90-day window.
- Tiers: Critical 0–34, High Risk 35–49, At Risk 50–64, Developing 65–79, Aware 80–100. Confidence bands by event count (≤1 Low, ≤4 Medium, ≥5 High). Base score 85. `calculation_version = v1`.

## 5. Frontend (`frontend/src/`)

React 19 + Vite + TypeScript + Tailwind v4 (CSS-first `@theme`) + TanStack Query + react-router 7. `lib/api.ts` is a single axios instance with single-flight token refresh. `ROLE_HOME` maps the 5 roles to landing routes; route guards redirect unauthenticated users to `/login`. Design tokens: navy `#1F4E79`, canvas `#F9F9FD`, risk colours per tier.

## 6. Extension (`extension/`)

Manifest V3. Permissions: `storage`, `alarms` only. Flow: popup consent gate (enrolment stores salt client-side) → content script computes `SHA-256(salt + registrableDomain)` via Web Crypto (path/query never affect the hash — spec rule 7) → background service worker queries verdict by hash → W-30 warning page with Go back / Continue / Report / Pause. Events batched every 30 s or 10 events; the server additionally rejects any payload containing URL-like field names.

## 7. Security architecture (see SECURITY.md for the STRIDE table)

Argon2id (memory 65536, time 2, parallelism 1) · JWT access 15 min / refresh 7 d · lockout 5 failures / 15 min · slowapi rate limits (login 5/15 min, assistant 30/h, public landing 60/h, report 20/h, url scans 20/h/user) · CSP `frame-ancestors 'none'` + `script-src 'self'` · Permissions-Policy · CORS allowlist from env · bleach sanitiser that **raises** on forbidden tags (`<form>`, `<script>`, `<iframe>`) · SSRF guard (private-IP block, 5 redirects, 10 s timeout, 2 MB cap) · secrets from env only.

## 8. Deployment

Dev: native Homebrew stack (no Docker — spec §3), `scripts/setup.sh` + `scripts/dev.sh`. Prod: one Linux host — `scripts/prod/` ships systemd units (api, worker, beat) and a Caddyfile (auto-HTTPS, security headers, reverse proxy to 8000 + static frontend).