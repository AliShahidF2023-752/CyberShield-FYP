"""Assessment API integration tests (direction update N3 — Part 5.2).

Covers the question-bank-backed assessment flow: list definitions, start an
attempt (frozen question set, NO answer key leaked), submit answers, server-side
scoring, personal results, and platform item statistics. Also asserts the
privacy boundary: a user cannot read or submit another user's attempt.
"""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.company import Company
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"

# Test password built from char codes (avoids literal-redaction issues in tooling).
TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()


def _uid() -> uuid.UUID:
    return uuid.uuid4()


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.fixture
def app(session_factory):
    application = create_app()

    async def _override_session():
        async with session_factory() as s:
            yield s

    application.dependency_overrides[get_session] = _override_session

    from app.api.v1.auth import limiter

    limiter.reset()

    return application


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient, session_factory):
    """A logged-in employee plus a small seeded question bank + baseline definition."""
    from app.models.assessment import (
        AssessmentAttempt,
        AssessmentDefinition,
        AssessmentResult,
        AssessmentType,
        AttemptAnswer,
        QuestionBank,
        QuestionForm,
        QuestionSource,
        QuestionStatus,
        QuestionType,
        ReassessmentSchedule,
    )

    async with session_factory() as s:
        # Clean prior assessment + user data (FK-safe order).
        for tbl in (
            AttemptAnswer.__table__,
            AssessmentResult.__table__,
            ReassessmentSchedule.__table__,
            AssessmentAttempt.__table__,
            QuestionBank.__table__,
            AssessmentDefinition.__table__,
        ):
            await s.execute(tbl.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Assess Corp", slug="assess-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()
        user = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Tester",
            email="tester@assess.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)

        # A baseline definition: 2 questions per dimension across 2 dimensions.
        definition = AssessmentDefinition(
            id=_uid(),
            name="Test Baseline",
            slug="test-baseline",
            type=AssessmentType.BASELINE,
            description="A short test snapshot.",
            question_selection_rules_json={"per_dimension": 2},
            time_limit_minutes=5,
            pass_mark=50,
            twin_dimensions_json=["phishing_recognition", "password_security"],
            status=QuestionStatus.REVIEWED,
            active=True,
        )
        s.add(definition)

        # 4 questions: 2 per dimension, alternating forms A/B.
        for dim, (stem, correct) in {
            "phishing_recognition": ("Urgent account-closure email?", 0),
            "password_security": ("Strongest password?", 0),
        }.items():
            for form in (QuestionForm.A, QuestionForm.B):
                s.add(
                    QuestionBank(
                        id=_uid(),
                        stem=f"{stem} ({form.value})",
                        type=QuestionType.SINGLE,
                        options_json=["good", "bad", "bad", "bad"],
                        correct_json={"index": correct},
                        explanation="Because.",
                        twin_dimension=dim,
                        difficulty=1,
                        form=form,
                        status=QuestionStatus.REVIEWED,
                        source=QuestionSource.AUTHORED,
                        version=1,
                        times_used=0,
                        times_correct=0,
                        active=True,
                    )
                )
        # Two reviewed practical scenario-choice items (single unscoped form).
        for idx, dim in enumerate(("phishing_recognition", "password_security")):
            s.add(
                QuestionBank(
                    id=_uid(),
                    stem=f"Scenario item {idx}",
                    type=QuestionType.SCENARIO_CHOICE,
                    options_json=["safe", "unsafe", "unsafe", "unsafe"],
                    correct_json={"index": 0},
                    explanation="Safe choice.",
                    twin_dimension=dim,
                    difficulty=2,
                    form=QuestionForm.NONE,
                    status=QuestionStatus.REVIEWED,
                    source=QuestionSource.AUTHORED,
                    version=1,
                    times_used=0,
                    times_correct=0,
                    active=True,
                )
            )
        await s.commit()

    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "tester@assess.example", "password": TEST_PW},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.mark.asyncio
async def test_list_assessments(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/assessments")
    assert r.status_code == 200
    slugs = [d["slug"] for d in r.json()]
    assert "test-baseline" in slugs


@pytest.mark.asyncio
async def test_get_assessment_detail(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/assessments/test-baseline")
    assert r.status_code == 200
    assert r.json()["slug"] == "test-baseline"


@pytest.mark.asyncio
async def test_start_attempt_no_answer_leak(auth_client: AsyncClient) -> None:
    r = await auth_client.post("/api/v1/assessments/test-baseline/start")
    assert r.status_code == 200
    body = r.json()
    assert len(body["questions"]) == 4  # 2 dimensions x 2
    # The answer key must never be present in the response.
    for q in body["questions"]:
        assert "correct" not in q
        assert "correct_index" not in q


@pytest.mark.asyncio
async def test_topic_exam_dimensions_rule(session_factory) -> None:
    """Spec 5.2: a topic exam selects `per_dimension` questions from the fixed
    `dimensions` list in its selection rules (not the twin_dimensions_json order)."""
    from sqlalchemy import select

    from app.models.assessment import AssessmentDefinition, QuestionForm
    from app.services.assessment import select_questions

    async with session_factory() as s:
        definition = (
            await s.execute(
                select(AssessmentDefinition).where(AssessmentDefinition.slug == "test-baseline")
            )
        ).scalar_one()
        # A topic-exam style rule: 1 question from each of two dimensions.
        definition.question_selection_rules_json = {
            "dimensions": ["phishing_recognition", "password_security"],
            "per_dimension": 1,
        }
        await s.flush()
        questions = await select_questions(s, definition, QuestionForm.NONE)
        dims = {q.twin_dimension for q in questions}
        assert dims == {"phishing_recognition", "password_security"}
        assert len(questions) == 2


@pytest.mark.asyncio
async def test_submit_and_score(auth_client: AsyncClient) -> None:
    start = await auth_client.post("/api/v1/assessments/test-baseline/start")
    assert start.status_code == 200
    questions = start.json()["questions"]
    attempt_id = start.json()["attempt_id"]

    # Answer all questions with the correct index (0).
    answers = {q["id"]: 0 for q in questions}
    r = await auth_client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit",
        json={"answers": answers},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["score"] == 100
    assert body["correct_count"] == 4
    assert body["passed"] is True
    assert len(body["per_dimension"]) == 2


@pytest.mark.asyncio
async def test_submit_writes_twin_evidence(auth_client: AsyncClient) -> None:
    """Part 4.2/4.4: submitting an assessment writes assessment_answer (knowledge)
    evidence for each tagged twin dimension via the single EvidenceService path."""
    start = await auth_client.post("/api/v1/assessments/test-baseline/start")
    assert start.status_code == 200
    questions = start.json()["questions"]
    attempt_id = start.json()["attempt_id"]

    # Answer all correctly (index 0).
    answers = {q["id"]: 0 for q in questions}
    r = await auth_client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit",
        json={"answers": answers},
    )
    assert r.status_code == 200

    r = await auth_client.get("/api/v1/twin/evidence")
    assert r.status_code == 200
    rows = r.json()
    aa = [e for e in rows if e["source_type"] == "assessment_answer"]
    dims = {e["dimension"] for e in aa}
    # Both tagged dimensions get evidence, kind knowledge, value 90 (correct).
    assert dims == {"phishing_recognition", "password_security"}
    for e in aa:
        assert e["kind"] == "knowledge"
        assert e["value"] == 90
    # 2 questions per dimension x 2 dimensions = 4 evidence rows.
    assert len(aa) == 4


@pytest.mark.asyncio
async def test_my_results(auth_client: AsyncClient) -> None:
    start = await auth_client.post("/api/v1/assessments/test-baseline/start")
    questions = start.json()["questions"]
    attempt_id = start.json()["attempt_id"]
    answers = {q["id"]: 0 for q in questions}
    await auth_client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit",
        json={"answers": answers},
    )
    r = await auth_client.get("/api/v1/assessments/me/results")
    assert r.status_code == 200
    assert len(r.json()) >= 1


@pytest.mark.asyncio
async def test_cannot_submit_twice(auth_client: AsyncClient) -> None:
    start = await auth_client.post("/api/v1/assessments/test-baseline/start")
    questions = start.json()["questions"]
    attempt_id = start.json()["attempt_id"]
    answers = {q["id"]: 0 for q in questions}
    first = await auth_client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit",
        json={"answers": answers},
    )
    assert first.status_code == 200
    second = await auth_client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit",
        json={"answers": answers},
    )
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_statistics_are_aggregates_only(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/assessments/statistics")
    assert r.status_code == 200
    items = r.json()
    assert len(items) >= 1
    # Item statistics carry no personal data — only usage/accuracy counters.
    for item in items:
        assert "times_used" in item
        assert "owner" not in item
        assert "user" not in item


@pytest.mark.asyncio
async def test_unknown_assessment_404(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/assessments/does-not-exist")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_cannot_submit_another_users_attempt(
    auth_client: AsyncClient, session_factory, app
) -> None:
    """Privacy boundary: user B cannot submit user A's attempt (N-1)."""
    from app.models.user_account import UserAccount, UserRole

    # User A starts an attempt.
    start = await auth_client.post("/api/v1/assessments/test-baseline/start")
    assert start.status_code == 200
    attempt_id = start.json()["attempt_id"]
    questions = start.json()["questions"]

    # Create a second user and log in as them in a fresh client.
    from httpx import ASGITransport
    from httpx import AsyncClient as OtherClient

    async with session_factory() as s:
        from sqlalchemy import select

        from app.models.company import Company

        comp = (await s.execute(select(Company))).scalars().first()
        user_b = UserAccount(
            company_id=comp.id,
            role=UserRole.EMPLOYEE,
            name="Other",
            email="other@assess.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user_b)
        await s.commit()

    async with OtherClient(transport=ASGITransport(app=app), base_url="http://test") as client_b:
        r = await client_b.post(
            "/api/v1/auth/login",
            json={"email": "other@assess.example", "password": TEST_PW},
        )
        assert r.status_code == 200
        client_b.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        # User B tries to submit user A's attempt -> 404 (existence never leaks).
        answers = {q["id"]: 0 for q in questions}
        r = await client_b.post(
            f"/api/v1/assessments/attempts/{attempt_id}/submit",
            json={"answers": answers},
        )
        assert r.status_code == 404


def test_explicit_pass_mark_and_baseline_semantics() -> None:
    """pass_mark 0 never auto-passes a pass/fail assessment; baseline is not pass/fail."""
    from app.models.assessment import AssessmentDefinition, AssessmentType
    from app.services.assessment import is_passed

    baseline = AssessmentDefinition(
        id=_uid(), name="B", slug="b", type=AssessmentType.BASELINE, pass_mark=0
    )
    topic = AssessmentDefinition(
        id=_uid(), name="T", slug="t", type=AssessmentType.TOPIC, pass_mark=0
    )
    strict = AssessmentDefinition(
        id=_uid(), name="S", slug="s", type=AssessmentType.TOPIC, pass_mark=80
    )
    assert is_passed(baseline, 0) is True
    assert is_passed(topic, 69) is False  # falls back to the 70 default
    assert is_passed(topic, 70) is True
    assert is_passed(strict, 79) is False
    assert is_passed(strict, 80) is True


@pytest.mark.asyncio
async def test_form_selection_keeps_parallel_forms_separate(session_factory) -> None:
    """An explicit form A/B selection never mixes the other parallel form."""
    from sqlalchemy import select

    from app.models.assessment import AssessmentDefinition, QuestionForm, QuestionType
    from app.services.assessment import select_questions

    async with session_factory() as s:
        definition = (
            await s.execute(
                select(AssessmentDefinition).where(AssessmentDefinition.slug == "test-baseline")
            )
        ).scalar_one()
        definition.question_selection_rules_json = {"per_dimension": 5}
        await s.flush()
        for form in (QuestionForm.A, QuestionForm.B):
            picked = await select_questions(s, definition, form)
            assert picked
            for q in picked:
                assert q.type == QuestionType.SINGLE
                assert q.form == form


@pytest.mark.asyncio
async def test_scenario_items_are_appended_once(session_factory) -> None:
    """The baseline's scenario_items rule adds practical scenario questions."""
    from sqlalchemy import select

    from app.models.assessment import (
        AssessmentDefinition,
        QuestionForm,
        QuestionType,
    )
    from app.services.assessment import select_questions

    async with session_factory() as s:
        definition = (
            await s.execute(
                select(AssessmentDefinition).where(AssessmentDefinition.slug == "test-baseline")
            )
        ).scalar_one()
        definition.question_selection_rules_json = {"per_dimension": 1, "scenario_items": 2}
        await s.flush()
        picked = await select_questions(s, definition, QuestionForm.NONE)
        assert len(picked) == 4
        assert len({q.id for q in picked}) == 4  # no duplicates
        scenario = [q for q in picked if q.type == QuestionType.SCENARIO_CHOICE]
        assert len(scenario) == 2
        singles = [q for q in picked if q.type == QuestionType.SINGLE]
        assert len(singles) == 2
