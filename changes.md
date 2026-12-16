# changes.md — CyberShield Native Build: Append-Only Change Log

> Append one entry per work session or significant fix. Never edit past entries — add a correction entry instead.
> Format: `## YYYY-MM-DD HH:MM TZ — <title>` then bullet lines (what changed, files, tests, next).
> Milestone-level entries mirror CHANGELOG.md; this file is the finer-grained agent working log.

## 2026-12-17 01:25 +05:00 — Public website visual identity upgrade

- Reworked the public landing hero into a darker, more distinctive CyberShield experience: midnight
  grid canvas, mint signal accents, glass navigation, stronger headline contrast, and a luminous live
  Threat-to-Resilience Engine preview.
- Preserved the existing trust messaging, routes, motion pause control, reduced-motion behavior, and
  responsive layout while improving CTA hierarchy and product presence.
- Verified: frontend Vitest **18 passed**, TypeScript/build passed, lint passed with existing warnings,
  and Playwright E2E **7 passed**.

## 2026-12-17 01:05 +05:00 — Dashboard visual polish

- Refreshed the employee dashboard with a focused security-cockpit hero, readiness ring, clearer
  primary actions, responsive layout, and stronger visual hierarchy for recommendations.
- Added consistent elevated panel styling, subtle canvas depth, pointer affordances, and visible
  keyboard focus rings across links, controls, and form fields.
- Removed the duplicated employee-name rendering in the dashboard header.
- Verified: frontend Vitest **18 passed**, TypeScript/build passed, lint passed with existing warnings,
  and Playwright E2E **7 passed**.

## 2026-12-17 00:50 +05:00 — Extension privacy and auth edge cases

- Hardened browser extension request schemas with `extra="forbid"`; verdict and event payloads can no
  longer silently discard URL-like fields or accept arbitrary metadata that could contain browsing
  data. Added privacy regression coverage.
- Fixed frontend `isAuthenticated()` so an empty stored access token is treated as signed out.
- Verified: full quality gate **649 passed / 2 skipped**, frontend 18 tests/build passed, extension 7
  tests/build passed, ruff/mypy/Bandit/coverage clean.

## 2026-12-17 00:35 +05:00 — Training assignment queue lifecycle

- Fixed the adaptive assignment cap: when an employee already has three open assignments, the new
  assignment is now persisted as `QUEUED` without an active token or email link instead of being
  incorrectly delivered as immediately actionable.
- Added queued-assignment promotion ordered by priority, due date, and creation time. The daily
  training task promotes work after slots open, issues a fresh one-time hashed token, sends the
  employee the new link, and commits reminder/notification state.
- Public training rejects queued links and verifies the `{prefix}.{raw}` prefix matches the raw token
  hash before lookup. Added migration `rb9c4e6f1a3d_n19_queued_training_assignments.py` and regression
  coverage for queue-without-token and promotion.
- Verified: full quality gate **648 passed / 2 skipped**, frontend 17 tests/build passed, extension 7
  tests/build passed, ruff/mypy/bandit clean. Existing test DB had migration-history drift; only the
  additive `QUEUED` enum value was applied for isolated verification.

## 2026-12-16 21:35 +05:00 — Readiness label mapping fixes

- `frontend/src/pages/admin/RiskAnalyticsPage.tsx`: fixed the tier→readiness label map to the
  spec bands (`critical`→Needs focus, `high_risk`→Building, `at_risk`→Developing,
  `developing`→Strong, `aware`→Resilient); previously `high_risk`/`at_risk`/`developing`/`aware`
  were shifted and `Resilient` was missing.
- Flagged employee counts are now labelled “Flagged” (not “Needs focus”) in
  `frontend/src/pages/admin/RiskAnalyticsPage.tsx` and `frontend/src/pages/ManagerDashboardPage.tsx`;
  both show the flag condition as a sublabel (“Score below 55 with 2+ clicks”).
- Added regression tests `frontend/src/test/risk-analytics-ui.test.tsx` (3 tests) covering the
  tier labels, the flagged label, and the manager dashboard label.
- Verified: frontend `tsc -b` clean, `vitest` 17 passed (14 existing + 3 new), `npm run build`
  OK, lint (only pre-existing warnings). Backend: one-line CORS allowlist fix (see below).
- Live browser check: `/admin/risk-analytics` now shows the readiness labels
  (Needs focus / Building / Developing / Strong / Resilient) and a “Flagged” KPI;
  `/department/dashboard` shows “FLAGGED” with the flag-condition sublabel.
- `backend/app/main.py`: CORS allowlist for debug mode now uses
  `settings.frontend_url` instead of a hardcoded `http://localhost:5173`.

## 2026-12-16 21:05 +05:00 — End-to-end reliability fixes (Celery, click tracking, wizard, demo data)

- Celery worker: `app/tasks/celery_app.py` now lists every task module in `include=[...]`
  (`delivery`, `risk`, `reports`, `retention`, `rag`, `training`) — the worker registry was empty
  and queued delivery/report/risk tasks failed with `KeyError`.
- Celery task sessions: added `task_session()` in `app/core/db.py` (disposes the asyncpg pool
  after each task so `asyncio.run()` per task doesn't hit "Future attached to a different loop");
  all six task modules now use it. Pinned `kombu==5.4.2` + `billiard==4.2.1` in
  `backend/requirements.txt` to match `celery==5.4.0` + `redis==5.2.1`.
- Click tracking: `GET /s/{token_path}` (`app/api/public.py`) now records `clicked` (the email
  tracking link landing IS the click) and records `opened` once per target; previously only
  `opened` was stored, so click-rate KPIs, results funnels and the risk engine never saw clicks.
  It also passes the click event to the risk hook.
- Admin dashboard (`app/api/v1/dashboard.py`): "employees tested" and rate denominators now count
  delivered targets only (`sent_at IS NOT NULL`), matching manager overview and excluding drafts.
- Campaign wizard (`CreateCampaignPage.tsx`): requires a department, filters eligible targets to
  that department, and step 3 now submits for approval (navigates to campaign detail) instead of
  calling `/launch` on an unapproved draft; avoids duplicate creation when stepping back.
- Campaign results (`CampaignResultsPage.tsx`): approval/launch workflow respects creator
  self-approval rule, shows explicit waiting/approval states, adds the authorisation checkbox
  before launch, and "Delivered"/funnel rates use `sent` instead of total targets (draft shows 0).
- Campaign list (`CampaignsPage.tsx`): "New campaign" CTA only renders for company admins (manager
  routes previously linked to non-existent `/department|/team/campaigns/new` 404 pages).
- Campaign list API (`app/api/v1/campaigns.py`): department managers also see company-wide
  campaigns (`department_id IS NULL`) they may approve; dept-managed campaigns stay scoped.
- Demo data: new idempotent `backend/scripts/seed_campaigns.py` (wired into `seed_all.py`) seeds
  three completed/active campaigns with targets, opened/clicked/submitted/reported/safe events,
  audit entries and notifications, plus one pending-approval draft for Operations; fixed
  `.env.example` (removed corrupted SMTP line) and documented `PLATFORM_DOMAIN/SCHEME`,
  `URL_ENCRYPTION_KEY`, `FRONTEND_URL`, local LLM and embedding vars.
- Tests: added `TestLandingRecordsClick` (`tests/integration/test_public_sim.py`) and
  `tests/unit/test_task_registry.py`. Verified: backend `pytest -q` 641 passed / 2 skipped,
  ruff/format/mypy/bandit clean; frontend `tsc -b`, `vitest` 14 passed, `npm run build`, lint OK;
  Playwright E2E 7 passed; in-app browser audit of all admin, department, team and employee routes
  had zero console errors / failed requests.
- Verified live loop: launch (DB 5 targets) → Celery delivery 5/5 to Mailpit → tracking link
  records opened+clicked and risk recalculates → approval/launch/report generation all work.
  Cleaned probe/E2E artifacts from the demo DB; it now contains only seeded demo data.

## 2026-12-16 20:31 +05:00 — Readiness presentation fixes & regression tests

- `/my/dashboard` (`MyDashboardPage.tsx`): single readiness index from the Twin; removed the duplicate legacy "My Awareness" scorecard and red "Flagged for extra training" banner; replaced with a supportive "Extra practice suggested" notice, "Activity summary", neutral counters ("Simulations", "Links clicked"), and clearer empty-training copy.
- `/my/twin` (`TwinPage.tsx`): Strengths and Needs focus are now disjoint and confidence-aware (Strengths require Developing band or above with non-low confidence; low-confidence high scores appear under "Building confidence").
- `/admin/risk-policy` (`RiskPolicyPage.tsx`): aligned tier bands with spec/backend `READINESS_TIERS` (0–39 Needs focus through 90–100 Resilient), fixed duplicate React key on the two "Needs focus" rows, renamed "Risk tiers" → "Readiness tiers".
- `/admin/templates` (`TemplatesModulesPage.tsx`): added loading state so the page shows "Loading templates…" instead of flashing "No templates found" while fetching.
- Added `frontend/src/test/readiness-ui.test.tsx` (5 regression tests for the fixes above).
- Verified: `tsc -b` clean, `vitest run` 14 passed, `npm run lint` no errors, `npm run build` OK; backend `pytest -q` 639 passed / 2 skipped; in-app browser checks of `/my/dashboard`, `/my/twin`, `/admin/risk-policy`, `/admin/templates` show zero console errors.
- Remaining: demo DB still has 0 seeded campaigns/reports/notifications (empty admin KPIs) — seed demo campaign activity in a future session.

## 2026-12-16 19:55 +05:00 — Animated Business & Product Website upgrade

- Added compositor-safe motion utilities (`cs-hero-in`, `cs-float`, `cs-pulse-dot`, `cs-panel-swap`, `cs-card-spring`, CSS View Timeline scroll reveals + `IntersectionObserver` fallback, `prefers-reduced-motion` support) in `frontend/src/index.css`.
- Rebuilt `frontend/src/pages/LandingPage.tsx` with a sticky frosted header, two-column hero with live Threat-to-Resilience Engine interactive stage preview + Pause/Play control, 4-step business setup flow, interactive Role workspace switcher, and Trust & Scope cards.
- Verified with Playwright desktop/mobile visual audit (`VISUAL_CHECK_OK`), `npx playwright test` (`7 passed`), `tsc -b` + `vitest` (`9 passed`) + `vite build`, and clean demo DB re-seed.

## 2026-12-16 15:25 +05:00 — Business website, org registration config, and credential provisioning

- Upgraded public website (`LandingPage.tsx`, `/product`) with B2B onboarding showcase + Sign In / Business Sign Up / Personal Sign Up CTAs.
- Extended `POST /identity/register-organisation` + `RegisterPage.tsx` to configure country, timezone, approved domains, visibility policy, k-threshold, and starter department (initializing `CompanySettings` + starter `Department` and syncing `Company.approved_email_domains_json` in `settings_svc.py`).
- Added `GET /admin/managers`, `POST /admin/managers/{id}/reset-password`, `POST /admin/employees/{id}/generate-credentials`, optional immediate `generate_credentials` on employee/manager creation (`services/org.py`, `api/v1/admin.py`), and rebuilt `EmployeesPage.tsx` with Employees / Managers / Departments tabs + Generated Login Credentials banner.
- Added `test_business_onboarding.py` and `e2e/business-onboarding.spec.ts`. Verified `./scripts/check.sh` exit 0 (`pytest` 639 passed / 2 skipped, 82.22% coverage) and `npx playwright test` 7 passed (7/7); reset and re-seeded clean PostgreSQL demo DB.

## 2026-12-16 14:00 +05:00 — Audit, bug fixes, unified seeding & full verification

- Backend fixes: resolved ruff/mypy/bandit issues (`pyproject.toml`, `models/identity.py`, `services/{assessment,auth,identity}.py`, `api/v1/{auth,identity,me}.py`); respected `ctx == "personal"` & `membership_id` in `api/deps.py`; handled `company_id is None` in `me.py`, `url_scans.py`, `reports.py`, `notifications.py`, `assistant.py`; added `qr_text`/`incident_description` case analysis (`api/v1/cases.py`) and server-graded `POST /learning/lessons/{slug}/knowledge-check` (`api/v1/learning.py`) with integration tests.
- Frontend fixes: added mobile responsive header + drawer in `AppShell.tsx`; fixed Team Manager quick links (`ManagerDashboardPage.tsx`); avoided 403s for non-employees/managers in `MyDashboardPage.tsx` and `OrgCulturePage.tsx`; completed `JourneyPage.tsx`, `LessonPlayerPage.tsx`, `ScenariosPage.tsx` (adaptive CTA), `TwinPage.tsx` (readiness bars), `ReportsPage.tsx`, `ContextSwitcher.tsx` (Personal option + badge); replaced emojis with Material Symbols and migrated `window.location.href` to React Router.
- Seeding: created `backend/scripts/seed_all.py`, fixed `seed.py` empty-DB `User` FK ordering, wired `make seed` and `scripts/setup.sh`, reset and seeded clean PostgreSQL demo DB.
- Verified: `./scripts/check.sh` exit 0 (`pytest` 637 passed / 2 skipped, 82.09% coverage; `vitest` frontend 9 passed, extension 7 passed); `npx playwright test` 6 passed (6/6); live UI audit across all portals (desktop + 390x844 mobile) zero issues.

## 2026-12-12 08:15 +05:00 — N15 part 1b: Onboarding (W-40)

- W-40 OnboardingPage (`/onboarding`, all authenticated roles): welcome → baseline assessment player
  (26 questions, "starting snapshot", skippable but nudged) → results with the illustrative-index
  disclaimer → next steps. Wired into AppRouter under RequireAuth.
- Browser-verified end-to-end (employee1): answered 26/26, results page + disclaimer render correctly.
- Browser-test gotcha: answer-option selectors must target content-area elements
  (`button.w-full.rounded-lg.border`), NOT bare text matches (which caught the sidebar "Sign out"
  button and ended the session).
- Baseline: pytest 598 passed / 2 skipped (unchanged — onboarding is frontend-only). tsc + vite clean.
- Next: N15 WCAG/responsive audit + empty/loading/error states; then deferred context-switcher
  auth-migration; then N16 hardening.

## 2026-12-12 07:30 +05:00 — N15 part 1: public Landing + Register pages

- W-35 LandingPage (`/` for logged-out): tagline + "What CyberShield is / is NOT" + CTAs. RootRedirect
  shows landing instead of redirecting to /login. Browser-verified.
- W-36 RegisterPage (`/register`): individual + organisation tabs → /identity/register(+organisation).
  LoginPage links to /register. Browser-verified end-to-end (individual registration succeeds).
- Context switcher DEFERRED to a dedicated auth-migration pass (DECISIONS.md) — frontend still on legacy
  /auth/login; identity login lacks memberships; deferring avoids regressing the working login.
- Registration endpoint rate-limited 5/hour (N16 control) — verified working; browser tests must use
  fill_input (React-aware), not raw DOM value-setting (which caused a false 422).
- tsc + vite build clean. Commit 8952e4e (+ this docs update).
- Next: N15 remaining (onboarding W-40, WCAG/responsive audit) and the deferred context-switcher
  auth-migration pass; then N16 hardening.

## 2026-12-12 06:10 +05:00 — N14 COMPLETE: Evaluation / Study Mode (Part 7, N14)

- Schema (`app/models/study.py` + migration `nd2e6f1b8a4c`, 3 PLATFORM-scope tables, reversible —
  verified upgrade->downgrade->upgrade; applied live + test): study_protocols (random_seed, is_synthetic),
  study_participants (pseudonymous codes, no direct identifiers), study_measurements.
- StudyService: consent text, protocol CRUD, participant registration, informed consent + blocked
  randomised arm assignment (reproducible from the stored seed), withdrawal, measurements, anonymised
  export (no owner_user_id — N-10).
- Study API (9 routes). scripts/analyze_study.py (Wilcoxon + Mann-Whitney + effect sizes; refuses
  <2/arm and synthetic). scripts/seed_study.py (synthetic demo, excluded from results).
- docs/EVALUATION.md. Frontend StudyPage (/platform/study). scipy added (dev/analysis, THIRD_PARTY).
- Tests: test_study_api.py (12). Baseline: pytest 598 passed / 2 skipped (was 586 after N13, +12;
  never dropped). ruff/mypy(161)/bandit clean; tsc + vite build clean.
- Browser-verified: study page + synthetic demo badge; analyze_study.py end-to-end (synthetic refused,
  real study analysed, <2/arm refused).
- Bandit B311 waived on the research RNG (reproducible by design; secrets would break reproducibility).
- Next: N15 (Frontend and Brand Consolidation; re-read the direction-update prompt first).

## 2026-12-12 05:40 +05:00 — N13 COMPLETE: Reporting V2 (Part 6.8)

- report_type enum: INDIVIDUAL_V2 + ORGANISATION_V2 (migration `nc5d1e4a9b3f`, UPPERCASE labels per
  DECISIONS.md #15; existing 8 untouched). Live DB enum recreated (0 rows) to fix a lowercase-label
  mistake from the first migration run.
- ReportingV2Service: individual + organisation reports with the THREE exact sections + 1.4
  disclaimer. Individual scoped to requester (N-1). "Independently verified technical findings" stays
  empty (no verified source in this build).
- Generator delegates V2 types; API generates V2 synchronously as JSON (no Celery). Frontend:
  ReportsPage lists V2 types; /my/reports route + nav for employees.
- Tests: test_reporting_v2_api.py (7). M15 smoke test skips the user-scoped individual_v2 type.
- Baseline: pytest 586 passed / 2 skipped (was 579 after N12, +7; never dropped). ruff/mypy(158)/
  bandit clean; tsc + vite build clean.
- Browser-verified: employee individual_v2 (readiness 66 "Developing", 3 sections, disclaimer,
  verified_findings []); admin organisation_v2 (Acme Microfinance, 3 departments, 3 sections,
  disclaimer).
- Next: N14 (Evaluation/Study Mode; re-read the direction-update prompt first).

## 2026-12-12 05:10 +05:00 — N12 COMPLETE: Platform Administration Portal (Part 6.7)

- Schema (`app/models/platform_admin.py` + migration `nb2c7d0e3f8a`, 5 tables, reversible — verified
  upgrade->downgrade->upgrade; applied live + test): platform_plans, platform_subscriptions (STUB),
  platform_ai_config, platform_security_settings, content_review_items.
- Seed (`scripts/seed_plans.py`): 4 plans. Super-admin via `scripts/create_super_admin.py`
  (superadmin@acme.example; company_id NOT NULL on user_accounts so attached to acme).
- PlatformAdminService: plans + subscription (seat limits), AI config (+ connection test never blocks,
  N-3), security settings, content review workflow, platform analytics (aggregates only).
- API (`app/api/v1/platform_admin.py`, 12 routes, super-admin guarded). Frontend PlatformAdminPage.
- Tests: test_platform_admin_api.py (10 integration).
- Baseline: pytest 579 passed / 2 skipped (was 569 after N11, +10; never dropped). ruff/mypy(157)/
  bandit clean; tsc + vite build clean.
- Browser-verified: analytics (real live aggregates), plans, AI connection test fails gracefully
  (Connection refused, no crash), security toggles, review workflow (submit -> approve).
- Bandit B310 fixed: AI connection test validates http/https scheme + # nosec.
- Next: N13 (Reporting V2; re-read the direction-update prompt first).

## 2026-12-12 04:40 +05:00 — N11 COMPLETE: Organisation Security Culture Intelligence (Part 6.6)

- Org culture settings on CompanySettings (`app/models/company_settings.py` + migration `na1b5c9d2e7f`,
  reversible): members_visibility, external_lookups_enabled (OFF default), security contact,
  reporting_links, k_threshold (5). Data-fix: existing orgs keep manager_individual (tie-break 6).
- Readiness presentation mapping (`app/risk/constants.py`): READINESS_TIERS + readiness_label() +
  READINESS_DISCLAIMER. Old TIERS kept for DB/reports compat (spec 1.4).
- OrgCultureService (`app/services/org_culture_service.py`): org/department dashboards, interventions,
  k-anonymity suppression, visibility-policy gate. Personal data NEVER exposed.
- API (`app/api/v1/org_culture.py`, 6 routes). Frontend OrgCulturePage (3 role routes + nav).
- Tests: test_org_culture_api.py (3 unit + 7 integration).
- Baseline: pytest 569 passed / 2 skipped (was 559 after N10, +10; never dropped). ruff/mypy(154)/
  bandit clean; tsc + vite build clean.
- Browser-verified: org dashboard (readiness 66 Developing / 52 members), departments, interventions,
  settings (migrated org = manager_individual, external lookups OFF, k=5), employee -> /denied.
- Test-isolation fix: org-culture fixture needed a TEARDOWN (TRUNCATE memberships etc.) so later
  fixtures deleting `users` don't hit orphaned-membership FK errors. Full-suite regression caught + fixed.
- Next: N12 (Platform Administration Portal; re-read the direction-update prompt first).

## 2026-12-12 04:10 +05:00 — N10 COMPLETE: Gamification + Certificates (direction update Parts 5.4, 5.5)

- Schema (`app/models/gamification.py` + migration `n9c4e8a1b6d2`, 10 tables, reversible — verified
  upgrade->downgrade->upgrade; applied live + test): point_ledger (append-only), badges, user_badges,
  streaks, levels, challenges, challenge_progress, org_leaderboard_settings (OFF default),
  user_leaderboard_optouts, certificates (public verification code).
- Seed data (`scripts/seed_gamification.py`): 14 badges, 7 levels, 4 challenges.
- GamificationService (`app/services/gamification_service.py`): points (daily cap 200 + diminishing
  returns + idempotency, N-7 mastery-only), levels from lifetime points, streaks (freeze/week),
  badges, challenges, certificates (128-bit code, hash, public verify, revoke).
- API (`app/api/v1/gamification.py`, 12 routes incl. PUBLIC /verify/{code}).
- Frontend GamificationPage (/my/progress) + PUBLIC VerifyCertificatePage (/verify/:code).
- Tests: test_gamification.py (9 unit) + test_gamification_api.py (13 integration).
- Baseline: pytest 559 passed / 2 skipped (was 537 after N9, +22; never dropped). ruff/mypy(152)/
  bandit clean; tsc + vite build clean.
- Browser-verified: public verify works w/o login, hides name by default, shows revoked state,
  awards first_certificate badge. Points update level/streak/ledger.
- Enum gotcha hit + fixed: certificate_type needed UPPERCASE labels (DECISIONS.md #15); re-applied
  migration on both DBs + re-seeded.
- Next: N11 (Organisation Console + Privacy Boundary; re-read the direction-update prompt first).

## 2026-12-12 03:40 +05:00 — N9 COMPLETE: Personal Defense Toolkit (direction update Part 6.5)

- Toolkit registry (`app/data/toolkit/registry.py`): 10 tools + validate_registry() (10 tools, valid
  dimensions, password tool BROWSER_ONLY). Static content (`app/data/toolkit/content.py`): checklists,
  MFA guide, privacy questionnaire, breach tree.
- Schema (`app/models/toolkit.py` + migration `n8b2c6d9f3a7`, 2 tables, reversible — verified
  upgrade->downgrade->upgrade; applied live + test): toolkit_runs (PERSONAL, non-sensitive metadata),
  checklist_progress (PERSONAL).
- ToolkitService (`app/services/toolkit_service.py`): runs, checklists (item completion -> tool_use
  twin evidence weight 0.2 via EvidenceService), domain intelligence (SSRF-guarded, source +
  "unavailable"), privacy scoring, Digital Safety Checkup.
- API (`app/api/v1/toolkit.py`, 13 routes). Password tool NEVER receives the password.
- Frontend ToolkitPage (`/my/toolkit`) + nav. zxcvbn ^4.4.2 (MIT) browser-only password tool.
- Tests: test_toolkit.py (14 unit) + test_toolkit_api.py (13 integration).
- Baseline: pytest 537 passed / 2 skipped (was 510 after N8, +27; never dropped). ruff/mypy(149)/
  bandit clean; tsc + vite build clean.
- Browser-verified: password tool made 0 network requests while typing (zxcvbn local); server stores
  only "password never sent" (actual password never persisted). All 10 tools work.
- Next: N10 (Gamification + Certificates; re-read the direction-update prompt first).

## 2026-12-12 03:05 +05:00 — N8 COMPLETE: Incident Companion (direction update Part 6.4)

- 11 authored incident playbooks (`app/data/playbooks/incident_playbooks_v1.py`) + idempotent seed
  (`scripts/seed_incidents.py`). validate_playbooks() enforces schema + no-credential-request rule.
- Incident schema (`app/models/incident.py` + migration `n7f0a4b8e2c5`, 3 tables, reversible — verified
  upgrade->downgrade->upgrade on live DB; applied to live + test DBs): incident_playbooks (PLATFORM),
  incident_reports (PERSONAL), incident_steps (PERSONAL append-only).
- IncidentService (`app/services/incident_service.py`): eight-state workflow machine (understand ->
  assess -> prioritise -> guide -> secure -> verify -> document -> educate), server-enforced order,
  educate terminal; playbook access; lifecycle; append-only step audit; narrative recording.
- Incidents API (`app/api/v1/incidents.py`, 9 routes) + frontend IncidentPage (`/my/incidents`) + nav.
  HTML export + opt-in share via share_grants. Personal scope (cross-user 404).
- Tests: test_incident_service.py (13 unit) + test_incident_api.py (11 integration).
- BUG FIX (latent): index.css only defined --color-* tokens but pages use bare var(--accent)/var(--border)/
  var(--card)/var(--muted-foreground)/var(--background)/var(--foreground) -> unset (transparent/low-contrast,
  invisible primary buttons). Added :root mapping block. Fixes Incident + UrlScanner/Assistant/Settings.
- Baseline: pytest 510 passed / 2 skipped (was 486 after N7, +24; never dropped). ruff/mypy(144)/bandit
  clean; tsc + vite build clean. Verified end-to-end in browser (employee1@acme.example via
  localhost:5173 — note: open at localhost, not 127.0.0.1, to match the CORS allowlist; bind backend
  0.0.0.0 so the browser's IPv6 localhost resolves).
- Commits: N8 part 1 (schema+playbooks+seed), part 2 (service+API+tests), part 3 (frontend+CSS fix,
  HEAD 784caa1), docs (progress/CHANGELOG/DECISIONS/changes).
- Next: N9 (re-read 2_Build_Prompts/CyberShield_Direction_Update_Prompt.md Part 7 first).

## 2026-12-09 00:35 +05:00 — M1 COMPLETE: Foundation delivered

**M1 Foundation milestone complete.** All deliverables verified and committed:

### What was built
1. **Git repository** initialized (branch `main`, 3 commits)
2. **Backend skeleton:**
   - FastAPI app factory with CORS, error handlers, health routes
   - Settings from env (pydantic-settings): app, database, Redis, security, LLM, SMTP
   - Structured logging (structlog + stdlib)
   - Error envelope (APIError + global handlers)
   - Health endpoints: `/api/v1/health` (liveness), `/api/v1/ready` (readiness: checks DB + Redis)
   - 4 tests passing (config validation, health endpoints)
3. **Native setup scripts:**
   - `scripts/setup.sh`: detects Homebrew (prefers /opt/homebrew), installs postgresql@16 + pgvector + mailpit, initializes project-local `.pgdata`, creates databases `cybershield` + `cybershield_test`, enables pgvector extension, creates uv venv (Python 3.12), installs deps, copies `.env.example` → `.env`
   - `scripts/dev.sh`: starts PostgreSQL (if not running), Mailpit, then launches API + Celery worker + beat + Vite via honcho (Procfile) or manual fallback
   - `scripts/check.sh`: quality gate (ruff check + format, mypy, bandit, pytest)
   - `scripts/setup.ps1`: Windows/WSL2 placeholder (M16)
   - `scripts/prod/`: systemd units (api, worker, beat) + Caddyfile (placeholders for M16)
4. **Infrastructure verified:**
   - PostgreSQL 16.16 installed (brew), pgvector 0.8.0 built from source for PG16 (brew bottle only covered 17/18), databases created, extension enabled
   - Redis 8.8 running on 127.0.0.1:6379
   - Mailpit installed (brew)
   - Python 3.12.8 venv created with uv, all deps installed
5. **Quality gate green:** `./scripts/check.sh` → ruff ✓, mypy ✓, bandit ✓, pytest 4/4 ✓
6. **Live verification:** API started on :8001, `curl /api/v1/ready` → `{"status":"ok","checks":{"database":"ok","redis":"ok"}}`
7. **Documentation:**
   - README.md with quick start, project structure, milestone status
   - DECISIONS.md initialized with 4 decisions (no Docker, port 8001, dual Homebrew, asyncpg)
   - CHANGELOG.md initialized
   - Makefile with dev commands (setup, dev, check, test, lint, format, clean)
   - Procfile for honcho
   - `.github/workflows/ci.yml` (backend + frontend jobs)
   - `.gitignore` (Python, Node, DB, env, IDE, OS, logs, secrets)

### Commits
1. `ac1ea64` chore: initialize repo with state files and documentation skeletons
2. `a488165` feat: backend skeleton — FastAPI app factory, config, logging, errors, health endpoints
3. `1aa18c5` feat: M1 native setup scripts, dev runner, quality gate, production configs

### Issues resolved during M1
- **PostgreSQL startup failure:** `postmaster became multithreaded during startup` → fixed by exporting `LC_ALL=en_US.UTF-8` before initdb and pg_ctl
- **pgvector missing for PG16:** brew bottle only built for PG17/18 → built pgvector 0.8.0 from source against PG16 headers
- **Database connection user mismatch:** setup.sh created DB as `cybershield` but API tried to connect as `alishahid` → fixed by exporting `PGUSER=cybershield` in both setup.sh and dev.sh
- **asyncpg DSN scheme:** SQLAlchemy uses `postgresql+asyncpg://` but asyncpg expects `postgresql://` → health.py now strips the `+asyncpg` suffix before connecting
- **Ruff/mypy errors:** fixed deprecated top-level lint settings, unused args (noqa), type annotations for structlog processors, redis.from_url untyped call

### Files created/modified (11 new, 4 modified)
**New:** `.github/workflows/ci.yml`, `Makefile`, `Procfile`, `scripts/check.sh`, `scripts/dev.sh`, `scripts/setup.ps1`, `scripts/setup.sh`, `scripts/prod/Caddyfile`, `scripts/prod/cybershield-{api,worker,beat}.service`
**Modified:** `backend/app/health.py` (Depends injection, asyncpg DSN fix), `backend/app/core/config.py` (str instead of PostgresDsn), `backend/app/core/logging.py` (type annotations), `backend/pyproject.toml` (ruff/mypy config updates)

### Next
**M2 — Database:** Part G tables (24 entities), Alembic migrations, tenant-scoped repositories, seed data (12 managers, 40 employees, 15 templates, 12 modules). Follow complete plan §M2.

---

## 2026-12-08 23:55 +05:00 — Session start: exploration, alignment check, planning, state files

- Explored `~/Desktop/projectfyp` fully: spec bundle only (no code). `PROJECT/` empty → designated repo root.
- Verified spec alignment against sources: SRS PDF has exactly BR-01..07 / FR-01..20 / NFR-01..12; D4 v2 PDF (8 Dec 2026) is source of Parts C–K; screen numbering W-01..W-34 per Stitch Changes v2 (old Stitch_Prompts.md W-01..W-28 = stale).
- Resolved spec-internal conflicts: Part G data model wins over §5 entity list; seed = 12 managers / 40 employees (Part G volume table).
- Checked live environment: Redis 8 running ✅, Node 22 ✅, uv ✅, Python 3.12.8 available; Postgres 16 + pgvector + Mailpit NOT installed (M1 installs them); disk ~16 GB free (constraint).
- Found old repo `~/Desktop/projectfinalyear` (Docker build, complete Aug 2026) → decision: fresh native repo, port same-team logic only with attribution, no Docker.
- Wrote full implementation plan → `.hermes/plans/2026-12-08_234814-cybershield-native-build-plan.md` (M1–M16 + P2, per-milestone DoD gates, 8 recorded risks).
- Created state files: `PROJECT/AGENT.md` (operating rules + resume protocol), `PROJECT/progress.md` (milestone checklist + next task), this file.
- **Next:** M1 Task 1 — git init, .gitignore, README/DECISIONS/CHANGELOG skeletons, FastAPI skeleton + health/ready, scripts/setup.sh.
## 2026-12-09 01:30 +05:00 — M2 COMPLETE: Database layer delivered

**M2 Database milestone complete.** All deliverables verified and committed (`3e23036`):

### What was built
1. **26 SQLAlchemy models** covering all Part G entities:
   - Core: companies, departments, user_accounts, employees
   - Campaigns: campaign_templates, template_versions, campaigns, campaign_targets
   - Events: security_events (append-only)
   - Risk: risk_profiles, risk_dimensions, risk_score_history (append-only)
   - Training: training_modules, training_questions, training_assignments, training_attempts (append-only)
   - Tools: url_scans, browser_enrollments, browser_security_events (append-only)
   - Platform: notifications, audit_logs (append-only), llm_call_logs (append-only), report_jobs, refresh_sessions, document_embeddings (pgvector)
2. **Alembic migration** `460f278e5223_initial_schema`:
   - Full round-trip verified: upgrade → downgrade → upgrade
   - Native enum types with explicit DROP TYPE IF EXISTS in downgrade
   - UUID keys, UTC timestamps, company_id indexes, FK constraints
   - Unique constraints: uq_department_company_name, uq_user_company_email, uq_employee_company_email, uq_target_campaign_employee
3. **Tenant-scoped repositories** (spec §2 rule 1):
   - `TenantScopedRepository` base: company_id filtering on every query, 404 semantics for cross-tenant access
   - `ManagerScopedRepository`: adds manager_id filtering
   - `DepartmentScopedRepository`: adds department_id filtering
   - 7 isolation tests passing (cross-tenant get returns None, manager scope excludes other teams, add enforces company match)
4. **Seed script** (`backend/scripts/seed.py`):
   - 1 company (Acme Microfinance), 3 departments, 12 managers (1 admin + 3 dept + 8 team), 40 employees (30 granted / 6 pending / 4 revoked consent), 15 templates (all 8 scenario types), 12 modules + 60 questions
   - Idempotent: running twice produces same counts
5. **Quality gates all green:**
   - ruff check + format: ✅
   - mypy strict: ✅ (33 source files, 0 errors)
   - bandit: ✅ (B105 false positive on PASSWORD_MANAGEMENT enum suppressed with # nosec)
   - pytest: 11/11 passing (4 config/health + 7 tenant isolation)

### Environment notes
- PostgreSQL 16.16 running (project-local .pgdata, role cybershield, trust auth)
- pgvector 0.8.0 built from source for PG16 (brew bottle only covers 17/18)
- Redis 8.8 running on 6379
- Mailpit installed (UI 8025, SMTP 1025)
- API port: 8001 (8000 occupied by another process)

### Key decisions recorded
- Migration enum drops handled explicitly (autogenerate doesn't emit DROP TYPE)
- mypy disallow_any_generics=false for SQLAlchemy JSON columns (bare list/dict are correct there)
- bandit B105 suppressed for ModuleTopic.PASSWORD_MANAGEMENT (enum name, not a password)

**Next:** M3 Task 1 — Auth & RBAC: Argon2id, JWT access (15 min) + refresh cookie (7 days, rotation), lockout (5/15min), role redirect, tenant claims.

## 2026-12-09 02:15 +05:00 — M3 COMPLETE: Auth & RBAC delivered

**M3 Auth & RBAC milestone complete.** All deliverables verified and committed (`6fc1a3c`):

### What was built
1. **Security primitives** (`app/core/security.py`):
   - Argon2id password hashing (memory 64MB, time cost 2, parallelism 1)
   - JWT access tokens (HS256, 15-min expiry) with claims: sub, role, company_id, department_id, team_scope, iat, exp, jti
   - Refresh token generation (128-bit random hex) + SHA-256 hashing
   - Salted IP hashing (HMAC-SHA256 with configured salt)
   - Role-based redirect map (UC-01 step 5): company_admin → /admin/dashboard, etc.
2. **Auth service** (`app/services/auth.py`):
   - `authenticate_user()`: email + password → AuthResult (access token, refresh token, user, redirect)
   - Lockout: 5 failures / 15 min window → locked_until; neutral error message for wrong creds AND locked accounts
   - `refresh_access_token()`: token rotation (revoke old, issue new); reuse detection revokes entire session family
   - `logout()`: revoke refresh session server-side
3. **Auth API routes** (`app/api/v1/auth.py`):
   - POST /auth/login: rate limited (5/15min per IP), sets HTTP-only refresh cookie
   - POST /auth/logout: revokes session, clears cookie
   - POST /auth/refresh: rotates token, issues new access token
   - GET /auth/me: returns current user claims from access token
4. **Security headers middleware** (spec §6):
   - X-Content-Type-Options: nosniff
   - X-Frame-Options: DENY
   - X-XSS-Protection: 1; mode=block
   - Referrer-Policy: strict-origin-when-cross-origin
   - Strict-Transport-Security (prod only)
5. **Rate limiting** (slowapi): 5 login attempts / IP / 15 min → 429
6. **Config additions** (`app/core/config.py`):
   - argon2_memory_cost, argon2_time_cost, argon2_parallelism
   - lockout_threshold, lockout_window_minutes
   - ip_hash_salt
7. **Tests** (24 new, 35 total):
   - 16 unit tests: Argon2id hash/verify, JWT create/decode/tamper/expired, refresh token generation/hashing, IP hashing, role map
   - 8 integration tests: successful login, wrong password, lockout after threshold, inactive user, refresh rotation, token reuse revokes family, expired token, logout revokes session

### Quality gates
- ruff check + format: ✅
- mypy strict: ✅ (41 source files, 0 errors)
- bandit: ✅ (B106 false positive on token_type="bearer" suppressed with # nosec)
- pytest: 35/35 passing

### Key decisions
- JWT HS256 with SECRET_KEY (upgrade path to RS256 documented for future)
- Refresh tokens: 128-bit random, SHA-256 hash stored, rotation on every use
- Token reuse detection: revokes entire session family (all tokens for that user)
- Lockout: neutral error message for both wrong creds and locked accounts (no existence leak)
- Rate limit: slowapi 5/15min per IP (configurable via LOCKOUT_THRESHOLD)

**Next:** M4 Task 1 — Organisation management: departments CRUD, manager accounts with email invitation, employees CRUD, CSV import with row-level error report, consent management.

## 2026-12-09 03:00 +05:00 — M4 COMPLETE: Organisation management delivered

**M4 Organisation management milestone complete.** All deliverables verified and committed (`969aef4`):

### What was built
1. **Repositories** (tenant-scoped):
   - `DepartmentRepository`: get_by_name, count_users, deactivate (blocked if has users, US-05 AC3)
   - `EmployeeRepository`: get_by_email, is_email_domain_approved, set_consent, is_target_eligible
   - `UserRepository`: get_by_email, count_direct_reports, deactivate (blocked if has reports, UC-06 4a)
2. **OrgService** (`app/services/org.py`):
   - create_department, deactivate_department (UC-05)
   - invite_manager: create account + send invitation email via Mailpit (UC-06)
   - create_employee: domain check + duplicate check, default consent=pending (UC-07, US-05 AC1/AC2)
   - set_consent: grant/revoke with policy_version + timestamp (UC-09)
   - check_target_eligibility: active + consent granted (M6 will use this)
3. **CsvImportService** (`app/services/csv_import.py`):
   - validate_file: size (1 MB max), type (.csv only), UTF-8, required headers
   - preview: validate rows without writing, return {valid_rows, invalid_rows, duplicates, total_rows} (UC-08)
   - confirm: write valid rows, skip duplicates, return error CSV content
4. **MailSender interface** (`app/core/mailer.py`):
   - Protocol-based interface (spec 3A rule 3: wrap third-party behind our interface)
   - MailpitSender: development email via localhost SMTP (aiosmtplib)
   - StubSender: testing fallback
5. **Admin API routes** (`app/api/v1/admin.py`):
   - POST /admin/departments, POST /admin/departments/{id}/deactivate
   - POST /admin/managers/invite, POST /admin/managers/{id}/deactivate
   - POST /admin/employees, PUT /admin/employees/{id}/consent
   - POST /admin/employees/import/preview, POST /admin/employees/import/confirm
6. **Org schemas** (`app/schemas/org.py`):
   - DepartmentCreate/Response, ManagerInvite/Response
   - EmployeeCreate/Response, ConsentUpdate/Response
   - CsvPreviewResponse, CsvImportResult
7. **Tests** (17 new integration tests):
   - Departments: create, duplicate rejected, deactivate blocked with users
   - Managers: invite, duplicate email rejected, deactivate blocked with reports
   - Employees: create with pending consent, unapproved domain rejected, duplicate rejected
   - Consent: set granted, target eligibility check
   - CSV: preview valid/invalid/duplicates, confirm writes, wrong file type rejected, oversize rejected

### Quality gates
- ruff check + format: ✅
- mypy strict: ✅ (49 source files, 0 errors)
- bandit: ✅
- pytest: 52/52 passing (35 from M1-M3 + 17 new)

### Key decisions
- Department deactivation blocked while it has managers/employees (409, US-05 AC3)
- Manager deactivation blocked while has direct reports (409, UC-06 4a)
- Employee email domain validation against companies.approved_email_domains_json (400 with allowed domains listed)
- CSV import: preview mode returns validation results without writing; confirm mode writes valid rows and returns error CSV
- MailSender interface wraps aiosmtplib (spec 3A rule 3)
- Invitation tokens: 24h expiry, sent via email (token hash storage deferred to migration 0002)

**Next:** M5 Task 1 — Dashboards + design system + role routing: React 18 + Vite + TypeScript + Tailwind setup, role-based sidebar/navigation, login page, dashboard shells.

---

## P2-1 — Employee portal (2026-12-09)

### Added
- `backend/app/api/v1/me.py`: own-data-only endpoints — GET /me/summary (score + tier + plain-language reasons + counters), /me/history (score history for chart), /me/training (assigned modules + status), /me/consent (consent status + first-login notice flag), POST /me/report (record threat_reported security event). Employee-only role guard (403 for managers/admins). No employee-id parameter anywhere — US-25 AC1 by construction.
- `backend/app/main.py`: register me_router.
- `backend/scripts/seed.py`: employee UserAccounts (role EMPLOYEE) so employees can sign in.
- `backend/tests/integration/test_employee_portal.py`: 8 tests — own data, friendly empty state, role guard, cross-employee access attempts, training list, consent notice, phishing report, history.
- `frontend/src/pages/shared/MyDashboardPage.tsx` (W-25): score card + reasons, SVG history chart, training list, report-phishing shortcut, consent notice (W-04 pattern), URL scanner link. Wired into /my/dashboard.

### Quality gates
- pytest: 320+2 skipped, ruff clean, mypy 107 files, bandit 0
- frontend: tsc 0 errors, vitest 9/9, playwright 2 pass + 1 skip

---

## P2-2 — Super Admin console (2026-12-09)

### Added
- `backend/app/api/v1/platform.py`: GET /platform/overview (aggregate-only dashboard — companies, employees, campaigns, avg click rate; no personal data, US-33 AC1), POST /platform/companies (create org; duplicate name → 409, US-04 AC1/AC2), POST /platform/companies/{id}/suspend (users blocked, data retained), POST /platform/companies/{id}/reactivate, POST /platform/companies/{id}/invite-admin (first company_admin with temp password). Super_admin role guard on every endpoint.
- `backend/tests/integration/test_super_admin.py`: 7 tests — overview aggregates-only, create, duplicate 409, suspend blocks + retains, reactivate, role guard, invite.
- `frontend/src/pages/shared/PlatformConsolePage.tsx` (W-32/33): aggregate cards, company table with suspend/reactivate/invite actions, create form, invite modal. Wired into /platform/dashboard.

### Quality gates
- pytest: 327+2 skipped, ruff clean, mypy 108 files, bandit 0
- frontend: tsc 0 errors, vitest 9/9, playwright 2 pass + 1 skip

---

## P2-3 — Recurring campaign schedules (2026-12-09)

### Added
- `backend/app/services/recurring.py`: RecurrenceInterval enum (weekly 7d / monthly 30d / quarterly 91d), RecurringCampaignService.schedule_next_run (creates next run as DRAFT after completion — approval policy never bypassed, US-15 AC2; cap enforcement max_runs with hard ceiling 52; AuditLog per run), maybe_schedule_next (reads recurrence from campaign metadata).
- `backend/tests/unit/test_recurring_campaigns.py`: 7 tests — policy storage, next-run creation, cap respected, weekly/monthly/quarterly intervals, no recurrence → no run, metadata-driven scheduling.

### Quality gates
- pytest: 334+2 skipped, ruff clean, mypy 109 files, bandit 0

**All milestones M1–M16 + P2-1/2/3 COMPLETE.**

---

## Direction update — N3 Assessments (2026-12-12)

### Added
- Assessment schema: question_bank (forms A/B + item statistics), assessment_definitions,
  assessment_attempts, attempt_answers, assessment_results, reassessment_schedules (migration
  `n3b5c7d9e2f4`, reversible, DO-block enum guards).
- Seed: 130 original questions across 13 twin dimensions (forms A/B, explanations, difficulty) +
  baseline "Starting snapshot" definition (idempotent, `scripts/seed_assessments.py`).
- Service + API (`app/services/assessment.py`, `app/api/v1/assessments.py`): 6 routes; server-side
  scoring only (answer key never leaves the server); ownership boundary (cross-user 404); platform
  item statistics (aggregates only); reassessment scheduling (90-day default).

### Quality gates
- pytest: 384 passed + 2 skipped (baseline never dropped; N2 was 375), ruff clean, mypy 122 files,
  bandit 0.

---

## Direction update — N4 Personal Cybersecurity Twin (2026-12-12)

### Added
- Twin schema: append-only twin_evidence + twin_snapshots (migration `n4c7d9e2f5a1`, 13 dimensions,
  4 evidence kinds, origin personal/org).
- Deterministic scoring engine (twin-v1): 180-day half-life decay, prior pseudo-evidence, per-kind
  scores, renormalised kind weights, confidence bands, trend, "Not assessed"; verified_technical
  excluded from the index.
- EvidenceService: single write path to the Twin + legacy risk-event adapter.
- Recommendation engine: deterministic, explainable reasons.
- Twin API (5 routes): profile / dimension detail / recommendations / evidence export / snapshot;
  personal-scope with the illustrative-index disclaimer.
- Legacy backfill script (idempotent).

### Quality gates
- pytest: 398 passed + 2 skipped (baseline never dropped; N3 was 384), ruff clean, mypy 127 files,
  bandit 0. Includes a contract test enforcing the single-write-path rule.

---

## Direction update — N5 Simulation Laboratory (2026-12-12)

### Added
- Scenario schema: scenario_definitions (PLATFORM), scenario_sessions + scenario_decisions
  (PERSONAL, append-only) — migration `n5d8e2f6a4b2`, reversible.
- Seed: 26 authored scenarios (13 categories x 2), difficulty 1-4, fictional organisations,
  sandbox mocks (idempotent).
- Service + API (8 routes): deterministic adaptive selector, engine loop (start -> decision ->
  complete -> debrief), practice twin evidence via EvidenceService, personal sessions, ownership
  boundary.

### Quality gates
- pytest: 406 passed + 2 skipped (baseline never dropped; N4 was 398), ruff clean, mypy 130 files,
  bandit 0.

## N6 — Analysers + Assistant Upgrade (2026-12-12)

### What changed
- Shared analyser output schema (`app/schemas/analyser.py`): four-level verdict (never "Safe"),
  indicators with verified/assumed basis, missing-evidence + verify-safely + limitations.
- Email analyser (`app/services/analyser/email.py`): deterministic header/body/link/lookalike checks
  with a versioned lexicon (`app/data/lexicons/email_cues_v1.json`).
- SMS/chat analyser (`app/services/analyser/sms.py`): deterministic sender/cue/impersonation/
  WhatsApp checks with a versioned lexicon (`app/data/lexicons/sms_cues_v1.json`).
- Prompt-injection defence (`app/services/analyser/injection_defence.py`): delimiter wrapping,
  defence system-prompt fragment, post-filter, 15-string injection test set.
- Ollama native provider (`app/llm/ollama.py`): /api/chat (JSON schema in format), /api/embed,
  connection test; LLM_PROVIDER setting; never raises when down.

### Quality gates
- pytest: 463 passed + 2 skipped (baseline never dropped; N5 was 406), ruff clean, mypy 136 files,
  bandit 0.

## N7 — Threat-to-Resilience Engine (2026-12-12)

### What changed
- Case schema (`app/models/resilience.py` + migration `n6e9f3a7c1d4`, 8 tables): resilience_cases
  (six-stage journey), case_artifacts (AES-256-GCM encrypted, never plaintext), case_analyses,
  case_steps (append-only), case_recommendations, case_practice_sessions, case_defense,
  case_twin_updates. Reversible; applied to live + test DBs.
- CaseService (`app/services/case_service.py`): server-enforced state machine (no skipping, cannot
  jump to Improve, closed terminal); encrypted artifact storage; input validation.
- Cases API (`app/api/v1/cases.py`, 8 routes): full journey DISCOVER->ANALYSE->...->IMPROVE;
  ANALYSE runs the N6 deterministic analysers; IMPROVE writes twin evidence via EvidenceService +
  snapshot + close; personal scope (cross-user 404).
- Tests: test_case_service (14 unit), test_case_api (9 integration incl. banking-SMS acceptance flow).

### Quality gates
- pytest: 486 passed + 2 skipped (baseline never dropped; N6 was 463), ruff clean, mypy 140 files,
  bandit 0.

## Maintenance audit — 2026-12-17

### Fixed
- Invitation acceptance now locks the single-use invitation row with `FOR UPDATE`, preventing
  concurrent requests from accepting the same token twice.
- Removed the empty `icons` object from the MV3 manifest so Chrome can load the unpacked extension
  without an invalid icon declaration.

### Quality gates
- Full quality gate: backend 644 passed + 2 skipped; frontend and extension tests/builds passed.
- Focused identity/privacy tests: 35 passed; extension tests: 7 passed.

## Maintenance audit — browser and macOS fixes (2026-12-17)

### Fixed
- Browser verdict lookup now ignores telemetry-only events when deriving reputation, so a later
  warning display or safe action cannot erase an explicit threat report.
- Replaced Bash 4-only `wait -n` in `scripts/dev.sh` with a Bash 3.2-compatible process monitor for
  the documented macOS fallback runner.
- Updated the test report to record the completed dependency audit.

### Quality gates
- Full quality gate: backend 647 passed + 2 skipped; frontend and extension tests/builds passed.
- `bash -n scripts/dev.sh` passed; browser API integration tests: 17 passed.

## Maintenance audit — public training flow (2026-12-17)

### Fixed
- Public lesson and quiz entry routes now commit `ASSIGNED` → `IN_PROGRESS` and `started_at`,
  including direct quiz-link entry.
- Public simulation learning pages now link to the configured frontend dashboard instead of a
  backend-relative placeholder URL that returned 404 in the split frontend/backend setup.

### Quality gates
- Full quality gate: backend 647 passed + 2 skipped; frontend and extension tests/builds passed.
- Training unit tests: 15 passed; `ruff` and `mypy` clean.
