"""Session pace tracking — memory-light rolling window."""

from datetime import datetime, timezone
from typing import Any, Optional

MAX_PAGE_MARKS = 24
RECENT_WINDOW_S = 300  # 5 min for "current pace"


def _parse_ts(ts: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _fmt_pace(pages_per_min: float) -> str:
    if pages_per_min <= 0:
        return "—"
    if pages_per_min >= 1:
        return f"{pages_per_min:.1f} pg/min"
    # slower than 1/min — show as pages per hour
    pph = pages_per_min * 60
    return f"{pph:.1f} pg/hr"


def _fmt_eta_minutes(minutes: float) -> str:
    if minutes <= 0 or minutes > 60 * 24 * 30:
        return "—"
    if minutes < 60:
        return f"~{int(minutes)}m left"
    h, m = divmod(int(minutes), 60)
    return f"~{h}h {m}m left"


def update_throughput_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Append page mark if count rose; compute pace + ETA. Mutates data."""
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    pc = int(data.get("page_count", 0) or 0)

    if not data.get("session_started_at"):
        data["session_started_at"] = now_iso
        data["session_start_pages"] = pc

    marks: list[dict[str, Any]] = list(data.get("page_marks") or [])
    if not marks:
        marks.append({"ts": now_iso, "page_count": pc})
    elif pc > int(marks[-1].get("page_count", 0)):
        marks.append({"ts": now_iso, "page_count": pc})
    if len(marks) > MAX_PAGE_MARKS:
        marks = marks[-MAX_PAGE_MARKS:]
    data["page_marks"] = marks

    start_pages = int(data.get("session_start_pages", pc) or pc)
    pages_session = max(0, pc - start_pages)
    data["pages_this_session"] = pages_session

    started = _parse_ts(data.get("session_started_at", "") or "")
    session_elapsed_s = (now - started).total_seconds() if started else 0.0
    data["session_elapsed_s"] = int(session_elapsed_s)

    if session_elapsed_s >= 30 and pages_session > 0:
        ppm_session = pages_session / (session_elapsed_s / 60.0)
    else:
        ppm_session = 0.0
    data["pages_per_min_session"] = round(ppm_session, 2)

    # Recent pace: delta pages over marks within RECENT_WINDOW
    recent_ppm = 0.0
    if len(marks) >= 2:
        window_start = now.timestamp() - RECENT_WINDOW_S
        old_pc = pc
        old_ts = now.timestamp()
        for m in marks:
            dt = _parse_ts(m.get("ts", ""))
            if not dt:
                continue
            t = dt.timestamp()
            if t >= window_start:
                old_pc = int(m.get("page_count", old_pc))
                old_ts = t
                break
        delta = pc - old_pc
        span_s = max(1.0, now.timestamp() - old_ts)
        if delta > 0:
            recent_ppm = delta / (span_s / 60.0)
    data["pages_per_min_recent"] = round(recent_ppm, 2)

    rem = int(data.get("pages_remaining", 0) or 0)
    pace = recent_ppm if recent_ppm > 0 else ppm_session
    if pace > 0 and rem > 0:
        data["eta_minutes"] = round(rem / pace, 1)
    else:
        data["eta_minutes"] = None

    data["pace_label"] = format_pace_label(data)
    return data


def format_pace_label(data: dict[str, Any]) -> str:
    recent = float(data.get("pages_per_min_recent", 0) or 0)
    session = float(data.get("pages_per_min_session", 0) or 0)
    eta = data.get("eta_minutes")
    parts = []
    if recent > 0:
        parts.append(f"now {_fmt_pace(recent)}")
    if session > 0:
        parts.append(f"session {_fmt_pace(session)}")
    if eta is not None:
        parts.append(_fmt_eta_minutes(float(eta)))
    return " · ".join(parts) if parts else "warming up…"


def format_pace_log_line(data: dict[str, Any]) -> str:
    ps = int(data.get("pages_this_session", 0) or 0)
    elapsed = int(data.get("session_elapsed_s", 0) or 0)
    m, s = divmod(elapsed, 60)
    label = format_pace_label(data)
    return f"Pace: {label} · {ps} pages this session · {m}m {s}s elapsed"
