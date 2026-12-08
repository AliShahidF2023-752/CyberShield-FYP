# changes.md — CyberShield Native Build: Append-Only Change Log

> Append one entry per work session or significant fix. Never edit past entries — add a correction entry instead.
> Format: `## YYYY-MM-DD HH:MM TZ — <title>` then bullet lines (what changed, files, tests, next).
> Milestone-level entries mirror CHANGELOG.md; this file is the finer-grained agent working log.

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