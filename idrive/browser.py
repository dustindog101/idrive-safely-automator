"""Playwright browser helpers — login, modals, navigation."""

import asyncio
from typing import Optional

from playwright.async_api import Page, TimeoutError as PWTimeout

from idrive.config import EMAIL, PASSWORD, WEB_ORIGIN


class BrowserSession:
    """Holds page + session token extracted after login."""

    def __init__(self, page: Page, session_token: str, progress_id: str, user_id: str):
        self.page = page
        self.session_token = session_token
        self.progress_id = progress_id
        self.user_id = user_id


async def login(page: Page, logger) -> BrowserSession:
    if not EMAIL or not PASSWORD:
        raise RuntimeError("Set IDRIVE_EMAIL and IDRIVE_PASSWORD in .env")

    logger.info("▶ Login — opening sign-in page")
    await page.goto(f"{WEB_ORIGIN}/user/signin", wait_until="networkidle", timeout=90000)
    await page.wait_for_timeout(1000)

    email = page.locator("#email")
    password = page.locator("#password")
    await email.click()
    await email.fill("")
    await email.type(EMAIL, delay=25)
    await email.blur()
    await password.click()
    await password.fill("")
    await password.type(PASSWORD, delay=25)
    await password.blur()
    await page.wait_for_timeout(800)

    sign_in = page.locator("button:has-text('Sign In')")
    if await sign_in.is_disabled():
        logger.warning("   Sign In still disabled — triggering input events")
        await page.evaluate(
            """() => {
            document.querySelector('#email').dispatchEvent(new Event('input', {bubbles: true}));
            document.querySelector('#password').dispatchEvent(new Event('input', {bubbles: true}));
        }"""
        )
        await page.wait_for_timeout(500)

    await sign_in.click()
    try:
        await page.wait_for_url(lambda u: "signin" not in u, timeout=45000)
    except PWTimeout:
        raise RuntimeError("Login timed out — check credentials or captcha")

    logger.info(f"   Logged in → {page.url}")

    session = await page.evaluate(
        """() => {
        const u = JSON.parse(localStorage.getItem('ace-redux-user') || '{}');
        return {sessionToken: u.sessionToken, progressId: u.defProgressId, userId: u._id};
    }"""
    )
    if not session.get("sessionToken"):
        raise RuntimeError("Login succeeded but no session token in localStorage")

    return BrowserSession(
        page=page,
        session_token=session["sessionToken"],
        progress_id=session["progressId"],
        user_id=session["userId"],
    )


async def dismiss_modals(page: Page, logger) -> None:
    modal = page.locator("[data-test=modalOverlay]")
    if await modal.count() and await modal.first.is_visible():
        inner = modal.locator(
            "button:has-text('Dismiss'), button:has-text('Close'), "
            "[data-test=modalCloseButton], button[aria-label='Close']"
        )
        if await inner.count():
            logger.info("   Dismissed modal overlay")
            await inner.first.click()
            await page.wait_for_timeout(1200)


async def scroll_keepalive(page: Page, logger) -> None:
    try:
        pct = 0.3 + (hash(str(page.url)) % 5) * 0.1
        await page.evaluate(
            f"window.scrollTo({{top: document.body.scrollHeight*{pct:.2f}, behavior:'smooth'}})"
        )
        await page.wait_for_timeout(400)
        await page.evaluate("window.scrollTo({top: 0, behavior:'smooth'})")
        logger.debug("   ↕ scroll keepalive")
    except Exception as e:
        logger.debug(f"   scroll err: {e}")


async def handle_chapter_complete_if_needed(page, logger) -> bool:
    """Advance past chapter-complete interstitial."""
    if "/courseflow/complete/" not in page.url:
        return False
    logger.info("▶ Chapter complete — continuing")
    await dismiss_modals(page, logger)
    for sel in (
        "[data-test=courseflow-forward]",
        "button:has-text('Continue')",
        "button:has-text('Next')",
    ):
        btn = page.locator(sel)
        if await btn.count() and await btn.first.is_visible():
            if await btn.first.is_disabled():
                continue
            await btn.first.click()
            await page.wait_for_timeout(2500)
            logger.info(f"   → {page.url}")
            return True
    return False


async def navigate_courseflow_page(page: Page, node_id: str, logger) -> None:
    if "/courseflow/complete/" in page.url:
        await handle_chapter_complete_if_needed(page, logger)
    target = f"{WEB_ORIGIN}/courseflow/page/{node_id}"
    if node_id and node_id not in page.url:
        logger.info(f"   Navigate → {target}")
        await page.goto(target, wait_until="domcontentloaded", timeout=90000)
        await page.wait_for_timeout(1500)
    await dismiss_modals(page, logger)


async def next_button_state(page: Page) -> dict:
    return await page.evaluate(
        """() => {
        const btn = document.querySelector('[data-test=courseflow-forward]')
            || [...document.querySelectorAll('button')].find(b => /^next$/i.test((b.innerText||'').trim()));
        if (!btn) return {found: false};
        return {
            found: true,
            disabled: btn.disabled || btn.getAttribute('aria-disabled') === 'true',
            text: (btn.innerText || '').trim(),
        };
    }"""
    )


async def wait_for_next_enabled(
    page: Page, logger, timeout_s: float = 600, quiet: bool = False
) -> bool:
    import time

    start = time.monotonic()
    while time.monotonic() - start < timeout_s:
        state = await next_button_state(page)
        if state.get("found") and not state.get("disabled"):
            return True
        await page.wait_for_timeout(1000)
    if not quiet:
        logger.warning("   Next button never enabled within timeout")
    return False


async def click_courseflow_next(page: Page, logger) -> bool:
    """Click courseflow Next when enabled. Returns True if clicked."""
    await dismiss_modals(page, logger)
    btn = page.locator("[data-test=courseflow-forward]")
    if not await btn.count():
        btn = page.locator("button:has-text('Next')")
    if not await btn.count():
        logger.warning("   Next button not found")
        return False
    if await btn.first.is_disabled():
        logger.warning("   Next button disabled")
        return False
    prev_url = page.url
    logger.info("   Click Next")
    await btn.first.click()
    try:
        await page.wait_for_url(lambda u: u != prev_url, timeout=15000)
    except PWTimeout:
        await page.wait_for_timeout(2000)
    await page.wait_for_load_state("domcontentloaded")
    await page.wait_for_timeout(800)
    logger.info(f"   → {page.url}")
    return True


async def click_continue_learning(page: Page, logger) -> str:
    """Dashboard Continue → courseflow or exam. Returns resulting URL."""
    await dismiss_modals(page, logger)
    btn = page.locator("[data-test=continueLearningButton]")
    if not await btn.count():
        raise RuntimeError("Continue button not found on dashboard")
    label = await btn.first.get_attribute("aria-label") or "Continue"
    logger.info(f"▶ Continue — {label}")
    await btn.first.click(force=True)
    await page.wait_for_load_state("domcontentloaded")
    await page.wait_for_timeout(2500)
    logger.info(f"   Navigated → {page.url}")
    return page.url


async def click_continue_if_present(page: Page, logger, context: str = "") -> bool:
    for sel in ["button:has-text('Continue')", "a:has-text('Continue')"]:
        loc = page.locator(sel)
        if await loc.count() and await loc.first.is_visible():
            if await loc.first.is_disabled():
                continue
            logger.info(f"   Continue ({context})")
            await loc.first.click()
            await page.wait_for_timeout(2500)
            return True
    return False


def exam_question_url(
    progress_id: str,
    test_id: str,
    level_id: str,
    question_id: str,
    node_suffix: str,
) -> str:
    return (
        f"{WEB_ORIGIN}/acetest/test/{progress_id}/{test_id}/LEVEL/{level_id}/"
        f"question/{question_id}/{node_suffix}/"
    )


async def wait_for_break_end(break_end_iso: str, logger) -> None:
    import time
    from datetime import datetime, timezone

    from idrive.logging_util import write_status_line
    from idrive.progress_display import _fmt_duration

    try:
        end = datetime.fromisoformat(break_end_iso.replace("Z", "+00:00"))
    except ValueError:
        logger.warning(f"   Could not parse breakEndDate: {break_end_iso}")
        return

    now = datetime.now(timezone.utc)
    if end <= now:
        return

    wait_s = int((end - now).total_seconds())
    logger.info("")
    logger.info("╔══════════════════════════════════════════════════════════════╗")
    logger.info("║  ⏸ MANDATORY BREAK — course limit reached                    ║")
    logger.info("╚══════════════════════════════════════════════════════════════╝")
    logger.info(f"  Waiting {_fmt_duration(wait_s)} until {break_end_iso}")
    logger.info("  The bot will resume automatically when the break ends.")
    logger.info("")

    last_log = time.monotonic()
    while True:
        now = datetime.now(timezone.utc)
        remaining = int((end - now).total_seconds())
        if remaining <= 0:
            break
        write_status_line(f"iDrive · mandatory break · {_fmt_duration(remaining)} remaining")
        if time.monotonic() - last_log >= 60:
            logger.info(f"  ⏸ Break… {_fmt_duration(remaining)} remaining")
            last_log = time.monotonic()
        await asyncio.sleep(5)

    logger.info("  ✓ Break ended — resuming course")
