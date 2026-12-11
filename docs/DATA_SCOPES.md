# DATA_SCOPES.md — CyberShield data scoping rules

> Direction update Part 3.2. Every table carries exactly one scope. This document is the
> normative reference; `app/repositories/` enforces it in code and `tests/privacy/` +
> `tests/security/` enforce it with tests.

## The three scopes

| Scope | Key column | Meaning | Example tables |
|---|---|---|---|
| **PLATFORM** | (none) | Shared content and definitions, visible to everyone who is allowed to read them. Not owned by any user or org. | learning content, question bank, scenario definitions, incident playbooks, badges, toolkit registry |
| **ORG** | `company_id` (set) | Produced inside one organisation's context; visible per that org's role rules and visibility policy. | campaigns, org assessments, assignments, org policies, org-context evidence, memberships |
| **PERSONAL** | `owner_user_id` (set), `company_id` NULL | Submitted by an individual in a personal context. Invisible to every organisation, admin, manager and platform admin unless explicitly shared. | resilience cases, incidents, toolkit runs, assistant chats, personal assessments, personal evidence |

## Enforcement

- `OrgScopedRepository` (existing tenant repo) — unchanged semantics: filters on `company_id`,
  404 on cross-tenant access.
- `PersonalScopedRepository(owner_user_id)` (`app/repositories/personal_scoped.py`) — filters on
  `owner_user_id`; returns **404, never 403**, across users so existence never leaks; `add()`
  rejects entities whose owner does not match.
- **Forbidden by test**: any code path where an org-scoped query joins a PERSONAL table.

## The personal data boundary (rule N-1)

Anything an individual submits in a personal context belongs to that user and is invisible to
every organisation, admin, manager and platform admin, **unless the user explicitly shares a
specific item**. The ONLY way an organisation can see a personal item is a `ShareGrant`:

- per item (`item_type` + `item_id`),
- revocable (`revoked_at`),
- audited (every grant/revoke is an audit event),
- scoped to a specific company + role (or user).

Example: an employee reports a real phishing email to the security team via a share grant.

## Twin evidence origin

Twin evidence rows carry an `origin`: `"personal"` or `"org:<company_id>"`. Org views are computed
ONLY from org-origin evidence for members of that org. Personal-origin evidence never appears in
any org view.

## Privacy-protected aggregates (rule N-3)

Department/team statistics are suppressed (shown as "Not enough data") when fewer than **k**
members contribute (default k = 5, configurable 3–10). Managers never see the content of personal
submissions — only k-protected aggregates.

## What my organisation can see (rule N-2)

Each member has a page listing exactly which data classes are visible, to which roles, and since
when. Backed by `GET /api/v1/identity/org-visibility`. Personal submissions are always listed as
visible to **nobody** in the org.

## Org visibility policy (Part 8 decision 6)

`members_visibility` ∈ {`aggregate_only` (default for NEW orgs), `manager_individual` (direct
manager sees that member's org-context training/simulation outcomes), `admin_individual`}.
Migrated/seeded orgs keep `manager_individual` so existing flows keep working; the disclosure is
shown at next sign-in. Personal-context data is NEVER visible regardless of this setting.