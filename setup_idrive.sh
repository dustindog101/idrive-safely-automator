#!/usr/bin/env bash
# First-time setup for iDriveSafely automator
set -euo pipefail
cd "$(dirname "$0")"

echo "📦 Installing Python dependencies…"
pip3 install -r requirements.txt

echo "🌐 Installing Playwright Chromium…"
python3 -m playwright install chromium

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo ""
  echo "📝 Created .env — add your iDriveSafely login:"
  echo "   IDRIVE_EMAIL=your@email.com"
  echo "   IDRIVE_PASSWORD=yourpassword"
  echo ""
  echo "   nano .env"
  echo ""
else
  echo "✓ .env already exists"
fi

chmod +x start.sh run_idrive.sh run_idrive_cli.sh 2>/dev/null || true
echo ""
echo "✅ Setup complete. Start the bot:"
echo "   ./start.sh"
