"""Reading / content PAGE nodes — timers, scroll keepalive, Next."""

import asyncio
import time

from idrive.browser import (
    click_courseflow_next,
    navigate_courseflow_page,
    scroll_keepalive,
    wait_for_next_enabled,
)
from idrive.config import SCROLL_KEEPALIVE_S
from idrive.logging_util import log_event, write_status_line
from idrive.models import CourseNode
from idrive.status import format_work_summary, load_status, publish_heartbeat
from idrive.video import speed_watch_video

HEARTBEAT_S = 5


async def wait_educational_timer(page, logger, seconds: float) -> None:
    if seconds <= 0:
        return
    logger.info(f"   Reading timer — {seconds:.0f}s")
    start = time.monotonic()
    last_scroll = start
    last_status = start
    last_hb = start
    while time.monotonic() - start < seconds + 2:
        elapsed = time.monotonic() - start
        if elapsed >= seconds:
            break
        if time.monotonic() - last_scroll >= SCROLL_KEEPALIVE_S:
            await scroll_keepalive(page, logger)
            last_scroll = time.monotonic()
        if time.monotonic() - last_status >= 10:
            st = load_status()
            write_status_line(
                f"iDrive · {format_work_summary(st)} · reading {elapsed:.0f}/{seconds:.0f}s"
            )
            last_status = time.monotonic()
        if time.monotonic() - last_hb >= HEARTBEAT_S:
            publish_heartbeat(
                last_step="reading",
                last_message=f"{elapsed:.0f}/{seconds:.0f}s",
                url=page.url,
            )
            last_hb = time.monotonic()
        await asyncio.sleep(1)
    logger.info(f"   Timer complete ({min(elapsed, seconds):.0f}s)")


async def handle_page_node(page, logger, node: CourseNode) -> bool:
    """Process a PAGE node (text or embedded video). Returns True if Next clicked."""
    title = node.title or node.id
    logger.info(
        f"▶ Page [{node.page_idx + 1}] {title} "
        f"(edu={node.educational_seconds:.0f}s video={node.has_video})"
    )

    await navigate_courseflow_page(page, node.id, logger)

    if node.has_video:
        video_target = node.video_seconds if node.video_seconds > 0 else 30
        await speed_watch_video(page, logger, target_seconds=video_target)
        if not await wait_for_next_enabled(page, logger, timeout_s=3, quiet=True):
            await wait_educational_timer(page, logger, node.educational_seconds)
    else:
        await wait_educational_timer(page, logger, node.educational_seconds)

    if not await wait_for_next_enabled(page, logger):
        return False

    clicked = await click_courseflow_next(page, logger)
    if clicked:
        log_event(
            "page_complete",
            node_id=node.id,
            title=title,
            page_idx=node.page_idx,
            has_video=node.has_video,
        )
    return clicked
