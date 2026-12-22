"""Learning Center API (direction update N2 — Part 5.1).

PLATFORM-scoped catalogue (categories, courses, lessons, knowledge checks, paths)
is readable by any authenticated user. PERSONAL-scoped progress and enrolment
are keyed to the authenticated identity (owner_user_id from the token) — there is
no owner id parameter anywhere, so cross-user access is impossible by construction.

Endpoints:
- GET  /learning/categories            — 9 categories
- GET  /learning/courses               — catalogue (filters: category, difficulty, audience)
- GET  /learning/courses/{slug}        — course detail + lessons
- GET  /learning/lessons/{slug}        — lesson blocks + knowledge check (no answers)
- POST /learning/lessons/{slug}/progress — mark block seen / complete lesson
- GET  /learning/paths                 — learning paths
- GET  /learning/paths/{slug}          — path detail + ordered items
- POST /learning/enroll                — enrol in a course or path
- GET  /learning/me/progress           — own progress summary
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.learning import (
    ContentStatus,
    Course,
    CourseProgress,
    Enrollment,
    KnowledgeCheck,
    KnowledgeCheckQuestion,
    LearningCategory,
    LearningEnrollmentStatus,
    LearningPath,
    LearningPathItem,
    Lesson,
    LessonBlock,
    LessonProgress,
)
from app.models.twin import TWIN_DIMENSIONS, EvidenceSource
from app.models.user_account import UserAccount
from app.services.evidence import EvidenceService

router = APIRouter(prefix="/learning", tags=["learning-center"])


# ── Schemas ────────────────────────────────────────────────────────────


class CategoryOut(BaseModel):
    code: str
    name: str
    description: str
    course_count: int = 0


class CourseSummary(BaseModel):
    id: uuid.UUID
    title: str
    slug: str
    summary: str
    difficulty: int
    estimated_minutes: int
    audience: str
    status: str
    category_code: str | None = None
    category_name: str | None = None


class LessonSummary(BaseModel):
    id: uuid.UUID
    title: str
    slug: str
    sort_order: int
    difficulty: int
    estimated_minutes: int
    status: str


class CourseDetail(CourseSummary):
    lessons: list[LessonSummary] = []


class BlockOut(BaseModel):
    kind: str
    body: dict
    sort_order: int


class CheckQuestionOut(BaseModel):
    """A knowledge-check question WITHOUT the correct answer (server-side scoring)."""

    id: uuid.UUID
    stem: str
    options: list
    difficulty: int
    sort_order: int


class KnowledgeCheckOut(BaseModel):
    id: uuid.UUID
    title: str
    pass_mark: int
    questions: list[CheckQuestionOut] = []


class LessonDetail(BaseModel):
    id: uuid.UUID
    title: str
    slug: str
    difficulty: int
    estimated_minutes: int
    blocks: list[BlockOut] = []
    knowledge_check: KnowledgeCheckOut | None = None


class PathSummary(BaseModel):
    id: uuid.UUID
    title: str
    slug: str
    summary: str
    audience: str
    status: str
    item_count: int = 0


class PathDetail(PathSummary):
    items: list[dict] = []


class ProgressUpdate(BaseModel):
    last_block_sort_order: int = Field(0, ge=0)
    completed: bool = False


class EnrollRequest(BaseModel):
    course_slug: str | None = None
    path_slug: str | None = None


class MyProgressOut(BaseModel):
    enrolled_courses: int
    enrolled_paths: int
    lessons_completed: int
    courses_completed: int


class KnowledgeCheckSubmit(BaseModel):
    answers: dict[str, int | str] = Field(default_factory=dict)


class KnowledgeCheckItemResult(BaseModel):
    question_id: str
    correct: bool
    explanation: str | None = None


class KnowledgeCheckResultOut(BaseModel):
    score: int
    passed: bool
    pass_mark: int
    correct_count: int
    total_count: int
    results: list[KnowledgeCheckItemResult] = []


# ── Helpers ────────────────────────────────────────────────────────────


async def _get_category_map(session: AsyncSession) -> dict[uuid.UUID, LearningCategory]:
    result = await session.execute(select(LearningCategory))
    return {c.id: c for c in result.scalars()}


def _course_summary(course: Course, cat_map: dict[uuid.UUID, LearningCategory]) -> CourseSummary:
    cat = cat_map.get(course.category_id) if course.category_id else None
    return CourseSummary(
        id=course.id,
        title=course.title,
        slug=course.slug,
        summary=course.summary,
        difficulty=course.difficulty,
        estimated_minutes=course.estimated_minutes,
        audience=course.audience.value,
        status=course.status.value,
        category_code=cat.code if cat else None,
        category_name=cat.name if cat else None,
    )


# ── Catalogue (PLATFORM scope, any authenticated user) ─────────────────


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[CategoryOut]:
    result = await session.execute(select(LearningCategory).order_by(LearningCategory.sort_order))
    categories = list(result.scalars())
    course_counts: dict[uuid.UUID, int] = {}
    cr = await session.execute(
        select(Course).where(
            Course.active.is_(True), Course.status == ContentStatus.PUBLISHED
        )
    )
    for course in cr.scalars():
        if course.category_id is not None:
            course_counts[course.category_id] = course_counts.get(course.category_id, 0) + 1
    return [
        CategoryOut(
            code=c.code,
            name=c.name,
            description=c.description,
            course_count=course_counts.get(c.id, 0),
        )
        for c in categories
    ]


@router.get("/courses", response_model=list[CourseSummary])
async def list_courses(
    category: str | None = None,
    difficulty: int | None = None,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[CourseSummary]:
    cat_map = await _get_category_map(session)
    code_to_id = {c.code: c.id for c in cat_map.values()}

    query = select(Course).where(Course.active.is_(True), Course.status == ContentStatus.PUBLISHED)
    if category is not None:
        cid = code_to_id.get(category.upper())
        if cid is None:
            return []
        query = query.where(Course.category_id == cid)
    if difficulty is not None:
        query = query.where(Course.difficulty == difficulty)

    result = await session.execute(query.order_by(Course.title))
    return [_course_summary(c, cat_map) for c in result.scalars()]


@router.get("/courses/{slug}", response_model=CourseDetail)
async def get_course(
    slug: str,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> CourseDetail:
    cat_map = await _get_category_map(session)
    result = await session.execute(
        select(Course).where(
            Course.slug == slug,
            Course.active.is_(True),
            Course.status == ContentStatus.PUBLISHED,
        )
    )
    course = result.scalar_one_or_none()
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    lr = await session.execute(
        select(Lesson)
        .where(
            Lesson.course_id == course.id,
            Lesson.active.is_(True),
            Lesson.status == ContentStatus.PUBLISHED,
        )
        .order_by(Lesson.sort_order)
    )
    lessons = [
        LessonSummary(
            id=lesson_row.id,
            title=lesson_row.title,
            slug=lesson_row.slug,
            sort_order=lesson_row.sort_order,
            difficulty=lesson_row.difficulty,
            estimated_minutes=lesson_row.estimated_minutes,
            status=lesson_row.status.value,
        )
        for lesson_row in lr.scalars()
    ]
    base = _course_summary(course, cat_map)
    return CourseDetail(**base.model_dump(), lessons=lessons)


@router.get("/lessons/{slug}", response_model=LessonDetail)
async def get_lesson(
    slug: str,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> LessonDetail:
    result = await session.execute(
        select(Lesson).where(
            Lesson.slug == slug,
            Lesson.active.is_(True),
            Lesson.status == ContentStatus.PUBLISHED,
        )
    )
    lesson = result.scalar_one_or_none()
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")

    br = await session.execute(
        select(LessonBlock)
        .where(LessonBlock.lesson_id == lesson.id)
        .order_by(LessonBlock.sort_order)
    )
    blocks = [
        BlockOut(kind=b.kind.value, body=b.body_json, sort_order=b.sort_order) for b in br.scalars()
    ]

    check: KnowledgeCheckOut | None = None
    kr = await session.execute(
        select(KnowledgeCheck).where(
            KnowledgeCheck.lesson_id == lesson.id, KnowledgeCheck.active.is_(True)
        )
    )
    check_row = kr.scalar_one_or_none()
    if check_row is not None:
        qr = await session.execute(
            select(KnowledgeCheckQuestion)
            .where(KnowledgeCheckQuestion.check_id == check_row.id)
            .order_by(KnowledgeCheckQuestion.sort_order)
        )
        questions = [
            CheckQuestionOut(
                id=q.id,
                stem=q.stem,
                options=q.options_json,
                difficulty=q.difficulty,
                sort_order=q.sort_order,
            )
            for q in qr.scalars()
        ]
        check = KnowledgeCheckOut(
            id=check_row.id,
            title=check_row.title,
            pass_mark=check_row.pass_mark,
            questions=questions,
        )

    return LessonDetail(
        id=lesson.id,
        title=lesson.title,
        slug=lesson.slug,
        difficulty=lesson.difficulty,
        estimated_minutes=lesson.estimated_minutes,
        blocks=blocks,
        knowledge_check=check,
    )


@router.get("/paths", response_model=list[PathSummary])
async def list_paths(
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[PathSummary]:
    result = await session.execute(
        select(LearningPath).where(
            LearningPath.active.is_(True),
            LearningPath.status == ContentStatus.PUBLISHED,
        )
    )
    paths = list(result.scalars())
    item_counts: dict[uuid.UUID, int] = {}
    ir = await session.execute(select(LearningPathItem))
    for item in ir.scalars():
        item_counts[item.path_id] = item_counts.get(item.path_id, 0) + 1
    return [
        PathSummary(
            id=p.id,
            title=p.title,
            slug=p.slug,
            summary=p.summary,
            audience=p.audience.value,
            status=p.status.value,
            item_count=item_counts.get(p.id, 0),
        )
        for p in paths
    ]


@router.get("/paths/{slug}", response_model=PathDetail)
async def get_path(
    slug: str,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> PathDetail:
    result = await session.execute(
        select(LearningPath).where(
            LearningPath.slug == slug,
            LearningPath.active.is_(True),
            LearningPath.status == ContentStatus.PUBLISHED,
        )
    )
    path = result.scalar_one_or_none()
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Path not found")

    ir = await session.execute(
        select(LearningPathItem)
        .where(LearningPathItem.path_id == path.id)
        .order_by(LearningPathItem.sort_order)
    )
    items: list[dict] = []
    for item in ir.scalars():
        entry: dict = {"sort_order": item.sort_order}
        if item.course_id is not None:
            cr = await session.execute(
                select(Course).where(
                    Course.id == item.course_id,
                    Course.active.is_(True),
                    Course.status == ContentStatus.PUBLISHED,
                )
            )
            course = cr.scalar_one_or_none()
            if course is not None:
                entry["course"] = {"title": course.title, "slug": course.slug}
        if item.lesson_id is not None:
            lr = await session.execute(
                select(Lesson).where(
                    Lesson.id == item.lesson_id,
                    Lesson.active.is_(True),
                    Lesson.status == ContentStatus.PUBLISHED,
                )
            )
            lesson = lr.scalar_one_or_none()
            if lesson is not None:
                entry["lesson"] = {"title": lesson.title, "slug": lesson.slug}
        items.append(entry)

    base = PathSummary(
        id=path.id,
        title=path.title,
        slug=path.slug,
        summary=path.summary,
        audience=path.audience.value,
        status=path.status.value,
        item_count=len(items),
    )
    return PathDetail(**base.model_dump(), items=items)


# ── Personal progress / enrolment (PERSONAL scope) ─────────────────────


@router.post("/lessons/{slug}/progress", response_model=MyProgressOut)
async def update_lesson_progress(
    slug: str,
    body: ProgressUpdate,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MyProgressOut:
    owner_id = user.id  # UserAccount.id is already a UUID
    result = await session.execute(
        select(Lesson).where(
            Lesson.slug == slug,
            Lesson.active.is_(True),
            Lesson.status == ContentStatus.PUBLISHED,
        )
    )
    lesson = result.scalar_one_or_none()
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")

    pr = await session.execute(
        select(LessonProgress).where(
            LessonProgress.owner_user_id == owner_id,
            LessonProgress.lesson_id == lesson.id,
        )
    )
    progress = pr.scalar_one_or_none()

    # Completion rules are enforced server-side: every block must have been
    # viewed (the reported block position covers the lesson's last block) and
    # any knowledge check must already have been passed by this user.
    if body.completed:
        last_block = (
            await session.execute(
                select(func.max(LessonBlock.sort_order)).where(
                    LessonBlock.lesson_id == lesson.id
                )
            )
        ).scalar()
        if last_block is not None and body.last_block_sort_order < last_block:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="View all lesson blocks before completing this lesson",
            )
        check_row = (
            await session.execute(
                select(KnowledgeCheck).where(
                    KnowledgeCheck.lesson_id == lesson.id,
                    KnowledgeCheck.active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if check_row is not None:
            question_count = (
                await session.execute(
                    select(func.count(KnowledgeCheckQuestion.id)).where(
                        KnowledgeCheckQuestion.check_id == check_row.id
                    )
                )
            ).scalar_one()
            if question_count > 0 and (progress is None or not progress.knowledge_check_passed):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Pass the knowledge check before completing this lesson",
                )

    now = datetime.now(UTC)
    just_completed = False
    if progress is None:
        progress = LessonProgress(
            id=uuid.uuid4(),
            owner_user_id=owner_id,
            lesson_id=lesson.id,
            started_version=lesson.version,
            last_block_sort_order=body.last_block_sort_order,
            completed=body.completed,
            completed_at=now if body.completed else None,
        )
        session.add(progress)
        just_completed = bool(body.completed)
    else:
        progress.last_block_sort_order = max(
            progress.last_block_sort_order, body.last_block_sort_order
        )
        if body.completed and not progress.completed:
            progress.completed = True
            progress.completed_at = now
            just_completed = True

    # Part 4.2/4.4: lesson_complete -> knowledge evidence for each tagged Twin
    # dimension (weight 0.3, value 70). Single write path = EvidenceService.
    # Fires once, on the transition into completed (new or existing progress).
    if just_completed:
        evidence_service = EvidenceService(session)
        for dim in lesson.twin_dimensions_json or []:
            if dim not in TWIN_DIMENSIONS:
                continue
            await evidence_service.record(
                owner_id,
                dim,
                EvidenceSource.LESSON_COMPLETE,
                70,
                source_id=lesson.id,
                explanation=f"Completed lesson: {lesson.title}",
                occurred_at=now,
                calc_meta={"lesson_slug": lesson.slug},
            )

    await session.commit()
    return await _my_progress(session, owner_id)


@router.post("/lessons/{slug}/knowledge-check", response_model=KnowledgeCheckResultOut)
async def submit_knowledge_check(
    slug: str,
    body: KnowledgeCheckSubmit,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> KnowledgeCheckResultOut:
    """Server-side scoring of a lesson's knowledge check (Part 5.1 / 5.2)."""
    result = await session.execute(
        select(Lesson).where(
            Lesson.slug == slug,
            Lesson.active.is_(True),
            Lesson.status == ContentStatus.PUBLISHED,
        )
    )
    lesson = result.scalar_one_or_none()
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")

    kr = await session.execute(
        select(KnowledgeCheck).where(
            KnowledgeCheck.lesson_id == lesson.id,
            KnowledgeCheck.active.is_(True),
        )
    )
    check_row = kr.scalar_one_or_none()
    if check_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge check not found"
        )

    qr = await session.execute(
        select(KnowledgeCheckQuestion)
        .where(KnowledgeCheckQuestion.check_id == check_row.id)
        .order_by(KnowledgeCheckQuestion.sort_order)
    )
    questions = list(qr.scalars())
    total_count = len(questions)
    correct_count = 0
    item_results: list[KnowledgeCheckItemResult] = []

    for q in questions:
        chosen = body.answers.get(str(q.id))
        correct_idx = (q.correct_json or {}).get("index")
        options = q.options_json or []
        is_correct = False
        if isinstance(chosen, int):
            is_correct = chosen == correct_idx
        elif (
            isinstance(chosen, str)
            and isinstance(correct_idx, int)
            and 0 <= correct_idx < len(options)
        ):
            is_correct = chosen == options[correct_idx]
        if is_correct:
            correct_count += 1
        item_results.append(
            KnowledgeCheckItemResult(
                question_id=str(q.id),
                correct=is_correct,
                explanation=q.explanation,
            )
        )

    score = int(round(100 * correct_count / total_count)) if total_count else 0
    passed = score >= check_row.pass_mark

    # Record the best score + pass state for this learner on their lesson
    # progress row. Passing is what unlocks "mark complete" on the progress
    # endpoint; evidence is written once, on the first passing submission, so
    # retakes cannot be used to farm Twin evidence.
    now = datetime.now(UTC)
    pr = await session.execute(
        select(LessonProgress).where(
            LessonProgress.owner_user_id == user.id,
            LessonProgress.lesson_id == lesson.id,
        )
    )
    progress = pr.scalar_one_or_none()
    if progress is None:
        progress = LessonProgress(
            id=uuid.uuid4(),
            owner_user_id=user.id,
            lesson_id=lesson.id,
            started_version=lesson.version,
            last_block_sort_order=0,
            completed=False,
            knowledge_check_passed=False,
        )
        session.add(progress)

    if progress.knowledge_check_score is None or score > progress.knowledge_check_score:
        progress.knowledge_check_score = score
    first_pass = False
    if passed and not progress.knowledge_check_passed:
        progress.knowledge_check_passed = True
        progress.knowledge_check_passed_at = now
        first_pass = True

    if first_pass:
        evidence_service = EvidenceService(session)
        for dim in lesson.twin_dimensions_json or []:
            if dim not in TWIN_DIMENSIONS:
                continue
            await evidence_service.record(
                user.id,
                dim,
                EvidenceSource.KNOWLEDGE_CHECK,
                score,
                weight=0.5,
                source_id=check_row.id,
                explanation=f"Knowledge check ({lesson.title}): {correct_count}/{total_count}",
                occurred_at=now,
                calc_meta={"lesson_slug": lesson.slug, "passed": True},
            )

    await session.commit()
    return KnowledgeCheckResultOut(
        score=score,
        passed=passed,
        pass_mark=check_row.pass_mark,
        correct_count=correct_count,
        total_count=total_count,
        results=item_results,
    )


@router.post("/enroll", response_model=MyProgressOut)
async def enroll(
    body: EnrollRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MyProgressOut:
    owner_id = user.id
    if body.course_slug is None and body.path_slug is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide course_slug or path_slug",
        )

    if body.course_slug is not None:
        cr = await session.execute(
            select(Course).where(
                Course.slug == body.course_slug,
                Course.active.is_(True),
                Course.status == ContentStatus.PUBLISHED,
            )
        )
        course = cr.scalar_one_or_none()
        if course is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
        exists = await session.execute(
            select(Enrollment).where(
                Enrollment.owner_user_id == owner_id,
                Enrollment.course_id == course.id,
            )
        )
        if exists.scalar_one_or_none() is None:
            session.add(
                Enrollment(
                    id=uuid.uuid4(),
                    owner_user_id=owner_id,
                    course_id=course.id,
                    status=LearningEnrollmentStatus.ENROLLED,
                    started_at=datetime.now(UTC),
                )
            )

    if body.path_slug is not None:
        pr = await session.execute(
            select(LearningPath).where(
                LearningPath.slug == body.path_slug,
                LearningPath.active.is_(True),
                LearningPath.status == ContentStatus.PUBLISHED,
            )
        )
        path = pr.scalar_one_or_none()
        if path is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Path not found")
        exists = await session.execute(
            select(Enrollment).where(
                Enrollment.owner_user_id == owner_id,
                Enrollment.path_id == path.id,
            )
        )
        if exists.scalar_one_or_none() is None:
            session.add(
                Enrollment(
                    id=uuid.uuid4(),
                    owner_user_id=owner_id,
                    path_id=path.id,
                    status=LearningEnrollmentStatus.ENROLLED,
                    started_at=datetime.now(UTC),
                )
            )

    await session.commit()
    return await _my_progress(session, owner_id)


@router.get("/me/progress", response_model=MyProgressOut)
async def my_progress(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MyProgressOut:
    owner_id = user.id
    return await _my_progress(session, owner_id)


async def _my_progress(session: AsyncSession, owner_id: uuid.UUID) -> MyProgressOut:
    er = await session.execute(select(Enrollment).where(Enrollment.owner_user_id == owner_id))
    enrollments = list(er.scalars())
    enrolled_courses = sum(1 for e in enrollments if e.course_id is not None)
    enrolled_paths = sum(1 for e in enrollments if e.path_id is not None)

    lpr = await session.execute(
        select(LessonProgress).where(
            LessonProgress.owner_user_id == owner_id,
            LessonProgress.completed.is_(True),
        )
    )
    lessons_completed = len(list(lpr.scalars()))

    cpr = await session.execute(
        select(CourseProgress).where(
            CourseProgress.owner_user_id == owner_id,
            CourseProgress.completed.is_(True),
        )
    )
    courses_completed = len(list(cpr.scalars()))

    return MyProgressOut(
        enrolled_courses=enrolled_courses,
        enrolled_paths=enrolled_paths,
        lessons_completed=lessons_completed,
        courses_completed=courses_completed,
    )
