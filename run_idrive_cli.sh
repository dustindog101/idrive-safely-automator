#!/usr/bin/env bash
# Run iDriveSafely bot in foreground with live output
set -euo pipefail
cd "$(dirname "$0")"

unset MallocStackLogging MallocStackLoggingNoCompact MALLOC_STACK_LOGGING 2>/dev/null || true
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
export HEADED="${HEADED:-0}"

if [[ ! -f .env ]]; then
  echo "❌ Missing .env — cp .env.example .env and add credentials"
  exit 1
fi

if pgrep -f "run_idrive.py" >/dev/null 2>&1; then
  echo "ℹ️  Stopping background idrive bot..."
  pkill -f "run_idrive.py" 2>/dev/null || true
  rm -f idrive_bot.pid
  sleep 1
fi

echo "🚗 iDriveSafely Bot (foreground) — use ./start.sh for auto-restart"
echo "   Press Ctrl+C to stop"
echo ""

python3 -u run_idrive.py 2>&1 | tee -a idrive_automation.log
