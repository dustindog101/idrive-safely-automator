"""Environment and constants for iDriveSafely automator."""

import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_dotenv() -> None:
    env_path = os.path.join(ROOT_DIR, ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


load_dotenv()

_MALLOC_KEYS = (
    "MallocStackLogging", "MallocStackLoggingNoCompact", "MallocScribble",
    "MallocGuardEdges", "MALLOC_STACK_LOGGING",
)
for _k in _MALLOC_KEYS:
    os.environ.pop(_k, None)

WEB_ORIGIN = os.getenv("IDRIVE_WEB_ORIGIN", "https://app.idrivesafely.com")
API_BASE = os.getenv("IDRIVE_API_BASE", "https://prd.xgritapi.com/api/1/")
EMAIL = os.getenv("IDRIVE_EMAIL", "")
PASSWORD = os.getenv("IDRIVE_PASSWORD", "")
BRAND_ID = os.getenv("IDRIVE_BRAND_ID", "IDS")

# Public web client credentials (embedded in iDriveSafely SPA)
APP_BASIC_AUTH = os.getenv(
    "IDRIVE_APP_BASIC",
    "Basic MmM5MjBlOGYxOTI0ZWVjNzgxZWRjMzE1ZjgxZTQzYTE6",
)
BUILD_NUM = os.getenv("IDRIVE_BUILD_NUM", "6076.006")

LOG_FILE = os.getenv("IDRIVE_LOG_FILE", os.path.join(ROOT_DIR, "idrive_automation.log"))
EVENTS_FILE = os.getenv("IDRIVE_EVENTS_FILE", os.path.join(ROOT_DIR, "idrive_events.jsonl"))
STATUS_FILE = os.getenv("IDRIVE_STATUS_FILE", os.path.join(ROOT_DIR, "idrive_status.json"))
PID_FILE = os.path.join(ROOT_DIR, "idrive_bot.pid")

HEADED = os.getenv("HEADED", "0") not in ("0", "false", "False")
PASS_GRADE_PERCENT = int(os.getenv("IDRIVE_PASS_GRADE", "80"))
MAX_STEPS = int(os.getenv("IDRIVE_MAX_STEPS", "0"))  # 0 = unlimited
VIDEO_PLAYBACK_RATE = float(os.getenv("IDRIVE_VIDEO_RATE", "16"))
SCROLL_KEEPALIVE_S = int(os.getenv("IDRIVE_SCROLL_KEEPALIVE_S", "120"))
