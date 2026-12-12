"""Personal Defense Toolkit registry (direction update N9 — Part 6.5).

A new tool is one module with metadata (id, name, inputs, privacy class,
dimensions). Ten tools per Part 6.5:

1. email_phishing_analyser   — reuses the N6 deterministic email analyser
2. suspicious_url_analyser   — reuses the existing URL scanner
3. domain_intelligence       — DNS records, registration/age (optional lookup),
                               TLS cert validity/issuer via the SSRF-guarded
                               safe fetch; every field shows source and
                               "unavailable" when not obtained
4. password_strength         — runs ENTIRELY in the browser (zxcvbn); the
                               password is never sent to the server, never
                               logged, never given to the AI. This registry
                               entry records only that the tool was used.
5. account_security_checklist — email, social, banking, cloud
6. mfa_security_guide        — SMS vs authenticator vs passkeys vs hardware keys
7. mobile_security_checklist
8. privacy_assessment        — short questionnaire -> privacy_social_media evidence
9. data_breach_response      — decision-tree; optional k-anonymity breach check
                               DISABLED by default (follows N-5)
10. digital_safety_checkup   — consolidated review pulling Twin + checklists +
                               toolkit results into one report

Privacy classes (Part 3 / N-1):
- PERSONAL: tool runs / checklist progress belong to the user, invisible to orgs.
- BROWSER_ONLY: the password tool — nothing leaves the page.

Tool runs store only NON-SENSITIVE metadata. Checklists store progress per user;
completing checklist items writes small twin_evidence (tool_use weight 0.2).
"""

from __future__ import annotations

import enum

# The 13 Twin dimensions (imported type; kept as strings here to avoid a cycle).
TWIN_DIMENSIONS: list[str] = [
    "phishing_recognition",
    "social_engineering_awareness",
    "password_security",
    "authentication_mfa",
    "email_security",
    "mobile_security",
    "browser_web_safety",
    "privacy_social_media",
    "financial_fraud_awareness",
    "cloud_account_security",
    "ai_deepfake_threat_awareness",
    "incident_response_preparedness",
    "backup_recovery",
]


class PrivacyClass(str, enum.Enum):
    """How a tool's data is scoped (N-1 personal boundary)."""

    PERSONAL = "personal"  # owner_user_id, invisible to orgs unless shared
    BROWSER_ONLY = "browser_only"  # never leaves the page (password tool)


class ToolKind(str, enum.Enum):
    """Execution model of a tool."""

    SERVER_ANALYSER = "server_analyser"  # deterministic server-side analysis
    BROWSER_ONLY = "browser_only"  # runs in the browser, nothing sent
    CHECKLIST = "checklist"  # per-user progress checklist
    GUIDE = "guide"  # static guidance content
    QUESTIONNAIRE = "questionnaire"  # short questionnaire -> evidence
    DECISION_TREE = "decision_tree"  # branch-based guidance
    CONSOLIDATED = "consolidated"  # pulls other results into one report


class ToolMeta:
    """Metadata for one toolkit tool."""

    def __init__(
        self,
        tool_id: str,
        name: str,
        description: str,
        kind: ToolKind,
        privacy_class: PrivacyClass,
        dimensions: list[str],
        inputs: list[str],
        version: int = 1,
    ) -> None:
        self.tool_id = tool_id
        self.name = name
        self.description = description
        self.kind = kind
        self.privacy_class = privacy_class
        self.dimensions = dimensions
        self.inputs = inputs
        self.version = version

    def to_dict(self) -> dict:
        return {
            "id": self.tool_id,
            "name": self.name,
            "description": self.description,
            "kind": self.kind.value,
            "privacy_class": self.privacy_class.value,
            "dimensions": self.dimensions,
            "inputs": self.inputs,
            "version": self.version,
        }


# The registry: one entry per tool (Part 6.5). Ordered as in the spec.
TOOLS: list[ToolMeta] = [
    ToolMeta(
        tool_id="email_phishing_analyser",
        name="Email Phishing Analyser",
        description="Paste an email and get a deterministic phishing verdict with evidence.",
        kind=ToolKind.SERVER_ANALYSER,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["phishing_recognition", "email_security"],
        inputs=["email_content"],
    ),
    ToolMeta(
        tool_id="suspicious_url_analyser",
        name="Suspicious URL Analyser",
        description="Check a link for phishing indicators before you click.",
        kind=ToolKind.SERVER_ANALYSER,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["browser_web_safety", "phishing_recognition"],
        inputs=["url"],
    ),
    ToolMeta(
        tool_id="domain_intelligence",
        name="Domain Intelligence Checker",
        description="DNS records, registration/age (optional), TLS cert validity and issuer via a safe fetch. Unavailable fields are labelled.",
        kind=ToolKind.SERVER_ANALYSER,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["browser_web_safety", "phishing_recognition"],
        inputs=["domain"],
    ),
    ToolMeta(
        tool_id="password_strength",
        name="Password Strength Education",
        description="Test a password's strength entirely in your browser. It is never sent to the server, never logged, never given to the AI.",
        kind=ToolKind.BROWSER_ONLY,
        privacy_class=PrivacyClass.BROWSER_ONLY,
        dimensions=["password_security"],
        inputs=["password_browser_only"],
    ),
    ToolMeta(
        tool_id="account_security_checklist",
        name="Account Security Checklist",
        description="Work through email, social, banking and cloud account security steps.",
        kind=ToolKind.CHECKLIST,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["email_security", "cloud_account_security", "authentication_mfa"],
        inputs=[],
    ),
    ToolMeta(
        tool_id="mfa_security_guide",
        name="MFA Security Guide",
        description="Compare SMS, authenticator apps, passkeys and hardware keys for multi-factor authentication.",
        kind=ToolKind.GUIDE,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["authentication_mfa"],
        inputs=[],
    ),
    ToolMeta(
        tool_id="mobile_security_checklist",
        name="Mobile Security Checklist",
        description="Harden your phone: lock screen, updates, app permissions, find-my-device.",
        kind=ToolKind.CHECKLIST,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["mobile_security"],
        inputs=[],
    ),
    ToolMeta(
        tool_id="privacy_assessment",
        name="Privacy Assessment",
        description="A short questionnaire about your social-media and privacy habits.",
        kind=ToolKind.QUESTIONNAIRE,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["privacy_social_media"],
        inputs=["questionnaire_answers"],
    ),
    ToolMeta(
        tool_id="data_breach_response",
        name="Data Breach Response Guidance",
        description="A decision tree for responding to a data breach. The optional breach-service range check is disabled by default.",
        kind=ToolKind.DECISION_TREE,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=["incident_response_preparedness", "privacy_social_media"],
        inputs=[],
    ),
    ToolMeta(
        tool_id="digital_safety_checkup",
        name="Digital Safety Checkup",
        description="A consolidated review that pulls your Twin, checklists and toolkit results into one report.",
        kind=ToolKind.CONSOLIDATED,
        privacy_class=PrivacyClass.PERSONAL,
        dimensions=TWIN_DIMENSIONS[:],  # touches all dimensions
        inputs=[],
    ),
]

# Fast lookup by id.
TOOL_INDEX: dict[str, ToolMeta] = {t.tool_id: t for t in TOOLS}


def get_tool(tool_id: str) -> ToolMeta | None:
    """Return the tool metadata for an id, or None."""
    return TOOL_INDEX.get(tool_id)


def list_tools() -> list[dict]:
    """Return all tool metadata as dicts (for the registry endpoint)."""
    return [t.to_dict() for t in TOOLS]


def validate_registry() -> list[str]:
    """Validate the registry. Returns a list of problems."""
    problems: list[str] = []
    seen: set[str] = set()
    for t in TOOLS:
        if t.tool_id in seen:
            problems.append(f"duplicate tool id: {t.tool_id}")
        seen.add(t.tool_id)
        if not t.name or not t.description:
            problems.append(f"{t.tool_id}: missing name/description")
        for dim in t.dimensions:
            if dim not in TWIN_DIMENSIONS:
                problems.append(f"{t.tool_id}: unknown dimension {dim}")
    if len(TOOLS) != 10:
        problems.append(f"expected 10 tools, found {len(TOOLS)}")
    # The password tool MUST be browser-only (never sends the password).
    pw = TOOL_INDEX.get("password_strength")
    if pw is None or pw.privacy_class != PrivacyClass.BROWSER_ONLY:
        problems.append("password_strength must be BROWSER_ONLY")
    if pw is not None and "password_browser_only" not in pw.inputs:
        problems.append("password_strength must declare browser-only input")
    return problems
