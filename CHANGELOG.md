# CHANGELOG.md — CyberShield Native Build

> Append one entry per milestone or significant change. Format: `## [M16] 2026-12-09 — Hardening, E2E, documentation, production scripts

### Added
- **M16a** (commit `ad19523`): security hardening suite — 10-section test file covering password storage (Argon2id), tenant isolation, role escalation, security headers (CSP frame-ancestors 'none', script-src 'self'), rate limiting (login 5/15min, assistant 30/h, public landing 60/h, report 20/h), SSRF, XSS (bleach raises on forbidden tags), token security, audit immutability, secrets hygiene. 40 passed + 2 skipped.
- **M16b** (commit `8e1b238`): Playwright E2E suite — full 10-minute demo flow (admin login → org → campaign → launch → Mailpit → tracking link → risk → report export+download → audit → notifications). Rate-limiter guard (test.skip on 429). Wired reports/notifications/audit/settings/assistant routers into main.py (were defined but never included). Fixed campaigns.py + ai.py dict-style user access → UserAccount attributes. Added GET /admin/departments. Vite /api proxy. Seed.py real Argon2id hash.
- **M16c**: full documentation set — ARCHITECTURE.md, SECURITY.md (STRIDE table), ETHICS.md, TEST_REPORT.md (real numbers from actual runs), THIRD_PARTY.md (dependency families + licences + attribution + originality statement), USER_GUIDE_{admin,team_manager,department_manager,employee}.md, demo-script.md (10-minute walkthrough), URL_VALIDATION.md (pending dataset run). scripts/check.sh upgraded to full gate: ruff + mypy + bandit + pytest (coverage ≥85%) + frontend tsc/vitest/build + extension tsc/vitest/build; optional RUN_AUDIT=1 (pip-audit, npm audit) and RUN_E2E=1 (Playwright).

### Changed
- progress.md updated: M8–M16 marked complete with commit SHAs; next task = P2-1.
- README.md documentation section expanded with all doc links.

### Fixed
- main.py: reports/notifications/audit/settings/assistant routers were imported but never registered — E2E got 404s. Now included.
- campaigns.py: removed 501 stub dependency; real get_current_user (UserAccount) wired in.
- ai.py: removed fake lambda auth dependency; real get_current_user wired in.
- assistant.py: added Request arg required by slowapi limiter decorator.
- admin.py: added GET /admin/departments (was POST-only).
- vitest.config.ts: excluded e2e/** from vitest run (Playwright specs were being picked up).

## [M15] 2026-12-09 — Reports, audit, notifications, settings, retention

### Added
- ReportGenerator: 8 report types (organisation, department, team, training-completion, risk-distribution, trend, policy-compliance, executive summary). PDF via WeasyPrint when importable, else HTML with fallback banner; CSV/JSON always. Every export audited (AC1).
- CompanySettings versioned table (Alembic `3daa86854f16`); retention_days ge=30 bound.
- Retention service: audit logs never deleted (7-year regulatory keep); LLM logs 90 d; security_events/url_scans/llm_call_logs expired per company retention_days.
- Notifications service + API (campaign_completed, high_risk_employee, overdue_training, report_ready, policy_changed, training_assigned, campaign_approved/rejected).
- Audit API: list with filters, plain-text export.
- Settings API: get/update/history.
- Frontend: NotificationsPage, ReportsPage, SettingsPage, AuditLogsPage, RiskPolicyPage, CampaignPolicyPage + routes.
- 14 integration tests (test_m15_reports_settings.py).

## [M14] 2026-12-09 — RAG assistant

### Added
- app/rag/: embeddings (768-d, nomic-embed-text at :1231, deterministic hashed fallback flagged), ingest (chunk ~800/100 overlap), retriever (top-5 cosine via pgvector < > filtered by company_id in SQL), assistant (refusal classifier before LLM call, citations [1][2]).
- API: POST /assistant/chat, POST /assistant/ingest.
- Frontend: AssistantPage (W-23) with chat + cited-sources panel.
- 29 unit tests + integration tests (refusals, citations, cross-tenant isolation, fallback-embedding retrieval, ingest idempotency).

## [M13] 2026-12-09 — Browser extension MV3

### Added
- extension/: Manifest V3 (permissions: storage, alarms; host: <all_urls>), TypeScript + Vite build.
- Client-side salted registrable-domain hash (Web Crypto SHA-256; path/query never affect hash — spec rule 7).
- Service worker: 30 s alarm, 10-event batch, verdict queries by domain hash only.
- Content script + warning page (W-30): Go back / Continue / Report / Pause.
- Popup: enrolment consent gate.
- Backend: app/services/browser.py (compute_domain_hash), app/api/v1/browser.py (enrol/policy/verdict/events). Server rejects any payload containing URL-like field names.
- 26 integration + privacy tests; 7 vitest tests; tsc clean; vite build → flat dist matching manifest.

## [M12] 2026-12-09 — URL analyser

### Added
- app/urlscan/: normalizer, features, allow/deny lists, SSRF guard (private-IP block, 5 redirects, 10 s timeout, 2 MB cap), verdict bands (Safe 0–20 / Low 21–40 / Suspicious 41–60 / High 61–80 / Malicious 81–100).
- app/core/crypto.py: AES-256-GCM URL encryption (URL_ENCRYPTION_KEY).
- app/services/url_scan.py: 20 scans/user/hour rate limit; safe_fetch_enabled=false by default (AC3).
- scripts/validate_urlscan.py: computes all metrics from the real dataset file; exits with instructions if absent. NO hardcoded numbers.
- 37 urlscan unit tests + integration tests.

## [M11] 2026-12-09 — Adaptive training

### Added
- Public training routes + lesson/quiz/quiz-result templates (token-authed, no /api/v1 prefix).
- Weakness→module mapping, max 3 active assignments, quizzes (80% pass mark).
- Beat reminder task: due_at <= now + 3 days in ASSIGNED/IN_PROGRESS.
- EventSource.TRAINING_LINK for training-page events.

## [M10] 2026-12-09 — Risk engine

### Added
- app/risk/: pure deterministic math (spec rule 7 — never calls an LLM). 9 weighted dimensions (sum 100), effects (clicked −12, credential_form_submitted −18, etc.), decay half-lives (120 d negative / 180 d positive), recurrence multipliers (1.00/1.15/1.30/1.50 over 90 d), tiers (Critical 0–34 / High 35–49 / At Risk 50–64 / Developing 65–79 / Aware 80–100), confidence bands, base score 85, calculation_version=v1.
- Notifications service + risk task.
- 22 unit tests.

## [M9] 2026-12-09 — Tracking & simulated pages

### Added
- Tracking tokens: secrets.token_urlsafe(16), SHA-256 hash + 8-char prefix stored; raw token only in email link.
- Public sim routes (no /api/v1 prefix — token IS the authorisation): landing, fake login, learning, report. Server-rendered Jinja2.
- Simulated sign-in NEVER sends or stores typed values — only {form_submitted: true} (spec rule 4).
- Invalid/expired tokens → neutral page, nothing recorded (UC-19 2a).
- Event store with 5 s dedupe window; latency cap 60 s.
- 10 integration tests.

## [M8] 2026-12-09 — Launch & delivery

### Added
- Authorise+launch gate: mandatory checkbox, audited with actor/time/version (spec rule 3).
- Celery app (redis broker, Asia/Karachi TZ, task_always_eager when CELERY_EAGER=true).
- Email templates with SIMULATION banner (spec rule 10).
- Delivery task: idempotent, 50-row batches, commits every 50 targets.
- MailpitSender (dev) / StubSender (tests).

## [M1] YYYY-MM-DD` then `### Added`, `### Changed`, `### Fixed`.

## [M1] 2026-12-09 — Foundation (in progress)

### Added
- Git repository initialized (branch `main`)
- State files: AGENT.md, progress.md, changes.md, DECISIONS.md, CHANGELOG.md
- README.md with quick start and project structure
- .gitignore (Python, Node, DB, env, IDE, OS, logs, secrets, build artifacts)

### In progress
- Backend skeleton (FastAPI app factory, config, logging, errors, health/ready)
- Native setup scripts (setup.sh, dev.sh, prod/)
- Quality gate script + CI

### TODO (M1 completion)
- `scripts/setup.sh` verified end-to-end on this machine
- `scripts/dev.sh` starts all processes
- Health/ready endpoints tested and curl-verified
- `scripts/check.sh` green on skeleton
- `.github/workflows/ci.yml`