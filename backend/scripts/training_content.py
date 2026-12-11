"""Curated cybersecurity-awareness quiz content per ModuleTopic.

Each topic carries a short lesson blurb (markdown) and a set of multiple-choice
questions with a single correct option index, four options, and an explanation.
Used by the seed script and the RAG ingest so training material is meaningful
rather than placeholder copy.

Question schema matches TrainingQuestion:
  prompt: str
  options: list[str]  (length 4)
  correct_index: int  (0-3)
  explanation: str
"""

from __future__ import annotations

from app.models.training import ModuleTopic

# topic -> (lesson_md, [questions])
# Each question: {"prompt", "options": [4], "correct": idx, "explanation"}
TRAINING_CONTENT: dict[ModuleTopic, dict] = {
    ModuleTopic.PHISHING_LINK_RECOGNITION: {
        "lesson_md": (
            "# Phishing Link Recognition\n\n"
            "Hover over links to reveal the true destination before clicking. "
            "Look for misspelled domains, unexpected subdomains, and mismatched "
            "display text. Never trust a link just because it appears in a "
            "familiar-looking email.\n"
        ),
        "questions": [
            {
                "prompt": "What is the safest first step when you receive an email containing a link?",
                "options": [
                    "Click the link immediately to see where it goes",
                    "Hover over the link to preview the real URL before clicking",
                    "Forward the email to a colleague to ask",
                    "Reply to the sender asking if the link is safe",
                ],
                "correct": 1,
                "explanation": "Hovering (or long-pressing on mobile) reveals the actual destination URL, letting you spot mismatches before you click.",
            },
            {
                "prompt": "Which of these URLs is MOST likely a phishing link?",
                "options": [
                    "https://accounts.google.com/signin",
                    "https://google.com.secure-login.verify-account.top/auth",
                    "https://mail.google.com",
                    "https://drive.google.com",
                ],
                "correct": 1,
                "explanation": "The real domain is the part right before the first single slash — here that is 'verify-account.top', not 'google.com'. The rest is decoy text.",
            },
            {
                "prompt": "A link's display text says 'www.bank.com' but hovering shows 'http://bank-login.xyz'. What should you do?",
                "options": [
                    "Click it — the display text proves it is safe",
                    "Click it once to confirm, then report",
                    "Do not click — the real destination does not match the display text",
                    "Copy the display text and paste it into a new tab",
                ],
                "correct": 2,
                "explanation": "A mismatch between display text and the real URL is a classic phishing sign. The trusted domain is never the one in the hover preview.",
            },
            {
                "prompt": "Why should you avoid clicking links in unsolicited emails even if they look legitimate?",
                "options": [
                    "Because links always load slowly",
                    "Because attackers can spoof trusted senders and harvest credentials at fake login pages",
                    "Because emails use too much bandwidth",
                    "Because links are never used in legitimate email",
                ],
                "correct": 1,
                "explanation": "Senders and 'From' addresses are easy to forge. A convincing email with a real-looking link can lead to a credential-harvesting page.",
            },
            {
                "prompt": "What is the best way to reach a service that emailed you a link?",
                "options": [
                    "Click the emailed link to be sure it is the right place",
                    "Navigate to the service yourself by typing its known address or using a bookmark",
                    "Ask the sender to resend the link",
                    "Click the link but disable your antivirus first",
                ],
                "correct": 1,
                "explanation": "Going to the service directly (typed URL or bookmark) bypasses any tampered link entirely.",
            },
        ],
    },
    ModuleTopic.CREDENTIAL_HYGIENE: {
        "lesson_md": (
            "# Credential Hygiene\n\n"
            "Never enter credentials on a page you did not navigate to yourself. "
            "Treat any request for your password — even from a seemingly trusted "
            "source — as a red flag until verified through a known channel.\n"
        ),
        "questions": [
            {
                "prompt": "You get a popup asking you to 're-enter your password to continue'. What is the safest action?",
                "options": [
                    "Enter your password — popups are always legitimate",
                    "Close the popup and access the service directly through your bookmark",
                    "Enter your password but only the first half",
                    "Email your password to support to verify",
                ],
                "correct": 1,
                "explanation": "Legitimate services rarely demand mid-session password re-entry via popups. Going directly to the service avoids the trap.",
            },
            {
                "prompt": "Which information should you NEVER enter into a web form reached from an email link?",
                "options": [
                    "Your public email address",
                    "Your password",
                    "Your city",
                    "Your favourite colour",
                ],
                "correct": 1,
                "explanation": "Passwords grant account access. Never type them into a page you reached via an unverified link.",
            },
            {
                "prompt": "A colleague emails asking you to 'verify your password' via a form. What do you do?",
                "options": [
                    "Fill in the form quickly so they are not blocked",
                    "Verify with the colleague through a separate channel (call or in person) before doing anything",
                    "Forward the form to your manager",
                    "Reply with your password",
                ],
                "correct": 1,
                "explanation": "Their account may be compromised. Confirm through a channel you trust before acting on any credential request.",
            },
            {
                "prompt": "What indicates a login page may be fraudulent?",
                "options": [
                    "It uses HTTPS",
                    "It asks for your password on a domain unrelated to the service",
                    "It has a lock icon",
                    "It loads quickly",
                ],
                "correct": 1,
                "explanation": "HTTPS only encrypts the connection — it does not prove the site is genuine. A login form on an unrelated domain is a major red flag.",
            },
            {
                "prompt": "After suspecting you typed your password into a phishing page, what is the first thing to do?",
                "options": [
                    "Wait to see if anything happens",
                    "Change that password immediately from a trusted device and report it",
                    "Delete the email",
                    "Reuse the same password on another site",
                ],
                "correct": 1,
                "explanation": "Rotate the credential straight away and report the incident so the account can be secured and the threat tracked.",
            },
        ],
    },
    ModuleTopic.ATTACHMENT_SAFETY: {
        "lesson_md": (
            "# Attachment Safety\n\n"
            "Only open attachments you were expecting from a trusted sender. "
            "Be especially cautious with macros, unexpected invoices, and "
            "archive files. When in doubt, verify before opening.\n"
        ),
        "questions": [
            {
                "prompt": "You receive an unexpected attachment titled 'Invoicemacrosenabled.xlsx'. What should you do?",
                "options": [
                    "Open it and enable macros to see the invoice",
                    "Do not open it — verify with the sender through a known channel first",
                    "Forward it to everyone in the company",
                    "Rename it and open it anyway",
                ],
                "correct": 1,
                "explanation": "Unexpected documents that invite you to enable macros are a common malware delivery tactic. Verify first.",
            },
            {
                "prompt": "Which attachment type is HIGHEST risk from an unknown sender?",
                "options": [
                    "A PDF you were expecting",
                    "An executable (.exe) you did not request",
                    "An image you were expecting",
                    "A calendar invite",
                ],
                "correct": 1,
                "explanation": "Unrequested executables run code when opened. Never run software you did not expect.",
            },
            {
                "prompt": "A bank emails a 'secure' ZIP file containing your statement. What is the safest approach?",
                "options": [
                    "Extract and open everything — banks send ZIPs",
                    "Log into the bank's site directly to check for the statement instead of opening the ZIP",
                    "Email the ZIP to a colleague to test",
                    "Disable antivirus and open it",
                ],
                "correct": 1,
                "explanation": "Going to the source directly confirms whether the document is real without risking malware from the attachment.",
            },
            {
                "prompt": "What should you do if your antivirus blocks an attachment you expected?",
                "options": [
                    "Override the block and open it anyway",
                    "Leave it quarantined and contact IT/security before opening",
                    "Delete it without telling anyone",
                    "Send it to a friend to check",
                ],
                "correct": 1,
                "explanation": "A block is a signal. Let security review it rather than bypassing the protection.",
            },
            {
                "prompt": "Why are '.zip' or '.rar' attachments from unknown senders risky?",
                "options": [
                    "They are always too large",
                    "They can hide executable content and bypass email scanning",
                    "They cannot be opened on mobile",
                    "They cost money to extract",
                ],
                "correct": 1,
                "explanation": "Archives can conceal malware and sometimes slip past filters that scan individual file types.",
            },
        ],
    },
    ModuleTopic.WARNING_COMPLIANCE: {
        "lesson_md": (
            "# Warning Compliance\n\n"
            "Browser and email security warnings exist for a reason. Ignoring "
            "them repeatedly increases your risk. Understand what a warning "
            "means before proceeding.\n"
        ),
        "questions": [
            {
                "prompt": "Your browser shows 'This site reported for impersonation'. What should you do?",
                "options": [
                    "Click through — warnings are always false alarms",
                    "Stop and do not proceed; the warning indicates a real risk",
                    "Disable the warning permanently",
                    "Share the site with colleagues",
                ],
                "correct": 1,
                "explanation": "An impersonation report is a strong signal. Treat it as genuine and do not proceed.",
            },
            {
                "prompt": "You keep clicking 'Continue anyway' on security warnings. What is the consequence?",
                "options": [
                    "Nothing — warnings are harmless",
                    "You increase your exposure to the very attacks the warnings detect",
                    "The browser speeds up",
                    "Your password is saved",
                ],
                "correct": 1,
                "explanation": "Repeatedly overriding warnings normalises risky behaviour and leaves you exposed to real threats.",
            },
            {
                "prompt": "What is the right response to a 'deceptive site ahead' warning?",
                "options": [
                    "Proceed to the site anyway",
                    "Close the tab and do not revisit; report if it was expected",
                    "Bookmark the site for later",
                    "Enter credentials to test it",
                ],
                "correct": 1,
                "explanation": "A deceptive-site warning means the site is flagged for phishing/malware. Close it and report.",
            },
            {
                "prompt": "A warning appears only sometimes. What does this tell you?",
                "options": [
                    "Warnings are random and can be ignored",
                    "Intermittent warnings can still indicate risk — investigate before proceeding",
                    "The site is definitely safe",
                    "Your browser is broken",
                ],
                "correct": 1,
                "explanation": "Even inconsistent warnings deserve attention; they may fire based on the specific page or content loaded.",
            },
            {
                "prompt": "What should you do about a security warning you do not understand?",
                "options": [
                    "Ignore it and continue",
                    "Ask IT/security or use the warning's 'report' option rather than proceeding blindly",
                    "Screenshot it and post publicly",
                    "Disable all warnings",
                ],
                "correct": 1,
                "explanation": "When unsure, escalate rather than bypass — security teams can assess the real risk.",
            },
        ],
    },
    ModuleTopic.REPORTING_CULTURE: {
        "lesson_md": (
            "# Reporting Culture\n\n"
            "Reporting suspicious messages protects everyone. No one is punished "
            "for reporting in good faith. Fast reporting limits the damage of an "
            "attack before it spreads.\n"
        ),
        "questions": [
            {
                "prompt": "You think a colleague may have clicked a phishing link. What should you do?",
                "options": [
                    "Ignore it — not your problem",
                    "Report it to security immediately so they can contain it",
                    "Warn the colleague only",
                    "Delete your own copy and move on",
                ],
                "correct": 1,
                "explanation": "Prompt reporting lets security contain the threat (reset credentials, block the domain) before it spreads.",
            },
            {
                "prompt": "Why is reporting suspicious emails valuable to the organisation?",
                "options": [
                    "It makes your inbox tidier",
                    "It lets security block the threat for everyone and spot campaigns early",
                    "It earns you points",
                    "It is required by the mail server",
                ],
                "correct": 1,
                "explanation": "One report can surface a whole campaign, letting defenders protect the entire user base.",
            },
            {
                "prompt": "You are worried you might be penalised for reporting a false alarm. What is true?",
                "options": [
                    "You will be disciplined for every false report",
                    "Good-faith reports are encouraged; false alarms are fine and expected",
                    "Only perfect reports are accepted",
                    "Reports are kept secret from security",
                ],
                "correct": 1,
                "explanation": "A healthy culture rewards reporting. Occasional false positives are a small price for catching real attacks.",
            },
            {
                "prompt": "What is the best way to report a phishing email?",
                "options": [
                    "Forward it to a friend",
                    "Use the organisation's report button or forward to the security team as instructed",
                    "Delete it silently",
                    "Reply to the sender",
                ],
                "correct": 1,
                "explanation": "Using the designated channel preserves headers and metadata that security needs to investigate.",
            },
            {
                "prompt": "A whole team reports similar emails within minutes. What does this suggest?",
                "options": [
                    "Coincidence",
                    "A targeted campaign is in progress — security should act fast",
                    "The emails are legitimate",
                    "Everyone is confused",
                ],
                "correct": 1,
                "explanation": "Multiple similar reports are a strong indicator of an active campaign and warrant immediate response.",
            },
        ],
    },
    ModuleTopic.SAFE_BROWSING_BASICS: {
        "lesson_md": (
            "# Safe Browsing Basics\n\n"
            "Keep your browser and extensions updated, prefer HTTPS sites for "
            "sensitive tasks, and be wary of downloads and pop-ups. Small habits "
            "prevent most browsing-based attacks.\n"
        ),
        "questions": [
            {
                "prompt": "Why is it important to keep your browser updated?",
                "options": [
                    "Updates change the colours",
                    "Updates patch security vulnerabilities that attackers exploit",
                    "Updates make tabs load faster only",
                    "Updates are optional",
                ],
                "correct": 1,
                "explanation": "Browser updates routinely fix security holes; running an outdated browser exposes known vulnerabilities.",
            },
            {
                "prompt": "What does the padlock/HTTPS indicator tell you?",
                "options": [
                    "The website is trustworthy and legitimate",
                    "The connection is encrypted — but not that the site is honest",
                    "The site has no cookies",
                    "The site is government-approved",
                ],
                "correct": 1,
                "explanation": "HTTPS encrypts traffic; phishing sites can also use HTTPS. Encryption ≠ legitimacy.",
            },
            {
                "prompt": "A website you need asks to install an extension to work. What is the prudent move?",
                "options": [
                    "Install it immediately",
                    "Verify the extension is from a trusted publisher and only needed before installing",
                    "Install it and disable warnings",
                    "Share the extension link with colleagues",
                ],
                "correct": 1,
                "explanation": "Malicious or unnecessary extensions can steal data. Confirm trustworthiness before installing.",
            },
            {
                "prompt": "You encounter a pop-up claiming your device is infected and to call a number. What do you do?",
                "options": [
                    "Call the number immediately",
                    "Close the pop-up — this is a tech-support scam",
                    "Click 'scan now'",
                    "Allow remote access",
                ],
                "correct": 1,
                "explanation": "Scareware pop-ups urging you to call are scams. Close them; never call unknown numbers or grant remote access.",
            },
            {
                "prompt": "What is a safe habit when downloading files from the web?",
                "options": [
                    "Download from any site quickly",
                    "Only download from trusted sources and scan files before opening",
                    "Disable security prompts to download faster",
                    "Download everything to the desktop",
                ],
                "correct": 1,
                "explanation": "Trusted sources plus scanning reduce the chance of pulling in malware.",
            },
        ],
    },
    ModuleTopic.URGENCY_RESISTANCE: {
        "lesson_md": (
            "# Urgency Resistance\n\n"
            "Attackers manufacture urgency — 'act now', 'account will be closed' — "
            "to bypass careful thinking. Pause, breathe, and verify through a "
            "known channel before acting under pressure.\n"
        ),
        "questions": [
            {
                "prompt": "An email says 'Your account will be deleted in 1 hour — click now!'. What is the best response?",
                "options": [
                    "Click immediately to save the account",
                    "Pause — manufactured urgency is a phishing tactic; verify by logging in directly",
                    "Reply asking how to save it",
                    "Forward to colleagues to act fast",
                ],
                "correct": 1,
                "explanation": "Artificial deadlines are designed to trigger panic. Real providers let you check account status by signing in normally.",
            },
            {
                "prompt": "Why do attackers use urgent language?",
                "options": [
                    "To make emails look professional",
                    "To pressure victims into acting without thinking, reducing the chance they spot tricks",
                    "To comply with email standards",
                    "To shorten the email",
                ],
                "correct": 1,
                "explanation": "Urgency suppresses careful verification — exactly when attackers need you to stop checking.",
            },
            {
                "prompt": "A 'limited time' security alert asks for payment to restore access. What do you do?",
                "options": [
                    "Pay immediately to avoid lockout",
                    "Do not pay — verify the account status through official channels first",
                    "Email payment details",
                    "Call the number in the email",
                ],
                "correct": 1,
                "explanation": "Demanding payment under time pressure is a scam hallmark. Confirm through official channels.",
            },
            {
                "prompt": "What is a healthy habit when facing an urgent request?",
                "options": [
                    "Act faster to beat the deadline",
                    "Slow down and verify through a separate, trusted channel",
                    "Ignore all urgent messages forever",
                    "Ask the sender to repeat the urgency",
                ],
                "correct": 1,
                "explanation": "Deliberately slowing down and verifying independently defeats urgency-based manipulation.",
            },
            {
                "prompt": "An urgent message claims a loved one is in trouble and needs gift cards. What is true?",
                "options": [
                    "This is a normal request",
                    "This is a well-known scam — verify with the person directly by phone",
                    "Buy the cards quickly",
                    "Reply with payment details",
                ],
                "correct": 1,
                "explanation": "Emergency gift-card scams are common. Always confirm with the person via a number you already have.",
            },
        ],
    },
    ModuleTopic.AUTHORITY_RESISTANCE: {
        "lesson_md": (
            "# Authority Resistance\n\n"
            "Impersonating authority — CEOs, IT, banks, government — is a common "
            "pretext. Titles and signatures can be forged. Verify requests that "
            "claim authority, especially those involving money or data.\n"
        ),
        "questions": [
            {
                "prompt": "You get an email 'from the CEO' demanding an urgent wire transfer. What do you do?",
                "options": [
                    "Comply immediately to avoid trouble",
                    "Verify through a known internal channel before any action — CEO fraud is common",
                    "Reply to confirm",
                    "Forward to finance quickly",
                ],
                "correct": 1,
                "explanation": "Executive-impersonation (CEO fraud) is a top scam. Always verify unusual financial requests out-of-band.",
            },
            {
                "prompt": "Someone claiming to be IT asks for your password over the phone. What is appropriate?",
                "options": [
                    "Give it — they need it to help",
                    "Refuse — legitimate IT will never ask for your password; verify via the official helpdesk",
                    "Give half of it",
                    "Ask them to email for it",
                ],
                "correct": 1,
                "explanation": "No legitimate support role needs your password. Verify the caller through official contact details.",
            },
            {
                "prompt": "Why can an email 'From' name claiming to be a bank be misleading?",
                "options": [
                    "Banks never email",
                    "The display name and sender address can be easily spoofed",
                    "Bank emails are always in capital letters",
                    "It is always accurate",
                ],
                "correct": 1,
                "explanation": "Email headers are forgeable. A 'bank' display name proves nothing about the real sender.",
            },
            {
                "prompt": "An official-looking letter demands immediate document submission. What is the safe approach?",
                "options": [
                    "Submit immediately to comply",
                    "Confirm the request through the organisation's official contact details",
                    "Email the documents to the reply address",
                    "Ignore all official letters",
                ],
                "correct": 1,
                "explanation": "Verifying through an independent, official channel confirms whether the demand is genuine.",
            },
            {
                "prompt": "What reduces the risk of authority-impersonation scams?",
                "options": [
                    "Trusting any message that sounds important",
                    "Out-of-band verification and a culture where questioning authority is encouraged",
                    "Sharing passwords with 'authorities'",
                    "Acting faster on authoritative requests",
                ],
                "correct": 1,
                "explanation": "Verifying independently and empowering people to question requests defeats impersonation.",
            },
        ],
    },
    ModuleTopic.QR_CODE_SAFETY: {
        "lesson_md": (
            "# QR Code Safety\n\n"
            "QR (quishing) codes can lead to phishing sites just like links. "
            "Preview the destination, be wary of QR codes in unsolicited mail, "
            "and never enter credentials after scanning an unexpected code.\n"
        ),
        "questions": [
            {
                "prompt": "You find a QR code in a parking meter flyer asking you to 'pay a fee'. What should you do?",
                "options": [
                    "Scan it immediately",
                    "Be cautious — unexpected QR codes can lead to phishing; verify through official means",
                    "Scan and enter payment details",
                    "Share the flyer",
                ],
                "correct": 1,
                "explanation": "Quishing (QR phishing) is growing. Verify the payment method through the official provider, not a stray QR code.",
            },
            {
                "prompt": "What can a QR code do that makes it risky like a link?",
                "options": [
                    "It can only share text",
                    "It can direct you to an attacker-controlled website without you seeing the URL",
                    "It cannot open websites",
                    "It is always safe",
                ],
                "correct": 1,
                "explanation": "A QR code can hide a malicious URL; you commit before seeing where it goes.",
            },
            {
                "prompt": "Before acting on a scanned QR code, what is prudent?",
                "options": [
                    "Enter credentials right away",
                    "Preview/inspect the destination URL your device shows and confirm it is expected",
                    "Disable security warnings",
                    "Scan it twice",
                ],
                "correct": 1,
                "explanation": "Most scanners preview the URL. Checking it against what you expected prevents quishing.",
            },
            {
                "prompt": "A workplace poster has a QR code to 'verify your payroll details'. What is the safe move?",
                "options": [
                    "Scan and enter details quickly",
                    "Confirm with HR through a known channel before entering any data",
                    "Scan and share with colleagues",
                    "Enter a test password",
                ],
                "correct": 1,
                "explanation": "Requests for sensitive data via QR should be verified through official channels first.",
            },
            {
                "prompt": "Why is QR-code phishing harder to spot than link phishing?",
                "options": [
                    "QR codes are encrypted",
                    "The URL is hidden in the code until after you scan, so you cannot hover to check",
                    "QR codes are always legitimate",
                    "They load faster",
                ],
                "correct": 1,
                "explanation": "You cannot inspect a QR target the way you can hover a link — the destination is revealed only after scanning.",
            },
        ],
    },
    ModuleTopic.SOCIAL_ENGINEERING: {
        "lesson_md": (
            "# Social Engineering\n\n"
            "Attackers manipulate people, not just systems — posing as support, "
            "colleagues, or vendors to extract information. Slow down, verify "
            "identity, and never share sensitive data on unsolicited request.\n"
        ),
        "questions": [
            {
                "prompt": "Someone poses as a vendor and asks internal org-chart details 'for an update'. What do you do?",
                "options": [
                    "Send the full chart quickly",
                    "Verify their identity through known contacts before sharing internal information",
                    "Send a screenshot",
                    "Forward it to everyone",
                ],
                "correct": 1,
                "explanation": "Pretexting uses false scenarios to extract data. Confirm the requester's identity independently.",
            },
            {
                "prompt": "A caller claims to be from your bank and asks you to confirm your date of birth. What is appropriate?",
                "options": [
                    "Confirm it to speed things up",
                    "Refuse to share personal data and call the bank's official number yourself",
                    "Give a partial answer",
                    "Ask them to guess",
                ],
                "correct": 1,
                "explanation": "Unsolicited callers gathering personal data are a classic pretext. Hang up and call the official number.",
            },
            {
                "prompt": "What is the core defence against social engineering?",
                "options": [
                    "Sharing less online is irrelevant",
                    "Verifying identity and requests through independent channels before acting",
                    "Trusting anyone who sounds confident",
                    "Never asking questions",
                ],
                "correct": 1,
                "explanation": "Social engineering relies on assumed trust. Independent verification breaks the chain.",
            },
            {
                "prompt": "An urgent request arrives from someone senior to bypass a security step. What should you do?",
                "options": [
                    "Comply to avoid friction",
                    "Follow the security step and, if truly needed, get proper approval — do not bypass controls on pressure alone",
                    "Ignore the person entirely",
                    "Bypass it quickly",
                ],
                "correct": 1,
                "explanation": "Pressure to skip controls is itself a red flag. Controls exist for a reason; escalate properly.",
            },
            {
                "prompt": "Why do attackers target help-desk staff specifically?",
                "options": [
                    "Help desks are always busy",
                    "They can reset credentials and unlock accounts, giving attackers access",
                    "They have the most emails",
                    "They are required to share passwords",
                ],
                "correct": 1,
                "explanation": "Help desks hold privileged power to reset access, making them high-value targets for impersonation.",
            },
        ],
    },
    ModuleTopic.PASSWORD_MANAGEMENT: {
        "lesson_md": (
            "# Password Management\n\n"
            "Use unique, strong passwords for every account and lean on a "
            "password manager plus multi-factor authentication. Reused passwords "
            "turn one breach into many.\n"
        ),
        "questions": [
            {
                "prompt": "What is the most important rule for account passwords?",
                "options": [
                    "Use the same password everywhere for convenience",
                    "Use a unique password for each account",
                    "Use your birthday",
                    "Change it to 'password123' often",
                ],
                "correct": 1,
                "explanation": "Unique passwords contain a breach: if one site is compromised, the others stay safe.",
            },
            {
                "prompt": "What does multi-factor authentication (MFA) add?",
                "options": [
                    "A longer password",
                    "A second proof of identity, so a stolen password alone is not enough",
                    "Faster login",
                    "A backup password",
                ],
                "correct": 1,
                "explanation": "MFA requires something beyond the password (a code, app approval), blocking password-only attacks.",
            },
            {
                "prompt": "Which password is STRONGEST?",
                "options": [
                    "Password123",
                    "A long unique passphrase managed by a password manager",
                    "Your name + birth year",
                    "The same password as your email",
                ],
                "correct": 1,
                "explanation": "Length and uniqueness (from a manager) beat short, predictable, or reused passwords.",
            },
            {
                "prompt": "You reuse one password across sites and one site is breached. What happens?",
                "options": [
                    "Only that site is affected",
                    "Attackers can try the same credential on your other accounts (credential stuffing)",
                    "Nothing changes",
                    "The password is automatically changed",
                ],
                "correct": 1,
                "explanation": "Reuse enables credential stuffing — attackers reuse stolen logins across services.",
            },
            {
                "prompt": "What is a safe way to manage many unique passwords?",
                "options": [
                    "Write them all on a sticky note",
                    "Use a reputable password manager to generate and store them",
                    "Reuse one strong password",
                    "Memorise them all without a tool",
                ],
                "correct": 1,
                "explanation": "A password manager lets you keep unique, strong passwords without memorising them.",
            },
        ],
    },
    ModuleTopic.INCIDENT_REPORTING: {
        "lesson_md": (
            "# Incident Reporting\n\n"
            "When something looks wrong — a clicked link, a lost device, odd "
            "account activity — report it fast. Early reporting limits damage "
            "and helps defenders respond.\n"
        ),
        "questions": [
            {
                "prompt": "You realise you clicked a phishing link and entered credentials. What is the first step?",
                "options": [
                    "Hope nothing happens",
                    "Report to security immediately and change the password from a trusted device",
                    "Wait a day",
                    "Delete the evidence",
                ],
                "correct": 1,
                "explanation": "Fast reporting plus credential rotation contains the incident before it is abused.",
            },
            {
                "prompt": "You notice unfamiliar activity on your account (logins from another country). What do you do?",
                "options": [
                    "Ignore it",
                    "Report it and secure the account (change password, enable MFA) right away",
                    "Wait to see if it stops",
                    "Share the account with a colleague",
                ],
                "correct": 1,
                "explanation": "Unexpected account activity suggests compromise — report and secure immediately.",
            },
            {
                "prompt": "Why is speed important in incident reporting?",
                "options": [
                    "To make reports look thorough",
                    "Earlier detection limits damage and lets defenders contain the threat sooner",
                    "Speed is irrelevant",
                    "To meet a quota",
                ],
                "correct": 1,
                "explanation": "Every minute of delay widens the window attackers have to cause harm.",
            },
            {
                "prompt": "You lost a work device that was logged into your account. What should you do?",
                "options": [
                    "Wait to see if it is found",
                    "Report the loss and have credentials/session revoked remotely",
                    "Do nothing",
                    "Buy a new device first",
                ],
                "correct": 1,
                "explanation": "Report lost devices so access can be revoked and accounts secured before misuse.",
            },
            {
                "prompt": "What information helps most when reporting a security incident?",
                "options": [
                    "As much detail as possible: what happened, when, what you clicked/entered",
                    "Just say 'something happened'",
                    "Nothing — reports are useless",
                    "Only your opinion",
                ],
                "correct": 1,
                "explanation": "Concrete details let security reconstruct and contain the incident effectively.",
            },
        ],
    },
}


def questions_for(topic: ModuleTopic) -> list[dict]:
    """Return the curated question list for a topic (empty if none)."""
    entry = TRAINING_CONTENT.get(topic)
    return entry["questions"] if entry else []


def lesson_for(topic: ModuleTopic) -> str:
    """Return the lesson markdown for a topic (empty string if none)."""
    entry = TRAINING_CONTENT.get(topic)
    return entry["lesson_md"] if entry else ""
