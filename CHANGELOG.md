# CHANGELOG.md — CyberShield Native Build

> Append one entry per milestone or significant change. Format: `## [M16] 2026-12-09 — Hardening, E2E, documentation, production scripts

## [Business-Portal] 2026-12-16 — Business Website, Self-Service Config & Member Credential Generation

### Added
- **Business & Product Website** (`frontend/src/pages/LandingPage.tsx`, `frontend/src/index.css`, `/product` route in `AppRouter.tsx`): animated public website with a two-column hero, interactive 6-stage Threat-to-Resilience Engine live preview (auto-advancing with WCAG Pause/Play control), interactive 4-role workspace explorer (`Company Admin`, `Dept / Team Manager`, `Business Employee`, `Individual`), compositor-safe spring hover/reveal motion respecting `prefers-reduced-motion`, plus **Sign in**, **Personal sign up**, and **Register business** CTAs.
- **Business Registration with Initial Configuration** (`backend/app/schemas/identity.py`, `backend/app/services/identity.py`, `backend/app/api/v1/identity.py`, `frontend/src/pages/RegisterPage.tsx`): `POST /identity/register-organisation` accepts country, timezone, approved email domains, member visibility policy, k-anonymity threshold, and starter department, creating versioned `CompanySettings` and the starter `Department` automatically.
- **Manager, Employee & Credential Provisioning** (`backend/app/schemas/org.py`, `backend/app/services/org.py`, `backend/app/api/v1/admin.py`, `frontend/src/pages/admin/EmployeesPage.tsx`):
  - Added `GET /admin/managers`, `POST /admin/managers/{user_id}/reset-password`, optional immediate credential generation on `POST /admin/managers/invite` and `POST /admin/employees`, and `POST /admin/employees/{employee_id}/generate-credentials` (preserving personal account privacy if an unlinked personal user already exists).
  - Upgraded `/admin/employees` into a 3-tab People, Managers & Departments console with inline add forms, access-status badges, and a copyable Generated Login Credentials card.
  - Added Business setup quick-links on `AdminDashboardPage.tsx` and Member sign-in links on `LoginPage.tsx`.
- **Verification**: added `backend/tests/integration/test_business_onboarding.py` (2 tests) and `frontend/e2e/business-onboarding.spec.ts`; `./scripts/check.sh` passed (`639 passed, 2 skipped`, `82.22%` coverage) and Playwright E2E passed (`7/7`).

## [Fix-Audit] 2026-12-16 — End-to-End Polish, Context Isolation, Seeding & Live Verification

### Added
- **Unified database seeding** (`backend/scripts/seed_all.py`, `Makefile` `seed` target, `scripts/setup.sh`): idempotent single-command reset/seed running core org/campaign seed, super-admin, identity/platform RBAC sync, Learning Center, Assessments, Scenarios, Playbooks, Gamification, Plans, Twin backfill + snapshots, and synthetic study. Fixed `backend/scripts/seed.py` foreign-key ordering on empty databases by creating global `User` records before `Employee` rows.
- **Server-graded Learning knowledge checks**: added `POST /api/v1/learning/lessons/{slug}/knowledge-check` (`backend/app/api/v1/learning.py`) writing `EvidenceSource.KNOWLEDGE_CHECK` (weight `0.5`) to the Twin via `EvidenceService`, wired to the `"Check answers"` workflow in `frontend/src/pages/shared/LessonPlayerPage.tsx`.
- **Resilience Journey enhancements** (`backend/app/api/v1/cases.py`, `frontend/src/pages/shared/JourneyPage.tsx`): added `qr_text` and `incident_description` case analysis support, `"Try sample banking SMS"` demo action, stage-specific Teach/Practise/Defend/Improve panels, and adaptive next-scenario linking.

### Fixed
- **Backend quality gate**: resolved `ruff`, `mypy`, `bandit` (`B110` / `# nosec B106`), and `pytest.ini` marker/asyncio warnings across `pyproject.toml`, `models/identity.py`, `services/{assessment,auth,identity}.py`, `api/v1/{auth,identity,me}.py`, and integration tests.
- **Personal ↔ Organisation context isolation & role guards**: respected `ctx == "personal"` and `membership_id` claims in `api/deps.py`, handled `user.company_id is None` in `me.py`, `url_scans.py`, `reports.py`, `notifications.py`, and `assistant.py`, upgraded `ContextSwitcher.tsx` (Personal workspace option + badge + Enter submit), avoided employee-only `/me/*` 403s on `MyDashboardPage.tsx`, and restricted `/org-culture/interventions` + policy writes in `OrgCulturePage.tsx` to `company_admin`.
- **Responsive layout & navigation polish**: added mobile header + slide-over navigation drawer in `AppShell.tsx` (verified zero horizontal overflow at `390x844`), fixed `ManagerDashboardPage.tsx` team campaign/culture links, added Twin readiness horizontal bars in `TwinPage.tsx`, replaced raw emoji icons with Material Symbols (`LandingPage.tsx`, `RegisterPage.tsx`, `OnboardingPage.tsx`, `GamificationPage.tsx`), and replaced `window.location.href` full reloads with SPA navigation across shared pages.

### Verified
- **`./scripts/check.sh`**: exit `0` — `ruff` clean (`214 files`), `mypy` clean (`161 source files`), `bandit` `0` issues, `pytest` **637 passed, 2 skipped** (`82.09%` coverage), frontend `tsc` + `vitest` **9 passed** + `vite build`, extension `tsc` + `vitest` **7 passed** + `build`.
- **Playwright E2E (`npx playwright test`)**: **6 passed (6/6)** across `e2e/cybershield.spec.ts` and `e2e/n16-journeys.spec.ts`.
- **Live multi-role browser audit**: desktop (`1280x800`) and mobile (`390x844`) traversal across public, employee, team manager, company admin, and super admin portals plus Journey 6-stage loop and `ContextSwitcher` completed with zero console/page errors, zero HTTP 403/404/500 responses, and zero mobile horizontal overflow.

## [N16] 2026-12-12 — Hardening, Tests, Docs (part 1: quality gate + E2E + docs) — direction update Part 7, N16

### Added
- **Quality gate green** (`scripts/check.sh`): ruff check + format clean (app + tests), mypy clean,
  bandit 0 issues, full suite **617 passed / 2 skipped**, frontend + extension tsc/vitest/build green.
- **Coverage gates** for the new direction packages (twin, analyser, scenario, identity) measured in
  check.sh; global floor 80%; per-package actuals vs targets recorded honestly in TEST_REPORT.md §2b.
- **Playwright E2E — three N16 acceptance journeys** (`frontend/e2e/n16-journeys.spec.ts`), all
  passing: (1) individual Threat-to-Resilience banking-SMS journey, (2) org k-suppression + privacy
  boundary, (3) platform admin content review. Honest note on the shared login rate limiter in
  TEST_REPORT.md §4b.
- **New unit tests** `tests/unit/test_scenario_selector.py` (15 tests) for the adaptive-selector logic.
- **Docs:** README rewritten to the new direction; `docs/COMPARISON.md` (honest positioning + required
  disclaimer); `docs/MIGRATION.md` (old-to-new map); `docs/demo-script.md` new-direction 10-min demo;
  TEST_REPORT.md §2b + §4b.

### Fixed
- **ToolkitPage.tsx** TS error (`field.note` unknown rendered as ReactNode) — now type-guarded.
- **bandit B105** false positive on a point-reason enum — `# nosec B105`.
- **ruff** cleanup across tests (import sorting, trailing newlines, unused args/vars, line length).

## [N15] 2026-12-12 — Frontend & Brand Consolidation (part 1: public pages + onboarding) — direction update Part 7, N15

### Added
- **W-35 LandingPage** (`/` for logged-out visitors): public landing/about with the tagline
  "Beyond Awareness. Towards Cyber Resilience.", a "What CyberShield is / is NOT" section (spec 1.4/1.5),
  and sign-in / get-started CTAs. RootRedirect now shows the landing page instead of redirecting to /login.
- **W-36 RegisterPage** (`/register`): individual + organisation registration tabs wired to
  /identity/register and /identity/register-organisation. LoginPage links to /register.
- **W-40 OnboardingPage** (`/onboarding`, all authenticated roles): guided first-run flow — welcome →
  baseline assessment player (26 questions, "starting snapshot", skippable but nudged) → results with the
  illustrative-index disclaimer → next steps. Wired into AppRouter under RequireAuth.
- **WCAG 2.1 AA fixes**: RegisterPage label↔input association (htmlFor/id + aria-describedby);
  OnboardingPage fieldset/legend + role=progressbar + aria-live + aria-pressed on options.
  Browser-verified.
- **Empty/loading/error states audit**: audited every screen; fixed NotificationsPage silent error
  swallow (now a role=alert banner). AssistantPage already surfaces errors as a chat message.
- **Context switcher** (personal ↔ org): `GET /identity/memberships` backend endpoint + `ContextSwitcher`
  UI in the AppShell sidebar footer (lists org memberships, password-confirmed switch via
  /identity/switch-context). Fixed a bug: identity /login and /switch-context user dicts lacked the
  role, causing /denied after a switch — now both return `role`. Browser-verified end-to-end.
- tsc + vite build clean; all pages browser-verified (registration + full onboarding 26/26 + context switch).

### Decisions
- Context switcher (personal ↔ org) DEFERRED to a dedicated auth-migration pass — recorded in
  DECISIONS.md. The frontend still uses legacy /auth/login (single-context); the identity login does not
  yet return memberships, so a switcher needs coordinated backend + frontend auth migration. Deferred to
  avoid regressing the working login flow (migration rule: never delete working features).

### Note
- The registration endpoint is rate-limited 5/hour (N16 security control) — verified working.

## [N14] 2026-12-12 — Evaluation / Study Mode (direction update Part 7, N14)

### Added
- **Schema** (`app/models/study.py` + migration `nd2e6f1b8a4c`, 3 PLATFORM-scope tables, reversible):
  study_protocols (random_seed stored, is_synthetic flag), study_participants (pseudonymous codes,
  no direct identifiers), study_measurements.
- **StudyService**: consent text, protocol CRUD, participant registration, informed consent +
  blocked randomised arm assignment (reproducible from the stored seed), withdrawal, measurement
  recording, anonymised export (no owner_user_id — N-10).
- **Study API** (`app/api/v1/study.py`, 9 routes, super-admin guarded except consent-text).
- **scripts/analyze_study.py**: descriptive stats + Wilcoxon + Mann-Whitney U + effect sizes; refuses
  < 2 participants/arm and synthetic studies; writes STUDY_RESULTS.md only from real data. scipy added
  (dev/analysis only, recorded in THIRD_PARTY.md).
- **scripts/seed_study.py**: clearly-labelled synthetic demo study (excluded from results).
- **docs/EVALUATION.md**: design, ethics, threats to validity.
- **Frontend** `StudyPage.tsx` (`/platform/study` + 'Study mode' nav).
- **Tests**: `test_study_api.py` (12 integration).

### Baseline
pytest **598 passed / 2 skipped** (was 586 after N13 — +12; never dropped); ruff clean; mypy 161 files
clean; bandit clean (B311 nosec on research RNG); tsc + vite build clean. Browser-verified: study page
+ synthetic demo badge; analyze_study.py end-to-end (synthetic refused, real study analysed, <2/arm
refused).

## [N13] 2026-12-12 — Reporting V2 (direction update Part 6.8)

### Added
- **report_type enum**: INDIVIDUAL_V2 + ORGANISATION_V2 (migration `nc5d1e4a9b3f`, UPPERCASE labels;
  existing 8 types untouched).
- **ReportingV2Service** (`app/services/reporting_v2_service.py`): individual + organisation reports
  with the THREE exact sections ("Learning progress", "Simulated behaviour", "Independently verified
  technical findings") + the 1.4 disclaimer. Individual: readiness profile, assessment results,
  strengths/weaknesses, learning progress, next steps, history. Organisation: workforce readiness,
  department comparison, completion, simulation performance, common gaps, interventions.
- Generator delegates V2 types; API generates V2 synchronously as JSON. Employee scope allows
  individual_v2 (N-1 boundary).
- **Frontend**: ReportsPage lists the V2 types; `/my/reports` route + 'My reports' nav for employees.
- **Tests**: `test_reporting_v2_api.py` (7 integration).

### Baseline
pytest **586 passed / 2 skipped** (was 579 after N12 — +7; never dropped); ruff clean; mypy 158 files
clean; bandit clean; tsc + vite build clean. Browser-verified: employee individual_v2 (readiness 66
"Developing", 3 sections, disclaimer), admin organisation_v2 (3 departments, 3 sections, disclaimer).

## [N12] 2026-12-12 — Platform Administration Portal (direction update Part 6.7)

### Added
- **Schema** (`app/models/platform_admin.py` + migration `nb2c7d0e3f8a`, 5 tables, reversible, applied
  to live + test DBs): platform_plans, platform_subscriptions (STUB, no payments), platform_ai_config,
  platform_security_settings, content_review_items.
- **Seed** (`scripts/seed_plans.py`): 4 plans. Super-admin via `scripts/create_super_admin.py`.
- **PlatformAdminService** (`app/services/platform_admin_service.py`): plans + subscription (seat
  limits), AI config (+ connection test that NEVER blocks, N-3), security settings, content review
  workflow, platform analytics (aggregates only).
- **Platform admin API** (`app/api/v1/platform_admin.py`, 12 routes, super-admin guarded).
- **Frontend** `PlatformAdminPage.tsx` (`/platform/admin` + 'Platform admin' nav).
- **Tests**: `test_platform_admin_api.py` (10 integration).

### Baseline
pytest **579 passed / 2 skipped** (was 569 after N11 — +10; never dropped); ruff clean; mypy 157 files
clean; bandit clean (B310 fixed); tsc + vite build clean. Browser-verified: analytics (real live
aggregates), plans, AI connection test fails gracefully, security toggles, review workflow
(submit -> approve).

## [N11] 2026-12-12 — Organisation Security Culture Intelligence (direction update Part 6.6)

### Added
- **Org culture settings** on CompanySettings (`app/models/company_settings.py` + migration `na1b5c9d2e7f`,
  reversible): members_visibility (aggregate_only default for NEW orgs), external_lookups_enabled (OFF
  default, N-5), security contact, reporting_links, k_threshold (default 5). Data-fix: existing orgs keep
  manager_individual (spec tie-break 6).
- **Readiness presentation mapping** (`app/risk/constants.py`): READINESS_TIERS (Needs focus / Building /
  Developing / Strong / Resilient) + readiness_label() + READINESS_DISCLAIMER. Old TIERS kept for compat.
- **OrgCultureService** (`app/services/org_culture_service.py`): org/department dashboards, intervention
  recommendations, k-anonymity suppression, visibility-policy gate. Personal data NEVER exposed.
- **Org culture API** (`app/api/v1/org_culture.py`, 6 routes). Manager/admin guarded.
- **Frontend** `OrgCulturePage.tsx` (`/admin|department|team/org-culture` + 'Security culture' nav).
- **Tests**: `test_org_culture_api.py` (3 unit + 7 integration incl. k-suppression + employee 403).

### Baseline
pytest **569 passed / 2 skipped** (was 559 after N10 — +10; never dropped); ruff clean; mypy 154 files
clean; bandit clean; tsc + vite build clean. Browser-verified: org dashboard (readiness 66 "Developing"
across 52 members), departments, interventions, settings (migrated org = manager_individual, external
lookups OFF, k=5), employee -> /denied (privacy boundary).

## [N10] 2026-12-12 — Gamification + Certificates (direction update Parts 5.4, 5.5)

### Added
- **Schema** (`app/models/gamification.py` + migration `n9c4e8a1b6d2`, 10 tables, reversible, applied
  to live + test DBs): point_ledger (append-only), badges, user_badges, streaks, levels, challenges,
  challenge_progress, org_leaderboard_settings (OFF by default, N-7), user_leaderboard_optouts,
  certificates (public verification code).
- **Seed data** (`scripts/seed_gamification.py`): 14 badges, 7 levels, 4 challenges (idempotent).
- **GamificationService** (`app/services/gamification_service.py`): points with daily cap (200) +
  diminishing returns + idempotency (N-7: mastery/improvement only, never speed); levels derived from
  lifetime points; streaks (>=1 meaningful action/day, one freeze/week); badges (idempotent);
  challenges; certificates (random 128-bit URL-safe code, content hash, public verification, revoke).
- **Gamification API** (`app/api/v1/gamification.py`, 12 routes incl. PUBLIC `/verify/{code}`).
- **Frontend** `GamificationPage.tsx` (`/my/progress` + 'My progress' nav) and PUBLIC
  `VerifyCertificatePage.tsx` (`/verify/:code`, no auth).
- **Tests**: `test_gamification.py` (9 unit) + `test_gamification_api.py` (13 integration).

### Baseline
pytest **559 passed / 2 skipped** (was 537 after N9 — +22; never dropped); ruff clean; mypy 152 files
clean; bandit clean; tsc + vite build clean. Browser-verified: public certificate verification works
without login, hides the holder name by default, shows revoked state, and awards the
first_certificate badge.

## [N9] 2026-12-12 — Personal Defense Toolkit (direction update Part 6.5)

### Added
- **Toolkit registry** (`app/data/toolkit/registry.py`): 10 tools — email phishing analyser, suspicious
  URL analyser, domain intelligence checker, browser-only password strength, account security
  checklist, MFA security guide, mobile security checklist, privacy assessment, data breach response,
  Digital Safety Checkup. `validate_registry()` enforces 10 tools, valid Twin dimensions, and that the
  password tool is BROWSER_ONLY.
- **Static content** (`app/data/toolkit/content.py`): account + mobile checklists, MFA guide (SMS vs
  authenticator vs passkeys vs hardware keys), privacy questionnaire, breach decision tree. No item
  requests credentials.
- **Schema** (`app/models/toolkit.py` + migration `n8b2c6d9f3a7`, 2 tables, reversible, applied to
  live + test DBs): toolkit_runs (PERSONAL, non-sensitive metadata only), checklist_progress (PERSONAL).
- **ToolkitService** (`app/services/toolkit_service.py`): tool runs, checklists (completing an item
  writes tool_use twin evidence weight 0.2 via EvidenceService — the single write path), domain
  intelligence (SSRF-guarded safe fetch; every field shows source + "unavailable"), privacy scoring,
  Digital Safety Checkup (Twin + checklists + runs).
- **Toolkit API** (`app/api/v1/toolkit.py`, 13 routes). The password tool NEVER receives the password.
- **Frontend** `frontend/src/pages/shared/ToolkitPage.tsx` + `/my/toolkit` route + 'Defense toolkit'
  nav: 10-tool hub, zxcvbn browser-only password tool, checklists, MFA guide, privacy questionnaire,
  breach tree, Digital Safety Checkup, recent runs.
- **zxcvbn ^4.4.2 (MIT)** recorded in docs/THIRD_PARTY.md (open-source-first rule).
- **Tests**: `test_toolkit.py` (14 unit) + `test_toolkit_api.py` (13 integration).

### Baseline
pytest **537 passed / 2 skipped** (was 510 after N8 — +27; never dropped); ruff clean; mypy 149 files
clean; bandit clean; tsc + vite build clean. Browser-verified: the password tool made **0 network
requests** while typing (zxcvbn local) and the server never persists the password.

## [N8] 2026-12-12 — Incident Companion (direction update Part 6.4)

### Added
- **11 authored incident playbooks** (`app/data/playbooks/incident_playbooks_v1.py`), one per
  category: suspicious link clicked, password entered on fraudulent site, suspected account takeover,
  stolen social account, financial scam, suspicious application, suspected malware, lost/stolen device,
  unauthorised account activity, accidental confidential-data disclosure, suspected ransomware. Each
  has triage questions, urgency, ordered containment, per-platform securing, verification,
  what-NOT-to-do, escalation (generic — no invented numbers), prevention lessons. N-6 disclaimer on
  every playbook. `validate_playbooks()` enforces the schema + the no-credential-request rule.
- **Incident schema** (`app/models/incident.py` + migration `n7f0a4b8e2c5`, 3 tables, reversible,
  applied to live + test DBs): incident_playbooks (PLATFORM), incident_reports (PERSONAL),
  incident_steps (PERSONAL append-only workflow progress).
- **Seed** `scripts/seed_incidents.py` (idempotent; 11 playbooks).
- **IncidentService** (`app/services/incident_service.py`): eight-state workflow machine (understand
  -> assess -> prioritise -> guide -> secure -> verify -> document -> educate; server-enforced order —
  no skipping, no backwards, educate terminal); playbook access; incident lifecycle; append-only step
  audit; narrative recording.
- **Incidents API** (`app/api/v1/incidents.py`, 9 routes): categories, playbook, start, list, detail,
  advance, narrative, HTML export (what happened + timeline + disclaimer), opt-in share via
  share_grants. Personal scope: cross-user access is 404.
- **Frontend** `frontend/src/pages/shared/IncidentPage.tsx` + `/my/incidents` route + 'Incident
  companion' nav item: 11-category picker, playbook preview, 8-state workflow rail, state-specific
  guidance, document-step narrative, export + opt-in share, incident list + timeline. N-6 disclaimer
  always visible.
- **Tests**: `test_incident_service.py` (13 unit: workflow machine, 11 playbooks validate,
  no-credential rule, disclaimer), `test_incident_api.py` (11 integration: full journey, skip rejected
  409, export, share, privacy boundary).

### Fixed
- **Latent CSS design-token bug**: pages referenced bare `var(--accent)`, `var(--border)`, `var(--card)`,
  `var(--muted-foreground)`, `var(--background)`, `var(--foreground)` but `index.css` only defined
  `--color-*` theme tokens, so these resolved to unset (transparent backgrounds / low-contrast text —
  primary buttons were invisible). Added a `:root` block mapping the bare vars to the theme tokens.
  Fixes the Incident page AND the same latent bug on UrlScanner/Assistant/Settings pages.

### Baseline
pytest **510 passed / 2 skipped** (was 486 after N7 — +24; never dropped); ruff clean; mypy 144 files
clean; bandit clean; tsc + vite build clean. Verified end-to-end in the browser.

## [N7] 2026-12-12 — Threat-to-Resilience Engine (direction update Part 6.1)

### Added
- **Case schema** (`app/models/resilience.py` + migration `n6e9f3a7c1d4`, 8 tables, reversible,
  applied to live + test DBs): resilience_cases (PERSONAL six-stage journey), case_artifacts
  (AES-256-GCM encrypted, never plaintext), case_analyses, case_steps (append-only audit),
  case_recommendations (explainable), case_practice_sessions, case_defense, case_twin_updates.
- **CaseService** (`app/services/case_service.py`): server-enforced state machine (discover ->
  analyse -> teach -> practise -> defend -> improve -> closed; no skipping, no backwards, closed is
  terminal); encrypted artifact storage; input validation (6 types, 256 KiB cap).
- **Cases API** (`app/api/v1/cases.py`, 8 routes): DISCOVER submit, list, journey view, ANALYSE
  (runs N6 deterministic analysers on decrypted content), stage advance, recommendation, defence,
  IMPROVE (writes twin evidence via EvidenceService + snapshot + close, auto-advances remaining
  stages). Personal scope: cross-user access is structurally impossible (404).
- **Tests**: `test_case_service.py` (14 unit: state machine, encryption round trip, input
  validation), `test_case_api.py` (9 integration: full banking-SMS journey, cannot-skip-to-Improve,
  encrypted-not-plaintext, twin-evidence write, privacy boundary, invalid input).

### Baseline
pytest **486 passed / 2 skipped** (N6 was 463 / 2 — never dropped). ruff clean, mypy 140 source
files clean, bandit clean.

## [M16] 2026-12-09 — Hardening, E2E, documentation, production scripts

## [N6] 2026-12-12 — Analysers + Assistant Upgrade (direction update Parts 6.2, 6.3, 6.6)

### Added
- **Shared analyser output schema** (`app/schemas/analyser.py`): `AnalyserResult` + `VerdictClass`
  (likely_malicious | suspicious | no_strong_indicators | insufficient_evidence — never "Safe" per
  spec 1.4), `Indicator` with `basis: verified | assumed`, missing_evidence, verify_safely,
  recommended_actions, limitations, analyzer_version.
- **Email analyser** (`app/services/analyser/email.py`, deterministic, no LLM): stdlib `email`
  parsing; display-name/free-mail mismatch, Reply-To mismatch, SPF/DKIM/DMARC "not present, cannot
  verify" when absent, body-cue lexicon (urgency/authority/threat/payment/credential/secrecy), link
  display-vs-href mismatch (HTML anchors + plain text), lookalike-domain edit distance. Versioned
  lexicon `app/data/lexicons/email_cues_v1.json`.
- **SMS/chat analyser** (`app/services/analyser/sms.py`, deterministic, no LLM): sender-type
  detection (phone/short-code/alphanumeric), urgency/account-blocked/OTP/payment/verification-link
  cues, generic impersonation categories (bank/courier/government/telecom — NOT brand lists),
  shortened-link detection, WhatsApp patterns (verification-code request, "hi mum" family
  impersonation, job/investment offers). Versioned lexicon `app/data/lexicons/sms_cues_v1.json`.
- **Prompt-injection defence** (`app/services/analyser/injection_defence.py`): untrusted-content
  delimiter wrapping (`<<<UNTRUSTED_DATA>>>`), injection-defence system-prompt fragment,
  `post_filter_output()` (credential requests / links-not-in-evidence / disable-security),
  `build_defended_messages()`. Test set of 15 injection strings (English override, hidden HTML,
  base64, Roman-Urdu/Urdu, unicode escapes, jailbreak phrasings).
- **Ollama native provider** (`app/llm/ollama.py`): `OllamaClient` with `/api/chat` (JSON schema in
  `format`), `/api/embed`, `/api/tags` connection test; `LLM_PROVIDER` setting (openai_compatible
  default | ollama); never raises when down. Existing OpenAI-compatible client unchanged.
- **Tests**: `test_email_analyzer.py` (9), `test_sms_analyzer.py` (12), `test_injection_defence.py`
  (29), `test_ollama_client.py` (7) — 57 new tests.

### Fixed
- N4 migration `n4c7d9e2f5a1_n4_personal_twin.py`: enum labels corrected to UPPERCASE to match the
  applied schema (SQLAlchemy stores enum `.name`). File-only fix; no DB change.

### Baseline
pytest **463 passed / 2 skipped** (N5 was 406 / 2 — never dropped). ruff clean, mypy 136 source
files clean, bandit clean.

## [M16] 2026-12-09 — Hardening, E2E, documentation, production scripts

## [N5] 2026-12-12 — Simulation Laboratory (direction update Part 5.3)

### Added
- **Scenario schema** (`app/models/scenario.py` + migration `n5d8e2f6a4b2`, 3 tables):
  scenario_definitions (PLATFORM; 13 categories, 8 channels, difficulty 1-5, steps/indicators JSON),
  scenario_sessions (PERSONAL), scenario_decisions (PERSONAL, append-only, latency). Reversible.
- **Seed** (`scripts/seed_scenarios.py`, additive + idempotent): 26 authored scenarios (13 categories
  x 2), difficulty levels 1-4, original content, fictional organisations only, sandbox mocks.
- **Service + API** (`app/services/scenario.py`, `app/api/v1/scenarios.py`, 8 routes): categories,
  list, deterministic adaptive selector (lowest twin dimension -> base difficulty, no repeat within
  14 days), detail, start, record decision, complete (evaluate + write practice twin evidence +
  debrief), personal sessions. Ownership boundary enforced (cross-user 404).
- **Tests**: `tests/integration/test_scenario_api.py` (8 tests: catalogue, adaptive selector, engine
  loop writing twin evidence, double-complete 409, unknown 404, cross-user privacy boundary).

### Baseline
- Test suite: 406 passed / 2 skipped (was 398 / 2 after N4). ruff clean, mypy 130 files clean,
  bandit clean.

## [N4] 2026-12-12 — Personal Cybersecurity Twin + Recommendations (direction update Part 4)

### Added
- **Twin schema** (`app/models/twin.py` + migration `n4c7d9e2f5a1`, 2 append-only tables):
  twin_evidence (13 dimensions, 4 evidence kinds, origin personal/org) and twin_snapshots
  (calc_version twin-v1, per-dimension score/confidence/trend/evidence_count). Reversible.
- **Scoring engine** (`app/services/twin.py`): deterministic (calc_version twin-v1). 180-day half-life
  decay, prior pseudo-evidence, per-kind scores, renormalised kind weights, confidence bands, trend vs
  30-days-ago, "Not assessed" for empty dimensions. verified_technical excluded from the index.
- **EvidenceService** (`app/services/evidence.py`): the ONLY write path to twin_evidence (Part 1.2a),
  with source-type kind mapping + default weights/values. Legacy adapter maps old security events to
  Twin dimensions (credential_hygiene splits 50/50 across two dimensions).
- **Recommendation engine** (`app/services/recommendations.py`): deterministic ranking by
  (50 - score + confidence bonus); lessons/toolkit/playbooks/assessment with explainable reasons.
- **Twin API** (`app/api/v1/twin.py`, 5 routes): profile, dimension detail, recommendations, evidence
  export, snapshot. Personal-scope (no owner-id param); every score carries the illustrative-index
  disclaimer.
- **Legacy backfill** (`scripts/backfill_twin_evidence.py`): idempotent conversion of legacy
  SecurityEvents to twin evidence (skips events whose employee has no linked account).
- **Tests**: `tests/integration/test_twin_api.py` (11 tests: scoring determinism/bounds, decay,
  verified_technical exclusion, not-assessed handling, API personal scope + disclaimer) and
  `tests/security/test_twin_contract.py` (3 contract tests enforcing the single-write-path rule).

### Baseline
- Test suite: 398 passed / 2 skipped (was 384 / 2 after N3). ruff clean, mypy 127 files clean,
  bandit clean.

## [N3] 2026-12-12 — Assessments (direction update Part 5.2)

### Added
- **Assessment schema** (`app/models/assessment.py` + migration `n3b5c7d9e2f4`, 6 tables):
  question_bank (parallel forms A/B, item statistics), assessment_definitions, assessment_attempts
  (append-only), attempt_answers (append-only), assessment_results, reassessment_schedules. Additive +
  reversible (proven upgrade/downgrade/upgrade on a DB copy). Uses DO-block enum guards.
- **Seed content** (`scripts/seed_assessments.py`, additive + idempotent): 130 original questions
  across all 13 twin dimensions (10 per dimension, ≥8 required), alternating forms A/B, with
  explanations and difficulty ratings; a baseline "Starting snapshot" definition (2 per dimension,
  pass_mark 0, labelled non-comprehensive). Original/authored content.
- **Assessment service + API** (`app/services/assessment.py`, `app/api/v1/assessments.py`, 6 routes):
  list/get definitions, start attempt (frozen question set, NO answer key in the response), submit
  (server-side scoring, per-dimension breakdown, item statistics, best-result marking, reassessment
  scheduling), personal results, platform item statistics. Ownership boundary: a user cannot read or
  submit another user's attempt (404, existence never leaks).
- **Tests** (`tests/integration/test_assessment_api.py`, 9 tests): catalogue, detail, start with
  no-answer-leak assertion, submit + score, results, double-submit 409, statistics aggregates-only,
  unknown 404, and a cross-user privacy-boundary test.

### Changed
- Test fixtures that delete `user_accounts` now clear the assessment personal tables first
  (FK order-independence).

### Baseline
- Test suite: 384 passed / 2 skipped (was 375 / 2 after N2). ruff clean, mypy 122 files clean,
  bandit clean.

## [N2] 2026-12-12 — Learning Center (direction update Part 5.1)

### Added
- **Learning Center schema** (`app/models/learning.py` + migration `n2a4b6c8d0e1`, 13 tables):
  learning_categories, courses, lessons, lesson_blocks, knowledge_checks, knowledge_check_questions,
  learning_paths, learning_path_items, enrollments, lesson_progress, course_progress, content_versions,
  legacy_training_map. Additive + reversible (proven upgrade/downgrade/upgrade on a DB copy).
  Existing training_modules/questions untouched; legacy_training_map preserves old public token links.
- **Seed content** (`scripts/seed_learning.py`, additive + idempotent): 9 categories (A-I), 21 lessons
  (12 migrated modules + 9 original so every category has ≥2), 21 knowledge checks (63 questions),
  4 learning paths, legacy maps. Original/authored content.
- **Learning Center API** (`app/api/v1/learning.py`, 9 endpoints): categories, courses (filterable),
  course/lesson/path detail, lesson progress, enrol, my progress. PLATFORM catalogue readable by any
  authenticated user; PERSONAL progress keyed to identity (no owner-id param → no cross-user access).
  Knowledge-check answers stay server-side.
- **Tests**: tests/integration/test_learning_api.py (8 tests: catalogue, no-answer-leak, enrol,
  progress, 401/404). Baseline 367→**375 passed / 2 skipped** (never dropped).
- **Test isolation fix**: conftest resets the slowapi limiter per test (cross-test pollution was
  hanging the rate-limiting test).

### Changed
- DECISIONS.md records N2 decisions 15–19 (uppercase enum convention, personal-tables FK to
  user_accounts.id, server-side answer scoring, additive seed, limiter reset).

## [N1] 2026-12-12 — Identity and scopes (direction update Part 3)

### Added
- **Global identity model** (`app/models/identity.py`): `User` (global, case-insensitive unique email),
  `Membership` (User↔Company with role/department/consent), `PlatformRoleRow` (super_admin),
  `LegacyUserMap`, `ShareGrant` (the ONLY org→personal-item path; per-item, revocable, audited).
  `employees.user_id` nullable FK so a roster entry can be claimed by a real account.
- **Additive reversible migration** `n1a3f5c7d9e2` — creates users/memberships/platform_roles/
  legacy_user_map/share_grants + 4 enums + employees.user_id; backfills from user_accounts; leaves
  user_accounts untouched. Proven upgrade→downgrade→upgrade on a DB copy; applied to live DB.
- **Identity service** (`app/services/identity.py`): individual registration + email verification,
  org registration, invitation acceptance, leaving an org, context switching, TOTP MFA (pyotp;
  encrypted secret at rest, hashed recovery codes).
- **PersonalScopedRepository** (`app/repositories/personal_scoped.py`): owner-scoped queries,
  404-not-403 across users (no existence leak).
- **Identity API** (`app/api/v1/identity.py`, 9 rate-limited non-enumerating endpoints): register,
  register-organisation, accept-invitation, login, switch-context, mfa/setup, mfa/verify,
  org-visibility (N-2 transparency), verify-email.
- **JWT contexts**: `create_access_token` gained backward-compatible `ctx` + `membership_id` claims.
- **Tests**: 19 privacy (tests/security/test_identity_privacy.py) + 10 integration API
  (tests/integration/test_identity_api.py). Baseline 338→**367 passed / 2 skipped** (never dropped).
- **Dependencies**: pyotp 2.12.5 (MIT) added to requirements.txt + docs/THIRD_PARTY.md; also pinned
  pgvector, argon2-cffi, PyJWT, slowapi, email_validator that were installed but undeclared.

### Changed
- DECISIONS.md records N1 decisions 11–14; progress.md handover note added; requirements.txt synced.

## [M16] 2026-12-09 — Hardening, E2E, documentation, production scripts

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