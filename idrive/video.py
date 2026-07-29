"""Video page handling — speed playback until Next enables."""

import asyncio
import time
from typing import Optional

from playwright.async_api import Page

from idrive.browser import scroll_keepalive, wait_for_next_enabled
from idrive.config import VIDEO_PLAYBACK_RATE
from idrive.status import format_work_summary, load_status, publish_heartbeat

HEARTBEAT_S = 5


async def _video_probe(page: Page) -> Optional[dict]:
    return await page.evaluate(
        """() => {
        const v = document.querySelector('video');
        if (!v) return null;
        return {
            duration: v.duration,
            currentTime: v.currentTime,
            ended: v.ended,
            paused: v.paused,
            rate: v.playbackRate,
        };
    }"""
    )


async def speed_watch_video(
    page: Page,
    logger,
    *,
    target_seconds: float = 0,
    playback_rate: float = VIDEO_PLAYBACK_RATE,
    timeout_s: float = 120,
) -> float:
    """Play video at high speed; return watched seconds (from element probe)."""
    logger.info(f"▶ Video — target ~{target_seconds:.0f}s at {playback_rate}x")

    started = await page.evaluate(
        """(rate) => {
        const v = document.querySelector('video');
        if (!v) return {ok: false};
        v.muted = true;
        v.playbackRate = rate;
        try { v.play(); } catch (e) { /* ignore */ }
        return {ok: true, duration: v.duration, rate: v.playbackRate};
    }""",
        playback_rate,
    )
    if not started.get("ok"):
        play_btn = page.locator(
            "[data-test*=play], button[aria-label*='Play'], .vjs-big-play-button"
        )
        if await play_btn.count():
            await play_btn.first.click()
            await page.wait_for_timeout(500)
            started = await page.evaluate(
                """(rate) => {
                const v = document.querySelector('video');
                if (!v) return {ok: false};
                v.muted = true;
                v.playbackRate = rate;
                v.play();
                return {ok: true, duration: v.duration};
            }""",
                playback_rate,
            )

    if not started.get("ok"):
        logger.warning("   No <video> element — relying on educational timer")
        return 0.0

    duration = float(started.get("duration") or target_seconds or 60)
    goal = target_seconds if target_seconds > 0 else duration
    start = time.monotonic()
    last_scroll = start
    last_hb = start

    while time.monotonic() - start < timeout_s:
        probe = await _video_probe(page)
        if probe:
            ct = float(probe.get("currentTime") or 0)
            if probe.get("ended") or ct >= goal - 0.5:
                logger.info(f"   Video complete ({ct:.1f}s / {duration:.1f}s)")
                break
            if time.monotonic() - last_scroll > 90:
                await scroll_keepalive(page, logger)
                last_scroll = time.monotonic()
        if time.monotonic() - last_hb >= HEARTBEAT_S:
            st = load_status()
            msg = f"video {probe.get('currentTime', 0):.0f}/{duration:.0f}s" if probe else "video"
            publish_heartbeat(last_step="video", last_message=msg, url=page.url)
            last_hb = time.monotonic()
        if await wait_for_next_enabled(page, logger, timeout_s=1, quiet=True):
            logger.info("   Next enabled during video")
            break
        await asyncio.sleep(0.5)

    probe = await _video_probe(page)
    return float((probe or {}).get("currentTime") or 0)
