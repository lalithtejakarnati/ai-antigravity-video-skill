#!/bin/bash
# Start a new video from a style's working example (engine + shots + script), so it renders straight away.
#   bash new_video.sh <style> <name> [--dir <parent>] [--aspect <9:16|16:9>]
#   bash new_video.sh --list                                    the styles
# Defaults to 9:16 vertical (Shorts). Supports 16:9 widescreen when requested.
set -eu
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
if [ "${1:-}" = "--list" ]; then for d in "$SKILL"/styles/*/; do echo "$(basename "$d")"; done; exit 0; fi
USAGE="usage: new_video.sh <style> <name> [--dir <parent>] [--aspect <9:16|16:9>]   (styles: $(ls "$SKILL/styles" | tr '\n' ' '))"
STYLE="${1:?$USAGE}"; NAME="${2:?$USAGE}"; shift 2
PARENT="$HOME/faceless-shorts"
ASPECT="9:16"
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) PARENT="${2:?}"; shift 2 ;;
    --aspect) ASPECT="${2:?}"; shift 2 ;;
    --16:9|--widescreen|--horizontal|--landscape) ASPECT="16:9"; shift ;;
    --9:16|--vertical|--shorts|--portrait) ASPECT="9:16"; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
SRC="$SKILL/styles/$STYLE/example"
[ -d "$SRC" ] || { echo "no style '$STYLE' ($USAGE)" >&2; exit 2; }
DST="$PARENT/$NAME"
[ -e "$DST" ] && { echo "$DST already exists: pick another name" >&2; exit 2; }
mkdir -p "$PARENT"; cp -R "$SRC" "$DST"; mkdir -p "$DST/renders" "$DST/review"
rm -f "$DST/data/narration.wav" "$DST/data/mix.wav" "$DST/data/cues.json" "$DST/data/words.json" "$DST/data/lines.json" "$DST/data/cues.json" "$DST/data/lines.json" "$DST/data/words.json"

# Copy render & capture helpers into project tools
if [ -f "$SKILL/scripts/render" ]; then
  cp "$SKILL/scripts/render" "$DST/tools/render"
  chmod +x "$DST/tools/render"
fi
if [ -f "$SKILL/scripts/capture.mjs" ]; then
  cp "$SKILL/scripts/capture.mjs" "$DST/tools/capture.mjs"
fi
if [ -f "$SKILL/scripts/mix.py" ]; then
  cp "$SKILL/scripts/mix.py" "$DST/tools/mix.py"
fi

# Configure aspect ratio in script.json if 16:9 requested
if [ "$ASPECT" = "16:9" ]; then
  node -e "
    import fs from 'node:fs';
    const f = '$DST/script.json';
    const s = JSON.parse(fs.readFileSync(f, 'utf8'));
    s.aspect = '16:9';
    fs.writeFileSync(f, JSON.stringify(s, null, 2));
  "
fi

echo "$DST"
echo "style: $STYLE · format: $ASPECT ($( [ "$ASPECT" = "16:9" ] && echo "1920x1080 widescreen long-form" || echo "1080x1920 vertical Shorts" ))"
echo "Read $SKILL/styles/$STYLE/STYLE.md, then rewrite script.json + src/shots.js"
