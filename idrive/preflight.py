"""Startup checks before launching the browser."""

import shutil
import subprocess
import sys

from idrive.config import EMAIL, PASSWORD, ROOT_DIR


def _load_dotenv_values() -> dict[str, str]:
    env_path = __import__("os").path.join(ROOT_DIR, ".env")
    out: dict[str, str] = {}
    if not __import__("os").path.exists(env_path):
        return out
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def run_preflight(logger) -> None:
    """Validate environment; raise RuntimeError with remediation steps on failure."""
    errors: list[str] = []
    hints: list[str] = []

    if sys.version_info < (3, 10):
        errors.append(f"Python 3.10+ required (found {sys.version.split()[0]})")
        hints.append("Install a newer Python or use pyenv.")

    if not shutil.which("python3"):
        errors.append("python3 not found in PATH")

    try:
        import playwright  # noqa: F401
    except ImportError:
        errors.append("playwright package not installed")
        hints.append("Run: pip3 install -r requirements.txt")

    env_file = __import__("os").path.join(ROOT_DIR, ".env")
    if not __import__("os").path.exists(env_file):
        errors.append(".env file missing")
        hints.append("Run: cp .env.example .env && edit credentials")
    else:
        raw = _load_dotenv_values()
        email = EMAIL or raw.get("IDRIVE_EMAIL", "")
        password = PASSWORD or raw.get("IDRIVE_PASSWORD", "")
        if not email or email.startswith("your-"):
            errors.append("IDRIVE_EMAIL not set in .env")
        if not password or password.startswith("your-"):
            errors.append("IDRIVE_PASSWORD not set in .env")
        if errors and ".env" in str(errors):
            hints.append("Edit .env: IDRIVE_EMAIL=… IDRIVE_PASSWORD=…")

    # Playwright browser — quick check via CLI
    try:
        r = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "--dry-run", "chromium"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if "is already installed" not in (r.stdout + r.stderr).lower() and r.returncode != 0:
            if "Executable doesn't exist" in r.stderr or "please run" in r.stderr.lower():
                errors.append("Playwright Chromium not installed")
                hints.append("Run: python3 -m playwright install chromium")
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    if errors:
        logger.error("")
        logger.error("╔══════════════════════════════════════════════════════════════╗")
        logger.error("║  STARTUP FAILED — fix the issues below and try again         ║")
        logger.error("╚══════════════════════════════════════════════════════════════╝")
        for i, err in enumerate(errors, 1):
            logger.error(f"  {i}. {err}")
        if hints:
            logger.error("")
            logger.error("  How to fix:")
            for h in hints:
                logger.error(f"    → {h}")
        logger.error("")
        raise RuntimeError("Preflight failed")

    logger.info("✓ Preflight OK — credentials, Python, Playwright")
