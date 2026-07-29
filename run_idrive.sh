#!/usr/bin/env bash
# iDriveSafely bot — auto-restart wrapper
set -euo pipefail
cd "$(dirname "$0")"

export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
export HEADED="${HEADED:-0}"
unset MallocStackLogging MallocStackLoggingNoCompact MALLOC_STACK_LOGGING 2>/dev/null || true

if [[ ! -f .env ]]; then
  echo "❌ Missing .env — cp .env.example .env and add IDRIVE_EMAIL / IDRIVE_PASSWORD"
  exit 1
fi

echo "🚗 iDriveSafely Bot starting (HEADED=$HEADED, auto-restart on crash)"
echo "   Press Ctrl+C to stop"
echo ""

while true; do
  python3 run_idrive.py
  code=$?
  if [[ $code -eq 0 ]]; then
    echo ""
    echo "✅ Finished cleanly."
    break
  fi
  echo ""
  echo "⚠️  Crashed (exit $code) — restarting in 5 seconds..."
  sleep 5
done
