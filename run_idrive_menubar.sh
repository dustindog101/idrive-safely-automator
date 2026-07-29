#!/usr/bin/env bash
# Launch iDrive menubar + live bot log
set -euo pipefail
cd "$(dirname "$0")"

unset MallocStackLogging MallocStackLoggingNoCompact MALLOC_STACK_LOGGING 2>/dev/null || true
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"

touch idrive_automation.log

echo "🚗 iDrive Menu Bar starting…"
echo "   Live log below (also in idrive_automation.log)"
echo "   Ctrl+C closes this log view — menubar + bot keep running"
echo ""

python3 idrive_menubar.py &
MENUBAR_PID=$!

trap 'echo ""; echo "👋 Log view closed. Menubar (pid '"$MENUBAR_PID"') still running."; exit 0' INT TERM

sleep 0.5
tail -F idrive_automation.log
