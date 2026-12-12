# DOC_UPDATE_NOTES — which FYP document statements are now out of date

> Per the direction-update prompt (PART 10), the team's FYP documents (Deliverables 1–4, proposal
> defense) describe the **old** scope (an organisation-only phishing-simulation / awareness tool).
> The platform has migrated to a **dual-audience cyber-resilience platform**. This file lists which
> statements in those documents are now out of date so the team can revise them. **These documents
> are NOT edited by the build agent** — they belong to the team.

FYP document locations (read-only for the agent):
- `/Users/alishahid/Desktop/FYPDOCS/` — Deliverable 1 (problem/stakeholders), D3 (SRS), D4 (system
  modeling + UI prototype), Requirements Specification.
- `/Users/alishahid/Desktop/projectfyp/CyberShield_FYP_Bundle/` — bundled copies.

---

## 1. Actors / personas (out of date)

- **Old:** actors are organisation roles only — company_admin, department_manager, team_manager,
  and employees *without logins* (they act through tokenised email links).
- **New:** there is now a **global individual identity** (`users`) with personal logins, plus
  **memberships** linking a user to one or more organisations, plus a **super_admin** platform role.
  Individuals exist independently of any organisation.
- **Revise:** every actor diagram / use-case actor list that shows only org roles. Add: Individual
  (personal account), Member (user with an org membership), Platform super-admin.

## 2. Use cases (out of date / incomplete)

- **Old:** the use-case set centres on campaigns, consent, simulations, risk scores, training,
  reports (UC-01…UC-34).
- **New use cases added (see docs/TRACEABILITY.md, UC-35…UC-57):** register individual, register
  organisation, accept invitation, switch context, manage MFA, share item with org, view "What my
  organisation can see", baseline/topic assessment, learning paths, earn/verify certificate, view
  Twin, play scenario, submit threat / Resilience Journey, incident playbook, toolkit tools, points
  and badges, org culture dashboard, platform content review, study management.
- **Revise:** the use-case diagram and the use-case catalogue. The **Threat-to-Resilience Engine**
  (Discover → Analyse → Teach → Practise → Defend → Improve) is now the spine and should be a
  primary use case, not an appendix.

## 3. Data entities / ER model (out of date)

- **Old:** `user_accounts` (one company per user), `company_id` tenancy on every table, 9-dimension
  risk engine, 12 training modules.
- **New:** `users` + `memberships` + `platform_roles`; three data scopes (PLATFORM / ORG / PERSONAL);
  `share_grants`; `twin_evidence` + `twin_snapshots` (13 dimensions); learning-center tables
  (categories/courses/lessons/paths); question bank; scenario definitions; resilience cases;
  incident playbooks/reports; toolkit runs; gamification (ledger/badges/certificates); study tables.
- **Revise:** the ER diagram / data dictionary. Note the additive migration kept old tables working
  (`legacy_user_map`, `legacy_training_map`) — old entities are not deleted, but the new ones are the
  primary model.

## 4. Risk language → readiness language (out of date)

- **Old:** "Critical / High Risk / At Risk" risk labels; a 9-dimension risk score.
- **New:** readiness levels "Needs focus / Building / Developing / Strong / Resilient" (0–100
  illustrative readiness index); the old 9-dimension engine is now ONE evidence source for the
  13-dimension **Personal Cybersecurity Twin**. Old enum values are kept in the DB for compatibility.
- **Revise:** every screen/mock that shows risk labels; add the mandatory disclaimer "Illustrative
  readiness index … not a verified security rating." Never call a message "Safe" (use "No strong
  indicators found").

## 5. Screens / UI prototype (out of date)

- **Old:** W-01…W-34 (organisation portal screens).
- **New:** W-35 onward added — public landing/about, register, verify email, accept invitation, MFA,
  onboarding + baseline, personal dashboard (Twin), Twin detail, Learning Center, lesson player,
  learning paths, assessment player, Simulation Lab, scenario player, Resilience Journey (submit /
  analysis / stepper), Incident Companion, Defense Toolkit hub, password tool, checklists, Digital
  Safety Checkup, achievements/certificates, certificate verification, settings (incl. context
  switch + "What my organisation can see"), org culture dashboard, department analysis, org policies,
  org settings, platform content management, AI configuration, study management.
- **Revise:** the UI prototype / screen list. The Google Stitch prototypes should be extended to the
  new screens (the team compares them later).

## 6. SDLC / methodology mapping (may need refresh)

- The D4 system-modeling deliverable maps requirements → design → implementation. The new milestones
  (N0–N16) and the new modules (Twin, Threat-to-Resilience Engine, Incident Companion, Toolkit,
  Study Mode) should be reflected in the SDLC mapping and the prototype section.
- **Revise:** the SDLC/traceability mapping to include the new use cases and the migration milestones.

## 7. Positioning / claims (must be corrected for honesty)

- The old documents may describe CyberShield as a phishing-simulation / awareness tool. The new
  positioning is: **"CyberShield: A Continuous Cyber Resilience Platform. Beyond Awareness. Towards
  Cyber Resilience."** It is **not** antivirus/EDR/SIEM/pen-testing; it makes no guarantee against
  compromise.
- Do **not** claim CyberShield is "the first" platform to offer AI training, adaptive learning, risk
  scores or phishing simulation (those exist elsewhere). Honest comparison lives in
  `PROJECT/docs/COMPARISON.md` with the required disclaimer.
- **Revise:** any "first to / unique / only" claims and the product description.

## 8. AI / privacy statements (need updating)

- **Old:** "AI runs locally, no company data leaves the machine."
- **New (stricter):** personal submissions are **invisible to organisations by default** (N-1);
  org views use **k-anonymity-suppressed aggregates** (N-3); external lookups are **off by default**
  (N-5); every AI feature shows a **local-processing badge** (N-5); AI never asks for passwords/OTPs
  and refuses attack material (N-4). Study mode requires **informed consent + pseudonymous codes**
  (N-10).
- **Revise:** the privacy/AI sections to state the personal/org/platform data boundary and the
  non-negotiable rules N-1…N-10.

---

## How to use this file

1. Open each FYP deliverable and search for the old terms above (actors, risk labels, `user_accounts`,
   W-01…W-34, "phishing tool", "first to").
2. Replace with the new-direction statements, cross-referencing `PROJECT/docs/TRACEABILITY.md`
   (use cases → tests) and `PROJECT/docs/MIGRATION.md` (old → new asset map).
3. Keep the honesty rules: no invented numbers, no "verified/accurate" claims without a test, and
   state limitations plainly.

*Generated 2026-12-12 (N16). The build agent does not edit the FYP deliverables themselves.*