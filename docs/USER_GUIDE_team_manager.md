# CyberShield — User Guide: Team Manager

**Role:** `team_manager` · **Screens:** team dashboard, campaign wizard, team risk

## What you can do

You run simulations and watch your own team's awareness. Your scope is your team/department only.

### 1. Sign in
Work email + password (W-01). You land on the team dashboard.

### 2. Create a campaign (UC-15..18)
- Use the campaign wizard: pick a template (or generate one with the local AI), choose your team's employees, set the scenario.
- **Eligibility is automatic:** only employees with recorded consent in your scope can be targeted. Free-text recipients are impossible.
- Your campaign goes to approval — the company admin (or your approver) must approve before launch.

### 3. Launch (UC-19)
- Once approved, launch requires the **authorisation checkbox**. The launch is audited with your actor ID, time, and campaign version.
- Delivery runs through the worker; you can watch sent/delivered/opened/clicked counts on the results page.

### 4. Watch your team (UC-20..24)
- Team risk dashboard: per-employee scores, tiers, trends — awareness data only.
- You see *who clicked what in a simulation* for coaching purposes, but no personal data beyond that.

### 5. AI email generation (UC-14)
- The wizard can draft simulation emails with the local AI. If the local model is down, a built-in template is used instead (`fallback_used` is shown) — the platform never blocks on AI.

## What you cannot do
- You cannot see other teams' data (tenant + scope isolation; cross-scope access returns 404).
- You cannot approve your own campaigns.
- You cannot launch without authorisation.

## Troubleshooting
- **Employee missing from wizard** — they likely lack recorded consent; ask the admin.
- **Campaign stuck in pending** — an approver must act; you'll be notified.