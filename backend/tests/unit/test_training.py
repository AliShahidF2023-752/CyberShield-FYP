"""Unit tests for the M11 assignment engine + quiz scoring."""

from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.training import (
    AssignmentStatus,
    ModuleTopic,
    QuestionType,
    TrainingAssignment,
    TrainingAttempt,
    TrainingModule,
    TrainingQuestion,
)
from app.services.assignment import (
    DEFAULT_DUE_DAYS,
    MAX_OPEN_ASSIGNMENTS,
    TIER_DUE_DAYS,
    AssignmentEngine,
)
from app.services.training import QuizScoringService

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


class TestAssignmentMapping:
    """Dimension → topic mapping (spec M11 contract)."""

    def test_credential_hygiene_maps(self):
        from app.services.assignment import DIMENSION_TO_TOPIC

        assert DIMENSION_TO_TOPIC["credential_hygiene"] == ModuleTopic.CREDENTIAL_HYGIENE

    def test_link_verification_maps(self):
        from app.services.assignment import DIMENSION_TO_TOPIC

        assert DIMENSION_TO_TOPIC["link_verification"] == ModuleTopic.PHISHING_LINK_RECOGNITION

    def test_training_engagement_no_mapping(self):
        from app.services.assignment import DIMENSION_TO_TOPIC

        assert "training_engagement" not in DIMENSION_TO_TOPIC

    def test_tier_due_days(self):
        assert TIER_DUE_DAYS["Critical"] == 7
        assert TIER_DUE_DAYS["High Risk"] == 14
        assert DEFAULT_DUE_DAYS == 30

    def test_max_open(self):
        assert MAX_OPEN_ASSIGNMENTS == 3


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def training_setup(session: AsyncSession):
    """Company + employee + modules with questions."""
    for model in (
        TrainingAttempt,
        TrainingAssignment,
        TrainingQuestion,
        TrainingModule,
        Employee,
        Department,
        Company,
    ):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Training Test Org",
        slug="training-test-org",
        country="PK",
        timezone="Asia/Karachi",
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="HR", active=True)
    session.add(dept)
    await session.flush()

    employee = Employee(
        company_id=company.id,
        department_id=dept.id,
        name="Trainee",
        email="trainee@train.test",
        consent_status=ConsentStatus.GRANTED,
        active=True,
    )
    session.add(employee)
    await session.flush()

    # Module: Credential Hygiene
    mod_ch = TrainingModule(
        company_id=company.id,
        title="Credential Hygiene",
        slug="credential-hygiene",
        topic=ModuleTopic.CREDENTIAL_HYGIENE,
        difficulty=2,
        estimated_minutes=10,
        learning_objectives_json=["Recognize credential phishing"],
        content_md="# Credential Hygiene\n\nNever enter credentials on suspicious pages.",
        passing_score=80,
        active=True,
    )
    session.add(mod_ch)
    await session.flush()

    # Module: Phishing Link Recognition
    mod_link = TrainingModule(
        company_id=company.id,
        title="Phishing Link Recognition",
        slug="phishing-link-recognition",
        topic=ModuleTopic.PHISHING_LINK_RECOGNITION,
        difficulty=3,
        estimated_minutes=15,
        learning_objectives_json=["Spot suspicious URLs"],
        content_md="# Link Recognition\n\nCheck the domain carefully.",
        passing_score=80,
        active=True,
    )
    session.add(mod_link)
    await session.flush()

    # Questions for Credential Hygiene module (5 questions)
    for i in range(5):
        q = TrainingQuestion(
            company_id=company.id,
            module_id=mod_ch.id,
            question_type=QuestionType.TRUE_FALSE,
            prompt=f"Question {i+1}: Should you enter credentials on a suspicious page?",
            options_json=["True", "False"],
            correct_answer_json={"answer": False},
            explanation="Never enter credentials on suspicious pages.",
            difficulty=2,
        )
        session.add(q)

    await session.commit()

    return {
        "company": company,
        "employee": employee,
        "module_ch": mod_ch,
        "module_link": mod_link,
    }


class TestAssignmentEngine:
    """US-22: auto-assignment rules."""

    @pytest.mark.asyncio
    async def test_credential_dimension_assigns(self, session: AsyncSession, training_setup):
        """credential_hygiene → Credential Hygiene module assigned."""
        engine = AssignmentEngine(session)
        decision = await engine.decide(
            training_setup["employee"].id,
            "credential_hygiene",
            "High Risk",
        )

        assert decision.should_assign is True
        assert decision.topic == ModuleTopic.CREDENTIAL_HYGIENE
        assert decision.module_id == training_setup["module_ch"].id

    @pytest.mark.asyncio
    async def test_module_selection_is_tenant_scoped(self, session: AsyncSession, training_setup):
        """A cheaper module in another company must never be selected."""
        other_company = Company(
            name="Other Training Org",
            slug="other-training-org",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(other_company)
        await session.flush()
        session.add(
            TrainingModule(
                company_id=other_company.id,
                title="Foreign Credential Hygiene",
                slug="foreign-credential-hygiene",
                topic=ModuleTopic.CREDENTIAL_HYGIENE,
                difficulty=1,
                estimated_minutes=5,
                learning_objectives_json=[],
                content_md="# Foreign module",
                passing_score=80,
                active=True,
            )
        )
        await session.commit()

        decision = await AssignmentEngine(session).decide(
            training_setup["employee"].id,
            "credential_hygiene",
            "High Risk",
        )

        assert decision.module_id == training_setup["module_ch"].id

    @pytest.mark.asyncio
    async def test_training_engagement_no_assign(self, session: AsyncSession, training_setup):
        """training_engagement → no auto-assign (spec: none)."""
        engine = AssignmentEngine(session)
        decision = await engine.decide(
            training_setup["employee"].id,
            "training_engagement",
            "Critical",
        )

        assert decision.should_assign is False
        assert "No training module mapped" in (decision.reason or "")

    @pytest.mark.asyncio
    async def test_due_date_by_tier(self, session: AsyncSession, training_setup):
        """Critical → 7d, High Risk → 14d, else 30d (US-22 AC1)."""
        engine = AssignmentEngine(session)

        d_crit = await engine.decide(
            training_setup["employee"].id, "credential_hygiene", "Critical"
        )
        assert d_crit.due_days == 7
        assert d_crit.priority == 1

        d_high = await engine.decide(
            training_setup["employee"].id, "credential_hygiene", "High Risk"
        )
        assert d_high.due_days == 14
        assert d_high.priority == 2

        d_other = await engine.decide(
            training_setup["employee"].id, "credential_hygiene", "At Risk"
        )
        assert d_other.due_days == 30
        assert d_other.priority == 3

    @pytest.mark.asyncio
    async def test_duplicate_blocked(self, session: AsyncSession, training_setup):
        """Same employee + module, active assignment → blocked (US-22 AC2)."""
        emp_id = training_setup["employee"].id
        mod_id = training_setup["module_ch"].id

        # Create an existing assignment
        existing = TrainingAssignment(
            company_id=training_setup["company"].id,
            employee_id=emp_id,
            module_id=mod_id,
            status=AssignmentStatus.ASSIGNED,
            assigned_at=datetime.now(UTC),
        )
        session.add(existing)
        await session.commit()

        engine = AssignmentEngine(session)
        decision = await engine.decide(emp_id, "credential_hygiene", "High Risk")

        assert decision.should_assign is False
        assert "Active assignment already exists" in (decision.reason or "")

    @pytest.mark.asyncio
    async def test_max_open_queued(self, session: AsyncSession, training_setup):
        """When max open reached, decision is queued (US-22 AC2)."""
        emp_id = training_setup["employee"].id
        company_id = training_setup["company"].id

        # Create 3 existing assignments using OTHER modules (not credential_hygiene)
        # so the duplicate check doesn't fire — only the max-open check should.
        other_mod = TrainingModule(
            company_id=company_id,
            title="Attachment Safety",
            slug="attachment-safety-test",
            topic=ModuleTopic.ATTACHMENT_SAFETY,
            difficulty=3,
            estimated_minutes=10,
            learning_objectives_json=[],
            content_md="# Attachment Safety",
            passing_score=80,
            active=True,
        )
        session.add(other_mod)
        await session.flush()

        other_mod2 = TrainingModule(
            company_id=company_id,
            title="Warning Compliance",
            slug="warning-compliance-test",
            topic=ModuleTopic.WARNING_COMPLIANCE,
            difficulty=3,
            estimated_minutes=10,
            learning_objectives_json=[],
            content_md="# Warning Compliance",
            passing_score=80,
            active=True,
        )
        session.add(other_mod2)
        await session.flush()

        other_mod3 = TrainingModule(
            company_id=company_id,
            title="Reporting Culture",
            slug="reporting-culture-test",
            topic=ModuleTopic.REPORTING_CULTURE,
            difficulty=3,
            estimated_minutes=10,
            learning_objectives_json=[],
            content_md="# Reporting Culture",
            passing_score=80,
            active=True,
        )
        session.add(other_mod3)
        await session.flush()

        for mod in (other_mod, other_mod2, other_mod3):
            a = TrainingAssignment(
                company_id=company_id,
                employee_id=emp_id,
                module_id=mod.id,
                status=AssignmentStatus.ASSIGNED,
                assigned_at=datetime.now(UTC),
            )
            session.add(a)
        await session.commit()

        engine = AssignmentEngine(session)
        decision = await engine.decide(emp_id, "credential_hygiene", "High Risk")

        # Max open (3) reached → queued behind urgent
        assert decision.should_assign is True
        assert decision.queued is True
        assert decision.reason == "queued_behind_urgent"

    @pytest.mark.asyncio
    async def test_auto_assign_queues_without_token_then_promotes(
        self, session: AsyncSession, training_setup
    ):
        """Capped work is inert until a completed assignment frees a slot."""
        emp_id = training_setup["employee"].id
        company_id = training_setup["company"].id
        modules = [
            TrainingModule(
                company_id=company_id,
                title=f"Capacity module {i}",
                slug=f"capacity-module-{i}",
                topic=topic,
                difficulty=3,
                estimated_minutes=10,
                learning_objectives_json=[],
                content_md="# Capacity",
                passing_score=80,
                active=True,
            )
            for i, topic in enumerate(
                (
                    ModuleTopic.ATTACHMENT_SAFETY,
                    ModuleTopic.WARNING_COMPLIANCE,
                    ModuleTopic.REPORTING_CULTURE,
                )
            )
        ]
        session.add_all(modules)
        await session.flush()
        open_assignments = [
            TrainingAssignment(
                company_id=company_id,
                employee_id=emp_id,
                module_id=module.id,
                status=AssignmentStatus.ASSIGNED,
                assigned_at=datetime.now(UTC),
            )
            for module in modules
        ]
        session.add_all(open_assignments)
        await session.commit()

        engine = AssignmentEngine(session)
        created = await engine.auto_assign(emp_id, "credential_hygiene", "High Risk")
        assert created is not None
        queued, raw = created
        assert queued.status == AssignmentStatus.QUEUED
        assert raw is None
        assert queued.assignment_token_hash is None

        open_assignments[0].status = AssignmentStatus.COMPLETED
        promoted = await engine.promote_queued(emp_id)
        assert len(promoted) == 1
        promoted_assignment, promoted_raw = promoted[0]
        assert promoted_assignment.id == queued.id
        assert promoted_assignment.status == AssignmentStatus.ASSIGNED
        assert promoted_raw
        assert promoted_assignment.assignment_token_hash is not None


class TestQuizScoring:
    """UC-24: server-side quiz scoring."""

    @pytest.mark.asyncio
    async def test_all_correct_passes(self, session: AsyncSession, training_setup):
        """5/5 correct → score 100, passed."""
        emp_id = training_setup["employee"].id
        mod_id = training_setup["module_ch"].id

        assignment = TrainingAssignment(
            company_id=training_setup["company"].id,
            employee_id=emp_id,
            module_id=mod_id,
            status=AssignmentStatus.IN_PROGRESS,
            assigned_at=datetime.now(UTC),
        )
        session.add(assignment)
        await session.commit()

        # Get question IDs and correct answers
        from sqlalchemy import select

        questions = (
            (
                await session.execute(
                    select(TrainingQuestion).where(TrainingQuestion.module_id == mod_id)
                )
            )
            .scalars()
            .all()
        )

        answers = {str(q.id): "false" for q in questions}  # correct is False

        service = QuizScoringService(session)
        result = await service.score_attempt(assignment.id, answers)

        assert result["score"] == 100
        assert result["passed"] is True
        assert result["correct_count"] == 5

    @pytest.mark.asyncio
    async def test_partial_fail_below_passing(self, session: AsyncSession, training_setup):
        """3/5 correct → score 60, failed (passing 80)."""
        emp_id = training_setup["employee"].id
        mod_id = training_setup["module_ch"].id

        assignment = TrainingAssignment(
            company_id=training_setup["company"].id,
            employee_id=emp_id,
            module_id=mod_id,
            status=AssignmentStatus.IN_PROGRESS,
            assigned_at=datetime.now(UTC),
        )
        session.add(assignment)
        await session.commit()

        from sqlalchemy import select

        questions = (
            (
                await session.execute(
                    select(TrainingQuestion).where(TrainingQuestion.module_id == mod_id)
                )
            )
            .scalars()
            .all()
        )

        # Answer 3 correct (false), 2 wrong (true)
        answers = {}
        for i, q in enumerate(questions):
            answers[str(q.id)] = "false" if i < 3 else "true"

        service = QuizScoringService(session)
        result = await service.score_attempt(assignment.id, answers)

        assert result["score"] == 60
        assert result["passed"] is False
        assert result["correct_count"] == 3

    @pytest.mark.asyncio
    async def test_best_score_kept(self, session: AsyncSession, training_setup):
        """Fail then pass → best_score is the pass."""
        emp_id = training_setup["employee"].id
        mod_id = training_setup["module_ch"].id

        assignment = TrainingAssignment(
            company_id=training_setup["company"].id,
            employee_id=emp_id,
            module_id=mod_id,
            status=AssignmentStatus.IN_PROGRESS,
            assigned_at=datetime.now(UTC),
        )
        session.add(assignment)
        await session.commit()

        from sqlalchemy import select

        questions = (
            (
                await session.execute(
                    select(TrainingQuestion).where(TrainingQuestion.module_id == mod_id)
                )
            )
            .scalars()
            .all()
        )

        service = QuizScoringService(session)

        # Attempt 1: all wrong → 0
        answers_fail = {str(q.id): "true" for q in questions}
        r1 = await service.score_attempt(assignment.id, answers_fail)
        assert r1["score"] == 0
        assert r1["passed"] is False

        # Attempt 2: all correct → 100
        answers_pass = {str(q.id): "false" for q in questions}
        r2 = await service.score_attempt(assignment.id, answers_pass)
        assert r2["score"] == 100
        assert r2["passed"] is True
        assert r2["best_score"] == 100

        # Assignment completed
        await session.refresh(assignment)
        assert assignment.status == AssignmentStatus.COMPLETED
        assert assignment.best_score == 100
        assert assignment.attempt_count == 2

    @pytest.mark.asyncio
    async def test_attempts_append_only(self, session: AsyncSession, training_setup):
        """Each attempt creates a new row (never updates)."""
        emp_id = training_setup["employee"].id
        mod_id = training_setup["module_ch"].id

        assignment = TrainingAssignment(
            company_id=training_setup["company"].id,
            employee_id=emp_id,
            module_id=mod_id,
            status=AssignmentStatus.IN_PROGRESS,
            assigned_at=datetime.now(UTC),
        )
        session.add(assignment)
        await session.commit()

        from sqlalchemy import func, select

        questions = (
            (
                await session.execute(
                    select(TrainingQuestion).where(TrainingQuestion.module_id == mod_id)
                )
            )
            .scalars()
            .all()
        )

        service = QuizScoringService(session)
        answers = {str(q.id): "false" for q in questions}

        await service.score_attempt(assignment.id, answers)
        await session.commit()
        await service.score_attempt(assignment.id, answers)
        await session.commit()

        count = (
            await session.execute(
                select(func.count(TrainingAttempt.id)).where(
                    TrainingAttempt.assignment_id == assignment.id
                )
            )
        ).scalar()
        assert count == 2
