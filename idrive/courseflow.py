"""Courseflow state machine — PAGE / VIDEO / TEST loop."""

from typing import Optional

from idrive.api import IdriveClient
from idrive.browser import (
    BrowserSession,
    click_continue_learning,
    dismiss_modals,
    handle_chapter_complete_if_needed,
    wait_for_break_end,
)
from idrive.config import MAX_STEPS, WEB_ORIGIN
from idrive.content import handle_page_node
from idrive.exam import detect_and_run_exam
from idrive.logging_util import log_event, write_status_line
from idrive.models import CourseNode


def _break_active(prog: dict) -> bool:
    from datetime import datetime, timezone

    end = prog.get("breakEndDate")
    if not end:
        return False
    try:
        dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return dt > datetime.now(timezone.utc)
    except ValueError:
        return False


def _current_node(courseflow: dict, nodes: list[CourseNode]) -> Optional[CourseNode]:
    current_id = courseflow.get("currentNodeId")
    for n in nodes:
        if n.id == current_id:
            return n
    return nodes[0] if nodes else None


def _test_node(nodes: list[CourseNode]) -> Optional[CourseNode]:
    for n in nodes:
        if n.type == "TEST":
            return n
    return None


async def ensure_courseflow_entry(session: BrowserSession, logger) -> None:
    page = session.page
    if "courseflow" in page.url or "acetest" in page.url:
        return
    await page.goto(f"{WEB_ORIGIN}/dash/index", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    await dismiss_modals(page, logger)
    await click_continue_learning(page, logger)


async def run_courseflow_loop(
    session: BrowserSession,
    api: IdriveClient,
    logger,
) -> str:
    """
    Run until course complete, step limit, or unrecoverable error.
    Returns: 'complete' | 'stopped' | 'error'
    """
    await ensure_courseflow_entry(session, logger)
    page = session.page
    progress_id = session.progress_id
    steps = 0

    while True:
        if MAX_STEPS and steps >= MAX_STEPS:
            logger.info(f"▶ Step limit reached ({MAX_STEPS})")
            return "stopped"

        snap = await api.progress_snapshot(progress_id)
        if _break_active(snap.raw):
            await wait_for_break_end(snap.break_end_date or "", logger)
            continue

        await handle_chapter_complete_if_needed(page, logger)

        if snap.raw.get("isComplete"):
            logger.info("✅ Course complete")
            log_event("course_complete", progress_id=progress_id)
            return "complete"

        write_status_line(
            f"iDrive · {snap.current_title} · "
            f"{snap.page_count}/{snap.total_pages} · {snap.complete_percent:.0f}%"
        )

        courseflow = await api.courseflow_start(progress_id)
        nodes = api.parse_courseflow_nodes(courseflow)
        if not nodes:
            logger.warning("   courseflow/start returned no nodes")
            await page.wait_for_timeout(3000)
            continue

        test_node = _test_node(nodes)
        if test_node:
            logger.info(f"── Step {steps + 1} ── EXAM · {test_node.title}")
            result = await detect_and_run_exam(session, api, logger, courseflow=courseflow)
            if result:
                steps += 1
                continue
            # Fall through if exam handler could not run

        node = _current_node(courseflow, nodes)
        if not node:
            logger.warning("   No current node in courseflow")
            return "error"

        if node.type == "PAGE":
            logger.info(
                f"── Step {steps + 1} ── PAGE · {node.title} "
                f"(idx={node.page_idx + 1}, edu={node.educational_seconds:.0f}s, "
                f"video={node.has_video})"
            )
            ok = await handle_page_node(page, logger, node)
            steps += 1
            if not ok:
                logger.error(f"   Failed to advance page {node.id}")
                return "error"
            continue

        if node.type == "VIDEO":
            logger.info(f"── Step {steps + 1} ── VIDEO · {node.title}")
            await handle_page_node(page, logger, node)
            steps += 1
            continue

        logger.warning(f"   Unhandled node type={node.type} id={node.id}")
        return "error"
