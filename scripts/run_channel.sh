#!/bin/bash
# Reusable channel runner for daily scheduled automation and manual triggers.
# Usage:
#   ./scripts/run_channel.sh backpage [--privacy unlisted|public]
#   ./scripts/run_channel.sh promptlogic [--privacy unlisted|public]
#   ./scripts/run_channel.sh both [--privacy unlisted|public]
set -eu

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$SKILL_DIR"

CHANNEL="${1:?Usage: run_channel.sh <backpage|promptlogic|both> [options]}"
shift || true

PYTHON="$HOME/.faceless-shorts/venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  PYTHON="$(command -v python3)"
fi

echo "======================================================================"
echo "LAUNCHING CHANNEL PIPELINE: $CHANNEL ($(date))"
echo "Working directory: $SKILL_DIR"
echo "Python: $PYTHON"
echo "======================================================================"

# Default to --privacy public if not explicitly passed
HAS_PRIVACY=false
for arg in "$@"; do
  if [ "$arg" = "--privacy" ]; then
    HAS_PRIVACY=true
    break
  fi
done

if [ "$HAS_PRIVACY" = "false" ]; then
  set -- "$@" --privacy public
fi

exec "$PYTHON" "$SKILL_DIR/scripts/run_pipeline.py" --channel "$CHANNEL" "$@"
