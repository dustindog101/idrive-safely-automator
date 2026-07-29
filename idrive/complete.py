"""Chapter / section COMPLETE interstitial — UI click + API advance."""

from typing import Optional

from idrive.api import IdriveApiError, IdriveClient
from idrive.browser import BrowserSession, click_continue_learning, dismiss_modals
from idrive.config import WEB_ORIGIN
from idrive.logging_util import log_event
from idrive.models import CourseNode


def is_complete_node(node: CourseNode) -> bool:
    return node.type == "COMPLETE" or str(node.id).startswith("COMPLETE_")


async def _click_complete_ui(page, logger) -> bool:
    await dismiss_modals(page, logger)
    selectors = (
        "[data-test=courseflow-forward]",
        "button:has-text('Continue')",
        "button:has-text('Next')",
        "button:has-text('Start')",
        "button:has-text('Continue Learning')",
        "a:has-text('Continue')",
        "a:has-text('Next')",
    )
    for sel in selectors:
        btn = page.locator(sel)
        if not await btn.count():
            continue
        try:
            if not await btn.first.is_visible():
                continue
            if await btn.first.is_disabled():
                continue
            label = (await btn.first.inner_text() or sel).strip()[:40]
            logger.info(f"   Click «{label}» on complete screen")
            prev = page.url
            await btn.first.click()
            try:
                await page.wait_for_url(lambda u: u != prev, timeout=15000)
            except Exception:
                await page.wait_for_timeout(2500)
            await page.wait_for_load_state("domcontentloaded")
            logger.info(f"   → {page.url}")
            return True
        except Exception as e:
            logger.debug(f"   complete button {sel} failed: {e}")
    return False


async def _advance_complete_api(
    session: BrowserSession,
    api: IdriveClient,
    logger,
    courseflow: dict,
    node: CourseNode,
) -> bool:
    cache_key = courseflow.get("chapterCacheKey")
    if not cache_key:
        logger.warning("   No chapterCacheKey for COMPLETE advance")
        return False
    try:
        logger.info("   Advancing COMPLETE node via API…")
        result = await api.courseflow_advance(
            session.progress_id,
            cache_key,
            node.id,
            "COMPLETE",
        )
        next_id = result.get("currentNodeId", "")
        log_event("complete_advance", node_id=node.id, next_node_id=next_id)
        page = session.page
        if next_id and str(next_id).startswith("COMPLETE_"):
            target = f"{WEB_ORIGIN}/courseflow/complete/{next_id}"
            await page.goto(target, wait_until="domcontentloaded", timeout=90000)
            await page.wait_for_timeout(1500)
        elif next_id:
            nodes = result.get("nodeList") or []
            next_type = nodes[0].get("type", "") if nodes else ""
            if next_type == "TEST":
                await click_continue_learning(page, logger)
            else:
                target = f"{WEB_ORIGIN}/courseflow/page/{next_id}"
                await page.goto(target, wait_until="domcontentloaded", timeout=90000)
                await page.wait_for_timeout(1500)
        return True
    except IdriveApiError as e:
        logger.warning(f"   API COMPLETE advance failed: {e}")
        return False


async def handle_complete_node(
    session: BrowserSession,
    api: IdriveClient,
    logger,
    courseflow: dict,
    node: CourseNode,
) -> bool:
    """Dismiss chapter-complete / section-complete screen and move forward."""
    page = session.page
    logger.info(f"▶ Section complete — advancing ({node.id})")

    complete_url = f"{WEB_ORIGIN}/courseflow/complete/{node.id}"
    if "/courseflow/complete/" not in page.url:
        logger.info(f"   Open complete screen → {complete_url}")
        await page.goto(complete_url, wait_until="domcontentloaded", timeout=90000)
        await page.wait_for_timeout(1500)

    if await _click_complete_ui(page, logger):
        if "/courseflow/complete/" not in page.url:
            return True

    if await _advance_complete_api(session, api, logger, courseflow, node):
        if "/courseflow/complete/" not in page.url:
            return True

    # Still on complete — retry UI once after API
    if await _click_complete_ui(page, logger):
        return True

    logger.info("   Fallback: dashboard Continue Learning")
    await page.goto(f"{WEB_ORIGIN}/dash/index", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    await dismiss_modals(page, logger)
    await click_continue_learning(page, logger)
    return "/courseflow/complete/" not in page.url


async def handle_complete_if_stuck(
    session: BrowserSession,
    api: IdriveClient,
    logger,
    courseflow: Optional[dict] = None,
) -> bool:
    """If browser is on a complete URL, try to advance (no node context)."""
    page = session.page
    if "/courseflow/complete/" not in page.url:
        return False
    node_id = page.url.rstrip("/").split("/courseflow/complete/")[-1].split("?")[0]
    if not node_id:
        return False
    node = CourseNode(
        id=node_id,
        type="COMPLETE",
        link_id="",
        page_idx=0,
        educational_seconds=0,
    )
    cf = courseflow or {}
    return await handle_complete_node(session, api, logger, cf, node)
