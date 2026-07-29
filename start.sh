#!/usr/bin/env bash
# iDriveSafely — one-command start (preflight + live output + auto-restart on errors)
set -euo pipefail
cd "$(dirname "$0")"

unset MallocStackLogging MallocStackLoggingNoCompact MALLOC_STACK_LOGGING 2>/dev/null || true
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
export HEADED="${HEADED:-0}"

echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║           iDriveSafely Course Automator                      ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""
echo "  Site:    https://app.idrivesafely.com"
echo "  Log:     $(pwd)/idrive_automation.log"
echo "  HEADED:  $HEADED  (set HEADED=1 to show browser)"
echo "  Stop:    Ctrl+C"
echo ""

if [[ ! -f .env ]]; then
  echo "❌ No .env file."
  echo "   Run: ./setup.sh"
  echo "   Or:  cp .env.example .env && edit IDRIVE_EMAIL / IDRIVE_PASSWORD"
  exit 1
fi

# Stop duplicate background instance
if pgrep -f "run_idrive.py" >/dev/null 2>&1; then
  echo "ℹ️  Stopping previous idrive bot instance…"
  pkill -f "run_idrive.py" 2>/dev/null || true
  rm -f idrive_bot.pid
  sleep 1
fi

attempt=0
while true; do
  attempt=$((attempt + 1))
  if [[ $attempt -gt 1 ]]; then
    echo ""
    echo "──────────────────────────────────────────────────────────────"
    echo "  ↻ Restarting session (attempt $attempt) at $(date '+%H:%M:%S')"
    echo "──────────────────────────────────────────────────────────────"
    echo ""
  fi

  python3 -u run_idrive.py
  code=$?

  if [[ $code -eq 0 ]]; then
    echo ""
    echo "✅ Session finished successfully."
    break
  fi

  if [[ $code -eq 130 ]]; then
    echo ""
    echo "▶ Stopped."
    break
  fi

  echo ""
  echo "⚠️  Session failed (exit $code). Retrying in 10 seconds…"
  echo "   Tip: HEADED=1 ./start.sh  to watch what happens"
  sleep 10
done
