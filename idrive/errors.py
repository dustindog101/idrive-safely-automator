"""User-facing error formatting for the CLI."""

import logging
import traceback


def log_fatal(logger: logging.Logger, title: str, detail: str, hints: list[str] = None) -> None:
    logger.error("")
    logger.error("╔══════════════════════════════════════════════════════════════╗")
    logger.error(f"║  ERROR: {title[:54]:<54} ║")
    logger.error("╚══════════════════════════════════════════════════════════════╝")
    for line in detail.splitlines():
        logger.error(f"  {line}")
    if hints:
        logger.error("")
        logger.error("  Try:")
        for h in hints:
            logger.error(f"    → {h}")
    logger.error("")


def log_exception(logger: logging.Logger, context: str, exc: BaseException) -> None:
    hints = [
        "Check idrive_automation.log for full traceback",
        "Retry with HEADED=1 to watch the browser",
        "Confirm login at https://app.idrivesafely.com",
    ]
    if "IdriveApiError" in type(exc).__name__:
        hints.insert(0, "Session may have expired — restart the bot")
    detail = f"{context}: {exc}"
    if hasattr(exc, "status") and getattr(exc, "status", 0):
        detail += f" (HTTP {exc.status})"
    log_fatal(logger, type(exc).__name__, detail, hints)
    logger.debug(traceback.format_exc())
