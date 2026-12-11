# MIGRATION_AUDIT.md — CyberShield direction-update audit (N0)

Date: 2026-12-11
Scope: audit of the existing repo against the direction update
(`2_Build_Prompts/CyberShield_Direction_Update_Prompt.md`). Docs only — no feature code in N0.

---

## 1. Current structure

```
PROJECT/
  backend/            FastAPI + SQLAlchemy 2 (async) + Celery + Alembic
    app/
      api/            public.py, public_training.py (token links), v1/ (16 routers)
      core/           config, db, security, deps
      models/         28 tables (SQLAlchemy 2 Mapped[])
      risk/           deterministic 9-dimension engine + constants
      services/       campaign, tracking, training, assignment, llm, rag, urlscan,
                      reports, eligibility, notifications, audit
      tasks/          celery (email delivery, reminders, risk recalc)
      templates/      Jinja2: simulated phishing pages, training player, emails
    scripts/          seed.py, training_content.py
    tests/            26 files, 338 passed / 2 skipped baseline
    migrations/       Alembic
  frontend/           React 19 + Vite + Tailwind + React Router 7 + TanStack Query
    src/pages/        25 pages (admin/, shared/, auth pages)
    src/components/   AppShell, guards
  extension/          Manifest V3 browser companion (built, tested)
  docs/               ARCHITECTURE, SECURITY, ETHICS, TEST_REPORT, THIRD_PARTY,
                      URL_VALIDATION, USER_GUIDE_*, demo-script
  AGENT.md DECISIONS.md CHANGELOG.md progress.md changes.md README.md
```

## 2. Database (28 tables, PostgreSQL 16 + pgvector)

Audit/identity: `audit_logs`, `user_accounts`, `refresh_sessions`, `password_reset_tokens`, `browser_enrollments`
Tenancy/org: `companies`, `company_settings`, `departments`, `employees` (roster), `notifications`
Campaigns: `campaigns`, `campaign_templates`, `template_versions`, `campaign_targets`
Training: `training_modules`, `training_questions`, `training_assignments`, `training_attempts`
Risk: `risk_profiles`, `risk_dimension_scores`, `risk_score_history`, `security_events`
Browser ext: `browser_security_events`
AI/RAG: `document_embeddings`, `llm_call_logs`
Scanning/reports: `url_scans`, `report_jobs`

Identity today: **one `user_accounts` row = one company** (`company_id` NOT NULL on every
user row; `employees` roster has no `user_id`). No personal scope exists. This is the single
biggest structural gap vs the new direction (Part 3).

## 3. API surface (measured from live OpenAPI: 86 operations / 73 paths)

Groups: auth (login/logout/me/refresh/reset), admin (departments, employees, import,
manager invites), campaigns (CRUD, approve/launch/reject/complete, results, targets,
templates, eligibility), dashboard (overview, overview-scoped), me (profile/summary/history/
training/report/consent/password/sessions), notifications, reports, risk (analytics, policy,
profiles), settings, url-scans, ai (generate-email), assistant (chat/ingest), browser (enrol,
events, policy, verdict, enrollment-token), platform (companies, overview), audit, health/ready.
Public (non-/v1): `/s/{token}` tracking, `/t/{prefix}.{raw}` training player, `/sim/*` pages.

## 4. Screens (25 pages, W-01..W-34 numbering per Stitch Changes v2)

Auth: Login, ResetPassword, SessionExpired, Denied, NotFound (new).
Admin: AdminDashboard, Campaigns, CreateCampaign, CampaignResults, Employees, ImportCsv,
Settings, AuditLogs, RiskPolicy, RiskAnalytics, CampaignPolicy, TemplatesModules.
Shared: ManagerDashboard, MyDashboard, UrlScanner, Assistant, Notifications, Reports,
Organisations, PlatformConsole.
Coverage vs Part 9: W-35..W-68 (landing, register, MFA, onboarding+baseline, Twin, Learning
Center, Simulation Lab, Resilience Journey, Incident Companion, Toolkit, gamification,
certificates, org culture, platform content mgmt, study mode) are ALL missing.

## 5. Test baseline (record this; never let it drop)

- pytest: **338 passed, 2 skipped** (26 test files; unit/integration/security)
- ruff: clean · mypy (app/): clean, 112 files · bandit: 0 issues
- frontend: tsc clean, vite build ~220ms
- gates run via `scripts/check.sh`

## 6. What works / what is stubbed / known bugs

Works end-to-end (verified in browser + tests): consented campaign wizard → approval →
launch → Celery delivery (Mailpit) → tracking → simulated pages → events → 9-dim risk engine →
adaptive training (token links, server-side quiz scoring) → dashboards/reports (8 types,
WeasyPrint fallback HTML) → RAG assistant (pgvector) → URL analyser (SSRF guard, AES-GCM) →
browser extension (salted-domain-hash privacy) → audit log → notifications → super-admin portal.

Stubbed/optional: local LLM (remote endpoint optional; tested fallback templates always work);
periodic campaign scheduling (Beat); email verification flow (exists for invites only).

Known gaps carried into the migration:
- No personal (individual) identity/scope — everything is org-scoped.
- Risk labels are punitive ("Critical/High Risk"); direction mandates readiness language.
- No Twin, no resilience journey, no scenario lab, no incident playbooks, no toolkit registry,
  no gamification/certificates, no baseline assessment, no learning-center content model.
- `employees` roster cannot be claimed by a real account (no `employees.user_id`).

## 7. Port / env / how to run (native, no Docker)

- Postgres 16 (keg-only, data in `PROJECT/.pgdata`): DBs `cybershield` (demo) + `cybershield_test`
- Backend: `cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001`
- Frontend: `cd frontend && npm run dev` (Vite :5173, proxies /api → :8001)
- Seed: `cd backend && PYTHONPATH=. .venv/bin/python scripts/seed.py` (skips if seeded)
- Mailpit :8025; demo login `admin@acme.example` / `Demo1234!`
- Login rate limit: slowapi 5/15min/IP, in-memory (resets on restart)

## 8. Gap analysis (Parts 3–6 of the prompt vs what exists)

| Direction item | Status | Effort | Risk |
|---|---|---|---|
| users/memberships/platform_roles + legacy map | missing | L | high (touches every auth path) |
| JWT ctx + context switching | missing | M | high |
| Personal registration + email verification | partial (invite verify exists) | M | med |
| TOTP MFA (pyotp) | missing | M | med |
| Consent-on-join + "What my org can see" | missing | M | med |
| PersonalScopedRepository + share_grants | missing | M | high (privacy tests) |
| k-anonymity suppression (k=5) | missing | S | med |
| Twin evidence/snapshots + scoring + property tests | missing | L | high |
| Legacy risk engine adapter | missing (engine itself solid) | M | med |
| Recommendation engine | missing | M | med |
| Learning Center (9 cats, courses/lessons/checks) | partial (12 modules+60 questions) | L | med |
| Question bank + baseline (26q) + forms A/B | partial (60 q exist) | M | med |
| Simulation Laboratory (13 cats, 26 scenarios, adaptive selector) | missing | L | high |
| Email/SMS analyzers (shared schema) | partial (URL analyser exists) | M | med |
| Threat-to-Resilience Engine (cases, 6-stage state machine) | missing | L | highest (the differentiator) |
| Incident Companion (11 playbooks) | missing | M | med |
| Defense Toolkit (10 tools, registry) | partial (URL analyser = tool 2) | M | med |
| Assistant upgrade (modes, injection defence, Ollama) | partial (RAG chat exists) | M | med |
| Gamification + certificates + public verify | missing | M | med |
| Org Security Culture Intelligence (readiness language) | partial (dashboards exist) | M | med |
| Platform admin portal extension | partial (platform.py exists) | M | low |
| Reporting V2 (3-section headings) | partial (8 report types) | M | med |
| Study mode (N14) | missing | L | med (defer-able) |
| Readiness-language re-skin (W-06/13/14/20/25) | missing | S | low |
| Landing/register/MFA screens W-35..W-39 | missing | M | low |
| Frontend consolidation + new screens W-40..W-68 | missing | L | med |

## 9. Milestone plan confirmation

Milestone list N0–N16 in the prompt is confirmed as-is, with these tie-breaks:
1. N1 first (identity is the foundation everything else scopes against).
2. EvidenceService + CaseService skeletons land in N4 per Part 1.2a — N5/N7 plug into them.
3. Readiness-language mapping layer (1.4) lands with N4 (Twin) since that's where scores
   are presented; DB enums untouched.
4. Fallback path if time-boxed: the "minimum cut" list in Part 7 is honoured, deferrals
   recorded in DECISIONS.md.

## 10. Questions for the team (answered with safest option per Part 0.6)

None blocking. Safest-option calls recorded in DECISIONS.md (Part 8 items 1–10 adopted).