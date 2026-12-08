# AGENT.md — CyberShield Native Build: Operating Rules

> **Spec of record:** `/Users/alishahid/Desktop/projectfyp/2_Build_Prompts/CyberShield_Master_Build_Prompt_Extended.md` (Parts A–L).
> **Build plan:** `/Users/alishahid/Desktop/projectfyp/.hermes/plans/2026-12-08_234814-cybershield-native-build-plan.md`
> **State files:** `progress.md` (what's done / next task) · `changes.md` (append-only log) · this file (rules).
> If this file and the repository disagree, **the repository wins** — update this file to match.

## 0. Resume protocol (read before ANY session writes code)

**Execution mode: build directly in the main session. Do NOT use subagents (delegate_task) — user directive, 2026-12-09.**

1. Read `progress.md` in full. It names the current milestone and the exact next task.
2. Read `changes.md` tail (last ~30 lines) for recent decisions/fixes.
3. Run `git log --oneline -5` and `git status` — trust the repo over the state files.
4. Continue from the named next task. Never restart a completed milestone.
5. Unclear requirement → choose the SAFEST option, record it in `DECISIONS.md`, continue. Never invent requirements.

## 1. Absolute operating rules (from spec §0)

- Senior full-stack + security engineer building CyberShield end to end.
- Work milestone by milestone (M1–M16, then P2-1..P2-3 per plan).
- After EVERY milestone: (1) app runs, (2) tests pass, (3) docs updated, (4) **exactly one commit**, (5) print short status (built / how to run / test results), (6) **STOP and wait for "continue"**.
- Never leave the repo broken. Never claim a feature complete unless code + integration + tests + working user flow exist.
- Never skip tests or security rules to go faster. Prefer a smaller complete implementation over a larger incomplete one.
- Never use mocked campaign outcomes in the final demo. Never invent evaluation numbers (URL validation computes from real files).

## 2. Non-negotiable security rules (spec §2 — verify per milestone)

1. **Tenant isolation:** every company-owned table has `company_id`; all queries via tenant-scoped repositories; managers scoped to team/department; cross-tenant access returns 404 (tested).
2. **Closed roster:** simulated emails only to consenting employees of the company; free-text recipients impossible.
3. **Authorisation checkbox mandatory** before launch; audited with actor, time, policy version, target snapshot, hashed IP, UA.
4. **Simulated sign-in page NEVER sends or stores typed values** — only `{form_submitted: true}`.
5. **Local AI only.** No cloud LLM/external AI API, ever. LLM down → fallback to 15 built-in templates.
6. No raw IPs (salted hash), passwords Argon2id, tokens stored hashed, original URLs AES-256-GCM encrypted.
7. Browser extension sends only a salted domain hash — never URLs or history.
8. Managers see awareness data only, never personal data beyond need.
9. **Append-only:** security_events, risk_score_history, training_attempts, audit_logs, llm_call_logs, browser_security_events.
10. Simulation emails carry a visible simulation header; links only to the platform's own domain; no real brands, no malware, no real credential capture.

## 3. Technology constraints (spec §3 — NO DOCKER)

- Backend: Python 3.12 (uv-managed), FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery + Beat.
- DB/cache: PostgreSQL 16 + pgvector (native, brew keg-only), Redis (already running 127.0.0.1:6379).
- Frontend: React 18, Vite, TypeScript, Tailwind, Radix/shadcn, React Hook Form + Zod, Recharts, React Router, TanStack Query.
- Dev mail: Mailpit (localhost). Production: SMTP.
- Local LLM: OpenAI-compatible endpoint (LAN server from old repo `.env`: base `http://202.163.113.50:1230/v1`, model `qwen3.6-35b-a3b`; embeddings on `:1231`). Verify health before relying on it; fallback paths are first-class features.
- PDF: WeasyPrint (HTML fallback documented if unavailable). Tests: pytest, Hypothesis, Vitest, Playwright, ruff, mypy, bandit.
- `scripts/setup.sh` + `setup.ps1`, `scripts/dev.sh` (honcho/Procfile), `scripts/prod/` (systemd + Caddy). Everything documented in README. One Linux machine or Windows+WSL target; currently developed on macOS.

## 4. Repository layout (spec §4)

```
PROJECT/                      ← repo root (git init here)
  backend/app/{api,core,models,repositories,services,schemas,tasks,llm,risk,urlscan,rag,reports}
  backend/alembic/  backend/tests/
  frontend/src/{pages,components,features,lib}
  extension/  scripts/  docs/
  DECISIONS.md  CHANGELOG.md  AGENT.md  progress.md  changes.md
```

## 5. Tie-break rules (resolved ambiguities — recorded in DECISIONS.md at M2)

- **Part G data model wins over §5 entity list** ("create exactly these tables"). §5 `teams` → manager/department scoping; `consents` → columns on `employees`; `tracking_tokens` → `campaign_targets`; `kb_documents/kb_chunks` → `document_embeddings` (pgvector 768-d).
- **Seed:** 1 demo company, 3 departments, 12 managers, 40 employees, 15 templates, 12 training modules, KB docs, 1 Super Admin (Part G volume table beats §5's "60 employees").
- **Screen numbering:** W-01..W-34 per spec Part J / `3_Stitch/CyberShield_Stitch_Changes_v2.md`. The older `CyberShield_Stitch_Prompts.md` (W-01..W-28) is STALE — never follow it.
- **Old repo (`~/Desktop/projectfinalyear`):** previous Docker-based build, same team's code. Port proven logic (risk formulas, token hashing, SSRF guard, sanitiser) with attribution notes in `docs/THIRD_PARTY.md`. No Docker, no docker-compose in the new repo. GoPhish = ideas only, never code.
- **Design system:** navy #1F4E79, canvas #F9F9FD, white cards, 1px borders, 8px radius, Inter; risk colours always with text + icon; WCAG 2.1 AA.

## 6. Definition of Done (per milestone, spec §14)

Runs from clean machine with documented steps · tests pass · no secrets committed · §2 rules verified for what was touched · DECISIONS/changes/README updated · exactly one commit · status printed · stop.

Final acceptance = spec Part L checklist (all 40 UCs, demo script, isolation tests, clean-machine setup, full doc set, 34 screens, reuse documented).