#!/usr/bin/env bash
# Fetch viral SFX assets into assets/sfx/ (idempotent: existing non-empty
# files are skipped). Target dir: $SFX_DIR if set, else <repo>/assets/sfx/
# (repo = parent of this script's scripts/ dir).
#
#   bgm.mp3  <- ytsearch1:Numbers TEMPOREX Instrumental   (looped BGM bed)
#   bam.mp3  <- ytsearch1:Vine Boom Sound Effect original (major-cut sting)
#   huss.mp3 <- ytsearch1:Huss Huss Huss sound effect     (final-twist sting)
set -euo pipefail

if [ -n "${SFX_DIR:-}" ]; then
  DEST="$SFX_DIR"
else
  SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
  DEST="$(dirname "$SCRIPT_DIR")/assets/sfx"
fi
mkdir -p "$DEST"

fetch_one() {
  local file="$1" query="$2"
  local target="$DEST/$file"
  if [ -s "$target" ]; then
    echo "skip $target (already exists)"
    return 0
  fi
  if ! command -v yt-dlp >/dev/null 2>&1; then
    echo "Error: yt-dlp is required to fetch $file but was not found on PATH." >&2
    echo "Install it (e.g. 'brew install yt-dlp' or 'pip install yt-dlp'), then re-run: $0" >&2
    exit 1
  fi
  echo "fetching $file <- $query"
  yt-dlp -f bestaudio --extract-audio --audio-format mp3 --audio-quality 0 \
    -o "${target%.mp3}.%(ext)s" "$query"
  if [ ! -s "$target" ]; then
    echo "Error: yt-dlp did not produce $target" >&2
    exit 1
  fi
}

fetch_one bgm.mp3 "ytsearch1:Numbers TEMPOREX Instrumental"
fetch_one bam.mp3 "ytsearch1:Vine Boom Sound Effect original"
fetch_one huss.mp3 "ytsearch1:Huss Huss Huss sound effect"

echo "SFX ready in $DEST"
