"""Automated Quality Control (QA) Engine for Videos.

Validates:
1. Video file existence, stream integrity (codec, resolution, sample rate, fps, duration).
2. Shorts QA: strict 9:16 vertical resolution (1080x1920), duration bounds (25s..65s).
3. Long-form QA: minimum 1920x1080 resolution, strict 16:9 aspect ratio, runtime >= 780s.
4. Black frame detection via FFmpeg ``blackdetect`` (rejects >0.6s continuous black or blank video).
5. Audio silence & truncated narration checks via FFmpeg ``silencedetect`` + ``volumedetect``.
6. Subtitle/caption frame bounds and timestamp validation.
7. Thumbnail validation (existence, resolution >=1280x720 long / >=720x1280 short, Pillow variance).
8. Content, continuity, anti-generic placeholder, and duplicate-hash validation.
9. Preflight secrets & OAuth scope inspection without leaking credential values.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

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

GENERIC_PLACEHOLDER_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:\bstory\s*#?\s*[1-9]\d*\b|\bstory\s+(?:one|two|three|four|five|six|seven|eight|nine|ten)\s*[:\-–—]|^\s*story\s+(?:one|two|three|four|five|six|seven|eight|nine|ten)\b)",
            re.IGNORECASE,
        ),
        "generic 'Story N' label",
    ),
    (
        re.compile(r"\b(?:tbd|todo|fixme|placeholder|lorem\s+ipsum)\b", re.IGNORECASE),
        "placeholder marker (TBD/TODO/FIXME)",
    ),
    (
        re.compile(r"\[\s*insert\b[^\]]*\]?", re.IGNORECASE),
        "unfilled '[insert ...]' template marker",
    ),
    (
        re.compile(r"\{\{\s*[^}]+\s*\}\}"),
        "unsubstituted '{{...}}' template variable",
    ),
)

GENERIC_TITLE_EXACT_RE = re.compile(
    r"^\s*(?:untitled|test\s+video|sample\s+title|video\s+title|chapter\s+\d+)\s*$",
    re.IGNORECASE,
)


def _strip_js_comments(source: str) -> str:
    """Remove single-line and block JS comments before static inspection."""
    no_block = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return re.sub(r"//.*", "", no_block)


def _find_ffmpeg_bin() -> Optional[str]:
    system_bin = shutil.which("ffmpeg")
    if system_bin:
        return system_bin
    try:
        import imageio_ffmpeg

        alt = imageio_ffmpeg.get_ffmpeg_exe()
        if alt and Path(alt).exists():
            return str(alt)
    except Exception:
        pass
    return None


def _find_ffprobe_bin() -> Optional[str]:
    return shutil.which("ffprobe")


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

    ffprobe_bin = _find_ffprobe_bin() or "ffprobe"
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-show_entries", (
            "format=duration,size,bit_rate:"
            "stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,nb_frames,pix_fmt,sample_rate,channels,duration"
        ),
        "-of", "json",
        str(file_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFprobe failed on {file_path}: {res.stderr}")

    return json.loads(res.stdout)


def _parse_fps_fraction(raw: Any) -> Optional[float]:
    """Parse an ffprobe frame-rate fraction string such as '24/1' or '24000/1001'."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) and val > 0 else None
    text = str(raw).strip()
    if not text:
        return None
    if "/" in text:
        parts = text.split("/", 1)
        try:
            num = float(parts[0])
            den = float(parts[1])
            if den <= 0:
                return None
            val = num / den
            return val if math.isfinite(val) and val > 0 else None
        except (TypeError, ValueError):
            return None
    try:
        val = float(text)
        return val if math.isfinite(val) and val > 0 else None
    except (TypeError, ValueError):
        return None


def _probe_video_frame_timestamps(video_path: Path, max_window_s: float = 20.0) -> List[float]:
    """Inspect decoded video frame presentation timestamps via ffprobe."""
    ffprobe_bin = _find_ffprobe_bin()
    if not ffprobe_bin:
        return []
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-select_streams", "v:0",
        "-read_intervals", f"%+{max_window_s:.1f}",
        "-show_entries", "frame=best_effort_timestamp_time,pkt_pts_time",
        "-of", "json",
        str(video_path),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            return []
        payload = json.loads(res.stdout or "{}")
        timestamps: List[float] = []
        for frame in payload.get("frames") or []:
            if not isinstance(frame, dict):
                continue
            raw_t = frame.get("best_effort_timestamp_time")
            if raw_t is None:
                raw_t = frame.get("pkt_pts_time")
            if raw_t is None:
                continue
            try:
                t_val = float(raw_t)
                if math.isfinite(t_val):
                    timestamps.append(t_val)
            except (TypeError, ValueError):
                continue
        return timestamps
    except Exception:
        return []


def check_frame_smoothness(
    video_path: Path,
    expected_fps: Optional[float] = None,
    min_fps: float = 20.0,
    min_vfr_ratio: float = 0.85,
    metrics_out: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, List[str]]:
    """Inspect ffprobe r_frame_rate, avg_frame_rate, nb_frames, and frame timestamps for smoothness."""
    v_path = Path(video_path)
    issues: List[str] = []
    metrics: Dict[str, Any] = {
        "r_fps": None,
        "avg_fps": None,
        "vfr_ratio": None,
        "nb_frames": None,
        "nb_frame_ratio": None,
        "sampled_frames": 0,
        "max_frame_gap_s": None,
        "min_fps_threshold": float(min_fps),
        "min_vfr_ratio_threshold": float(min_vfr_ratio),
        "passed": True,
    }
    if not v_path.exists():
        issues.append(f"Video file not found for frame smoothness check: {v_path}")
        metrics["passed"] = False
        if metrics_out is not None:
            metrics_out.update(metrics)
        return False, issues

    try:
        probe = probe_media_file(v_path)
    except Exception as exc:
        issues.append(f"FRAME SMOOTHNESS VIOLATION: FFprobe failed on {v_path.name}: {exc}")
        metrics["passed"] = False
        if metrics_out is not None:
            metrics_out.update(metrics)
        return False, issues

    v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
    if not v_streams:
        issues.append("FRAME SMOOTHNESS VIOLATION: Container has no video stream.")
        metrics["passed"] = False
        if metrics_out is not None:
            metrics_out.update(metrics)
        return False, issues

    vs = v_streams[0]
    r_fps = _parse_fps_fraction(vs.get("r_frame_rate"))
    avg_fps = _parse_fps_fraction(vs.get("avg_frame_rate"))
    nb_raw = vs.get("nb_frames")
    nb_frames = int(nb_raw) if nb_raw is not None and str(nb_raw).strip().isdigit() else None
    dur_raw = vs.get("duration") or probe.get("format", {}).get("duration")
    try:
        duration = float(dur_raw) if dur_raw is not None else None
    except (TypeError, ValueError):
        duration = None

    vfr_ratio: Optional[float] = None
    if r_fps and avg_fps:
        vfr_ratio = avg_fps / r_fps

    nb_ratio: Optional[float] = None
    if nb_frames is not None and duration and duration > 0.5 and r_fps:
        nb_ratio = nb_frames / (duration * r_fps)

    timestamps = _probe_video_frame_timestamps(v_path)
    max_gap_s: Optional[float] = None
    if len(timestamps) >= 2:
        deltas = [timestamps[i] - timestamps[i - 1] for i in range(1, len(timestamps))]
        max_gap_s = max(deltas)
        min_delta = min(deltas)
        if min_delta < -0.005:
            issues.append(
                f"FRAME SMOOTHNESS VIOLATION: Non-monotonic frame timestamp delta ({min_delta:.4f}s)."
            )
        ref_fps = avg_fps or r_fps or 24.0
        stutter_limit = max(0.5, 4.0 / max(1.0, ref_fps))
        if max_gap_s > stutter_limit:
            issues.append(
                f"FRAME SMOOTHNESS VIOLATION: Dropped-frame stutter detected "
                f"(max frame gap {max_gap_s:.3f}s > {stutter_limit:.3f}s at {ref_fps:.1f}fps)."
            )

    if avg_fps is None:
        issues.append("FRAME SMOOTHNESS VIOLATION: Could not determine avg_frame_rate.")
    else:
        if avg_fps < float(min_fps):
            issues.append(
                f"FRAME SMOOTHNESS VIOLATION: Average FPS {avg_fps:.2f} < {float(min_fps):.2f} fps minimum."
            )
        if expected_fps is not None and float(expected_fps) > 0:
            exp_f = float(expected_fps)
            if avg_fps < exp_f * 0.85 or abs(avg_fps - exp_f) > max(2.0, exp_f * 0.25):
                issues.append(
                    f"FRAME SMOOTHNESS VIOLATION: Average FPS {avg_fps:.2f} deviates from expected {exp_f:.2f} fps."
                )

    if vfr_ratio is not None and vfr_ratio < float(min_vfr_ratio):
        issues.append(
            f"FRAME SMOOTHNESS VIOLATION: VFR/drop-frame ratio {vfr_ratio:.3f} "
            f"(avg_fps={avg_fps:.2f} / r_fps={r_fps:.2f}) < {float(min_vfr_ratio):.2f}."
        )

    if nb_ratio is not None and nb_ratio < float(min_vfr_ratio):
        issues.append(
            f"FRAME SMOOTHNESS VIOLATION: Frame count ratio {nb_ratio:.3f} "
            f"({nb_frames} frames over {duration:.2f}s @ {r_fps:.2f}fps) < {float(min_vfr_ratio):.2f}."
        )

    metrics.update({
        "r_fps": round(r_fps, 3) if r_fps else None,
        "avg_fps": round(avg_fps, 3) if avg_fps else None,
        "vfr_ratio": round(vfr_ratio, 4) if vfr_ratio is not None else None,
        "nb_frames": nb_frames,
        "nb_frame_ratio": round(nb_ratio, 4) if nb_ratio is not None else None,
        "sampled_frames": len(timestamps),
        "max_frame_gap_s": round(max_gap_s, 4) if max_gap_s is not None else None,
        "passed": len(issues) == 0,
    })
    if metrics_out is not None:
        metrics_out.update(metrics)

    return len(issues) == 0, issues


def check_black_frames(
    video_path: Path,
    max_continuous_black: float = 0.6,
    max_black_ratio: float = 0.40,
    duration_hint: Optional[float] = None,
) -> Tuple[bool, List[str]]:
    """Run FFmpeg blackdetect to catch black frames and blank renders."""
    issues: List[str] = []
    if not video_path.exists():
        return False, [f"Video file not found for black-frame check: {video_path}"]

    ffmpeg_bin = _find_ffmpeg_bin()
    if not ffmpeg_bin:
        return True, []

    duration = duration_hint
    if duration is None:
        try:
            probe = probe_media_file(video_path)
            dur_raw = probe.get("format", {}).get("duration")
            duration = float(dur_raw) if dur_raw else None
        except Exception:
            duration = None

    cmd = [
        ffmpeg_bin,
        "-v", "info",
        "-i", str(video_path),
        "-vf", "blackdetect=d=0.4:pix_th=0.10",
        "-an",
        "-f", "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        return False, [f"FFmpeg blackdetect failed on {video_path.name}: {res.stderr[-300:].strip()}"]

    stderr = res.stderr or ""
    segments: List[Tuple[float, float, float]] = []
    pending_start: Optional[float] = None
    for line in stderr.splitlines():
        if "blackdetect" not in line:
            continue
        m_full = re.search(
            r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)\s+black_duration:\s*([0-9.]+)",
            line,
        )
        if m_full:
            b_start = float(m_full.group(1))
            b_end = float(m_full.group(2))
            b_dur = float(m_full.group(3))
            segments.append((b_start, b_end, b_dur))
            pending_start = None
            continue
        m_start = re.search(r"black_start:\s*([0-9.]+)", line)
        if m_start:
            pending_start = float(m_start.group(1))

    if pending_start is not None and duration is not None and duration > pending_start:
        b_dur = duration - pending_start
        if b_dur >= 0.4:
            segments.append((pending_start, duration, b_dur))

    total_black = 0.0
    for b_start, b_end, b_dur in segments:
        total_black += b_dur
        if b_dur > max_continuous_black:
            issues.append(
                f"BLACK FRAME VIOLATION: Continuous black segment {b_start:.2f}s..{b_end:.2f}s "
                f"({b_dur:.2f}s > {max_continuous_black:.2f}s limit)."
            )

    if duration is not None and duration > 0 and (total_black / duration) > max_black_ratio:
        ratio_pct = (total_black / duration) * 100.0
        issues.append(
            f"BLACK FRAME VIOLATION: Predominantly blank video "
            f"({total_black:.2f}s of {duration:.2f}s = {ratio_pct:.1f}% black > {max_black_ratio*100:.0f}%)."
        )

    return len(issues) == 0, issues


def _estimate_min_script_duration(script_lines: Sequence[Any]) -> float:
    total_words = 0
    for item in script_lines:
        if isinstance(item, dict):
            txt = str(item.get("text", ""))
        else:
            txt = str(item or "")
        total_words += len([w for w in txt.split() if w.strip()])
    if total_words < 15:
        return 0.0
    # Conservative upper speech rate (4.5 words/s) with 0.75 safety margin to avoid false positives.
    return (total_words / 4.5) * 0.75


def _measure_ebur128(ffmpeg_bin: str, video_path: Path) -> Dict[str, Any]:
    """Run optional FFmpeg ebur128 filter to measure integrated LUFS, LRA, and true peak."""
    metrics: Dict[str, Any] = {}
    cmd = [
        ffmpeg_bin,
        "-v", "info",
        "-i", str(video_path),
        "-vn",
        "-af", "ebur128=peak=true",
        "-f", "null",
        "-",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            return metrics
        stderr = res.stderr or ""
        summary_idx = stderr.rfind("Summary:")
        tail = stderr[summary_idx:] if summary_idx != -1 else stderr[-1200:]
        m_i = re.search(r"I:\s*(-?\d+(?:\.\d+)?|-?inf)\s*LUFS", tail, re.IGNORECASE)
        if m_i:
            raw_i = m_i.group(1).lower()
            metrics["integrated_lufs"] = -120.0 if "inf" in raw_i else float(raw_i)
        m_lra = re.search(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", tail, re.IGNORECASE)
        if m_lra:
            metrics["lra_lu"] = float(m_lra.group(1))
        m_pk = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?|-?inf)\s*dB(?:FS|TP)", tail, re.IGNORECASE)
        if m_pk:
            raw_pk = m_pk.group(1).lower()
            metrics["true_peak_dbtp"] = -120.0 if "inf" in raw_pk else float(raw_pk)
    except Exception:
        pass
    return metrics


def _first_numeric(mapping: Mapping[str, Any], keys: Sequence[str]) -> Optional[float]:
    for key in keys:
        val = mapping.get(key)
        if val is None or isinstance(val, bool):
            continue
        try:
            fval = float(val)
            if math.isfinite(fval):
                return fval
        except (TypeError, ValueError):
            continue
    return None


def check_audio_integrity(
    video_path: Path,
    expected_audio_duration: Optional[float] = None,
    script_lines: Optional[Sequence[Any]] = None,
    min_max_volume_db: float = -50.0,
    max_continuous_silence: float = 2.5,
    max_duration_drift: float = 2.5,
    duration_hint: Optional[float] = None,
    project_dir: Optional[Path] = None,
    min_dialogue_bgm_sep_db: float = 5.0,
    max_true_peak_dbtp: float = -0.3,
    metrics_out: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, List[str]]:
    """Verify non-silent audio track, loudness/SNR telemetry, no excessive silence, and duration alignment."""
    issues: List[str] = []
    metrics: Dict[str, Any] = {
        "integrated_lufs": None,
        "true_peak_dbtp": None,
        "lra_lu": None,
        "dialogue_bgm_separation_db": None,
        "mix_telemetry_present": False,
        "passed": True,
    }
    if not video_path.exists():
        metrics["passed"] = False
        if metrics_out is not None:
            metrics_out.update(metrics)
        return False, [f"Video file not found for audio check: {video_path}"]

    duration = duration_hint
    has_audio_stream = True
    try:
        probe = probe_media_file(video_path)
        if duration is None:
            dur_raw = probe.get("format", {}).get("duration")
            duration = float(dur_raw) if dur_raw else None
        a_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
        if not a_streams:
            has_audio_stream = False
            issues.append("SILENT AUDIO VIOLATION: Container has no audio stream.")
        else:
            sr_raw = a_streams[0].get("sample_rate")
            sr = int(sr_raw) if sr_raw is not None and str(sr_raw).isdigit() else 0
            if sr <= 0:
                issues.append(f"INVALID AUDIO STREAM: Audio sample_rate must be > 0 (got {sr_raw}).")
    except Exception as exc:
        issues.append(f"Audio probe failed on {video_path.name}: {exc}")

    ffmpeg_bin = _find_ffmpeg_bin()
    if ffmpeg_bin and has_audio_stream:
        cmd = [
            ffmpeg_bin,
            "-v", "info",
            "-i", str(video_path),
            "-vn",
            "-af", "silencedetect=noise=-45dB:d=1.0,volumedetect",
            "-f", "null",
            "-",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            issues.append(f"FFmpeg audio analysis failed on {video_path.name}: {res.stderr[-300:].strip()}")
        else:
            stderr = res.stderr or ""
            max_vol: Optional[float] = None
            n_samples: Optional[int] = None
            for line in stderr.splitlines():
                m_samples = re.search(r"n_samples:\s*(\d+)", line)
                if m_samples:
                    val = int(m_samples.group(1))
                    if n_samples is None or val > n_samples:
                        n_samples = val
                m_max = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?|-?inf)\s*dB", line, re.IGNORECASE)
                if m_max:
                    raw_v = m_max.group(1).lower()
                    max_vol = -120.0 if "inf" in raw_v else float(raw_v)

            if n_samples is not None and n_samples == 0:
                issues.append("SILENT AUDIO VIOLATION: Audio stream decoded 0 samples.")
            elif max_vol is None:
                issues.append("SILENT AUDIO VIOLATION: Could not measure audio max_volume.")
            elif max_vol < min_max_volume_db:
                issues.append(
                    f"SILENT AUDIO VIOLATION: Audio track is dead-silent "
                    f"(max_volume={max_vol:.1f} dB < {min_max_volume_db:.1f} dB threshold)."
                )

            silence_segments: List[Tuple[float, float, float]] = []
            current_start: Optional[float] = None
            for line in stderr.splitlines():
                if "silencedetect" not in line:
                    continue
                m_end = re.search(
                    r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)",
                    line,
                )
                if m_end:
                    s_end = float(m_end.group(1))
                    s_dur = float(m_end.group(2))
                    s_start = current_start if current_start is not None else max(0.0, s_end - s_dur)
                    silence_segments.append((s_start, s_end, s_dur))
                    current_start = None
                    continue
                m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
                if m_start:
                    current_start = float(m_start.group(1))

            if current_start is not None and duration is not None and duration > current_start:
                silence_segments.append((current_start, duration, duration - current_start))

            total_silence = 0.0
            for s_start, s_end, s_dur in silence_segments:
                total_silence += s_dur
                if s_dur > max_continuous_silence:
                    issues.append(
                        f"AUDIO SILENCE VIOLATION: Continuous silence of {s_dur:.2f}s "
                        f"({s_start:.2f}s..{s_end:.2f}s > {max_continuous_silence:.2f}s limit)."
                    )

            if duration is not None and duration > 3.0 and (total_silence / duration) > 0.70:
                issues.append(
                    f"AUDIO SILENCE VIOLATION: Predominantly silent audio "
                    f"({total_silence:.2f}s silent out of {duration:.2f}s)."
                )

            ebur = _measure_ebur128(ffmpeg_bin, video_path)
            if ebur:
                metrics.update(ebur)
                lufs_str = f"{ebur['integrated_lufs']:.1f} LUFS" if "integrated_lufs" in ebur else "n/a"
                pk_str = f"{ebur['true_peak_dbtp']:.1f} dBTP" if "true_peak_dbtp" in ebur else "n/a"
                print(f"[QA-Audio] {video_path.name}: I={lufs_str}, TruePeak={pk_str}")

    if project_dir is not None:
        mix_tel_path = Path(project_dir) / "data" / "mix_telemetry.json"
        if mix_tel_path.exists():
            try:
                mix_tel = json.loads(mix_tel_path.read_text(encoding="utf-8"))
            except Exception as exc:
                mix_tel = None
                issues.append(f"AUDIO MIX VIOLATION: Invalid JSON in {mix_tel_path.name}: {exc}")
            if isinstance(mix_tel, dict):
                metrics["mix_telemetry_present"] = True
                sep_db = _first_numeric(
                    mix_tel,
                    (
                        "dialogue_bgm_separation_db",
                        "dialogue_to_bgm_separation_db",
                        "dialogue_bgm_sep_db",
                        "dialogue_snr_db",
                        "snr_db",
                    ),
                )
                if sep_db is None:
                    dlg_lufs = _first_numeric(mix_tel, ("dialogue_lufs", "dialogue_rms_db", "speech_lufs"))
                    bgm_lufs = _first_numeric(mix_tel, ("bgm_lufs", "bgm_rms_db", "music_lufs"))
                    if dlg_lufs is not None and bgm_lufs is not None:
                        sep_db = dlg_lufs - bgm_lufs
                if sep_db is not None:
                    metrics["dialogue_bgm_separation_db"] = round(sep_db, 2)
                    if sep_db < float(min_dialogue_bgm_sep_db):
                        issues.append(
                            f"AUDIO MIX VIOLATION: Dialogue-to-BGM separation {sep_db:.2f} dB "
                            f"< {float(min_dialogue_bgm_sep_db):.1f} dB minimum."
                        )

                tel_peak = _first_numeric(
                    mix_tel,
                    ("true_peak_dbtp", "peak_dbtp", "true_peak_db", "peak_db", "max_true_peak_dbtp"),
                )
                if tel_peak is not None:
                    metrics["true_peak_dbtp"] = round(tel_peak, 2)
                    if tel_peak > float(max_true_peak_dbtp):
                        issues.append(
                            f"AUDIO MIX VIOLATION: Audio true peak {tel_peak:.2f} dBTP "
                            f"> {float(max_true_peak_dbtp):.1f} dBTP ceiling."
                        )

                tel_lufs = _first_numeric(mix_tel, ("integrated_lufs", "lufs"))
                if tel_lufs is not None and metrics.get("integrated_lufs") is None:
                    metrics["integrated_lufs"] = round(tel_lufs, 2)

    if duration is not None:
        if expected_audio_duration is not None and float(expected_audio_duration) > 0:
            exp_dur = float(expected_audio_duration)
            drift = abs(duration - exp_dur)
            if drift > max_duration_drift:
                issues.append(
                    f"TRUNCATED NARRATION / DURATION DRIFT: Video duration {duration:.2f}s "
                    f"drifts {drift:.2f}s from expected audio duration {exp_dur:.2f}s (> {max_duration_drift:.2f}s)."
                )
        elif script_lines:
            min_plausible = _estimate_min_script_duration(script_lines)
            if min_plausible > 0 and duration < min_plausible:
                issues.append(
                    f"TRUNCATED NARRATION: Video duration {duration:.2f}s is below minimum plausible "
                    f"narration length ({min_plausible:.2f}s) for the provided script."
                )

    metrics["passed"] = len(issues) == 0
    if metrics_out is not None:
        metrics_out.update(metrics)
    return len(issues) == 0, issues


def _validate_caption_chunk_text(
    text: str,
    width: int,
    height: int,
    context_label: str,
) -> List[str]:
    clean = re.sub(r"\s+", " ", str(text or "").replace("*", "")).strip()
    if not clean:
        return []

    issues: List[str] = []
    is_wide = width > height
    base_fontsize = (84.0 * (width / 1920.0)) if is_wide else (98.0 * (width / 1080.0))
    base_fontsize = max(28.0, base_fontsize)
    usable_w = width * 0.88
    max_chunk_chars = 64 if is_wide else 38
    max_token_chars = 36 if is_wide else 24
    max_chunk_words = 10 if is_wide else 6

    tokens = clean.split()
    for tok in tokens:
        est_tok_px = len(tok) * base_fontsize * 0.60
        if len(tok) > max_token_chars or est_tok_px > usable_w:
            issues.append(
                f"CAPTION OVERFLOW ({context_label}): Token '{tok[:28]}' ({len(tok)} chars) "
                f"overflows {width}x{height} frame bounds."
            )
            break

    est_chunk_px = len(clean) * base_fontsize * 0.56
    max_wrapped_px = usable_w * 1.85
    if len(clean) > max_chunk_chars or est_chunk_px > max_wrapped_px or len(tokens) > max_chunk_words:
        issues.append(
            f"CAPTION OVERFLOW ({context_label}): Chunk '{clean[:42]}' ({len(clean)} chars, "
            f"{len(tokens)} words) exceeds {width}x{height} caption bounds."
        )
    return issues


def _validate_timestamp_pair(
    start_val: Any,
    end_val: Any,
    duration: Optional[float],
    label: str,
) -> List[str]:
    issues: List[str] = []
    if start_val is not None:
        try:
            s = float(start_val)
        except (TypeError, ValueError):
            return [f"CAPTION TIMESTAMP ERROR ({label}): Non-numeric start '{start_val}'."]
        if not math.isfinite(s):
            return [f"CAPTION TIMESTAMP ERROR ({label}): Non-finite start '{start_val}'."]
        if s < 0.0:
            issues.append(f"CAPTION TIMESTAMP ERROR ({label}): Negative start timestamp {s:.3f}s.")
        if duration is not None and s > duration + 1.5:
            issues.append(f"CAPTION TIMESTAMP ERROR ({label}): Start {s:.3f}s exceeds duration {duration:.2f}s.")
    else:
        s = None

    if end_val is not None:
        try:
            e = float(end_val)
        except (TypeError, ValueError):
            return issues + [f"CAPTION TIMESTAMP ERROR ({label}): Non-numeric end '{end_val}'."]
        if not math.isfinite(e):
            return issues + [f"CAPTION TIMESTAMP ERROR ({label}): Non-finite end '{end_val}'."]
        if e < 0.0:
            issues.append(f"CAPTION TIMESTAMP ERROR ({label}): Negative end timestamp {e:.3f}s.")
        if s is not None and e < s:
            issues.append(f"CAPTION TIMESTAMP ERROR ({label}): Inverted timestamps start={s:.3f}s > end={e:.3f}s.")
        if duration is not None and e > duration + 2.5:
            issues.append(f"CAPTION TIMESTAMP ERROR ({label}): End {e:.3f}s exceeds duration {duration:.2f}s.")

    return issues


def check_caption_bounds(
    cues_or_words: Any,
    width: int,
    height: int,
    duration: Optional[float] = None,
) -> Tuple[bool, List[str]]:
    """Validate subtitle/caption chunk bounds, dimensions, and timestamps."""
    if cues_or_words is None:
        return True, []

    if width <= 0 or height <= 0:
        return False, [f"Invalid target frame dimensions for caption bounds check: {width}x{height}"]

    data = cues_or_words
    if isinstance(cues_or_words, (str, Path)):
        p = Path(cues_or_words)
        if not p.exists():
            return False, [f"Caption/cues file does not exist: {p}"]
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return False, [f"Invalid JSON in caption/cues file {p.name}: {exc}"]

    issues: List[str] = []
    eff_duration = duration

    if isinstance(data, dict):
        if eff_duration is None and data.get("duration") is not None:
            try:
                eff_duration = float(data["duration"])
            except (TypeError, ValueError):
                issues.append(f"Invalid duration in cues/captions payload: {data.get('duration')}")

        meta_w = data.get("width")
        meta_h = data.get("height")
        if meta_w is not None and meta_h is not None:
            if int(meta_w) != int(width) or int(meta_h) != int(height):
                issues.append(
                    f"CAPTION METADATA MISMATCH: Payload dimensions {meta_w}x{meta_h} "
                    f"do not match video {width}x{height}."
                )

        if isinstance(data.get("cues"), list):
            for idx, cue in enumerate(data["cues"]):
                if not isinstance(cue, dict):
                    continue
                if "t" in cue:
                    issues.extend(_validate_timestamp_pair(cue.get("t"), None, eff_duration, f"cue[{idx}]"))
                if "s" in cue or "e" in cue or "start" in cue or "end" in cue:
                    issues.extend(
                        _validate_timestamp_pair(
                            cue.get("s", cue.get("start")),
                            cue.get("e", cue.get("end")),
                            eff_duration,
                            f"cue[{idx}]",
                        )
                    )
                if cue.get("text"):
                    issues.extend(_validate_caption_chunk_text(str(cue["text"]), width, height, f"cue[{idx}]"))

        for key in ("captions", "chunks"):
            if isinstance(data.get(key), list):
                issues.extend(check_caption_bounds(data[key], width, height, duration=eff_duration)[1])

        if isinstance(data.get("words"), list):
            issues.extend(check_caption_bounds(data["words"], width, height, duration=eff_duration)[1])

        if isinstance(data.get("lines"), list):
            for idx, ln in enumerate(data["lines"]):
                if not isinstance(ln, dict):
                    continue
                if "s" in ln or "e" in ln or "start" in ln or "end" in ln:
                    issues.extend(
                        _validate_timestamp_pair(
                            ln.get("s", ln.get("start")),
                            ln.get("e", ln.get("end")),
                            eff_duration,
                            f"line[{idx}]",
                        )
                    )
                caps_raw = ln.get("caps")
                if caps_raw:
                    for c_idx, part in enumerate(str(caps_raw).split("|")):
                        issues.extend(
                            _validate_caption_chunk_text(part, width, height, f"line[{idx}].caps[{c_idx}]")
                        )

        return len(issues) == 0, issues

    if isinstance(data, list):
        is_wide = width > height
        base_fontsize = max(28.0, (84.0 * (width / 1920.0)) if is_wide else (98.0 * (width / 1080.0)))
        usable_w = width * 0.88
        max_token_chars = 36 if is_wide else 24

        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                continue

            s_val = item.get("s", item.get("start"))
            e_val = item.get("e", item.get("end"))
            if s_val is not None or e_val is not None:
                issues.extend(_validate_timestamp_pair(s_val, e_val, eff_duration, f"item[{idx}]"))

            if "w" in item and "text" not in item:
                tok = str(item.get("w") or "").strip()
                if len(tok) > max_token_chars or (len(tok) * base_fontsize * 0.60) > usable_w:
                    issues.append(
                        f"CAPTION OVERFLOW (word[{idx}]): Token '{tok[:28]}' overflows {width}x{height} frame."
                    )
                continue

            if "text" in item:
                issues.extend(_validate_caption_chunk_text(str(item["text"]), width, height, f"chunk[{idx}]"))
            elif "caps" in item:
                for c_idx, part in enumerate(str(item["caps"]).split("|")):
                    issues.extend(_validate_caption_chunk_text(part, width, height, f"chunk[{idx}].caps[{c_idx}]"))
            elif isinstance(item.get("words"), list):
                chunk_text = " ".join(
                    str(w.get("txt", w.get("w", "")) if isinstance(w, dict) else w)
                    for w in item["words"]
                ).strip()
                issues.extend(_validate_caption_chunk_text(chunk_text, width, height, f"chunk[{idx}]"))

        return len(issues) == 0, issues

    return False, [f"Unsupported caption/cues structure: {type(data).__name__}"]


def check_thumbnail_qa(
    thumb_path: Optional[Path],
    fmt: str = "long",
    min_stddev: float = 8.0,
) -> Tuple[bool, List[str]]:
    """Validate thumbnail existence, dimensions, and non-blank visual variance."""
    if thumb_path is None:
        return False, [f"MISSING THUMBNAIL: No thumbnail provided for {fmt} video."]

    t_path = Path(thumb_path)
    if not t_path.exists():
        return False, [f"MISSING THUMBNAIL: Thumbnail file not found at {t_path}."]

    if t_path.stat().st_size < 1024:
        return False, [f"CORRUPT THUMBNAIL: File size too small ({t_path.stat().st_size} bytes)."]

    try:
        from PIL import Image, ImageStat

        with Image.open(t_path) as img:
            img.load()
            w, h = img.size
            rgb = img.convert("RGB")
            stat = ImageStat.Stat(rgb)
            max_stddev = max(stat.stddev) if stat.stddev else 0.0
    except Exception as exc:
        return False, [f"INVALID THUMBNAIL: Failed to decode image {t_path.name}: {exc}"]

    issues: List[str] = []
    fmt_norm = str(fmt or "long").lower()
    if fmt_norm == "short":
        if w < 720 or h < 1280 or h < w:
            issues.append(
                f"THUMBNAIL RESOLUTION ERROR: Short thumbnail must be >= 720x1280 portrait (got {w}x{h})."
            )
    else:
        if w < 1280 or h < 720 or w < h:
            issues.append(
                f"THUMBNAIL RESOLUTION ERROR: Long-form thumbnail must be >= 1280x720 landscape (got {w}x{h})."
            )

    if max_stddev < min_stddev:
        issues.append(
            f"BLANK THUMBNAIL VIOLATION: Image lacks visual contrast (max channel stddev={max_stddev:.2f} < {min_stddev:.1f})."
        )

    return len(issues) == 0, issues


def _compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_known_hashes(known_hashes: Any) -> Set[str]:
    hashes: Set[str] = set()
    if known_hashes is None:
        return hashes
    if isinstance(known_hashes, (str, Path)):
        p = Path(known_hashes)
        if p.exists() and p.is_file():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
                return _normalize_known_hashes(loaded)
            except Exception:
                return hashes
        hashes.add(str(known_hashes).strip().lower())
        return hashes
    if isinstance(known_hashes, dict):
        for k in ("file_hash", "sha256", "hash"):
            if known_hashes.get(k):
                hashes.add(str(known_hashes[k]).strip().lower())
        return hashes
    if isinstance(known_hashes, Iterable):
        for item in known_hashes:
            if isinstance(item, dict):
                for k in ("file_hash", "sha256", "hash"):
                    if item.get(k):
                        hashes.add(str(item[k]).strip().lower())
            elif item:
                hashes.add(str(item).strip().lower())
    return hashes


def _scan_generic_text(text: str, location: str) -> List[str]:
    issues: List[str] = []
    if not text:
        return issues
    for pattern, label in GENERIC_PLACEHOLDER_PATTERNS:
        m = pattern.search(text)
        if m:
            issues.append(
                f"GENERIC/PLACEHOLDER CONTENT ({location}): Found {label} ('{m.group(0)}')."
            )
    return issues


def check_content_and_continuity(
    title: Optional[str] = None,
    script_lines: Optional[Sequence[Any]] = None,
    series_info: Optional[Dict[str, Any]] = None,
    style_id: Optional[str] = None,
    continuity_result: Optional[Any] = None,
    mp4_path: Optional[Path] = None,
    known_hashes: Optional[Any] = None,
) -> Tuple[bool, List[str]]:
    """Validate title/script against generic placeholders, continuity, and duplicate uploads."""
    issues: List[str] = []

    if title is not None:
        title_str = str(title).strip()
        if not title_str:
            issues.append("GENERIC/PLACEHOLDER CONTENT (title): Video title is empty.")
        else:
            if GENERIC_TITLE_EXACT_RE.match(title_str):
                issues.append(f"GENERIC/PLACEHOLDER CONTENT (title): Generic title '{title_str}' rejected.")
            issues.extend(_scan_generic_text(title_str, "title"))

    if script_lines:
        for idx, line in enumerate(script_lines):
            if isinstance(line, dict):
                txt = str(line.get("text", ""))
                caps = str(line.get("caps", ""))
                issues.extend(_scan_generic_text(txt, f"script.lines[{idx}].text"))
                issues.extend(_scan_generic_text(caps, f"script.lines[{idx}].caps"))
                if line.get("tension") is not None:
                    try:
                        t_val = float(line["tension"])
                        if not (0.0 <= t_val <= 1.0):
                            issues.append(
                                f"SCRIPT SCHEMA ERROR (line {idx}): tension {t_val} outside [0.0, 1.0]."
                            )
                    except (TypeError, ValueError):
                        issues.append(
                            f"SCRIPT SCHEMA ERROR (line {idx}): non-numeric tension '{line['tension']}'."
                        )
                if line.get("cast") is not None and not isinstance(line["cast"], list):
                    issues.append(f"SCRIPT SCHEMA ERROR (line {idx}): 'cast' must be a list.")
            else:
                issues.extend(_scan_generic_text(str(line or ""), f"script.lines[{idx}]"))

    if series_info:
        ep_num = int(series_info.get("episode", 1))
        tot_ep = int(series_info.get("total_episodes", 5))
        if not (1 <= ep_num <= tot_ep):
            issues.append(f"Invalid episode number {ep_num} (must be between 1 and {tot_ep}).")
        if tot_ep != 5:
            issues.append(f"Series must contain exactly 5 episodes (got {tot_ep}).")

        expected_style = series_info.get("series_style")
        if expected_style and style_id and expected_style != style_id:
            issues.append(
                f"Style mismatch: episode rendered with '{style_id}', but series is locked to '{expected_style}'."
            )

        s_title = series_info.get("series_title")
        if s_title is not None:
            issues.extend(_scan_generic_text(str(s_title), "series_title"))

    if continuity_result is not None:
        if isinstance(continuity_result, bool):
            if not continuity_result:
                issues.append("CONTINUITY VIOLATION: Continuity check returned False.")
        elif isinstance(continuity_result, (list, tuple)):
            for item in continuity_result:
                issues.append(f"CONTINUITY VIOLATION: {item}")
        elif isinstance(continuity_result, dict):
            c_ok = continuity_result.get("passed", continuity_result.get("ok", True))
            c_issues = (
                continuity_result.get("issues")
                or continuity_result.get("errors")
                or continuity_result.get("contradictions")
                or continuity_result.get("violations")
                or []
            )
            if not c_ok or c_issues:
                if c_issues:
                    for ci in c_issues:
                        issues.append(f"CONTINUITY VIOLATION: {ci}")
                else:
                    issues.append("CONTINUITY VIOLATION: Continuity check reported failure.")
            elif continuity_result.get("score") is not None:
                try:
                    if float(continuity_result["score"]) < 0.7:
                        issues.append(
                            f"CONTINUITY VIOLATION: Continuity score {continuity_result['score']} < 0.70."
                        )
                except (TypeError, ValueError):
                    pass

    if mp4_path is not None and mp4_path.exists() and known_hashes is not None:
        norm_hashes = _normalize_known_hashes(known_hashes)
        if norm_hashes:
            file_hash = _compute_sha256(mp4_path).lower()
            if file_hash in norm_hashes:
                issues.append(
                    f"DUPLICATE UPLOAD VIOLATION: Video SHA-256 {file_hash[:12]} already exists in known_hashes."
                )

    return len(issues) == 0, issues


def _discover_project_inputs(
    mp4_path: Path,
    format_type: str,
    proj_dir: Optional[Path],
    thumb_path: Optional[Path],
    expected_audio_duration: Optional[float],
    script_lines: Optional[Sequence[Any]],
    cues_or_words: Optional[Any],
    title: Optional[str],
) -> Tuple[Optional[Path], Optional[float], Optional[Sequence[Any]], List[Any], Optional[str]]:
    resolved_proj = proj_dir
    if resolved_proj is None and mp4_path.parent.name == "renders":
        resolved_proj = mp4_path.parent.parent

    resolved_thumb = thumb_path
    if resolved_thumb is None and format_type.lower() == "long":
        candidates = [
            mp4_path.with_name(f"{mp4_path.stem}_thumb.jpg"),
            mp4_path.with_name(f"{mp4_path.stem}_thumb.png"),
        ]
        if resolved_proj is not None and (resolved_proj / "renders").is_dir():
            candidates.extend(sorted((resolved_proj / "renders").glob("*_thumb.jpg")))
            candidates.extend(sorted((resolved_proj / "renders").glob("*_thumb.png")))
        for cand in candidates:
            if cand.exists():
                resolved_thumb = cand
                break

    resolved_script_lines = script_lines
    resolved_title = title
    if resolved_proj is not None:
        script_file = resolved_proj / "script.json"
        if script_file.exists():
            try:
                s_data = json.loads(script_file.read_text(encoding="utf-8"))
                if resolved_script_lines is None and isinstance(s_data.get("lines"), list):
                    resolved_script_lines = s_data["lines"]
                if resolved_title is None and s_data.get("title"):
                    resolved_title = str(s_data["title"])
            except Exception:
                pass

    resolved_exp_dur = expected_audio_duration
    if resolved_exp_dur is None and resolved_proj is not None:
        lines_file = resolved_proj / "data" / "lines.json"
        if lines_file.exists():
            try:
                l_data = json.loads(lines_file.read_text(encoding="utf-8"))
                if l_data.get("duration") is not None:
                    resolved_exp_dur = float(l_data["duration"])
            except Exception:
                pass

    caption_sources: List[Any] = []
    if cues_or_words is not None:
        caption_sources.append(cues_or_words)
    elif resolved_proj is not None:
        for rel in ("data/cues.json", "data/words.json", "script.json"):
            cand = resolved_proj / rel
            if cand.exists():
                caption_sources.append(cand)

    return resolved_thumb, resolved_exp_dur, resolved_script_lines, caption_sources, resolved_title


def _read_optional_json(path: Path) -> Tuple[Optional[Any], Optional[str]]:
    if not path.exists():
        return None, None
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, str(exc)


def check_voice_and_sfx_qa(
    project_dir: Optional[Path],
    script_data: Optional[Mapping[str, Any]] = None,
    metrics_out: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, List[str]]:
    """Audit character voice distinctness/consistency and SFX timing/licensing."""
    issues: List[str] = []
    pdir = Path(project_dir) if project_dir is not None else None
    metrics: Dict[str, Any] = {
        "speaking_characters": [],
        "voice_by_character": {},
        "distinct_voice_count": 0,
        "tts_telemetry_present": False,
        "sfx_plan_present": False,
        "sfx_event_count": 0,
        "sfx_all_licensed": None,
        "passed": True,
    }

    if pdir is None and script_data is None:
        if metrics_out is not None:
            metrics_out.update(metrics)
        return True, []

    resolved_script: Optional[Mapping[str, Any]] = script_data
    if resolved_script is None and pdir is not None:
        s_raw, s_err = _read_optional_json(pdir / "script.json")
        if s_err:
            issues.append(f"VOICE/SFX QA ERROR: Invalid JSON in script.json: {s_err}")
        elif isinstance(s_raw, dict):
            resolved_script = s_raw

    lines_data: Optional[Any] = None
    tts_tel: Optional[Any] = None
    sfx_plan: Optional[Any] = None
    if pdir is not None:
        lines_data, l_err = _read_optional_json(pdir / "data" / "lines.json")
        if l_err:
            issues.append(f"VOICE/SFX QA ERROR: Invalid JSON in data/lines.json: {l_err}")
        tts_tel, t_err = _read_optional_json(pdir / "data" / "tts_telemetry.json")
        if t_err:
            issues.append(f"VOICE/SFX QA ERROR: Invalid JSON in data/tts_telemetry.json: {t_err}")
        sfx_plan, x_err = _read_optional_json(pdir / "data" / "sfx_plan.json")
        if x_err:
            issues.append(f"SFX QA ERROR: Invalid JSON in data/sfx_plan.json: {x_err}")

    # Collect per-character voice usage across lines.json, script.json, and tts_telemetry.json
    speaking_chars: List[str] = []
    voice_by_char: Dict[str, str] = {}
    recorded_inconsistency: Set[Tuple[str, str, str]] = set()

    def _observe_line(sp_raw: Any, vid_raw: Any) -> None:
        sp = str(sp_raw or "").strip().lower()
        vid = str(vid_raw or "").strip()
        if not sp or sp == "narrator":
            return
        if sp not in speaking_chars:
            speaking_chars.append(sp)
        if not vid:
            return
        prev = voice_by_char.get(sp)
        if prev is not None and prev != vid:
            key = (sp, prev, vid)
            if key not in recorded_inconsistency:
                recorded_inconsistency.add(key)
                issues.append(
                    f"VOICE CONSISTENCY VIOLATION: Character '{sp}' switched voice mid-episode ({prev} -> {vid})."
                )
        else:
            voice_by_char[sp] = vid

    def _scan_line_sequence(seq: Any) -> None:
        if not isinstance(seq, list):
            return
        for item in seq:
            if not isinstance(item, dict):
                continue
            sp = item.get("character_id") or item.get("speaker")
            vid = item.get("voice_id") or item.get("provider_voice_id") or item.get("voice")
            _observe_line(sp, vid)

    has_realized_voices = False
    if isinstance(lines_data, dict):
        line_seq = lines_data.get("lines") or []
        has_realized_voices = any(
            isinstance(ln, dict) and (ln.get("voice_id") or ln.get("provider_voice_id") or ln.get("voice"))
            for ln in line_seq
        )
        _scan_line_sequence(line_seq)
    elif isinstance(lines_data, list):
        has_realized_voices = any(
            isinstance(ln, dict) and (ln.get("voice_id") or ln.get("provider_voice_id") or ln.get("voice"))
            for ln in lines_data
        )
        _scan_line_sequence(lines_data)

    # Check planned script lines only when realized audio lines didn't carry per-line voice IDs
    # (so clean full-character provider fallback in data/lines.json isn't misflagged against planned script.json)
    if isinstance(resolved_script, Mapping) and not has_realized_voices:
        _scan_line_sequence(resolved_script.get("lines"))

    if isinstance(tts_tel, dict):
        metrics["tts_telemetry_present"] = True
        for map_key in ("speaker_voices", "character_voices", "voices_by_character", "voice_by_character"):
            cmap = tts_tel.get(map_key)
            if isinstance(cmap, dict):
                for char_k, v_val in cmap.items():
                    if isinstance(v_val, dict):
                        vid = v_val.get("voice_id") or v_val.get("provider_voice_id") or v_val.get("voice")
                    else:
                        vid = v_val
                    _observe_line(char_k, vid)
        for list_key in ("segments", "lines"):
            _scan_line_sequence(tts_tel.get(list_key))

    # Collision check when >=2 non-narrator characters speak and voice IDs are known
    if len(speaking_chars) >= 2 and voice_by_char:
        by_voice: Dict[str, List[str]] = {}
        for ch, vid in voice_by_char.items():
            by_voice.setdefault(vid, []).append(ch)
        for vid, chars in sorted(by_voice.items()):
            if len(chars) >= 2:
                issues.append(
                    f"VOICE COLLISION VIOLATION: Speaking characters {sorted(chars)} share voice_id '{vid}'."
                )

    metrics["speaking_characters"] = speaking_chars
    metrics["voice_by_character"] = voice_by_char
    metrics["distinct_voice_count"] = len(set(voice_by_char.values()))

    # Audit data/sfx_plan.json when present
    if isinstance(sfx_plan, dict):
        metrics["sfx_plan_present"] = True
        all_lic = sfx_plan.get("all_licensed")
        metrics["sfx_all_licensed"] = all_lic
        if all_lic is not True:
            issues.append(
                f"SFX LICENSE VIOLATION: sfx_plan.json 'all_licensed' is {all_lic!r} (must be True)."
            )

        dur_raw = sfx_plan.get("duration_s")
        if dur_raw is None and isinstance(lines_data, dict):
            dur_raw = lines_data.get("duration")
        if dur_raw is None and isinstance(tts_tel, dict):
            dur_raw = tts_tel.get("duration_s")
        try:
            dur_s = float(dur_raw) if dur_raw is not None else None
        except (TypeError, ValueError):
            dur_s = None
            issues.append(f"SFX PLAN VIOLATION: Invalid duration_s '{dur_raw}' in sfx_plan.json.")

        events = sfx_plan.get("sfx_events") or []
        if isinstance(events, list):
            metrics["sfx_event_count"] = len(events)
            for idx, ev in enumerate(events):
                if not isinstance(ev, dict):
                    continue
                at_raw = ev.get("at_s", ev.get("t"))
                try:
                    at_s = float(at_raw)
                except (TypeError, ValueError):
                    issues.append(f"SFX TIMING VIOLATION: sfx_events[{idx}] has non-numeric timestamp '{at_raw}'.")
                    continue
                if not math.isfinite(at_s) or at_s < 0.0 or (dur_s is not None and at_s > dur_s):
                    issues.append(
                        f"SFX TIMING VIOLATION: sfx_events[{idx}] ({ev.get('asset_id', 'sfx')}) "
                        f"at {at_s:.3f}s is outside [0, {dur_s if dur_s is not None else '?'}]."
                    )
                if ev.get("licensed") is False or ev.get("commercial_ok") is False:
                    issues.append(
                        f"SFX LICENSE VIOLATION: sfx_events[{idx}] ({ev.get('asset_id', 'sfx')}) is not licensed."
                    )

        for seg_key in ("ambience_segments", "music_segments"):
            segs = sfx_plan.get(seg_key) or []
            if isinstance(segs, list):
                for idx, seg in enumerate(segs):
                    if not isinstance(seg, dict):
                        continue
                    if seg.get("licensed") is False or seg.get("commercial_ok") is False:
                        issues.append(
                            f"SFX LICENSE VIOLATION: {seg_key}[{idx}] ({seg.get('asset_id', 'bed')}) is not licensed."
                        )
                    st_raw = seg.get("start_s")
                    en_raw = seg.get("end_s")
                    if st_raw is not None and en_raw is not None:
                        try:
                            st_s = float(st_raw)
                            en_s = float(en_raw)
                            if st_s < 0.0 or en_s < st_s or (dur_s is not None and en_s > dur_s + 0.05):
                                issues.append(
                                    f"SFX TIMING VIOLATION: {seg_key}[{idx}] [{st_s:.3f}, {en_s:.3f}] "
                                    f"outside [0, {dur_s if dur_s is not None else '?'}]."
                                )
                        except (TypeError, ValueError):
                            issues.append(f"SFX TIMING VIOLATION: {seg_key}[{idx}] has invalid bounds.")

    metrics["passed"] = len(issues) == 0
    if metrics_out is not None:
        metrics_out.update(metrics)
    return len(issues) == 0, issues


def validate_video_qa(
    mp4_path: Path,
    format_type: str,
    channel_config: Dict[str, Any],
    style_id: str,
    series_info: Optional[Dict[str, Any]] = None,
    min_long_duration: float = 780.0,  # 13 minutes
    proj_dir: Optional[Path] = None,
    title: Optional[str] = None,
    thumb_path: Optional[Path] = None,
    expected_audio_duration: Optional[float] = None,
    script_lines: Optional[Sequence[Any]] = None,
    cues_or_words: Optional[Any] = None,
    continuity_result: Optional[Any] = None,
    known_hashes: Optional[Any] = None,
    min_short_duration: float = 25.0,
    max_short_duration: float = 65.0,
    min_file_size: Optional[int] = None,
    run_ffmpeg_checks: bool = True,
    strict_smoothness: bool = False,
    expected_fps: Optional[float] = None,
    report_out: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, List[str]]:
    """Comprehensive video quality audit. Returns ``(passed: bool, issues: List[str])``."""
    issues: List[str] = []
    mp4_path = Path(mp4_path)
    if not mp4_path.exists():
        return False, [f"Rendered video file not found at {mp4_path}"]

    size_bytes = mp4_path.stat().st_size
    if size_bytes < 1024:
        return False, [f"Rendered file size is corrupt/empty: {size_bytes} bytes"]

    fmt = str(format_type or "short").lower()
    if min_file_size is not None:
        eff_min_size = int(min_file_size)
    elif (fmt == "short" and min_short_duration >= 25.0) or (fmt != "short" and min_long_duration >= 780.0):
        eff_min_size = 100_000
    else:
        eff_min_size = 1024

    if size_bytes < eff_min_size:
        issues.append(f"Rendered file size is suspiciously small: {size_bytes} bytes (< {eff_min_size} bytes)")

    # 1. FFprobe stream inspection
    try:
        probe = probe_media_file(mp4_path)
    except Exception as exc:
        return False, [f"FFprobe extraction failed: {exc}"]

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
    else:
        sr_raw = a_streams[0].get("sample_rate")
        sr = int(sr_raw) if sr_raw is not None and str(sr_raw).isdigit() else 0
        if sr <= 0:
            issues.append(f"Audio stream has invalid sample_rate: {sr_raw}.")

    # 2. Aspect Ratio, Resolution & Runtime Checks
    w = 0
    h = 0
    if v_streams:
        v = v_streams[0]
        w = int(v.get("width") or 0)
        h = int(v.get("height") or 0)

        if w <= 0 or h <= 0:
            issues.append(f"Invalid video dimensions: {w}x{h}.")
        elif fmt == "short":
            if w != 1080 or h != 1920:
                issues.append(f"Shorts must be strict 9:16 1080x1920 (got {w}x{h}).")
            if duration < min_short_duration:
                issues.append(f"Shorts duration too short ({duration:.1f}s < {min_short_duration:.1f}s).")
            elif duration > max_short_duration:
                issues.append(
                    f"Shorts duration exceeds YouTube Shorts limit ({duration:.1f}s > {max_short_duration:.1f}s)."
                )
            elif min_short_duration >= 25.0 and not (45.0 <= duration <= 55.0):
                print(
                    f"[QA-Notice] Short duration {duration:.1f}s is valid (25-65s) but outside 45-55s target window."
                )
        else:
            aspect = w / float(h)
            if w < 1920 or h < 1080:
                issues.append(f"Long-form video must be at least 1920x1080 (got {w}x{h}).")
            if abs(aspect - (16.0 / 9.0)) > 0.02:
                issues.append(f"Long-form video must be strict 16:9 aspect ratio (got {w}x{h}, ratio {aspect:.3f}).")
            if duration < min_long_duration:
                issues.append(
                    f"LONG-FORM RUNTIME VIOLATION: Rendered video duration ({duration:.1f}s / {duration/60:.1f} min) "
                    f"is below the strict minimum ({min_long_duration:.1f}s)!"
                )

    resolved_thumb, resolved_exp_dur, resolved_script_lines, caption_sources, resolved_title = (
        _discover_project_inputs(
            mp4_path=mp4_path,
            format_type=fmt,
            proj_dir=proj_dir,
            thumb_path=thumb_path,
            expected_audio_duration=expected_audio_duration,
            script_lines=script_lines,
            cues_or_words=cues_or_words,
            title=title,
        )
    )

    resolved_proj = Path(proj_dir) if proj_dir is not None else (
        mp4_path.parent.parent if mp4_path.parent.name == "renders" else None
    )

    # 3. Frame Smoothness, Black Frame & Audio Integrity Checks
    smooth_metrics: Dict[str, Any] = {}
    audio_metrics: Dict[str, Any] = {}
    voice_sfx_metrics: Dict[str, Any] = {}

    if run_ffmpeg_checks and v_streams:
        s_min_fps = 20.0 if strict_smoothness else 12.0
        s_min_ratio = 0.85 if strict_smoothness else 0.70
        _, smooth_issues = check_frame_smoothness(
            mp4_path,
            expected_fps=expected_fps,
            min_fps=s_min_fps,
            min_vfr_ratio=s_min_ratio,
            metrics_out=smooth_metrics,
        )
        issues.extend(smooth_issues)

        _, bf_issues = check_black_frames(mp4_path, duration_hint=duration)
        issues.extend(bf_issues)
    if run_ffmpeg_checks and a_streams:
        _, audio_issues = check_audio_integrity(
            mp4_path,
            expected_audio_duration=resolved_exp_dur,
            script_lines=resolved_script_lines,
            duration_hint=duration,
            project_dir=resolved_proj,
            metrics_out=audio_metrics,
        )
        issues.extend(audio_issues)
    elif resolved_exp_dur is not None and resolved_exp_dur > 0:
        drift = abs(duration - float(resolved_exp_dur))
        if drift > 2.5:
            issues.append(
                f"TRUNCATED NARRATION / DURATION DRIFT: Video duration {duration:.2f}s "
                f"drifts {drift:.2f}s from expected audio duration {float(resolved_exp_dur):.2f}s (> 2.50s)."
            )

    # 3b. Voice distinctness/consistency & SFX timing/licensing audit
    script_payload: Optional[Dict[str, Any]] = (
        {"lines": list(resolved_script_lines)} if resolved_script_lines is not None else None
    )
    _, voice_sfx_issues = check_voice_and_sfx_qa(
        resolved_proj,
        script_data=script_payload,
        metrics_out=voice_sfx_metrics,
    )
    issues.extend(voice_sfx_issues)

    # 4. Zero-text visuals & Caption bounds
    issues.extend(validate_zero_text_visuals(proj_dir=proj_dir, mp4_path=mp4_path))
    target_w = w if w > 0 else (1080 if fmt == "short" else 1920)
    target_h = h if h > 0 else (1920 if fmt == "short" else 1080)
    for cap_src in caption_sources:
        _, cap_issues = check_caption_bounds(cap_src, width=target_w, height=target_h, duration=duration)
        issues.extend(cap_issues)

    # 5. Thumbnail validation (mandatory for long-form, validated for short when provided)
    if fmt != "short" or thumb_path is not None:
        _, thumb_issues = check_thumbnail_qa(resolved_thumb, fmt=fmt)
        issues.extend(thumb_issues)

    # 6. Title length rule (Shorts < 50 chars) & Content/Continuity/Anti-Generic/Duplicates
    if fmt == "short" and resolved_title is not None:
        max_len = int(channel_config.get("shorts_max_title_chars", 49))
        if len(resolved_title) >= 50 or len(resolved_title) > max_len:
            issues.append(f"Shorts title exceeds <50 char rule ({len(resolved_title)} chars): '{resolved_title}'")

    _, content_issues = check_content_and_continuity(
        title=resolved_title,
        script_lines=resolved_script_lines,
        series_info=series_info,
        style_id=style_id,
        continuity_result=continuity_result,
        mp4_path=mp4_path,
        known_hashes=known_hashes,
    )
    issues.extend(content_issues)

    passed = len(issues) == 0
    qa_report = {
        "video_path": str(mp4_path),
        "format": fmt,
        "duration_s": round(duration, 3),
        "width": w,
        "height": h,
        "passed": passed,
        "issues": list(issues),
        "smoothness": smooth_metrics,
        "audio": audio_metrics,
        "voice_and_sfx": voice_sfx_metrics,
    }
    if report_out is not None:
        report_out.update(qa_report)
    if resolved_proj is not None and (resolved_proj / "data").is_dir():
        try:
            (resolved_proj / "data" / "qa_report.json").write_text(
                json.dumps(qa_report, indent=2), encoding="utf-8"
            )
        except OSError:
            pass
    print(
        f"[QA-Summary] {mp4_path.name} passed={passed} "
        f"smooth(fps={smooth_metrics.get('avg_fps')}, ratio={smooth_metrics.get('vfr_ratio')}) "
        f"audio(lufs={audio_metrics.get('integrated_lufs')}, peak={audio_metrics.get('true_peak_dbtp')}, "
        f"snr={audio_metrics.get('dialogue_bgm_separation_db')}) "
        f"voice_sfx(chars={len(voice_sfx_metrics.get('speaking_characters') or [])}, "
        f"voices={voice_sfx_metrics.get('distinct_voice_count')}, "
        f"sfx={voice_sfx_metrics.get('sfx_event_count')}, "
        f"licensed={voice_sfx_metrics.get('sfx_all_licensed')})"
    )
    return passed, issues


def _parse_scopes(token_data: Dict[str, Any]) -> List[str]:
    raw_scopes = token_data.get("scopes")
    if isinstance(raw_scopes, list):
        return [str(s).strip() for s in raw_scopes if str(s).strip()]
    raw_scope = token_data.get("scope")
    if isinstance(raw_scope, str):
        return [s.strip() for s in raw_scope.split() if s.strip()]
    return []


def inspect_preflight_capabilities(
    channel_id: str,
    root_dir: Optional[Path] = None,
    faceless_home: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate credentials JSON/keys/scopes without ever logging or returning secret values."""
    issues: List[str] = []
    warnings: List[str] = []
    root = Path(root_dir) if root_dir is not None else ROOT_DIR
    fh = (
        Path(faceless_home)
        if faceless_home is not None
        else Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
    )

    # 1. Gemini API Key (check presence/length only; never log or store key value)
    has_gemini = False
    env_file = root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("GEMINI_API_KEY="):
                val = stripped.split("=", 1)[1].strip().strip("\"'")
                if len(val) > 5 and "your_" not in val.lower() and "changeme" not in val.lower():
                    has_gemini = True
                    break
    env_val = os.environ.get("GEMINI_API_KEY", "").strip()
    if len(env_val) > 5 and "your_" not in env_val.lower() and "changeme" not in env_val.lower():
        has_gemini = True

    if not has_gemini:
        issues.append("GEMINI_API_KEY is missing from environment and .env")

    # 2. Client Secrets (validate existence + JSON structure; never print secret fields)
    cs_candidates = [root / "client_secrets.json", fh / "client_secrets.json"]
    client_secrets = next((p for p in cs_candidates if p.exists()), cs_candidates[0])
    if not client_secrets.exists() or client_secrets.stat().st_size < 20:
        issues.append("client_secrets.json is missing or empty")
    else:
        try:
            cs_data = json.loads(client_secrets.read_text(encoding="utf-8"))
            if not isinstance(cs_data, dict):
                issues.append("client_secrets.json must be a JSON object")
            else:
                oauth_block = cs_data.get("installed") or cs_data.get("web") or cs_data
                if not isinstance(oauth_block, dict) or not (
                    oauth_block.get("client_id") and oauth_block.get("client_secret")
                ):
                    issues.append("client_secrets.json is missing OAuth client_id/client_secret fields")
        except Exception as exc:
            issues.append(f"client_secrets.json contains invalid JSON: {exc}")

    # 3. Channel OAuth Token (validate JSON, refresh_token presence, and scopes safely)
    tok_candidates = [
        root / "tokens" / f"token_{channel_id}.json",
        root / "tokens" / "token_onthebackpage.json"
        if channel_id in ("backpage", "onthebackpage")
        else root / "tokens" / f"token_{channel_id}.json",
        fh / f"token_{channel_id}.json",
        fh / "tokens" / f"token_{channel_id}.json",
        fh / "tokens" / "token_onthebackpage.json"
        if channel_id in ("backpage", "onthebackpage")
        else fh / f"token_{channel_id}.json",
    ]
    token_file = next((p for p in tok_candidates if p.exists() and p.stat().st_size > 20), None)
    capabilities: Dict[str, Any] = {
        "has_gemini_key": has_gemini,
        "has_client_secrets": client_secrets.exists() and client_secrets.stat().st_size >= 20,
        "has_refresh_token": False,
        "has_upload_scope": False,
        "has_readonly_scope": False,
        "has_force_ssl": False,
        "has_analytics": False,
        "scopes": [],
    }

    if token_file is None:
        issues.append(
            f"OAuth token file for channel '{channel_id}' is missing across workspace and ~/.faceless-shorts/"
        )
    else:
        try:
            tok_data = json.loads(token_file.read_text(encoding="utf-8"))
            if not isinstance(tok_data, dict):
                issues.append(f"OAuth token file for channel '{channel_id}' must be a JSON object")
            else:
                has_refresh = bool(str(tok_data.get("refresh_token") or "").strip())
                capabilities["has_refresh_token"] = has_refresh
                if not has_refresh:
                    issues.append(
                        f"OAuth token file for channel '{channel_id}' is missing a non-empty refresh_token"
                    )

                scopes = _parse_scopes(tok_data)
                capabilities["scopes"] = scopes
                lower_scopes = [s.lower() for s in scopes]
                has_upload = any("youtube.upload" in s or s.endswith("/youtube") for s in lower_scopes)
                has_readonly = any("youtube.readonly" in s or s.endswith("/youtube") for s in lower_scopes)
                has_force_ssl = any("youtube.force-ssl" in s for s in lower_scopes)
                has_analytics = any("yt-analytics.readonly" in s for s in lower_scopes)

                capabilities["has_upload_scope"] = has_upload
                capabilities["has_readonly_scope"] = has_readonly
                capabilities["has_force_ssl"] = has_force_ssl
                capabilities["has_analytics"] = has_analytics

                if scopes and not (has_upload or has_readonly):
                    warnings.append(
                        f"OAuth token for '{channel_id}' does not list youtube.upload/youtube.readonly scope."
                    )
                if not has_force_ssl:
                    warnings.append(
                        f"Optional scope 'youtube.force-ssl' missing for '{channel_id}' (pinned comments disabled)."
                    )
                if not has_analytics:
                    warnings.append(
                        f"Optional scope 'yt-analytics.readonly' missing for '{channel_id}' (retention metrics disabled)."
                    )
        except Exception as exc:
            issues.append(f"OAuth token file for channel '{channel_id}' contains invalid JSON: {exc}")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "capabilities": capabilities,
    }


def run_preflight_secrets_check(
    channel_id: str,
    root_dir: Optional[Path] = None,
    faceless_home: Optional[Path] = None,
    require_force_ssl: bool = False,
    require_analytics: bool = False,
) -> Tuple[bool, List[str]]:
    """Validate that required secrets and credentials exist before starting production."""
    report = inspect_preflight_capabilities(
        channel_id=channel_id,
        root_dir=root_dir,
        faceless_home=faceless_home,
    )
    issues = list(report["issues"])
    caps = report["capabilities"]
    if require_force_ssl and not caps.get("has_force_ssl"):
        issues.append(f"Required OAuth scope 'youtube.force-ssl' missing for channel '{channel_id}'.")
    if require_analytics and not caps.get("has_analytics"):
        issues.append(f"Required OAuth scope 'yt-analytics.readonly' missing for channel '{channel_id}'.")

    for w in report.get("warnings", []):
        print(f"[Preflight Notice] {w}")

    return len(issues) == 0, issues
