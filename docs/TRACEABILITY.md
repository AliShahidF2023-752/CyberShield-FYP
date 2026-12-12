# CyberShield — Requirements Traceability (N16 update)

This file extends the requirements trace for the **new direction** (dual-audience cyber
resilience). Use-case IDs continue after the existing set (the original build used UC-01…UC-34).
Each new user story lists Given/When/Then acceptance criteria, a MoSCoW priority, and the
**automated test(s)** that verify it. Every mapping points at a real test file in the repo —
nothing is claimed that is not tested.

Test commands:
- Backend: `cd PROJECT/backend && TEST_DATABASE_URL=postgresql+asyncpg://cybershield@localhost:5432/cybershield_test .venv/bin/python -m pytest -q`
- Full gate: `./scripts/check.sh`

---

## Group A — Identity, scopes and privacy (N1)

### UC-35 Register individual (MoSCoW: Must)
- Given a new email, When the user registers, Then a pending user is created and email verification is required.
- **Tests:** `tests/security/test_identity_privacy.py::test_register_individual_creates_pending_user`, `test_verify_email_activates_user`, `test_verify_email_invalid_token`; duplicate rejection `test_register_individual_duplicate_email_rejected`.

### UC-36 Register organisation (MoSCoW: Must)
- Given an org name + admin email, When the org registers, Then a company and its first admin are created.
- **Tests:** `tests/security/test_identity_privacy.py::test_register_organisation_creates_company_and_admin`.

### UC-37 Accept invitation (MoSCoW: Must)
- Given an invitation, When accepted, Then a membership is created; an existing individual account can link.
- **Tests:** `test_accept_invitation_creates_membership`, `test_accept_invitation_links_existing_account`, `test_accept_invitation_new_account_requires_password`.

### UC-38 Switch context (personal ↔ org) (MoSCoW: Must)
- Given a user in two contexts, When they switch, Then the JWT claims change and the repository scope follows.
- **Tests:** `test_switch_context_changes_claims`, `test_switch_to_unknown_org_rejected`; API: `tests/integration/test_identity_api.py`; UI: context switcher (N15).

### UC-39 Manage MFA (TOTP) (MoSCoW: Should)
- Given an account, When MFA is set up, Then a secret is stored encrypted and recovery codes are hashed/unique.
- **Tests:** `test_mfa_secret_and_verify`, `test_recovery_codes_unique`.

### UC-40 Share an item with the organisation (N-1) (MoSCoW: Must)
- Given a personal item, When the user shares it, Then a revocable `share_grant` is created — the ONLY path from personal to org data.
- **Tests:** `tests/integration/test_incident_api.py` (share endpoint + privacy boundary `test_privacy_boundary_other_user_404`); `ShareGrant` model in `app/models/identity.py`.

### UC-41 View "What my organisation can see" (N-2) (MoSCoW: Must)
- Given a member, When they open the transparency page, Then the visible data classes, roles and policy version are listed.
- **Tests:** consent-on-join + transparency covered by `tests/security/test_identity_privacy.py` (consent fields on membership); UI page in the settings portal.

### UC-42 Leave an organisation (MoSCoW: Should)
- Given a member, When they leave, Then the personal account + personal data are preserved and the org can no longer see the member.
- **Tests:** `test_leave_organisation_preserves_user`.

### Privacy boundary (N-1, cross-cutting) (MoSCoW: Must)
- Org admin/manager cannot fetch a personal case/incident/tool-run/chat by id (404); personal repos scope by owner.
- **Tests:** `test_personal_repo_scopes_by_owner`, `test_personal_repo_rejects_foreign_owner`; `tests/integration/test_case_api.py`, `test_incident_api.py`, `test_toolkit_api.py` privacy cases; `tests/security/test_identity_privacy.py`.

---

## Group B — Learning, assessment, certification (N2, N3, N10)

### UC-43 Take baseline assessment / topic exam (MoSCoW: Must)
- Given an assessment, When submitted, Then the server scores it (client never receives the key) and results are stored.
- **Tests:** `tests/integration/test_assessment_api.py`.

### UC-44 Browse and complete lessons / follow a learning path (MoSCoW: Must)
- Given published content, When a learner completes it, Then progress is recorded and a certificate may be issued.
- **Tests:** `tests/integration/test_learning_api.py`.

### UC-45 Earn / verify a certificate (N-8) (MoSCoW: Must)
- Given a completed course, When a certificate is issued, Then it states criteria met and is publicly verifiable; revoked certs report revoked.
- **Tests:** `tests/integration/test_gamification_api.py` (issue + public verify + revoke); `tests/security/test_n16_security.py::TestCertificateVerificationLogic`.

---

## Group C — Twin and recommendations (N4)

### UC-46 View Twin / get recommendations (MoSCoW: Must)
- Given evidence, When the Twin is computed, Then per-dimension knowledge/behaviour/practice scores + confidence are returned; recommendations carry reasons.
- **Tests:** `tests/integration/test_twin_api.py`, `tests/unit/test_twin_contract.py` (only EvidenceService writes evidence).

### Twin scoring determinism (MoSCoW: Must)
- Same inputs always give the same output; bounds 0–100; decay lowers old-item influence.
- **Tests:** `tests/unit/test_twin*.py` property tests; `tests/security/test_twin_contract.py`.

---

## Group D — Simulation Laboratory (N5)

### UC-47 Play a scenario / assign a scenario set (MoSCoW: Must)
- Given a scenario, When played, Then decisions are logged (append-only), the debrief explains indicators, and Twin evidence is written.
- **Tests:** `tests/integration/test_scenario_api.py` (engine loop, adaptive selector, privacy boundary); `tests/unit/test_scenario_selector.py` (difficulty bands, determinism).

---

## Group E — Threat-to-Resilience Engine (N7) — the signature innovation

### UC-48 Submit a threat (Discover) (MoSCoW: Must)
- Given suspicious content, When submitted, Then a case is created and content is stored encrypted (never plaintext).
- **Tests:** `tests/integration/test_case_api.py`, `tests/unit/test_case_service.py`.

### UC-49 View analysis (Analyse) (MoSCoW: Must)
- Given a case, When analysed, Then deterministic indicators (verified vs assumed), uncertainty and safe-verification steps are returned; verdict is never "Safe".
- **Tests:** `tests/integration/test_case_api.py`; E2E `frontend/e2e/n16-journeys.spec.ts` Journey 1.

### UC-50 Complete a Resilience Journey (Teach→Practise→Defend→Improve) (MoSCoW: Must)
- Given a case, When stages advance, Then the server enforces order, each transition is audited, and Improve writes Twin evidence + "What changed".
- **Tests:** `tests/integration/test_case_api.py` (stage-order enforcement); E2E `frontend/e2e/n16-journeys.spec.ts` Journey 1.

---

## Group F — Incident Companion (N8)

### UC-51 Start an incident / follow a playbook / export a record (N-6) (MoSCoW: Must)
- Given an incident category, When the playbook is followed, Then guidance is shown (never executes commands, never asks credentials), the record is exportable, and sharing is opt-in.
- **Tests:** `tests/integration/test_incident_api.py`, `tests/unit/test_incident_service.py` (state machine, "do not pay", privacy boundary).

---

## Group G — Personal Defense Toolkit (N9)

### UC-52 Use toolkit tools (MoSCoW: Must)
- Given the toolkit, When a tool runs, Then only non-sensitive metadata is stored; the password tool never sends the password to the server.
- **Tests:** `tests/integration/test_toolkit_api.py`, `tests/unit/test_toolkit.py` (registry, 10 tools); browser-only password tool verified in-browser (N9).

---

## Group H — Gamification (N10, N-7)

### UC-53 Earn points and badges (MoSCoW: Should)
- Given a learning action, When points are awarded, Then the ledger is append-only, daily-capped, mastery/improvement-only (never speed).
- **Tests:** `tests/integration/test_gamification_api.py`, `tests/unit/test_gamification.py`.

---

## Group I — Organisation culture intelligence (N11, N-3)

### UC-54 View org culture dashboard / department interventions (MoSCoW: Must)
- Given an org, When the dashboard is viewed, Then readiness language + k-anonymity-suppressed aggregates are shown; small groups show "Not enough data".
- **Tests:** `tests/integration/test_org_culture_api.py` (k-suppression, readiness labels, privacy); E2E `frontend/e2e/n16-journeys.spec.ts` Journey 2.

### UC-55 Manage org policies / settings (MoSCoW: Should)
- Given an org admin, When settings change, Then visibility policy, leaderboards (off by default), external lookups (off by default) and security contact are recorded.
- **Tests:** `tests/integration/test_org_culture_api.py` (settings endpoint).

---

## Group J — Platform administration (N12)

### UC-56 Platform content review / AI configuration / study management (MoSCoW: Must)
- Given a super-admin, When content is submitted, Then the review workflow (submit → approve) works; AI config connection test fails gracefully when the model is down; analytics are aggregates only.
- **Tests:** `tests/integration/test_platform_admin_api.py`, `test_super_admin.py`; E2E `frontend/e2e/n16-journeys.spec.ts` Journey 3.

---

## Group K — Evaluation / study mode (N14, N-10)

### UC-57 Study management (MoSCoW: Should)
- Given a study protocol, When participants join, Then informed consent + pseudonymous codes are required; analysis refuses <2 per arm and writes results only from real data.
- **Tests:** `tests/integration/test_study_api.py`; `scripts/analyze_study.py` (refusal logic).

---

## Summary

| Area | Use cases | Primary test files |
|---|---|---|
| Identity/scopes/privacy | UC-35…UC-42 | test_identity_privacy.py, test_identity_api.py |
| Learning/assessment/certs | UC-43…UC-45 | test_learning_api.py, test_assessment_api.py, test_gamification_api.py |
| Twin/recommendations | UC-46 | test_twin_api.py, test_twin_contract.py |
| Simulation Lab | UC-47 | test_scenario_api.py, test_scenario_selector.py |
| Threat-to-Resilience | UC-48…UC-50 | test_case_api.py, test_case_service.py, e2e/n16-journeys.spec.ts |
| Incident Companion | UC-51 | test_incident_api.py, test_incident_service.py |
| Toolkit | UC-52 | test_toolkit_api.py, test_toolkit.py |
| Gamification | UC-53 | test_gamification_api.py, test_gamification.py |
| Org culture | UC-54, UC-55 | test_org_culture_api.py, e2e/n16-journeys.spec.ts |
| Platform admin | UC-56 | test_platform_admin_api.py, test_super_admin.py, e2e/n16-journeys.spec.ts |
| Study mode | UC-57 | test_study_api.py |

**Honesty note:** every mapping above points at a test file that exists in the repo. Where a
criterion is covered by an E2E journey, that is stated. No use case is marked "verified" beyond
what the listed tests actually assert.

*Last updated: 2026-12-12 (N16).*