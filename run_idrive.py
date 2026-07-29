#!/usr/bin/env python3
"""
iDriveSafely Course Automator
=============================
Login → dashboard → courseflow loop (pages, videos, exams).

Usage:
    ./start.sh                  # recommended — preflight + live CLI + auto-restart
    ./run_idrive_cli.sh         # foreground only
    HEADED=1 ./start.sh         # visible browser

Logs:
    tail -f idrive_automation.log
    jq 'select(.event=="page_complete")' idrive_events.jsonl
"""

import asyncio
import os
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright

from idrive.api import IdriveApiError, IdriveClient
from idrive.browser import dismiss_modals, login, wait_for_break_end
from idrive.config import HEADED, MAX_STEPS, PID_FILE, WEB_ORIGIN
from idrive.courseflow import run_courseflow_loop
from idrive.errors import log_exception, log_fatal
from idrive.logging_util import clear_status_line, log_event, print_banner, setup_logging, write_status_line
from idrive.preflight import run_preflight


def write_pid() -> None:
    try:
        with open(PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass


def remove_pid() -> None:
    try:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
    except OSError:
        pass


def _break_active(prog: dict) -> bool:
    end = prog.get("breakEndDate")
    if not end:
        return False
    try:
        dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return dt > datetime.now(timezone.utc)
    except ValueError:
        return False


async def run_session(logger) -> int:
    os.environ.setdefault(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.path.expanduser("~/Library/Caches/ms-playwright"),
    )

    logger.info("▶ Launching Chromium (headless=%s)" % (not HEADED))

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not HEADED)
        context = await browser.new_context(viewport={"width": 1400, "height": 900})
        page = await context.new_page()

        try:
            session = await login(page, logger)
            api = IdriveClient(context.request, session.session_token)
            logger.info(f"   progressId={session.progress_id}")

            await page.goto(f"{WEB_ORIGIN}/dash/index", wait_until="domcontentloaded")
            await page.wait_for_timeout(2000)
            await dismiss_modals(page, logger)

            snap = await api.progress_snapshot(session.progress_id)
            banner_data = {
                "course_title": snap.course_title,
                "page_count": snap.page_count,
                "total_pages": snap.total_pages,
                "complete_percent": snap.complete_percent,
                "current_level": snap.current_level,
                "current_chapter": snap.current_chapter,
                "current_page": snap.current_page,
                "current_title": snap.current_title,
                "active_daily_seconds": snap.active_daily_seconds,
                "break_minutes": snap.break_minutes,
                "active_seconds_until_break": snap.active_seconds_until_break,
            }
            print_banner(logger, banner_data)
            log_event("session_start", progress_id=session.progress_id, **banner_data)
            from idrive.status import publish_from_snapshot

            publish_from_snapshot(
                snap,
                state="running",
                last_step="session_start",
                last_message=banner_data.get("current_title", ""),
            )

            if _break_active(snap.raw):
                logger.info("⏸ Mandatory break active before session start")
                await wait_for_break_end(snap.break_end_date or "", logger)

            if MAX_STEPS:
                logger.info(f"▶ Step limit: {MAX_STEPS} (unset IDRIVE_MAX_STEPS for unlimited)")
            else:
                logger.info("▶ Mode: continuous — runs until course complete or you stop (Ctrl+C)")

            write_status_line(
                f"iDrive · {snap.current_title} · "
                f"{snap.page_count}/{snap.total_pages} · "
                f"{snap.complete_percent:.0f}%"
            )

            logger.info("▶ Entering courseflow loop…")
            result = await run_courseflow_loop(session, api, logger)

            snap = await api.progress_snapshot(session.progress_id)
            clear_status_line()

            if result == "complete":
                logger.info("")
                logger.info("╔══════════════════════════════════════════════════════════════╗")
                logger.info("║  ✅ COURSE COMPLETE                                          ║")
                logger.info("╚══════════════════════════════════════════════════════════════╝")
            elif result == "stopped":
                logger.info(f"▶ Paused: step limit ({MAX_STEPS}) reached")
            elif result == "error":
                log_fatal(
                    logger,
                    "Courseflow stopped",
                    f"Could not advance at {page.url}",
                    ["Check log above for the failing step", "Try HEADED=1 ./start.sh"],
                )
                return 1

            logger.info(
                f"▶ Session summary: {result} · "
                f"{snap.page_count}/{snap.total_pages} pages · "
                f"{snap.complete_percent:.1f}% · {page.url}"
            )
            log_event(
                "session_end",
                result=result,
                page_count=snap.page_count,
                total_pages=snap.total_pages,
                complete_percent=snap.complete_percent,
                url=page.url,
            )
            return 0

        except IdriveApiError as e:
            log_exception(logger, "API request failed", e)
            return 1
        except Exception as e:
            log_exception(logger, "Unexpected failure", e)
            return 1
        finally:
            await browser.close()


def main() -> None:
    logger = setup_logging()
    write_pid()
    try:
        run_preflight(logger)
        code = asyncio.run(run_session(logger))
    except RuntimeError as e:
        if "Preflight" in str(e):
            sys.exit(1)
        log_exception(logger, "Startup", e)
        code = 1
    except KeyboardInterrupt:
        clear_status_line()
        logger.info("")
        logger.info("▶ Stopped by user (Ctrl+C)")
        code = 130
    finally:
        remove_pid()
    sys.exit(code)


if __name__ == "__main__":
    main()
