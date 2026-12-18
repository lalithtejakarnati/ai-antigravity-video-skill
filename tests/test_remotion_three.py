import json
import math
import os
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest
from PIL import Image, ImageStat

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import quality_check  # noqa: E402
import visuals  # noqa: E402


def _make_sample_project(
    proj_dir: Path,
    channel: str = "backpage",
    aspect: str = "9:16",
    with_audio: bool = False,
) -> Path:
    """Create an isolated temporary block-story project under tmp_path."""
    (proj_dir / "data").mkdir(parents=True, exist_ok=True)
    script = {
        "title": "The Quiet Clock",
        "channel": channel,
        "format": "long" if aspect == "16:9" else "short",
        "aspect": aspect,
        "style": "block-story",
        "episode": 1,
        "total_episodes": 5,
        "story_bible": {
            "title": "The Quiet Clock",
            "setting": "daylight_town" if channel == "backpage" else "lab_studio",
            "characters": {
                "leo": {"id": "leo", "name": "Leo", "shirt": "#D94E41", "pants": "#2B4C7E"},
                "maya": {"id": "maya", "name": "Maya", "shirt": "#7C3AED", "lashes": True},
            },
        },
        "lines": [
            {
                "text": "In this town, clocks run backward.",
                "caps": "CLOCKS RUN *BACKWARD",
                "emotion": "hook",
                "speaker": "leo",
                "cast": ["leo"],
                "setting": "daylight_town" if channel == "backpage" else "lab_studio",
                "shot": "establishing",
                "tension": 0.35,
            },
            {
                "text": "Maya steps inside the warm room.",
                "caps": "WARM *ROOM",
                "emotion": "curious",
                "speaker": "maya",
                "cast": ["maya", "leo"],
                "setting": "classroom_warm",
                "shot": "two_shot",
                "tension": 0.55,
            },
            {
                "text": "Suddenly every bell stops at twilight.",
                "caps": "STOPPED AT *TWILIGHT",
                "emotion": "twist",
                "speaker": "leo",
                "cast": ["leo"],
                "setting": "twilight_plaza" if channel == "backpage" else "park_path",
                "shot": "closeup",
                "tension": 0.85,
            },
        ],
    }
    lines_json = {
        "duration": 6.0,
        "lines": [
            {"i": 0, "text": script["lines"][0]["text"], "start": 0.15, "end": 1.85},
            {"i": 1, "text": script["lines"][1]["text"], "start": 2.15, "end": 3.85},
            {"i": 2, "text": script["lines"][2]["text"], "start": 4.10, "end": 5.80},
        ],
    }
    words_json = [
        {"w": "In", "line": 0, "s": 0.18, "e": 0.38},
        {"w": "this", "line": 0, "s": 0.40, "e": 0.65},
        {"w": "town,", "line": 0, "s": 0.68, "e": 1.00},
        {"w": "clocks", "line": 0, "s": 1.05, "e": 1.38},
        {"w": "run", "line": 0, "s": 1.40, "e": 1.60},
        {"w": "backward.", "line": 0, "s": 1.62, "e": 1.84},
        {"w": "Maya", "line": 1, "s": 2.18, "e": 2.48},
        {"w": "steps", "line": 1, "s": 2.50, "e": 2.82},
        {"w": "inside", "line": 1, "s": 2.85, "e": 3.18},
        {"w": "the", "line": 1, "s": 3.20, "e": 3.35},
        {"w": "warm", "line": 1, "s": 3.38, "e": 3.60},
        {"w": "room.", "line": 1, "s": 3.62, "e": 3.84},
        {"w": "Suddenly", "line": 2, "s": 4.12, "e": 4.50},
        {"w": "every", "line": 2, "s": 4.52, "e": 4.82},
        {"w": "bell", "line": 2, "s": 4.85, "e": 5.12},
        {"w": "stops", "line": 2, "s": 5.15, "e": 5.42},
        {"w": "at", "line": 2, "s": 5.44, "e": 5.56},
        {"w": "twilight.", "line": 2, "s": 5.58, "e": 5.79},
    ]
    (proj_dir / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    (proj_dir / "data" / "lines.json").write_text(json.dumps(lines_json, indent=2), encoding="utf-8")
    (proj_dir / "data" / "words.json").write_text(json.dumps(words_json, indent=2), encoding="utf-8")

    if with_audio:
        sr = 24000
        dur_s = 6.0
        total_samples = int(sr * dur_s)
        wav_path = proj_dir / "data" / "mix.wav"
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            frames = bytearray()
            for n in range(total_samples):
                sample = int(2200 * math.sin(2 * math.pi * 220 * (n / sr)))
                frames.extend(struct.pack("<h", sample))
            wf.writeframes(bytes(frames))

    return proj_dir


def _assert_image_non_blank(img_path: Path, expected_w: int, expected_h: int) -> None:
    assert img_path.exists() and img_path.stat().st_size > 1000
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        assert rgb.size == (expected_w, expected_h), f"Expected {expected_w}x{expected_h}, got {rgb.size}"
        stat = ImageStat.Stat(rgb)
        assert max(stat.stddev) > 5.0, f"Image {img_path} appears blank/uniform: stddev={stat.stddev}"


def test_typescript_typecheck():
    proc = subprocess.run(
        ["npx", "tsc", "--noEmit"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"tsc failed:\n{proc.stdout}\n{proc.stderr}"


def test_no_math_random_in_remotion():
    for path in (REPO_ROOT / "remotion").rglob("*"):
        if path.is_file() and path.suffix in {".ts", ".tsx", ".mjs"}:
            text = path.read_text(encoding="utf-8")
            assert "Math.random" not in text, f"Math.random found in {path}"
            assert "UnrealBloomPass" not in text, f"UnrealBloomPass found in {path}"


def test_types_helpers_lipsync_and_determinism():
    node_code = r"""
import fs from 'node:fs';
import ts from 'typescript';

const src = fs.readFileSync('remotion/types.ts', 'utf8');
const js = ts.transpileModule(src, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const mod = await import('data:text/javascript;base64,' + Buffer.from(js).toString('base64'));

const words = [
  { w: 'hello', line: 0, s: 1.0, e: 1.6 },
  { w: 'world', line: 0, s: 2.2, e: 2.8 },
];

const mid = mod.getMouthOpenAmount(words, 1.3, 0);
const pause = mod.getMouthOpenAmount(words, 1.9, 0);
const before = mod.getMouthOpenAmount(words, 0.2, 0);

const r1 = mod.seededRandom(42);
const r2 = mod.seededRandom(42);

const plSetting = mod.resolveSetting({ text: 'code ai chip', setting: 'cyber_city' }, 'promptlogic', null);
const explicitEmo = mod.resolveEmotion({ text: 'test', emotion: 'determined' }, 0, 3);

process.stdout.write(JSON.stringify({ mid, pause, before, r1, r2, plSetting, explicitEmo }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["mid"]["open"] > 0.15
    assert out["mid"]["activeWord"] == "hello"
    assert out["pause"]["open"] == 0 and out["pause"]["wide"] == 0
    assert out["before"]["open"] == 0
    assert out["r1"] == out["r2"]
    assert out["plSetting"] == "lab_studio"
    assert out["explicitEmo"] == "determined"


def test_remotion_compositions_metadata(tmp_path: Path):
    proj_short = _make_sample_project(tmp_path / "short_proj", channel="backpage", aspect="9:16")
    proj_long = _make_sample_project(tmp_path / "long_proj", channel="promptlogic", aspect="16:9")

    p_short = subprocess.run(
        ["node", "remotion/render.mjs", "--project", str(proj_short), "--mode=check", "--aspect=9:16", "--fps=24"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    meta_short = json.loads(p_short.stdout)
    assert meta_short["ok"] is True
    assert meta_short["composition"]["id"] == "BlockStoryShort"
    assert meta_short["composition"]["width"] == 1080
    assert meta_short["composition"]["height"] == 1920
    assert meta_short["composition"]["fps"] == 24
    assert meta_short["composition"]["durationInFrames"] == 144

    p_long = subprocess.run(
        ["node", "remotion/render.mjs", "--project", str(proj_long), "--mode=check", "--aspect=16:9", "--fps=24"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    meta_long = json.loads(p_long.stdout)
    assert meta_long["ok"] is True
    assert meta_long["cachedBundle"] is True
    assert meta_long["composition"]["id"] == "BlockStoryLong"
    assert meta_long["composition"]["width"] == 1920
    assert meta_long["composition"]["height"] == 1080
    assert meta_long["composition"]["fps"] == 24
    assert meta_long["composition"]["durationInFrames"] == 144


def test_render_thumbnail_stills_non_blank(tmp_path: Path):
    proj = _make_sample_project(tmp_path / "thumb_proj", channel="promptlogic", aspect="16:9")
    long_thumb = tmp_path / "thumb_long.png"
    short_thumb = tmp_path / "thumb_short.png"

    subprocess.run(
        [
            "node", "remotion/render.mjs",
            "--project", str(proj),
            "--mode=thumb",
            "--aspect=16:9",
            "--ep=1",
            "--thumb-title=CLOCKS RUN BACKWARD",
            "--out", str(long_thumb),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    _assert_image_non_blank(long_thumb, 1280, 720)

    subprocess.run(
        [
            "node", "remotion/render.mjs",
            "--project", str(proj),
            "--mode=thumb",
            "--aspect=9:16",
            "--out", str(short_thumb),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    _assert_image_non_blank(short_thumb, 1080, 1920)


def test_render_15_frame_mp4_non_blank(tmp_path: Path):
    proj = _make_sample_project(tmp_path / "video_proj", channel="backpage", aspect="9:16", with_audio=True)
    out_mp4 = tmp_path / "sample_15f.mp4"

    subprocess.run(
        [
            "node", "remotion/render.mjs",
            "--project", str(proj),
            "--mode=video",
            "--aspect=9:16",
            "--fps=24",
            "--frame-range=0-14",
            "--draft",
            "--out", str(out_mp4),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert out_mp4.exists() and out_mp4.stat().st_size > 10_000

    probe = quality_check.probe_media_file(out_mp4)
    v_streams = [s for s in probe["streams"] if s["codec_type"] == "video"]
    a_streams = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    assert len(v_streams) == 1
    assert len(a_streams) == 1
    assert v_streams[0]["width"] == 1080
    assert v_streams[0]["height"] == 1920
    assert v_streams[0]["codec_name"] == "h264"

    if shutil.which("ffmpeg"):
        f0 = tmp_path / "f0.png"
        f12 = tmp_path / "f12.png"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(out_mp4), "-vf", "select=eq(n\\,0)", "-vframes", "1", str(f0)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(out_mp4), "-vf", "select=eq(n\\,12)", "-vframes", "1", str(f12)],
            check=True,
        )
        _assert_image_non_blank(f0, 1080, 1920)
        _assert_image_non_blank(f12, 1080, 1920)


def test_legacy_generator_registry_and_render_routing(tmp_path: Path):
    reg = json.loads((REPO_ROOT / "styles" / "registry.json").read_text(encoding="utf-8"))
    bs = next(s for s in reg["styles"] if s["style_id"] == "block-story")
    assert bs["active"] is True
    assert bs["config"]["engine"] == "remotion-three"
    assert set(bs["supported_formats"]) >= {"short", "long"}
    assert set(bs["channel_compatibility"]) >= {"backpage", "promptlogic"}

    # visuals.py generates non-neon daylight promptlogic shots.js with zero forbidden text calls
    pl_shots = visuals.generate_shots_js({"id": "promptlogic"}, style="block-story", is_long=True)
    assert "lab_studio" in pl_shots
    assert "microMoodSnap" not in pl_shots
    assert "getWordTalk" in pl_shots
    fake_proj = tmp_path / "fake_visual_proj"
    (fake_proj / "src").mkdir(parents=True)
    (fake_proj / "src" / "shots.js").write_text(pl_shots, encoding="utf-8")
    assert quality_check.validate_zero_text_visuals(proj_dir=fake_proj) == []

    # main.js uses full native W * RES x H * RES (no 1280x720 downscale)
    main_js = (REPO_ROOT / "styles" / "block-story" / "example" / "src" / "main.js").read_text(encoding="utf-8")
    assert "1280" not in main_js
    assert "Math.round(W * RES)" in main_js

    # blockworld.js has no AdditiveBlending or radial neon lie glow
    bw_js = (REPO_ROOT / "styles" / "block-story" / "example" / "src" / "core" / "blockworld.js").read_text(encoding="utf-8")
    assert "AdditiveBlending" not in bw_js
    assert "Neon glowing cyan lie aura" not in bw_js

    # scripts/render invokes Remotion for block-story --thumb
    proj = _make_sample_project(tmp_path / "cli_proj", channel="backpage", aspect="16:9")
    thumb_out = tmp_path / "cli_thumb.png"
    subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "render"), str(proj), "--thumb", str(thumb_out), "--16:9"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    _assert_image_non_blank(thumb_out, 1280, 720)
