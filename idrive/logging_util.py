"""Structured logging, events, and CLI status for iDrive bot."""

import json
import logging
import sys
from datetime import date, datetime
from typing import Any, Optional

from idrive.config import EVENTS_FILE, LOG_FILE
from idrive.models import ProgressSnapshot
from idrive.progress_display import (
    format_break_wait_line,
    format_limits_lines,
    format_progress_line,
    progress_bar,
)

_status_active = False


class TerminalLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        global _status_active
        try:
            msg = self.format(record)
            if _status_active:
                sys.stderr.write("\n")
                _status_active = False
            sys.stderr.write(msg + "\n")
            sys.stderr.flush()
        except Exception:
            self.handleError(record)


def setup_logging(name: str = "idrive") -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8")],
        force=True,
    )
    logger = logging.getLogger(name)
    if sys.stderr.isatty():
        handler = TerminalLogHandler()
        handler.setLevel(logging.INFO)
        logger.addHandler(handler)
    return logger


def clear_status_line() -> None:
    global _status_active
    if _status_active:
        sys.stderr.write("\n")
        sys.stderr.flush()
        _status_active = False


def write_status_line(text: str) -> None:
    global _status_active
    if not sys.stderr.isatty():
        return
    sys.stderr.write("\r\033[K" + text)
    sys.stderr.flush()
    _status_active = True


def log_event(event: str, **kwargs: Any) -> dict[str, Any]:
    record = {
        "ts": datetime.now().isoformat(),
        "date": date.today().isoformat(),
        "event": event,
        **kwargs,
    }
    with open(EVENTS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return record


def print_banner(logger: logging.Logger, progress: Optional[dict[str, Any]] = None) -> None:
    clear_status_line()
    lines = [
        "",
        "╔══════════════════════════════════════════════════════════════╗",
        "║           iDriveSafely Course Automator — Full Loop          ║",
        "╚══════════════════════════════════════════════════════════════╝",
        "",
    ]
    if progress:
        pct = float(progress.get("complete_percent", 0) or 0)
        pages = progress.get("page_count", 0)
        total = progress.get("total_pages", 0)
        remaining = max(0, total - pages) if total else 0
        bar = progress_bar(pct)
        lines.extend([
            f"  Course     : {progress.get('course_title', '—')}",
            f"  Progress   : {bar} {pct:.1f}%",
            f"              : {pages}/{total} pages done · {remaining} remaining",
            f"  Position   : Level {progress.get('current_level')} · "
            f"Ch {progress.get('current_chapter')} · Pg {progress.get('current_page')}",
            f"  Task       : {progress.get('current_title', '—')}",
        ])
        active = int(progress.get("active_daily_seconds", 0) or 0)
        m, s = divmod(active, 60)
        lines.append(f"  Active today: {m}m {s}s")
        if progress.get("break_minutes"):
            lines.append(
                f"  Break rule : {progress.get('break_minutes')} min mandatory break per session limit"
            )
        if progress.get("active_seconds_until_break"):
            lines.append(
                f"  Next break : in {progress.get('active_seconds_until_break')}s of active time"
            )
        from idrive.config import MAX_STEPS
        if MAX_STEPS:
            lines.append(f"  Step limit : {MAX_STEPS} pages this session (IDRIVE_MAX_STEPS)")
        lines.append("")
    lines.append(f"  Log file   : {LOG_FILE}")
    lines.append(f"  Events     : {EVENTS_FILE}")
    lines.append("")
    for line in lines:
        logger.info(line)
