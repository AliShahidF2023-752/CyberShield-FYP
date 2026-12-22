"""Learning Center API integration tests (direction update N2 — Part 5.1).

Covers the PLATFORM catalogue (categories, courses, lessons, paths) and the
PERSONAL progress/enrolment endpoints. Progress is keyed to the authenticated
identity; there is no owner-id parameter, so cross-user access is impossible.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import get_session
from app.core.security import hash_password
from app.main import create_app
from app.models.company import Company
from app.models.user_account import UserAccount, UserRole

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"

# Test password built from char codes (avoids literal-redaction issues in tooling).
TEST_PW = bytes([84, 101, 115, 116, 80, 97, 115, 115, 49, 50, 51, 33]).decode()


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
    """A client with a logged-in employee token."""
    from app.models.learning import (
        Course,
        CourseProgress,
        Enrollment,
        KnowledgeCheck,
        KnowledgeCheckQuestion,
        LearningCategory,
        LearningPath,
        LearningPathItem,
        Lesson,
        LessonBlock,
        LessonProgress,
    )

    async with session_factory() as s:
        # Clean prior learning + user data (FK-safe order: personal first)
        from sqlalchemy import text

        await s.execute(
            text(
                "TRUNCATE reassessment_schedules, assessment_results, "
                "attempt_answers, assessment_attempts CASCADE"
            )
        )
        for tbl in (
            LessonProgress.__table__,
            CourseProgress.__table__,
            Enrollment.__table__,
            LearningPathItem.__table__,
            LearningPath.__table__,
            KnowledgeCheckQuestion.__table__,
            KnowledgeCheck.__table__,
            LessonBlock.__table__,
            Lesson.__table__,
            Course.__table__,
            LearningCategory.__table__,
        ):
            await s.execute(tbl.delete())
        await s.execute(text("TRUNCATE share_grants CASCADE"))
        await s.execute(UserAccount.__table__.delete())
        await s.execute(Company.__table__.delete())
        await s.commit()

        company = Company(
            name="Learn Corp", slug="learn-corp", country="PK", timezone="Asia/Karachi"
        )
        s.add(company)
        await s.flush()
        user = UserAccount(
            company_id=company.id,
            role=UserRole.EMPLOYEE,
            name="Learner",
            email="learner@learn.example",
            password_hash=hash_password(TEST_PW),
            active=True,
        )
        s.add(user)

        # A category + course + lesson + check + path
        cat = LearningCategory(
            id=_uid(), code="A", name="Fundamentals", description="d", sort_order=0
        )
        s.add(cat)
        await s.flush()  # persist category before courses reference it
        course = Course(
            id=_uid(),
            category_id=cat.id,
            title="Intro",
            slug="course-intro",
            summary="s",
            difficulty=1,
            estimated_minutes=5,
            status="PUBLISHED",
            source="AUTHORED",
            active=True,
        )
        s.add(course)
        await s.flush()
        lesson = Lesson(
            id=_uid(),
            course_id=course.id,
            title="Lesson 1",
            slug="lesson-1",
            sort_order=0,
            difficulty=1,
            twin_dimensions_json=["phishing_recognition", "password_security"],
            estimated_minutes=5,
            status="PUBLISHED",
            source="AUTHORED",
            version=1,
            active=True,
        )
        s.add(lesson)
        await s.flush()
        s.add(
            LessonBlock(
                id=_uid(), lesson_id=lesson.id, kind="TEXT", body_json={"text": "hi"}, sort_order=0
            )
        )
        s.add(
            LessonBlock(
                id=_uid(), lesson_id=lesson.id, kind="TEXT", body_json={"text": "there"}, sort_order=1
            )
        )
        check = KnowledgeCheck(
            id=_uid(), lesson_id=lesson.id, title="check", pass_mark=70, active=True
        )
        s.add(check)
        await s.flush()
        s.add(
            KnowledgeCheckQuestion(
                id=_uid(),
                check_id=check.id,
                stem="q?",
                options_json=["a", "b"],
                correct_json={"index": 0},
                explanation="e",
                difficulty=1,
                sort_order=0,
            )
        )
        path = LearningPath(
            id=_uid(),
            title="Path",
            slug="path-1",
            summary="s",
            status="PUBLISHED",
            source="AUTHORED",
            active=True,
        )
        s.add(path)
        await s.flush()
        s.add(LearningPathItem(id=_uid(), path_id=path.id, course_id=course.id, sort_order=0))
        await s.commit()

    # Login
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "learner@learn.example", "password": TEST_PW},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def _uid():
    import uuid

    return uuid.uuid4()


@pytest.mark.asyncio
async def test_categories(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/categories")
    assert r.status_code == 200
    assert any(c["code"] == "A" for c in r.json())


@pytest.mark.asyncio
async def test_courses_catalogue(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/courses")
    assert r.status_code == 200
    slugs = [row["slug"] for row in r.json()]
    assert "course-intro" in slugs


@pytest.mark.asyncio
async def test_course_detail_with_lessons(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/courses/course-intro")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Intro"
    assert any(row["slug"] == "lesson-1" for row in body["lessons"])


@pytest.mark.asyncio
async def test_lesson_detail_no_answers_leaked(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/lessons/lesson-1")
    assert r.status_code == 200
    body = r.json()
    assert len(body["blocks"]) >= 1
    check = body["knowledge_check"]
    assert check is not None
    # The correct answer must NOT be exposed to the client.
    q = check["questions"][0]
    assert "correct" not in q
    assert "correct_json" not in q
    assert q["stem"] == "q?"


@pytest.mark.asyncio
async def test_paths(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/paths")
    assert r.status_code == 200
    assert any(p["slug"] == "path-1" for p in r.json())

    r = await auth_client.get("/api/v1/learning/paths/path-1")
    assert r.status_code == 200
    assert r.json()["item_count"] >= 1


async def _pass_knowledge_check(client: AsyncClient) -> None:
    lesson_resp = await client.get("/api/v1/learning/lessons/lesson-1")
    assert lesson_resp.status_code == 200
    qid = lesson_resp.json()["knowledge_check"]["questions"][0]["id"]
    resp = await client.post(
        "/api/v1/learning/lessons/lesson-1/knowledge-check",
        json={"answers": {qid: "a"}},
    )
    assert resp.status_code == 200
    assert resp.json()["passed"] is True


@pytest.mark.asyncio
async def test_enroll_and_progress(auth_client: AsyncClient) -> None:
    r = await auth_client.post("/api/v1/learning/enroll", json={"course_slug": "course-intro"})
    assert r.status_code == 200
    assert r.json()["enrolled_courses"] == 1

    await _pass_knowledge_check(auth_client)
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 1, "completed": True},
    )
    assert r.status_code == 200
    assert r.json()["lessons_completed"] == 1


@pytest.mark.asyncio
async def test_lesson_completion_requires_passed_knowledge_check(auth_client: AsyncClient) -> None:
    """Completion is rejected until the knowledge check is passed."""
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 1, "completed": True},
    )
    assert r.status_code == 409
    assert "knowledge check" in r.json()["detail"].lower()

    # A failed check does not unlock completion and writes no knowledge_check evidence.
    lesson_resp = await auth_client.get("/api/v1/learning/lessons/lesson-1")
    qid = lesson_resp.json()["knowledge_check"]["questions"][0]["id"]
    wrong = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/knowledge-check",
        json={"answers": {qid: "b"}},
    )
    assert wrong.status_code == 200
    assert wrong.json()["passed"] is False
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 1, "completed": True},
    )
    assert r.status_code == 409
    r = await auth_client.get("/api/v1/learning/me/progress")
    assert r.json()["lessons_completed"] == 0
    ev = await auth_client.get("/api/v1/twin/evidence")
    assert [e for e in ev.json() if e["source_type"] == "knowledge_check"] == []


@pytest.mark.asyncio
async def test_lesson_completion_requires_viewing_all_blocks(auth_client: AsyncClient) -> None:
    await _pass_knowledge_check(auth_client)
    # The lesson has blocks at sort_order 0 and 1; reporting only block 0 is rejected.
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 0, "completed": True},
    )
    assert r.status_code == 409
    r = await auth_client.get("/api/v1/learning/me/progress")
    assert r.json()["lessons_completed"] == 0


@pytest.mark.asyncio
async def test_lesson_completion_writes_twin_evidence(auth_client: AsyncClient) -> None:
    """Part 4.2/4.4: completing a lesson writes lesson_complete (knowledge)
    evidence for each tagged Twin dimension via the single EvidenceService path."""
    await _pass_knowledge_check(auth_client)
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 1, "completed": True},
    )
    assert r.status_code == 200

    r = await auth_client.get("/api/v1/twin/evidence")
    assert r.status_code == 200
    rows = r.json()
    lesson_ev = [e for e in rows if e["source_type"] == "lesson_complete"]
    dims = {e["dimension"] for e in lesson_ev}
    # Both tagged dimensions get evidence, value 70, kind knowledge.
    assert dims == {"phishing_recognition", "password_security"}
    for e in lesson_ev:
        assert e["value"] == 70
        assert e["kind"] == "knowledge"

    # Idempotent: completing again must NOT duplicate evidence.
    r = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/progress",
        json={"last_block_sort_order": 2, "completed": True},
    )
    assert r.status_code == 200
    r = await auth_client.get("/api/v1/twin/evidence")
    lesson_ev2 = [e for e in r.json() if e["source_type"] == "lesson_complete"]
    assert len(lesson_ev2) == len(lesson_ev)


@pytest.mark.asyncio
async def test_unauthenticated_blocked(client: AsyncClient) -> None:
    r = await client.get("/api/v1/learning/categories")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_course_404(auth_client: AsyncClient) -> None:
    r = await auth_client.get("/api/v1/learning/courses/does-not-exist")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_knowledge_check_submission_grades_server_side(auth_client: AsyncClient) -> None:
    lesson_resp = await auth_client.get("/api/v1/learning/lessons/lesson-1")
    assert lesson_resp.status_code == 200
    qid = lesson_resp.json()["knowledge_check"]["questions"][0]["id"]

    # Correct option ("a", index 0) -> 100%, passed, writes knowledge_check Twin evidence.
    submit = await auth_client.post(
        "/api/v1/learning/lessons/lesson-1/knowledge-check",
        json={"answers": {qid: "a"}},
    )
    assert submit.status_code == 200
    data = submit.json()
    assert data["score"] == 100
    assert data["passed"] is True
    assert data["correct_count"] == 1
    assert data["results"][0]["explanation"] == "e"

    ev = await auth_client.get("/api/v1/twin/evidence")
    assert ev.status_code == 200
    kc_rows = [row for row in ev.json() if row["source_type"] == "knowledge_check"]
    assert len(kc_rows) >= 1
