# CyberShield — User Guide: Employee

**Role:** `employee` · **Screens:** employee dashboard (P2-1), learning pages, warning page

## What you can do

### 1. First login & consent notice
- Sign in with your work email (W-01). On first login you see a **consent notice** explaining that your organisation runs authorised phishing simulations, what data is collected (awareness events only), and how to contact them with questions.
- Your consent status is set by your admin; you can ask them to withdraw it any time.

### 2. If you receive a simulation email
- It carries a visible **simulation header** and links only to the platform's domain.
- Clicking a simulation link opens a learning page — never a real attack page. The simulated sign-in **never stores what you type**; only the fact that the form was submitted is recorded.
- After the simulation you see an explanation: what gave it away, and what to do next time.

### 3. Your risk score (UC-20..24, W-25)
- Your dashboard shows your awareness score (0–100) and tier, with **plain-language reasons** — e.g. "2 simulation clicks in the last 30 days", "completed 3 training modules".
- Scores use decay: old mistakes matter less over time, and good behaviour (reporting, safe decisions, training) rebuilds your score.

### 4. Training (UC-26..29)
- When your behaviour flags a gap, relevant lessons are assigned automatically. You'll get a reminder link (valid for a limited window).
- Complete the lesson, pass the quiz (80% pass mark) — passing raises your score.

### 5. Browser protection (optional)
- Enrol in the CyberShield browser extension (with your consent). It checks visited domains against known-bad lists **using only a salted domain hash** — it never reads or sends your URLs or history.
- If a domain looks malicious you get a warning page with options: go back, continue anyway, report it, or pause protection.

### 6. Report a phishing attempt
- Use the report button on the warning page or the dashboard shortcut. Reports are recorded (anonymised to your manager — they see awareness data, not your personal browsing).

## What you cannot do
- You cannot see other employees' scores or data.
- You cannot see campaign internals (templates, target lists) — only your own experience.

## Troubleshooting
- **Learning link expired** — ask your manager to re-issue; token links have a validity window.
- **Extension warning keeps appearing** — use the Pause option, or contact your admin.