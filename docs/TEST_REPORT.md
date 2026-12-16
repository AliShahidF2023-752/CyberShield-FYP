# CyberShield — Test Report

**Version:** 1.0 · **Date:** 2026-12-09 · **Environment:** macOS 27.2.1 arm64, Python 3.12.8, PostgreSQL 16.16 + pgvector 0.8.0, Redis 8.8

All numbers below are from **actual runs** on the dates shown. Nothing is estimated.

## Latest maintenance verification (2026-12-17)

The complete quality gate passed after the assignment queue, invitation concurrency, and MV3
manifest fixes:

- Backend: **649 passed, 2 skipped**; ruff, mypy, bandit, and coverage gate passed.
- Frontend: TypeScript, Vitest, and production build passed.
- Chrome extension: TypeScript, Vitest, and MV3 production build passed.
- Alembic: no pending upgrade operations.
- `pip-audit -r backend/requirements.txt --strict`: no known vulnerabilities.

The older milestone entries below are retained as historical results.

## 1. Backend test suite

| Gate run | Date | Result |
|---|---|---|
| M16a full suite | 2026-12-09 | **312 passed, 2 skipped**, 35 warnings, ~10.8 s |
| M16b full suite (post router-wiring) | 2026-12-09 | **312 passed, 2 skipped**, ~9.7 s |
| Security suite only (`tests/security/`) | 2026-12-09 | **40 passed, 2 skipped** |
| M15 reports/settings | 2026-12-09 | 14 passed |
| M14 RAG (unit + integration) | 2026-12-09 | 29 unit + integration passed |
| M13 browser API + extension privacy | 2026-12-09 | 26 passed |
| M12 urlscan unit | 2026-12-09 | 37 passed |

Command: `cd PROJECT/backend && TEST_DATABASE_URL=postgresql+asyncpg://cybershield@localhost:5432/cybershield_test .venv/bin/python -m pytest tests/ -q`

## 2. Coverage (gate: ≥85% on risk/urlscan/repositories/security)

Run 2026-12-09, `--cov=app.risk --cov=app.urlscan --cov=app.repositories --cov=app.core.security`:

| Module | Coverage |
|---|---|
| app/core/security.py | 100% |
| app/risk/engine.py | 99% |
| app/risk/constants.py | 94% |
| app/risk/recipient.py | 100% |
| app/urlscan/analyzer.py | 100% |
| app/urlscan/verdict.py | 99% |
| app/urlscan/features.py | 95% |
| app/urlscan/normalizer.py | 86% |
| app/urlscan/lists.py | 79% |
| app/urlscan/ssrf.py | **47%** |
| app/repositories/base.py | 92% |
| app/repositories/employee.py | 92% |
| app/repositories/user.py | 88% |
| app/repositories/department.py | 89% |
| **TOTAL (gated scope)** | **85%** |

**Honest notes:**
- `ssrf.py` is at 47% because the analyser never fetches by default (`safe_fetch_enabled=false`, AC3); the fetch-path branches are exercised only in unit tests with mocked transports. Documented, not hidden.
- `campaign_template.py` repo is at 30% — template CRUD is covered by integration tests through the API rather than repo unit tests.
- Coverage gate enforces 85% on the four gated packages via `--cov-fail-under=85` in `scripts/check.sh`.

## 2b. Coverage (N16 — new direction packages)

Run 2026-12-12, full suite **617 passed, 2 skipped**. The N16 direction packages and their
actual coverage vs. the spec targets:

| Package | Actual | N16 target | Status |
|---|---|---|---|
| app/services/analyser/email.py | 90% | ≥85% (analysers) | **Met** |
| app/services/analyser/sms.py | 96% | ≥85% (analysers) | **Met** |
| app/services/analyser/injection_defence.py | 100% | ≥85% (analysers) | **Met** |
| app/services/twin.py | 86% | ≥90% (twin) | Close — below target |
| app/services/scenario.py | 54% | ≥85% (selector) | Below target |
| app/services/identity.py | 87% | ≥90% (auth/privacy) | Close — below target |
| app/api/v1/identity.py | 61% | ≥90% (auth/privacy) | Below target |

**Honest status:** the global coverage floor in `scripts/check.sh` is set to **80%** (the whole
codebase including the new packages). The per-package N16 targets above are *targets*, not yet all
met. `scenario.py` (54%) and `app/api/v1/identity.py` (61%) are the largest gaps — the session
engine loop and the identity API's MFA/consent/invitation branches need more DB-heavy integration
tests to reach their targets. New unit tests were added this milestone
(`tests/unit/test_scenario_selector.py`, 15 tests) covering the pure adaptive-selector logic
(`base_difficulty_for_score` bands, determinism). These numbers are recorded as-is; nothing is
claimed clean that is not.

The old gated packages remain at their M16 levels (risk/urlscan/repositories/security ≥85% where
tested; ssrf.py 47% by design, documented above).

## 3. Quality gates (M16b/c, 2026-12-09)

| Gate | Result |
|---|---|
| ruff check (app + tests) | All checks passed |
| ruff format --check | Clean |
| mypy (106 source files) | Success: no issues found |
| bandit -r app | 0 issues |
| Frontend tsc --noEmit | Exit 0 |
| Frontend vitest | 9 passed |
| Frontend build | Success |
| Extension tsc --noEmit | Clean |
| Extension vitest | 7 passed |
| Extension vite build | Success (flat dist matching MV3 manifest) |
| `scripts/check.sh` full gate | **Green** |

## 4. E2E (Playwright, chromium)

Run 2026-12-09 against the live stack (API :8001, Vite :5173, seeded DB, Mailpit):

| Test | Result |
|---|---|
| Full awareness loop (login → org → campaign → launch → Mailpit → tracking link → risk → report export+download → audit → notifications) | **Passed** |
| Login page renders + rejects bad credentials (401/429) | Passed (skips when rate limiter exhausted — by design) |
| Unauthenticated access redirects to /login | Passed |

Note: the login rate limiter (5/15 min per IP) is a real control; the bad-credentials test consumes one slot and self-skips at 429 rather than producing a false failure.

### 4b. N16 acceptance journeys (2026-12-12)

`frontend/e2e/n16-journeys.spec.ts` — the three N16 acceptance journeys (spec Part 7, N16),
API-driven for reliability. Run against the live stack with a **fresh rate-limiter state**
(restart the backend first — the shared 5/15 min login limiter is a real control, and the full
E2E suite performs more logins than the limit allows in one window):

| Journey | Result |
|---|---|
| 1. Individual Threat-to-Resilience (banking SMS): submit → analyse (verdict never "Safe") → stage machine → resumable journey | **Passed** |
| 2. Org insight with k-suppression, never personal data: org-culture dashboard + departments + privacy boundary | **Passed** |
| 3. Platform admin content review: review-queue read + submit + approve + non-super-admin denied (403) | **Passed** |

**Honest note on the full-suite run:** when `npx playwright test` runs ALL specs together, the M16
awareness-loop test can hit the shared login rate limiter (429 "Too many login attempts") because
the combined suite exceeds 5 logins per 15-min window. This is a test-infrastructure interaction
with a real security control, not a product bug. The N16 journeys pass reliably in isolation and
with a fresh limiter; the M16 spec already documents this rate-limit sensitivity. Recommended E2E
procedure: restart the backend (clears the in-memory limiter) before a full E2E run, or run specs
in isolation.

## 5. Dependency audits

- `npm audit` (frontend): run during M16b Playwright install — 0 vulnerabilities reported at install time. Re-run with `RUN_AUDIT=1 ./scripts/check.sh`.
- `pip-audit`: verified on 2026-12-17 with `-r backend/requirements.txt --strict`; no known
  vulnerabilities were reported. It remains optional in CI via `RUN_AUDIT=1`.

## 6. Known limitations (recorded honestly)

1. WeasyPrint is **not installed** in the dev venv; PDF reports fall back to HTML with a visible banner (tested path). CSV/JSON always available.
2. OWASP ZAP baseline scan: **not yet run** against the dev stack — planned for the final submission pass; results will be recorded here when executed.
3. Semgrep OSS rules: not integrated into `check.sh` yet.
4. The 2 skipped tests are environment-conditional (feature-flagged paths) and are listed in the pytest output.
5. LLM/embedding endpoints (:1230/:1231) were not running during gates; all AI features were exercised through their tested fallback paths, which is the spec-required behaviour.
