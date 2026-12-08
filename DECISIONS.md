# DECISIONS.md — CyberShield Native Build

> Architectural and technical decisions. Append one entry per decision. Never delete past entries — add a correction entry instead.
> Format: `## YYYY-MM-DD — <title>` then context, decision, rationale, alternatives considered.

## 2026-12-09 — M1: Native install, no Docker

**Context:** Spec §3 mandates native install (no Docker). Existing old repo (`~/Desktop/projectfinalyear`) used Docker Compose but is complete (Aug 2026) and serves as reference only.

**Decision:** Build fresh native repo in `PROJECT/`. Install PostgreSQL 16, pgvector, Mailpit via Homebrew. Use uv-managed Python 3.12 venv. No docker-compose.yml anywhere in the new repo.

**Rationale:** Spec requirement. Also cleaner for FYP marking (shows native deployment understanding). Old repo code is same-team work; port proven logic (risk engine formulas, token hashing, SSRF guard) with attribution in THIRD_PARTY.md.

**Alternatives considered:** Fork old repo and strip Docker (rejected: too much cleanup, 28 migrations + complex compose files); Docker Desktop for dev (rejected: violates spec §3).

---

## 2026-12-09 — M1: API port 8001 (not 8000)

**Context:** Port 8000 already in use by a Python process on this Mac (verified 2026-12-09). Spec does not mandate a port.

**Decision:** Dev API runs on port 8001. Documented in README and `.env.example`. Production uses any port behind reverse proxy.

**Rationale:** Avoid conflict. User can kill the existing process if 8000 is preferred.

**Alternatives considered:** Kill existing process (rejected: unknown purpose); random port (rejected: harder to curl/remember).

---

## 2026-12-09 — M1: Dual Homebrew installs on this machine

**Context:** This Mac has two Homebrew prefixes: `/usr/local` (Intel/Rosetta brew, has postgresql@14) and `/opt/homebrew` (Apple Silicon brew, has pgvector 0.8.5 built for postgresql@17/18, redis 8.8). Spec wants PostgreSQL 16 + pgvector.

**Decision:** `scripts/setup.sh` targets `/opt/homebrew` (Apple Silicon brew) for postgresql@16 + pgvector + mailpit installs, since that prefix is where modern bottles land and where Redis already runs. The script detects the available brew and exports the right PATH. PostgreSQL 14 at `/usr/local` is left untouched. Data directory: `PROJECT/.pgdata` (project-local, avoids touching any system cluster).

**Rationale:** Robust across both brews; project-local data dir keeps everything self-contained and removable.

**Alternatives considered:** Use postgresql@14 (rejected: spec says 16); use system brew service (rejected: pollutes machine state, harder to clean up for FYP demo).

---

## 2026-12-09 — M1: asyncpg (async SQLAlchemy) instead of old repo's sync psycopg

**Context:** Old repo used sync SQLAlchemy + psycopg. Spec's FastAPI stack benefits from async; new repo is greenfield.

**Decision:** New backend uses `sqlalchemy[asyncio]` + asyncpg for the application; Alembic migrations may use sync driver for simplicity. Ported logic from old repo is re-typed async.

**Rationale:** Async matches FastAPI natively; avoids thread-pool sync calls in request path.

**Alternatives considered:** Keep sync psycopg (rejected: older pattern, more friction with Celery/httpx async code).