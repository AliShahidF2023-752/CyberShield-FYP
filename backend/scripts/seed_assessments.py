"""Seed the Assessment question bank + baseline assessment (direction update N3 — Part 5.2).

Seeds >= 120 original questions (13 twin dimensions x >= 8), with parallel forms
A/B for study mode, reviewed scenario-choice items, and a baseline assessment
definition (26 questions: 2 per dimension + 3 scenario items). Idempotent: on
re-run it keeps existing rows but adds missing scenario items and patches the
baseline/topic definitions (selection rules, pass marks, dimensions).

Run:  python -m scripts.seed_assessments
"""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import func, select

from app.core.db import async_session_factory
from app.models.assessment import (
    AssessmentDefinition,
    AssessmentType,
    QuestionBank,
    QuestionForm,
    QuestionSource,
    QuestionStatus,
    QuestionType,
)

# The 13 twin dimensions (Part 4.1).
DIMENSIONS = [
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

# Original questions per dimension. Each: (stem, options[4], correct_idx, explanation, difficulty).
# Two variants per dimension so forms A and B can differ; the seed picks form A/B.
QUESTIONS: dict[str, list[tuple]] = {
    "phishing_recognition": [
        ("A message urges you to act 'within 1 hour' or your account will be closed. What is this?",
         ["An urgency tactic common in phishing", "A standard security reminder", "A bank policy", "A system error"], 0,
         "Manufactured urgency is a classic phishing pressure tactic.", 1),
        ("You hover a link and see a domain that is misspelled. What does this suggest?",
         ["A likely phishing link", "A fast website", "A new protocol", "A cached page"], 0,
         "Misspelled (typosquatted) domains are a strong phishing signal.", 1),
        ("An email from your bank asks you to re-enter your password via a link. What should you do?",
         ["Go to the bank site yourself, not the link", "Click the link quickly", "Reply with the password", "Ignore forever"], 0,
         "Banks never ask for passwords via links; navigate yourself.", 2),
        ("What is a 'lookalike' domain?",
         ["A domain that mimics a real one with small changes", "A fast domain", "A paid domain", "An expired domain"], 0,
         "Lookalike domains swap letters to imitate trusted brands.", 2),
        ("A message has perfect grammar and no errors. Is it therefore safe?",
         ["No — writing quality is not a safety signal", "Yes, always", "Only if short", "Only if from a bank"], 0,
         "Well-written scams are common; judge by behaviour, not polish.", 2),
        ("You receive an unexpected attachment from a colleague. What is the safest first step?",
         ["Verify with the colleague through another channel", "Open it immediately", "Forward to all", "Reply asking if it is a virus"], 0,
         "Confirm out-of-band before opening unexpected attachments.", 2),
        ("What indicates a link may be malicious even if the text looks fine?",
         ["The real href differs from the display text", "The text is blue", "The email is long", "The sender has a photo"], 0,
         "Display-text vs real-href mismatch is a key phishing tell.", 3),
        ("A QR code in an email leads to a login page you didn't expect. What do you do?",
         ["Don't scan it; go to the site yourself", "Scan it quickly", "Scan and enter credentials", "Share the QR"], 0,
         "Unexpected QR login pages are a phishing vector.", 2),
    ],
    "social_engineering_awareness": [
        ("Someone calls claiming to be IT and asks for your password. What do you do?",
         ["Refuse; real IT never asks for passwords", "Share it to help", "Share only part", "Give it then change it"], 0,
         "Legitimate support never asks for your password.", 1),
        ("A 'prize' message says you won but must pay a small fee. What is this?",
         ["An advance-fee scam", "A genuine prize", "A tax refund", "A loyalty reward"], 0,
         "Pay-to-claim-prize is a classic advance-fee scam.", 1),
        ("What is 'pretexting'?",
         ["Inventing a story to manipulate someone into acting", "A network test", "A password type", "A backup method"], 0,
         "Pretexting is a fabricated scenario used to manipulate.", 2),
        ("A stranger online builds quick friendship then asks for money. What is this?",
         ["A romance/confidence scam", "True love", "An investment tip", "A survey"], 0,
         "Fast intimacy followed by money requests is a confidence scam.", 2),
        ("Someone poses as your boss and urgently asks for a gift-card code. What do you do?",
         ["Verify with the boss in person/known channel", "Buy the cards", "Refuse and never report", "Argue online"], 0,
         "Boss-impersonation gift-card requests are a common scam; verify and report.", 2),
        ("What is the best defence against social engineering?",
         ["Pause and verify through trusted channels", "Act fast to be helpful", "Trust caller ID", "Share info to be polite"], 0,
         "Slowing down and verifying defeats most manipulation.", 1),
        ("An email creates secrecy: 'don't tell anyone'. Why is this a red flag?",
         ["Scammers use secrecy to stop you verifying", "It's a surprise party", "It's confidential work", "It's normal"], 0,
         "Secrecy prevents victims from getting a second opinion.", 2),
        ("A caller says your computer is infected and offers to fix it for pay. What is this?",
         ["A tech-support scam", "Real support", "A free service", "An update"], 0,
         "Unsolicited 'your computer is infected' calls are tech-support scams.", 3),
    ],
    "password_security": [
        ("Which password is strongest?",
         ["A long unique passphrase", "password123", "Your birthday", "123456"], 0,
         "Length and uniqueness beat complexity of short passwords.", 1),
        ("What is the main risk of reusing one password across sites?",
         ["One breach compromises all accounts", "It's faster", "It's safer", "No risk"], 0,
         "Credential stuffing spreads one leak into many account takeovers.", 1),
        ("What is a password manager used for?",
         ["Generating and storing unique passwords", "Sharing passwords", "Storing them in plain text", "Disabling MFA"], 0,
         "Managers create/store unique passwords per site.", 1),
        ("You should change a password after a service reports a breach. True or false?",
         ["True", "False", "Only if you use it daily", "Only for email"], 0,
         "Prompt rotation after a breach limits damage.", 1),
        ("Which is a better secret for an account?",
         ["A unique passphrase never used elsewhere", "A reused short password", "A pet's name", "A phone number"], 0,
         "Uniqueness is the single most important property.", 2),
        ("What does 'salting' a password hash protect against?",
         ["Precomputed rainbow-table attacks", "Brute force entirely", "Phishing", "Keylogging"], 0,
         "Salts make precomputed hash tables ineffective.", 3),
        ("A site allows a 4-digit PIN as your password. What does this suggest?",
         ["Weak password policy", "Strong security", "Fast login", "Modern design"], 0,
         "Very short secrets indicate weak password policy.", 2),
        ("What should you do if you must reuse a password temporarily?",
         ["Change it immediately after", "Keep it forever", "Share it", "Write it on a post-it near the PC"], 0,
         "Temporary reuse must be rotated quickly.", 2),
    ],
    "authentication_mfa": [
        ("What does MFA (multi-factor authentication) add?",
         ["A second proof beyond the password", "A longer password", "Faster login", "No security"], 0,
         "MFA requires a second factor, blocking most password-only attacks.", 1),
        ("Which MFA method is generally strongest?",
         ["An authenticator app or passkey", "SMS code", "Email code", "Security questions"], 0,
         "App-based/passkey factors resist SIM-swap and interception better than SMS.", 2),
        ("What is a passkey?",
         ["A phishing-resistant login using device-bound cryptography", "A paper code", "A password hint", "A backup email"], 0,
         "Passkeys use public-key crypto bound to the site and device.", 3),
        ("You get an MFA code you didn't request. What does it mean?",
         ["Someone may be trying to access your account", "Normal noise, ignore", "A billing issue", "A system test"], 0,
         "Unsolicited codes signal a credential-access attempt; change password and alert.", 2),
        ("What is SIM swapping?",
         ["Porting your phone number to intercept SMS codes", "Changing your SIM card colour", "A network upgrade", "A password reset"], 0,
         "SIM swap lets attackers receive your SMS codes.", 3),
        ("Should MFA be enabled for email accounts?",
         ["Yes, email resets other accounts", "No, email is safe", "Only for work", "Never"], 0,
         "Email is the root of account recovery; it needs MFA.", 1),
        ("What do recovery codes do?",
         ["Provide a backup way in if you lose MFA", "Share your account", "Disable MFA", "Track login location"], 0,
         "Recovery codes are a fallback when the second factor is lost.", 2),
        ("Which is true about security questions as MFA?",
         ["They are weak and often findable", "They are strongest", "They replace passwords", "They are phishing-proof"], 0,
         "Answers are often discoverable; they are poor MFA.", 2),
    ],
    "email_security": [
        ("What do SPF, DKIM and DMARC help with?",
         ["Verifying that email really came from its domain", "Making email faster", "Encrypting attachments", "Blocking all spam"], 0,
         "They are email authentication standards against spoofing.", 3),
        ("An email's Reply-To differs from the From address. What does this suggest?",
         ["Possible spoofing or a scam", "Normal routing", "Faster replies", "Better delivery"], 0,
         "Reply-To mismatches can redirect responses to attackers.", 2),
        ("What is email spoofing?",
         ["Forging the sender address", "Sending large emails", "Encrypting email", "Scheduling email"], 0,
         "Spoofing fakes the From address to appear trusted.", 2),
        ("You should be cautious with emails that demand credentials. True or false?",
         ["True", "False", "Only from unknown senders", "Only on mobile"], 0,
         "Credential requests in email are almost always phishing.", 1),
        ("What is the safest way to handle an email with a suspicious link?",
         ["Don't click; navigate to the site yourself", "Click in incognito", "Forward to friends", "Click and scan after"], 0,
         "Independent navigation avoids the trap entirely.", 2),
        ("What does a green padlock in a browser mean for email links?",
         ["Little — it only means the connection is encrypted", "The site is safe", "The sender is verified", "No malware"], 0,
         "TLS encryption says nothing about legitimacy.", 3),
        ("An email asks you to 'verify your account' by clicking. What is this usually?",
         ["A phishing attempt", "A standard process", "A security upgrade", "A billing step"], 0,
         "'Verify your account' links are a top phishing pretext.", 1),
        ("What should you check in email headers to spot spoofing?",
         ["Authentication-Results (SPF/DKIM/DMARC)", "The emoji count", "The font", "The subject length"], 0,
         "Header auth results reveal whether domain checks passed.", 3),
    ],
    "mobile_security": [
        ("What should you do before your phone OS falls behind on updates?",
         ["Update promptly", "Delay forever", "Only update camera", "Never update"], 0,
         "OS updates patch exploitable vulnerabilities.", 1),
        ("What is a red flag for a mobile app?",
         ["Requesting excessive permissions", "Having a name", "Being free", "Having a store listing"], 0,
         "Over-broad permissions indicate risk.", 1),
        ("Where should mobile apps be installed from?",
         ["Official app stores", "Random links", "Email attachments", "Unknown sites"], 0,
         "Official stores review apps; sideloading is risky.", 1),
        ("What protects your phone if lost?",
         ["Screen lock + remote wipe", "A bright wallpaper", "Many apps", "Long battery"], 0,
         "Lock and remote wipe limit data exposure.", 1),
        ("Is it safe to do banking on public Wi-Fi without protection?",
         ["No — use a trusted network or VPN", "Yes, always", "Only for small amounts", "Only in the morning"], 0,
         "Public Wi-Fi can be intercepted; protect the connection.", 2),
        ("What is 'sideloading'?",
         ["Installing apps outside the official store", "A backup method", "A screen lock", "A payment type"], 0,
         "Sideloading bypasses store review and is risky.", 2),
        ("Should app permissions be reviewed?",
         ["Yes, remove unnecessary ones", "No, grant all", "Only for games", "Never"], 0,
         "Least-privilege permissions reduce risk.", 1),
        ("What should you do about apps you no longer use?",
         ["Uninstall them", "Keep for safety", "Share them", "Ignore forever"], 0,
         "Unused apps are unnecessary attack surface.", 1),
    ],
    "browser_web_safety": [
        ("What does HTTPS indicate?",
         ["The connection is encrypted", "The site is trustworthy", "No scams", "No malware"], 0,
         "HTTPS encrypts transport but does not certify legitimacy.", 2),
        ("What is a safe habit when downloading files?",
         ["Only from trusted sources, scan first", "Download from anywhere", "Disable antivirus", "Auto-open"], 0,
         "Source trust and scanning reduce malware risk.", 1),
        ("What is a browser extension risk?",
         ["Extensions can read page data and abuse permissions", "They are always safe", "They slow nothing", "They encrypt everything"], 0,
         "Over-privileged extensions can exfiltrate data.", 2),
        ("Should your browser and extensions be kept updated?",
         ["Yes, to patch vulnerabilities", "No", "Only the browser", "Never"], 0,
         "Updates close exploitable holes.", 1),
        ("What is the risk of saving passwords in the browser on a shared PC?",
         ["Others may access them", "No risk", "Faster login only", "Better security"], 0,
         "Shared PCs expose saved credentials.", 2),
        ("What is 'clickjacking'?",
         ["Tricking users into clicking hidden elements", "A fast click", "A type of malware", "A browser theme"], 0,
         "Clickjacking overlays invisible UI to hijack clicks.", 3),
        ("Is it safe to disable all browser security warnings?",
         ["No, warnings protect you", "Yes, always", "Only at home", "Only on mobile"], 0,
         "Security warnings block dangerous navigation.", 1),
        ("What should you do with pop-ups asking you to 'update your browser'?",
         ["Close them; update via settings/menu", "Click immediately", "Enter details", "Call a number in it"], 0,
         "Fake update pop-ups are malware/phishing vectors.", 2),
    ],
    "privacy_social_media": [
        ("What is your 'digital footprint'?",
         ["The data trail you leave online", "A type of malware", "A password", "A network"], 0,
         "It is all traceable online activity.", 1),
        ("Should public posts be assumed permanent?",
         ["Yes, they can be screenshotted and reused", "No, always deleted", "Only on some sites", "Never"], 0,
         "Public content can outlive and be reshaped.", 1),
        ("What do privacy settings let you control?",
         ["Who sees your data and how long it's kept", "Your internet speed", "Your device model", "Your IP only"], 0,
         "They govern visibility and retention.", 1),
        ("Why limit information in your bio/profile?",
         ["It reduces what attackers can reuse", "It looks cooler", "It's required", "It boosts reach"], 0,
         "Less public detail means less material for impersonation.", 2),
        ("What is an impersonation account?",
         ["A fake account copying a real person", "A paid ad", "A group", "An official page"], 0,
         "Impersonation mimics real people to deceive contacts.", 2),
        ("Should you accept friend/follow requests from strangers carefully?",
         ["Yes, verify who they are", "Accept all instantly", "Never use social media", "Share passwords"], 0,
         "Unknown accounts may be impersonation or scams.", 1),
        ("What is the risk of location-tagging posts?",
         ["It reveals where you are/aren't", "No risk", "Better photos", "Faster posting"], 0,
         "Location data can enable physical stalking or theft.", 2),
        ("How do you handle a suspicious message from a 'friend'?",
         ["Verify through another channel", "Send money", "Click links", "Share codes"], 0,
         "Out-of-band verification catches compromised accounts.", 1),
    ],
    "financial_fraud_awareness": [
        ("A message says your bank account is suspended and to tap a link. What do you do?",
         ["Open the bank's official app/site yourself", "Tap the link", "Reply with details", "Call the number in it"], 0,
         "Never use links/numbers from the message.", 1),
        ("What will a real bank NEVER ask you to do?",
         ["Move money to a 'safe account' or share an OTP", "Log in securely", "Enable MFA", "Check a statement"], 0,
         "Banks never request safe-account transfers or OTPs.", 1),
        ("What is 'phishing' in a financial context?",
         ["Fake messages tricking you into revealing banking details", "A payment method", "A loan type", "Insurance"], 0,
         "Financial phishing steals credentials or directs payments.", 1),
        ("An offer sounds too good to be true (guaranteed huge returns). What is it likely to be?",
         ["An investment scam", "A great deal", "Risk-free", "Regulated"], 0,
         "Guaranteed high returns are a hallmark of investment fraud.", 2),
        ("What should you do if you suspect you were scammed?",
         ["Report to your bank and the authorities quickly", "Hide it", "Pay more", "Delete everything"], 0,
         "Fast reporting can freeze funds and aid investigation.", 2),
        ("Is it safe to share card details over the phone with an unsolicited caller?",
         ["No", "Yes", "Only for refunds", "Only small amounts"], 0,
         "Unsolicited card-detail requests are scams.", 1),
        ("What indicates a fake invoice?",
         ["Unexpected sender, urgent payment, changed bank details", "It has a number", "It's an PDF", "It's signed"], 0,
         "Invoice fraud uses urgency and altered payment details.", 3),
        ("What protects your payments online?",
         ["Trusted sites, strong passwords, MFA, monitoring", "Saving card in every site", "Ignoring statements", "Sharing PINs"], 0,
         "Layered protections plus monitoring limit fraud.", 2),
    ],
    "cloud_account_security": [
        ("What protects a cloud account most?",
         ["A strong unique password + MFA", "A short password", "Reuse", "No MFA"], 0,
         "Cloud accounts are high-value; lock them with MFA.", 1),
        ("Should you share cloud folders publicly by default?",
         ["No, share the minimum needed", "Yes, always", "With everyone", "Never share anything"], 0,
         "Public sharing over-exposes data.", 2),
        ("What is the risk of unused cloud accounts?",
         ["They may be unmonitored and exploitable", "No risk", "Faster sync", "Better storage"], 0,
         "Forgotten accounts are soft targets.", 2),
        ("Should cloud recovery emails/phones be kept current?",
         ["Yes, for account recovery", "No", "Only for work", "Never"], 0,
         "Stale recovery contacts can lock you out or be hijacked.", 2),
        ("What is 'shadow IT' in a cloud context?",
         ["Staff using unsanctioned cloud services", "A security feature", "A backup", "Encryption"], 0,
         "Unsanctioned services bypass org controls.", 3),
        ("Should app passwords / integration access be reviewed?",
         ["Yes, remove unused ones", "No", "Grant all", "Never"], 0,
         "Unused integrations are attack surface.", 2),
        ("What indicates a cloud account compromise?",
         ["Unexpected login alerts and changed settings", "Fast login", "New features", "Better sync"], 0,
         "Alerts and setting changes signal takeover.", 2),
        ("Is MFA available for cloud accounts?",
         ["Yes, and it should be enabled", "No", "Only paid", "Never"], 0,
         "Major cloud providers support MFA.", 1),
    ],
    "ai_deepfake_threat_awareness": [
        ("What is a deepfake?",
         ["Synthetic media making someone appear to do something they didn't", "A fast network", "A password", "A backup"], 0,
         "Deepfakes are AI-generated realistic fake media.", 2),
        ("What is the best response to an urgent, surprising video?",
         ["Verify through an official channel before acting", "Share immediately", "Assume real", "Reply with money"], 0,
         "Urgency/surprise are manipulation; verify first.", 2),
        ("Why is voice cloning a risk?",
         ["Scammers can impersonate a trusted voice", "Clearer calls", "Entertainment only", "Undetectable forever"], 0,
         "Cloned voices can trick people into trusting scams.", 3),
        ("What is a stronger signal than good writing in a message?",
         ["Unexpected requests for money or codes", "Fewer typos", "Formal tone", "Short length"], 0,
         "Behaviour matters more than polish (AI writes well).", 2),
        ("How do you verify a call that might be AI-cloned?",
         ["Call back on a number you already have / ask a shared-secret question", "Trust caller ID", "Share codes", "Act fast"], 0,
         "Independent callback or a private question defeats cloning.", 3),
        ("Should you assume any media can be fabricated?",
         ["Treat high-impact media as possibly synthetic and verify", "Assume all real", "Assume all fake", "Ignore media"], 0,
         "Verification, not blanket trust, is the safe stance.", 3),
        ("What do AI scams leverage?",
         ["Convincing personalised content at scale", "Slow writing", "Only experts", "No technology"], 0,
         "AI scales persuasive, personalised scams.", 2),
        ("What should organisations do about deepfake risk?",
         ["Train staff and use verification callbacks for sensitive requests", "Ignore it", "Ban all video", "Trust all calls"], 0,
         "Training + callback procedures mitigate deepfake fraud.", 3),
    ],
    "incident_response_preparedness": [
        ("What is the first step if you click a phishing link?",
         ["Assess what happened and contain (disconnect, change passwords)", "Panic", "Hide it", "Pay a fee"], 0,
         "Rapid assessment and containment limit damage.", 2),
        ("If you entered credentials on a fake site, what should you do?",
         ["Change the password immediately and enable MFA", "Wait", "Share it", "Ignore"], 0,
         "Prompt rotation + MFA blocks reuse.", 1),
        ("Who should you report a suspected incident to?",
         ["Your organisation's security contact and/or the relevant authority", "No one", "Social media only", "The scammer"], 0,
         "Reporting enables containment and warns others.", 1),
        ("What is 'containment' in incident response?",
         ["Stopping the incident from spreading", "Starting it", "Hiding evidence", "Deleting logs"], 0,
         "Containment limits blast radius.", 2),
        ("Should you keep a record of an incident?",
         ["Yes — what happened, when, actions taken", "No", "Only amounts", "Only screenshots of nothing"], 0,
         "A timeline aids resolution and learning.", 2),
        ("What should you NOT do during an incident?",
         ["Pay ransom or run unknown 'fix-it' tools", "Document", "Report", "Change passwords"], 0,
         "Paying/unknown tools can worsen the situation.", 2),
        ("Why is preparedness (playbooks, backups) valuable?",
         ["It reduces response time and damage", "It's optional", "It only matters for experts", "It never helps"], 0,
         "Preparation shortens and softens incidents.", 1),
        ("After an account takeover, what else should you check?",
         ["Other accounts using the same password and active sessions", "Nothing", "Only email", "Only the wallpaper"], 0,
         "Credential reuse spreads takeovers; revoke sessions.", 2),
    ],
    "backup_recovery": [
        ("What is the purpose of a backup?",
         ["To restore data after loss or ransomware", "To slow systems", "To share files", "To encrypt only"], 0,
         "Backups enable recovery from loss/ransomware.", 1),
        ("What is the 3-2-1 backup rule?",
         ["3 copies, 2 media types, 1 offsite", "3 passwords", "2 backups yearly", "1 copy is enough"], 0,
         "3-2-1 balances redundancy and offsite protection.", 3),
        ("Should backups be tested?",
         ["Yes, restoration must be verified", "No", "Only once", "Never"], 0,
         "Untested backups may fail when needed.", 2),
        ("What protects backups from ransomware?",
         ["Offline/offsite immutable copies", "Keeping them on the same PC", "Deleting old ones", "Sharing them"], 0,
         "Immutable/offline copies survive encryption attacks.", 3),
        ("What does 'RPO' (recovery point objective) describe?",
         ["How much data loss is acceptable", "Backup speed", "Disk size", "Password length"], 0,
         "RPO sets the acceptable data-loss window.", 3),
        ("Should critical documents be backed up?",
         ["Yes", "No", "Only photos", "Never"], 0,
         "Critical data needs recoverable copies.", 1),
        ("What is a benefit of cloud backups?",
         ["Offsite redundancy and accessibility", "No cost ever", "No setup", "No risk"], 0,
         "Cloud gives offsite copies but still needs MFA.", 2),
        ("After restoring from backup, what should you check?",
         ["Data integrity and that systems are clean", "Nothing", "Only the date", "Only size"], 0,
         "Verify restoration worked and nothing malicious returned.", 2),
    ],
}


# Extra questions appended to push the bank past the 120 minimum (Part 5.2).
# Each dimension gets 2 more; forms continue alternating A/B.
EXTRA_QUESTIONS: dict[str, list[tuple]] = {
    "phishing_recognition": [
        ("An email addresses you generically ('Dear Customer') from a bank you use. Is this alarming?",
         ["Somewhat — real banks usually use your name, but verify independently",
          "No, always normal", "Yes and click the link to prove it", "Only if it's urgent"], 0,
         "Generic greetings are a soft signal; verify independently either way.", 2),
        ("A link's display text says 'bank.com' but the status bar shows a different domain. What do you do?",
         ["Treat it as suspicious and don't click", "Click it, the text is what matters",
          "Click in a new tab", "Forward it"], 0,
         "Display-vs-real mismatch means the text is lying.", 3),
    ],
    "social_engineering_awareness": [
        ("Someone online asks for a 'quick favour' then escalates to money. What pattern is this?",
         ["A gradual commitment/manipulation escalation", "A normal friendship", "A survey", "A job offer"], 0,
         "Scammers escalate small asks into large ones.", 2),
        ("A caller knows your name and address but asks for a code. Should that reassure you?",
         ["No — leaked data doesn't make a call legitimate", "Yes, they must be real",
          "Only for banks", "Share the code"], 0,
         "Attackers often have personal data; legitimacy isn't proven by it.", 3),
    ],
    "password_security": [
        ("Which is a stronger approach for many accounts?",
         ["A password manager with unique passphrases", "One clever password everywhere",
          "Dates + names", "Short random strings only"], 0,
         "Managers enable uniqueness without memorising everything.", 2),
        ("A site shows your password in a breach list. What does this mean?",
         ["It may be exposed elsewhere; change it now", "Nothing", "It's safe", "Only affects that site"], 0,
         "Breached passwords enable credential stuffing elsewhere.", 2),
    ],
    "authentication_mfa": [
        ("Which factor category is 'something you are'?",
         ["Biometrics (fingerprint/face)", "A password", "A SMS code", "A recovery email"], 0,
         "Biometrics are an inherence factor.", 2),
        ("If your authenticator app is lost, what restores access?",
         ["Saved recovery codes or backup methods", "Nothing", "The SMS always", "Customer service PIN"], 0,
         "Recovery codes are the fallback for lost factors.", 2),
    ],
    "email_security": [
        ("What does DMARC add beyond SPF and DKIM?",
         ["A policy for handling failures and reporting", "Encryption", "Faster delivery", "Bigger attachments"], 0,
         "DMARC sets handling policy and gives senders reports.", 3),
        ("An email passes SPF but the sender looks wrong. What does this suggest?",
         ["The domain may be spoofed via a compromised/legit sender; stay cautious",
          "It's definitely safe", "Nothing", "Only a spam issue"], 0,
         "Passing SPF alone doesn't confirm trustworthiness.", 3),
    ],
    "mobile_security": [
        ("What is the risk of 'jailbroken'/'rooted' phones?",
         ["Removed sandboxing makes them easier to compromise", "Faster", "Safer", "Better battery"], 0,
         "Removing OS protections weakens security.", 2),
        ("Should mobile OS updates be deferred?",
         ["No, install them promptly", "Yes, always", "Only yearly", "Never"], 0,
         "Timely updates close known vulnerabilities.", 1),
    ],
    "browser_web_safety": [
        ("What does a 'Not secure' warning in the address bar usually mean?",
         ["The connection isn't HTTPS/encrypted", "The site is criminal", "Your PC is infected", "Nothing"], 0,
         "It flags missing encryption, not necessarily malice.", 2),
        ("Are Incognito/private windows anonymous?",
         ["No, they only avoid local history", "Yes, fully", "Only on Wi-Fi", "Only for logs-in"], 0,
         "Private mode doesn't hide activity from sites/ISP.", 2),
    ],
    "privacy_social_media": [
        ("What can metadata in a photo reveal?",
         ["Location and time it was taken", "Your password", "Your credit score", "Nothing"], 0,
         "EXIF/metadata can leak location and timestamps.", 2),
        ("Should you review third-party apps connected to social accounts?",
         ["Yes, revoke unused ones", "No", "Only paid ones", "Never"], 0,
         "Connected apps can retain access and data.", 2),
    ],
    "financial_fraud_awareness": [
        ("An urgent request to 'confirm' bank details by reply. What is this?",
         ["Likely phishing; never reply with details", "Standard verification", "A refund", "Safe"], 0,
         "Replying with details hands them to attackers.", 1),
        ("What should you do with unexpected 'refund' money and a request to send it back?",
         ["Verify with the institution before acting", "Send it back immediately", "Spend it", "Ignore forever"], 0,
         "Some refunds are fraudulent; confirm first.", 3),
    ],
    "cloud_account_security": [
        ("What is the risk of OAuth apps with broad cloud access?",
         ["They can read/manage data beyond what you noticed", "No risk", "Faster sync", "Better backup"], 0,
         "Broad scopes over-expose cloud data.", 3),
        ("Should cloud sharing links expire?",
         ["Yes, set expiry and minimal access", "No, keep open forever", "Only for work", "Never"], 0,
         "Expiring links limit exposure.", 2),
    ],
    "ai_deepfake_threat_awareness": [
        ("What is a common tell of low-quality synthetic media?",
         ["Unnatural blinking, lip-sync drift or audio artefacts", "High resolution", "Short length", "Colour"], 0,
         "Generation artefacts are often visible on close inspection.", 2),
        ("Should you verify financial requests even if they pass a video call?",
         ["Yes, use an independent callback for sensitive actions", "No, video proves it", "Only small amounts", "Never"], 0,
         "Deepfakes can fake video; independent verification is key.", 3),
    ],
    "incident_response_preparedness": [
        ("What is the value of an incident timeline?",
         ["It clarifies what happened and speeds response", "No value", "Only for law", "It hides issues"], 0,
         "A timeline aids analysis and communication.", 2),
        ("After clearing malware, what should you do next?",
         ["Rotate credentials and monitor for recurrence", "Stop all security", "Ignore", "Reinstall nothing"], 0,
         "Rotation + monitoring confirm the incident is closed.", 2),
    ],
    "backup_recovery": [
        ("What does 'RTO' (recovery time objective) describe?",
         ["How quickly systems must be restored", "Data loss allowed", "Backup size", "Password age"], 0,
         "RTO sets the acceptable restoration time.", 3),
        ("Should backup encryption be enabled?",
         ["Yes, to protect data at rest", "No", "Only offsite", "Never"], 0,
         "Encryption protects backup confidentiality.", 2),
    ],
}


# Reviewed mini practical scenario items used by the baseline ("scenario_items"
# rule) and available to other definitions. Original fictional wording only.
SCENARIO_QUESTIONS: list[tuple[str, list[str], int, str, int, str]] = [
    (
        "You get an SMS: 'Your parcel is held. Pay a small customs fee here: bit.ly/xy7'. "
        "What is the safest action?",
        [
            "Do not use the link; check the delivery status in the courier's official app",
            "Pay quickly so the parcel is released",
            "Reply asking the courier to confirm the fee",
            "Forward the link to a friend to test it",
        ],
        0,
        "Unexpected fees with shortened links are a classic delivery-scam lure; verify via the official app.",
        1,
        "phishing_recognition",
    ),
    (
        "A new online contact is friendly for two days, then asks you to send money to unlock an "
        "inheritance they claim to have. What is this most likely to be?",
        [
            "A romance/advance-fee confidence scam",
            "A genuine emergency",
            "A normal banking check",
            "A harmless role-play",
        ],
        0,
        "Fast trust building followed by a money request is a confidence/advance-fee scam.",
        2,
        "social_engineering_awareness",
    ),
    (
        "You receive an invoice from a known supplier with new bank details and a note saying "
        "'our account changed — pay today'. What should you do?",
        [
            "Call the supplier on a number you already trust to verify the change",
            "Approve the payment because the invoice looks right",
            "Reply by email asking for confirmation and pay if they reply",
            "Pay half now and half later",
        ],
        0,
        "Supplier bank-detail changes are a common invoice-fraud pattern; verify out-of-band.",
        2,
        "financial_fraud_awareness",
    ),
    (
        "A password reset email arrives for an account you use. You are not sure whether you "
        "requested it. What is the safest response?",
        [
            "Go to the service directly and check your account; change the password if worried",
            "Click the reset link and set a new password",
            "Reply to the email with your old password",
            "Ignore it forever",
        ],
        0,
        "Never use an unexpected reset link; navigate to the service yourself.",
        1,
        "password_security",
    ),
    (
        "A browser extension asks for permission to 'read and change all your data on all "
        "websites'. What should you do before installing it?",
        [
            "Check whether the permission is needed; prefer a narrower, trusted extension",
            "Always accept permissions to make it work",
            "Install it from any file-sharing site",
            "Disable your browser updates",
        ],
        0,
        "Broad permissions can expose every site you visit; minimise extension access.",
        2,
        "browser_web_safety",
    ),
]


async def seed_assessments() -> None:
    async with async_session_factory() as session:
        existing_stems = set(
            (await session.execute(select(QuestionBank.stem))).scalars().all()
        )
        had_questions = bool(existing_stems)
        total_added = 0

        # Merge base + extra questions per dimension.
        all_questions: dict[str, list] = {d: list(QUESTIONS[d]) for d in DIMENSIONS}
        for dim, extra in EXTRA_QUESTIONS.items():
            all_questions[dim].extend(extra)

        if not had_questions:
            for dimension in DIMENSIONS:
                questions = all_questions[dimension]
                for idx, (stem, options, correct, explanation, difficulty) in enumerate(questions):
                    # Alternate forms A/B across questions for study-mode parallel forms.
                    form = QuestionForm.A if idx % 2 == 0 else QuestionForm.B
                    session.add(
                        QuestionBank(
                            id=uuid.uuid4(),
                            stem=stem,
                            type=QuestionType.SINGLE,
                            options_json=options,
                            correct_json={"index": correct},
                            explanation=explanation,
                            twin_dimension=dimension,
                            difficulty=difficulty,
                            form=form,
                            status=QuestionStatus.REVIEWED,
                            source=QuestionSource.AUTHORED,
                            version=1,
                            times_used=0,
                            times_correct=0,
                            active=True,
                        )
                    )
                    total_added += 1

        # Always ensure the practical scenario-choice items exist (single form).
        for stem, options, correct, explanation, difficulty, dimension in SCENARIO_QUESTIONS:
            if stem in existing_stems:
                continue
            session.add(
                QuestionBank(
                    id=uuid.uuid4(),
                    stem=stem,
                    type=QuestionType.SCENARIO_CHOICE,
                    options_json=options,
                    correct_json={"index": correct},
                    explanation=explanation,
                    twin_dimension=dimension,
                    difficulty=difficulty,
                    form=QuestionForm.NONE,
                    status=QuestionStatus.REVIEWED,
                    source=QuestionSource.AUTHORED,
                    version=1,
                    times_used=0,
                    times_correct=0,
                    active=True,
                )
            )
            total_added += 1

        # Baseline assessment definition (2 per dimension + 3 scenario items = 29).
        baseline_rules = {"per_dimension": 2, "scenario_items": 3}
        baseline = (
            await session.execute(
                select(AssessmentDefinition).where(
                    AssessmentDefinition.slug == "baseline-starting-snapshot"
                )
            )
        ).scalar_one_or_none()
        if baseline is None:
            session.add(
                AssessmentDefinition(
                    id=uuid.uuid4(),
                    name="CyberShield Starting Snapshot",
                    slug="baseline-starting-snapshot",
                    type=AssessmentType.BASELINE,
                    description=(
                        "A short questionnaire that gives a starting snapshot of your "
                        "cyber-awareness. It is not a comprehensive evaluation of your "
                        "capabilities; confidence is Low until more evidence exists."
                    ),
                    question_selection_rules_json=baseline_rules,
                    time_limit_minutes=10,
                    pass_mark=0,  # baseline is a starting snapshot, not pass/fail
                    twin_dimensions_json=DIMENSIONS,
                    status=QuestionStatus.REVIEWED,
                    active=True,
                )
            )
        else:
            # Patch a previously seeded baseline so rules stay in sync.
            baseline.question_selection_rules_json = baseline_rules
            baseline.pass_mark = 0
            baseline.twin_dimensions_json = DIMENSIONS
            baseline.time_limit_minutes = 10
            baseline.status = QuestionStatus.REVIEWED
            baseline.active = True

        # Topic exams (spec 5.2): one per learning category, 4 questions each.
        # Category -> the twin dimensions that category targets (mirrors the
        # Learning Center category -> dimension mapping).
        TOPIC_EXAMS = [
            (
                "topic-fundamentals",
                "Cyber Security Fundamentals",
                ["phishing_recognition", "social_engineering_awareness",
                 "email_security", "browser_web_safety"],
            ),
            (
                "topic-phishing",
                "Phishing and Social Engineering",
                ["phishing_recognition", "social_engineering_awareness",
                 "financial_fraud_awareness", "ai_deepfake_threat_awareness"],
            ),
            (
                "topic-accounts",
                "Password and Account Security",
                ["password_security", "authentication_mfa", "cloud_account_security"],
            ),
            (
                "topic-browser",
                "Internet and Browser Safety",
                ["browser_web_safety", "email_security", "mobile_security"],
            ),
            (
                "topic-mobile",
                "Mobile Security",
                ["mobile_security", "authentication_mfa", "privacy_social_media"],
            ),
            (
                "topic-fraud",
                "Financial and Online Fraud",
                ["financial_fraud_awareness", "phishing_recognition",
                 "social_engineering_awareness"],
            ),
            (
                "topic-privacy",
                "Privacy and Digital Identity",
                ["privacy_social_media", "cloud_account_security", "browser_web_safety"],
            ),
            (
                "topic-advanced",
                "Advanced and Emerging Threats",
                ["ai_deepfake_threat_awareness", "phishing_recognition",
                 "social_engineering_awareness"],
            ),
            (
                "topic-incident",
                "Incident Response and Recovery",
                ["incident_response_preparedness", "backup_recovery",
                 "cloud_account_security"],
            ),
        ]
        existing_defs = {
            slug: d
            for slug, d in (
                await session.execute(
                    select(AssessmentDefinition.slug, AssessmentDefinition)
                )
            ).all()
        }
        for slug, name, dims in TOPIC_EXAMS:
            rules = {"dimensions": dims, "per_dimension": 4}
            description = (
                f"A short topic exam covering {name.lower()}. It measures your "
                "knowledge in this area; a score is not a technical security rating."
            )
            if slug not in existing_defs:
                session.add(
                    AssessmentDefinition(
                        id=uuid.uuid4(),
                        name=name,
                        slug=slug,
                        type=AssessmentType.TOPIC,
                        description=description,
                        question_selection_rules_json=rules,
                        time_limit_minutes=8,
                        pass_mark=70,
                        twin_dimensions_json=dims,
                        status=QuestionStatus.REVIEWED,
                        active=True,
                    )
                )
            else:
                row = existing_defs[slug]
                row.question_selection_rules_json = rules
                row.pass_mark = 70
                row.twin_dimensions_json = dims
                row.status = QuestionStatus.REVIEWED
                row.active = True

        await session.commit()
        count = (
            await session.execute(select(func.count(QuestionBank.id)))
        ).scalar_one()
        scenario_count = (
            await session.execute(
                select(func.count(QuestionBank.id)).where(
                    QuestionBank.type == QuestionType.SCENARIO_CHOICE
                )
            )
        ).scalar_one()
        verb = "seeded" if not had_questions else "patched"
        print(
            f"Question bank {verb}: {count} questions ({scenario_count} scenario items), "
            f"+{total_added} new rows."
        )
        print("Baseline + topic assessment definitions ensured.")

def main() -> None:
    asyncio.run(seed_assessments())


if __name__ == "__main__":
    main()
