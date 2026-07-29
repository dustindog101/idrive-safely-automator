#!/usr/bin/env python3
"""iDriveSafely Course Automator — macOS menu bar app (rumps)."""

import json
import os
import re
import socket
import subprocess
import sys
import time
from collections import deque
from datetime import datetime, timezone

import rumps

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
EVENTS_FILE = os.path.join(ROOT_DIR, "idrive_events.jsonl")
STATUS_FILE = os.path.join(ROOT_DIR, "idrive_status.json")
LOG_FILE = os.path.join(ROOT_DIR, "idrive_automation.log")
BOT_PID_FILE = os.path.join(ROOT_DIR, "idrive_bot.pid")
ENV_FILE = os.path.join(ROOT_DIR, ".env")
START_SCRIPT = os.path.join(ROOT_DIR, "start.sh")

BOT_START_GRACE_S = 25
BOT_RESTART_COOLDOWN_S = 60
WATCHDOG_MAX_RESTARTS = 3
WATCHDOG_RESTART_WINDOW_S = 300
_HISTORY_SKIP = frozenset({"scroll_keepalive"})

_MALLOC_ENV_KEYS = (
    "MallocStackLogging", "MallocStackLoggingNoCompact", "MallocScribble",
    "MallocGuardEdges", "MALLOC_STACK_LOGGING",
)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def _read_bot_pid() -> int | None:
    try:
        with open(BOT_PID_FILE, encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return None


def _subprocess_env(extra=None) -> dict:
    env = os.environ.copy()
    for key in _MALLOC_ENV_KEYS:
        env.pop(key, None)
    env.setdefault(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.path.expanduser("~/Library/Caches/ms-playwright"),
    )
    if extra:
        env.update(extra)
    return env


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


def _break_remaining_iso(end_iso: str) -> int:
    try:
        end = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
        return max(0, int((end - datetime.now(timezone.utc)).total_seconds()))
    except ValueError:
        return 0


def enforce_single_instance():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 49154))
    except socket.error:
        sys.stderr.write("⚠️ iDrive menu bar already running.\n")
        sys.exit(0)


class IdriveMenuApp(rumps.App):
    def __init__(self):
        super().__init__(name="iDrive Bot", title="🚗 iDrive…", quit_button=None)
        self.status = {}
        self.headed_mode = os.getenv("HEADED", "0") not in ("0", "false", "False")
        self.watchdog_enabled = True
        self.user_paused = False
        self._bot_pid: int | None = None
        self._last_bot_start = 0.0
        self._watchdog_restarts: list[float] = []
        self._watchdog_armed = False
        self._watchdog_backoff = False
        self._watchdog_suppressed_until = 0.0
        self.last_crash_time = 0.0
        self._events_cache: list = []
        self._events_mtime = 0.0
        self._status_mtime = 0.0
        self._last_events_poll = 0.0
        self._EVENTS_POLL_S = 10.0

        self.item_status = rumps.MenuItem("⚙️ Initializing…")

        self.menu_progress = rumps.MenuItem("📊 Course Progress")
        self.item_prog_bar = rumps.MenuItem("░░░░░░░░░░ 0%")
        self.item_prog_pages = rumps.MenuItem("• Pages: 0 / 0 (0 remaining)")
        self.item_prog_pace = rumps.MenuItem("• Pace: warming up…")
        self.item_prog_position = rumps.MenuItem("• Position: —")
        self.item_prog_chapter = rumps.MenuItem("• Chapter: —")
        self.menu_progress.update([
            self.item_prog_bar,
            self.item_prog_pages,
            self.item_prog_pace,
            self.item_prog_position,
            self.item_prog_chapter,
        ])

        self.menu_limits = rumps.MenuItem("⏱️ Limits & Time")
        self.item_limit_break = rumps.MenuItem("• Break rule: —")
        self.item_limit_today = rumps.MenuItem("• Active today: 0m")
        self.item_limit_until_break = rumps.MenuItem("• Until next break: —")
        self.item_limit_break_wait = rumps.MenuItem("• Break countdown: —")
        self.menu_limits.update([
            self.item_limit_break,
            self.item_limit_today,
            self.item_limit_until_break,
            self.item_limit_break_wait,
        ])

        self.menu_task = rumps.MenuItem("📌 Current Task")
        self.item_task = rumps.MenuItem("• None")
        self.item_url = rumps.MenuItem("• URL: —")
        self.menu_task.update([self.item_task, self.item_url])

        self.menu_history = rumps.MenuItem("📜 Recent Events")
        self.menu_history.add(rumps.MenuItem("No events yet"))

        self.menu_settings = rumps.MenuItem("⚙️ Settings")
        self.item_set_headed = rumps.MenuItem(
            "👁️ Browser: Headless", callback=self.toggle_headed
        )
        self.item_set_watchdog = rumps.MenuItem(
            "🛡️ Watchdog: ON", callback=self.toggle_watchdog
        )
        self.item_set_env = rumps.MenuItem("✏️ Edit .env", callback=self.edit_env)
        self.menu_settings.update([
            self.item_set_headed,
            self.item_set_watchdog,
            None,
            self.item_set_env,
        ])

        self.item_bot_toggle = rumps.MenuItem("▶️ Start Bot", callback=self.toggle_bot)
        self.item_open_site = rumps.MenuItem("🌐 Open iDriveSafely", callback=self.open_site)
        self.item_open_log = rumps.MenuItem("📋 Open Log", callback=self.open_log)
        self.item_quit_bar = rumps.MenuItem("Close Menubar (bot keeps running)", callback=self.quit_bar_only)
        self.item_quit_all = rumps.MenuItem("Quit All", callback=self.quit_all)

        self.menu = [
            self.item_status,
            None,
            self.menu_progress,
            self.menu_limits,
            self.menu_task,
            self.menu_history,
            self.menu_settings,
            None,
            self.item_bot_toggle,
            self.item_open_site,
            self.item_open_log,
            None,
            self.item_quit_bar,
            self.item_quit_all,
        ]

        self.sync_headed_ui()
        self.ensure_bot_on_start()
        self._watchdog_armed = True
        self.update_state(None)

    def is_bot_running(self) -> bool:
        pid = _read_bot_pid() or self._bot_pid
        if pid and _pid_alive(pid):
            self._bot_pid = pid
            return True
        try:
            res = subprocess.run(
                ["pgrep", "-f", "run_idrive.py"],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0 and res.stdout.strip():
                self._bot_pid = int(res.stdout.strip().splitlines()[0])
                return True
        except Exception:
            pass
        self._bot_pid = None
        return False

    def start_bot(self):
        self.user_paused = False
        self._watchdog_suppressed_until = 0.0
        env = _subprocess_env({"HEADED": "1" if self.headed_mode else "0"})
        subprocess.Popen(
            [START_SCRIPT],
            cwd=ROOT_DIR,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self._last_bot_start = time.time()
        time.sleep(1.0)
        self.is_bot_running()
        self.update_toggle()

    def stop_bot(self, user: bool = True):
        if user:
            self.user_paused = True
            self._watchdog_suppressed_until = time.time() + 300
        pid = _read_bot_pid() or self._bot_pid
        if pid and _pid_alive(pid):
            try:
                os.kill(pid, 15)
            except OSError:
                pass
        subprocess.run(["pkill", "-f", "run_idrive.py"], check=False)
        subprocess.run(["pkill", "-f", "start.sh"], check=False)
        time.sleep(0.5)
        try:
            if os.path.exists(BOT_PID_FILE):
                os.remove(BOT_PID_FILE)
        except OSError:
            pass
        self._bot_pid = None
        self.update_toggle()

    def ensure_bot_on_start(self):
        if not self.is_bot_running():
            self.start_bot()

    def update_toggle(self):
        if self.is_bot_running():
            self.item_bot_toggle.title = "⏹ Stop Bot"
        else:
            self.item_bot_toggle.title = "▶️ Start Bot"

    def toggle_bot(self, _):
        if self.is_bot_running():
            self.stop_bot(user=True)
            rumps.notification("iDrive Bot", "Stopped", "Automation paused.")
        else:
            self.start_bot()
            rumps.notification("iDrive Bot", "Started", "Automation running in background.")

    def toggle_headed(self, _):
        self.headed_mode = not self.headed_mode
        val = "1" if self.headed_mode else "0"
        if os.path.exists(ENV_FILE):
            with open(ENV_FILE, encoding="utf-8") as f:
                content = f.read()
            if re.search(r"^HEADED=", content, re.M):
                content = re.sub(r"^HEADED=.*$", f"HEADED={val}", content, flags=re.M)
            else:
                content += f"\nHEADED={val}\n"
            with open(ENV_FILE, "w", encoding="utf-8") as f:
                f.write(content)
        os.environ["HEADED"] = val
        self.sync_headed_ui()
        rumps.notification(
            "iDrive Settings",
            "Browser mode",
            "Headed (visible)" if self.headed_mode else "Headless",
        )

    def sync_headed_ui(self):
        self.item_set_headed.title = (
            "👁️ Browser: Headed" if self.headed_mode else "👁️ Browser: Headless"
        )

    def toggle_watchdog(self, _):
        self.watchdog_enabled = not self.watchdog_enabled
        self.item_set_watchdog.title = (
            f"🛡️ Watchdog: {'ON' if self.watchdog_enabled else 'OFF'}"
        )

    def edit_env(self, _):
        if not os.path.exists(ENV_FILE):
            ex = os.path.join(ROOT_DIR, ".env.example")
            if os.path.exists(ex):
                import shutil
                shutil.copy(ex, ENV_FILE)
        subprocess.run(["open", ENV_FILE])

    def open_site(self, _):
        subprocess.run(["open", "https://app.idrivesafely.com/dash/index"])

    def open_log(self, _):
        if os.path.exists(LOG_FILE):
            subprocess.run(["open", LOG_FILE])

    def quit_bar_only(self, _):
        rumps.quit_application()

    def quit_all(self, _):
        self.stop_bot(user=True)
        rumps.quit_application()

    def _load_status(self) -> dict:
        if not os.path.exists(STATUS_FILE):
            return {}
        try:
            mtime = os.path.getmtime(STATUS_FILE)
            if mtime != self._status_mtime:
                self._status_mtime = mtime
                with open(STATUS_FILE, encoding="utf-8") as f:
                    self.status = json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
        return self.status

    def _load_events_if_due(self) -> list:
        now = time.time()
        if now - self._last_events_poll < self._EVENTS_POLL_S:
            return self._events_cache
        self._last_events_poll = now
        return self._load_events()

    def _load_events(self) -> list:
        if not os.path.exists(EVENTS_FILE):
            return []
        try:
            mtime = os.path.getmtime(EVENTS_FILE)
            if mtime != self._events_mtime:
                self._events_mtime = mtime
                with open(EVENTS_FILE, encoding="utf-8") as f:
                    self._events_cache = [
                        json.loads(line)
                        for line in deque(f, maxlen=200)
                        if line.strip()
                    ]
        except (OSError, json.JSONDecodeError):
            pass
        return self._events_cache

    def _title_from_status(self, st: dict, bot_active: bool) -> str:
        pct = float(st.get("complete_percent", 0) or 0)
        pc = int(st.get("page_count", 0) or 0)
        tp = int(st.get("total_pages", 0) or 0)
        state = st.get("state", "idle")
        ppm = float(st.get("pages_per_min_recent", 0) or 0)
        if state == "break":
            rem = _break_remaining_iso(st.get("break_end_date") or "")
            return f"⏸ {_fmt_duration(rem)}"
        if state == "complete":
            return "✅ Done"
        if not bot_active:
            base = f"🚗 {pct:.0f}%"
            return f"{base} · {pc}/{tp}" if tp else base
        if tp:
            pace = f" · {ppm:.1f}/min" if ppm > 0 else ""
            return f"🚗 {pct:.0f}% · {pc}/{tp}{pace}"
        return f"🚗 {pct:.0f}%"

    @rumps.timer(0.5)
    def update_state(self, _):
        bot_active = self.is_bot_running()
        self.update_toggle()
        st = self._load_status()

        # Watchdog
        grace = self._last_bot_start and time.time() - self._last_bot_start < BOT_START_GRACE_S
        if (
            self._watchdog_armed
            and self.watchdog_enabled
            and not self.user_paused
            and not bot_active
            and not grace
            and time.time() >= self._watchdog_suppressed_until
        ):
            now = time.time()
            self._watchdog_restarts = [
                t for t in self._watchdog_restarts if now - t < WATCHDOG_RESTART_WINDOW_S
            ]
            if len(self._watchdog_restarts) < WATCHDOG_MAX_RESTARTS:
                if now - self.last_crash_time >= BOT_RESTART_COOLDOWN_S:
                    self.last_crash_time = now
                    self._watchdog_restarts.append(now)
                    self.start_bot()
                    bot_active = True

        state = st.get("state", "idle")
        if bot_active and state not in ("break", "complete"):
            self.item_status.title = "🟢 Running"
        elif state == "break":
            self.item_status.title = "⏸ Mandatory break"
        elif state == "complete":
            self.item_status.title = "✅ Course complete"
        elif self.user_paused:
            self.item_status.title = "⏹ Paused"
        else:
            self.item_status.title = "⚪ Idle"

        bar = st.get("progress_bar", "░░░░░░░░░░░░░░░░░░░░░░░░")
        pct = float(st.get("complete_percent", 0) or 0)
        self.item_prog_bar.title = f"{bar} {pct:.1f}%"
        pc = int(st.get("page_count", 0) or 0)
        tp = int(st.get("total_pages", 0) or 0)
        rem = int(st.get("pages_remaining", max(0, tp - pc)))
        self.item_prog_pages.title = f"• Pages: {pc} / {tp} done · {rem} remaining"
        pace = st.get("pace_label") or "warming up…"
        self.item_prog_pace.title = f"• Pace: {pace}"
        self.item_prog_position.title = (
            f"• Level {st.get('current_level', 0)} · "
            f"Ch {st.get('current_chapter', 0)} · "
            f"Pg {st.get('current_page', 0)}"
        )
        title = (st.get("current_title") or "—")[:48]
        self.item_prog_chapter.title = f"• Task: {title}"

        ch = st.get("chapter_percent")
        ch_time = st.get("chapter_time_left") or ""
        if ch is not None:
            self.item_prog_chapter.title += f" · Ch {float(ch):.0f}% · {ch_time}"

        bm = int(st.get("break_minutes", 0) or 0)
        self.item_limit_break.title = (
            f"• Break rule: {bm} min mandatory break" if bm else "• Break rule: —"
        )
        self.item_limit_today.title = (
            f"• Active today: {_fmt_duration(int(st.get('active_daily_seconds', 0) or 0))}"
        )
        until = int(st.get("active_seconds_until_break", 0) or 0)
        self.item_limit_until_break.title = (
            f"• Until next break: {_fmt_duration(until)}" if until else "• Until next break: —"
        )
        if st.get("break_active") and st.get("break_end_date"):
            rem = _break_remaining_iso(st["break_end_date"])
            self.item_limit_break_wait.title = f"• Break countdown: {_fmt_duration(rem)}"
        else:
            self.item_limit_break_wait.title = "• Break countdown: —"

        self.item_task.title = f"• {st.get('last_step') or '—'}: {st.get('last_message') or title}"
        url = (st.get("url") or "")[:60]
        self.item_url.title = f"• URL: {url or '—'}"

        self.title = self._title_from_status(st, bot_active)

        # History (low frequency — avoids parsing jsonl every tick)
        events = self._load_events_if_due()
        recent = [e for e in reversed(events) if e.get("event") not in _HISTORY_SKIP][:8]
        try:
            for k in list(self.menu_history.keys()):
                del self.menu_history[k]
        except Exception:
            pass
        if not recent:
            self.menu_history.add(rumps.MenuItem("No events yet"))
        else:
            for ev in recent:
                ts = ev.get("ts", "")[11:16]
                name = ev.get("event", "?")
                detail = ev.get("title") or ev.get("current_title") or ""
                if ev.get("page_count") and ev.get("total_pages"):
                    detail = f"{ev['page_count']}/{ev['total_pages']}"
                self.menu_history.add(rumps.MenuItem(f"{ts} {name} {detail}"[:56]))


if __name__ == "__main__":
    enforce_single_instance()
    IdriveMenuApp().run()
