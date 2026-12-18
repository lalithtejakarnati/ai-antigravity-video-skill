"""Tests for ruthless video QA gates, crash-recoverable job checkpoints, and cost caps.

Uses real miniature FFmpeg MP4 fixtures and Pillow image fixtures inside ``tmp_path``
so repository ``history/*.json`` files are never mutated.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pytest
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts import cost_tracker, job_store, quality_check


def _ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pytest.skip("ffmpeg binary not available in test environment")
        raise


def _make_mp4(
    out_path: Path,
    width: int,
    height: int,
    duration: float = 2.0,
    video_source: str = "testsrc2",
    audio_mode: str = "tone",  # "tone" | "silent" | "mid_silence" | "none"
    fade_black_intro: float = 0.0,
) -> Path:
    ffmpeg = _ffmpeg_exe()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if video_source == "black":
        v_input = f"color=c=black:s={width}x{height}:r=24:d={duration}"
    else:
        v_input = f"testsrc2=s={width}x{height}:r=24:d={duration}"

    cmd = [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", v_input]
    vf = None
    if fade_black_intro > 0:
        vf = f"fade=t=in:st=0:d={fade_black_intro}"

    if audio_mode == "tone":
        cmd.extend(["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}"])
        if vf:
            cmd.extend(["-vf", vf])
        cmd.extend(["-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
    elif audio_mode == "silent":
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
        if vf:
            cmd.extend(["-vf", vf])
        cmd.extend(["-t", str(duration), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
    elif audio_mode == "mid_silence":
        # 1s tone -> 3.0s silence -> 1s tone (total 5s)
        cmd.extend(["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}"])
        if vf:
            cmd.extend(["-vf", vf])
        cmd.extend([
            "-af", "volume=enable='between(t,1.0,4.0)':volume=0",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    elif audio_mode == "none":
        if vf:
            cmd.extend(["-vf", vf])
        cmd.extend(["-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    else:
        raise ValueError(audio_mode)

    cmd.append(str(out_path))
    subprocess.run(cmd, check=True)
    return out_path


def _make_thumbnail(out_path: Path, width: int, height: int, blank: bool = False) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if blank:
        img = Image.new("RGB", (width, height), color=(15, 15, 15))
    else:
        img = Image.new("RGB", (width, height), color=(30, 34, 42))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, width // 2, height], fill=(229, 169, 60))
        draw.ellipse([width // 4, height // 4, 3 * width // 4, 3 * height // 4], fill=(37, 99, 235), outline=(255, 255, 255), width=8)
    img.save(out_path, format="JPEG", quality=90)
    return out_path


def _channel_cfg() -> dict:
    return {
        "id": "backpage",
        "name": "The Back Page",
        "shorts_max_title_chars": 49,
    }


def _build_valid_project(proj_dir: Path, fmt: str, duration: float = 2.0) -> Path:
    (proj_dir / "src").mkdir(parents=True, exist_ok=True)
    (proj_dir / "data").mkdir(parents=True, exist_ok=True)
    (proj_dir / "renders").mkdir(parents=True, exist_ok=True)

    (proj_dir / "src" / "shots.js").write_text("export function draw(t) { return t; }\n", encoding="utf-8")
    w, h = (1080, 1920) if fmt == "short" else (1920, 1080)
    script = {
        "title": "Why Deep Sea Divers Never Ascend Fast",
        "lines": [
            {
                "text": "In this pressure chamber, rising too fast turns blood into bubbles.",
                "caps": "In this *chamber | rising *fast | turns *blood",
                "break": 0.25,
                "emotion": "hook",
                "speaker": "narrator",
                "cast": ["diver_1"],
                "setting": "lab_studio",
                "shot": "establishing",
                "tension": 0.85,
                "sfx": "whoosh",
            }
        ],
    }
    (proj_dir / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    (proj_dir / "data" / "lines.json").write_text(
        json.dumps({"duration": duration, "lines": [{"i": 0, "text": script["lines"][0]["text"], "start": 0.2, "end": duration - 0.2}]}),
        encoding="utf-8",
    )
    (proj_dir / "data" / "words.json").write_text(
        json.dumps([
            {"w": "In", "line": 0, "s": 0.2, "e": 0.4},
            {"w": "this", "line": 0, "s": 0.4, "e": 0.6},
            {"w": "chamber", "line": 0, "s": 0.6, "e": 1.0},
        ]),
        encoding="utf-8",
    )
    (proj_dir / "data" / "cues.json").write_text(
        json.dumps({"duration": duration, "format": "9:16" if fmt == "short" else "16:9", "width": w, "height": h, "cues": [{"t": 0.2, "type": "whoosh"}]}),
        encoding="utf-8",
    )
    mp4 = proj_dir / "renders" / f"demo_{fmt}.mp4"
    _make_mp4(mp4, w, h, duration=duration, video_source="testsrc2", audio_mode="tone")
    if fmt == "long":
        _make_thumbnail(proj_dir / "renders" / f"demo_{fmt}_thumb.jpg", 1280, 720, blank=False)
    return mp4


# ---------------------------------------------------------------------------
# 1. Quality Check Media, Content, Caption & Thumbnail QA Tests
# ---------------------------------------------------------------------------

def test_valid_short_and_long_fixtures_pass(tmp_path: Path):
    short_proj = tmp_path / "short_proj"
    short_mp4 = _build_valid_project(short_proj, "short", duration=2.0)
    ok_s, issues_s = quality_check.validate_video_qa(
        mp4_path=short_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        proj_dir=short_proj,
        title="Why Deep Sea Divers Never Ascend Fast",
        min_short_duration=1.0,
    )
    assert ok_s, f"Valid short fixture failed QA: {issues_s}"

    long_proj = tmp_path / "long_proj"
    long_mp4 = _build_valid_project(long_proj, "long", duration=2.0)
    series_info = {
        "episode": 2,
        "total_episodes": 5,
        "series_style": "block-story",
        "series_title": "Pressure Limits of the Ocean",
    }
    ok_l, issues_l = quality_check.validate_video_qa(
        mp4_path=long_mp4,
        format_type="long",
        channel_config=_channel_cfg(),
        style_id="block-story",
        series_info=series_info,
        min_long_duration=1.0,
        proj_dir=long_proj,
        title="Ep. 2/5: Pressure Limits of the Ocean",
    )
    assert ok_l, f"Valid long fixture failed QA: {issues_l}"


def test_catches_all_black_mp4_and_allows_brief_fade_in(tmp_path: Path):
    black_mp4 = _make_mp4(tmp_path / "all_black.mp4", 1080, 1920, duration=2.0, video_source="black", audio_mode="tone")
    ok_bf, bf_issues = quality_check.check_black_frames(black_mp4)
    assert not ok_bf
    assert any("BLACK FRAME VIOLATION" in i for i in bf_issues)

    ok_qa, qa_issues = quality_check.validate_video_qa(
        mp4_path=black_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Black Frame Trap",
        min_short_duration=1.0,
    )
    assert not ok_qa
    assert any("BLACK FRAME" in i for i in qa_issues)

    # Brief 0.35s fade-in on a 2.5s colorful clip must NOT trigger false failure
    fade_mp4 = _make_mp4(tmp_path / "fade_ok.mp4", 1080, 1920, duration=2.5, video_source="testsrc2", audio_mode="tone", fade_black_intro=0.35)
    ok_fade, fade_issues = quality_check.check_black_frames(fade_mp4)
    assert ok_fade, f"Brief 0.35s fade-in falsely flagged: {fade_issues}"


def test_catches_muted_silent_mp4_mid_silence_and_missing_audio(tmp_path: Path):
    silent_mp4 = _make_mp4(tmp_path / "silent.mp4", 1080, 1920, duration=2.0, video_source="testsrc2", audio_mode="silent")
    ok_aud, aud_issues = quality_check.check_audio_integrity(silent_mp4)
    assert not ok_aud
    assert any("SILENT AUDIO VIOLATION" in i for i in aud_issues)

    ok_qa, qa_issues = quality_check.validate_video_qa(
        mp4_path=silent_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Muted Video",
        min_short_duration=1.0,
    )
    assert not ok_qa
    assert any("SILENT AUDIO VIOLATION" in i for i in qa_issues)

    # Mid-video 3.0s silence gap (> 2.5s limit)
    gap_mp4 = _make_mp4(tmp_path / "mid_silence.mp4", 1080, 1920, duration=5.0, video_source="testsrc2", audio_mode="mid_silence")
    ok_gap, gap_issues = quality_check.check_audio_integrity(gap_mp4)
    assert not ok_gap
    assert any("AUDIO SILENCE VIOLATION" in i for i in gap_issues)

    # Container with zero audio streams
    no_audio_mp4 = _make_mp4(tmp_path / "no_audio.mp4", 1080, 1920, duration=2.0, video_source="testsrc2", audio_mode="none")
    ok_na, na_issues = quality_check.validate_video_qa(
        mp4_path=no_audio_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="No Audio Stream",
        min_short_duration=1.0,
    )
    assert not ok_na
    assert any("Missing audio stream" in i for i in na_issues)


def test_catches_truncated_narration_duration_drift(tmp_path: Path):
    trunc_mp4 = _make_mp4(tmp_path / "truncated.mp4", 1080, 1920, duration=2.0, video_source="testsrc2", audio_mode="tone")
    ok_aud, aud_issues = quality_check.check_audio_integrity(trunc_mp4, expected_audio_duration=12.0)
    assert not ok_aud
    assert any("TRUNCATED NARRATION" in i for i in aud_issues)

    ok_qa, qa_issues = quality_check.validate_video_qa(
        mp4_path=trunc_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Truncated Narration",
        expected_audio_duration=12.0,
        min_short_duration=1.0,
    )
    assert not ok_qa
    assert any("TRUNCATED NARRATION" in i for i in qa_issues)

    # Also catches truncated duration compared to a 100-word script even without expected_audio_duration
    long_script = [{"text": " ".join(["word"] * 25)} for _ in range(4)]
    ok_scr, scr_issues = quality_check.check_audio_integrity(trunc_mp4, script_lines=long_script)
    assert not ok_scr
    assert any("TRUNCATED NARRATION" in i for i in scr_issues)


def test_catches_wrong_resolution_and_aspect_ratio(tmp_path: Path):
    # 1280x720 is 16:9, but fails minimum 1920x1080 long-form requirement!
    hd720_mp4 = _make_mp4(tmp_path / "wrong_1280x720.mp4", 1280, 720, duration=2.0, video_source="testsrc2", audio_mode="tone")
    thumb = _make_thumbnail(tmp_path / "thumb_ok.jpg", 1280, 720, blank=False)
    ok_720, issues_720 = quality_check.validate_video_qa(
        mp4_path=hd720_mp4,
        format_type="long",
        channel_config=_channel_cfg(),
        style_id="block-story",
        min_long_duration=1.0,
        title="1280x720 Wrong Resolution",
        thumb_path=thumb,
    )
    assert not ok_720
    assert any("1920x1080" in i for i in issues_720)

    # 1920x1200 (16:10) meets >= 1920x1080 pixels, but fails strict 16:9 aspect ratio!
    ratio_16_10_mp4 = _make_mp4(tmp_path / "wrong_1920x1200.mp4", 1920, 1200, duration=2.0, video_source="testsrc2", audio_mode="tone")
    ok_aspect, issues_aspect = quality_check.validate_video_qa(
        mp4_path=ratio_16_10_mp4,
        format_type="long",
        channel_config=_channel_cfg(),
        style_id="block-story",
        min_long_duration=1.0,
        title="1920x1200 Aspect Mismatch",
        thumb_path=thumb,
    )
    assert not ok_aspect
    assert any("16:9 aspect ratio" in i for i in issues_aspect)

    # 720x1280 fails strict 1080x1920 Shorts requirement
    short_720_mp4 = _make_mp4(tmp_path / "short_720x1280.mp4", 720, 1280, duration=2.0, video_source="testsrc2", audio_mode="tone")
    ok_s720, issues_s720 = quality_check.validate_video_qa(
        mp4_path=short_720_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Small Short",
        min_short_duration=1.0,
    )
    assert not ok_s720
    assert any("1080x1920" in i for i in issues_s720)


def test_catches_overflowing_subtitle_json_and_validates_example_captions(tmp_path: Path):
    overflow_json = tmp_path / "overflow_cues.json"
    overflow_json.write_text(
        json.dumps({
            "duration": 5.0,
            "width": 1080,
            "height": 1920,
            "captions": [
                {
                    "text": "THIS CAPTION CHUNK IS FAR TOO LONG AND OVERFLOWS OUTSIDE THE 1080PX VERTICAL VIDEO FRAME",
                    "s": 0.2,
                    "e": 1.8,
                },
                {
                    "text": "NEGATIVE TIME",
                    "s": -0.5,
                    "e": 0.5,
                },
                {
                    "text": "INVERTED TIME",
                    "s": 2.5,
                    "e": 1.2,
                },
            ],
        }),
        encoding="utf-8",
    )
    ok_cap, cap_issues = quality_check.check_caption_bounds(overflow_json, 1080, 1920)
    assert not ok_cap
    assert any("CAPTION OVERFLOW" in i for i in cap_issues)
    assert any("Negative start timestamp" in i for i in cap_issues)
    assert any("Inverted timestamps" in i for i in cap_issues)

    # Also test validate_video_qa catches overflowing cues_or_words
    valid_short = _make_mp4(tmp_path / "short_ok_for_cap.mp4", 1080, 1920, duration=2.0, video_source="testsrc2", audio_mode="tone")
    ok_qa, qa_issues = quality_check.validate_video_qa(
        mp4_path=valid_short,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Caption Overflow Check",
        cues_or_words=overflow_json,
        min_short_duration=1.0,
    )
    assert not ok_qa
    assert any("CAPTION OVERFLOW" in i for i in qa_issues)

    # Repo block-story example data must cleanly pass caption bounds
    ex_dir = ROOT_DIR / "styles" / "block-story" / "example"
    for rel in ("data/words.json", "data/cues.json", "script.json"):
        p = ex_dir / rel
        if p.exists():
            ok_ex, ex_issues = quality_check.check_caption_bounds(p, 1080, 1920)
            assert ok_ex, f"Example {rel} failed caption bounds: {ex_issues}"


def test_catches_missing_blank_and_undersized_thumbnails(tmp_path: Path):
    long_mp4 = _make_mp4(tmp_path / "long_no_thumb.mp4", 1920, 1080, duration=2.0, video_source="testsrc2", audio_mode="tone")

    # 1. Missing thumbnail on long-form
    ok_missing, issues_missing = quality_check.validate_video_qa(
        mp4_path=long_mp4,
        format_type="long",
        channel_config=_channel_cfg(),
        style_id="block-story",
        min_long_duration=1.0,
        title="Missing Thumbnail Test",
    )
    assert not ok_missing
    assert any("MISSING THUMBNAIL" in i for i in issues_missing)

    # 2. Blank solid-color thumbnail
    blank_thumb = _make_thumbnail(tmp_path / "blank_thumb.jpg", 1280, 720, blank=True)
    ok_blank, issues_blank = quality_check.check_thumbnail_qa(blank_thumb, "long")
    assert not ok_blank
    assert any("BLANK THUMBNAIL" in i for i in issues_blank)

    # 3. Undersized thumbnail
    small_thumb = _make_thumbnail(tmp_path / "small_thumb.jpg", 640, 360, blank=False)
    ok_small, issues_small = quality_check.check_thumbnail_qa(small_thumb, "long")
    assert not ok_small
    assert any("THUMBNAIL RESOLUTION ERROR" in i for i in issues_small)


def test_catches_generic_labels_continuity_and_duplicate_hashes(tmp_path: Path):
    short_mp4 = _make_mp4(tmp_path / "short_content.mp4", 1080, 1920, duration=2.0, video_source="testsrc2", audio_mode="tone")
    sha = hashlib.sha256(short_mp4.read_bytes()).hexdigest()

    for bad_title in ("Story 1", "Story Two: The Secret", "Story One: Hook", "TBD: Fix Later", "[insert title here]"):
        ok_t, t_issues = quality_check.validate_video_qa(
            mp4_path=short_mp4,
            format_type="short",
            channel_config=_channel_cfg(),
            style_id="block-story",
            title=bad_title,
            min_short_duration=1.0,
        )
        assert not ok_t, f"Generic title '{bad_title}' should have failed QA"
        assert any("GENERIC/PLACEHOLDER CONTENT" in i for i in t_issues)

    # Natural prose containing "story one" without generic label framing should pass
    ok_natural, natural_issues = quality_check.check_content_and_continuity(
        title="The Forgotten Tunnel Beneath the Harbor",
        script_lines=[{"text": "This is the story one diver told after returning.", "caps": "One *diver"}],
    )
    assert ok_natural, f"Natural prose falsely flagged: {natural_issues}"

    # Generic script line + failed continuity + duplicate hash
    ok_all, issues_all = quality_check.validate_video_qa(
        mp4_path=short_mp4,
        format_type="short",
        channel_config=_channel_cfg(),
        style_id="block-story",
        title="Valid Hook Title Here",
        script_lines=[{"text": "Story 2: Something generic happened here.", "caps": "Story 2"}],
        continuity_result={"passed": False, "issues": ["Speaker switched unexpectedly"]},
        known_hashes=[sha],
        min_short_duration=1.0,
    )
    assert not ok_all
    assert any("GENERIC/PLACEHOLDER CONTENT" in i for i in issues_all)
    assert any("CONTINUITY VIOLATION" in i for i in issues_all)
    assert any("DUPLICATE UPLOAD VIOLATION" in i for i in issues_all)


def test_preflight_secrets_check_with_synthetic_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    root = tmp_path / "repo"
    fh = tmp_path / "fh"
    (root / "tokens").mkdir(parents=True)
    fh.mkdir(parents=True)

    (root / ".env").write_text("GEMINI_API_KEY=synthetic-test-key-value-12345\n", encoding="utf-8")
    (root / "client_secrets.json").write_text(
        json.dumps({"installed": {"client_id": "cid-123", "client_secret": "csec-xyz"}}),
        encoding="utf-8",
    )
    tok_path = root / "tokens" / "token_backpage.json"
    tok_path.write_text(
        json.dumps({
            "refresh_token": "synthetic-refresh-token-abc",
            "scopes": [
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.readonly",
            ],
        }),
        encoding="utf-8",
    )

    # Optional force-ssl / yt-analytics missing -> passes by default with capability flags False
    ok, issues = quality_check.run_preflight_secrets_check("backpage", root_dir=root, faceless_home=fh)
    assert ok, f"Preflight failed unexpectedly: {issues}"
    report = quality_check.inspect_preflight_capabilities("backpage", root_dir=root, faceless_home=fh)
    assert report["capabilities"]["has_refresh_token"] is True
    assert report["capabilities"]["has_force_ssl"] is False
    assert report["capabilities"]["has_analytics"] is False
    assert "synthetic-refresh-token-abc" not in json.dumps(report)

    # Strict opt-in fails when force-ssl is missing
    ok_strict, strict_issues = quality_check.run_preflight_secrets_check(
        "backpage", root_dir=root, faceless_home=fh, require_force_ssl=True
    )
    assert not ok_strict
    assert any("youtube.force-ssl" in i for i in strict_issues)

    # Missing refresh_token fails
    tok_path.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.upload"]}), encoding="utf-8")
    ok_no_rt, rt_issues = quality_check.run_preflight_secrets_check("backpage", root_dir=root, faceless_home=fh)
    assert not ok_no_rt
    assert any("refresh_token" in i for i in rt_issues)


# ---------------------------------------------------------------------------
# 2. Job Store Crash Recovery, Dead-Letter & Worker Lock Tests
# ---------------------------------------------------------------------------

def test_job_store_crash_recovery_mid_stage(tmp_path: Path):
    db_path = tmp_path / "jobs_state.db"
    snap_path = tmp_path / "jobs_state.json"
    idem = "2026-12-17:backpage:short:midnight"

    job = job_store.create_or_resume_job(
        channel_id="backpage",
        fmt="short",
        idempotency_key=idem,
        metadata={"topic": "Midnight Bus"},
        db_path=db_path,
        snapshot_path=snap_path,
    )
    assert job["resumed"] is False
    assert job["next_stage"] == "research"

    for stage in ("research", "story_bible", "script", "continuity", "tts"):
        job = job_store.mark_stage_done(
            job["job_id"],
            stage,
            artifacts={f"{stage}_out": f"/tmp/{stage}.json"},
            db_path=db_path,
            snapshot_path=snap_path,
        )

    assert job["completed_stages"] == ["research", "story_bible", "script", "continuity", "tts"]
    assert job["next_stage"] == "words"
    assert snap_path.exists()

    # Simulate worker crash & restart with same idempotency_key
    resumed = job_store.create_or_resume_job(
        channel_id="backpage",
        fmt="short",
        idempotency_key=idem,
        db_path=db_path,
        snapshot_path=snap_path,
    )
    assert resumed["resumed"] is True
    assert resumed["job_id"] == job["job_id"]
    assert resumed["completed_stages"] == ["research", "story_bible", "script", "continuity", "tts"]
    assert resumed["next_stage"] == "words"
    assert resumed["artifacts"]["tts_out"] == "/tmp/tts.json"

    # Complete remaining stages
    for stage in ("words", "mix", "render", "thumbnail", "qa", "upload", "verify_public"):
        resumed = job_store.mark_stage_done(
            resumed["job_id"],
            stage,
            artifacts={"video_id": "vid_123"} if stage == "upload" else None,
            db_path=db_path,
            snapshot_path=snap_path,
        )
    assert resumed["status"] == "completed"
    assert resumed["next_stage"] is None

    # Idempotent call after completion must NOT create a duplicate job
    dup_attempt = job_store.create_or_resume_job(
        channel_id="backpage",
        fmt="short",
        idempotency_key=idem,
        db_path=db_path,
        snapshot_path=snap_path,
    )
    assert dup_attempt["job_id"] == resumed["job_id"]
    assert dup_attempt["already_completed"] is True
    assert len(job_store.list_jobs(channel_id="backpage", db_path=db_path, snapshot_path=snap_path)) == 1

    # Forced rerun supersedes previous job
    forced = job_store.create_or_resume_job(
        channel_id="backpage",
        fmt="short",
        idempotency_key=idem,
        force=True,
        db_path=db_path,
        snapshot_path=snap_path,
    )
    assert forced["job_id"] != resumed["job_id"]
    assert forced["resumed"] is False

    # JSON snapshot hydration if SQLite DB is lost
    db_path.unlink()
    hydrated = job_store.list_jobs(channel_id="backpage", db_path=db_path, snapshot_path=snap_path)
    assert len(hydrated) == 1
    assert hydrated[0]["job_id"] == forced["job_id"]


def test_job_store_exponential_backoff_and_dead_letter(tmp_path: Path):
    db_path = tmp_path / "jobs.db"
    job = job_store.create_or_resume_job("promptlogic", "long", series_id="S1", episode=3, db_path=db_path)

    prev_delay = 0.0
    for attempt in range(1, 5):
        failed = job_store.mark_job_failed(
            job["job_id"],
            stage="render",
            error_msg=f"Attempt {attempt} crash",
            max_retries=4,
            base_backoff_seconds=30.0,
            db_path=db_path,
        )
        assert failed["status"] == "failed"
        assert failed["retry_count"] == attempt
        assert failed["next_retry_at"] is not None
        assert failed["backoff_seconds"] > prev_delay
        prev_delay = failed["backoff_seconds"]

    # 5th failure exceeds max_retries=4 -> transitions to dead_letter
    dlq = job_store.mark_job_failed(
        job["job_id"],
        stage="render",
        error_msg="Permanent failure",
        max_retries=4,
        db_path=db_path,
    )
    assert dlq["status"] == "dead_letter"
    assert dlq["next_retry_at"] is None
    assert len(job_store.list_jobs(status="dead_letter", db_path=db_path)) == 1


def test_job_store_worker_lock_lease_and_expiry(tmp_path: Path):
    db_path = tmp_path / "locks.db"
    assert job_store.acquire_worker_lock("backpage:short", ttl_seconds=600, owner="w1", db_path=db_path) is True
    assert job_store.acquire_worker_lock("backpage:short", ttl_seconds=600, owner="w2", db_path=db_path) is False

    # Wrong owner cannot release w1's lock
    assert job_store.release_worker_lock("backpage:short", owner="w2", db_path=db_path) is False
    assert job_store.release_worker_lock("backpage:short", owner="w1", db_path=db_path) is True
    assert job_store.acquire_worker_lock("backpage:short", ttl_seconds=600, owner="w2", db_path=db_path) is True
    assert job_store.release_worker_lock("backpage:short", db_path=db_path) is True

    # Expired TTL lock can be stolen by next worker
    assert job_store.acquire_worker_lock("backpage:long", ttl_seconds=-1.0, owner="crashed", db_path=db_path) is True
    assert job_store.acquire_worker_lock("backpage:long", ttl_seconds=600, owner="recovery", db_path=db_path) is True
    assert job_store.release_worker_lock("backpage:long", owner="recovery", db_path=db_path) is True

    # Cross-process mutual exclusion across independent Python processes
    worker_code = (
        "import sys; from pathlib import Path; "
        f"sys.path.insert(0, {str(ROOT_DIR)!r}); "
        "from scripts.job_store import acquire_worker_lock; "
        f"ok = acquire_worker_lock('xproc:lock', ttl_seconds=60, owner=sys.argv[1], db_path=Path({str(db_path)!r})); "
        "print('1' if ok else '0')"
    )
    procs = [
        subprocess.Popen([sys.executable, "-c", worker_code, f"proc_{i}"], stdout=subprocess.PIPE, text=True)
        for i in range(4)
    ]
    results = [p.communicate(timeout=15)[0].strip() for p in procs]
    assert results.count("1") == 1
    assert results.count("0") == 3


# ---------------------------------------------------------------------------
# 3. Cost Tracker Pricing & Spending Cap Enforcement Tests
# ---------------------------------------------------------------------------

def test_cost_tracker_pricing_and_summary(tmp_path: Path):
    ledger = tmp_path / "cost_ledger.json"
    now_iso = "2026-12-17T12:00:00+00:00"

    e1 = cost_tracker.record_cost(
        channel_id="backpage",
        provider="gemini",
        fmt="long",
        series_id="S1",
        episode=1,
        model="gemini-2.5-pro",
        input_tokens=100_000,
        output_tokens=20_000,
        timestamp=now_iso,
        ledger_path=ledger,
    )
    # 0.1M * $1.25 + 0.02M * $10.00 = 0.125 + 0.20 = $0.325
    assert abs(e1["usd"] - 0.325) < 1e-6

    e2 = cost_tracker.record_cost(
        channel_id="backpage",
        provider="youtube_api",
        fmt="long",
        series_id="S1",
        episode=1,
        operation="videos.insert",
        timestamp=now_iso,
        ledger_path=ledger,
    )
    assert e2["quota_units"] == 1600

    e3 = cost_tracker.record_cost(
        channel_id="backpage",
        provider="edge_tts",
        fmt="long",
        tts_chars=12000,
        timestamp=now_iso,
        ledger_path=ledger,
    )
    assert e3["usd"] == 0.0
    assert e3["tts_chars"] == 12000

    summary = cost_tracker.get_cost_summary(
        now=datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc),
        ledger_path=ledger,
    )
    assert abs(summary["daily_usd"] - 0.325) < 1e-6
    assert summary["daily_quota"] == 1600
    assert summary["by_series"]["S1"]["episodes"] == [1]
    assert summary["by_provider"]["edge_tts"]["tts_chars"] == 12000


def test_cost_tracker_budget_cap_blocking(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ledger = tmp_path / "budget_ledger.json"
    monkeypatch.setenv("COST_DAILY_LIMIT_USD", "1.00")
    monkeypatch.setenv("COST_MONTHLY_LIMIT_USD", "2.00")
    monkeypatch.setenv("YT_DAILY_QUOTA_LIMIT", "10000")

    # Earlier in the same month: $1.30 spent
    cost_tracker.record_cost(
        channel_id="promptlogic",
        provider="gemini",
        fmt="long",
        usd=1.30,
        timestamp="2026-12-05T10:00:00+00:00",
        ledger_path=ledger,
    )
    # Today: $0.50 + 8500 quota units
    today = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    cost_tracker.record_cost(
        channel_id="backpage",
        provider="gemini",
        fmt="short",
        usd=0.50,
        timestamp=today.isoformat(),
        ledger_path=ledger,
    )
    for _ in range(5):
        cost_tracker.record_cost(
            channel_id="backpage",
            provider="youtube_api",
            operation="videos.insert",
            timestamp=today.isoformat(),
            ledger_path=ledger,
        )
    for _ in range(10):
        cost_tracker.record_cost(
            channel_id="backpage",
            provider="youtube_api",
            operation="thumbnails.set",
            timestamp=today.isoformat(),
            ledger_path=ledger,
        )

    # Small spend + small quota fits ($0.50+0.10<=1.00, $1.80+0.10<=2.00, 8500+50<=10000)
    ok_fit, details_fit = cost_tracker.check_budget_available(
        "backpage", estimated_usd=0.10, estimated_quota=50, now=today, ledger_path=ledger
    )
    assert ok_fit, f"Budget check blocked valid run: {details_fit}"

    # Exceeds YT daily quota cap (8500 + 1600 = 10100 > 10000)
    ok_quota, details_quota = cost_tracker.check_budget_available(
        "promptlogic", estimated_usd=0.05, estimated_quota=1600, now=today, ledger_path=ledger
    )
    assert not ok_quota
    assert any("quota cap exceeded" in r for r in details_quota["reasons"])

    # Exceeds monthly cap ($1.80 + $0.30 = $2.10 > $2.00) while daily cap ($0.80 <= $1.00) is still fine
    ok_month, details_month = cost_tracker.check_budget_available(
        "backpage", estimated_usd=0.30, estimated_quota=0, now=today, ledger_path=ledger
    )
    assert not ok_month
    assert any("Monthly USD cap exceeded" in r for r in details_month["reasons"])

    # Exceeds daily USD cap ($0.50 + $0.60 = $1.10 > $1.00)
    ok_day, details_day = cost_tracker.check_budget_available(
        "backpage", estimated_usd=0.60, estimated_quota=0, now=today, ledger_path=ledger
    )
    assert not ok_day
    assert any("Daily USD cap exceeded" in r for r in details_day["reasons"])
