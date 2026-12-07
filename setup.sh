#!/bin/bash
# One-time setup for the se-current-future-state skill (macOS).
# Usage: ~/.claude/skills/se-current-future-state/setup.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }

echo "Setting up se-current-future-state in $DIR"

if command -v python3 >/dev/null; then ok "Python 3 found ($(python3 --version 2>&1))"; else
  echo "  ✗ Python 3 is required: install it from python.org or with Homebrew (brew install python)"; exit 1; fi

if [ ! -x "$DIR/.venv/bin/python" ]; then python3 -m venv "$DIR/.venv"; fi
"$DIR/.venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
"$DIR/.venv/bin/pip" install -q python-pptx && ok "Slide export ready (python-pptx installed in .venv)"

if [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then ok "Google Chrome found (used to draw diagrams)"; else
  warn "Google Chrome not found in /Applications: install it so diagrams render and slides include them"; fi

if command -v claude >/dev/null && claude plugin list 2>/dev/null | grep -q "twilio-developer-kit"; then ok "Twilio developer kit plugin installed"; else
  warn "Install the Twilio developer kit plugin in Claude Code:  /plugin install twilio-developer-kit@claude-plugins-official"; fi

if command -v gh >/dev/null; then ok "GitHub CLI found (optional: publishing to GitHub Pages)"; else
  warn "GitHub CLI not found (optional; only needed to publish to GitHub Pages)"; fi

mkdir -p "$HOME/dev/customers"
ok "Reports will be created under ~/dev/customers/"
echo
echo "Done. In Claude Code, try:  /se-current-future-state build a current and future state for the demo account"
