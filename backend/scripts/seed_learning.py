"""Seed the Learning Center (direction update N2 — Part 5.1).

Populates the PLATFORM-scoped content tables:
- 9 learning categories (A-I)
- courses + lessons migrated from the 12 existing training modules
- a knowledge check (3 questions) per lesson
- 4 learning paths

Idempotent: skips if categories already exist. Does NOT touch the org-scoped
training_modules/training_questions (those keep working for public token links).
Run after the main seed:  python -m scripts.seed_learning
"""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import async_session_factory
from app.models.learning import (
    Audience,
    BlockKind,
    ContentSource,
    ContentStatus,
    Course,
    KnowledgeCheck,
    KnowledgeCheckQuestion,
    LearningCategory,
    LearningPath,
    LearningPathItem,
    LegacyTrainingMap,
    Lesson,
    LessonBlock,
)
from app.models.training import ModuleTopic, TrainingModule

# The 9 seeded categories (Part 5.1).
CATEGORIES = [
    ("A", "Fundamentals", "Core cybersecurity concepts every user should know."),
    (
        "B",
        "Phishing and Social Engineering",
        "Recognise and resist phishing, pretexting and manipulation.",
    ),
    ("C", "Password and Account Security", "Strong passwords, MFA and account protection."),
    ("D", "Internet and Browser Safety", "Safe browsing, downloads and web hygiene."),
    ("E", "Mobile Security", "Protecting phones, apps and mobile accounts."),
    ("F", "Financial and Online Fraud", "Banking scams, payment fraud and invoice fraud."),
    ("G", "Privacy and Digital Identity", "Personal data, social media and digital footprint."),
    ("H", "Advanced and Emerging Threats", "Deepfakes, AI scams and sophisticated attacks."),
    ("I", "Organisational Cybersecurity", "Workplace security culture and incident response."),
]

# Category code -> Twin dimensions a lesson in that category trains (Part 4.1/5.1).
# Used to populate twin_dimensions_json so lesson completion writes knowledge evidence.
CATEGORY_DIMENSIONS = {
    "A": ["phishing_recognition", "social_engineering_awareness", "incident_response_preparedness"],
    "B": ["phishing_recognition", "social_engineering_awareness"],
    "C": ["password_security", "authentication_mfa"],
    "D": ["browser_web_safety", "email_security"],
    "E": ["mobile_security"],
    "F": ["financial_fraud_awareness", "email_security"],
    "G": ["privacy_social_media", "cloud_account_security"],
    "H": ["ai_deepfake_threat_awareness", "phishing_recognition"],
    "I": ["incident_response_preparedness", "backup_recovery", "cloud_account_security"],
}

# Map each ModuleTopic to a category code and a learner-facing title.
TOPIC_MAP = {
    ModuleTopic.PHISHING_LINK_RECOGNITION: ("B", "Recognising Phishing Links"),
    ModuleTopic.SOCIAL_ENGINEERING: ("B", "Resisting Social Engineering"),
    ModuleTopic.URGENCY_RESISTANCE: ("B", "Resisting Urgency and Pressure"),
    ModuleTopic.AUTHORITY_RESISTANCE: ("B", "Resisting Authority Pressure"),
    ModuleTopic.QR_CODE_SAFETY: ("D", "QR Code Safety"),
    ModuleTopic.CREDENTIAL_HYGIENE: ("C", "Credential Hygiene"),
    ModuleTopic.PASSWORD_MANAGEMENT: ("C", "Password Management"),
    ModuleTopic.ATTACHMENT_SAFETY: ("F", "Attachment Safety"),
    ModuleTopic.WARNING_COMPLIANCE: ("I", "Understanding Security Warnings"),
    ModuleTopic.SAFE_BROWSING_BASICS: ("D", "Safe Browsing Basics"),
    ModuleTopic.REPORTING_CULTURE: ("I", "Reporting Suspicious Activity"),
    ModuleTopic.INCIDENT_REPORTING: ("I", "Incident Reporting Basics"),
}


def _block_text(body: str) -> dict:
    return {"kind": "text", "body": {"text": body}}


# Original authored lessons for categories not covered by the 12 migrated modules.
# Each entry: (category_code, course_title, course_slug, lesson_title, lesson_slug,
#              difficulty, minutes, [paragraphs], [(stem, options[4], correct_idx, explanation)])
SUPPLEMENTARY_LESSONS = [
    (
        "A", "What Is Cybersecurity?", "course-what-is-cybersecurity",
        "Cybersecurity Fundamentals", "lesson-cybersecurity-fundamentals", 1, 8,
        [
            "Cybersecurity is the practice of protecting systems, networks and data from "
            "digital attacks. For individuals it means keeping accounts, devices and "
            "personal information safe; for organisations it means protecting systems and "
            "the people who use them.",
            "The core goals are often summarised as the CIA triad: Confidentiality (only "
            "the right people can see data), Integrity (data is not tampered with) and "
            "Availability (systems work when needed). Everyday habits support all three.",
            "Most attacks succeed because of a human mistake, not a broken firewall. "
            "Pausing before you click, verify before you trust, and reporting anything "
            "suspicious are the highest-value defences a person has.",
        ],
        [
            ("Which of these is a core goal of cybersecurity?",
             ["Confidentiality, Integrity, Availability", "Speed, Cost, Scale",
              "Popularity, Reach, Virality", "Design, Brand, Marketing"], 0,
             "The CIA triad — Confidentiality, Integrity, Availability — is the classic model."),
            ("What is the most common way attacks succeed against people?",
             ["A human mistake such as clicking a link", "A broken firewall",
              "A power cut", "An expired certificate"], 0,
             "Most incidents start with a person being tricked, not a technical breach."),
            ("What should you do with something suspicious?",
             ["Ignore it", "Report it", "Forward it to everyone", "Delete it silently"], 1,
             "Reporting suspicious things helps protect others and is a core habit."),
        ],
    ),
    (
        "A", "Digital Footprints and Online Identity", "course-digital-footprints",
        "Managing Your Digital Footprint", "lesson-digital-footprint", 2, 7,
        [
            "Your digital footprint is the trail of data you leave online — posts, accounts, "
            "purchases and metadata. Some of it is intentional, much of it is collected "
            "without you noticing.",
            "A smaller, older footprint is harder to misuse. Reviewing old accounts, removing "
            "apps you no longer use and limiting what you share reduces the material an "
            "attacker can find and reuse.",
            "Think before you post: anything public can be screenshotted, reshared and "
            "recontextualised. Treat your online identity as something you curate, not "
            "something that happens to you.",
        ],
        [
            ("What is a digital footprint?",
             ["The trail of data you leave online", "A type of malware",
              "A password manager", "A network protocol"], 0,
             "A digital footprint is all the data traceable to you online."),
            ("Why limit what you share publicly?",
             ["It can be reshaped or reused by others", "It slows your internet",
              "It is required by law everywhere", "It changes your IP address"], 0,
             "Public content can be screenshotted and reused, so less is often safer."),
            ("What reduces misuse of your footprint?",
             ["Reviewing old accounts and removing unused apps", "Using a longer password only",
              "Turning off updates", "Sharing more to confuse attackers"], 0,
             "Pruning old accounts and unused apps shrinks the attack surface."),
        ],
    ),
    (
        "E", "Smartphone and App Safety", "course-smartphone-app-safety",
        "Keeping Your Phone Secure", "lesson-smartphone-security", 2, 7,
        [
            "Phones hold email, banking, authentication apps and personal photos, which makes "
            "them a high-value target. Keep the operating system and apps updated — updates "
            "patch known vulnerabilities.",
            "Install apps only from official stores, check requested permissions, and be "
            "wary of apps that ask for far more access than they need (a flashlight app "
            "wanting your contacts is a red flag).",
            "Use a screen lock, enable remote wipe, and never sideload apps from unknown "
            "sources. Public Wi-Fi plus a VPN, and avoiding sensitive tasks on untrusted "
            "networks, are simple habits that help.",
        ],
        [
            ("Why keep your phone OS and apps updated?",
             ["Updates patch known vulnerabilities", "It changes the theme",
              "It increases battery only", "It is only for new phones"], 0,
             "Updates close security holes that attackers exploit."),
            ("What is a red flag for an app?",
             ["It requests far more permissions than it needs", "It has a logo",
              "It is free", "It has ratings"], 0,
             "Excessive permissions are a classic sign of a risky app."),
            ("Where should you install apps from?",
             ["Official app stores", "Random links", "Email attachments", "Unknown websites"], 0,
             "Official stores review apps; sideloading from unknown sources is risky."),
        ],
    ),
    (
        "E", "Mobile Payments and Authentication", "course-mobile-payments-auth",
        "Paying and Signing In Safely on Mobile", "lesson-mobile-payments", 3, 6,
        [
            "Mobile payments and authentication apps are convenient but concentrate risk. "
            "Use built-in payment wallets and app-based authentication rather than SMS codes "
            "where possible, because SMS can be intercepted or ported.",
            "Only enter payment details in trusted apps, and never on a screenshot or a page "
            "opened from a link in a message. Beware QR codes that lead to payment pages you "
            "did not expect.",
            "If you lose your phone, act fast: use remote lock/wipe, change passwords from "
            "another device, and tell your bank and mobile carrier.",
        ],
        [
            ("Which is generally stronger for account authentication?",
             ["An authenticator app or passkey", "SMS code", "Email code only", "No MFA"], 0,
             "App-based auth and passkeys resist SIM-swap and interception better than SMS."),
            ("What should you do if your phone is lost?",
             ["Remotely lock/wipe and change passwords", "Wait and see",
              "Post about it publicly", "Do nothing"], 0,
             "Fast remote lock/wipe plus password changes limits damage."),
            ("When is it risky to enter payment details?",
             ["On a page opened from an unexpected link", "In a trusted app",
              "In a built-in wallet", "After verifying the site"], 0,
             "Links in messages can lead to fake payment pages."),
        ],
    ),
    (
        "G", "Privacy Settings and Personal Data", "course-privacy-settings",
        "Taking Control of Privacy Settings", "lesson-privacy-settings", 2, 7,
        [
            "Most apps and services collect data by default. Reviewing privacy settings lets "
            "you limit what is shared, who can see it, and how long it is kept.",
            "Separate accounts for different parts of life (work, personal, shopping) reduces "
            "how easily different data sets can be combined about you.",
            "Read permission prompts carefully. 'Allow all' is rarely necessary, and you can "
            "usually change your mind later in settings.",
        ],
        [
            ("What does reviewing privacy settings let you do?",
             ["Limit what data is shared and with whom", "Make apps faster",
              "Increase storage", "Change your username everywhere"], 0,
             "Privacy settings control data sharing and visibility."),
            ("Why use separate accounts for different areas of life?",
             ["It is harder to combine data about you", "It is required",
              "It doubles your data", "It avoids all ads"], 0,
             "Separation makes it harder to build a full profile of you."),
            ("What is a good habit with permission prompts?",
             ["Read them and allow the minimum", "Always tap allow",
              "Ignore them", "Grant everything for convenience"], 0,
             "Allow the minimum needed; you can adjust later."),
        ],
    ),
    (
        "G", "Social Media and Impersonation", "course-social-media-impersonation",
        "Spotting and Preventing Impersonation", "lesson-social-impersonation", 3, 6,
        [
            "Impersonation accounts copy a real person's name, photo and posts to trick their "
            "contacts. They often message your friends asking for money or clicking links.",
            "Verify unusual requests through a second channel you already trust — call the "
            "person, or ask a question only the real person would know.",
            "Report impersonation accounts quickly, tighten who can message you, and remind "
            "contacts that you will never ask for money or codes in a DM.",
        ],
        [
            ("What is an impersonation account?",
             ["A fake account copying a real person", "A paid advertisement",
              "A group chat", "An official business page"], 0,
             "Impersonation accounts mimic real people to deceive their contacts."),
            ("How do you verify a suspicious request from a friend?",
             ["Use a second trusted channel to confirm", "Send money quickly",
              "Click the link they sent", "Ignore all friends"], 0,
             "Confirm through a channel the attacker does not control."),
            ("What should you do about an impersonation account?",
             ["Report it and tighten messaging settings", "Share it",
              "Comment on it", "Do nothing"], 0,
             "Reporting and tightening settings limits its reach."),
        ],
    ),
    (
        "F", "Online Banking and Payment Scams", "course-online-banking-scams",
        "Recognising Banking and Payment Scams", "lesson-online-banking-scams", 3, 7,
        [
            "Scammers impersonate banks and payment services to steal credentials or money. "
            "Common tactics include urgent 'account suspended' alerts, fake payment-failure "
            "notices and requests to move money to a 'safe account'.",
            "A real bank will never ask you to transfer money to a safe account, share an OTP, "
            "or tap a link in a message to 'verify' your account. Any such request is a scam.",
            "If a message claims a problem with your bank, close it and open the bank's official "
            "app or type their known website address yourself. Call the number on the back of "
            "your card if unsure — never a number supplied in the message.",
        ],
        [
            ("A message says your bank account is suspended and asks you to tap a link. "
             "What do you do?",
             ["Open the bank's official app or site yourself", "Tap the link quickly",
              "Reply with your details", "Call the number in the message"], 0,
             "Never use links or numbers from the message; go through a channel you trust."),
            ("What will a real bank NEVER ask you to do?",
             ["Transfer money to a 'safe account' or share an OTP", "Log in securely",
              "Enable MFA", "Check a statement"], 0,
             "Banks never ask for transfers to safe accounts or OTPs."),
            ("How do you safely check a suspicious banking message?",
             ["Use the official app or type the known site address", "Click the link to check",
              "Forward it to a friend", "Ignore your account forever"], 0,
             "Verify through an independent, trusted channel."),
        ],
    ),
    (
        "H", "Deepfakes and AI-Generated Content", "course-deepfakes-ai-content",
        "Recognising AI-Generated and Deepfake Content", "lesson-deepfakes", 4, 8,
        [
            "AI can now generate realistic images, audio and video. A 'deepfake' is synthetic "
            "media that makes someone appear to say or do things they did not. Voice cloning "
            "is increasingly used in scams.",
            "No single trick is reliable, so use layered checks: look for unnatural motion or "
            "audio, verify the source through an official channel, and be sceptical of any "
            "content that asks you to act fast or keep it secret.",
            "Treat urgent, emotional or surprising media as a prompt to verify, not to share. "
            "If a video or call claims to be from someone you trust and asks for money or "
            "codes, confirm by calling them on a number you already have.",
        ],
        [
            ("What is a deepfake?",
             ["Synthetic media making someone appear to do something they did not",
              "A fast internet connection", "A password type", "A backup method"], 0,
             "Deepfakes are AI-generated realistic fake media."),
            ("What is the best response to an urgent, surprising video?",
             ["Verify through an official channel before acting", "Share it immediately",
              "Assume it is real", "Reply with money"], 0,
             "Urgency and surprise are manipulation tactics; verify first."),
            ("Why is voice cloning a risk?",
             ["Scammers can impersonate a trusted voice", "It makes calls clearer",
              "It is only for entertainment", "It cannot be detected ever"], 0,
             "Cloned voices can trick people into trusting a scam call."),
        ],
    ),
    (
        "H", "AI-Assisted Scams", "course-ai-assisted-scams",
        "How Attackers Use AI — and How to Defend", "lesson-ai-scams", 4, 7,
        [
            "Attackers use AI to write more convincing messages, translate scams fluently and "
            "personalise pretext at scale. Quality of writing is therefore a weaker signal "
            "than it used to be.",
            "Focus on behaviour instead: unexpected requests for money, codes, credentials or "
            "secrecy are suspicious regardless of how well-written they are.",
            "Always verify through a channel the sender does not control, and remember that a "
            "polite, grammatical message is not proof of legitimacy.",
        ],
        [
            ("What does AI let attackers do more of?",
             ["Write convincing, personalised messages at scale", "Slow down",
              "Make fewer messages", "Only target experts"], 0,
             "AI scales convincing, personalised scam content."),
            ("What is a stronger signal than good writing?",
             ["Unexpected requests for money or codes", "Fewer typos",
              "Formal tone", "Short length"], 0,
             "Behaviour (asking for money/codes) matters more than polish."),
            ("How do you verify a message that might be AI-written?",
             ["Through a channel the sender does not control", "By its grammar",
              "By its logo", "By reply-all"], 0,
             "Use an independent, trusted channel to confirm."),
        ],
    ),
]


async def _seed_supplementary_lessons(
    session: AsyncSession,
    cat_by_code: dict[str, LearningCategory],
    lessons_data: list,
) -> None:
    """Add original authored lessons so every category has at least two lessons."""
    for (
        code, course_title, course_slug, lesson_title, lesson_slug,
        difficulty, minutes, paragraphs, check_questions,
    ) in lessons_data:
        cat = cat_by_code[code]
        dims = CATEGORY_DIMENSIONS.get(code, [])
        course = Course(
            id=uuid.uuid4(),
            category_id=cat.id,
            title=course_title,
            slug=course_slug,
            summary=paragraphs[0][:160],
            difficulty=difficulty,
            subject_tags_json=[course_slug.removeprefix("course-")],
            twin_dimensions_json=dims,
            estimated_minutes=minutes,
            audience=Audience.BOTH,
            language="en",
            status=ContentStatus.PUBLISHED,
            source=ContentSource.AUTHORED,
            author="CyberShield content team",
            reviewer="CyberShield content team",
            active=True,
        )
        session.add(course)
        await session.flush()

        lesson = Lesson(
            id=uuid.uuid4(),
            course_id=course.id,
            title=lesson_title,
            slug=lesson_slug,
            sort_order=0,
            difficulty=difficulty,
            subject_tags_json=[course_slug.removeprefix("course-")],
            twin_dimensions_json=dims,
            estimated_minutes=minutes,
            audience=Audience.BOTH,
            language="en",
            status=ContentStatus.PUBLISHED,
            source=ContentSource.AUTHORED,
            author="CyberShield content team",
            reviewer="CyberShield content team",
            version=1,
            active=True,
        )
        session.add(lesson)
        await session.flush()

        for idx, para in enumerate(paragraphs):
            session.add(
                LessonBlock(
                    id=uuid.uuid4(),
                    lesson_id=lesson.id,
                    kind=BlockKind.TEXT,
                    body_json={"text": para},
                    sort_order=idx,
                )
            )

        check = KnowledgeCheck(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            title=f"{lesson_title} — knowledge check",
            pass_mark=70,
            active=True,
        )
        session.add(check)
        await session.flush()

        for q_idx, (stem, options, correct_idx, explanation) in enumerate(check_questions):
            session.add(
                KnowledgeCheckQuestion(
                    id=uuid.uuid4(),
                    check_id=check.id,
                    stem=stem,
                    options_json=options,
                    correct_json={"index": correct_idx},
                    explanation=explanation,
                    difficulty=difficulty,
                    sort_order=q_idx,
                )
            )
    await session.flush()


async def seed_learning() -> None:
    async with async_session_factory() as session:
        # Idempotency: skip if categories already seeded.
        existing = await session.execute(select(LearningCategory).limit(1))
        if existing.scalars().first() is not None:
            print("Learning Center already seeded. Skipping.")
            return

        # --- 9 categories ---
        cat_by_code: dict[str, LearningCategory] = {}
        for code, name, desc in CATEGORIES:
            cat = LearningCategory(
                id=uuid.uuid4(),
                code=code,
                name=name,
                description=desc,
                sort_order=ord(code) - ord("A"),
                active=True,
            )
            session.add(cat)
            cat_by_code[code] = cat
        await session.flush()

        # --- migrate the 12 modules into courses + lessons ---
        modules = list((await session.execute(select(TrainingModule))).scalars())
        if not modules:
            print("No training modules found — run scripts/seed.py first.")
            return

        for module in modules:
            code, title = TOPIC_MAP.get(module.topic, ("A", module.title))
            cat = cat_by_code[code]
            dims = CATEGORY_DIMENSIONS.get(code, [])

            course = Course(
                id=uuid.uuid4(),
                category_id=cat.id,
                title=title,
                slug=f"course-{module.topic.value}",
                summary=module.learning_objectives_json[0]
                if module.learning_objectives_json
                else title,
                difficulty=module.difficulty,
                subject_tags_json=[module.topic.value],
                twin_dimensions_json=dims,
                estimated_minutes=module.estimated_minutes,
                audience=Audience.BOTH,
                language="en",
                status=ContentStatus.PUBLISHED,
                source=ContentSource.AUTHORED,
                author="CyberShield content team",
                reviewer="CyberShield content team",
                active=True,
            )
            session.add(course)
            await session.flush()

            # One lesson per module, built from the module markdown.
            lesson = Lesson(
                id=uuid.uuid4(),
                course_id=course.id,
                title=title,
                slug=f"lesson-{module.topic.value}",
                sort_order=0,
                difficulty=module.difficulty,
                subject_tags_json=[module.topic.value],
                twin_dimensions_json=dims,
                estimated_minutes=module.estimated_minutes,
                audience=Audience.BOTH,
                language="en",
                status=ContentStatus.PUBLISHED,
                source=ContentSource.AUTHORED,
                author="CyberShield content team",
                reviewer="CyberShield content team",
                version=1,
                active=True,
            )
            session.add(lesson)
            await session.flush()

            # Lesson blocks: split the markdown into paragraphs as text blocks.
            paragraphs = [p.strip() for p in (module.content_md or "").split("\n\n") if p.strip()]
            if not paragraphs:
                paragraphs = [title]
            for idx, para in enumerate(paragraphs):
                session.add(
                    LessonBlock(
                        id=uuid.uuid4(),
                        lesson_id=lesson.id,
                        kind=BlockKind.TEXT,
                        body_json={"text": para},
                        sort_order=idx,
                    )
                )

            # Knowledge check with 3 questions derived from the module's questions.
            check = KnowledgeCheck(
                id=uuid.uuid4(),
                lesson_id=lesson.id,
                title=f"{title} — knowledge check",
                pass_mark=70,
                active=True,
            )
            session.add(check)
            await session.flush()

            from app.models.training import TrainingQuestion

            questions = list(
                (
                    await session.execute(
                        select(TrainingQuestion)
                        .where(TrainingQuestion.module_id == module.id)
                        .limit(3)
                    )
                ).scalars()
            )
            for q_idx, tq in enumerate(questions):
                options = tq.options_json or []
                correct = tq.correct_answer_json or {}
                # Store correct as the option index when available.
                correct_index = correct.get("index", 0)
                session.add(
                    KnowledgeCheckQuestion(
                        id=uuid.uuid4(),
                        check_id=check.id,
                        stem=tq.prompt,
                        options_json=options,
                        correct_json={"index": correct_index},
                        explanation=tq.explanation,
                        difficulty=tq.difficulty,
                        sort_order=q_idx,
                    )
                )

            # Record the legacy mapping so old links keep resolving.
            session.add(
                LegacyTrainingMap(
                    id=uuid.uuid4(),
                    legacy_type="module",
                    legacy_id=module.id,
                    new_type="course",
                    new_id=course.id,
                )
            )
            session.add(
                LegacyTrainingMap(
                    id=uuid.uuid4(),
                    legacy_type="module",
                    legacy_id=module.id,
                    new_type="lesson",
                    new_id=lesson.id,
                )
            )

        await session.flush()

        # --- supplementary authored lessons so every category has >= 2 lessons ---
        # (Categories A, E, G, H are not covered by the 12 migrated modules.)
        await _seed_supplementary_lessons(session, cat_by_code, SUPPLEMENTARY_LESSONS)

        await session.flush()

        # --- 4 learning paths (Part 5.1 minimum) ---
        courses = list((await session.execute(select(Course))).scalars())
        courses_by_tag = {c.slug: c for c in courses}

        path_defs = [
            (
                "Beginner Personal Safety",
                "beginner-personal-safety",
                "Start here: the essentials for staying safe online.",
                [
                    "course-safe_browsing_basics",
                    "course-credential_hygiene",
                    "course-phishing_link_recognition",
                ],
            ),
            (
                "Phishing and Scams",
                "phishing-and-scams",
                "Recognise and resist phishing, social engineering and scams.",
                [
                    "course-phishing_link_recognition",
                    "course-social_engineering",
                    "course-urgency_resistance",
                    "course-attachment_safety",
                ],
            ),
            (
                "Account and Password Security",
                "account-and-password-security",
                "Protect your accounts with strong passwords and MFA.",
                ["course-password_management", "course-credential_hygiene"],
            ),
            (
                "Organisation Essentials",
                "organisation-essentials",
                "Workplace security culture, warnings and incident reporting.",
                [
                    "course-warning_compliance",
                    "course-reporting_culture",
                    "course-incident_reporting",
                ],
            ),
        ]

        for title, slug, summary, slugs in path_defs:
            path = LearningPath(
                id=uuid.uuid4(),
                title=title,
                slug=slug,
                summary=summary,
                audience=Audience.BOTH,
                status=ContentStatus.PUBLISHED,
                source=ContentSource.AUTHORED,
                author="CyberShield content team",
                reviewer="CyberShield content team",
                active=True,
            )
            session.add(path)
            await session.flush()
            for order, c_slug in enumerate(slugs):
                path_course = courses_by_tag.get(c_slug)
                if path_course is None:
                    continue
                session.add(
                    LearningPathItem(
                        id=uuid.uuid4(),
                        path_id=path.id,
                        course_id=path_course.id,
                        lesson_id=None,
                        sort_order=order,
                    )
                )

        await session.commit()

        # Report counts.
        for model, label in [
            (LearningCategory, "categories"),
            (Course, "courses"),
            (Lesson, "lessons"),
            (LessonBlock, "lesson blocks"),
            (KnowledgeCheck, "knowledge checks"),
            (KnowledgeCheckQuestion, "check questions"),
            (LearningPath, "learning paths"),
            (LearningPathItem, "path items"),
            (LegacyTrainingMap, "legacy maps"),
        ]:
            count = len(list((await session.execute(select(model))).scalars()))
            print(f"  {label}: {count}")
        print("Learning Center seeded.")


async def seed_supplementary() -> None:
    """Additively seed supplementary lessons (idempotent by course slug).

    Safe to run on an already-seeded Learning Center: it only inserts courses
    whose slug is not present yet.
    """
    async with async_session_factory() as session:
        cat_result = await session.execute(select(LearningCategory))
        cat_by_code = {c.code: c for c in cat_result.scalars()}
        if not cat_by_code:
            print("No categories found — run the main seed first.")
            return

        existing_slugs = {
            c.slug for c in (await session.execute(select(Course))).scalars()
        }
        to_add = [s for s in SUPPLEMENTARY_LESSONS if s[2] not in existing_slugs]
        if not to_add:
            print("Supplementary lessons already seeded. Skipping.")
            return

        await _seed_supplementary_lessons(session, cat_by_code, to_add)
        await session.commit()

        lessons = len(list((await session.execute(select(Lesson))).scalars()))
        print(f"Supplementary lessons seeded. Total lessons now: {lessons}")


async def _run_all() -> None:
    await seed_learning()
    await seed_supplementary()


def main() -> None:
    asyncio.run(_run_all())


if __name__ == "__main__":
    main()
