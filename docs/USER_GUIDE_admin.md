# CyberShield — User Guide: Company Admin

**Role:** `company_admin` · **Screens:** W-02, W-05, W-11, W-12, W-24, W-32-related admin pages

## What you can do

As company admin you own the organisation's CyberShield setup: people, policies, reports, and settings.

### 1. Sign in
- Go to the platform URL, enter your work email and password (W-01).
- You land on the admin dashboard. Five failed attempts lock the account for 15 minutes.

### 2. Build the org structure (UC-05..09)
- **Departments:** create departments (e.g. Engineering, Finance). Deactivate instead of delete — history is preserved.
- **Managers:** invite team/department managers by email. They manage their own teams once accepted.
- **Employees:** add employees individually or bulk-import via CSV (max 1 MB / 5000 rows; a preview step shows what will be imported before you confirm).
- **Consent:** every employee must have recorded consent before they can appear in simulations. Set consent per employee; withdrawal removes them from future campaigns automatically.

### 3. Campaign oversight (UC-15..19)
- Review campaign templates and approve/reject them (approvers cannot approve their own submissions).
- Campaigns must be **authorised** (checkbox + audit) before launch — this is a hard requirement, not a formality.

### 4. Risk & policies
- **Risk policy page:** view the tier bands (Critical 0–34, High Risk 35–49, At Risk 50–64, Developing 65–79, Aware 80–100) and flag rules.
- **Campaign policy:** recurrence and eligibility defaults.

### 5. Reports (UC-30)
- Generate organisation, department, training-completion, risk-distribution, trend, policy-compliance, and executive-summary reports as PDF/HTML, CSV, or JSON.
- **Every export is audited** — you can see who exported what, when, in the audit log.

### 6. Settings (UC-08, W-24)
- Retention days (minimum 30), simulation window, notification preferences. Settings are **versioned** — every change is recorded with actor and timestamp. Audit logs are kept 7 years and are never deleted.

### 7. Audit log (UC-31)
- Filter by action (e.g. `report.exported`, `campaign.launched`), actor, and time. Export as plain text for evidence packs.

## What you cannot do
- You cannot see employees' personal simulation data beyond awareness metrics (need-to-know).
- You cannot launch a campaign without authorisation.
- You cannot send simulations to anyone without recorded consent.

## Troubleshooting
- **"Login failed"** — check credentials; after 5 failures the account locks for 15 minutes.
- **Report download 404** — regenerate; report artifacts are stored per company and expire with retention.
- **CSV import rejected** — check the preview errors; the 1 MB / 5000-row caps are enforced.