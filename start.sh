#!/bin/bash
# ─────────────────────────────────────────────
#  Urdu Translator — Backend Startup Script
# ─────────────────────────────────────────────

echo ""
echo "🎙️  URDU TRANSLATOR — LOCAL SERVER"
echo "────────────────────────────────────"

# Check API keys
if [ -z "$OPENAI_API_KEY" ]; then
  echo "❌  OPENAI_API_KEY not set"
  echo "    Run: export OPENAI_API_KEY=sk-..."
  exit 1
fi

if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo "❌  ANTHROPIC_API_KEY not set"
  echo "    Run: export ANTHROPIC_API_KEY=sk-ant-..."
  exit 1
fi

echo "✅  OpenAI key found"
echo "✅  Anthropic key found"
echo ""
echo "📦  Checking dependencies..."

pip install flask flask-cors yt-dlp openai requests --break-system-packages -q

echo "✅  Dependencies ready"
echo ""
echo "🚀  Starting server on http://localhost:5000"
echo "────────────────────────────────────"
echo ""

cd "$(dirname "$0")/backend"
python3 server.py
