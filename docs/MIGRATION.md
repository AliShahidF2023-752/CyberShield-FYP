# CyberShield — Migration Map (Old → New)

This document maps the **existing** (pre-migration) assets to their **new** homes under the
dual-audience cyber-resilience direction. The migration was **additive** — working features were
kept, not deleted (spec PART 0.2). Every Alembic migration is reversible and data-preserving.

## Principle: reuse, do not rebuild

| Existing asset | New role |
|---|---|
| Tenant-scoped repositories, RBAC, audit log, consent, closed roster | Kept for the **Organisation portal**; extended with a **personal scope** (`PersonalScopedRepository`, `share_grants`). |
| Email phishing campaigns (wizard, approval, launch, Celery delivery, tracking, simulated pages) | Becomes the **email channel** of the Adaptive Threat Experience Engine for organisations; **unchanged behaviour**. |
| Local-LLM email generator + 15 fallback templates | Becomes the generator for the **scenario engine** (email scenarios); keeps its fallback rule. |
| 9-dimension risk engine and its events | Becomes **ONE evidence source** for the Twin (`legacy_risk_adapter`); stays deterministic and tested. |
| 12 training modules + questions | Migrated into the **Learning Center** content model and question bank (`legacy_training_map` keeps old assignments working). |
| URL analyser (rule-based, SSRF guard, AES-GCM storage) | Becomes an **analyser** used by the Threat-to-Resilience Engine, the assistant and the toolkit. |
| RAG assistant (pgvector) | Upgraded to the **AI Cybersecurity Assistant** (tutor + threat explainer + incident helper + org policy assistant). |
| Browser extension | Kept; stays optional ("browser security companion"). |
| Reports (8 types, WeasyPrint) | Extended with **individual reports** and **Reporting V2** (three exact sections + disclaimer). |
| Dashboards (team / department / organisation) | Become the **Organisation Security Culture Intelligence** views (readiness language, k-anonymity aggregates). |

## Identity migration (the biggest structural change)

- **Before:** every user belonged to exactly one company; tenancy was `company_id` on every table.
- **After:** `users` (global identity) + `memberships` (user ↔ company, with role + consent) +
  `platform_roles` (super_admin). Existing `user_accounts` rows migrated to `users` + `memberships`
  (same ids where possible; `legacy_user_map` records the mapping). `employees.user_id` (nullable)
  lets a roster row be claimed by a real account.
- **JWT claims** now carry `ctx` ("personal" | "org"), `company_id` (null when personal),
  `membership_id`, `role`, `mfa`, `jti`. A signed-in user can switch context without logging out
  (the switch is audited). See `GET /identity/memberships` + the context switcher.

## Data scopes (see docs/DATA_SCOPES.md)

Every table is one of three scopes, enforced in code:
1. **PLATFORM** — content/definitions (learning content, question bank, scenarios, playbooks, badges).
2. **ORG** — `company_id` set, visible per role rules (campaigns, org assessments, org-context evidence).
3. **PERSONAL** — `owner_user_id` set, `company_id` NULL (resilience cases, incidents, toolkit runs,
   assistant chats, personal assessments, personal evidence). **Never visible to organisations**
   unless explicitly shared via `share_grants`.

## Milestone → what landed

| Milestone | Area | Key additions |
|---|---|---|
| N1 | Identity & scopes | users/memberships/platform_roles, JWT contexts, individual + org registration, invitation acceptance, TOTP MFA, consent-on-join, "What my organisation can see", PersonalScopedRepository, share_grants, privacy test suite. |
| N2 | Learning Center | 9 categories, courses/lessons/blocks, knowledge checks, learning paths, authoring/review workflow, migrated 12 modules. |
| N3 | Assessments | question bank (120+), baseline "starting snapshot", topic exams, periodic reassessment, item statistics. |
| N4 | Personal Cybersecurity Twin | 13-dimension evidence + snapshots, deterministic scoring (property tests), legacy adapter, recommendation engine, personal dashboard, Twin detail, export. |
| N5 | Simulation Laboratory | 13 scenario categories, 26+ authored scenarios, player UI, adaptive selector, decision logging, Twin evidence. |
| N6 | Analysers + assistant | email + SMS analysers, shared output schema, Ollama provider, prompt-injection suite, local-processing badges, assistant modes. |
| N7 | Threat-to-Resilience Engine | resilience cases, 6-stage state machine, Journey UI, Analyse/Teach/Practise/Defend/Improve orchestration, "What changed". |
| N8 | Incident Companion | 11 playbooks, guided workflow, incident records + export, opt-in sharing, case hand-off. |
| N9 | Personal Defense Toolkit | 10-tool registry, browser-only password tool (no-network test), checklists, Digital Safety Checkup. |
| N10 | Gamification + certificates | point ledger, badges, streaks, levels, challenges, optional leaderboards, certificates with public verification. |
| N11 | Org culture intelligence | readiness dashboards, department analysis, interventions, k-anonymity suppression, org settings. |
| N12 | Platform administration | org management, content review workflow, AI configuration, security settings, subscription stub, platform analytics. |
| N13 | Reporting V2 | individual + organisation reports with three exact sections + disclaimer. |
| N14 | Evaluation / study mode | study protocols, informed consent, pseudonymous participants, blocked randomisation, `analyze_study.py`. |
| N15 | Frontend & brand | three portals, context switcher, landing/about, onboarding, WCAG 2.1 AA, design system. |
| N16 | Hardening, tests, docs | security suite, coverage gates, Playwright E2E (3 journeys), docs, demo script. |

## Backward compatibility

- Old public token training links still work.
- Old assignments, attempts and reports keep working via `legacy_training_map`.
- Old enum values (risk labels) are kept in the database; a presentation layer maps them to
  readiness language in the UI.
- The 9-dimension risk engine still runs; its events feed the Twin as `legacy_risk_event` evidence.

*Last updated: 2026-12-12 (N16).*