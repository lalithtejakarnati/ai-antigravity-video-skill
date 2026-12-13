#!/usr/bin/env bash
set -uo pipefail

MODE="${1:-}"
if [ "$MODE" != "longform" ] && [ "$MODE" != "shorts" ]; then
  echo "Usage: $0 <longform|shorts>" >&2
  exit 2
fi

REPO_DIR="/Users/teja/ai-antigravity-video-skill-main"
VENV_PYTHON="/Users/teja/.faceless-shorts/venv/bin/python"
BUILD_ROOT="/Users/teja/faceless-shorts"
LOCK_DIR="/tmp/yt-pipeline.lock"

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"
export HOME="/Users/teja"

acquire_lock() {
  local waited=0
  local max_wait=3600
  while ! mkdir "$LOCK_DIR" 2>/dev/null; do
    if [ -f "$LOCK_DIR/pid" ]; then
      local lock_pid
      lock_pid="$(cat "$LOCK_DIR/pid" 2>/dev/null || true)"
      if [ -n "$lock_pid" ] && ! kill -0 "$lock_pid" 2>/dev/null; then
        echo "[lock] Removing stale lock held by dead PID $lock_pid"
        rm -rf "$LOCK_DIR"
        continue
      fi
    fi
    if [ "$waited" -ge "$max_wait" ]; then
      echo "[lock] Timed out waiting for $LOCK_DIR after ${max_wait}s" >&2
      exit 1
    fi
    sleep 10
    waited=$((waited + 10))
  done
  echo "$$" > "$LOCK_DIR/pid"
}

cleanup() {
  rm -rf "$LOCK_DIR"
}

acquire_lock
trap cleanup EXIT INT TERM

cd "$REPO_DIR" || exit 1

if [ -f ".env" ]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

echo "=== [$(date '+%Y-%m-%d %H:%M:%S %Z')] Starting daily $MODE automation ==="
if [ -d ".git/rebase-merge" ] || [ -d ".git/rebase-apply" ]; then
  echo "[git] Aborting stale incomplete rebase before syncing..."
  git rebase --abort || true
fi
git pull --rebase --autostash origin main || {
  echo "[git] Warning: pull --rebase failed; aborting rebase to preserve clean tree"
  git rebase --abort 2>/dev/null || true
}

mkdir -p "$REPO_DIR/launchd" "$BUILD_ROOT"

if [ "$MODE" = "longform" ]; then
  # Long-form (~15 min / 27k frames) uses Three.js Canvas engine cleanly (~10 min/video);
  # full Blender EEVEE at 2.25s/frame would take 17+ hours on long-form.
  export IN_THIS_TOWN_BLENDER="0"
  export IN_THIS_TOWN_BLENDER_REPLACE="0"
  FORMAT_FLAGS=(--format long --series --enforce-daily-long-limit)
  SUMMARY_FILE="$REPO_DIR/launchd/longform_last_run_summary.json"
else
  # Shorts (~45s) render with headless Blender blox-kit at 720x1280 24fps and
  # upscale cleanly via Lanczos to 1080x1920 with burned ASS captions (~10 min/video).
  export IN_THIS_TOWN_BLENDER="${IN_THIS_TOWN_BLENDER:-1}"
  export IN_THIS_TOWN_BLENDER_REPLACE="${IN_THIS_TOWN_BLENDER_REPLACE:-1}"
  export BLOX_WIDTH="${BLOX_WIDTH:-720}"
  export BLOX_HEIGHT="${BLOX_HEIGHT:-1280}"
  export BLOX_FPS="${BLOX_FPS:-24}"
  export BLOX_RENDER_TIMEOUT_SECONDS="${BLOX_RENDER_TIMEOUT_SECONDS:-2400}"
  FORMAT_FLAGS=(--format short --enforce-daily-short-limit)
  SUMMARY_FILE="$REPO_DIR/launchd/shorts_last_run_summary.json"
fi

OVERALL_RC=0
for CHANNEL in backpage promptlogic; do
  rm -rf "${BUILD_ROOT:?}/"*
  echo "--- Running channel: $CHANNEL ($MODE) ---"
  if "$VENV_PYTHON" "$REPO_DIR/scripts/run_pipeline.py" \
    --channel "$CHANNEL" \
    "${FORMAT_FLAGS[@]}" \
    --privacy public \
    --schedule-publish \
    --summary-out "$SUMMARY_FILE"; then
    echo "--- Finished channel: $CHANNEL ($MODE) OK ---"
  else
    RC=$?
    echo "--- Channel $CHANNEL ($MODE) exited with code $RC ---" >&2
    OVERALL_RC=1
  fi
  rm -rf "${BUILD_ROOT:?}/"*
done

echo "=== [$(date '+%Y-%m-%d %H:%M:%S %Z')] Completed daily $MODE automation (exit=$OVERALL_RC) ==="
exit "$OVERALL_RC"
