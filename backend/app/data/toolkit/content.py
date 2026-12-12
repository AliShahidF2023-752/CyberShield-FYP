"""Personal Defense Toolkit static content (N9 — Part 6.5).

Checklists, MFA guide, privacy questionnaire and the data-breach decision tree.
Long-form authored guidance prose — no credentials are ever requested. Versioned
(v1). The breach-service range check is DISABLED by default (follows N-5).
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Checklist item definitions (static content; no credentials ever requested).
# ---------------------------------------------------------------------------

ACCOUNT_SECURITY_CHECKLIST: list[dict] = [
    {"id": "email_mfa", "text": "Enable multi-factor authentication on your email account."},
    {
        "id": "email_recovery",
        "text": "Review and secure email recovery options (phone / backup email).",
    },
    {
        "id": "email_filters",
        "text": "Check email forwarding rules and aliases for anything you did not add.",
    },
    {"id": "social_mfa", "text": "Enable MFA on your social media accounts."},
    {
        "id": "social_sessions",
        "text": "Review logged-in sessions on social accounts; log out unknown ones.",
    },
    {"id": "banking_mfa", "text": "Enable MFA / alerts on your online banking."},
    {"id": "banking_monitor", "text": "Set up transaction alerts and review recent activity."},
    {
        "id": "cloud_mfa",
        "text": "Enable MFA on your cloud accounts (Drive, iCloud, OneDrive...).",
    },
    {
        "id": "cloud_keys",
        "text": "Review cloud app permissions and API keys; revoke unknown ones.",
    },
    {
        "id": "password_manager",
        "text": "Use a password manager with a unique password per account.",
    },
]

MOBILE_SECURITY_CHECKLIST: list[dict] = [
    {
        "id": "screen_lock",
        "text": "Use a strong screen lock (biometric or long PIN, not 4-digit).",
    },
    {"id": "os_updates", "text": "Keep the operating system up to date."},
    {"id": "app_source", "text": "Install apps only from the official app store."},
    {
        "id": "app_permissions",
        "text": "Review app permissions; deny what an app does not need.",
    },
    {"id": "find_device", "text": "Enable find-my-device and remote lock/wipe."},
    {
        "id": "auto_lock",
        "text": "Set the screen to auto-lock after a short idle period.",
    },
    {"id": "backup", "text": "Back up your phone regularly (encrypted cloud or offline)."},
    {
        "id": "public_wifi",
        "text": "Avoid sensitive transactions on public Wi-Fi (use a trusted VPN or mobile data).",
    },
]

CHECKLISTS: dict[str, list[dict]] = {
    "account_security_checklist": ACCOUNT_SECURITY_CHECKLIST,
    "mobile_security_checklist": MOBILE_SECURITY_CHECKLIST,
}

# ---------------------------------------------------------------------------
# MFA guide content (static; compares the four methods).
# ---------------------------------------------------------------------------

MFA_GUIDE: list[dict] = [
    {
        "method": "SMS one-time codes",
        "strength": "Moderate",
        "detail": (
            "Easy to use, but vulnerable to SIM-swap and interception. Prefer app-based "
            "or hardware methods where possible."
        ),
    },
    {
        "method": "Authenticator apps (TOTP)",
        "strength": "Strong",
        "detail": (
            "Codes generated locally from a shared secret; not sent over the network. "
            "Resistant to SIM-swap."
        ),
    },
    {
        "method": "Passkeys",
        "strength": "Strongest",
        "detail": (
            "Phishing-resistant public-key credentials bound to the site; stored in your "
            "device / password manager."
        ),
    },
    {
        "method": "Hardware security keys",
        "strength": "Strongest",
        "detail": (
            "Physical devices (e.g. USB/NFC) that sign a challenge; highest assurance "
            "against phishing."
        ),
    },
]

# ---------------------------------------------------------------------------
# Privacy assessment questionnaire (short; produces privacy_social_media evidence).
# ---------------------------------------------------------------------------

PRIVACY_QUESTIONNAIRE: list[dict] = [
    {
        "id": "profile_visibility",
        "question": "What is the visibility of your social media profiles?",
        "options": [
            {"id": "public", "text": "Public", "score": 20},
            {"id": "friends", "text": "Friends only", "score": 70},
            {"id": "private", "text": "Private / limited", "score": 95},
        ],
    },
    {
        "id": "personal_sharing",
        "question": "Do you post personal details (address, workplace, travel plans)?",
        "options": [
            {"id": "often", "text": "Often", "score": 25},
            {"id": "sometimes", "text": "Sometimes", "score": 60},
            {"id": "rarely", "text": "Rarely / never", "score": 95},
        ],
    },
    {
        "id": "third_party_apps",
        "question": "How many third-party apps are connected to your social accounts?",
        "options": [
            {"id": "many", "text": "Many / not sure", "score": 30},
            {"id": "some", "text": "A few", "score": 65},
            {"id": "none", "text": "None / reviewed recently", "score": 95},
        ],
    },
    {
        "id": "data_breach_alerts",
        "question": "Do you use a service to alert you if your email appears in a data breach?",
        "options": [
            {"id": "no", "text": "No", "score": 30},
            {"id": "maybe", "text": "Not sure", "score": 60},
            {"id": "yes", "text": "Yes", "score": 90},
        ],
    },
]

# ---------------------------------------------------------------------------
# Data breach response decision tree (static guidance; breach-service check OFF).
# ---------------------------------------------------------------------------

DATA_BREACH_TREE: dict = {
    "start": {
        "question": "Did you receive a notification that your data was part of a breach?",
        "branches": {
            "yes": {"goto": "assess_scope"},
            "unsure": {"goto": "verify_notice"},
        },
    },
    "verify_notice": {
        "question": "Verify the notice is genuine (do not click links; go to the service directly).",
        "branches": {"confirmed": {"goto": "assess_scope"}, "fake": {"goto": "treat_as_phishing"}},
    },
    "treat_as_phishing": {
        "guidance": (
            "This looks like phishing. Do not click links or enter credentials. Use the "
            "Incident Companion to report it."
        ),
        "end": True,
    },
    "assess_scope": {
        "question": "What was exposed? (credentials, financial, personal ID)",
        "branches": {
            "credentials": {"goto": "change_passwords"},
            "financial": {"goto": "contact_bank"},
            "personal_id": {"goto": "monitor_identity"},
        },
    },
    "change_passwords": {
        "guidance": (
            "Change the password on the affected service AND anywhere it was reused. "
            "Enable MFA."
        ),
        "end": True,
    },
    "contact_bank": {
        "guidance": (
            "Contact your bank/card issuer using official numbers. Monitor statements "
            "for fraud."
        ),
        "end": True,
    },
    "monitor_identity": {
        "guidance": (
            "Monitor for identity misuse. Consider a fraud alert with the credit "
            "bureaus where available."
        ),
        "end": True,
    },
}
