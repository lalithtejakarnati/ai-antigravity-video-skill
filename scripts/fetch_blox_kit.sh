#!/usr/bin/env bash
# Fetch the blox-kit (BetaVersionHQ/beta-version-blox-studio) into ./blox-kit/.
#
# Idempotent: if ./blox-kit already exists the fetch is skipped, but the
# CI resolution/engine patch below is (re)applied either way.
# The kit is cloned to a temp dir, its kit/ payload copied to ./blox-kit/,
# and the temp clone deleted. The kit is never committed (see .gitignore).
#
# Usage: scripts/fetch_blox_kit.sh [target_dir]
#   target_dir defaults to "<repo-root>/blox-kit" (or $BLOX_KIT_DIR).
set -euo pipefail

REPO_URL="https://github.com/BetaVersionHQ/beta-version-blox-studio.git"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
TARGET="${1:-${BLOX_KIT_DIR:-${REPO_ROOT}/blox-kit}}"

apply_ci_patch() {
  # Upstream setup_render() hardcodes 1080x1920/30/EEVEE. Patch the fetched
  # copy (never committed) to honour BLOX_WIDTH/BLOX_HEIGHT/BLOX_FPS/
  # BLOX_ENGINE so Shorts and 16:9 long-form both render correctly in CI.
  python3 - "${TARGET}" <<'PY'
import re
import sys
from pathlib import Path

target = Path(sys.argv[1])
sets_py = target / "blox" / "sets.py"
if not sets_py.is_file():
    raise SystemExit(f"blox-kit CI patch: missing {sets_py}")
text = sets_py.read_text(encoding="utf-8")
patched = re.sub(
    r"scene\.render\.engine = 'BLENDER_EEVEE' if .*",
    "scene.render.engine = os.environ.get('BLOX_ENGINE') or ('BLENDER_EEVEE' if 'BLENDER_EEVEE' in items else 'BLENDER_EEVEE_NEXT')",
    text,
    count=1,
)
patched = re.sub(
    r"r\.resolution_x, r\.resolution_y, r\.resolution_percentage = .*",
    "r.resolution_x = int(os.environ.get('BLOX_WIDTH', '1080')); r.resolution_y = int(os.environ.get('BLOX_HEIGHT', '1920')); r.resolution_percentage = 100",
    patched,
    count=1,
)
patched = re.sub(
    r"r\.fps = 30\b",
    "r.fps = int(os.environ.get('BLOX_FPS', '30'))",
    patched,
    count=1,
)
if "if scene.render.engine == 'BLENDER_WORKBENCH':" not in patched:
    patched = patched.replace(
        "    ee = scene.eevee\n",
        "    if scene.render.engine == 'BLENDER_WORKBENCH':\n        return\n    ee = scene.eevee\n",
        1,
    )
if "BLOX_WIDTH" not in patched:
    raise SystemExit("blox-kit CI patch: upstream sets.py changed; resolution patch did not apply")
if patched != text:
    sets_py.write_text(patched, encoding="utf-8")
    print(f"blox-kit CI patch applied to {sets_py}", file=sys.stderr)
PY
}

if [ -d "${TARGET}" ]; then
  echo "blox-kit already present at ${TARGET} (skipping fetch)" >&2
  apply_ci_patch
  exit 0
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

echo "Cloning ${REPO_URL} ..." >&2
git clone --depth 1 "${REPO_URL}" "${TMP_DIR}/repo"

if [ ! -d "${TMP_DIR}/repo/kit" ]; then
  echo "blox-kit: upstream repo has no kit/ directory; aborting" >&2
  exit 1
fi

mkdir -p "${TARGET}"
cp -R "${TMP_DIR}/repo/kit/." "${TARGET}/"
apply_ci_patch
echo "blox-kit fetched to ${TARGET}" >&2
