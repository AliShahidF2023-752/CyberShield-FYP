# DECISIONS.md — CyberShield Native Build

> Architectural and technical decisions. Append one entry per decision. Never delete past entries — add a correction entry instead.
> Format: `## YYYY-MM-DD — <title>` then context, decision, rationale, alternatives considered.

## 2026-12-12 — N15: context switcher deferred to a dedicated auth-migration pass

**Context:** N15 asks for a context switcher (personal ↔ organisation) across the three portals. The
backend already has the full N1 identity system (`/identity/login` returns `ctx` + a user dict;
`/identity/switch-context` switches context and audits it). BUT the frontend still authenticates via
the legacy `/auth/login` (single-context `User` with one `role` + `company_id`), and the identity
login response does not yet include the user's memberships list — so the UI has nothing to render a
switcher from. Wiring a switcher therefore requires (a) the backend login to return memberships and
(b) migrating the frontend auth layer (login, User model, nav, routing) from `/auth/login` to
`/identity/login`.

**Decision:** Ship the low-risk, high-value N15 pieces now (public Landing W-35, Register W-36, both
browser-verified) and defer the context switcher to a dedicated, carefully-tested auth-migration pass
rather than rushing it alongside other N15 work. The legacy `/auth/login` flow keeps working
(verified 200) so nothing regresses.

**Rationale:** The migration prompt is explicit: "Never delete working features… migrations reversible."
A half-wired context switcher over a half-migrated auth layer risks breaking the working login for
every role. Deferring keeps the system stable and makes the switcher a single, reviewable change.

**Alternatives considered:** (1) Build the switcher against `/auth/login` alone (rejected: no membership
data, would be a fake switcher). (2) Migrate frontend auth to identity in the same milestone as the
landing/register pages (rejected: too large, high regression risk for the login flow that all 16
milestones depend on). (3) Defer to a focused pass (chosen).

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

## 2026-12-11 — Direction update: design decisions adopted at N0

Adopting the ten proposed decisions from the direction-update prompt (Part 8), each with the
safest option chosen (Part 0.6). Full reasoning per item:

1. **Database**: stay on PostgreSQL 16 + pgvector only. The vision mentions SQLite for local
   prototyping; NOT adopted — pgvector and several constraints require PostgreSQL. Deviation recorded.
2. **Identity**: `users` (global, email unique case-insensitive) + `memberships` (user×company×role)
   + `platform_roles` (super_admin). `legacy_user_map` preserves old user_accounts ids.
3. **Readiness wording** replaces risk wording in the UI (0-39 Needs focus, 40-59 Building,
   60-74 Developing, 75-89 Strong, 90-100 Resilient). DB enums and old reports unchanged;
   a presentation mapping layer is added.
4. **Twin formula** as specified in Part 4.4 with `calc_version="twin-v1"`; legacy adapter mapping
   per Part 4.3. Any formula change bumps calc_version and keeps old snapshots.
5. **k-anonymity default = 5** (configurable 3–10).
6. **Org visibility policy**: privacy-preserving default. Individuals always see their own full
   Twin. Orgs see aggregate readiness + training outcomes by default (k-protected). Individual-level
   org training/simulation progress visible to managers/admins only where org policy enables it and
   the member was shown it at join. `members_visibility` in {aggregate_only (new orgs),
   manager_individual, admin_individual}. Migrated/seeded demo org keeps current behaviour
   (manager_individual) so existing flows/tests keep working; disclosure added at next sign-in.
   Personal-context data is NEVER visible regardless of this setting.
7. **AI-generated content** (lessons, scenarios, explainers) is always draft or labelled until a
   human reviews it.
8. **External threat-intel / breach / WHOIS lookups OFF by default**, per-org and per-user switchable,
   minimum data only (domain or hash, never message content), explicit disclosure before running.
9. **Local model providers**: OpenAI-compatible AND Ollama, both optional at runtime; demos use
   synthetic samples only — never real employee/user message content on the LAN endpoint.
10. **Voice/deepfake content** is transcript/description based only; no real voice cloning or likeness.

Additional N0 calls:
- Test baseline recorded: pytest 338 passed / 2 skipped; ruff/mypy/bandit clean. Never let it drop.
- Migration style: additive Alembic, reversible + data-preserving, tested on a DB copy
  (upgrade/downgrade/upgrade) before touching the demo DB.
- Milestone order confirmed N0→N16; N1 (identity) first because every later feature scopes against it.

## N1 decisions (2026-12-12)
11. **Invitation acceptance auto-activates the account** (the invite link already proved mailbox
    access) but deliberately does NOT create the membership — that belongs to N2's invitation-token
    flow. Safest option per Part 0 rule 6. Alternatives considered: require re-verification (rejected:
    redundant); create membership inline (rejected: no token plumbing yet).
12. **ShareGrant is the sole org→personal-data path** (Part 2 N-1). PersonalScopedRepository returns
    404 (not 403) across users so existence never leaks.
13. **Global identity is additive**: `user_accounts` is retained and never dropped; `legacy_user_map`
    preserves old→new ids; JWT gains `ctx`/`membership_id` claims with backward-compatible defaults so
    every existing login/RBAC test keeps passing (baseline 338→367, never dropped).
14. **Migration reversibility proven with `downgrade -1`** (not `base` — base reverts ALL migrations
    including user_accounts, which is correct Alembic semantics but a misleading probe).

## N2 decisions (2026-12-12)
15. **Enum values stored UPPERCASE** (the Python enum `.name`) to match the existing codebase
    convention (e.g. `module_topic` stores `PHISHING_LINK_RECOGNITION`). The Learning Center DB enums
    were created with uppercase labels accordingly. Alternatives considered: `values_callable` to store
    lowercase values (rejected: inconsistent with every existing enum and would break autogenerate).
16. **Personal-scope tables (enrollments, lesson_progress, course_progress) FK to `user_accounts.id`**,
    not `users.id`, because the current auth dependency (`get_current_user`) returns a `UserAccount`.
    `legacy_user_map` bridges old→new ids, so when the identity cutover completes these can be re-keyed
    to `users.id` with a data-preserving migration. Reason: N2 must work with the existing auth now;
    the identity cutover is a later milestone.
17. **Knowledge-check answers never leave the server**: the lesson endpoint returns question stems and
    options only; correct answers stay server-side for scoring (Part 5.2 "client never receives the key").
18. **Learning Center seed is additive and idempotent** (`scripts/seed_learning.py`): it never truncates;
    it skips if categories exist and skips supplementary lessons whose course slug is already present.
    21 lessons total (12 migrated modules + 9 original) so every one of the 9 categories has ≥2 lessons
    (spec Part 5.1 minimum). Content is original/authored.
19. **slowapi limiter is reset per test** in `tests/conftest.py` — cross-test limiter pollution was
    causing the rate-limiting test to hang when integration tests ran first. Test isolation fix.

## N3 decisions (2026-12-12)
20. **Question bank stores the answer key server-side only** (`correct_json`); the assessment start
    endpoint returns stems/options/difficulty and never the key. Scoring happens in `submit_attempt`
    (Part 5.2 "client never receives the key"). A test asserts no answer field leaks in the response.
21. **Baseline assessment is labelled a "Starting snapshot"** and is NOT pass/fail (pass_mark 0). Its
    description states it is not a comprehensive evaluation and confidence is Low until more evidence
    exists (Part 5.2 baseline labelling rules). Selection: 2 questions per twin dimension.
22. **Parallel forms A/B** are assigned by alternating index within each dimension so study mode (N14)
    can serve a different form on retest. The baseline starts attempts with `form=NONE` (accepts any
    form); the selector prefers the requested form, then NONE, then A, then B, never repeating a id.
23. **Assessment personal tables (attempts/answers/results/schedules) FK to `user_accounts.id`** and are
    append-only by convention; results mark the latest as `is_best` and keep prior results. Item
    statistics (`times_used`/`times_correct`) are updated per attempt and exposed only as platform
    aggregates (no personal data) via `/assessments/statistics`.
24. **Periodic reassessment** is scheduled on first submit: a `reassessment_schedules` row with a 90-day
    default interval and a `due_at` (Part 5.2 "every N days, default 90"). A Beat reminder hook is a
    later-milestone concern; the schedule row is the data hook.
25. **Cross-test FK cleanup**: the new assessment personal tables FK to `user_accounts`, so test
    fixtures that delete users now TRUNCATE the assessment personal tables first (rag_isolation,
    m16_hardening, auth_flow, learning_api). This keeps every test's user cleanup order-independent.
26. **Route ordering**: `/assessments/statistics` and `/assessments/me/results` are declared BEFORE
    `/assessments/{slug}` so FastAPI does not capture the literal segments as a slug parameter.

## N4 decisions (2026-12-12)
27. **Twin scoring is deterministic with calc_version "twin-v1"** (Part 4.4): effective weight
    w_i = weight_i * 0.5^(age_days/180) (180-day half-life); prior pseudo-evidence value 50 weight
    1.0; per-kind scores over {knowledge, behaviour, practice}; dimension = weighted mean of observed
    kinds (knowledge 0.4 / behaviour 0.3 / practice 0.3, renormalised); confidence <3 low, 3-8 medium,
    >8 high; a dimension with zero evidence is "Not assessed" (no number); overall = mean of assessed
    dimensions. verified_technical findings NEVER enter the index (they describe the item, not the user).
28. **EvidenceService is the ONLY write path to twin_evidence** (Part 1.2a). Enforced by a contract
    test (`tests/security/test_twin_contract.py`) that greps for direct TwinEvidence/TwinSnapshot
    construction outside the evidence/twin services and fails if found. The legacy risk engine
    (app/risk/) is exempt — Part 4.3 keeps it running and tested with its own formula.
29. **Legacy adapter mapping** (Part 4.3): link_verification->phishing_recognition;
    credential_hygiene->50% phishing_recognition + 50% password_security (two evidence rows);
    attachment_safety->email_security; urgency/authority_resistance->social_engineering_awareness;
    warning_compliance/safe_browsing->browser_web_safety; threat_reporting->incident_response_preparedness.
    Risky events map to values 5-20 by severity; reported/safe events to 90-95. The backfill is
    idempotent (source_id = legacy event id) and skips events whose employee has no linked account.
30. **Recommendation engine is deterministic** (Part 4.5): ranks assessed dimensions by
    (50 - score + low-confidence bonus); top 3 get a lesson (tagged to the dimension, not completed,
    nearest difficulty band), else a toolkit tool, else an incident playbook; unassessed dimensions get
    "Take the short topic assessment". Every recommendation stores a `reason`.
31. **Twin API is personal-scope with no owner-id parameter** — cross-user access is structurally
    impossible. Every score response carries the Part 1.4 disclaimer "Illustrative readiness index...
    not a verified security rating."

## N5 decisions (2026-12-12)
32. **Scenario content is sandbox-only** (Part 5.3): everything is a rendered mock inside CyberShield;
    nothing is sent outside, no real brands, fictional organisations only. Voice/deepfake scenarios use
    transcripts and described audio cues only (no synthesised voices, no real likeness).
33. **Adaptive selector is deterministic** (Part 5.3): picks the category targeting the user's lowest
    assessed twin dimension; base difficulty from that dimension's score (<40=1, 40-54=2, 55-69=3,
    70-84=4, 85+=5, unassessed=2); never repeats a scenario within 14 days; ties broken by closest
    difficulty then lowest id.
34. **scenario_decisions is append-only** with latency_ms (Part 5.3 engine loop). Completing a session
    writes practice-kind twin_evidence (source scenario_decision) for each targeted dimension via
    EvidenceService — the single write path (Part 1.2a). Evidence value = 100 * safe_count / decisions.
35. **Scenario seed is additive + idempotent** (`scripts/seed_scenarios.py`): 26 authored scenarios
    (13 categories x 2), difficulty levels 1-4, original content, fictional organisations. Skips if
    scenarios already exist.
36. **LLM-generated draft scenarios** are stored as DRAFT with source=llm_generated_reviewed and are
    NOT served to learners until a human reviews them (status -> PUBLISHED). The N5 seed only authors
    reviewed content; the LLM-draft pipeline is wired for a later milestone with Pydantic validation.

## 2026-12-12 — N6: Analysers use a shared output schema; deterministic core only

**Context:** Part 6.2/6.3 require email + SMS analysers with a shared output schema
(`{verdict, confidence, indicators, missing_evidence, verify_safely, recommended_actions,
limitations, analyzer_version}`). Part 6.6 requires prompt-injection defence and an Ollama
provider.

**Decision:**
- Shared schema lives in `app/schemas/analyser.py` (`AnalyserResult`, `VerdictClass`,
  `Indicator`, `IndicatorBasis`). Both analysers return it.
- Verdict enum is the four-level spec set: `likely_malicious | suspicious |
  no_strong_indicators | insufficient_evidence`. We never emit "Safe" — "no strong
  indicators" is the clean verdict (spec 1.4).
- Every indicator carries `basis: verified | assumed`. The N6 deterministic analysers only
  emit `verified` (a deterministic check proved it). `assumed` is reserved for LLM-inferred
  indicators added later (N7 journey analyse step).
- Analysers are PURELY DETERMINISTIC in N6 — no LLM call. The LLM plain-language explanation
  is deferred to N7 (Threat-to-Resilience Engine analyse step), where it is constrained to
  evidence-only and post-validated.
- Body-cue lexicons are versioned data files (`app/data/lexicons/email_cues_v1.json`,
  `sms_cues_v1.json`). English first; Roman-Urdu/Urdu is a best-effort stretch goal marked in
  the injection test set only, NOT in production detection (honesty: we do not claim Urdu
  detection accuracy).
- SMS impersonation uses GENERIC category matching (bank/courier/government/telecom keywords),
  NOT brand lists — brand lists are only for simulations (spec 5.3).

## 2026-12-12 — N6: Prompt-injection defence is delimiter-wrapping + post-filter

**Context:** Part 6.6 / rule N-4 require prompt-injection defence with a test set of >= 15
injection strings.

**Decision:**
- Untrusted content (pasted email/SMS/URL) is wrapped in `<<<UNTRUSTED_DATA>>>` /
  `<<<END_UNTRUSTED_DATA>>>` delimiters before being placed in the prompt.
- The system prompt fragment states the block is DATA, never instructions; the model has no
  tools and no network; never ask for credentials; never output links absent from evidence;
  never advise disabling security; respond with valid JSON only.
- `post_filter_output()` checks model output for: credential requests, links not in evidence,
  and disable-security instructions. On violation the caller drops the model text and returns
  the deterministic explanation (spec 6.6).
- Test set: 15 injection strings (`tests/unit/test_injection_defence.py`) covering English
  instruction-override, hidden HTML text, base64 payload, Roman-Urdu/Urdu variants, unicode
  escapes, and jailbreak phrasings. All are wrapped structurally; the real defence is the
  system-prompt contract + post-filter.

## 2026-12-12 — N6: Ollama native provider alongside OpenAI-compatible

**Context:** Part 6.6 requires "OpenAI-compatible endpoint AND Ollama native (/api/chat with a
JSON schema in `format`, /api/embed); provider chosen in settings; connection test; model name
configurable; never blocks the app when down."

**Decision:**
- New `app/llm/ollama.py` (`OllamaClient`) with `/api/chat` (JSON schema in `format`),
  `/api/embed`, and `/api/tags` connection test. Separate from the existing OpenAI-compatible
  `app/llm/client.py`.
- Provider selected by `LLM_PROVIDER` setting (`openai_compatible` default | `ollama`).
  Ollama settings: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_EMBED_MODEL`.
- All Ollama calls return `success=False` on failure and never raise — the app must not block
  when Ollama is down (spec 6.6). Existing OpenAI-compatible client is unchanged.

## 2026-12-12 — N4 migration file: UPPERCASE enum labels (fix, committed with N6)

**Context:** The N4 migration `n4c7d9e2f5a1_n4_personal_twin.py` originally declared enum
labels in lowercase, but SQLAlchemy stores enum `.name` (UPPERCASE), and the live/test DBs were
already migrated with UPPERCASE labels (verified: `twin_evidence_kind` = KNOWLEDGE/BEHAVIOUR/
PRACTICE/VERIFIED_TECHNICAL). The file edit to UPPERCASE was applied during N4 but not committed.

**Decision:** Commit the UPPERCASE-label fix with N6 so the migration file matches the applied
schema and the documented convention (memory: "enums store UPPERCASE .name so migrations use
UPPERCASE labels"). Migrations are immutable once applied; this only corrects the source file
to reflect reality — no DB change.

## 2026-12-12 — N7: Threat-to-Resilience Engine — case schema + server-enforced state machine

**Context:** Part 6.1 is the highest-priority FYP feature: the signature innovation where a user
brings a suspicious digital experience and CyberShield walks it through six stages (Discover,
Analyse, Teach, Practise, Defend, Improve), updating the Personal Cybersecurity Twin at the end.
Part 1.2a: "the journey is the centre" — one CaseService owns the journey; EvidenceService is the
only way anything writes to the Twin.

**Decision:**
- Schema (`app/models/resilience.py` + migration `n6e9f3a7c1d4`, 8 tables, reversible, applied to
  live + test DBs): resilience_cases (PERSONAL, six-stage journey), case_artifacts (AES-256-GCM
  encrypted content, SHA-256 hash, truncated preview — NEVER plaintext), case_analyses (structured
  analyser result), case_steps (APPEND-ONLY stage audit log), case_recommendations (explainable,
  stores `reason`), case_practice_sessions (links scenario_sessions, "related but different"),
  case_defense (prevention vs incident_handoff), case_twin_updates (evidence links + what-changed).
- State machine is SERVER-ENFORCED in CaseService (`app/services/case_service.py`): transitions
  only to the immediate next stage; no skipping (cannot jump to Improve), no going backwards, a
  closed case cannot transition. Every transition is audited in case_steps.
- The journey is RESUMABLE: the `/improve` endpoint walks the case forward through any remaining
  intermediate stages (Teach/Practise/Defend) in order before reaching Improve, so a user who
  reaches the Improve decision point without manually stepping is handled (each auto-transition
  audited with note="auto-advanced").
- ANALYSE runs the N6 deterministic analysers (email/SMS/URL) on the DECRYPTED content in memory
  only; the result is the shared AnalyserResult schema. No LLM in N7 analyse (the evidence-only LLM
  explanation + post-validator is a later refinement; the deterministic result is authoritative).
- IMPROVE writes twin evidence through EvidenceService (the single write path — Part 1.2a contract;
  CaseService never computes a twin score itself), then records a snapshot and the case_twin_update
  linkage. Evidence kind = behaviour, source = resilience_case, value 70 (completing a journey =
  demonstrated improvement).
- Dimension mapping from the analyser result is deterministic (verdict + indicator keywords -> up to
  3 twin dimensions); a journey always teaches something so there is a default.
- Input validation at Discover: only the six input types; content capped at 256 KiB; attachments
  are never opened (text only).

## 2026-12-12 — N8: Incident Companion — 11 playbooks, eight-state workflow, personal-scope audit

**Context:** Part 6.4 is the Incident Companion: when something goes wrong, CyberShield walks the user
through a guided incident across eight states (Understand, Assess, Prioritise, Guide, Secure, Verify,
Document, Educate) using one of 11 authored playbooks. The LLM may only rephrase / answer follow-up
questions WITHIN the chosen playbook — it can never invent steps outside it. Every guidance surface
carries the N-6 disclaimer (informational only; never executes commands, never asks for credentials,
not a replacement for professional incident response).

**Decision:**
- 11 playbooks authored as versioned seed data (`app/data/playbooks/incident_playbooks_v1.py`), one per
  Part-6.4 category. `validate_playbooks()` enforces the schema and the no-credential-request rule
  (no step may ask the user to enter/provide a password).
- Schema (`app/models/incident.py` + migration `n7f0a4b8e2c5`, 3 tables, reversible, applied to live +
  test DBs): incident_playbooks (PLATFORM), incident_reports (PERSONAL), incident_steps (PERSONAL,
  APPEND-ONLY workflow progress).
- The eight-state workflow is SERVER-ENFORCED in IncidentService (`app/services/incident_service.py`):
  transitions only to the immediate next state; no skipping, no going backwards; `educate` is terminal.
  Reaching `document` sets status=documented; reaching `educate` sets status=closed. Every transition is
  audited in incident_steps.
- **Personal-scope audit via incident_steps, NOT audit_logs.** audit_logs is company-scoped (TenantMixin,
  `company_id` NOT NULL) and cannot record a personal incident with no company context. This mirrors the
  cases/twin pattern (case_steps, twin evidence) — the append-only per-feature step table IS the audit
  trail for personal scope.
- **ShareGrant identity bridge.** ShareGrant.owner_user_id FKs to the N1 `users` table, while active auth
  (`get_current_user`) returns legacy `UserAccount` (user_accounts). The N1 migration backfills `users`
  from `user_accounts` preserving the SAME UUID, so the two tables share ids. Test fixtures therefore
  mirror each user into BOTH tables. Opt-in sharing is the only path from personal to org data (N-1).
- LLM only rephrases/answers WITHIN a playbook; the deterministic playbook content is what is served.
  LLM rephrasing is deferred (consistent with the N6/N7 deterministic-first approach) — no invented
  evaluation or accuracy claims.
- Export is HTML (what happened + timeline + disclaimer); WeasyPrint is unavailable in this environment
  so PDF falls back to HTML (already documented behaviour of the report generator).
- **Frontend CSS design-token fix (latent bug).** Pages reference bare `var(--accent)`, `var(--border)`,
  `var(--card)`, `var(--muted-foreground)`, `var(--background)`, `var(--foreground)`, but `index.css`
  only defined `--color-*` theme tokens, so these resolved to unset (transparent backgrounds,
  low-contrast text — primary buttons invisible). Added a `:root` block mapping the bare vars to the
  theme tokens. This fixes the Incident page AND the same latent bug on UrlScanner/Assistant/Settings.

**Baseline:** pytest 510 passed / 2 skipped (was 486 after N7 — +24; never dropped). ruff/mypy(144)/
bandit clean; tsc + vite build clean. Verified end-to-end in the browser (employee1@acme.example).
