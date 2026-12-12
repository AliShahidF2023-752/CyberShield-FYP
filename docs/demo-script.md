# CyberShield — 10-Minute Demo Script

**Purpose:** the FYP demo (IDEA.md success criterion: a working 10-minute walkthrough).
**Preconditions:** `./scripts/setup.sh` done once; Postgres + Redis + Mailpit running; `./scripts/dev.sh` started; database seeded (`backend/scripts/seed.py`).

**Demo accounts (seeded, password `Demo1234!`):**
- Individual / employee: `employee1@acme.example`
- Org admin: `admin@acme.example`
- Platform super-admin: `superadmin@acme.example`

---

# NEW-DIRECTION DEMO (preferred — the Threat-to-Resilience Engine)

This script showcases the platform's signature innovation: the **Threat-to-Resilience Engine** and
the dual-audience (individual + organisation) design.

## Minute 0–1 · The problem & the platform (talk)
- "CyberShield is a continuous cyber-resilience platform for individuals AND organisations. Beyond
  Awareness. Towards Cyber Resilience. Its spine is the Threat-to-Resilience Engine: you bring a
  suspicious experience, and it walks you Discover → Analyse → Teach → Practise → Defend → Improve.
  A detection never ends with a verdict — it starts an improvement journey. All AI is local."
- Open `http://localhost:5173` → the public landing page (W-35): tagline, "What CyberShield is NOT".

## Minute 1–2 · Individual onboarding & the Twin
- Log in as `employee1@acme.example`. Show the **personal dashboard** (W-41): the Personal
  Cybersecurity Twin radar across 13 dimensions, readiness index with the illustrative-index
  disclaimer, "Recommended next actions" with reasons.
- Point at a dimension: knowledge / behaviour / practice shown side by side with confidence —
  "never a single number that could be read as 'technically secure'."

## Minute 2–5 · The Threat-to-Resilience journey (the centrepiece)
- Open the Resilience Journey (W-49). Paste a suspicious **banking SMS**:
  *"Your bank account will be suspended today. Verify immediately: http://secure-bank-verify.example/login"*.
- **Analyse (W-50):** deterministic analyser flags urgency, impersonation pattern, lookalike domain
  (verified) — and states uncertainty. Verdict is never "Safe"; verified vs assumed evidence is
  separated. "It tells you what it verified and what it's assuming."
- **Teach:** a lesson on banking-impersonation scams is suggested, personalised to the Twin level.
- **Practise:** a *related-but-different* scenario (e.g. a fake bank email) is played; decisions are
  recorded. "Same attack family, different channel — that's the variant rule."
- **Defend:** guidance explains verifying via the bank's official channel and what to do if
  credentials were disclosed (hand-off to the Incident Companion if needed).
- **Improve (W-51):** "What changed" — before/after for the affected dimensions; the Twin updates;
  points awarded per the no-gaming rules.

## Minute 5–6 · Incident Companion (optional)
- Start an incident (e.g. "suspicious link clicked"). Show the guided playbook (W-52/W-53): triage →
  containment → securing steps → "what NOT to do" → export an incident record. "Guidance only — it
  never executes commands or asks for credentials, and it's not a replacement for professional
  response."

## Minute 6–7 · Organisation culture intelligence
- Log in as `admin@acme.example`. Open the **Security Culture dashboard** (W-61): readiness language
  ("Developing", not "At Risk"), participation, weak knowledge areas.
- Show **k-anonymity suppression**: a small department shows "Not enough data". "Managers never see
  the content of personal submissions — only privacy-protected aggregates."
- Show "What my organisation can see" (transparency page) and the org settings (visibility policy,
  leaderboards off by default, external lookups off by default).

## Minute 7–8 · Platform administration
- Log in as `superadmin@acme.example`. Show the **platform admin portal** (W-66/67): content review
  workflow (submit → approve), AI configuration (provider, connection test — fails gracefully when
  the model is down), platform analytics (aggregates only, no personal data).

## Minute 8–9 · Reporting & certificates (optional)
- Generate a **Reporting V2** individual report: three exact sections — "Learning progress",
  "Simulated behaviour", "Independently verified technical findings" — with the disclaimer.
- Show a certificate + its public `/verify/{code}` page.

## Minute 9–10 · Close (talk)
- Recap: a suspicious message becomes a journey that teaches, practises, defends and improves — for
  an individual, while the organisation sees only privacy-protected aggregates.
- Security posture: personal/org/platform data scopes (N-1), local AI with fallbacks, k-anonymity,
  append-only evidence, never asks for credentials.
- Q&A.

---

# LEGACY DEMO (original organisation-only flow — kept for reference)

**Preconditions:** same as above.

## Minute 0–1 · The problem & the platform (talk)
- "Organisations train people against phishing — CyberShield does authorised simulations, explainable risk scores, adaptive training, and evidence reports. All AI is local; no company data leaves the machine."
- Open `http://localhost:5173` → login page (W-01).

## Minute 1–2 · Admin login & org structure
- Log in as `admin@acme.example` → admin dashboard.
- Show departments, employees, **consent records** (W-05). "No consent, no simulation — closed roster only."
- Show CSV import preview if time permits.

## Minute 2–4 · Campaign creation & authorisation
- As a team manager (second browser/profile): open the campaign wizard → pick a template → target a department → eligibility filter shows only consented employees.
- Submit for approval → switch to admin/department manager → **approve** (show the audit entry being created).
- Back at the manager: tick the **authorisation checkbox** → launch. "Every launch is audited: actor, time, version."

## Minute 4–5 · Delivery & the simulation
- Open Mailpit (`http://localhost:8025`) → the simulation email is there, with the **visible simulation header** and a platform-domain link.
- Open the email → click the tracking link → simulated landing page. "The fake sign-in never stores what you type — only that the form was submitted."
- Click through to the learning/explanation page.

## Minute 5–7 · Risk engine & adaptive training
- Admin → risk dashboard: the clicking employee's score dropped; show the **tier and the reasons** (deterministic math — point at `app/risk/`).
- Show risk history chart: decay over time, recurrence multiplier.
- Show the **auto-assigned training** (lesson + quiz) triggered by the behaviour; open the employee view, complete a lesson and pass the quiz (80% mark) → score recovers.

## Minute 7–8 · Reports & audit
- Admin → Reports → generate an **organisation report** (CSV or PDF/HTML) → download.
- Audit log → show `report.exported` with actor + timestamp. "Every export is audited — evidence packs are one click away."
- Show settings versioning (retention change recorded) briefly.

## Minute 8–9 · Browser extension (optional, if installed)
- Load `extension/dist` unpacked in Chrome → enrol with consent → visit a known-bad test domain → **warning page** appears. "It only ever sends a salted domain hash — never your URLs."
- Show the Report button and Pause option.

## Minute 9–10 · Close (talk)
- Recap the loop: consent → authorised simulation → explainable score → adaptive training → recovered score → audited evidence.
- Security posture: tenant isolation (404 cross-tenant), Argon2id, append-only audit, local AI with fallbacks, never stores credentials.
- Q&A.

---

## Fallbacks if something is down
- **LLM down:** AI email generation shows `fallback_used` — say "this is the spec-required behaviour; 15 built-in templates cover it."
- **WeasyPrint absent:** report renders as HTML with a banner — CSV/JSON always work.
- **Extension not installed:** skip minute 8–9; the backend browser API tests cover it.
- **Worker not running:** launch still records; delivery can be shown from seeded Mailpit messages.

## Timing tips
- Pre-warm: log in as admin in one profile, manager in another before the demo.
- Keep Mailpit open in a pinned tab — the delivery moment lands better when the inbox is already visible.
- If running long, cut the CSV import and the extension; never cut the authorisation checkbox or the audit trail — those are the compliance heart of the project.