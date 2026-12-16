"""Seed script — populates demo data per Part G volume table.

Idempotent: running twice produces the same counts.
Seed: 1 company, 3 departments, 12 managers, 40 employees, 15 templates, 12 modules.
"""

import asyncio
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models import (
    Company,
    Department,
    Employee,
    TrainingModule,
    TrainingQuestion,
    UserAccount,
)
from app.models.campaign_template import ApprovalStatus, CampaignTemplate, ScenarioType
from app.models.employee import ConsentStatus
from app.models.risk import (
    ConfidenceLevel,
    RiskDimension,
    RiskDimensionScore,
    RiskProfile,
    RiskScoreHistory,
    RiskTier,
)
from app.models.security_event import EventSource, EventType, SecurityEvent
from app.models.training import ModuleTopic, QuestionType
from app.models.user_account import UserRole
from app.risk.constants import DIMENSIONS, tier_for_score

settings = get_settings()
engine = create_async_engine(settings.database_url)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# Map a 0-100 score to its RiskTier enum value.
_SCORE_TO_TIER = {
    "Critical": RiskTier.CRITICAL,
    "High Risk": RiskTier.HIGH_RISK,
    "At Risk": RiskTier.AT_RISK,
    "Developing": RiskTier.DEVELOPING,
    "Aware": RiskTier.AWARE,
}


def _dimension_scores_for_profile(overall: int, rng: random.Random) -> dict[str, int]:
    """Derive plausible per-dimension scores around the overall score.

    Each dimension is the overall score +/- a small deterministic jitter,
    clamped to 0-100, so the dimension averages track the overall but vary.
    """
    out: dict[str, int] = {}
    for dim in DIMENSIONS:
        jitter = rng.randint(-18, 12)  # skew slightly downward (some weak spots)
        out[dim] = max(0, min(100, overall + jitter))
    return out


async def _seed_risk_data(
    session: AsyncSession, company_id: uuid.UUID, employee_ids: list[uuid.UUID]
) -> None:
    """Create demo risk profiles, behaviour events and score history.

    Distributes employees across risk tiers so tier distribution, dimension
    averages and the score-trend chart all have meaningful data. Uses a fixed
    seed for reproducibility.
    """
    rng = random.Random(20261211)  # deterministic demo data
    now = datetime.now(UTC)

    # Target tier distribution across scored employees (subset of 40).
    # Only employees with GRANTED consent get scored realistically.
    # Score bands chosen to hit each tier a few times.
    scored_employees = employee_ids[:30]  # first 30 (the consent-granted ones)
    # Overall scores spread across tiers: a few critical/high, rest mid/aware.
    overall_scores = [
        35, 42, 48, 55, 58,  # critical / high-risk band
        62, 66, 70, 72, 74,  # at-risk band
        76, 78, 80, 82, 84, 86, 88,  # developing band
        90, 92, 94, 96, 98, 91, 93,  # aware band
    ]
    # Pad/truncate to the number of scored employees.
    overall_scores = (overall_scores * 3)[: len(scored_employees)]

    profiles_created = 0
    for emp_id, overall in zip(scored_employees, overall_scores, strict=False):
        tier_name = tier_for_score(overall)
        tier = _SCORE_TO_TIER.get(tier_name, RiskTier.DEVELOPING)
        flagged = overall < 60  # critical + high-risk are flagged

        # Behaviour counters loosely tied to the score (worse score -> more risk).
        risk_factor = (100 - overall) / 100.0
        risky_clicks = int(risk_factor * rng.randint(3, 8))
        credential_submissions = int(risk_factor * rng.randint(0, 3))
        attachments_opened = int(risk_factor * rng.randint(0, 2))
        warnings_ignored = int(risk_factor * rng.randint(0, 4))
        threats_reported = int((1 - risk_factor) * rng.randint(1, 5))
        safe_decisions = int((1 - risk_factor) * rng.randint(2, 8))
        training_completed = rng.randint(0, 4)
        quiz_average = rng.randint(55, 100) if training_completed else None

        profile = RiskProfile(
            company_id=company_id,
            employee_id=emp_id,
            overall_score=overall,
            tier=tier,
            confidence=ConfidenceLevel.MEDIUM if overall else ConfidenceLevel.LOW,
            flagged=flagged,
            flag_reason=("Low overall score — repeated risky interactions" if flagged else None),
            campaigns_participated=rng.randint(1, 4),
            risky_clicks=risky_clicks,
            credential_submissions=credential_submissions,
            attachments_opened=attachments_opened,
            warnings_ignored=warnings_ignored,
            threats_reported=threats_reported,
            safe_decisions=safe_decisions,
            training_completed=training_completed,
            quiz_average=quiz_average,
            last_event_at=now - timedelta(days=rng.randint(0, 9)),
            last_calculated_at=now - timedelta(hours=rng.randint(1, 48)),
        )
        session.add(profile)
        profiles_created += 1

        # Per-dimension scores (9 per employee) — powers the org-wide
        # "Dimension averages" analytics (read from risk_dimension_scores).
        dim_scores = _dimension_scores_for_profile(overall, rng)
        dim_enum_by_value = {d.value: d for d in RiskDimension}
        for dim_key, dim_val in dim_scores.items():
            dim_enum = dim_enum_by_value.get(dim_key)
            if dim_enum is None:
                continue
            session.add(
                RiskDimensionScore(
                    company_id=company_id,
                    employee_id=emp_id,
                    dimension=dim_enum,
                    score=dim_val,
                    confidence=ConfidenceLevel.MEDIUM,
                    evidence_count=rng.randint(1, 6),
                    last_evidence_at=now - timedelta(days=rng.randint(0, 9)),
                    explanation_json={"source": "seeded demo data"},
                )
            )

        # A handful of behaviour events (drives event-based analytics + the
        # extension/security-events views).
        event_plan = (
            [(EventType.SENT, 1)]
            + [(EventType.OPENED, rng.randint(1, 3))]
            + ([(EventType.CLICKED, risky_clicks)] if risky_clicks else [])
            + (
                [(EventType.CREDENTIAL_FORM_SUBMITTED, credential_submissions)]
                if credential_submissions
                else []
            )
            + (
                [(EventType.ATTACHMENT_OPENED, attachments_opened)]
                if attachments_opened
                else []
            )
            + ([(EventType.WARNING_IGNORED, warnings_ignored)] if warnings_ignored else [])
            + ([(EventType.THREAT_REPORTED, threats_reported)] if threats_reported else [])
            + ([(EventType.SAFE_DECISION, safe_decisions)] if safe_decisions else [])
        )
        for event_type, count in event_plan:
            for _ in range(count):
                session.add(
                    SecurityEvent(
                        company_id=company_id,
                        employee_id=emp_id,
                        event_type=event_type,
                        event_source=(
                            EventSource.TRAINING_LINK
                            if event_type in (EventType.TRAINING_COMPLETED, EventType.QUIZ_PASSED)
                            else EventSource.SIMULATION_EMAIL
                        ),
                        occurred_at=now
                        - timedelta(days=rng.randint(0, 9), hours=rng.randint(0, 23)),
                        latency_ms=(
                            rng.randint(2000, 60000)
                            if event_type == EventType.CLICKED
                            else None
                        ),
                    )
                )

        # Score history: a few points over the last ~10 days for the trend chart.
        # (dim_scores already computed above for the dimension-score rows.)
        history_points = rng.randint(3, 8)
        for h in range(history_points):
            days_ago = 9 - h  # oldest -> newest
            # Trend: slightly lower in the past, converging to current overall.
            past_score = max(0, min(100, overall - rng.randint(0, 12)))
            session.add(
                RiskScoreHistory(
                    company_id=company_id,
                    employee_id=emp_id,
                    overall_score=past_score,
                    tier=_SCORE_TO_TIER.get(tier_for_score(past_score), RiskTier.DEVELOPING),
                    dimension_scores_json=dim_scores,
                    reason="Seeded demo history",
                    calculation_version="v1",
                    recorded_at=now - timedelta(days=days_ago, hours=rng.randint(0, 12)),
                )
            )

    await session.flush()
    print(f"  Risk data: {profiles_created} profiles + events + score history.")


async def seed() -> None:
    """Run the seed."""
    async with session_factory() as session:
        # Check if already seeded
        from sqlalchemy import func, select

        result = await session.execute(select(func.count()).select_from(Company))
        company_count = result.scalar() or 0
        if company_count > 0:
            print("Database already seeded. Skipping.")
            return

        print("Seeding database...")

        # 1 company
        company = Company(
            name="Acme Microfinance",
            slug="acme-microfinance",
            country="PK",
            timezone="Asia/Karachi",
            approved_email_domains_json=["acme.example"],
            risk_policy_json={"thresholds": {"critical": 40, "high": 60}},
            campaign_policy_json={"approval_required": True, "max_per_employee_per_days": 14},
            retention_days=365,
        )
        session.add(company)
        await session.flush()

        # 3 departments
        depts = []
        for name in ["Engineering", "Operations", "Finance"]:
            dept = Department(company_id=company.id, name=name, description=f"{name} department")
            session.add(dept)
            depts.append(dept)
        await session.flush()

        # 12 user_accounts (1 company_admin, 3 dept managers, 8 team managers)
        # Password: Demo1234! (real Argon2id hash)
        password_hash = (
            "$argon2id$v=19$m=65536,t=2,p=1$pZCggSCdlycj4Q4Xh4Wv4w$9b1IyUQ5kRi7EseJM8MnsOXo0ZOghG7R5x8bk8REzDk"
        )

        admin = UserAccount(
            company_id=company.id,
            department_id=depts[0].id,
            role=UserRole.COMPANY_ADMIN,
            name="Admin User",
            email="admin@acme.example",
            password_hash=password_hash,
            active=True,
        )
        session.add(admin)

        dept_managers = []
        for i, dept in enumerate(depts):
            mgr = UserAccount(
                company_id=company.id,
                department_id=dept.id,
                role=UserRole.DEPARTMENT_MANAGER,
                name=f"Dept Manager {i+1}",
                email=f"deptmgr{i+1}@acme.example",
                password_hash=password_hash,
                active=True,
            )
            session.add(mgr)
            dept_managers.append(mgr)

        team_managers = []
        for i in range(8):
            dept = depts[i % 3]
            mgr = UserAccount(
                company_id=company.id,
                department_id=dept.id,
                role=UserRole.TEAM_MANAGER,
                name=f"Team Manager {i+1}",
                email=f"teammgr{i+1}@acme.example",
                password_hash=password_hash,
                active=True,
            )
            session.add(mgr)
            team_managers.append(mgr)

        await session.flush()

        # 40 employees (30 granted, 6 pending, 4 revoked consent)
        from app.models.identity import User, UserStatus

        consent_dist = (
            [ConsentStatus.GRANTED] * 30 + [ConsentStatus.PENDING] * 6 + [ConsentStatus.REVOKED] * 4
        )
        employee_ids: list[uuid.UUID] = []
        now_utc = datetime.now(UTC)
        for i in range(40):
            dept = depts[i % 3]
            mgr = team_managers[i % 8]
            uid = uuid.uuid4()
            email_addr = f"employee{i+1}@acme.example"
            # Create matching global User first so employees.user_id FK resolves.
            session.add(
                User(
                    id=uid,
                    email=email_addr,
                    email_lower=email_addr,
                    display_name=f"Employee {i+1}",
                    password_hash=password_hash,
                    status=UserStatus.ACTIVE,
                    email_verified_at=now_utc,
                )
            )
            await session.flush()

            acct = UserAccount(
                id=uid,
                company_id=company.id,
                department_id=dept.id,
                role=UserRole.EMPLOYEE,
                name=f"Employee {i+1}",
                email=email_addr,
                password_hash=password_hash,
                active=True,
            )
            session.add(acct)

            emp = Employee(
                id=uuid.uuid4(),  # explicit so the id is available before flush
                company_id=company.id,
                department_id=dept.id,
                manager_id=mgr.id,
                name=f"Employee {i+1}",
                email=email_addr,
                employee_code=f"EMP{i+1:04d}",
                job_title="Staff",
                active=True,
                consent_status=consent_dist[i],
                user_id=uid,
            )
            session.add(emp)
            employee_ids.append(emp.id)

        await session.flush()

        # 15 campaign_templates (cover all 8 scenario_types)
        # Realistic bodies use {{TRACKING_URL}} — the delivery task replaces it
        # with the per-recipient tracking link.
        scenario_bodies: dict[ScenarioType, dict] = {
            ScenarioType.CREDENTIAL_HARVEST: {
                "subject": "Action required: your mailbox storage is full",
                "body": (
                    "<p>Hi,</p>"
                    "<p>Your mailbox has reached <strong>98% of its storage quota</strong>. "
                    "Until you free up space, you will not be able to send or receive email.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">"
                    "Verify your account to increase storage</a></p>"
                    "<p>This expires in 24 hours.</p>"
                ),
                "flags": [
                    "Urgency (24h deadline)",
                    "Unexpected storage scare",
                    "Link asks for account verification",
                ],
                "summary": "Trains employees to recognise storage-quota credential phishing.",
            },
            ScenarioType.MALICIOUS_LINK: {
                "subject": "Q4 bonus statement is ready",
                "body": (
                    "<p>Hi,</p>"
                    "<p>Your Q4 performance bonus statement has been prepared. "
                    "Please review and confirm receipt.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">View my statement</a></p>"
                ),
                "flags": ["Financial lure", "Unexpected attachment-style link", "Generic greeting"],
                "summary": "Trains employees to scrutinise financial-incentive links.",
            },
            ScenarioType.INERT_ATTACHMENT: {
                "subject": "Invoice #4482 — payment overdue",
                "body": (
                    "<p>Hello,</p>"
                    "<p>Attached is invoice <strong>#4482</strong> for services "
                    "rendered last quarter. "
                    "Payment is overdue; please settle within 5 business days.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">Download invoice</a></p>"
                ),
                "flags": ["Invoice lure", "Pressure (overdue)", "Unexpected document"],
                "summary": "Trains employees to treat unexpected invoices with caution.",
            },
            ScenarioType.QR_CODE: {
                "subject": "Parking fine appeal — scan to respond",
                "body": (
                    "<p>Dear driver,</p>"
                    "<p>A parking violation was recorded on your vehicle. "
                    "To appeal, scan the QR code below within 48 hours.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">Open appeal form</a></p>"
                ),
                "flags": ["QR-code channel shift", "Fine pressure", "Short deadline"],
                "summary": "Trains employees to be wary of QR-based phishing.",
            },
            ScenarioType.BUSINESS_EMAIL_COMPROMISE: {
                "subject": "Urgent: wire transfer needed before 3pm",
                "body": (
                    "<p>Hi, I'm stuck in a client meeting and can't talk.</p>"
                    "<p>We need to release a payment of <strong>$12,400</strong> to a new vendor "
                    "before 3pm today. Please approve and confirm once done.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">View payment request</a></p>"
                ),
                "flags": ["CEO-fraud urgency", "New-vendor payment", "Authority pressure"],
                "summary": "Trains employees to verify unusual payment requests out-of-band.",
            },
            ScenarioType.BANKING_SCAM: {
                "subject": "Unusual sign-in to your bank account blocked",
                "body": (
                    "<p>Security alert</p>"
                    "<p>We blocked a sign-in to your online banking from an unrecognized device "
                    "in a different country.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">Secure my account now</a></p>"
                ),
                "flags": ["Bank scare", "Device-location alarm", 'Click "now" pressure'],
                "summary": "Trains employees to recognise bank-impersonation alerts.",
            },
            ScenarioType.OTP_SCAM: {
                "subject": "Verify your account to keep active",
                "body": (
                    "<p>Hi,</p>"
                    "<p>We noticed unusual activity. Enter the code we just sent you "
                    "to verify your account and keep it active.</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">Enter verification code</a></p>"
                ),
                "flags": ["OTP harvesting", 'Keep-active threat', "Vague 'unusual activity'"],
                "summary": "Trains employees never to share one-time codes.",
            },
            ScenarioType.SOCIAL_MEDIA_SCAM: {
                "subject": "Someone tagged you in a post",
                "body": (
                    "<p>Hey! A friend tagged you in a viral post.</p>"
                    "<p>See what everyone is saying:</p>"
                    "<p><a href=\"{{TRACKING_URL}}\">View the post</a></p>"
                ),
                "flags": ["Social curiosity bait", "Unknown sender tag", "Shortened lure"],
                "summary": "Trains employees to resist social-media curiosity phishing.",
            },
        }

        scenarios = list(ScenarioType)
        for i in range(15):
            scenario = scenarios[i % len(scenarios)]
            spec = scenario_bodies[scenario]
            tmpl = CampaignTemplate(
                company_id=company.id,
                name=f"Template {i+1}: {scenario.value.replace('_', ' ').title()}",
                scenario_type=scenario,
                attack_vector="email",
                difficulty=(i % 5) + 1,
                subject=spec["subject"],
                body_html=spec["body"],
                body_text=spec["body"]
                .replace('<a href="{{TRACKING_URL}}">', "")
                .replace("</a>", ""),
                display_link_text="Click here",
                red_flags_json=spec["flags"],
                weakness_tags_json=["urgency", "authority"],
                educational_summary=spec["summary"],
                llm_generated=False,
                approval_status=ApprovalStatus.APPROVED,
                created_by=admin.id,
            )
            session.add(tmpl)

        await session.flush()

        # 12 training modules + curated questions each
        from scripts.training_content import lesson_for, questions_for

        topics = list(ModuleTopic)
        for i, topic in enumerate(topics):
            lesson_md = lesson_for(topic) or (
                f"# {topic.value.replace('_', ' ').title()}\n\nTraining content."
            )
            module = TrainingModule(
                company_id=company.id,
                title=f"Module {i+1}: {topic.value.replace('_', ' ').title()}",
                slug=f"module-{i+1}-{topic.value}",
                topic=topic,
                difficulty=(i % 5) + 1,
                estimated_minutes=10,
                learning_objectives_json=["Understand the topic", "Recognise risks"],
                content_md=lesson_md,
                interactive_scenario_json=None,
                passing_score=80,
                active=True,
                llm_generated=False,
            )
            session.add(module)
            await session.flush()

            # Curated questions per module (fall back to a sensible default
            # only if a topic has no curated content).
            curated = questions_for(topic)
            for q_idx, q in enumerate(curated):
                question = TrainingQuestion(
                    company_id=company.id,
                    module_id=module.id,
                    question_type=QuestionType.MULTIPLE_CHOICE,
                    prompt=q["prompt"],
                    options_json=q["options"],
                    correct_answer_json={
                        "index": q["correct"],
                        "answer": q["options"][q["correct"]],
                    },
                    explanation=q["explanation"],
                    difficulty=(q_idx % 5) + 1,
                )
                session.add(question)

        # --- Demo risk data -------------------------------------------------
        # Generate realistic risk profiles + behaviour events + score history
        # for a subset of employees so the analytics dashboards are meaningful
        # on first login. Scores are distributed across tiers; dimension scores
        # are derived consistently from the event mix. This is demo seed data,
        # not produced by the live risk engine (which recomputes on real events).
        await _seed_risk_data(session, company.id, employee_ids)

        # Ingest the RAG knowledge base so the Security Assistant can answer
        # out of the box (policies/ → policy, training/ → training, faq/ → faq).
        # Without this the assistant's KB retrieval is empty and it always refuses.
        from app.rag.ingest import ingest_directory

        kb_dir = Path(__file__).parent.parent / "data" / "kb"
        if kb_dir.exists():
            try:
                kb_results = await ingest_directory(session, company.id, kb_dir)
                print(f"KB ingested: {kb_results}")
            except Exception as exc:  # seeding must not hard-fail on KB
                print(f"WARNING: KB ingestion skipped: {exc}")

        await session.commit()
        print(
            "Seed complete: 1 company, 3 depts, 12 mgrs, 40 employees, "
            "15 templates, 12 modules, demo risk profiles, KB ingested."
        )


if __name__ == "__main__":
    asyncio.run(seed())
