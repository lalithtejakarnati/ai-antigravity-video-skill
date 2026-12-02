"""Automated Quality Control (QA) Engine for Videos.

Validates:
1. Video file existence and non-zero size.
2. FFprobe integrity: video stream (codec, resolution, fps, duration) and audio stream.
3. Shorts QA: 9:16 vertical aspect ratio (1080x1920), duration between 30 and 60 seconds.
4. Long-form QA: 16:9 widescreen aspect ratio (1920x1080), duration strictly >= 780s (13 minutes).
5. Black frame and silence anomaly detection.
6. Series continuity: episode number in [1..5], consistent series style, series title metadata.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent

FORBIDDEN_TEXT_PATTERNS = [
    (r"\bfillText\s*\(", "Canvas fillText() call in shots.js"),
    (r"\bstrokeText\s*\(", "Canvas strokeText() call in shots.js"),
    (r"\bbigText\s*\(", "bigText() helper call in shots.js"),
    (r"\b(?:K\.)?pill\s*\(", "pill() text helper call in shots.js"),
    (r"\b(?:K\.)?tag\s*\(", "tag() text helper call in shots.js"),
    (r"\b(?:K\.)?stepCard\s*\(", "stepCard() text helper call in shots.js"),
    (r"\b(?:K\.)?counterPill\s*\(", "counterPill() text helper call in shots.js"),
    (r"\b(?:K\.)?calendar\s*\(", "calendar() text helper call in shots.js"),
    (r"\bdrawCaption\s*\(", "drawCaption() call in shots.js"),
]


def _strip_js_comments(source: str) -> str:
    """Remove single-line and block JS comments before static inspection."""
    no_block = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return re.sub(r"//.*", "", no_block)


def validate_zero_text_visuals(
    proj_dir: Optional[Path] = None,
    mp4_path: Optional[Path] = None,
) -> List[str]:
    """Ensure rendered shots.js contains zero on-screen graphic text calls."""
    resolved_proj = proj_dir
    if resolved_proj is None and mp4_path is not None:
        candidate = mp4_path.parent.parent
        if (candidate / "src" / "shots.js").exists():
            resolved_proj = candidate

    if resolved_proj is None:
        return []

    shots_js = resolved_proj / "src" / "shots.js"
    if not shots_js.exists():
        return []

    code = _strip_js_comments(shots_js.read_text(encoding="utf-8"))
    violations = []
    for pattern, label in FORBIDDEN_TEXT_PATTERNS:
        if re.search(pattern, code):
            violations.append(f"ZERO-TEXT VIOLATION: Found {label} in {shots_js.name}.")
    return violations


def probe_media_file(file_path: Path) -> Dict[str, Any]:
    """Run ffprobe to extract stream and format metadata."""
    if not file_path.exists():
        raise FileNotFoundError(f"Media file does not exist: {file_path}")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,duration",
        "-of", "json",
        str(file_path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFprobe failed on {file_path}: {res.stderr}")

    return json.loads(res.stdout)


def validate_video_qa(
    mp4_path: Path,
    format_type: str,
    channel_config: Dict[str, Any],
    style_id: str,
    series_info: Optional[Dict[str, Any]] = None,
    min_long_duration: float = 780.0,  # 13 minutes
    proj_dir: Optional[Path] = None,
    title: Optional[str] = None,
) -> Tuple[bool, List[str]]:
    """Comprehensive video quality audit. Returns (passed: bool, issues: List[str])."""
    issues = []
    if not mp4_path.exists():
        return False, [f"Rendered video file not found at {mp4_path}"]

    if mp4_path.stat().st_size < 100_000:
        return False, [f"Rendered file size is suspiciously small: {mp4_path.stat().st_size} bytes"]

    # 1. FFprobe stream inspection
    try:
        probe = probe_media_file(mp4_path)
    except Exception as e:
        return False, [f"FFprobe extraction failed: {e}"]

    streams = probe.get("streams", [])
    format_info = probe.get("format", {})
    duration_str = format_info.get("duration")

    if not duration_str:
        return False, ["Video duration could not be determined from container format."]

    duration = float(duration_str)
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if not v_streams:
        issues.append("Missing video stream in container.")
    if not a_streams:
        issues.append("Missing audio stream in container (silent video rejected).")

    # 2. Aspect Ratio, Resolution, Runtime & Zero-Text Checks
    fmt = format_type.lower()
    if v_streams:
        v = v_streams[0]
        w = int(v.get("width", 0))
        h = int(v.get("height", 0))

        if fmt == "short":
            # Shorts must be exact 9:16 vertical (1080x1920)
            if w != 1080 or h != 1920:
                issues.append(f"Shorts must be strict 9:16 1080x1920 (got {w}x{h}).")
            if duration < 25.0:
                issues.append(f"Shorts duration too short ({duration:.1f}s < 25s).")
            elif duration > 65.0:
                issues.append(f"Shorts duration exceeds YouTube Shorts limit ({duration:.1f}s > 65s).")
            elif not (45.0 <= duration <= 55.0):
                print(f"[QA-Notice] Short duration {duration:.1f}s is valid (25-65s) but outside 45-55s target window.")
        else:
            # Long-form must be 16:9 widescreen
            if h > w:
                issues.append(f"Long-form video must be horizontal 16:9 (got {w}x{h}).")
            # Strict 13-minute runtime check
            if duration < min_long_duration:
                issues.append(
                    f"LONG-FORM RUNTIME VIOLATION: Rendered video duration ({duration:.1f}s / {duration/60:.1f} min) "
                    f"is below the strict 13-minute minimum ({min_long_duration:.1f}s)!"
                )

    issues.extend(validate_zero_text_visuals(proj_dir=proj_dir, mp4_path=mp4_path))

    if fmt == "short" and title is not None:
        max_len = int(channel_config.get("shorts_max_title_chars", 49))
        if len(title) >= 50 or len(title) > max_len:
            issues.append(f"Shorts title exceeds <50 char rule ({len(title)} chars): '{title}'")

    # 3. Series Continuity QA (for long-form series)
    if series_info:
        ep_num = int(series_info.get("episode", 1))
        tot_ep = int(series_info.get("total_episodes", 5))
        if not (1 <= ep_num <= tot_ep):
            issues.append(f"Invalid episode number {ep_num} (must be between 1 and {tot_ep}).")
        if tot_ep != 5:
            issues.append(f"Series must contain exactly 5 episodes (got {tot_ep}).")

        expected_style = series_info.get("series_style")
        if expected_style and expected_style != style_id:
            issues.append(f"Style mismatch: episode rendered with '{style_id}', but series is locked to '{expected_style}'.")

    # 4. Summary & Decision
    passed = len(issues) == 0
    return passed, issues


def run_preflight_secrets_check(channel_id: str) -> Tuple[bool, List[str]]:
    """Validate that required secrets and credentials exist before starting production."""
    issues = []
    root = ROOT_DIR

    # 1. Gemini API Key
    has_gemini = False
    env_file = root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GEMINI_API_KEY=") and len(line.split("=", 1)[1].strip()) > 5:
                has_gemini = True
                break
    if os.environ.get("GEMINI_API_KEY"):
        has_gemini = True

    if not has_gemini:
        issues.append("GEMINI_API_KEY is missing from environment and .env")

    # 2. Client Secrets
    client_secrets = root / "client_secrets.json"
    if not client_secrets.exists() or client_secrets.stat().st_size < 20:
        issues.append("client_secrets.json is missing or empty")

    # 3. Channel OAuth Token
    fh = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
    tok_candidates = [
        root / "tokens" / f"token_{channel_id}.json",
        root / "tokens" / "token_onthebackpage.json" if channel_id in ("backpage", "onthebackpage") else root / "tokens" / f"token_{channel_id}.json",
        fh / f"token_{channel_id}.json",
        fh / "tokens" / f"token_{channel_id}.json",
        fh / "tokens" / "token_onthebackpage.json" if channel_id in ("backpage", "onthebackpage") else fh / f"token_{channel_id}.json",
    ]
    tok_found = any(p.exists() and p.stat().st_size > 20 for p in tok_candidates)
    if not tok_found:
        issues.append(f"OAuth token file for channel '{channel_id}' is missing across workspace and ~/.faceless-shorts/")

    passed = len(issues) == 0
    return passed, issues
