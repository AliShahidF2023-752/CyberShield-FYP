# CyberShield

**AI-Powered Adaptive Cybersecurity Awareness and Training Platform**

Final Year Project (BSMBC) — Saif Toor, Ali Shahid, Isa Khalid. Supervisor: Mr. Nabeel Ahsan.

## What is this?

One multi-tenant website where any organisation trains its people against cyber attacks: authorised phishing simulations, explainable risk scores, targeted training, and reports that prove improvement. AI runs locally, so no company data leaves the machine. It is an education tool, never an attack tool.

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

**M1 — Foundation** (in progress). See `progress.md` for full status and `changes.md` for the working log.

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