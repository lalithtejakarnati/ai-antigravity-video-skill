#!/usr/bin/env bash
# Fetch the blox-kit (BetaVersionHQ/beta-version-blox-studio) into ./blox-kit/.
#
# Idempotent: if ./blox-kit already exists this is a no-op.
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

if [ -d "${TARGET}" ]; then
  echo "blox-kit already present at ${TARGET} (skipping fetch)" >&2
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
echo "blox-kit fetched to ${TARGET}" >&2
