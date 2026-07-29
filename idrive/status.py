"""Live status file for CLI + menubar (idrive_status.json)."""

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

from idrive.config import MAX_STEPS, ROOT_DIR, STATUS_FILE
from idrive.models import ProgressSnapshot
from idrive.progress_display import break_is_active, progress_bar
from idrive.throughput import format_pace_log_line, update_throughput_fields


def _default_status() -> dict[str, Any]:
    return {
        "updated_at": None,
        "state": "idle",
        "course_title": "",
        "page_count": 0,
        "total_pages": 0,
        "pages_remaining": 0,
        "complete_percent": 0.0,
        "progress_bar": progress_bar(0),
        "current_level": 0,
        "current_chapter": 0,
        "current_page": 0,
        "current_title": "",
        "active_daily_seconds": 0,
        "break_minutes": 0,
        "break_end_date": None,
        "break_active": False,
        "active_seconds_until_break": 0,
        "chapter_percent": None,
        "chapter_time_left": "",
        "last_step": "",
        "last_message": "",
        "session_steps": 0,
        "max_steps": MAX_STEPS,
        "url": "",
        "session_started_at": None,
        "session_start_pages": 0,
        "page_marks": [],
        "pages_this_session": 0,
        "session_elapsed_s": 0,
        "pages_per_min_recent": 0.0,
        "pages_per_min_session": 0.0,
        "eta_minutes": None,
        "pace_label": "",
    }


def load_status() -> dict[str, Any]:
    if not os.path.exists(STATUS_FILE):
        return _default_status()
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return _default_status()


def publish_status(**fields: Any) -> dict[str, Any]:
    """Merge fields into idrive_status.json for menubar polling."""
    data = load_status()
    data.update(fields)
    data["updated_at"] = datetime.now(timezone.utc).isoformat()

    pct = float(data.get("complete_percent", 0) or 0)
    data["progress_bar"] = progress_bar(pct)

    pc = int(data.get("page_count", 0) or 0)
    tp = int(data.get("total_pages", 0) or 0)
    data["pages_remaining"] = max(0, tp - pc) if tp else 0

    if data.get("break_end_date"):
        snap = ProgressSnapshot(
            progress_id="",
            course_title="",
            current_level=0,
            current_chapter=0,
            current_page=0,
            current_title="",
            page_count=0,
            total_pages=0,
            break_end_date=data.get("break_end_date"),
        )
        data["break_active"] = break_is_active(snap)
    else:
        data["break_active"] = bool(data.get("break_active"))

    update_throughput_fields(data)

    try:
        tmp = STATUS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, STATUS_FILE)
    except OSError:
        pass
    return data


def publish_from_snapshot(
    snap: ProgressSnapshot,
    *,
    state: str = "running",
    last_step: str = "",
    last_message: str = "",
    chapter_percent: Optional[float] = None,
    chapter_time_left: str = "",
    url: str = "",
    session_steps: int = 0,
) -> dict[str, Any]:
    ch_pct = chapter_percent
    if ch_pct is not None and ch_pct <= 1:
        ch_pct = float(ch_pct) * 100
    extra: dict[str, Any] = {}
    if last_step == "session_start":
        extra["session_started_at"] = datetime.now(timezone.utc).isoformat()
        extra["session_start_pages"] = snap.page_count
        extra["page_marks"] = []
    return publish_status(
        **extra,
        state=state,
        course_title=snap.course_title,
        page_count=snap.page_count,
        total_pages=snap.total_pages,
        complete_percent=snap.complete_percent,
        current_level=snap.current_level,
        current_chapter=snap.current_chapter,
        current_page=snap.current_page,
        current_title=snap.current_title,
        active_daily_seconds=snap.active_daily_seconds,
        break_minutes=snap.break_minutes,
        break_end_date=snap.break_end_date,
        active_seconds_until_break=snap.active_seconds_until_break,
        chapter_percent=ch_pct,
        chapter_time_left=chapter_time_left or "",
        last_step=last_step,
        last_message=last_message,
        url=url,
        session_steps=session_steps,
        max_steps=MAX_STEPS,
    )


def publish_heartbeat(
    *,
    last_step: str = "",
    last_message: str = "",
    url: str = "",
    state: str = "running",
) -> dict[str, Any]:
    """Light refresh for menubar during timers/video — no API call."""
    data = load_status()
    fields = {
        "state": state,
        "last_step": last_step,
        "last_message": last_message,
        "url": url or data.get("url", ""),
        "course_title": data.get("course_title", ""),
        "page_count": data.get("page_count", 0),
        "total_pages": data.get("total_pages", 0),
        "complete_percent": data.get("complete_percent", 0),
        "current_level": data.get("current_level", 0),
        "current_chapter": data.get("current_chapter", 0),
        "current_page": data.get("current_page", 0),
        "current_title": data.get("current_title", ""),
        "session_started_at": data.get("session_started_at"),
        "session_start_pages": data.get("session_start_pages", 0),
        "page_marks": data.get("page_marks", []),
    }
    return publish_status(**fields)


def format_work_summary(data: dict[str, Any]) -> str:
    pc = int(data.get("page_count", 0) or 0)
    tp = int(data.get("total_pages", 0) or 0)
    rem = int(data.get("pages_remaining", 0) or 0)
    pct = float(data.get("complete_percent", 0) or 0)
    bar = data.get("progress_bar") or progress_bar(pct)
    if tp:
        return f"{bar} {pct:.1f}% · {pc}/{tp} pages · {rem} left"
    return f"{bar} {pct:.1f}%"
