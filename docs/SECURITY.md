# CyberShield — Security

**Version:** 1.0 · **Date:** 2026-12-09

CyberShield is an authorised phishing-simulation and awareness platform. This document covers the threat model (STRIDE), the controls implemented, and the verification evidence.

## 1. STRIDE threat model

| Threat | Surface | Mitigation | Verified by |
|---|---|---|---|
| **S**poofing | Employee identity, simulation emails | JWT + Argon2id; simulation header on every sim email; links only to the platform's own domain; no real brands | `tests/security/test_m16_hardening.py` |
| **T**ampering | Campaign data, risk scores, audit logs | Append-only tables; campaign approval workflow (draft → pending → approved/rejected); risk engine versioned (`calculation_version=v1`) | audit immutability tests |
| **R**epudiation | Privileged actions (launch, export, settings change) | `audit_logs` with actor, action, timestamp, version; every report export audited (AC1) | `test_m15_reports_settings.py`, audit API tests |
| **I**nformation disclosure | Cross-tenant data, PII, URLs, IPs | Tenant-scoped repositories (404 on cross-tenant); AES-256-GCM URL encryption; salted IP hashes; simulated sign-in stores only `{form_submitted: true}`; extension sends only salted domain hashes | tenant isolation tests, `test_extension_privacy.py` |
| **D**enial of service | API endpoints | slowapi rate limits: login 5/15 min, assistant 30/h, public landing 60/h, report 20/h, url scans 20/user/h; CSV import capped 1 MB / 5000 rows | rate-limit tests (429 observed) |
| **E**levation of privilege | Role boundaries | 5 roles with server-side route guards; managers scoped to team/department; employee routes return own data only | role-escalation tests |

## 2. Authentication & session security

- **Passwords:** Argon2id (memory_cost 65536, time_cost 2, parallelism 1 — spec §6). DB inspection test proves no plaintext/BCrypt storage.
- **Lockout:** 5 failed attempts → 15-minute lock (`locked_until`).
- **Tokens:** JWT access 15 min, refresh 7 d, stored server-side hashed where persisted; single-flight refresh on the frontend.
- **Tracking tokens (sim links):** `secrets.token_urlsafe(16)`; DB stores SHA-256 hash + 8-char prefix; raw token appears only in the email link. Invalid/expired tokens render a neutral page and record nothing (UC-19 2a).

## 3. Tenant isolation (spec rule 1)

Every company-owned table carries `company_id`. Every query goes through a tenant-scoped repository. Cross-tenant access returns **404** (not 403 — avoids confirming resource existence). Managers are additionally scoped to team/department. Proven by 7 isolation tests (M2) plus role-escalation tests (M16a).

## 4. Input sanitisation & XSS

- Rich content passes through a **bleach**-based sanitiser that *raises* `SanitiserError` on forbidden tags (`<form>`, `<script>`, `<iframe>`) rather than silently stripping — a loud failure is safer than a quiet one.
- API responses are JSON; server-rendered public pages escape via Jinja2 autoescape.
- CSP: `script-src 'self'`, `frame-ancestors 'none'`; Permissions-Policy restricts camera/mic/geolocation.

## 5. SSRF guard (`app/urlscan/ssrf.py`)

The URL analyser never fetches by default (`safe_fetch_enabled=false`). When enabled: private/reserved IP blocks, max 5 redirects, 10 s timeout, 2 MB response cap.

## 6. Extension privacy (spec rules 7–8)

- The extension computes `SHA-256(salt + registrableDomain)` client-side (Web Crypto). Path and query never affect the hash.
- The server **additionally** rejects any event payload containing URL-like field names — privacy is enforced server-side, not just by client code.
- Enrolment requires explicit consent; employees can pause protection from the warning page.

## 7. Data retention

`AUDIT_RETENTION_YEARS = 7` (audit logs never deleted — regulatory keep). `LLM_LOG_RETENTION_DAYS = 90`. Retention expires `security_events`, `url_scans`, `llm_call_logs` past the company's `retention_days` (minimum 30, enforced by schema).

## 8. Secrets handling

All secrets from environment (`.env`, gitignored; `.env.example` committed). `SECRET_KEY`, `URL_ENCRYPTION_KEY` (AES-256-GCM), SMTP creds, LLM config. Bandit + grep audit in the quality gate; no secrets in code or tests.

## 9. AI safety (spec rule 7)

Risk scoring is **pure deterministic math** — `app/risk/` never calls an LLM. The LLM may only *explain* a score already computed. Every AI feature has a tested fallback: email generation → 15 built-in templates; embeddings → deterministic hashed vectors flagged `fallback_embedding=true`; assistant → refusal classifier runs *before* any model call. Out of scope (never implemented): cloud AI, SMS/voice phishing, reading real inboxes, DNS spoofing, malware delivery.

## 10. Verification evidence

- Security suite: `tests/security/` — 40 passed, 2 skipped (M16a gate).
- Full backend: 312 passed, 2 skipped.
- Gates: ruff clean · mypy 106 files · bandit 0 · coverage 85% on risk/urlscan/repositories/security.
- E2E: Playwright suite exercises login, RBAC redirect, report export + audit trail.