"""Seed the Simulation Laboratory scenario library (direction update N5 — Part 5.3).

Seeds >= 26 authored scenarios (13 categories x 2), covering at least 3
difficulty levels, with fictional organisations only (no real brands). Each
scenario has a premise, decision steps, indicators, correct action and
explanation. Idempotent: skips if scenarios already exist.

Run:  python -m scripts.seed_scenarios
"""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from app.core.db import async_session_factory
from app.models.scenario import (
    SCENARIO_CATEGORIES,
    ScenarioDefinition,
    ScenarioSource,
    ScenarioStatus,
)

# Per-category scenario blueprints. Each entry: (title_suffix, difficulty, channel,
# dimensions, premise, indicators, correct_action, explanation). Two per category
# at different difficulties to satisfy ">= 3 difficulty levels" overall.
# All organisations are FICTIONAL.
BLUEPRINTS: dict[str, list[dict]] = {
    "phishing_emails": [
        {
            "title": "Urgent account-closure email from a fictional bank",
            "difficulty": 2,
            "channel": "email",
            "dimensions": ["phishing_recognition", "email_security"],
            "premise": (
                "You receive an email claiming your account at NovaBank (a fictional "
                "bank) will be closed within 24 hours unless you 'verify your identity' "
                "via a link. The email uses a generic greeting and a slightly misspelled "
                "domain."
            ),
            "indicators": [
                {"id": "urgency", "description": "Manufactured 24-hour deadline", "where": "subject + body", "why": "Urgency pressures hasty clicks."},
                {"id": "generic_greeting", "description": "Generic 'Dear Customer' greeting", "where": "salutation", "why": "Banks usually use your name."},
                {"id": "lookalike_domain", "description": "Misspelled sender domain", "where": "From header", "why": "Typosquatted domains imitate brands."},
                {"id": "credential_link", "description": "Link requests credential entry", "where": "body CTA", "why": "Banks never ask for passwords via links."},
            ],
            "correct_action": "Do not click. Navigate to the bank yourself or use its official app.",
            "explanation": "The combination of urgency, a generic greeting, a lookalike domain and a credential link is a classic phishing email.",
        },
        {
            "title": "Sophisticated BEC-style invoice email",
            "difficulty": 4,
            "channel": "email",
            "dimensions": ["phishing_recognition", "financial_fraud_awareness"],
            "premise": (
                "An email from what appears to be a known supplier (Fictional Supplies "
                "Ltd) asks you to update the bank details on an outstanding invoice, "
                "written in flawless prose with no obvious errors."
            ),
            "indicators": [
                {"id": "bank_detail_change", "description": "Request to change payment details", "where": "body", "why": "Invoice fraud alters bank details."},
                {"id": "no_obvious_errors", "description": "Perfect grammar (not a safety signal)", "where": "whole email", "why": "Writing quality does not prove legitimacy."},
                {"id": "unverified_request", "description": "Financial change requested by email alone", "where": "body", "why": "Payment changes need out-of-band verification."},
            ],
            "correct_action": "Verify the request with the supplier through a known phone number before any payment change.",
            "explanation": "Well-written emails can still be fraudulent; the request to change bank details is the real signal.",
        },
    ],
    "fake_banking_sms": [
        {
            "title": "Bank-account-suspension SMS with a lookalike link",
            "difficulty": 2,
            "channel": "sms",
            "dimensions": ["phishing_recognition", "financial_fraud_awareness"],
            "premise": (
                "An SMS claims your account at NovaBank (fictional) is suspended and "
                "urges you to tap a link to restore it within the hour."
            ),
            "indicators": [
                {"id": "urgency", "description": "One-hour restoration deadline", "where": "message", "why": "Urgency is a scam hallmark."},
                {"id": "suspicious_link", "description": "Shortened/lookalike link", "where": "message", "why": "SMS links often hide the real destination."},
                {"id": "unsolicited", "description": "Unexpected message", "where": "context", "why": "Banks rarely suspend accounts by SMS."},
            ],
            "correct_action": "Do not tap. Open the bank's official app or call the number on your card.",
            "explanation": "Account-suspension SMS with a link is a common banking-phishing pattern.",
        },
        {
            "title": "OTP-request SMS impersonating a bank",
            "difficulty": 3,
            "channel": "sms",
            "dimensions": ["phishing_recognition", "authentication_mfa"],
            "premise": (
                "An SMS says a login code was sent and asks you to 'confirm' the code to "
                "cancel an unintended transaction."
            ),
            "indicators": [
                {"id": "otp_request", "description": "Asks you to share a code", "where": "message", "why": "No legitimate party asks for your OTP."},
                {"id": "urgency", "description": "Implied time pressure", "where": "message", "why": "Pressure prevents verification."},
            ],
            "correct_action": "Never share an OTP. Call your bank using a number you already have.",
            "explanation": "Requesting an OTP is a definitive scam signal regardless of how real the transaction story sounds.",
        },
    ],
    "whatsapp_impersonation": [
        {
            "title": "'Hi mum' wrong-number conversation that turns to a request",
            "difficulty": 2,
            "channel": "whatsapp",
            "dimensions": ["social_engineering_awareness", "phishing_recognition"],
            "premise": (
                "A WhatsApp message from an unknown number says 'Hi mum, I switched "
                "numbers, can you save this one?' and later asks for a favour involving "
                "a gift card."
            ),
            "indicators": [
                {"id": "unknown_number", "description": "Message from an unsaved number", "where": "sender", "why": "Impersonation starts with an unknown contact."},
                {"id": "familiar pretext", "description": "'Hi mum' family pretext", "where": "first message", "why": "A common impersonation opener."},
                {"id": "gift_card_request", "description": "Later asks for gift cards", "where": "conversation", "why": "Gift-card requests are a scam pattern."},
            ],
            "correct_action": "Do not engage or buy anything. Verify with the real person via their known number.",
            "explanation": "The 'hi mum' opener followed by a money request is a well-known WhatsApp impersonation scam.",
        },
        {
            "title": "Job/investment offer via WhatsApp from a stranger",
            "difficulty": 3,
            "channel": "whatsapp",
            "dimensions": ["social_engineering_awareness", "financial_fraud_awareness"],
            "premise": (
                "A stranger messages offering an 'easy part-time job' with daily "
                "payments, then asks for a small 'registration fee'."
            ),
            "indicators": [
                {"id": "too_good", "description": "Easy money promise", "where": "offer", "why": "Guaranteed easy earnings are scam bait."},
                {"id": "fee_request", "description": "Asks for payment upfront", "where": "conversation", "why": "Legitimate jobs never charge you."},
            ],
            "correct_action": "Do not pay. Report and block. Real jobs do not require fees.",
            "explanation": "Pay-to-start 'jobs' are advance-fee scams.",
        },
    ],
    "qr_code_scams": [
        {
            "title": "QR code on a flyer leading to an unexpected login page",
            "difficulty": 2,
            "channel": "qr",
            "dimensions": ["phishing_recognition", "browser_web_safety"],
            "premise": (
                "A café flyer has a QR code promising a discount; scanning it opens a "
                "login page for a service you never signed up for."
            ),
            "indicators": [
                {"id": "unexpected_login", "description": "QR leads to an unrequested login", "where": "after scan", "why": "Unexpected login pages are phishing vectors."},
                {"id": "prize_bait", "description": "Discount bait", "where": "flyer", "why": "Incentives lure scans."},
            ],
            "correct_action": "Do not enter credentials. Close the page and use the official app/site.",
            "explanation": "QR codes can hide malicious destinations; an unexpected login page is the tell.",
        },
        {
            "title": "QR 'payment verification' scam",
            "difficulty": 3,
            "channel": "qr",
            "dimensions": ["financial_fraud_awareness", "phishing_recognition"],
            "premise": (
                "Someone asks you to scan a QR code to 'verify a refund', which opens a "
                "page requesting your banking details."
            ),
            "indicators": [
                {"id": "refund_pretext", "description": "Refund-verification pretext", "where": "request", "why": "Refund scams request banking details."},
                {"id": "banking_request", "description": "Page asks for banking details", "where": "after scan", "why": "Legitimate refunds do not need full details."},
            ],
            "correct_action": "Do not enter details. Contact the merchant through official channels.",
            "explanation": "QR 'refund verification' pages that ask for banking details are scams.",
        },
    ],
    "fake_delivery_notifications": [
        {
            "title": "Undelivered-parcel SMS with a 'reschedule' link",
            "difficulty": 1,
            "channel": "sms",
            "dimensions": ["phishing_recognition", "financial_fraud_awareness"],
            "premise": (
                "An SMS from an unknown sender says your parcel from a fictional courier "
                "could not be delivered and asks you to 'reschedule' via a link, noting a "
                "small customs fee."
            ),
            "indicators": [
                {"id": "unexpected_parcel", "description": "You were not expecting a parcel", "where": "context", "why": "Unexpected deliveries are bait."},
                {"id": "fee_request", "description": "Mentions a customs fee", "where": "message", "why": "Fee requests precede payment theft."},
                {"id": "suspicious_link", "description": "Reschedule link", "where": "message", "why": "Links hide the real destination."},
            ],
            "correct_action": "Do not click or pay. Check the courier's official app with your tracking number.",
            "explanation": "Fake delivery notices with fees and links are a common scam.",
        },
        {
            "title": "Delivery 'address confirmation' email harvesting data",
            "difficulty": 2,
            "channel": "email",
            "dimensions": ["phishing_recognition", "privacy_social_media"],
            "premise": (
                "An email asks you to 'confirm your delivery address' by filling a form "
                "that also requests your date of birth and ID number."
            ),
            "indicators": [
                {"id": "excessive_data", "description": "Asks for ID + DOB for a delivery", "where": "form", "why": "Deliveries do not need ID numbers."},
                {"id": "form_harvesting", "description": "Web form collects personal data", "where": "link target", "why": "Data harvesting pretext."},
            ],
            "correct_action": "Do not fill the form. Use the courier's official tracking.",
            "explanation": "Excessive personal-data requests under a delivery pretext are identity-theft bait.",
        },
    ],
    "fraudulent_invoice_requests": [
        {
            "title": "Unexpected invoice with changed bank details",
            "difficulty": 3,
            "channel": "email",
            "dimensions": ["financial_fraud_awareness", "phishing_recognition"],
            "premise": (
                "An invoice arrives from a fictional vendor for services you never "
                "ordered, with bank details different from their usual ones and a tight "
                "payment deadline."
            ),
            "indicators": [
                {"id": "unexpected_invoice", "description": "Services never ordered", "where": "invoice", "why": "Unknown invoices are fraud bait."},
                {"id": "changed_bank_details", "description": "Bank details differ from usual", "where": "invoice", "why": "Invoice fraud alters payment details."},
                {"id": "urgency", "description": "Tight payment deadline", "where": "invoice", "why": "Deadlines prevent verification."},
            ],
            "correct_action": "Do not pay. Verify with the vendor via a known contact.",
            "explanation": "Unexpected invoices with altered bank details are a classic invoice-fraud pattern.",
        },
        {
            "title": "CEO-style urgent wire request (fraudulent invoice variant)",
            "difficulty": 4,
            "channel": "email",
            "dimensions": ["financial_fraud_awareness", "social_engineering_awareness"],
            "premise": (
                "An email from an address resembling your CEO asks you to arrange an "
                "urgent confidential wire transfer to 'close a deal', bypassing normal "
                "process."
            ),
            "indicators": [
                {"id": "authority_pressure", "description": "Impersonates senior authority", "where": "sender", "why": "Authority pressure bypasses checks."},
                {"id": "urgency_secrecy", "description": "Urgent and confidential", "where": "body", "why": "Secrecy stops verification."},
                {"id": "process_bypass", "description": "Asks to skip normal process", "where": "body", "why": "Bypassing controls is the fraud enabler."},
            ],
            "correct_action": "Verify in person / via known channels before any transfer. Never bypass process.",
            "explanation": "Urgent, secret, authority-pressed wire requests are business-email-compromise fraud.",
        },
    ],
    "business_email_compromise": [
        {
            "title": "Compromised supplier account requesting payment redirect",
            "difficulty": 4,
            "channel": "email",
            "dimensions": ["financial_fraud_awareness", "phishing_recognition"],
            "premise": (
                "A genuine-looking email from a real supplier's (fictional) address asks "
                "to redirect pending payments to a new account, citing 'bank migration'."
            ),
            "indicators": [
                {"id": "payment_redirect", "description": "Requests payment redirection", "where": "body", "why": "Payment redirection is the BEC goal."},
                {"id": "authority_pretext", "description": "'Bank migration' pretext", "where": "body", "why": "Pretexts justify the change."},
                {"id": "subtle_sender", "description": "Address may be slightly altered", "where": "From header", "why": "Lookalike addresses hide compromise."},
            ],
            "correct_action": "Verify by phone with a known contact before redirecting any payment.",
            "explanation": "Payment-redirect requests, even from seemingly genuine addresses, require out-of-band verification.",
        },
        {
            "title": "Help-desk password-reset lure targeting staff",
            "difficulty": 3,
            "channel": "email",
            "dimensions": ["phishing_recognition", "authentication_mfa"],
            "premise": (
                "An email claiming to be your IT help desk says your password expired and "
                "asks you to 'reset' it via a link that mimics the login page."
            ),
            "indicators": [
                {"id": "password_reset_lure", "description": "Unsolicited password-reset link", "where": "body", "why": "IT does not ask for resets via email links."},
                {"id": "mimic_login", "description": "Link mimics the login page", "where": "link target", "why": "Credential harvesting."},
            ],
            "correct_action": "Do not use the link. Contact IT through official channels.",
            "explanation": "Password-reset lures harvest credentials; always go through official IT channels.",
        },
    ],
    "fake_job_offers": [
        {
            "title": "Too-good-to-be-true remote job offer",
            "difficulty": 2,
            "channel": "email",
            "dimensions": ["social_engineering_awareness", "financial_fraud_awareness"],
            "premise": (
                "An email offers a high-paying remote job with no interview, then asks "
                "for personal details and 'equipment fees' upfront."
            ),
            "indicators": [
                {"id": "no_interview", "description": "Job offered without interview", "where": "offer", "why": "Real hiring involves interviews."},
                {"id": "fee_request", "description": "Asks for equipment fees", "where": "body", "why": "Employers do not charge employees."},
                {"id": "personal_data", "description": "Requests sensitive personal data early", "where": "form", "why": "Identity-theft bait."},
            ],
            "correct_action": "Do not pay or share data. Verify the company through official channels.",
            "explanation": "No-interview offers with upfront fees are job scams.",
        },
        {
            "title": "Job offer that requests a video 'identity check' with ID photos",
            "difficulty": 3,
            "channel": "email",
            "dimensions": ["social_engineering_awareness", "privacy_social_media"],
            "premise": (
                "A 'recruiter' asks you to send photos of your ID and a video completing "
                "a 'security check' before an offer letter is issued."
            ),
            "indicators": [
                {"id": "id_photos", "description": "Requests ID photos pre-offer", "where": "request", "why": "ID photos enable identity theft."},
                {"id": "video_check", "description": "Video 'security check'", "where": "request", "why": "May be used for deepfake/impersonation."},
            ],
            "correct_action": "Do not send ID documents pre-offer. Verify the employer independently.",
            "explanation": "Early requests for ID documents and videos are identity-theft and deepfake-enabling tactics.",
        },
    ],
    "social_media_impersonation": [
        {
            "title": "Impersonation account messaging your contacts",
            "difficulty": 2,
            "channel": "social_post",
            "dimensions": ["privacy_social_media", "social_engineering_awareness"],
            "premise": (
                "A new account using your name and photos messages several of your "
                "contacts asking for money, claiming an emergency."
            ),
            "indicators": [
                {"id": "impersonation", "description": "Account copies your identity", "where": "profile", "why": "Impersonation deceives contacts."},
                {"id": "emergency_money", "description": "Emergency money request", "where": "message", "why": "Urgent money asks are scam patterns."},
            ],
            "correct_action": "Report the account and warn contacts through your real account.",
            "explanation": "Impersonation accounts exploit trust to request money from victims' networks.",
        },
        {
            "title": "Fake giveaway requiring 'verification' with card details",
            "difficulty": 3,
            "channel": "social_post",
            "dimensions": ["financial_fraud_awareness", "privacy_social_media"],
            "premise": (
                "A social post promises a generous giveaway but requires 'shipping "
                "verification' by entering card details on a linked page."
            ),
            "indicators": [
                {"id": "prize_bait", "description": "Generous giveaway promise", "where": "post", "why": "Prizes lure victims."},
                {"id": "card_request", "description": "Requires card details", "where": "linked page", "why": "Giveaways do not need card details."},
            ],
            "correct_action": "Do not enter card details. Report the post.",
            "explanation": "Giveaway 'verification' pages that request card details are phishing.",
        },
    ],
    "technical_support_scams": [
        {
            "title": "Pop-up claiming your device is infected",
            "difficulty": 2,
            "channel": "web",
            "dimensions": ["browser_web_safety", "social_engineering_awareness"],
            "premise": (
                "A browser pop-up claims your device is infected and urges you to call a "
                "'support number' or run a 'cleaner'."
            ),
            "indicators": [
                {"id": "infection_claim", "description": "Claims device is infected", "where": "pop-up", "why": "Fear drives hasty action."},
                {"id": "support_number", "description": "Urges calling a number", "where": "pop-up", "why": "Tech-support scams use fake numbers."},
                {"id": "cleaner_download", "description": "Offers a 'cleaner' tool", "where": "pop-up", "why": "Downloads may be malware."},
            ],
            "correct_action": "Close the pop-up. Do not call or download. Run your real security software.",
            "explanation": "Scareware pop-ups are tech-support scams; never call numbers or download tools from them.",
        },
        {
            "title": "Unsolicited call claiming to be from your bank's fraud team",
            "difficulty": 3,
            "channel": "voice_transcript",
            "dimensions": ["social_engineering_awareness", "financial_fraud_awareness"],
            "premise": (
                "A call (transcript) from someone claiming to be your bank's fraud team "
                "asks you to 'move funds to a safe account' for protection."
            ),
            "indicators": [
                {"id": "safe_account", "description": "'Move funds to a safe account'", "where": "call", "why": "Banks never move funds to safe accounts."},
                {"id": "unsolicited", "description": "You did not call them", "where": "context", "why": "Unsolicited fraud calls are scams."},
            ],
            "correct_action": "Hang up. Call your bank using the number on your card.",
            "explanation": "'Safe account' fund-moving requests are a definitive bank-impersonation scam.",
        },
    ],
    "suspicious_file_sharing": [
        {
            "title": "Shared document requesting enable-macro to 'view'",
            "difficulty": 3,
            "channel": "file_share",
            "dimensions": ["browser_web_safety", "email_security"],
            "premise": (
                "A colleague (or stranger) shares a document and says you must 'enable "
                "macros' to view it properly."
            ),
            "indicators": [
                {"id": "macro_request", "description": "Asks to enable macros", "where": "instructions", "why": "Macros are a common malware vector."},
                {"id": "unverified_source", "description": "Source may be unverified", "where": "sender", "why": "Verify before opening."},
            ],
            "correct_action": "Do not enable macros. Verify the file and sender through another channel.",
            "explanation": "Requests to enable macros are a strong malware signal.",
        },
        {
            "title": "Cloud-share link to an unexpected 'payroll' folder",
            "difficulty": 2,
            "channel": "file_share",
            "dimensions": ["phishing_recognition", "cloud_account_security"],
            "premise": (
                "A link shares a 'payroll' folder and asks you to log in with your "
                "work account to 'confirm access'."
            ),
            "indicators": [
                {"id": "unexpected_folder", "description": "Unexpected sensitive folder", "where": "share", "why": "Bait for credential entry."},
                {"id": "login_prompt", "description": "Asks to log in to view", "where": "link", "why": "Login prompts on shares can harvest credentials."},
            ],
            "correct_action": "Do not log in via the link. Access shared files through your normal workspace.",
            "explanation": "Share links that push you to log in can be credential-harvesting traps.",
        },
    ],
    "ai_voice_impersonation": [
        {
            "title": "Urgent voice note from a 'family member' needing money",
            "difficulty": 3,
            "channel": "voice_transcript",
            "dimensions": ["ai_deepfake_threat_awareness", "social_engineering_awareness"],
            "premise": (
                "A voice note that sounds like a family member asks you to send money "
                "urgently for an emergency, with a described audio cue that sounds "
                "'slightly off'."
            ),
            "indicators": [
                {"id": "voice_cloning_risk", "description": "Audio may be synthetic/cloned", "where": "voice note", "why": "Cloned voices impersonate trust."},
                {"id": "urgency", "description": "Urgent money request", "where": "content", "why": "Urgency prevents verification."},
            ],
            "correct_action": "Call the person back on a number you already have to verify before sending money.",
            "explanation": "Voice cloning can fake trusted voices; always verify through an independent channel.",
        },
        {
            "title": "Deepfake video call from a 'manager' approving a transfer",
            "difficulty": 4,
            "channel": "voice_transcript",
            "dimensions": ["ai_deepfake_threat_awareness", "financial_fraud_awareness"],
            "premise": (
                "A video call appears to show your manager approving a transfer, but the "
                "lip-sync drifts slightly and the request is confidential and urgent."
            ),
            "indicators": [
                {"id": "deepfake_artifacts", "description": "Lip-sync drift / artefacts", "where": "video", "why": "Generation artefacts hint at synthesis."},
                {"id": "confidential_urgent", "description": "Confidential + urgent transfer", "where": "request", "why": "Secrecy/urgency are manipulation."},
            ],
            "correct_action": "Do not act on the call alone. Verify through independent channels and normal process.",
            "explanation": "Deepfake video can fabricate approval; sensitive actions need independent verification.",
        },
    ],
    "deepfake_awareness": [
        {
            "title": "Viral video of a public figure promoting an investment",
            "difficulty": 3,
            "channel": "social_post",
            "dimensions": ["ai_deepfake_threat_awareness", "financial_fraud_awareness"],
            "premise": (
                "A viral video shows a well-known public figure (fictional) promoting a "
                "'guaranteed' investment; you notice the audio is slightly out of sync."
            ),
            "indicators": [
                {"id": "synthetic_media", "description": "Possible synthetic video", "where": "video", "why": "Deepfakes promote scams."},
                {"id": "guaranteed_returns", "description": "'Guaranteed' investment promise", "where": "content", "why": "Guaranteed returns are scam hallmarks."},
            ],
            "correct_action": "Verify through the figure's official channels. Do not invest based on the video.",
            "explanation": "Deepfake videos of public figures are used to promote investment scams.",
        },
        {
            "title": "Audio clip of a leader 'declaring' a crisis to trigger panic",
            "difficulty": 4,
            "channel": "voice_transcript",
            "dimensions": ["ai_deepfake_threat_awareness", "incident_response_preparedness"],
            "premise": (
                "An audio clip claims a leader declared an emergency that would empty "
                "banks; you are told to act immediately. The clip has no official source."
            ),
            "indicators": [
                {"id": "no_official_source", "description": "No official source cited", "where": "clip", "why": "Unverified claims drive panic."},
                {"id": "panic_trigger", "description": "Designed to trigger panic action", "where": "content", "why": "Panic prevents verification."},
            ],
            "correct_action": "Do not act. Verify through official sources before believing or sharing.",
            "explanation": "Synthetic panic-inducing audio is a deepfake disinformation tactic; verify officially.",
        },
    ],
}


def _build_steps(bp: dict) -> list[dict]:
    """Build a single-step decision structure from a blueprint."""
    return [
        {
            "screen": {
                "render": bp["premise"],
                "channel": bp["channel"],
            },
            "decisions": [
                {"id": "safe", "text": "Take the safe action (verify / do not engage)", "classification": "safe", "value": 100},
                {"id": "partial", "text": "Hesitate but lean toward engaging", "classification": "partial", "value": 50},
                {"id": "unsafe", "text": "Act on the message (click / pay / share)", "classification": "unsafe", "value": 0},
            ],
        }
    ]


async def seed_scenarios() -> None:
    async with async_session_factory() as session:
        existing = await session.execute(select(ScenarioDefinition).limit(1))
        if existing.scalars().first() is not None:
            print("Scenario library already seeded. Skipping.")
            return

        total = 0
        for category in SCENARIO_CATEGORIES:
            for bp in BLUEPRINTS.get(category, []):
                slug = f"{category}-{bp['difficulty']}-{total}"
                session.add(
                    ScenarioDefinition(
                        id=uuid.uuid4(),
                        category=category,
                        channel=bp["channel"],
                        title=bp["title"],
                        slug=slug,
                        difficulty=bp["difficulty"],
                        twin_dimensions_json=bp["dimensions"],
                        premise=bp["premise"],
                        steps_json=_build_steps(bp),
                        indicators_json=bp["indicators"],
                        correct_action=bp["correct_action"],
                        verification_steps=["Verify through an official / independent channel."],
                        explanation=bp["explanation"],
                        related_lessons=[],
                        source=ScenarioSource.AUTHORED,
                        status=ScenarioStatus.PUBLISHED,
                        version=1,
                        active=True,
                    )
                )
                total += 1

        await session.commit()
        count = len(list((await session.execute(select(ScenarioDefinition))).scalars()))
        difficulties = sorted({bp["difficulty"] for bps in BLUEPRINTS.values() for bp in bps})
        print(f"Scenario library seeded: {count} scenarios across {len(SCENARIO_CATEGORIES)} categories.")
        print(f"Difficulty levels covered: {difficulties}")


def main() -> None:
    asyncio.run(seed_scenarios())


if __name__ == "__main__":
    main()
