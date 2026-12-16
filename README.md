# CyberShield

**A Continuous Cyber Resilience Platform — Beyond Awareness. Towards Cyber Resilience.**

Final Year Project (BSMBC) — Saif Toor, Ali Shahid, Isa Khalid. Supervisor: Mr. Nabeel Ahsan.

## What is this?

CyberShield is an integrated cybersecurity awareness, learning, assessment, intelligence and
defence platform for **individuals and organisations**. Its signature feature is the
**Threat-to-Resilience Engine**: you bring a suspicious digital experience (an email, URL, SMS,
message, or an incident description) and CyberShield helps you Discover → Analyse → Teach →
Practise → Defend → Improve, updating your Personal Cybersecurity Twin along the way. A detection
result never ends with a verdict — it starts an improvement journey.

It serves two audiences in one platform:
- **Individuals** — a personal workspace (private by default) with learning, assessments, the
  Simulation Lab, the Incident Companion, the Personal Defense Toolkit, and a Personal
  Cybersecurity Twin across 13 dimensions.
- **Organisations** — security-culture intelligence in readiness language (not simplistic risk
  labels), authorised phishing simulations, adaptive scenario assignment, and privacy-protected
  (k-anonymity) aggregates. Managers never see the content of personal submissions.

AI runs **locally** (Ollama / OpenAI-compatible), so no message content leaves the deployment. It
is an education and defence tool, never an attack tool.

## What CyberShield is NOT

CyberShield is **not** antivirus, **not** EDR/XDR, **not** a SIEM, **not** a penetration-testing
framework, **not** a vulnerability-exploitation toolkit, **not** a network-monitoring platform, and
**not** a replacement for professional incident responders. It makes **no guarantee** that anyone
will never be compromised, and it never claims to inspect devices, accounts or networks it cannot
actually access. Every readiness score is an **illustrative readiness index** — "not a verified
security rating".

## Quick start (developer)

```bash
# One-time setup (installs PostgreSQL 16 + pgvector + Mailpit via Homebrew,
# creates .venv with Python 3.12, installs deps, creates databases)
./scripts/setup.sh

# Start everything (API :8001, Celery worker, Celery beat, Vite :5173, Mailpit :8025)
./scripts/dev.sh

# Health check
curl http://localhost:8001/api/v1/health
curl http://localhost:8001/api/v1/ready
```

Mailpit UI: http://localhost:8025 (development email capture).

## Current milestone

**Maintenance after N16** (migration milestones N0–N16; see `progress.md` for full status and
`changes.md` for the working log). The platform has migrated from an organisation-only
phishing-simulation tool to a dual-audience cyber-resilience platform. Latest verified backend
baseline: **644 passed / 2 skipped**; frontend and Chrome extension type checks, tests, and builds
also pass.

## Project structure

```
PROJECT/
  backend/          # FastAPI + SQLAlchemy 2 + Celery (Python 3.12, uv-managed venv)
  frontend/         # React 18 + Vite + TypeScript + Tailwind (from M5)
  extension/        # Manifest V3 browser extension (from M13)
  scripts/          # setup.sh, dev.sh, check.sh, prod/
  docs/             # architecture, security, ethics, user guides, test report
  sample-data/      # CSV fixtures for import demos and tests
  DECISIONS.md      # architectural decisions log
  CHANGELOG.md      # version history
  progress.md       # build state — read this first when resuming
  changes.md        # append-only session working log
  AGENT.md          # operating rules (incl. resume protocol)
```

## Documentation

- **Full spec:** `../2_Build_Prompts/CyberShield_Master_Build_Prompt_Extended.md`
- **Complete build plan:** `../.hermes/plans/2026-12-09_000522-cybershield-complete-project-plan.md`
- **Design system (Stitch v2):** `../3_Stitch/CyberShield_Stitch_Changes_v2.md`
- **Architecture:** `docs/ARCHITECTURE.md`
- **Security (STRIDE + controls):** `docs/SECURITY.md`
- **Ethics:** `docs/ETHICS.md`
- **Data scopes (personal/org/platform privacy boundary):** `docs/DATA_SCOPES.md`
- **Honest positioning comparison:** `docs/COMPARISON.md`
- **Old-to-new migration map:** `docs/MIGRATION.md`
- **Evaluation / study mode:** `docs/EVALUATION.md`
- **Test report (real numbers):** `docs/TEST_REPORT.md`
- **Third-party & attribution:** `docs/THIRD_PARTY.md`
- **User guides:** `docs/USER_GUIDE_{admin,team_manager,department_manager,employee}.md`
- **Demo script (10 min):** `docs/demo-script.md`
- **URL validation:** `docs/URL_VALIDATION.md`

## Notes

- Native install only — **no Docker anywhere** (spec §3).
- Development on macOS; production target is one Linux host (`scripts/prod/`).
- Development API port is **8001** (8000 is commonly occupied; see DECISIONS.md).

## License

FYP academic project. Open-source dependencies and licences are documented in `docs/THIRD_PARTY.md` (created in M16).
