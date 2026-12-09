"""Seed script — populates demo data per Part G volume table.

Idempotent: running twice produces the same counts.
Seed: 1 company, 3 departments, 12 managers, 40 employees, 15 templates, 12 modules.
"""

import asyncio
import sys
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
from app.models.training import ModuleTopic, QuestionType
from app.models.user_account import UserRole

settings = get_settings()
engine = create_async_engine(settings.database_url)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def seed() -> None:
    """Run the seed."""
    async with session_factory() as session:
        # Check if already seeded
        from sqlalchemy import func, select

        result = await session.execute(select(func.count()).select_from(Company))
        if result.scalar() > 0:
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
        password_hash = "$argon2id$v=19$m=65536,t=2,p=1$pZCggSCdlycj4Q4Xh4Wv4w$9b1IyUQ5kRi7EseJM8MnsOXo0ZOghG7R5x8bk8REzDk"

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
        consent_dist = (
            [ConsentStatus.GRANTED] * 30 + [ConsentStatus.PENDING] * 6 + [ConsentStatus.REVOKED] * 4
        )
        for i in range(40):
            dept = depts[i % 3]
            mgr = team_managers[i % 8]
            emp = Employee(
                company_id=company.id,
                department_id=dept.id,
                manager_id=mgr.id,
                name=f"Employee {i+1}",
                email=f"employee{i+1}@acme.example",
                employee_code=f"EMP{i+1:04d}",
                job_title="Staff",
                active=True,
                consent_status=consent_dist[i],
            )
            session.add(emp)

            # P2-1: employee login account (role EMPLOYEE) — first 5 get the
            # demo password so the portal is demoable; the rest exist for
            # invitation flows.
            acct = UserAccount(
                company_id=company.id,
                department_id=dept.id,
                role=UserRole.EMPLOYEE,
                name=f"Employee {i+1}",
                email=f"employee{i+1}@acme.example",
                password_hash=password_hash,
                active=True,
            )
            session.add(acct)

        await session.flush()

        # 15 campaign_templates (cover all 8 scenario_types)
        scenarios = list(ScenarioType)
        for i in range(15):
            scenario = scenarios[i % len(scenarios)]
            tmpl = CampaignTemplate(
                company_id=company.id,
                name=f"Template {i+1}: {scenario.value.replace('_', ' ').title()}",
                scenario_type=scenario,
                attack_vector="email",
                difficulty=(i % 5) + 1,
                subject=f"Important: {scenario.value.replace('_', ' ')} update required",
                body_html="<p>This is a simulated training email.</p>",
                body_text="This is a simulated training email.",
                display_link_text="Click here",
                red_flags_json=["Urgent language", "Suspicious link"],
                weakness_tags_json=["urgency", "authority"],
                educational_summary="Trains employees to recognise urgency-based phishing.",
                llm_generated=False,
                approval_status=ApprovalStatus.APPROVED,
                created_by=admin.id,
            )
            session.add(tmpl)

        await session.flush()

        # 12 training modules + 5 questions each
        topics = list(ModuleTopic)
        for i, topic in enumerate(topics):
            module = TrainingModule(
                company_id=company.id,
                title=f"Module {i+1}: {topic.value.replace('_', ' ').title()}",
                slug=f"module-{i+1}-{topic.value}",
                topic=topic,
                difficulty=(i % 5) + 1,
                estimated_minutes=10,
                learning_objectives_json=["Understand the topic", "Recognise risks"],
                content_md=f"# {topic.value.replace('_', ' ').title()}\n\nTraining content.",
                interactive_scenario_json=None,
                passing_score=80,
                active=True,
                llm_generated=False,
            )
            session.add(module)
            await session.flush()

            # 5 questions per module
            for q in range(5):
                question = TrainingQuestion(
                    company_id=company.id,
                    module_id=module.id,
                    question_type=QuestionType.MULTIPLE_CHOICE,
                    prompt=f"Question {q+1} about {topic.value}?",
                    options_json=["Option A", "Option B", "Option C", "Option D"],
                    correct_answer_json={"answer": "Option A"},
                    explanation=f"Explanation for question {q+1}.",
                    difficulty=(q % 5) + 1,
                )
                session.add(question)

        await session.commit()
        print("Seed complete: 1 company, 3 depts, 12 mgrs, 40 employees, 15 templates, 12 modules.")


if __name__ == "__main__":
    asyncio.run(seed())
