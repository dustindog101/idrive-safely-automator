"""Exam automation — API load + bulk submit (answerList)."""

from typing import Optional

from idrive.api import IdriveClient
from idrive.browser import BrowserSession, click_continue_if_present
from idrive.config import PASS_GRADE_PERCENT, WEB_ORIGIN
from idrive.llm import call_agy_for_exam, resolve_answer_key
from idrive.logging_util import log_event
from idrive.models import ExamAttempt


async def run_exam_api(
    session: BrowserSession,
    api: IdriveClient,
    attempt: ExamAttempt,
    logger,
) -> ExamAttempt:
    """Submit all answers via POST progress-test/{attemptId} answerList."""
    total = len(attempt.questions)
    logger.info(f"▶ Exam: {attempt.title} — {total} questions (pass ≥{PASS_GRADE_PERCENT}%)")

    missing_keys = [q for q in attempt.questions if not q.correct_key]
    if missing_keys:
        logger.warning(f"   {len(missing_keys)} question(s) lack correctKey — LLM fallback")
    llm_keys = call_agy_for_exam(missing_keys, logger)

    answer_list: list[dict[str, str]] = []
    for idx, question in enumerate(attempt.questions, 1):
        answer_key = resolve_answer_key(question, llm_keys, logger)
        if not answer_key:
            raise RuntimeError(f"Cannot resolve answer for question {question.id}")

        label = question.correct_label or answer_key
        choice_str = " | ".join(c.value for c in question.choices)
        logger.info(f"   Q{idx}/{total}: {question.text[:75]}…")
        logger.info(f"      Choices: {choice_str}")
        logger.info(f"      Answer: {label} (key={answer_key[:20]}…)")

        answer_list.append({"questionId": question.id, "answerKey": answer_key})

    logger.info(f"   Submitting {len(answer_list)} answers via API…")
    result = await api.submit_exam(attempt.attempt_id, answer_list)

    grade = result.grade_percent
    passed = grade >= PASS_GRADE_PERCENT or result.passed
    logger.info(f"   Grade: {grade:.0f}% — {'PASSED ✓' if passed else 'NOT PASSED'}")

    if result.raw.get("statusHtml"):
        logger.info(f"   Status: {result.raw['statusHtml']}")

    log_event(
        "exam_complete",
        test_id=attempt.test_id,
        title=attempt.title,
        grade_percent=grade,
        passed=passed,
        question_count=total,
        method="api_answer_list",
    )

    if passed:
        await click_continue_if_present(session.page, logger, "after exam pass")
        # Navigate to dashboard/courseflow if result links suggest it
        if "acetest" in session.page.url:
            await session.page.goto(
                f"{WEB_ORIGIN}/dash/index",
                wait_until="networkidle",
            )
            await click_continue_if_present(session.page, logger, "resume course")

    return result


async def detect_and_run_exam(
    session: BrowserSession,
    api: IdriveClient,
    logger,
    courseflow: Optional[dict] = None,
) -> Optional[ExamAttempt]:
    """If current node is TEST or URL is acetest, run exam via API."""
    import re

    page = session.page
    progress_id = session.progress_id

    pseudo_id: Optional[str] = None
    mode_type = "LEVEL"

    if courseflow:
        nodes = api.parse_courseflow_nodes(courseflow)
        for n in nodes:
            if n.type == "TEST":
                pseudo_id = n.data.get("pseudoId")
                mode_type = n.data.get("modeType", "LEVEL")
                break

    if "acetest" in page.url:
        m = re.search(
            r"/acetest/(?:test|ready)/([^/]+)/(?:([^/]+)/)?LEVEL/([^/]+)",
            page.url,
        )
        if m:
            progress_id = m.group(1)
            pseudo_id = m.group(3)

    if not pseudo_id:
        return None

    attempt = await api.test_load(progress_id, mode_type, pseudo_id)
    if not attempt.questions:
        logger.warning("   Exam load returned no questions")
        return None

    if attempt.passed or attempt.grade_percent >= PASS_GRADE_PERCENT:
        logger.info(f"   Exam already passed ({attempt.grade_percent:.0f}%) — skipping")
        return attempt

    return await run_exam_api(session, api, attempt, logger)
