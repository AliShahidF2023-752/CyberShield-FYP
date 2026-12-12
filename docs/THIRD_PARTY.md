# CyberShield — Third-Party Components & Attribution

**Version:** 1.0 · **Date:** 2026-12-09

Every dependency family used by CyberShield, its licence, and what it provides. Plus attribution for logic studied from prior work and an originality statement.

## 1. Backend (Python 3.12)

| Package | Version | Licence | Role |
|---|---|---|---|
| fastapi | 0.115.6 | MIT | Web framework |
| uvicorn | 0.34.0 | MIT/BSD | ASGI server |
| sqlalchemy | 2.0.36 | MIT | ORM (2.0 async style) |
| asyncpg | 0.30.0 | Apache-2.0 | Postgres async driver |
| alembic | 1.14.0 | MIT | Migrations |
| pgvector | 0.3.6 | MIT | Vector column type |
| pydantic / pydantic-settings | 2.10.5 / 2.7.0 | MIT | Schemas + config |
| pyjwt | 2.9.0 | MIT | JWT encode/decode |
| argon2-cffi | 23.1.0 | MIT/Apache-2.0 | Argon2id password hashing |
| cryptography | 43.0.3 | Apache-2.0/BSD | AES-256-GCM URL encryption |
| bleach | 6.2.0 | Apache-2.0 | HTML sanitisation |
| celery | 5.4.0 | BSD-3 | Background tasks |
| redis | 5.2.1 | MIT | Broker + rate-limit store |
| slowapi | 0.1.9 | Apache-2.0 | Rate limiting |
| pyotp | 2.12.5 | MIT | TOTP MFA (N1) |
| jinja2 | 3.1.5 | BSD-3 | Server-rendered public pages |
| structlog | 24.4.0 | Apache-2.0/MIT | Structured logging |
| aiosmtplib | 3.0.2 | MIT | Async SMTP (Mailpit in dev) |
| httpx | 0.28.1 | BSD-3 | Local LLM HTTP client |
| email-validator | 2.2.0 | OPL-2.1/OSI | Email schema validation |
| weasyprint | (optional) | BSD-3 | PDF reports; HTML fallback when absent |

Dev/test: pytest 8.3.4 (MIT), pytest-asyncio 0.25.0 (Apache-2.0), pytest-cov, ruff 0.8.5 (MIT), mypy 1.14.1 (MIT), bandit 1.8.2 (Apache-2.0).

## 2. Frontend (React 19 + Vite)

| Package | Version | Licence | Role |
|---|---|---|---|
| react / react-dom | ^19.3.1 | MIT | UI |
| react-router-dom | ^7.18.7 | MIT | Routing |
| @tanstack/react-query | ^5.108.7 | MIT | Server state |
| axios | ^1.22.0 | MIT | HTTP client |
| zxcvbn | ^4.4.2 | MIT | Browser-only password strength (N9 toolkit; password never leaves the page) |
| tailwindcss / @tailwindcss/postcss | ^4.3.5 | MIT | Styling (CSS-first v4) |
| vite / @vitejs/plugin-react | ^7.x / ^6.3.0 | MIT | Build |
| typescript | ^5.x | Apache-2.0 | Types |
| vitest / @testing-library/* | latest | MIT | Unit tests |
| @playwright/test | latest | Apache-2.0 | E2E |
| oxlint | ^1.94.0 | MIT | Linting |

## 3. Infrastructure (native — no Docker, spec §3)

| Component | Version | Licence | Role |
|---|---|---|---|
| PostgreSQL | 16.16 | PostgreSQL Licence | Primary datastore |
| pgvector | 0.8.0 (built from source) | PostgreSQL Licence | Vector similarity |
| Redis | 8.8 | RSALv2/SSPLv1 (dev only) | Celery broker, rate limits |
| Mailpit | latest | MIT | Dev SMTP sink (UI :8025) |
| Caddy (prod) | latest | Apache-2.0 | Reverse proxy + auto-HTTPS |

## 4. Local AI

- **Chat model:** OpenAI-compatible local endpoint (`http://localhost:1230/v1`, model `qwen3.6-35b-a3b` per `.env.example` LAN target `http://202.163.113.50:1230/v1`). Model weights governed by their own licence; CyberShield only calls the API.
- **Embeddings:** `nomic-embed-text` (768-d) at `:1231/v1`. Apache-2.0.
- **No cloud AI.** Every feature has a local fallback (spec rule 7).

## 5. Logic studied from prior work

The team's earlier repository (`projectfinalyear`) contained prototype implementations of several ideas. The following were **studied for approach, then re-implemented from scratch** for CyberShield (different stack: async SQLAlchemy 2, Argon2id, tenant-scoped repos, deterministic risk engine):

- Risk-score dimension weighting and decay concepts → re-derived as the Part H formula set in `app/risk/` (pure functions, fully tested).
- Tracking-link hashing approach → re-implemented as SHA-256 + prefix scheme in `app/services/tracking.py`.
- SSRF guard concepts → re-implemented in `app/urlscan/ssrf.py` with the analyser's no-fetch default.

No code was copied verbatim; the stack and structure differ throughout.

## 6. GoPhish

GoPhish (an open-source phishing framework) was **studied for ideas only** — specifically its campaign/workflow ergonomics and email-template structure. CyberShield shares no code with GoPhish, and its purpose differs fundamentally: GoPhish is an attack simulation tool; CyberShield is a consent-gated *defence-awareness* platform that never captures real credentials.

## 7. Originality statement

**Original work:** multi-tenant architecture with 404-isolation; the deterministic 9-dimension risk engine with decay/recurrence/tiers; the consent-closed-roster campaign pipeline; the never-stores-credentials simulated sign-in; the salted-domain-hash browser extension with server-side privacy enforcement; the local-AI-with-fallbacks RAG assistant; the 8-type report generator with audit-on-export; the MV3 extension build.

**Reused:** standard open-source libraries (table above) and conceptual ideas studied from GoPhish and the team's prior prototype (re-implemented, not copied).

**Datasets:** PhiUSIIL phishing-URL dataset (UCI #967, 235,795 rows, CC BY 4.0) used only by `scripts/validate_urlscan.py` to compute validation metrics from the real file — no numbers are hardcoded.
## 8. N6 analyser lexicons (original content, 2026-12-12)

The N6 email and SMS body-cue lexicons (`app/data/lexicons/email_cues_v1.json`,
`sms_cues_v1.json`) are **original authored content** written for CyberShield. They are
versioned data files (v1), English-first. The Roman-Urdu/Urdu injection strings in the
prompt-injection test suite are best-effort translations included for defence testing only —
they are NOT used in production detection, and no Urdu detection-accuracy claim is made.

No new third-party dependencies were added in N6: the email analyser uses the Python standard
library `email` package; the Ollama client uses the already-present `httpx`.

## 9. N14 study analysis (2026-12-12)

**New dependency:** `scipy` (BSD-3-Clause) — used ONLY by `scripts/analyze_study.py` for paired and
between-group statistical tests and effect sizes in the study-mode analysis. It is a dev/analysis
dependency, not part of the running application. numpy (BSD-3-Clause) was already present.
