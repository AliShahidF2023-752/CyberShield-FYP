# CyberShield — Ethics

**Version:** 1.0 · **Date:** 2026-12-09

CyberShield simulates cyber attacks **for defence**. Every design decision below exists to keep the platform an education tool and never an attack tool.

## 1. Informed consent (spec rule 2)

- Simulated emails go **only** to employees of the company who have recorded consent — a closed roster. Free-text recipients are impossible by construction.
- Consent is recorded per employee (`consent` table, timestamped) and can be withdrawn; withdrawal removes the employee from future campaign eligibility.
- Employees see a consent notice on first login explaining what simulations exist and why.

## 2. Authorisation (spec rule 3)

- Every campaign launch requires an explicit **authorisation checkbox**, audited with actor, time, and campaign version. No launch without it.
- Campaigns follow an approval workflow: draft → pending → approved/rejected. Approvers cannot approve their own submissions.

## 3. No real credential capture (spec rule 4)

The simulated sign-in page **never** sends or stores typed values. The server records only `{form_submitted: true}`. There is no code path that could exfiltrate a password — the form posts nowhere; the page is a static replica.

## 4. Simulation transparency (spec rule 10)

- Every simulation email carries a visible **simulation header**.
- Links point only to the platform's own domain.
- No real brands, no malware, no real credential harvesting — templates are generic scenarios (credential harvest, urgency, authority) built for teaching recognition.

## 5. Data minimisation (spec rules 6–8)

- IPs stored as salted hashes, never raw.
- Original simulation URLs encrypted AES-256-GCM; only the hash/prefix is queryable.
- The browser extension sends only a salted domain hash — never URLs, never browsing history. The server rejects payloads containing URL-like fields.
- Managers see **awareness data only** — aggregate risk, completion, click rates — never personal data beyond what their scope requires.

## 6. AI use (spec rule 7)

- **Local AI only.** No cloud LLM or external AI API, ever. Company data never leaves the machine.
- Risk scores are computed by deterministic math; the LLM may only *explain* a score already computed. It never decides a score.
- Every AI feature degrades to a tested non-AI fallback (15 templates, hashed embeddings, pattern-based refusals) so the platform works — and is auditable — with the model down.
- The assistant refuses harmful requests (creating phishing kits, stealing credentials) *before* any model call, via a pattern classifier.

## 7. Append-only evidence

`security_events`, `risk_score_history`, `training_attempts`, `audit_logs`, `llm_call_logs`, `browser_events` are append-only. Privileged actions are reproducible from the audit trail. Audit logs are kept 7 years and excluded from retention deletion.

## 8. Out of scope (never implemented)

SMS/voice phishing · reading real inboxes · DNS spoofing · malware delivery · native mobile apps · cloud AI · any feature that could harm a third party.

## 9. Responsible disclosure

This is an FYP academic project. If you find a security issue, report it to the project team (Saif Toor, Ali Shahid, Isa Khalid — supervisor Mr. Nabeel Ahsan) rather than exploiting it.