"""Format course progress and limits for CLI output."""

from datetime import datetime, timezone
from typing import Optional

from idrive.config import MAX_STEPS
from idrive.models import ProgressSnapshot


def _fmt_duration(seconds: int) -> str:
    if seconds <= 0:
        return "0s"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def progress_bar(percent: float, width: int = 24) -> str:
    pct = max(0.0, min(100.0, percent))
    filled = int(width * pct / 100)
    return "█" * filled + "░" * (width - filled)


def format_progress_line(snap: ProgressSnapshot) -> str:
    if snap.total_pages:
        return (
            f"{snap.page_count}/{snap.total_pages} pages complete "
            f"({snap.complete_percent:.1f}%) · {snap.pages_remaining} remaining"
        )
    return f"{snap.complete_percent:.1f}% complete"


def format_position_line(snap: ProgressSnapshot) -> str:
    return (
        f"Level {snap.current_level} · Chapter {snap.current_chapter} · "
        f"Page {snap.current_page} · {snap.current_title}"
    )


def format_limits_lines(snap: ProgressSnapshot) -> list[str]:
    lines: list[str] = []
    if MAX_STEPS:
        lines.append(f"Session step limit: {MAX_STEPS} pages (IDRIVE_MAX_STEPS)")
    if snap.break_minutes:
        lines.append(f"Mandatory break: {snap.break_minutes} min when session limit is reached")
    if snap.active_seconds_until_break > 0:
        lines.append(
            f"Time until next break: {_fmt_duration(snap.active_seconds_until_break)}"
        )
    if snap.break_seconds_until_active > 0:
        lines.append(
            f"Break cooldown remaining: {_fmt_duration(snap.break_seconds_until_active)}"
        )
    lines.append(f"Active time today: {_fmt_duration(snap.active_daily_seconds)}")
    return lines


def break_is_active(snap: ProgressSnapshot) -> bool:
    end = snap.break_end_date
    if not end:
        return False
    try:
        dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return dt > datetime.now(timezone.utc)
    except ValueError:
        return False


def format_break_wait_line(snap: ProgressSnapshot) -> Optional[str]:
    if not break_is_active(snap):
        return None
    end = snap.break_end_date
    if not end:
        return None
    try:
        dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        wait_s = int((dt - datetime.now(timezone.utc)).total_seconds())
        if wait_s <= 0:
            return None
        return f"Mandatory break — resuming in {_fmt_duration(wait_s)} (until {end})"
    except ValueError:
        return f"Mandatory break active until {end}"


def log_progress_snapshot(logger, snap: ProgressSnapshot, header: str = "Progress") -> None:
    from idrive.status import format_work_summary, publish_from_snapshot

    bar = progress_bar(snap.complete_percent)
    summary = format_work_summary(
        {
            "page_count": snap.page_count,
            "total_pages": snap.total_pages,
            "pages_remaining": snap.pages_remaining,
            "complete_percent": snap.complete_percent,
            "progress_bar": bar,
        }
    )
    logger.info(f"  [{header}] {summary}")
    logger.info(f"  [{header}] Total work: {snap.total_pages} pages required · {snap.page_count} done · {snap.pages_remaining} remaining")
    logger.info(f"  [{header}] {format_position_line(snap)}")
    for line in format_limits_lines(snap):
        logger.info(f"  [limits] {line}")
    publish_from_snapshot(snap, state="running", last_step=header)
    from idrive.status import load_status
    from idrive.throughput import format_pace_log_line

    logger.info(f"  [pace] {format_pace_log_line(load_status())}")
