"""Incident Companion playbooks (direction update N8 — Part 6.4).

11 authored playbooks, one per incident category. Each has:
- triage_questions (decision tree)
- urgency_rules
- containment_steps (ordered)
- securing_steps per platform (email, social, banking, cloud, phone)
- verification_checks
- what_not_to_do
- escalation guidance (professionals/authorities — generic, no invented numbers)
- prevention_lessons

Workflow states (spec 6.4): Understand, Assess, Prioritise, Guide, Secure,
Verify, Document, Educate.

The LLM only rephrases and answers follow-up questions WITHIN the playbook;
it cannot invent steps outside it. Every playbook carries the N-6 disclaimer:
guidance only, never executes commands, never asks for credentials, not a
replacement for professional incident response.

Original authored content. Versioned (v1).
"""

from __future__ import annotations

# The N-6 disclaimer shown on every incident guidance screen.
INCIDENT_DISCLAIMER = (
    "This guidance is informational only. CyberShield does not execute commands, "
    "change accounts or devices, or ask for credentials. It is not a replacement "
    "for professional incident response, forensics, or emergency services."
)

# The 11 incident categories (Part 6.4).
INCIDENT_CATEGORIES: list[str] = [
    "suspicious_link_clicked",
    "password_entered_on_fraudulent_site",
    "suspected_account_takeover",
    "stolen_social_media_account",
    "financial_scam",
    "suspicious_application_installed",
    "suspected_malware_infection",
    "lost_or_stolen_device",
    "unauthorised_account_activity",
    "accidental_confidential_data_disclosure",
    "suspected_ransomware",
]

# The eight workflow states (Part 6.4).
WORKFLOW_STATES: list[str] = [
    "understand",
    "assess",
    "prioritise",
    "guide",
    "secure",
    "verify",
    "document",
    "educate",
]


def _playbook(
    category: str,
    title: str,
    urgency: str,
    triage: list[dict],
    containment: list[str],
    securing: dict[str, list[str]],
    verification: list[str],
    not_to_do: list[str],
    escalation: str,
    prevention: list[str],
) -> dict:
    return {
        "category": category,
        "title": title,
        "urgency": urgency,
        "triage_questions": triage,
        "containment_steps": containment,
        "securing_steps": securing,
        "verification_checks": verification,
        "what_not_to_do": not_to_do,
        "escalation": escalation,
        "prevention_lessons": prevention,
        "disclaimer": INCIDENT_DISCLAIMER,
        "version": 1,
    }


# Triage question helper: {id, question, options: [{id, text, next}]}
def _triage(qid: str, question: str, options: list[tuple[str, str]]) -> dict:
    return {
        "id": qid,
        "question": question,
        "options": [{"id": oid, "text": otext} for oid, otext in options],
    }


PLAYBOOKS: list[dict] = [
    _playbook(
        category="suspicious_link_clicked",
        title="You clicked a suspicious link",
        urgency="high",
        triage=[
            _triage(
                "q1",
                "Did you enter any information on the page that opened?",
                [
                    ("nothing", "I did not enter anything"),
                    ("info", "I entered some information (not a password)"),
                    ("credentials", "I entered a password or login"),
                    ("payment", "I entered payment or card details"),
                ],
            ),
            _triage(
                "q2",
                "Are you signed in to anything on that page right now?",
                [
                    ("no", "No"),
                    ("yes", "Yes"),
                ],
            ),
        ],
        containment=[
            "Close the page and do not interact with it further.",
            "If you entered anything, change that password from a trusted device now.",
            "Scan your device with your security software.",
            "Watch for unusual activity on the related account over the next few days.",
        ],
        securing={
            "email": ["Change your email password.", "Enable multi-factor authentication."],
            "social": [
                "Change the social account password.",
                "Review logged-in sessions and log out unknown ones.",
            ],
            "banking": [
                "Contact your bank using a number you look up yourself.",
                "Ask them to monitor for fraud.",
            ],
            "cloud": ["Change your cloud password.", "Review active sessions and API keys."],
            "phone": ["Check installed apps for anything you do not recognise."],
        },
        verification=[
            "Confirm the account password actually changed by signing out and back in.",
            "Check for any new forwarding rules, aliases, or recovery emails you did not add.",
        ],
        not_to_do=[
            "Do not revisit the link to 'check' anything.",
            "Do not enter the same password anywhere else.",
            "Do not run unknown 'removal tools' you found online.",
        ],
        escalation=(
            "If you entered banking or payment details, contact your bank and card issuer "
            "immediately using official numbers. If you suspect a wider breach, contact your "
            "organisation's security team."
        ),
        prevention=[
            "Hover over links to see the real destination before clicking.",
            "Type known website addresses manually instead of following links.",
        ],
    ),
    _playbook(
        category="password_entered_on_fraudulent_site",
        title="You entered your password on a fraudulent site",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Was this password used anywhere else?",
                [
                    ("unique", "No, it was unique to that site"),
                    ("reused", "Yes, I reuse it elsewhere"),
                ],
            ),
            _triage(
                "q2",
                "Do you have multi-factor authentication enabled on that account?",
                [
                    ("mfa_on", "Yes"),
                    ("mfa_off", "No"),
                ],
            ),
        ],
        containment=[
            "Change that password immediately from a trusted device.",
            "If the password is reused, change it on EVERY account that uses it, starting with email and banking.",
            "Enable multi-factor authentication if it is off.",
            "Sign out of all sessions on the affected account.",
        ],
        securing={
            "email": [
                "Treat email as the highest priority — it resets other passwords.",
                "Enable MFA on email first.",
            ],
            "social": ["Change social passwords and review sessions."],
            "banking": ["Change banking password and enable MFA.", "Monitor transactions."],
            "cloud": ["Change cloud password and revoke old sessions/tokens."],
            "phone": ["Ensure the phone itself is not compromised (no unknown profiles/apps)."],
        },
        verification=[
            "Verify the new password works by signing out and in.",
            "Check the account's security log for logins from unknown locations.",
        ],
        not_to_do=[
            "Do not reuse the old password anywhere.",
            "Do not delay if banking or email is affected.",
        ],
        escalation=(
            "If banking or email was affected, notify the provider immediately. If you cannot "
            "regain access, use the provider's account-recovery process."
        ),
        prevention=[
            "Use a unique password per account (a password manager helps).",
            "Turn on multi-factor authentication everywhere it is offered.",
        ],
    ),
    _playbook(
        category="suspected_account_takeover",
        title="You suspect someone has taken over your account",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Can you still sign in to the account?",
                [
                    ("yes", "Yes, I can still sign in"),
                    ("no", "No, I am locked out"),
                ],
            ),
            _triage(
                "q2",
                "Have you changed the password yet?",
                [
                    ("no", "Not yet"),
                    ("yes", "Yes"),
                ],
            ),
        ],
        containment=[
            "If you can still sign in: change the password immediately and enable MFA.",
            "If locked out: use the provider's account-recovery flow from a trusted device.",
            "Sign out of all sessions / revoke all active sessions.",
            "Check for added recovery emails, phone numbers, or forwarding rules and remove them.",
        ],
        securing={
            "email": [
                "Recover email first — it guards every other account.",
                "Remove unknown recovery methods.",
            ],
            "social": ["Recover the social account and audit recent activity/messages."],
            "banking": ["Contact the bank to secure and monitor the account."],
            "cloud": ["Recover cloud access and revoke API keys/tokens."],
            "phone": ["If the phone number was ported, contact the carrier about SIM-swap."],
        },
        verification=[
            "After recovery, review the full security/activity log for unknown actions.",
            "Confirm no unknown devices, apps, or forwarding rules remain.",
        ],
        not_to_do=[
            "Do not pay a 'recovery service' that asks for your password.",
            "Do not ignore locked-out email — it cascades to other accounts.",
        ],
        escalation=(
            "Contact the provider's support through official channels. For financial accounts, "
            "involve your bank. Report identity theft to your local authority if appropriate."
        ),
        prevention=[
            "Use a strong unique password and MFA.",
            "Regularly review account recovery settings and active sessions.",
        ],
    ),
    _playbook(
        category="stolen_social_media_account",
        title="Your social media account was stolen",
        urgency="high",
        triage=[
            _triage(
                "q1",
                "Can you still access the account?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
            _triage(
                "q2",
                "Did the attacker post messages or send messages to contacts?",
                [
                    ("yes", "Yes"),
                    ("no", "No / not sure"),
                ],
            ),
        ],
        containment=[
            "Recover the account through the platform's official recovery flow.",
            "Change the password and enable MFA once recovered.",
            "Review and remove unknown posts, messages, and linked apps.",
            "Warn contacts about any messages sent from your account.",
        ],
        securing={
            "social": [
                "Audit linked third-party apps and revoke unknown ones.",
                "Check login history.",
            ],
            "email": ["Ensure the recovery email is secure and only yours."],
        },
        verification=[
            "Confirm the login history shows no unknown sessions after recovery.",
            "Confirm no unknown apps or page roles remain.",
        ],
        not_to_do=[
            "Do not pay for 'account recovery'.",
            "Do not assume a single platform — check linked accounts.",
        ],
        escalation="Use the platform's official support. Report impersonation to the platform.",
        prevention=[
            "Use MFA and a unique password on social accounts.",
            "Review app permissions periodically.",
        ],
    ),
    _playbook(
        category="financial_scam",
        title="You believe you are part of a financial scam",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Have you sent money or payment already?",
                [
                    ("yes", "Yes"),
                    ("no", "Not yet"),
                ],
            ),
            _triage(
                "q2",
                "Did you share bank or card details?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
        ],
        containment=[
            "If you sent money: contact your bank/card issuer immediately to try to stop or reverse it.",
            "If you shared card details: ask the issuer to block/reissue the card.",
            "Stop all further communication with the scammer.",
            "Preserve evidence (messages, receipts, sender details).",
        ],
        securing={
            "banking": [
                "Change online-banking password.",
                "Alert the bank to watch for unusual activity.",
            ],
            "email": ["Secure the email linked to banking."],
        },
        verification=[
            "Confirm with the bank (official number) whether any pending transactions exist.",
            "Monitor statements for unexpected charges.",
        ],
        not_to_do=[
            "Do NOT pay any 'fee' to recover money — that is a follow-up scam.",
            "Do not send more money hoping to recover losses.",
            "Do not engage further with the scammer.",
        ],
        escalation=(
            "Contact your bank and card issuer immediately. Report the scam to your national "
            "fraud-reporting authority and to the platform where it reached you."
        ),
        prevention=[
            "Never pay to claim a prize or release a 'held' payment.",
            "Verify unexpected money requests through a second, known channel.",
        ],
    ),
    _playbook(
        category="suspicious_application_installed",
        title="You installed a suspicious application",
        urgency="high",
        triage=[
            _triage(
                "q1",
                "What kind of device?",
                [
                    ("desktop", "Computer (Windows/Mac/Linux)"),
                    ("mobile", "Phone/tablet"),
                ],
            ),
            _triage(
                "q2",
                "Did you grant it administrator or special permissions?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
        ],
        containment=[
            "Disconnect the device from the network if you suspect malicious behaviour.",
            "Uninstall the application.",
            "Run a full scan with reputable security software.",
            "If admin permissions were granted, review recent system changes.",
        ],
        securing={
            "phone": [
                "Remove unknown apps and review permissions.",
                "Consider a factory reset if deeply compromised.",
            ],
            "desktop": [
                "Review startup items and installed programs.",
                "Change passwords from a trusted device if needed.",
            ],
        },
        verification=[
            "Confirm the app is fully removed (including leftover files/services).",
            "Confirm security software reports the device clean.",
        ],
        not_to_do=[
            "Do not reinstall 'cracked' or 'activated' software from unknown sources.",
            "Do not ignore persistent popups or changed browser settings.",
        ],
        escalation="If the device handles sensitive data, involve your organisation's IT security team.",
        prevention=[
            "Install software only from official sources.",
            "Be cautious of apps requesting excessive permissions.",
        ],
    ),
    _playbook(
        category="suspected_malware_infection",
        title="You suspect a malware infection",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Are you seeing symptoms (slow performance, popups, changed files)?",
                [
                    ("yes", "Yes"),
                    ("no", "Not sure"),
                ],
            ),
            _triage(
                "q2",
                "Is this device used for banking or sensitive work?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
        ],
        containment=[
            "Isolate the device from the network (unplug ethernet, disable Wi-Fi).",
            "Do not log into sensitive accounts from this device until it is clean.",
            "Run a full scan with up-to-date security software.",
            "If encrypted files or ransom notes appear, treat as ransomware (see that playbook).",
        ],
        securing={
            "desktop": [
                "Boot into a clean environment to remove stubborn malware if needed.",
                "Back up important files before remediation.",
            ],
            "phone": ["A factory reset may be warranted for persistent infection."],
        },
        verification=[
            "After cleaning, re-scan and confirm the device is clean.",
            "Change passwords for accounts used on the device, from a trusted device.",
        ],
        not_to_do=[
            "Do not pay any ransom.",
            "Do not download 'fix-it' tools from pop-ups.",
        ],
        escalation="For serious infections or sensitive data, involve professional incident response / IT security.",
        prevention=[
            "Keep systems and security software updated.",
            "Back up data regularly (offline/external backup helps against ransomware).",
        ],
    ),
    _playbook(
        category="lost_or_stolen_device",
        title="You lost or had a device stolen",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Do you have 'find my device' / remote-wipe enabled?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
            _triage(
                "q2",
                "Is the device signed into email/banking?",
                [
                    ("yes", "Yes"),
                    ("no", "No / not sure"),
                ],
            ),
        ],
        containment=[
            "Use 'find my device' to locate, lock, or wipe the device remotely.",
            "Change passwords for accounts accessed on the device (from another device).",
            "Revoke the device's sessions/tokens where possible.",
            "Report the loss to your carrier (to prevent SIM-swap) and to the police if stolen.",
        ],
        securing={
            "phone": [
                "Remotely wipe if recovery is unlikely.",
                "Contact the carrier to block the SIM.",
            ],
            "email": ["Sign out the lost device from your account's session list."],
            "cloud": ["Revoke device tokens and review account activity."],
        },
        verification=[
            "Confirm the device is locked/wiped via the tracking service.",
            "Confirm no unusual account activity after the loss.",
        ],
        not_to_do=[
            "Do not ignore it even if the device is later recovered.",
            "Do not reuse passwords that were saved on the device.",
        ],
        escalation="Report theft to the police and your carrier. Notify your organisation if it was a work device.",
        prevention=[
            "Enable screen locks and remote-wipe on all devices.",
            "Avoid saving passwords in plain sight on lost-able devices.",
        ],
    ),
    _playbook(
        category="unauthorised_account_activity",
        title="You see unauthorised activity on an account",
        urgency="high",
        triage=[
            _triage(
                "q1",
                "What kind of activity?",
                [
                    ("login", "Unknown logins / locations"),
                    ("changes", "Changed settings / recovery info"),
                    ("messages", "Messages/posts you did not send"),
                ],
            ),
        ],
        containment=[
            "Change the password and enable MFA.",
            "Sign out of all sessions.",
            "Remove any settings, forwarding, or recovery changes you did not make.",
            "Review the activity log for the full scope.",
        ],
        securing={
            "email": ["Secure email first — it is the master key."],
            "social": ["Audit posts/messages and remove unknown ones."],
            "banking": ["Alert the bank to monitor for fraud."],
            "cloud": ["Revoke unknown sessions and API keys."],
        },
        verification=[
            "After securing, confirm the activity log shows no further unknown events.",
        ],
        not_to_do=[
            "Do not dismiss small signs — they often escalate.",
        ],
        escalation="Involve the provider's support and your bank if financial activity is seen.",
        prevention=[
            "Enable MFA and monitor account activity regularly.",
        ],
    ),
    _playbook(
        category="accidental_confidential_data_disclosure",
        title="You accidentally disclosed confidential data",
        urgency="high",
        triage=[
            _triage(
                "q1",
                "What was disclosed?",
                [
                    ("credentials", "Credentials / passwords"),
                    ("personal", "Personal / financial data"),
                    ("org", "Organisation confidential data"),
                ],
            ),
            _triage(
                "q2",
                "Can the disclosure be undone (message recalled, access revoked)?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
        ],
        containment=[
            "If credentials: change them immediately.",
            "If possible, recall the message or revoke access.",
            "Notify the relevant party (e.g. your organisation's security/compliance team).",
            "Document what was disclosed, to whom, and when.",
        ],
        securing={
            "email": ["Secure any email accounts referenced."],
            "cloud": ["Revoke shared links / permissions you issued."],
        },
        verification=[
            "Confirm access is revoked and credentials are changed.",
        ],
        not_to_do=[
            "Do not hide the disclosure — early reporting limits harm.",
        ],
        escalation=(
            "For organisation data, follow your organisation's data-breach/incident-reporting "
            "policy and notify the security or compliance team promptly."
        ),
        prevention=[
            "Double-check recipients and permissions before sharing.",
            "Use least-privilege sharing and expiry on links.",
        ],
    ),
    _playbook(
        category="suspected_ransomware",
        title="You suspect a ransomware infection",
        urgency="critical",
        triage=[
            _triage(
                "q1",
                "Are files encrypted or is there a ransom note?",
                [
                    ("yes", "Yes"),
                    ("no", "Not sure"),
                ],
            ),
            _triage(
                "q2",
                "Do you have a recent offline/external backup?",
                [
                    ("yes", "Yes"),
                    ("no", "No"),
                ],
            ),
        ],
        containment=[
            "Isolate the affected device(s) from the network immediately.",
            "Do NOT pay the ransom (it does not guarantee recovery and may fund further crime).",
            "Identify the ransomware family if possible (the note may name it).",
            "Preserve evidence for investigators.",
        ],
        securing={
            "desktop": [
                "Do not reconnect other devices until the infection is understood.",
                "Restore from clean offline backups if available.",
            ],
        },
        verification=[
            "After remediation, verify backups are clean before restoring.",
            "Scan the whole network for lateral movement.",
        ],
        not_to_do=[
            "Do NOT pay the ransom.",
            "Do not reconnect encrypted drives to the network.",
            "Do not delete the ransom note (it is evidence).",
        ],
        escalation=(
            "Report to your organisation's security team and to law enforcement / national "
            "cybercrime authority. Engage professional incident response if available."
        ),
        prevention=[
            "Maintain regular offline/external backups (the 3-2-1 rule).",
            "Keep systems patched and use application allow-listing where possible.",
        ],
    ),
]


def get_playbook(category: str) -> dict | None:
    """Return the playbook for a category, or None if unknown."""
    for pb in PLAYBOOKS:
        if pb["category"] == category:
            return pb
    return None


def validate_playbooks() -> list[str]:
    """Validate all playbooks against the schema. Returns a list of problems."""
    problems: list[str] = []
    required_keys = {
        "category",
        "title",
        "urgency",
        "triage_questions",
        "containment_steps",
        "securing_steps",
        "verification_checks",
        "what_not_to_do",
        "escalation",
        "prevention_lessons",
        "disclaimer",
        "version",
    }
    seen_categories: set[str] = set()
    for pb in PLAYBOOKS:
        missing = required_keys - set(pb.keys())
        if missing:
            problems.append(f"{pb.get('category', '?')}: missing keys {missing}")
        if pb["category"] in seen_categories:
            problems.append(f"duplicate category: {pb['category']}")
        seen_categories.add(pb["category"])
        # No step may request credentials (spec 6.4 test).
        all_steps = pb["containment_steps"] + pb["verification_checks"] + pb["what_not_to_do"]
        for step in all_steps:
            low = step.lower()
            if "enter your password" in low or "provide your password" in low:
                problems.append(f"{pb['category']}: step requests credentials: {step}")
    # Ensure all 11 categories are covered.
    missing_categories = set(INCIDENT_CATEGORIES) - seen_categories
    if missing_categories:
        problems.append(f"missing categories: {missing_categories}")
    return problems
