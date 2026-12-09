# CyberShield — 10-Minute Demo Script

**Purpose:** the FYP demo (IDEA.md success criterion: a working 10-minute walkthrough).
**Preconditions:** `./scripts/setup.sh` done once; Postgres + Redis + Mailpit running; `./scripts/dev.sh` started; database seeded (`backend/scripts/seed.py`).

**Demo accounts (seeded, password `Demo1234!`):**
- Admin: `admin@acme.example`
- Managers/employees: seeded across departments (check `seed.py` for the roster)

---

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