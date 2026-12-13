"""Headless Blender (blox-kit) visuals for both channels.

Renders Roblox-style blocky visuals with Blender in background mode -- no GUI,
no Roblox Studio -- for Shorts (1080x1920 @ 30 fps) and long-form
(1920x1080 @ 30 fps). Runs the same on macOS and GitHub Actions (where
``blender`` is installed on PATH and ``scripts/fetch_blox_kit.sh`` has run).

Parent integration contract (replaces ``write_channel_visuals``)
-----------------------------------------------------------------
In ``scripts/run_pipeline.py`` the parent currently does::

    write_channel_visuals(proj_dir, channel_config, style, is_long=is_long)

Replace that call (after ``voice.py`` has written ``data/lines.json`` timings,
so cuts can use real durations) with::

    from scripts.blender_visuals import render_project
    visuals_mp4 = render_project(proj_dir, is_long=is_long)

``render_project`` returns ``Path(proj_dir)/"renders"/"blender_visuals.mp4"``
(the silent visuals track; narration/music mixing stays with the parent).
It always writes ``data/blender_scenes.json`` (scene manifest) and
``data/render_plan.json`` (exact command/env that was or would be run),
even when Blender or the blox-kit is unavailable. With ``strict=False``
(the default) missing Blender/kit never raises -- it warns and returns the
intended output path, so dry local/CI runs without Blender still produce
the manifest + plan. Pass ``strict=True`` in CI render jobs to fail loudly.

Inputs (in ``project_dir``)
---------------------------
* ``script.json`` -- ``{"lines": [{"text": ..., "caps": ...}, ...]}``
  (a bare list, or ``{"script": {"lines": [...]}}``, is also accepted).
  One line = one cut/scene.
* ``data/lines.json`` -- optional timings written by ``voice.py``:
  ``{"duration": ..., "lines": [{"i", "text", "start", "end", "expr"}]}``.
  Cut durations come from ``end - start`` when present. Without timings a
  documented fallback estimates duration from word count
  (``0.35 s/word``) clamped to 1.5-2.5 s per cut.

Outputs (in ``project_dir``)
----------------------------
* ``data/blender_scenes.json`` -- manifest: per cut ``duration``, ``t0/t1``,
  ``place``, ``expression``, ``camera.close_on_face`` (True for hook/twist
  cuts and the opening cut), ``caps`` hints, plus the render spec.
* ``data/blender_project/`` -- staged blox-kit project (``timed.json``,
  ``shots.py``, ``words.json``, ``vo.wav`` when narration exists) that the
  kit's ``run.py`` consumes.
* ``data/render_plan.json`` -- exact would-run/ran command + env overrides.
* ``renders/blender_visuals.mp4`` -- kit output copied here on success.

Engine / resolution
-------------------
Engine = ``engine`` argument, else env ``BLOX_ENGINE``, else
``BLENDER_EEVEE_NEXT``; on render failure it retries once with
``BLENDER_WORKBENCH``. Resolution/fps come from ``is_long``
(Shorts 1080x1920, long 1920x1080, both 30 fps) and are passed to the kit
via env (``BLOX_WIDTH``/``BLOX_HEIGHT``/``BLOX_FPS``/``BLOX_ENGINE``/
``BLENDER``) and recorded in ``render_plan.json``.

Kit interface (verified against blox-kit/run.py @ fetch time)
-------------------------------------------------------------
The real upstream CLI is ``python kit/run.py <project> [stages...]`` with
stages ``shots voice compile stills render post`` (``all`` = everything);
internally it runs ``blender -b --factory-startup -P blox/compile.py --``
and parallel frame renders, then ``post.py`` writes ``<project>/out/<name>.mp4``.
Upstream hardcodes 1080x1920 @ 30 fps EEVEE in ``blox/sets.py:setup_render``
and accepts no width/engine flags. ``scripts/fetch_blox_kit.sh`` therefore
applies a small CI patch making setup_render honour BLOX_WIDTH/BLOX_HEIGHT/
BLOX_FPS/BLOX_ENGINE from the environment.

This module invokes the kit with the current Python interpreter:
``python blox-kit/run.py <staged_project> shots voice compile render``
(run.py then shells out to Blender itself via $BLENDER/PATH). The ``post``
stage is deliberately not used: it would burn in blox's own captions/music,
while the pipeline owns the final mix and caption burn-in. Instead this
module encodes the rendered JPEG frames to a silent MP4 with FFmpeg.
Fetch the kit with ``scripts/fetch_blox_kit.sh`` (never committed;
see ``.gitignore``).
"""
from __future__ import annotations

import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import warnings
from pathlib import Path
from typing import Any

DEFAULT_ENGINE = "BLENDER_EEVEE_NEXT"
FALLBACK_ENGINE = "BLENDER_WORKBENCH"
FPS = 30
SHORT_RESOLUTION = (1080, 1920)
LONG_RESOLUTION = (1920, 1080)
FALLBACK_MIN_DURATION = 1.5
FALLBACK_MAX_DURATION = 2.5
WORDS_PER_SECOND_FALLBACK = 0.35  # seconds per word -> clamped fallback duration

_REPO_ROOT = Path(__file__).resolve().parent.parent

# blox-kit face names (see kit API.md) keyed by our narration expressions.
_FACE_BY_EXPRESSION = {
    "hook": "smug",
    "twist": "shock",
    "panic": "scared",
    "win_hyped": "grin",
    "sarcastic_smug": "smug",
    "eerie_deadpan": "worried",
    "casual": "smile",
    "neutral": "neutral",
}

_PLACE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Kitchen", ("kitchen", "cooking", "stove", "fridge")),
    ("Classroom", ("school", "classroom", "teacher", "student", "principal")),
    ("Gym", ("gym", "basketball", "hoop", "bleachers")),
    ("TownPool", ("pool", "swim", "lifeguard", "diving")),
    ("MusicRow", ("music", "guitar", "concert", "stage", "band")),
    ("Bathroom", ("bathroom", "mirror", "sink", "shower", "wash", "sprinkler")),
    ("Bedroom", ("bedroom", "bed", "sleep", "pillow")),
    ("LivingRoom", ("living room", "sofa", "couch")),
    ("Hallway", ("hallway", "locker", "corridor")),
    ("Store", ("store", "shop", "mall", "checkout")),
    ("Office", ("office", "desk", "manager", "boss")),
    ("Park", ("park", "playground", "tree")),
    ("Street", ("street", "road", "sidewalk", "city")),
)

_CLOSE_FACE_EXPRESSIONS = frozenset({"hook", "twist", "panic"})

# Animated-action keywords (blox-kit/API.md anim names) mapped from script text.
_ANIM_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("run", ("run", "sprint", "chase", "racing", "escape", "flee", "charge", "dash")),
    ("walk", ("walk", "stroll", "march", "head to", "walks", "enters", "arrives")),
    ("shock", ("suddenly", "wait", "shock", "gasp", "freeze", "stunned")),
    ("scared", ("scream", "panic", "terror", "afraid", "terrified")),
    ("angry", ("angry", "rage", "furious", "yell", "shout")),
    ("cheer", ("win", "celebrat", "victory", "saved", "happy", "cheer", "graduat")),
    ("facepalm", ("mistake", "forgot", "oh no", "busted", "caught", "ruined")),
    ("shrug", ("maybe", "confused", "wonder", "no idea", "what if")),
    ("cross_arms", ("refuse", "smug", "pretend", "ignore", "never")),
    ("eat", ("eat", "pizza", "dinner", "lunch", "snack", "bite")),
    ("point", ("spot", "show", "point", "discover", "find", "see a", "reveal")),
    ("think", ("secret", "hidden", "whisper", "plan", "plot", "notice")),
    ("wave", ("wave", "greet", "hello")),
    ("sit", ("sit", "sitting", "seated")),
    ("sad", ("sad", "cry", "sorry", "lonely", "miss")),
)
_MOVE_ANIMS = frozenset({"run", "walk"})
_DEFAULT_PLACES = ("Park", "Street", "Backyard", "Playground", "Store")
_X_POSITIONS = (-1.6, 1.6, -1.5, 1.5, -1.4)


def _anim_for(text: str, caps: str, expression: str) -> str:
    if expression == "twist":
        return "shock"
    if expression == "panic":
        return "scared"
    if expression == "win_hyped":
        return "cheer"
    haystack = f"{text} {caps}".lower()
    for anim, keywords in _ANIM_KEYWORDS:
        if any(word in haystack for word in keywords):
            return anim
    return "talk"


def _face_for(text: str, caps: str, expression: str) -> str:
    """Pick the most expressive blox-kit facial decal matching text + narration emotion."""
    haystack = f"{text} {caps}".lower()
    if expression == "twist":
        return "shock"
    if expression == "panic":
        return "angry" if any(w in haystack for w in ("angry", "furious", "yell", "bark")) else "scared"
    if expression == "win_hyped":
        return "laugh" if any(w in haystack for w in ("laugh", "haha", "giggle")) else "grin"
    if any(w in haystack for w in ("cry", "tears", "freeze", "stone", "trapped", "lonely", "sad")):
        return "sad"
    if any(w in haystack for w in ("angry", "furious", "rage", "yell", "glare")):
        return "angry"
    if any(w in haystack for w in ("whisper", "nervous", "sweat", "past due", "three am", "3 am", "knocks")):
        return "worried"
    if any(w in haystack for w in ("secret", "hidden", "curious", "wonder", "think", "plan")):
        return "think"
    if any(w in haystack for w in ("laugh", "haha", "giggle")):
        return "laugh"
    if any(w in haystack for w in ("grin", "jackpot", "hero", "emerald", "gold")):
        return "grin"
    return _FACE_BY_EXPRESSION.get(expression, "neutral")


def _mood_for(text: str, caps: str) -> str:
    haystack = f"{text} {caps}".lower()
    if any(word in haystack for word in ("night", "dark", "midnight", "after dark", "moon", "shadow", "3 am", "three am", "knocks", "inside him", "inside me")):
        return "night"
    if any(word in haystack for word in ("storm", "alarm", "glitch", "chaos", "blackout", "sirens")):
        return "storm"
    return "sunny"


def _warn(message: str) -> None:
    warnings.warn(message, UserWarning, stacklevel=3)
    print(f"warning: {message}", file=sys.stderr)


def _fps() -> int:
    """Frames per second: BLOX_FPS env (long-form CI uses 15) else 30."""
    try:
        value = int(os.environ.get("BLOX_FPS", "").strip())
    except ValueError:
        return FPS
    return value if value > 0 else FPS


def _render_timeout_seconds() -> int | None:
    """Per-attempt Blender timeout from BLOX_RENDER_TIMEOUT_SECONDS (0/unset = none)."""
    raw = os.environ.get("BLOX_RENDER_TIMEOUT_SECONDS", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _resolve_engine(engine: str | None) -> str:
    resolved = engine or os.environ.get("BLOX_ENGINE") or DEFAULT_ENGINE
    return str(resolved).strip().upper() or DEFAULT_ENGINE


def _resolution(is_long: bool) -> tuple[int, int]:
    # BLOX_WIDTH/BLOX_HEIGHT override (CI long-form renders at 720p for speed
    # and is upscaled to 1920x1080 during the pipeline mux).
    try:
        w = int(os.environ.get("BLOX_WIDTH", "").strip())
        h = int(os.environ.get("BLOX_HEIGHT", "").strip())
    except ValueError:
        return LONG_RESOLUTION if is_long else SHORT_RESOLUTION
    if w > 0 and h > 0:
        return (w, h)
    return LONG_RESOLUTION if is_long else SHORT_RESOLUTION


def _find_kit_run_py(project_dir: Path) -> Path | None:
    candidates: list[Path] = []
    kit_dir_env = os.environ.get("BLOX_KIT_DIR")
    if kit_dir_env:
        candidates.append(Path(kit_dir_env) / "run.py")
    candidates += [
        _REPO_ROOT / "blox-kit" / "run.py",
        Path.cwd() / "blox-kit" / "run.py",
        project_dir / "blox-kit" / "run.py",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _resolve_blender(blender_bin: str) -> str | None:
    # An explicit path (e.g. /fake/blender in tests, /Applications/.../blender
    # on macOS) is trusted as-is; a bare name must resolve on PATH.
    if "/" in blender_bin or "\\" in blender_bin:
        return blender_bin
    return shutil.which(blender_bin)


def _load_script_lines(project_dir: Path) -> list[dict[str, Any]]:
    script_path = project_dir / "script.json"
    if not script_path.is_file():
        return []
    data = json.loads(script_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("script"), dict):
        data = data["script"]
    lines = data.get("lines") if isinstance(data, dict) else data
    if not isinstance(lines, list):
        return []
    return [line if isinstance(line, dict) else {"text": str(line)} for line in lines]


def _load_timings(project_dir: Path) -> list[dict[str, Any]]:
    lines_path = project_dir / "data" / "lines.json"
    if not lines_path.is_file():
        return []
    try:
        data = json.loads(lines_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    lines = data.get("lines") if isinstance(data, dict) else data
    if not isinstance(lines, list):
        return []
    return [line for line in lines if isinstance(line, dict)]


def _fallback_duration(text: str) -> float:
    words = len(text.split())
    if words == 0:
        return 2.0
    return round(min(FALLBACK_MAX_DURATION, max(FALLBACK_MIN_DURATION, words * WORDS_PER_SECOND_FALLBACK)), 3)


def _classify_expression(text: str, index: int, total: int) -> str:
    lowered = text.lower()
    if index == 0:
        return "hook"
    if any(token in lowered for token in ("suddenly", "wait", "but ", "turns out", "revealing")):
        return "twist"
    if any(token in lowered for token in ("scream", "panic", "chase", "alarm", "runs")):
        return "panic"
    return "casual"


def _infer_place(text: str, caps: str, index: int = 0) -> str:
    haystack = f"{text} {caps}".lower()
    for place, keywords in _PLACE_KEYWORDS:
        if any(keyword in haystack for keyword in keywords):
            return place
    # Rotate unkeyworded shots across outdoor sets so the same Street sign
    # does not repeat in every shot (the "gross" recycled-sign problem).
    return _DEFAULT_PLACES[index % len(_DEFAULT_PLACES)]


def _timing_for(timings: list[dict[str, Any]], index: int) -> dict[str, Any]:
    return timings[index] if index < len(timings) else {}


def _cut_timing(
    timing: dict[str, Any], text: str, cursor: float
) -> tuple[float, float, float, str]:
    start = timing.get("start", timing.get("t0"))
    end = timing.get("end", timing.get("t1"))
    if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end > start:
        return float(start), float(end), round(float(end) - float(start), 3), "lines.json"
    duration = timing.get("duration", timing.get("dur"))
    if isinstance(duration, (int, float)) and duration > 0:
        t0 = float(start) if isinstance(start, (int, float)) else cursor
        return t0, round(t0 + float(duration), 3), round(float(duration), 3), "lines.json"
    duration = _fallback_duration(text)
    return cursor, round(cursor + duration, 3), duration, "fallback_clamped_1.5_2.5s"


def _load_script_payload(project_dir: Path) -> dict[str, Any]:
    script_path = project_dir / "script.json"
    if not script_path.is_file():
        return {}
    try:
        data = json.loads(script_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def build_scenes(project_dir: Path | str, is_long: bool = False, engine: str | None = None) -> dict[str, Any]:
    """Build the scene manifest dict from script.json + optional lines.json timings."""
    project_dir = Path(project_dir)
    width, height = _resolution(is_long)
    resolved_engine = _resolve_engine(engine)
    payload = _load_script_payload(project_dir)
    channel_id = str(payload.get("channel") or project_dir.name)
    lines = _load_script_lines(project_dir)
    timings = _load_timings(project_dir)

    scenes: list[dict[str, Any]] = []
    cursor = 0.0
    for index, line in enumerate(lines):
        text = str(line.get("text") or "")
        caps = str(line.get("caps") or "")
        timing = _timing_for(timings, index)
        t0, t1, duration, duration_source = _cut_timing(timing, text, cursor)
        expression = str(timing.get("expr") or _classify_expression(text, index, len(lines)))
        close_on_face = expression in _CLOSE_FACE_EXPRESSIONS or index == 0
        cap_hints = [part.strip() for part in caps.split("|") if part.strip()]
        scenes.append(
            {
                "index": index,
                "text": text,
                "duration": duration,
                "t0": round(t0, 3),
                "t1": round(t1, 3),
                "duration_source": duration_source,
                "place": _infer_place(text, caps, index),
                "expression": expression,
                # "mcu" not "cu": blox cu crops heads/arms at 9:16 (verified in sample frames).
                "camera": {"close_on_face": close_on_face, "shot": "mcu" if close_on_face else "ms"},
                "close_on_face": close_on_face,
                "caps": caps,
                "cap_hints": cap_hints,
            }
        )
        cursor = t1

    return {
        "version": 1,
        "channel": channel_id,
        "is_long": is_long,
        "width": width,
        "height": height,
        "fps": _fps(),
        "engine": resolved_engine,
        "total_duration": round(cursor, 3),
        "scenes": scenes,
    }


def _cast_palette(channel_id: str) -> dict[str, dict[str, Any]]:
    is_pl = "promptlogic" in str(channel_id or "").lower()
    lead_spec: dict[str, Any] = (
        {
            "skin": [0.95, 0.79, 0.62],
            "shirt": [0.1, 0.45, 0.88],
            "pants": [0.1, 0.14, 0.22],
            "shoes": [0.94, 0.96, 1.0],
            "hair": "cap",
            "hair_color": [0.08, 0.09, 0.12],
            "cap_color": [0.05, 0.68, 0.92],
            "extras": ["pocket"],
            "height": 1.0,
        }
        if is_pl
        else {
            "skin": [0.96, 0.8, 0.6],
            "shirt": [0.9, 0.2, 0.18],
            "pants": [0.15, 0.22, 0.6],
            "shoes": [0.95, 0.95, 0.95],
            "hair": "spiky",
            "hair_color": [0.85, 0.45, 0.12],
            "height": 1.0,
        }
    )
    return {
        "Lead": lead_spec,
        "Maya": {
            "skin": [0.94, 0.76, 0.62],
            "shirt": [0.9, 0.32, 0.52],
            "pants": [0.14, 0.26, 0.42],
            "shoes": [0.95, 0.95, 0.96],
            "hair": "long",
            "hair_color": [0.22, 0.12, 0.08],
            "height": 0.96,
        },
        "Sam": {
            "skin": [0.88, 0.68, 0.5],
            "shirt": [0.16, 0.52, 0.9],
            "pants": [0.22, 0.25, 0.3],
            "shoes": [0.92, 0.92, 0.95],
            "hair": "curly",
            "hair_color": [0.76, 0.58, 0.24],
            "extras": ["pocket"],
            "height": 0.98,
        },
        "Grandma": {
            "skin": [0.94, 0.78, 0.66],
            "shirt": [0.62, 0.45, 0.76],
            "pants": [0.24, 0.2, 0.32],
            "shoes": [0.22, 0.18, 0.2],
            "hair": "grey_old",
            "hair_color": [0.78, 0.78, 0.82],
            "extras": ["glasses", "cardigan"],
            "sleeves": "long",
            "height": 0.94,
        },
        "Principal": {
            "skin": [0.84, 0.64, 0.48],
            "shirt": [0.15, 0.17, 0.24],
            "pants": [0.09, 0.1, 0.14],
            "shoes": [0.08, 0.08, 0.1],
            "hair": "short",
            "hair_color": [0.1, 0.09, 0.09],
            "extras": ["collar", "tie"],
            "sleeves": "long",
            "height": 1.06,
        },
        "Other": {
            "skin": [0.72, 0.52, 0.38],
            "shirt": [0.12, 0.13, 0.2],
            "pants": [0.08, 0.08, 0.1],
            "shoes": [0.1, 0.1, 0.12],
            "hair": "cap",
            "hair_color": [0.05, 0.05, 0.06],
            "height": 1.04,
        },
    }


def _secondary_cast_for(haystack: str, idx: int) -> str | None:
    if any(w in haystack for w in ("grandma",)):
        return "Grandma"
    if any(w in haystack for w in ("principal", "boss", "manager", "guard", "teacher", "mayor", "police")):
        return "Principal"
    if any(w in haystack for w in ("maya", "elena", "clara", "zoe", "sister")):
        return "Maya"
    if any(w in haystack for w in ("sam", "liam", "noa", "brother")):
        return "Sam"
    if any(w in haystack for w in ("owen", "bob", "dan", "clerk", "mask", "they ", "he ", "she ", "two ", "both ", "kids", "everyone", "friend")):
        return ("Maya", "Sam", "Other")[idx % 3]
    return None


def _shot_fx(haystack: str) -> tuple[list[str], bool]:
    fx: list[str] = []
    flash = False
    if any(w in haystack for w in ("lightning", "zap", "thunder")):
        fx.extend(["storm@-1", "bolt@0.3"])
        flash = True
    elif any(w in haystack for w in ("sprinkler", "storm", "rain")):
        fx.append("raincloud@-1")
    elif any(w in haystack for w in ("fire", "sparks", "smoke", "explode", "explosion")):
        fx.append("smoke@0.15")
    return fx, flash


def _blox_spec(manifest: dict[str, Any]) -> dict[str, Any]:
    shots = []
    keys: list[str] = []
    scenes = manifest["scenes"]
    channel_id = str(manifest.get("channel") or "")
    for idx, scene in enumerate(scenes):
        for hint in scene["cap_hints"]:
            keys.extend(word.strip("*").strip() for word in hint.split() if word.strip("*").strip())
        text = scene["text"]
        caps = scene["caps"]
        expr = scene["expression"]
        dur = float(scene["duration"] or 2.0)
        haystack = f"{text} {caps}".lower()

        anim = _anim_for(text, caps, expr)
        face = _face_for(text, caps, expr)
        other_name = _secondary_cast_for(haystack, idx)
        x_pos = (-1.6 if idx % 2 == 0 else -1.4) if other_name else _X_POSITIONS[idx % len(_X_POSITIONS)]
        actor: dict[str, Any] = {
            "who": "Lead",
            "at": [x_pos, 0],
            "anim": anim,
            "face": face,
            "talk": [0, 99],
            "yaw": 18 if idx % 2 else -12,
        }
        if anim in _MOVE_ANIMS and not other_name:
            actor["walkTo"] = [_X_POSITIONS[(idx + 1) % len(_X_POSITIONS)], 0]
        elif anim in _MOVE_ANIMS and other_name:
            # Move only within Lead's left lane so actors never cross or overlap
            actor["walkTo"] = [x_pos + 0.4, 0]

        # Mid-shot emotional reaction flip behind a 3-frame natural blink
        if expr == "twist" and dur >= 2.0:
            pre_face = "worried" if face == "shock" else "think"
            actor["faceAt"] = [[0.0, pre_face], [round(dur * 0.58, 2), face]]
            actor["animAt"] = [[0.0, "think"], [round(dur * 0.58, 2), "shock"]]
        elif expr == "panic" and dur >= 2.2 and anim != "run":
            actor["faceAt"] = [[0.0, "worried"], [round(dur * 0.55, 2), face]]
        elif expr == "hook" and dur >= 2.2:
            actor["animAt"] = [[0.0, "point"], [round(dur * 0.58, 2), anim]]

        fx, flash = _shot_fx(haystack)
        if fx:
            actor["fx"] = fx

        actors = [actor]
        if other_name:
            # Keep >= 3.2 studs horizontal separation on opposite lanes so clash.txt stays 0
            other_x = 1.8
            other_face = "angry" if other_name == "Principal" else ("shock" if expr == "twist" else face)
            other: dict[str, Any] = {
                "who": other_name,
                "at": [other_x, 0.3],
                "anim": "angry" if other_name == "Principal" and expr in ("twist", "panic") else anim,
                "face": other_face,
                "talk": [0, 99],
                "yaw": -45,
            }
            if other["anim"] in _MOVE_ANIMS:
                other["walkTo"] = [other_x - 0.35, 0.3]
            actors.append(other)

        # Camera angle & push motion matched to emotional beats
        cam = scene["camera"]["shot"]
        move = "push" if scene["close_on_face"] else "creep"
        side = 1 if idx % 2 else -1
        shot_extra: dict[str, Any] = {}
        if idx == 0:
            cam = "mcu"
            move = "reveal_push"
            # Opening tight hook frames Lead solo unless explicitly 'two' on wide beat
            actors = [actor]
        elif expr == "twist":
            cam = "two" if other_name else "mcu"
            move = "crash_in"
            shot_extra["impact"] = round(min(0.35, dur * 0.35), 2)
        elif expr == "panic":
            cam = "two" if other_name else "low"
            move = "push"
        elif other_name and not scene["close_on_face"]:
            cam = "ots" if idx % 2 else "two"
        elif not scene["close_on_face"] and (idx % 4 == 3 or any(w in haystack for w in ("sign", "signs", "everyone", "street", "city"))):
            cam = "ws" if idx % 2 else "mls"
        if flash:
            shot_extra["flash"] = True
            shot_extra.setdefault("impact", 0.3)

        shot: dict[str, Any] = {
            "t0": scene["t0"],
            "t1": scene["t1"],
            "text": text,
            "set": scene["place"],
            "cam": cam,
            "side": side,
            "subject": "Lead",
            "mood": _mood_for(text, caps),
            "move": move,
            "actors": actors,
        }
        shot.update(shot_extra)
        shots.append(shot)

    return {
        "dur": manifest["total_duration"] or 0.0,
        "voice": "af_heart",
        "keys": sorted(set(keys)),
        "music": [[0, "playful"]],
        "cast": _cast_palette(channel_id),
        "shots": shots,
    }


def _placeholder_words(manifest: dict[str, Any]) -> list[list[Any]]:
    words: list[list[Any]] = []
    for scene in manifest["scenes"]:
        tokens = [w for w in scene["text"].split() if not w.startswith("(")]
        if not tokens:
            continue
        step = scene["duration"] * 0.9 / len(tokens)
        for offset, token in enumerate(tokens):
            start = scene["t0"] + offset * step
            words.append([token, round(start, 3), round(start + step, 3)])
    return words


def _convert_pipeline_words(words_path: Path) -> list[list[Any]]:
    """Convert pipeline words.json dicts to blox-kit [[word, start, end], ...]."""
    try:
        data = json.loads(words_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    converted: list[list[Any]] = []
    for item in data:
        try:
            if isinstance(item, dict):
                converted.append([str(item["w"]), round(float(item["s"]), 3), round(float(item["e"]), 3)])
            elif isinstance(item, (list, tuple)) and len(item) >= 3:
                converted.append([str(item[0]), round(float(item[1]), 3), round(float(item[2]), 3)])
        except (KeyError, TypeError, ValueError):
            continue
    return converted


def stage_blox_project(project_dir: Path, manifest: dict[str, Any]) -> Path:
    """Stage a blox-kit project under data/blender_project/ and return its path."""
    staged = project_dir / "data" / "blender_project"
    staged.mkdir(parents=True, exist_ok=True)
    spec = _blox_spec(manifest)
    (staged / "timed.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    (staged / "shots.py").write_text(
        "import json, os\n"
        f"SPEC = {spec!r}\n"
        "out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'timed.json')\n"
        "open(out, 'w', encoding='utf8').write(json.dumps(SPEC, indent=1))\n"
        "print('timed.json:', len(SPEC['shots']), 'shots')\n",
        encoding="utf-8",
    )

    words_path = project_dir / "data" / "words.json"
    converted_words = _convert_pipeline_words(words_path) if words_path.is_file() else []
    if converted_words:
        # blox compile.py unpacks [word, start, end] triples; pipeline dicts
        # would crash lip-sync. Pipeline post.py-style dicts are normalised here.
        (staged / "words.json").write_text(json.dumps(converted_words), encoding="utf-8")
    else:
        (staged / "words.json").write_text(
            json.dumps(_placeholder_words(manifest)), encoding="utf-8"
        )

    narration = project_dir / "data" / "narration.wav"
    staged_vo = staged / "vo.wav"
    if narration.is_file():
        shutil.copyfile(narration, staged_vo)
    elif staged_vo.exists():
        staged_vo.unlink()
    return staged


def build_render_command(
    blender_bin: str,
    kit_run_py: Path,
    blox_project_dir: Path,
    width: int,
    height: int,
    fps: int,
    engine: str,
) -> tuple[list[str], dict[str, str]]:
    """Return (command, env overrides) for the headless kit run.

    Resolution/fps/engine travel in env (see module docstring: upstream
    run.py defines no such flags) and are echoed in render_plan.json.
    """
    # run.py is a plain-Python orchestrator: it expects sys.argv[1] to be the
    # project dir, which Blender's own --python argv layout would break.
    # Invoke it with this interpreter; run.py shells out to $BLENDER itself.
    # The post stage is excluded (see module docstring): frames are encoded
    # to a silent MP4 by _encode_frames so the pipeline's mix/captions win.
    command = [
        sys.executable,
        str(kit_run_py),
        str(blox_project_dir),
        "shots",
        "voice",
        "compile",
        "render",
    ]
    env = {
        "BLENDER": blender_bin,
        "BLOX_ENGINE": engine,
        "BLOX_WIDTH": str(width),
        "BLOX_HEIGHT": str(height),
        "BLOX_FPS": str(fps),
    }
    return command, env


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _expected_frame_count(manifest: dict[str, Any]) -> int:
    total = float(manifest.get("total_duration") or 0.0)
    fps = int(manifest.get("fps") or FPS)
    return int(math.ceil(total * fps)) if total > 0 else 0


def _encode_frames(staged_project: Path, output_path: Path, manifest: dict[str, Any]) -> list[str]:
    """Encode blox rendered JPEG frames to a silent MP4; fail if incomplete.

    blox's render_par.py does not propagate Blender subprocess failures, so
    frame completeness is verified here before accepting the render.
    """
    frames_dir = staged_project / "frames"
    expected = _expected_frame_count(manifest)
    frame_files = sorted(frames_dir.glob("*.jpg")) if frames_dir.is_dir() else []
    if expected == 0 or len(frame_files) != expected:
        raise RuntimeError(
            f"incomplete blox frames in {frames_dir}: got {len(frame_files)}, expected {expected}"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(int(manifest.get("fps") or FPS)),
        "-i", str(frames_dir / "%05d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(output_path),
    ]
    result = subprocess.run(cmd, check=False)
    if getattr(result, "returncode", 1) != 0 or not output_path.is_file():
        raise RuntimeError(f"ffmpeg frame encode failed (returncode={getattr(result, 'returncode', 1)})")
    return cmd


def render_project(
    project_dir: Path | str,
    is_long: bool = False,
    engine: str | None = None,
    blender_bin: str = "blender",
    dry_run: bool = False,
    strict: bool = False,
) -> Path:
    """Render blocky Blender visuals for a project; return the output mp4 path.

    See the module docstring for the parent integration contract. With
    ``dry_run=True`` (or Blender/blox-kit missing and ``strict=False``) this
    writes the manifest + render plan, warns, and returns the intended
    output path without raising or invoking Blender.
    """
    project_dir = Path(project_dir)
    data_dir = project_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    manifest = build_scenes(project_dir, is_long=is_long, engine=engine)
    width, height = manifest["width"], manifest["height"]
    resolved_engine = manifest["engine"]
    manifest_path = data_dir / "blender_scenes.json"
    _write_json(manifest_path, manifest)

    staged_project = stage_blox_project(project_dir, manifest)
    has_voice = (staged_project / "vo.wav").is_file()
    kit_run_py = _find_kit_run_py(project_dir)
    resolved_blender = _resolve_blender(blender_bin)

    output_path = project_dir / "renders" / "blender_visuals.mp4"
    blox_output = staged_project / "out" / "blender_project.mp4"

    command, env_overrides = build_render_command(
        resolved_blender or blender_bin,
        kit_run_py or (_REPO_ROOT / "blox-kit" / "run.py"),
        staged_project,
        width,
        height,
        int(manifest["fps"]),
        resolved_engine,
    )
    if not has_voice:
        # Avoid the kit auto-installing Kokoro (~2 GB) just to render visuals.
        env_overrides["BLOX_NO_VOICE"] = "1"

    skip_reason: str | None = None
    if dry_run:
        skip_reason = "dry_run"
    elif resolved_blender is None:
        skip_reason = f"blender binary not found: {blender_bin!r} (install Blender or set blender_bin)"
    elif kit_run_py is None:
        skip_reason = "blox-kit not found: run scripts/fetch_blox_kit.sh"
    elif shutil.which("ffmpeg") is None:
        skip_reason = "ffmpeg not found on PATH (required to encode rendered frames)"

    plan: dict[str, Any] = {
        "status": "skipped" if skip_reason else "pending",
        "reason": skip_reason,
        "command": command,
        "command_str": shlex.join(command),
        "env": env_overrides,
        "width": width,
        "height": height,
        "fps": int(manifest["fps"]),
        "engine": resolved_engine,
        "fallback_engine": FALLBACK_ENGINE,
        "is_long": is_long,
        "output": str(output_path),
        "blox_output": str(blox_output),
        "frames_dir": str(staged_project / "frames"),
        "expected_frames": _expected_frame_count(manifest),
        "manifest": str(manifest_path),
        "blender_project": str(staged_project),
        "scene_count": len(manifest["scenes"]),
        "total_duration": manifest["total_duration"],
        "dry_run": dry_run,
        "strict": strict,
    }

    if skip_reason:
        plan["status"] = "planned"
        _write_json(data_dir / "render_plan.json", plan)
        message = f"blender visuals skipped ({skip_reason}); wrote manifest + render plan"
        if strict:
            raise RuntimeError(message)
        _warn(message)
        return output_path

    assert kit_run_py is not None and resolved_blender is not None
    engines_to_try = [resolved_engine]
    if resolved_engine != FALLBACK_ENGINE:
        engines_to_try.append(FALLBACK_ENGINE)

    attempts: list[dict[str, Any]] = []
    timeout_s = _render_timeout_seconds()
    for attempt_engine in engines_to_try:
        attempt_env = {**os.environ, **env_overrides, "BLOX_ENGINE": attempt_engine}
        try:
            result = subprocess.run(list(command), env=attempt_env, check=False, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            # A timed-out attempt must not cascade into a second full render
            # attempt; record it and let the caller fall back (Canvas).
            attempts.append({"engine": attempt_engine, "returncode": -9, "timeout_seconds": timeout_s})
            break
        returncode = getattr(result, "returncode", 1)
        attempts.append({"engine": attempt_engine, "returncode": returncode})
        if returncode == 0:
            break

    plan["attempts"] = attempts
    plan["engine"] = attempts[-1]["engine"] if attempts else resolved_engine
    succeeded = bool(attempts) and attempts[-1]["returncode"] == 0

    if not succeeded:
        plan["status"] = "failed"
        _write_json(data_dir / "render_plan.json", plan)
        message = f"blender render failed (attempts: {attempts}); see blox-kit logs in {staged_project}"
        if strict:
            raise RuntimeError(message)
        _warn(message)
        return output_path

    try:
        plan["encode_command"] = _encode_frames(staged_project, output_path, manifest)
    except Exception as exc:
        plan["status"] = "failed"
        plan["encode_error"] = str(exc)
        _write_json(data_dir / "render_plan.json", plan)
        message = f"blender frame encode failed ({exc}); see blox-kit logs in {staged_project}"
        if strict:
            raise RuntimeError(message) from exc
        _warn(message)
        return output_path

    plan["status"] = "rendered"
    _write_json(data_dir / "render_plan.json", plan)
    return output_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("--long", action="store_true", dest="is_long")
    parser.add_argument("--engine", default=None)
    parser.add_argument("--blender-bin", default="blender")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    print(
        render_project(
            args.project_dir,
            is_long=args.is_long,
            engine=args.engine,
            blender_bin=args.blender_bin,
            dry_run=args.dry_run,
            strict=args.strict,
        )
    )
