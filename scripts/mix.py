"""Slow Cinematic Soundtrack Mixer for Videos.

Primary (viral) path, when downloaded SFX assets are present: ONE ffmpeg mix of
narration + looped Numbers-TEMPOREX BGM at 22% + Vine-Boom (bam) at 85% on every
major scene cut + Huss-Huss-Huss at 100% on the final twist. Run
scripts/fetch_sfx.sh once to populate assets/sfx/ (see SFX resolution below).

Fallback (exact synthesized path below), when any asset is missing:
1. Spoken narration (normalized to -19 dBFS).
2. Soft procedural sound effects matched to visual cues (whoosh, alarm, thud, sparkle, pop, tock).
3. Slow, warm, atmospheric cinematic background music bed (~62 BPM) ducked smoothly under the voice.

All synthesized locally with numpy and scipy (zero external audio files or downloads needed).

Invocation contract (unchanged): ``tools/mix.py .`` run inside a project dir
holding data/cues.json, optional script.json and data/narration.wav; writes
data/mix.wav.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

try:
    from scripts import asset_cache as _asset_cache  # type: ignore[no-redef]
except ImportError:
    try:
        import asset_cache as _asset_cache  # type: ignore[no-redef]
    except ImportError:
        _mix_script_dir = str(Path(__file__).resolve().parent)
        if _mix_script_dir not in sys.path:
            sys.path.insert(0, _mix_script_dir)
        try:
            import asset_cache as _asset_cache  # type: ignore[no-redef]
        except ImportError:
            _asset_cache = None  # type: ignore[assignment]

try:
    from scripts import sfx_library as _sfx_library  # type: ignore[no-redef]
except Exception:
    try:
        import sfx_library as _sfx_library  # type: ignore[no-redef]
    except Exception:
        _sfx_library = None  # type: ignore[assignment]

try:
    import numpy as np
    from scipy import signal
    from scipy.io import wavfile
except ImportError:  # viral helpers stay importable/testable without numpy+scipy
    np = None  # type: ignore[assignment]
    signal = None  # type: ignore[assignment]
    wavfile = None  # type: ignore[assignment]

P = Path(sys.argv[1] if len(sys.argv) > 1 else '.')
SR = 48000
rng = None  # set in main() before the synthesized path runs
DUR = 50.0  # set from cues.json in main(); music_slow() defaults to this
N = 0  # set in main()
cj: dict = {}
script: dict = {}

# ---------- Viral SFX path (pure helpers: stdlib only, no I/O beyond stat) ----------
BGM_VOLUME = 0.22
BAM_VOLUME = 0.85
HUSS_VOLUME = 1.0

BGM_FILE = 'bgm.mp3'
BAM_FILE = 'bam.mp3'
HUSS_FILE = 'huss.mp3'
SFX_FILES = (BGM_FILE, BAM_FILE, HUSS_FILE)
FETCH_SFX_CMD = 'bash scripts/fetch_sfx.sh'

MAX_BAMS_SHORT = 3
MAX_BAMS_LONG = 8
MIN_BAM_SPACING_SHORT = 2.0
MIN_BAM_SPACING_LONG = 12.0
MAX_HUSS_SHORT = 2
MAX_HUSS_LONG = 4
MIN_HUSS_SPACING_SHORT = 8.0
MIN_HUSS_SPACING_LONG = 25.0
LONG_FORM_THRESHOLD_S = 120.0

_EMOTION_DEFAULT_TENSION: dict[str, float] = {
    'hook': 0.55,
    'curious': 0.45,
    'happy': 0.30,
    'warm': 0.25,
    'sad': 0.40,
    'smug': 0.45,
    'determined': 0.60,
    'tense': 0.72,
    'scared': 0.88,
    'panic': 0.88,
    'twist': 0.92,
    'triumph': 0.75,
    'neutral': 0.25,
    'eerie_deadpan': 0.65,
    'sarcastic_smug': 0.45,
    'win_hyped': 0.75,
    'casual': 0.25,
}

_OUTRO_PROMO_RE = re.compile(
    r'\b(?:'
    r'subscribe(?:\s+for|\s+now|\s+so|\s+to)?|'
    r'like\s*(?:&|and)\s*(?:subscribe|comment|follow)|'
    r'comment\s+(?:below|your|which|how|what|honestly)|'
    r'follow\s+(?:for|me|us|along)|'
    r'hit\s+(?:the\s+)?bell|'
    r'smash\s+(?:the\s+)?like|'
    r'(?:for\s+more|daily)\s+(?:3d\s+)?(?:surreal\s+)?stories|'
    r'watch\s+(?:today\'?s|the\s+full|next)|'
    r'next\s+episode\'?s?|'
    r'part\s+(?:two|2)\b|'
    r'link\s+in\s+(?:bio|description)'
    r')\b',
    re.IGNORECASE,
)

PathLike = Union[str, Path]


def _fmt_volume(volume: float) -> str:
    return '1.0' if float(volume) == 1.0 else f'{float(volume):g}'


def _num(value: object) -> Optional[float]:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _cue_time(entry: object) -> Optional[float]:
    """Time of a cut/cue entry: a number, or a dict's t/at/start/time/s field."""
    if isinstance(entry, (int, float)):
        return _num(entry)
    if isinstance(entry, Mapping):
        for key in ('t', 'at', 'start', 'time', 's'):
            if key in entry:
                return _num(entry[key])
    return None


def sfx_search_dirs(
    project_dir: Optional[PathLike] = None,
    repo_dir: Optional[PathLike] = None,
    env: Optional[Mapping[str, str]] = None,
) -> list[Path]:
    """SFX dirs in documented resolution order (first hit per file wins):

    1. $SFX_DIR (directory holding the mp3s directly)
    2. <repo>/assets/sfx/   (repo = parent of this file's scripts/ or tools/ dir)
    3. <project>/assets/sfx/
    4. ./assets/sfx/        (relative to the current working directory)
    """
    environ = os.environ if env is None else env
    project = Path(project_dir) if project_dir is not None else Path('.')
    repo = Path(repo_dir) if repo_dir is not None else Path(__file__).resolve().parent.parent
    candidates: list[Path] = []
    if environ.get('SFX_DIR'):
        candidates.append(Path(environ['SFX_DIR']).expanduser())
    candidates += [repo / 'assets' / 'sfx', project / 'assets' / 'sfx', Path('assets') / 'sfx']
    seen: set[str] = set()
    dirs: list[Path] = []
    for candidate in candidates:
        key = os.path.normpath(str(candidate))
        if key not in seen:
            seen.add(key)
            dirs.append(candidate)
    return dirs


def find_sfx_assets(
    project_dir: Optional[PathLike] = None,
    repo_dir: Optional[PathLike] = None,
    env: Optional[Mapping[str, str]] = None,
) -> tuple[dict[str, Path], list[str]]:
    """Resolve each SFX file independently via sfx_search_dirs() order.

    Only existing, non-empty files count. Returns (present, missing) where
    present maps filename -> path and missing lists filenames not found.
    """
    dirs = sfx_search_dirs(project_dir=project_dir, repo_dir=repo_dir, env=env)
    present: dict[str, Path] = {}
    missing: list[str] = []
    for filename in SFX_FILES:
        found: Optional[Path] = None
        for directory in dirs:
            candidate = directory / filename
            try:
                if candidate.is_file() and candidate.stat().st_size > 0:
                    found = candidate
                    break
            except OSError:
                continue
        if found is None:
            missing.append(filename)
        else:
            present[filename] = found
    return present, missing


def _explicit_times(data: object, *keys: str) -> list[float]:
    if not isinstance(data, Mapping):
        return []
    for key in keys:
        raw = data.get(key)
        if isinstance(raw, (list, tuple)):
            times = [t for t in (_cue_time(item) for item in raw) if t is not None]
            if times:
                return times
        elif raw is not None:
            single = _cue_time(raw)
            if single is not None:
                return [single]
    return []


def is_outro_promo_line(text: object, emotion: object = '', index: int = 0, total: int = 1) -> bool:
    """Return True when a line is an outro CTA/promo (never eligible for climax huss)."""
    txt = str(text or '').strip()
    if not txt:
        return False
    if _OUTRO_PROMO_RE.search(txt):
        return True
    # Also guard an explicit CTA tail if it explicitly asks viewers to engage in the final beat
    if total >= 3 and index >= total - 1 and re.search(r'\b(like|comment|subscribe|follow)\b', txt, re.IGNORECASE):
        if str(emotion or '').strip().lower() not in ('twist', 'scared', 'tense'):
            return True
    return False


def _is_long_format(
    duration: Optional[float],
    cues_data: object = None,
    script_data: object = None,
) -> bool:
    if duration is not None and duration >= LONG_FORM_THRESHOLD_S:
        return True
    for obj in (script_data, cues_data):
        if not isinstance(obj, Mapping):
            continue
        fmt = str(obj.get('format') or obj.get('aspect') or '').strip().lower()
        if fmt in ('long', 'long-form', 'longform', '16:9', 'widescreen', 'horizontal'):
            return True
    return False


def _resolve_duration(
    duration: Optional[float],
    cues_data: object = None,
    lines_data: object = None,
    timeline: Sequence[Mapping[str, Any]] = (),
    cues: Sequence[Mapping[str, Any]] = (),
) -> float:
    parsed = _num(duration)
    if parsed is not None and parsed > 0:
        return float(parsed)
    for src in (cues_data, lines_data):
        if isinstance(src, Mapping):
            d = _num(src.get('duration'))
            if d is not None and d > 0:
                return float(d)
    max_t = 0.0
    if timeline:
        max_t = max(max_t, max(float(item.get('end', 0.0)) for item in timeline))
    if cues:
        cue_ts = [t for t in (_cue_time(c) for c in cues) if t is not None]
        if cue_ts:
            max_t = max(max_t, max(cue_ts) + 0.5)
    if max_t > 0:
        return max_t + 0.9
    return 50.0


def _build_story_timeline(
    cues_data: object = None,
    lines_data: object = None,
    script_data: object = None,
    duration: Optional[float] = None,
) -> list[dict[str, Any]]:
    """Merge script.json (emotion/tension/sfx/speaker) with data/lines.json timings."""
    raw_timings: list[Mapping[str, Any]] = []
    if isinstance(lines_data, Mapping) and isinstance(lines_data.get('lines'), (list, tuple)):
        raw_timings = [ln for ln in lines_data['lines'] if isinstance(ln, Mapping)]
    elif isinstance(lines_data, (list, tuple)):
        raw_timings = [ln for ln in lines_data if isinstance(ln, Mapping)]

    raw_script_lines: list[Mapping[str, Any]] = []
    if isinstance(script_data, Mapping) and isinstance(script_data.get('lines'), (list, tuple)):
        raw_script_lines = [ln for ln in script_data['lines'] if isinstance(ln, Mapping)]

    n = max(len(raw_timings), len(raw_script_lines))
    if n == 0:
        return []

    est_dur = _num(duration)
    if est_dur is None or est_dur <= 0:
        for src in (cues_data, lines_data):
            if isinstance(src, Mapping):
                d = _num(src.get('duration'))
                if d is not None and d > 0:
                    est_dur = float(d)
                    break
    if est_dur is None or est_dur <= 0:
        est_dur = max(10.0, n * 2.5)

    timeline: list[dict[str, Any]] = []
    cursor = 0.4
    usable = max(1.0, float(est_dur) - 1.3)
    slot = usable / max(1, n)

    for idx in range(n):
        t_entry = raw_timings[idx] if idx < len(raw_timings) else {}
        s_entry = raw_script_lines[idx] if idx < len(raw_script_lines) else {}

        st = _cue_time(t_entry)
        en = _num(t_entry.get('end')) if isinstance(t_entry, Mapping) else None
        if st is None:
            st = round(cursor, 3)
        if en is None or en <= st:
            en = round(st + slot * 0.9, 3)
        cursor = max(cursor, float(en) + 0.1)

        text = str(s_entry.get('text') or t_entry.get('text') or '')
        raw_emo = s_entry.get('emotion') or t_entry.get('emotion') or t_entry.get('expr') or 'neutral'
        emotion = str(raw_emo).strip().lower() or 'neutral'

        raw_tension = _num(s_entry.get('tension'))
        if raw_tension is None:
            raw_tension = _num(t_entry.get('tension'))
        if raw_tension is None:
            tension = _EMOTION_DEFAULT_TENSION.get(emotion, 0.30)
        else:
            tension = max(0.0, min(1.0, float(raw_tension)))

        raw_sfx = s_entry.get('sfx')
        sfx = str(raw_sfx).strip().lower() if isinstance(raw_sfx, str) and raw_sfx.strip() else None
        speaker = str(s_entry.get('speaker') or t_entry.get('speaker') or 'narrator').strip() or 'narrator'

        timeline.append({
            'i': idx,
            'start': round(float(st), 3),
            'end': round(float(en), 3),
            'text': text,
            'emotion': emotion,
            'tension': round(float(tension), 4),
            'sfx': sfx,
            'speaker': speaker,
            'is_promo': is_outro_promo_line(text, emotion=emotion, index=idx, total=n),
        })
    return timeline


def _line_for_time(t: float, timeline: Sequence[Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    best: Optional[Mapping[str, Any]] = None
    best_dist = float('inf')
    for ln in timeline:
        st = float(ln['start'])
        en = float(ln['end'])
        if st - 0.15 <= t <= en + 0.25:
            return ln
        dist = min(abs(t - st), abs(t - en))
        if dist < best_dist:
            best_dist = dist
            best = ln
    return best if best_dist <= 1.2 else None


def _is_in_promo_window(t: float, timeline: Sequence[Mapping[str, Any]]) -> bool:
    for ln in timeline:
        if not ln.get('is_promo'):
            continue
        if float(ln['start']) - 0.2 <= t <= float(ln['end']) + 1.5:
            return True
    return False


def _budget_bam_candidates(
    candidates: Sequence[Mapping[str, Any]],
    *,
    cap: int,
    min_spacing: float,
) -> list[float]:
    """Select highest-priority bam hits respecting strict cap & minimum temporal spacing."""
    if cap <= 0 or not candidates:
        return []
    ranked = sorted(candidates, key=lambda c: (-float(c['score']), float(c['t'])))
    selected: list[float] = []
    for cand in ranked:
        t = float(cand['t'])
        if all(abs(t - kept) >= min_spacing - 1e-6 for kept in selected):
            selected.append(t)
            if len(selected) >= cap:
                break
    return sorted(selected)


def _build_tension_segments(
    timeline: Sequence[Mapping[str, Any]],
    duration: float,
    max_segments: int = 12,
) -> list[tuple[float, float, float]]:
    """Quantize tension curve into compact (t0, t1, bgm_mult) spans for FFmpeg volume envelope."""
    if not timeline or duration <= 0:
        return []
    spans: list[tuple[float, float, float]] = []
    for ln in timeline:
        st = max(0.0, float(ln['start']))
        en = min(duration, max(st + 0.05, float(ln['end'])))
        tens = float(ln.get('tension', 0.3))
        emo = str(ln.get('emotion', 'neutral')).lower()
        if emo in ('sad', 'warm'):
            mult = 0.88 + 0.10 * tens
        elif emo in ('twist', 'triumph', 'scared'):
            mult = 1.04 + 0.18 * tens
        else:
            mult = 0.92 + 0.22 * tens
        mult = round(max(0.85, min(1.25, mult)), 2)
        if spans and abs(spans[-1][2] - mult) <= 0.04:
            prev_st, _, prev_m = spans[-1]
            spans[-1] = (prev_st, en, round((prev_m + mult) / 2.0, 2))
        else:
            spans.append((st, en, mult))

    while len(spans) > max_segments:
        # Merge adjacent pair with smallest multiplier delta
        best_idx = min(range(len(spans) - 1), key=lambda i: abs(spans[i][2] - spans[i + 1][2]))
        a_st, _, a_m = spans[best_idx]
        _, b_en, b_m = spans[best_idx + 1]
        spans[best_idx:best_idx + 2] = [(a_st, b_en, round((a_m + b_m) / 2.0, 2))]

    return [(round(s, 3), round(e, 3), m) for s, e, m in spans if e > s and abs(m - 1.0) >= 0.03]


def choreograph_viral_audio(
    cues_data: object,
    lines_data: object = None,
    script_data: object = None,
    *,
    duration: Optional[float] = None,
    max_bams_short: int = MAX_BAMS_SHORT,
    max_bams_long: int = MAX_BAMS_LONG,
    min_bam_spacing_short: float = MIN_BAM_SPACING_SHORT,
    min_bam_spacing_long: float = MIN_BAM_SPACING_LONG,
    max_huss_short: int = MAX_HUSS_SHORT,
    max_huss_long: int = MAX_HUSS_LONG,
) -> dict[str, Any]:
    """Choreograph budgeted bam hits, accurate non-promo huss twists, subtle SFX hints, and tension bed.

    Reads line emotions, tension curve (0.0..1.0), and sfx hints across
    script.json + data/lines.json + data/cues.json.
    """
    cues: list[Mapping[str, Any]] = []
    if isinstance(cues_data, Mapping):
        raw_cues = cues_data.get('cues', [])
        if isinstance(raw_cues, (list, tuple)):
            cues = [c for c in raw_cues if isinstance(c, Mapping)]
    elif isinstance(cues_data, (list, tuple)):
        cues = [c for c in cues_data if isinstance(c, Mapping)]

    timeline = _build_story_timeline(cues_data, lines_data, script_data, duration=duration)
    dur = _resolve_duration(duration, cues_data, lines_data, timeline, cues=cues)
    is_long = _is_long_format(dur, cues_data=cues_data, script_data=script_data)

    # 1. Gather all candidate bam timestamps with priority scoring
    bam_map: dict[float, dict[str, Any]] = {}

    def _add_bam(t_val: float, base_score: float, reason: str) -> None:
        t_rnd = round(float(t_val), 3)
        if t_rnd < 0.0 or t_rnd >= dur - 0.1:
            return
        if timeline and _is_in_promo_window(t_rnd, timeline):
            return
        ln = _line_for_time(t_rnd, timeline) if timeline else None
        score = float(base_score)
        if ln is not None:
            idx = int(ln['i'])
            tens = float(ln.get('tension', 0.3))
            prev_tens = float(timeline[idx - 1].get('tension', tens)) if idx > 0 else 0.25
            jump = max(0.0, tens - prev_tens)
            emo = str(ln.get('emotion', 'neutral')).lower()
            score += jump * 6.0 + tens * 2.5
            if emo == 'twist':
                score += 4.0
            elif emo in ('scared', 'triumph', 'hook'):
                score += 2.0
            # Local act climax bonus if tension peaks here vs immediate neighbors
            nxt_tens = float(timeline[idx + 1].get('tension', 0.0)) if idx + 1 < len(timeline) else 0.0
            if tens >= 0.65 and tens >= prev_tens and tens >= nxt_tens:
                score += 2.5
        if t_rnd <= 1.2:
            score += 1.2
        existing = bam_map.get(t_rnd)
        if existing is None or score > existing['score']:
            bam_map[t_rnd] = {'t': t_rnd, 'score': score, 'reason': reason}

    for t in _explicit_times(cues_data, 'major_cuts', 'majorCuts', 'cuts'):
        _add_bam(t, 5.0, 'explicit_major_cut')

    for cue in cues:
        t = _cue_time(cue)
        if t is None:
            continue
        cue_type = str(cue.get('type', '')).lower()
        gain_bonus = (_num(cue.get('gain')) or 0.9) * 0.5
        if cue.get('major') or cue.get('is_major') or cue.get('major_cut') or cue.get('scene_cut'):
            _add_bam(t, 3.5 + gain_bonus, 'flagged_cue')
        elif 'cut' in cue_type:
            _add_bam(t, 3.0 + gain_bonus, 'cut_cue')
        elif cue_type in ('boom', 'vineboom', 'bam'):
            _add_bam(t, 2.5 + gain_bonus, 'boom_cue')

    for ln in timeline:
        if ln.get('is_promo'):
            continue
        if ln.get('sfx') == 'bam':
            _add_bam(float(ln['start']), 10.0, 'script_sfx_bam')
        elif ln.get('emotion') == 'twist' and not bam_map:
            _add_bam(float(ln['start']), 4.0, 'twist_line')

    # Fallback when neither cues nor explicit bam tags supplied cuts, but timeline has story beats
    if not bam_map and len(timeline) >= 3:
        for idx, ln in enumerate(timeline):
            if idx == 0 or ln.get('is_promo'):
                continue
            prev_t = float(timeline[idx - 1].get('tension', 0.25))
            if float(ln.get('tension', 0.25)) - prev_t >= 0.30:
                _add_bam(float(ln['start']), 3.0, 'tension_jump')
        if not bam_map:
            for ln in timeline[1:]:
                if not ln.get('is_promo'):
                    _add_bam(float(ln['start']), 1.0, 'line_boundary')

    cap = int(max_bams_long if is_long else max_bams_short)
    min_sp = float(min_bam_spacing_long if is_long else min_bam_spacing_short)
    bam_times = _budget_bam_candidates(list(bam_map.values()), cap=cap, min_spacing=min_sp)

    # 2. Accurate multi-twist huss placement (NEVER on outro promo lines!)
    huss_candidates: list[dict[str, Any]] = []

    def _add_huss_cand(t_val: float, tier_score: float, source: str) -> None:
        t_rnd = round(float(t_val), 3)
        if t_rnd < 0.0 or t_rnd >= dur - 0.05:
            return
        if timeline and _is_in_promo_window(t_rnd, timeline):
            return
        ln = _line_for_time(t_rnd, timeline) if timeline else None
        tens = float(ln.get('tension', 0.6)) if ln is not None else 0.5
        huss_candidates.append({'t': t_rnd, 'score': tier_score + tens, 'source': source})

    for ln in timeline:
        if ln.get('is_promo'):
            continue
        if ln.get('sfx') == 'huss':
            _add_huss_cand(float(ln['start']), 100.0, 'script_sfx_huss')
        elif ln.get('emotion') == 'twist':
            _add_huss_cand(float(ln['start']), 80.0, 'script_emotion_twist')

    for cue in cues:
        t = _cue_time(cue)
        if t is None:
            continue
        cue_type = str(cue.get('type', '')).lower()
        if cue.get('twist') or cue.get('is_twist') or cue_type in ('twist', 'huss'):
            _add_huss_cand(t, 60.0, 'cue_twist')

    for t in _explicit_times(cues_data, 'twist_at', 'twist_time', 'twist'):
        _add_huss_cand(t, 60.0, 'explicit_twist')

    if isinstance(lines_data, Mapping) and isinstance(lines_data.get('lines'), (list, tuple)):
        for ln in lines_data['lines']:
            if not isinstance(ln, Mapping):
                continue
            lt = _cue_time(ln)
            if lt is not None and lt > 2.0 and str(ln.get('expr', '')).lower() == 'twist':
                _add_huss_cand(lt, 40.0, 'lines_expr_twist')

    huss_cap = int(max_huss_long if is_long else max_huss_short)
    huss_spacing = float(MIN_HUSS_SPACING_LONG if is_long else MIN_HUSS_SPACING_SHORT)
    huss_times = _budget_bam_candidates(huss_candidates, cap=huss_cap, min_spacing=huss_spacing)

    # Fallback when no explicit twist/huss was authored anywhere: pick peak non-promo climax
    if not huss_times:
        non_promo = [ln for ln in timeline if not ln.get('is_promo')]
        if non_promo:
            # Prefer a genuine climax line in the back half of the story (never promo)
            back_half = [ln for ln in non_promo if float(ln['start']) >= dur * 0.4] or non_promo
            peak_ln = max(back_half, key=lambda ln: (float(ln.get('tension', 0.0)), float(ln['start'])))
            if float(peak_ln['start']) > 0.0 and float(peak_ln['start']) < dur:
                huss_times = [round(float(peak_ln['start']), 3)]
        elif bam_times and not timeline:
            huss_times = [bam_times[-1]]

    twist: Optional[float] = huss_times[-1] if huss_times else None

    # 3. Merge subtle SFX cues from cues.json + script.json "sfx" hints
    subtle_cues: list[dict[str, Any]] = []
    for c in cues:
        ctype = str(c.get('type', '')).lower()
        if ctype in SUBTLE_VIRAL_SFX_LEVELS:
            subtle_cues.append(dict(c))

    for ln in timeline:
        sfx_name = ln.get('sfx')
        if not sfx_name or sfx_name in ('bam', 'huss'):
            continue
        if sfx_name not in SUBTLE_VIRAL_SFX_LEVELS:
            continue
        lt = float(ln['start'])
        if lt < 0 or lt >= dur:
            continue
        already = any(
            str(c.get('type', '')).lower() == sfx_name
            and (_cue_time(c) is not None and abs(float(_cue_time(c)) - lt) < 0.45)  # type: ignore[arg-type]
            for c in subtle_cues
        )
        if not already:
            subtle_cues.append({'t': lt, 'type': sfx_name, 'gain': 0.9, 'source': 'script'})

    subtle_cues.sort(key=lambda c: float(_cue_time(c) or 0.0))

    tension_curve = [
        {
            't': float(ln['start']),
            'end': float(ln['end']),
            'tension': float(ln['tension']),
            'emotion': ln['emotion'],
            'speaker': ln['speaker'],
        }
        for ln in timeline
    ]
    tension_segments = _build_tension_segments(timeline, dur)
    outro_promo_indices = [int(ln['i']) for ln in timeline if ln.get('is_promo')]

    tensions = [float(ln['tension']) for ln in timeline]
    return {
        'bam_times': bam_times,
        'huss_times': huss_times,
        'twist': twist,
        'subtle_cues': subtle_cues,
        'tension_curve': tension_curve,
        'tension_segments': tension_segments,
        'is_long': is_long,
        'duration': round(dur, 3),
        'outro_promo_indices': outro_promo_indices,
        'stats': {
            'raw_bam_candidates': len(bam_map),
            'selected_bams': len(bam_times),
            'huss_count': len(huss_times),
            'subtle_sfx_count': len(subtle_cues),
            'avg_tension': round(sum(tensions) / len(tensions), 3) if tensions else 0.0,
            'peak_tension': round(max(tensions), 3) if tensions else 0.0,
        },
    }


def extract_major_cuts(
    cues_data: object,
    lines_data: object = None,
    script_data: object = None,
) -> tuple[list[float], Optional[float]]:
    """Return (major_cut_times, twist_time) for the viral mix.

    Preserves legacy behavior for small cue lists while enforcing strict bam
    budgeting when candidates exceed the format cap (stopping 70-boom spam)
    and preventing huss placement on outro promo lines.
    """
    cues: list = []
    if isinstance(cues_data, Mapping):
        raw_cues = cues_data.get('cues', [])
        cues = list(raw_cues) if isinstance(raw_cues, (list, tuple)) else []
    elif isinstance(cues_data, (list, tuple)):
        cues = list(cues_data)

    cuts = _explicit_times(cues_data, 'major_cuts', 'majorCuts', 'cuts')
    boom_times: list[float] = []
    twist_times: list[float] = []
    for cue in cues:
        if not isinstance(cue, Mapping):
            continue
        t = _cue_time(cue)
        if t is None:
            continue
        cue_type = str(cue.get('type', '')).lower()
        if cue.get('major') or cue.get('is_major') or cue.get('major_cut') or cue.get('scene_cut'):
            cuts.append(t)
        elif 'cut' in cue_type:
            cuts.append(t)
        if cue_type in ('boom', 'vineboom', 'bam'):
            boom_times.append(t)
        if cue.get('twist') or cue.get('is_twist') or cue_type in ('twist', 'huss'):
            twist_times.append(t)

    cuts.extend(boom_times)
    if not cuts and lines_data is not None:
        lines = lines_data.get('lines', []) if isinstance(lines_data, Mapping) else lines_data
        if isinstance(lines, (list, tuple)):
            cuts = [t for t in (_cue_time(line) for line in lines) if t is not None and t > 0]

    major_cuts = sorted({t for t in cuts if t >= 0})
    explicit_twist = _explicit_times(cues_data, 'twist_at', 'twist_time', 'twist')
    dur_hint = cues_data.get('duration') if isinstance(cues_data, Mapping) else None
    is_long = _is_long_format(_num(dur_hint), cues_data=cues_data, script_data=script_data)
    cap = MAX_BAMS_LONG if is_long else MAX_BAMS_SHORT

    if script_data is not None or len(major_cuts) > cap or is_long:
        choreo = choreograph_viral_audio(cues_data, lines_data=lines_data, script_data=script_data)
        return choreo['bam_times'], choreo['twist']

    line_times: list[float] = []
    line_twists: list[float] = []
    if lines_data is not None:
        raw_lines = lines_data.get('lines', []) if isinstance(lines_data, Mapping) else lines_data
        if isinstance(raw_lines, (list, tuple)):
            raw_list = [ln for ln in raw_lines if isinstance(ln, Mapping)]
            for idx, ln in enumerate(raw_list):
                lt = _cue_time(ln)
                if lt is not None and lt > 2.0:
                    if is_outro_promo_line(ln.get('text', ''), emotion=ln.get('expr', ''), index=idx, total=len(raw_list)):
                        continue
                    line_times.append(lt)
                    if str(ln.get('expr', '')).lower() in ('twist', 'panic'):
                        line_twists.append(lt)

    if line_times and not [t for t in major_cuts if t > 0.5] and len(line_times) >= 4:
        turn_indices = sorted({len(line_times) // 3, (2 * len(line_times)) // 3})
        for ti in turn_indices:
            major_cuts.append(line_times[ti])
        major_cuts = sorted(set(major_cuts))

    if twist_times:
        twist: Optional[float] = twist_times[-1]
    elif explicit_twist:
        twist = explicit_twist[-1]
    elif line_twists:
        twist = line_twists[-1]
    elif len(line_times) >= 3:
        twist = line_times[-2]
    elif major_cuts:
        twist = major_cuts[-1]
    else:
        twist = None
    return major_cuts, twist


def _format_tension_volume_expr(segments: Sequence[tuple[float, float, float]]) -> Optional[str]:
    if not segments:
        return None
    terms = []
    for st, en, mult in segments:
        delta = round(float(mult) - 1.0, 3)
        if abs(delta) < 0.02:
            continue
        terms.append(f'{delta:+.3f}*between(t,{st:.3f},{en:.3f})')
    if not terms:
        return None
    return '1.0' + ''.join(terms)


def build_viral_mix_command(
    narration: PathLike,
    bgm: PathLike,
    bam: Optional[PathLike],
    huss: Optional[PathLike],
    output: PathLike,
    duration: float,
    major_cuts: Sequence[float] = (),
    twist: Optional[float] = None,
    extra_audio: Optional[PathLike] = None,
    *,
    huss_times: Sequence[float] = (),
    duck_bgm: bool = False,
    bgm_volume: Optional[float] = None,
    tension_segments: Sequence[tuple[float, float, float]] = (),
    ambience_audio: Optional[PathLike] = None,
    apply_loudnorm: bool = False,
) -> list[str]:
    """Pure: argv for ONE ffmpeg viral mix (narration + looped BGM + stingers + optional dynamic SFX/ambience).

    BGM is stream_loop-ed and trimmed to ``duration`` at BGM_VOLUME under the
    narration; when ``duck_bgm=True``, uses FFmpeg ``sidechaincompress`` keyed
    by the narration stream (plus optional emotional tension envelope) so BGM
    ducks cleanly under dense speech and swells in pauses/climax resolutions.
    """
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f'duration must be a positive number, got {duration!r}')
    cuts = sorted({float(t) for t in major_cuts if _num(t) is not None and 0 <= float(t) < duration})

    huss_list: list[float] = []
    if huss_times:
        huss_list = sorted({float(t) for t in huss_times if _num(t) is not None and 0 <= float(t) < duration})
    elif twist is not None:
        parsed = _num(twist)
        if parsed is not None and 0 <= parsed < duration:
            huss_list = [float(parsed)]

    has_bam = bam is not None and bool(cuts)
    has_huss = huss is not None and bool(huss_list)
    has_extra = extra_audio is not None
    has_amb = ambience_audio is not None
    next_idx = 2
    idx_bam = next_idx if has_bam else None
    if has_bam:
        next_idx += 1
    idx_huss = next_idx if has_huss else None
    if has_huss:
        next_idx += 1
    idx_extra = next_idx if has_extra else None
    if has_extra:
        next_idx += 1
    idx_amb = next_idx if has_amb else None

    dur_s = f'{duration:.3f}'
    norm = f'aresample={SR},aformat=channel_layouts=stereo'
    bgm_vol = BGM_VOLUME if bgm_volume is None else float(bgm_volume)
    tension_expr = _format_tension_volume_expr(tension_segments) if duck_bgm else None

    filters: list[str] = []
    if duck_bgm:
        filters.append(f'[0:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS,asplit=2[narr][narr_sc]')
        filters.append(f'[1:a]{norm},volume={_fmt_volume(bgm_vol)},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[bgm_pre]')
        if tension_expr:
            filters.append('[bgm_pre][narr_sc]sidechaincompress=threshold=0.02:ratio=4.0:attack=80:release=450:makeup=1[bgm_sc]')
            filters.append(f"[bgm_sc]volume='{tension_expr}':eval=frame[bgm]")
        else:
            filters.append('[bgm_pre][narr_sc]sidechaincompress=threshold=0.02:ratio=4.0:attack=80:release=450:makeup=1[bgm]')
    else:
        filters.append(f'[0:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[narr]')
        filters.append(f'[1:a]{norm},volume={_fmt_volume(bgm_vol)},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[bgm]')

    labels = ['narr', 'bgm']
    if has_bam:
        splits = ''.join(f'[bamraw{i}]' for i in range(len(cuts)))
        filters.append(f'[{idx_bam}:a]{norm},asplit={len(cuts)}{splits}')
        for i, cut in enumerate(cuts):
            delay_ms = int(round(cut * 1000))
            filters.append(
                f'[bamraw{i}]volume={_fmt_volume(BAM_VOLUME)},adelay={delay_ms}|{delay_ms},'
                f'apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[bam{i}]'
            )
            labels.append(f'bam{i}')
    if has_huss:
        if len(huss_list) == 1:
            delay_ms = int(round(float(huss_list[0]) * 1000))
            filters.append(
                f'[{idx_huss}:a]{norm},volume={_fmt_volume(HUSS_VOLUME)},adelay={delay_ms}|{delay_ms},'
                f'apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[huss]'
            )
            labels.append('huss')
        else:
            hsplits = ''.join(f'[hussraw{i}]' for i in range(len(huss_list)))
            filters.append(f'[{idx_huss}:a]{norm},asplit={len(huss_list)}{hsplits}')
            for i, ht in enumerate(huss_list):
                delay_ms = int(round(float(ht) * 1000))
                filters.append(
                    f'[hussraw{i}]volume={_fmt_volume(HUSS_VOLUME)},adelay={delay_ms}|{delay_ms},'
                    f'apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[huss{i}]'
                )
                labels.append(f'huss{i}')
    if has_extra:
        filters.append(
            f'[{idx_extra}:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[sfx]'
        )
        labels.append('sfx')
    if has_amb:
        filters.append(
            f'[{idx_amb}:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[amb]'
        )
        labels.append('amb')

    mix_inputs = ''.join(f'[{label}]' for label in labels)
    filters.append(
        f'{mix_inputs}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[mixraw]'
    )
    if apply_loudnorm:
        filters.append(f'[mixraw]loudnorm=I=-14:TP=-1.5:LRA=9,aresample={SR},alimiter=limit=0.89[out]')
    else:
        filters.append('[mixraw]alimiter=limit=0.89[out]')

    argv: list[str] = ['ffmpeg', '-v', 'error', '-y', '-i', str(narration), '-stream_loop', '-1', '-i', str(bgm)]
    if has_bam:
        argv += ['-i', str(bam)]
    if has_huss:
        argv += ['-i', str(huss)]
    if has_extra:
        argv += ['-i', str(extra_audio)]
    if has_amb:
        argv += ['-i', str(ambience_audio)]
    argv += [
        '-filter_complex', ';'.join(filters),
        '-map', '[out]',
        '-c:a', 'pcm_s16le', '-ar', str(SR),
        str(output),
    ]
    return argv


def lp(x, f, o=2):
    b, a = signal.butter(o, min(f, SR / 2 - 100) / (SR / 2), 'low')
    return signal.lfilter(b, a, x)


def hp(x, f, o=2):
    b, a = signal.butter(o, f / (SR / 2), 'high')
    return signal.lfilter(b, a, x)


def bp(x, f0, f1, o=2):
    b, a = signal.butter(o, [f0 / (SR / 2), f1 / (SR / 2)], 'band')
    return signal.lfilter(b, a, x)


def db(x):
    return 10 ** (x / 20.0)


def tt(d):
    return np.arange(int(d * SR)) / SR


def env(n, a=0.005, r=None):
    """Attack 'a' seconds then exponential release over the rest."""
    e = np.ones(n)
    na = max(1, int(a * SR))
    e[:na] = np.linspace(0, 1, na)
    rest = n - na
    if rest > 0:
        e[na:] = np.exp(-np.linspace(0, r or 5.0, rest))
    return e


def sweep(f0, f1, d, shape='exp'):
    t = tt(d)
    f = f0 * (f1 / f0) ** (t / d) if shape == 'exp' else f0 + (f1 - f0) * t / d
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def noise(d):
    return rng.standard_normal(int(d * SR))


# ---------- Procedural Sound Effects ----------
def whoosh(d=0.38, **_):
    n = noise(d)
    lo, hi = lp(n, 500), lp(n, 2200)
    k = np.sin(np.pi * np.linspace(0, 1, len(n)))
    x = (lo * (1 - k) + hi * k) * k ** 1.5
    return x / (np.abs(x).max() + 1e-9) * 0.5


def slide(d=1.0, **_):
    n = lp(noise(d), 700)
    e = np.sin(np.pi * np.linspace(0, 1, len(n))) ** 2
    return n / (np.abs(n).max() + 1e-9) * e * 0.35 + sweep(260, 120, d) * e * 0.08


def pop(**_):
    x = sweep(560, 240, 0.11) * env(int(0.11 * SR), 0.002, 6)
    return lp(x, 3000) * 0.7


def plop(**_):
    x = sweep(700, 180, 0.14) * env(int(0.14 * SR), 0.002, 5)
    return lp(x, 2500) * 0.6


def gulp(**_):
    a = sweep(320, 140, 0.16) * env(int(0.16 * SR), 0.01, 4)
    b = sweep(240, 90, 0.2) * env(int(0.2 * SR), 0.01, 4)
    x = np.concatenate([a, np.zeros(int(0.04 * SR)), b])
    return lp(x, 1800) * 0.8


def boing(**_):
    d = 0.42
    t = tt(d)
    f = 200 * (1 + 0.6 * t / d) * (1 + 0.08 * np.sin(2 * np.pi * 18 * t))
    return lp(np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.004, 4), 2000) * 0.55


def bubbles(d=2.0, **_):
    x = np.zeros(int(d * SR))
    for _ in range(int(d * 7)):
        st = rng.integers(0, max(1, len(x) - int(0.08 * SR)))
        f = rng.uniform(380, 900)
        b = sweep(f, f * 1.6, 0.06) * env(int(0.06 * SR), 0.003, 5)
        x[st:st + len(b)] += b * rng.uniform(0.2, 0.5)
    return lp(x, 2500) * 0.5


def sizzle(d=1.0, **_):
    n = bp(noise(d), 1800, 4500)
    crack = (rng.random(len(n)) < 0.002).astype(float)
    crack = lp(crack, 300) * 40
    e = np.minimum(1, np.linspace(0, 6, len(n))) * np.linspace(1, 0.2, len(n))
    return n * (0.4 + crack) * e * 0.12


def sparkle(d=1.2, **_):
    notes = [784, 880, 1047, 1175, 1319, 1568]
    x = np.zeros(int(d * SR) + SR // 2)
    for k, f in enumerate(notes):
        st = int(k * d / len(notes) * SR)
        n = int(0.4 * SR)
        t = tt(0.4)
        x[st:st + n] += (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * env(n, 0.004, 6) * 0.22
    return lp(x, 4500)


def thud(**_):
    d = 0.35
    t = tt(d)
    x = np.sin(2 * np.pi * (70 + 40 * np.exp(-t * 30)) * t) * env(len(t), 0.002, 7)
    return x * 0.9 + lp(noise(d), 220) * env(len(t), 0.001, 12) * 0.3


def slam(**_):
    d = 0.5
    t = tt(d)
    x = np.sin(2 * np.pi * (60 + 60 * np.exp(-t * 25)) * t) * env(len(t), 0.002, 6)
    return np.tanh(1.6 * (x + lp(noise(d), 1200) * env(len(t), 0.001, 10) * 0.6)) * 0.9


def tock(**_):
    d = 0.09
    t = tt(d)
    return (np.sin(2 * np.pi * 420 * t) + 0.3 * np.sin(2 * np.pi * 840 * t)) * env(len(t), 0.001, 9) * 0.35


def zip_(**_):
    d = 0.32
    n = bp(noise(d), 400, 3000)
    k = np.linspace(0, 1, len(n))
    return (n / (np.abs(n).max() + 1e-9) * 0.35 + sweep(300, 1100, d) * 0.12) * np.sin(np.pi * k) ** 1.2


def alarm(d=2.0, **_):
    x = np.zeros(int(d * SR))
    one = np.sin(2 * np.pi * 150 * tt(0.22)) * env(int(0.22 * SR), 0.02, 5)
    for st in np.arange(0, d - 0.25, 0.5):
        i = int(st * SR)
        x[i:i + len(one)] += one
    return lp(x, 900) * 0.55


def inhale(d=1.0, **_):
    n = bp(noise(d), 300, 2600)
    k = np.linspace(0, 1, len(n))
    e = np.sin(np.pi * np.minimum(1, k * 1.15)) ** 1.5 * (0.6 + 0.4 * k)
    return n / (np.abs(n).max() + 1e-9) * e * 0.5


def heartbeat(**_):
    one = lambda d, f: np.sin(2 * np.pi * f * tt(d)) * env(int(d * SR), 0.004, 7)
    x = np.concatenate([one(0.16, 58), np.zeros(int(0.09 * SR)), one(0.2, 52) * 0.75])
    return lp(x, 300) * 1.0


def subdrop(d=0.65, **_):
    t = tt(d)
    f = 115 * np.exp(-t * 5.5) + 34
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.002, 4.5)
    punch = lp(noise(min(0.08, d)), 600) * env(int(min(0.08, d) * SR), 0.001, 14) * 0.45
    sub[:len(punch)] += punch
    return np.tanh(sub * 1.25) * 0.95


def chaching(d=0.55, **_):
    x = np.zeros(int(d * SR))
    t1 = tt(0.16)
    bell1 = (np.sin(2 * np.pi * 1318.5 * t1) + 0.4 * np.sin(2 * np.pi * 2637.0 * t1)) * env(len(t1), 0.002, 9)
    t2 = tt(0.38)
    bell2 = (np.sin(2 * np.pi * 1760.0 * t2) + 0.45 * np.sin(2 * np.pi * 3520.0 * t2)) * env(len(t2), 0.002, 6)
    shimmer = bp(noise(0.12), 4000, 9500) * env(int(0.12 * SR), 0.002, 11) * 0.25
    x[:len(bell1)] += bell1 * 0.55
    x[:len(shimmer)] += shimmer
    off = int(0.11 * SR)
    x[off:off + len(bell2)] += bell2 * 0.75
    return lp(x, 7500)


def tick(**_):
    d = 0.06
    t = tt(d)
    wood = (np.sin(2 * np.pi * 1550 * t) + 0.5 * np.sin(2 * np.pi * 3100 * t)) * env(len(t), 0.001, 18)
    snap = bp(noise(d), 2200, 5500) * env(len(t), 0.001, 22) * 0.25
    return (wood + snap) * 0.65


def click(**_):
    d = 0.045
    t = tt(d)
    x = sweep(1100, 420, d) * env(len(t), 0.001, 16)
    return lp(x, 4200) * 0.55


def riser(d=1.0, **_):
    t = tt(d)
    n = bp(noise(d), 400, 4200)
    k = np.linspace(0, 1, len(t)) ** 2.2
    tone = sweep(220, 880, d, shape='exp') * 0.28
    return (n / (np.abs(n).max() + 1e-9) * 0.45 + tone) * k


def boom(d=0.9, **_):
    """Viral cinematic 808 Vine-Boom impact for surreal plot twists and rule reveals."""
    t = tt(d)
    f = 135 * np.exp(-t * 14.0) + 33.0
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.002, 3.6)
    knock = sweep(240, 58, min(0.14, d), shape='exp') * env(int(min(0.14, d) * SR), 0.001, 12.0) * 0.65
    air = lp(noise(min(0.12, d)), 450) * env(int(min(0.12, d) * SR), 0.001, 10.0) * 0.45
    sub[:len(knock)] += knock
    sub[:len(air)] += air
    return np.tanh(sub * 1.45) * 0.96


def chime(d=0.85, **_):
    """Eerie surreal crystal music-box / discovery chime."""
    t = tt(d)
    f0 = 783.99  # G5
    tone = (
        np.sin(2 * np.pi * f0 * t) * 0.6 +
        np.sin(2 * np.pi * (f0 * 1.5) * t) * 0.35 +
        np.sin(2 * np.pi * (f0 * 2.002) * t) * 0.22
    ) * env(len(t), 0.003, 5.2)
    return lp(tone, 6200) * 0.72


def glitch(d=0.28, **_):
    """Short surreal reality-glitch burst."""
    t = tt(d)
    carrier = bp(noise(d), 900, 5200)
    gate = ((np.sin(2 * np.pi * 28.0 * t) > 0).astype(np.float64) * 0.8 + 0.2)
    tone = sweep(1200, 260, d, shape='linear') * 0.35
    return np.tanh((carrier * gate * 0.65 + tone) * 1.2) * env(len(t), 0.002, 8.0) * 0.78


FX = dict(
    inhale=inhale, heartbeat=heartbeat, whoosh=whoosh, slide=slide, pop=pop, plop=plop,
    gulp=gulp, boing=boing, bubbles=bubbles, sizzle=sizzle, sparkle=sparkle, thud=thud,
    slam=slam, tock=tock, zip=zip_, alarm=alarm,
    subdrop=subdrop, chaching=chaching, tick=tick, click=click, riser=riser,
    boom=boom, vineboom=boom, chime=chime, glitch=glitch
)

LEVEL = dict(
    inhale=-15, heartbeat=-8, whoosh=-14, slide=-18, pop=-12, plop=-14, gulp=-11,
    boing=-15, bubbles=-21, sizzle=-18, sparkle=-14, thud=-10, slam=-8, tock=-16,
    zip=-13, alarm=-15,
    subdrop=-9, chaching=-13, tick=-16, click=-15, riser=-14,
    boom=-8, vineboom=-8, chime=-13, glitch=-13
)


# ---------- CHANNEL-TUNED VIRAL SURREAL STORY BGM BEDS ----------
def _dream_epiano_chord(t_arr, freqs):
    """Hazy detuned lo-fi electric piano chord (Temporex 'Numbers' / bedroom-pop storytime warmth)."""
    out = np.zeros_like(t_arr)
    hammer_env = env(len(t_arr), 0.012, 2.3)
    bell_env = env(len(t_arr), 0.004, 10.5)
    for idx, f in enumerate(freqs):
        # Gentle analog chorus & nostalgic tape flutter (~0.68 Hz)
        wobble = 1.0 + 0.0024 * np.sin(2 * np.pi * 0.68 * t_arr + idx * 0.9)
        phase_a = 2 * np.pi * np.cumsum(f * wobble) / SR
        phase_b = 2 * np.pi * np.cumsum((f * 1.0028) * wobble) / SR
        warm = (np.sin(phase_a) + 0.65 * np.sin(phase_b)) * 0.55 * hammer_env
        tine = (np.sin(phase_a * 2.0) * 0.20 + np.sin(phase_a * 3.0) * 0.08) * bell_env
        out += warm + tine
    return out / max(1, len(freqs))


def music_slow(dur=DUR, cid='backpage', tension_curve=None):
    """Viral @therealkai37 / @Gneef / @DripDyl / @GreenBroRants surreal storytelling BGM bed:
    - backpage (@onthebackpage): 94 BPM F#maj7 Temporex-'Numbers'-inspired hazy detuned e-piano + nostalgic bell hook + cozy lo-fi indie groove.
    - promptlogic (@promptlogiclab): 100 BPM Gmaj/Em9 quirky dream-synth keys + marimba pluck arpeggio + warm bounce bass.
    """
    global rng
    if rng is None:
        rng = np.random.default_rng(11)
    is_bp = 'backpage' in str(cid).lower()
    total_samples = N if N > 0 else max(1, int(float(dur) * SR) + SR // 10)
    x = np.zeros(total_samples)

    if is_bp:
        # 94 BPM — iconic Temporex "Numbers" / @Gneef / @therealkai37 hazy bedroom-pop feel (F# Major)
        bpm = 94.0
        beat = 60.0 / bpm
        bar = beat * 4.0
        # F#maj7 -> D#m9 -> Bmaj7 -> C#6
        chords = [
            [185.00, 233.08, 277.18, 349.23],
            [155.56, 185.00, 233.08, 277.18],
            [123.47, 155.56, 185.00, 233.08],
            [138.59, 174.61, 207.65, 233.08],
        ]
        # Nostalgic, slightly uncanny sing-song synth-key top melody motif
        melody = [
            [(0.0, 554.37), (0.75, 466.16), (1.5, 369.99), (2.25, 415.30), (3.0, 466.16), (3.5, 554.37)],
            [(0.0, 466.16), (0.75, 369.99), (1.5, 311.13), (2.25, 369.99), (3.0, 415.30), (3.5, 466.16)],
            [(0.0, 493.88), (0.75, 466.16), (1.5, 369.99), (2.25, 311.13), (3.0, 369.99), (3.5, 415.30)],
            [(0.0, 466.16), (0.75, 415.30), (1.5, 349.23), (2.25, 415.30), (3.0, 466.16), (3.5, 554.37)],
        ]
        bass_roots = [92.50, 77.78, 61.74, 69.30]

        nb = int(np.ceil(dur / bar)) + 1
        for b in range(nb):
            st = int(b * bar * SR)
            if st >= total_samples:
                break
            idx = b % len(chords)
            ch = chords[idx]
            bar_len = min(int(bar * SR), total_samples - st)
            t_bar = np.arange(bar_len) / SR

            # Warm detuned e-piano comping (hit beat 0 and soft re-strike at beat 2.5)
            ep1 = _dream_epiano_chord(t_bar, ch)
            x[st:st + bar_len] += ep1 * 0.42
            off25 = st + int(2.5 * beat * SR)
            if off25 < total_samples:
                rem = min(int(1.8 * beat * SR), total_samples - off25)
                if rem > 10:
                    x[off25:off25 + rem] += _dream_epiano_chord(np.arange(rem) / SR, ch) * 0.25

            # Playful hazy bell-key hook notes
            for b_off, mf in melody[idx]:
                nst = st + int(b_off * beat * SR)
                nlen = min(int(0.55 * SR), total_samples - nst)
                if nlen > 10:
                    nt = np.arange(nlen) / SR
                    drift = 1.0 + 0.002 * np.sin(2 * np.pi * 5.0 * nt)
                    note = (
                        np.sin(2 * np.pi * mf * drift * nt) * 0.65 +
                        np.sin(2 * np.pi * (mf * 2.0) * nt) * 0.22 * np.exp(-nt * 8.0)
                    ) * env(nlen, 0.005, 5.2)
                    x[nst:nst + nlen] += note * 0.22

            # Cozy rounded indie bounce bass on beats 0, 1.5, 2.0, 3.0
            rf = bass_roots[idx]
            for b_off, amp in ((0.0, 0.28), (1.5, 0.20), (2.0, 0.26), (3.0, 0.18)):
                bst = st + int(b_off * beat * SR)
                blen = min(int(0.45 * SR), total_samples - bst)
                if blen > 10:
                    bt_arr = np.arange(blen) / SR
                    bass = (np.sin(2 * np.pi * rf * bt_arr) + 0.30 * np.sin(4 * np.pi * rf * bt_arr)) * env(blen, 0.008, 4.8)
                    x[bst:bst + blen] += bass * amp

            # Soft muffled lo-fi pocket groove (muted kick on 0 & 2.5, light brush shaker on 1 & 3)
            for k_off in (0.0, 2.5):
                kst = st + int(k_off * beat * SR)
                klen = min(int(0.14 * SR), total_samples - kst)
                if klen > 10:
                    kt = np.arange(klen) / SR
                    kf = 105.0 * np.exp(-kt * 28.0) + 46.0
                    kick = np.sin(2 * np.pi * np.cumsum(kf) / SR) * env(klen, 0.002, 12.0) * 0.26
                    x[kst:kst + klen] += kick
            for s_off in (1.0, 2.0, 3.0):
                sst = st + int(s_off * beat * SR)
                slen = min(int(0.08 * SR), total_samples - sst)
                if slen > 10:
                    amp = 0.09 if s_off in (1.0, 3.0) else 0.035
                    rim = lp(bp(noise(0.08), 1600, 4800), 3400)[:slen] * env(slen, 0.002, 16.0) * amp
                    x[sst:sst + slen] += rim

        # Subtle nostalgic vinyl texture (-41 dBFS)
        air = lp(bp(noise(dur + 0.2), 200, 2000), 1700)[:total_samples]
        x += air * 0.014
        x = lp(x, 3800)
    else:
        # PromptLogic: 100 BPM Quirky Cyber Dream-Pop Keys & Bouncy Glitch-Pluck (@therealkai37 / @dylanstoriesyt feel)
        bpm = 100.0
        beat = 60.0 / bpm
        bar = beat * 4.0
        # Cmaj9 -> Bm7 -> Em9 -> D6 (bright surreal intrigue without heaviness)
        chords = [
            [130.81, 164.81, 196.00, 246.94, 293.66],
            [123.47, 146.83, 185.00, 220.00],
            [164.81, 196.00, 246.94, 293.66],
            [146.83, 185.00, 220.00, 246.94],
        ]
        melody = [
            [(0.0, 587.33), (0.5, 523.25), (1.0, 493.88), (2.0, 587.33), (2.5, 659.25), (3.0, 783.99)],
            [(0.0, 587.33), (0.5, 493.88), (1.0, 440.00), (2.0, 493.88), (2.5, 587.33), (3.0, 659.25)],
            [(0.0, 659.25), (0.5, 587.33), (1.0, 493.88), (2.0, 587.33), (2.5, 659.25), (3.0, 739.99)],
            [(0.0, 587.33), (0.5, 493.88), (1.0, 440.00), (2.0, 587.33), (2.5, 659.25), (3.0, 587.33)],
        ]
        bass_roots = [65.41, 61.74, 82.41, 73.42]
        nb = int(np.ceil(dur / bar)) + 1
        for b in range(nb):
            st = int(b * bar * SR)
            if st >= total_samples:
                break
            idx = b % len(chords)
            ch = chords[idx]
            bar_len = min(int(bar * SR), total_samples - st)
            t_bar = np.arange(bar_len) / SR

            x[st:st + bar_len] += _dream_epiano_chord(t_bar, [f * 1.5 for f in ch[:4]]) * 0.36
            rf = bass_roots[idx]
            for b_off, amp in ((0.0, 0.28), (1.5, 0.20), (2.0, 0.25), (3.25, 0.18)):
                bst = st + int(b_off * beat * SR)
                blen = min(int(0.42 * SR), total_samples - bst)
                if blen > 10:
                    bt_arr = np.arange(blen) / SR
                    bass = (np.sin(2 * np.pi * rf * bt_arr) + 0.28 * np.sin(4 * np.pi * rf * bt_arr)) * env(blen, 0.006, 5.0)
                    x[bst:bst + blen] += bass * amp

            for b_off, mf in melody[idx]:
                pst = st + int(b_off * beat * SR)
                plen = min(int(0.36 * SR), total_samples - pst)
                if plen > 10:
                    pt_arr = np.arange(plen) / SR
                    pluck = (np.sin(2 * np.pi * mf * pt_arr) + 0.24 * np.sin(4 * np.pi * mf * pt_arr)) * env(plen, 0.003, 7.2) * 0.21
                    x[pst:pst + plen] += pluck

            for off in (0.0, 2.0):
                kst = st + int(off * beat * SR)
                klen = min(int(0.11 * SR), total_samples - kst)
                if klen > 10:
                    kt = np.arange(klen) / SR
                    kick = np.sin(2 * np.pi * np.cumsum(110.0 * np.exp(-kt * 30.0) + 48.0) / SR) * env(klen, 0.002, 13.0) * 0.22
                    x[kst:kst + klen] += kick
            for off in (0.5, 1.0, 1.5, 2.5, 3.0, 3.5):
                hst = st + int(off * beat * SR)
                hlen = min(int(0.05 * SR), total_samples - hst)
                if hlen > 10:
                    amp = 0.07 if off in (1.0, 3.0) else 0.03
                    sh = bp(noise(0.05), 3200, 6800)[:hlen] * env(hlen, 0.002, 16) * amp
                    x[hst:hst + hlen] += sh

        x = lp(x, 4500)

    # Viral abrupt BGM cutout right on plot-twist Vine-Boom / Glitch cues!
    for c in cj.get('cues', []):
        if c.get('type') in ('boom', 'vineboom', 'glitch', 'subdrop') and float(c.get('t', 0)) > 2.2:
            tc = float(c['t'])
            s_a = max(0, int((tc - 0.04) * SR))
            s_b = min(total_samples, int((tc + 0.34) * SR))
            s_c = min(total_samples, int((tc + 0.66) * SR))
            if s_b > s_a:
                x[s_a:s_b] *= 0.05
            if s_c > s_b:
                x[s_b:s_c] *= np.linspace(0.05, 1.0, s_c - s_b)

    # Smooth emotional tension swell envelope when story tension curve is supplied
    if tension_curve:
        pts_t = [0.0]
        pts_v = [1.0]
        for pt in tension_curve:
            pt_t = float(pt.get('t', 0.0))
            tens = max(0.0, min(1.0, float(pt.get('tension', 0.3))))
            emo = str(pt.get('emotion', 'neutral')).lower()
            gain_mult = 0.88 + 0.28 * tens if emo not in ('sad', 'warm') else 0.82 + 0.12 * tens
            pts_t.append(max(pts_t[-1] + 0.001, pt_t))
            pts_v.append(gain_mult)
        pts_t.append(max(pts_t[-1] + 0.001, float(dur) + 0.2))
        pts_v.append(pts_v[-1])
        sample_t = np.arange(total_samples) / SR
        x *= np.interp(sample_t, pts_t, pts_v)

    # Smooth micro-ramp at t=0 so hook lands cleanly, 1.8s fade-out at end
    fi = int(0.06 * SR)
    if total_samples > fi:
        x[:fi] *= np.linspace(0, 1, fi)
    fo = int(1.8 * SR)
    if total_samples > fo:
        x[-fo:] *= np.linspace(1, 0, fo)

    return x / (np.abs(x).max() + 1e-9)


def load_audio(f):
    out = subprocess.run(
        ['ffmpeg', '-v', 'error', '-i', str(f), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
        capture_output=True, check=True
    ).stdout
    a = np.frombuffer(out, dtype=np.float32).reshape(-1, 2).astype(np.float64)
    return a


SUBTLE_VIRAL_SFX_LEVELS = {
    'whoosh': -20.5,
    'tick': -15.5,
    'tock': -15.5,
    'pop': -16.5,
    'chime': -16.5,
    'glitch': -15.5,
    'riser': -17.5,
    'alarm': -18.5,
    'subdrop': -14.5,
    'sparkle': -17.0,
}


def _speech_windows_from_lines(lines_data: object) -> list[tuple[float, float]]:
    if isinstance(lines_data, Mapping):
        raw = lines_data.get('lines', [])
    elif isinstance(lines_data, (list, tuple)):
        raw = lines_data
    else:
        return []
    windows: list[tuple[float, float]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        st = _cue_time(item)
        en = _num(item.get('end'))
        if st is not None and en is not None and en > st:
            windows.append((float(st), float(en)))
    windows.sort(key=lambda w: w[0])
    return windows


def _load_wav_stereo_at_sr(path: PathLike, target_sr: int = SR):
    """Load WAV file into float64 stereo array at target_sr (returns None on failure)."""
    if np is None or wavfile is None:
        return None
    p = Path(path)
    if not p.is_file() or p.stat().st_size <= 44:
        return None
    try:
        src_sr, arr = wavfile.read(p)
    except Exception:
        return None
    if arr is None or len(arr) == 0:
        return None
    if arr.dtype == np.int16:
        x = arr.astype(np.float64) / 32768.0
    elif arr.dtype == np.int32:
        x = arr.astype(np.float64) / 2147483648.0
    elif arr.dtype == np.uint8:
        x = (arr.astype(np.float64) - 128.0) / 128.0
    else:
        x = arr.astype(np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    elif x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    elif x.shape[1] > 2:
        x = x[:, :2]
    if int(src_sr) != int(target_sr) and len(x) > 1:
        dst_n = max(1, int(round(len(x) * float(target_sr) / float(src_sr))))
        src_idx = np.linspace(0.0, len(x) - 1, dst_n)
        base_idx = np.arange(len(x), dtype=np.float64)
        x = np.stack([np.interp(src_idx, base_idx, x[:, 0]), np.interp(src_idx, base_idx, x[:, 1])], axis=1)
    return x


def _filter_non_overlapping_sfx_events(
    sfx_events: Sequence[Mapping[str, Any]],
    speech_windows: Sequence[tuple[float, float]],
    duration_s: float,
    min_spacing_s: float = 0.45,
) -> list[dict[str, Any]]:
    """Ensure contextual SFX events do not overlap each other and prefer non-speech gaps."""
    ordered = sorted(
        (dict(ev) for ev in sfx_events if isinstance(ev, Mapping) and _num(ev.get('at_s')) is not None),
        key=lambda e: (bool(e.get('ducked_under_speech', False)), float(e['at_s'])),
    )
    accepted: list[dict[str, Any]] = []
    for ev in ordered:
        t = max(0.02, min(max(0.05, duration_s - 0.12), float(ev['at_s'])))
        in_speech = any(st <= t <= en for st, en in speech_windows)
        if in_speech:
            # Try snapping cleanly right before or right after the containing speech window
            for st, en in speech_windows:
                if st <= t <= en:
                    pre = round(max(0.02, st - 0.08), 3)
                    post = round(min(max(0.05, duration_s - 0.12), en + 0.06), 3)
                    if not any(s <= pre <= e for s, e in speech_windows):
                        t = pre
                        in_speech = False
                    elif not any(s <= post <= e for s, e in speech_windows):
                        t = post
                        in_speech = False
                    break
        ev['at_s'] = round(t, 3)
        ev['ducked_under_speech'] = bool(in_speech)
        if in_speech:
            ev['volume'] = round(min(float(ev.get('volume', 0.35)), 0.16), 3)
        if any(abs(t - float(prev['at_s'])) < min_spacing_s for prev in accepted):
            continue
        accepted.append(ev)
    accepted.sort(key=lambda e: float(e['at_s']))
    return accepted


def _build_and_save_sfx_plan(
    proj_dir: Path,
    script_data: Mapping[str, Any],
    lines_data: object,
    choreo: Mapping[str, Any],
    duration_s: float,
) -> Optional[dict[str, Any]]:
    """Build and persist data/sfx_plan.json when sfx_library + lines.json are available."""
    if _sfx_library is None or not isinstance(lines_data, Mapping) or not lines_data.get('lines'):
        return None
    try:
        plan = _sfx_library.plan_scene_sound_design(script_data, lines_data, duration_s=float(duration_s))
    except Exception:
        return None

    speech_windows = _speech_windows_from_lines(lines_data)
    plan['sfx_events'] = _filter_non_overlapping_sfx_events(
        plan.get('sfx_events') or [],
        speech_windows=speech_windows,
        duration_s=float(duration_s),
    )
    plan['bam_times'] = list(choreo.get('bam_times') or [])
    plan['huss_times'] = list(choreo.get('huss_times') or [])
    plan['tension_segments'] = list(choreo.get('tension_segments') or [])
    plan_path = proj_dir / 'data' / 'sfx_plan.json'
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan, indent=2), encoding='utf-8')
    return plan


def _speech_ducking_gain(n_samples: int, speech_windows: Sequence[tuple[float, float]], duck_db: float = -6.0) -> Any:
    """Return smooth per-sample ducking envelope (1.0 in pauses, db(duck_db) under speech)."""
    env_arr = np.ones(n_samples, dtype=np.float64)
    if not speech_windows:
        return env_arr
    duck_mult = db(duck_db)
    ramp = max(1, int(0.06 * SR))
    for st, en in speech_windows:
        i0 = max(0, int(st * SR))
        i1 = min(n_samples, int(en * SR))
        if i1 > i0:
            env_arr[i0:i1] = duck_mult
            r_in = min(ramp, i1 - i0)
            if r_in > 1 and i0 >= r_in:
                env_arr[i0 - r_in:i0] = np.minimum(env_arr[i0 - r_in:i0], np.linspace(1.0, duck_mult, r_in))
            if i1 + r_in <= n_samples and r_in > 1:
                env_arr[i1:i1 + r_in] = np.minimum(env_arr[i1:i1 + r_in], np.linspace(duck_mult, 1.0, r_in))
    return env_arr


def _render_ambience_layer(
    sfx_plan: Optional[Mapping[str, Any]],
    speech_windows: Sequence[tuple[float, float]],
    duration: float,
    out_wav: Path,
) -> Optional[Path]:
    """Render scene ambience segments at -34 dB, gently ducked further under active speech."""
    if np is None or wavfile is None or not sfx_plan:
        return None
    segs = list(sfx_plan.get('ambience_segments') or [])
    if not segs:
        return None
    n_samples = int(float(duration) * SR) + SR // 10
    amb = np.zeros((n_samples, 2), dtype=np.float64)
    loaded_any = False
    for seg in segs:
        p = seg.get('path')
        if not p:
            continue
        clip = _load_wav_stereo_at_sr(p, SR)
        if clip is None:
            continue
        loaded_any = True
        st_i = max(0, int(float(seg.get('start_s', 0.0)) * SR))
        en_i = min(n_samples, int(float(seg.get('end_s', duration)) * SR))
        seg_len = en_i - st_i
        if seg_len <= 0:
            continue
        reps = int(math.ceil(seg_len / len(clip)))
        tiled = np.tile(clip, (reps, 1))[:seg_len]
        # Normalize segment RMS to ~ -34 dBFS base ambience
        seg_rms = float(np.sqrt(np.mean(tiled ** 2) + 1e-12))
        tiled = tiled * (db(-34.0) / seg_rms)
        fi = min(seg_len // 3, int(0.25 * SR))
        if fi > 1:
            tiled[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
            tiled[-fi:] *= np.linspace(1.0, 0.0, fi)[:, None]
        amb[st_i:en_i] += tiled
    if not loaded_any:
        return None
    amb *= _speech_ducking_gain(n_samples, speech_windows, duck_db=-6.0)[:, None]
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(out_wav, SR, (np.clip(amb, -1.0, 1.0) * 32767.0).astype(np.int16))
    return out_wav


def _render_contextual_sfx_layer(
    sfx_plan: Optional[Mapping[str, Any]],
    subtle_cues: Sequence[Mapping[str, object]],
    duration: float,
    out_wav: Path,
) -> Optional[Path]:
    """Render non-overlapping contextual catalog SFX + non-colliding subtle procedural cues."""
    global rng
    if np is None or signal is None or wavfile is None:
        return None
    events = list((sfx_plan or {}).get('sfx_events') or [])
    relevant_subtle = [
        c for c in subtle_cues
        if isinstance(c, Mapping) and str(c.get('type', '')).lower() in SUBTLE_VIRAL_SFX_LEVELS
    ]
    if not events and not relevant_subtle:
        return None
    if rng is None:
        rng = np.random.default_rng(11)

    n_samples = int(float(duration) * SR) + SR // 10
    layer = np.zeros((n_samples, 2), dtype=np.float64)
    placed_times: list[float] = []
    any_placed = False

    for ev in events:
        t_pos = _num(ev.get('at_s'))
        p = ev.get('path')
        if t_pos is None or not p:
            continue
        clip = _load_wav_stereo_at_sr(p, SR)
        if clip is None:
            continue
        vol = float(ev.get('volume', 0.36) or 0.36)
        peak = float(np.abs(clip).max()) + 1e-9
        scaled = clip / peak * min(0.55, vol) * db(-8.0)
        i = max(0, int(t_pos * SR))
        n = min(len(scaled), n_samples - i)
        if n > 0:
            layer[i:i + n] += scaled[:n]
            placed_times.append(float(t_pos))
            any_placed = True

    for c in relevant_subtle:
        ctype = str(c.get('type', '')).lower()
        fn = FX.get(ctype)
        t_pos = _cue_time(c)
        if not fn or t_pos is None or t_pos < 0:
            continue
        if any(abs(float(t_pos) - pt) < 0.40 for pt in placed_times):
            continue
        dur_arg = _num(c.get('dur'))
        x = fn(**({'d': dur_arg} if dur_arg else {}))
        gain = _num(c.get('gain')) or 1.0
        lvl = SUBTLE_VIRAL_SFX_LEVELS[ctype]
        x = lp(x, 5200) * db(lvl) * gain / (np.abs(x).max() + 1e-9) * 0.85
        i = int(t_pos * SR)
        n = min(len(x), n_samples - i)
        if n > 0:
            pan = _num(c.get('pan')) or 0.0
            layer[i:i + n, 0] += x[:n] * (1.0 - max(0.0, pan))
            layer[i:i + n, 1] += x[:n] * (1.0 + min(0.0, pan))
            placed_times.append(float(t_pos))
            any_placed = True

    if not any_placed:
        return None
    layer = np.tanh(layer * 1.1) / 1.1
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(out_wav, SR, (np.clip(layer, -1.0, 1.0) * 32767.0).astype(np.int16))
    return out_wav


def _render_emotional_music_bed(
    sfx_plan: Optional[Mapping[str, Any]],
    cid: str,
    choreo: Mapping[str, Any],
    duration: float,
) -> Any:
    """Assemble emotional mood music bed from sfx_plan music_segments, falling back to music_slow."""
    n_samples = N if N > 0 else max(1, int(float(duration) * SR) + SR // 10)
    segs = list((sfx_plan or {}).get('music_segments') or [])
    if segs and np is not None and wavfile is not None:
        bed = np.zeros((n_samples, 2), dtype=np.float64)
        loaded_any = False
        for seg in segs:
            p = seg.get('path')
            if not p:
                continue
            clip = _load_wav_stereo_at_sr(p, SR)
            if clip is None:
                continue
            loaded_any = True
            st_i = max(0, int(float(seg.get('start_s', 0.0)) * SR))
            en_i = min(n_samples, int(float(seg.get('end_s', duration)) * SR))
            seg_len = en_i - st_i
            if seg_len <= 0:
                continue
            reps = int(math.ceil(seg_len / len(clip)))
            tiled = np.tile(clip, (reps, 1))[:seg_len]
            fi = min(seg_len // 3, int(0.45 * SR))
            if fi > 1:
                tiled[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
                tiled[-fi:] *= np.linspace(1.0, 0.0, fi)[:, None]
            bed[st_i:en_i] += tiled
        if loaded_any:
            bed /= (np.abs(bed).max() + 1e-9)
            return bed
    m = music_slow(dur=duration, cid=cid, tension_curve=choreo.get('tension_curve'))
    return np.stack([m, m], axis=1)


def _measure_loudness_ebur128(wav_path: Path) -> Optional[dict[str, float]]:
    """Measure integrated LUFS, LRA, and true peak dBFS via FFmpeg ebur128 filter."""
    if shutil.which('ffmpeg') is None or not wav_path.is_file() or wav_path.stat().st_size <= 44:
        return None
    try:
        proc = subprocess.run(
            ['ffmpeg', '-v', 'info', '-i', str(wav_path), '-af', 'ebur128=peak=true', '-f', 'null', '-'],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    stderr = proc.stderr or ''
    idx = stderr.rfind('Summary:')
    tail = stderr[idx:] if idx >= 0 else stderr
    m_i = re.search(r'\bI:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS', tail)
    m_lra = re.search(r'\bLRA:\s*([+-]?\d+(?:\.\d+)?)\s*LU', tail)
    m_tp = re.search(r'\bPeak:\s*([+-]?\d+(?:\.\d+)?)\s*dBFS', tail)
    if not (m_i or m_tp):
        return None
    return {
        'integrated_lufs': round(float(m_i.group(1)), 2) if m_i else -14.0,
        'lra_lu': round(float(m_lra.group(1)), 2) if m_lra else 0.0,
        'true_peak_dbfs': round(float(m_tp.group(1)), 2) if m_tp else -1.5,
    }


def _compute_fallback_rms_and_snr(
    mix_wav: Path,
    narration_path: Optional[Path],
    lines_data: object,
) -> dict[str, Optional[float]]:
    """Compute fallback RMS/peak and active-speech SNR in dB using numpy when available."""
    res: dict[str, Optional[float]] = {
        'mix_rms_dbfs': None,
        'mix_peak_dbfs': None,
        'dialogue_rms_dbfs': None,
        'active_speech_snr_db': None,
    }
    mix_arr = _load_wav_stereo_at_sr(mix_wav, SR)
    if mix_arr is None or len(mix_arr) == 0:
        return res
    mono_mix = mix_arr.mean(axis=1)
    mix_rms = float(np.sqrt(np.mean(mono_mix ** 2) + 1e-12))
    mix_peak = float(np.abs(mix_arr).max()) + 1e-12
    res['mix_rms_dbfs'] = round(20.0 * math.log10(mix_rms), 2)
    res['mix_peak_dbfs'] = round(20.0 * math.log10(mix_peak), 2)

    speech_windows = _speech_windows_from_lines(lines_data)
    if narration_path and narration_path.is_file():
        narr_arr = _load_wav_stereo_at_sr(narration_path, SR)
        if narr_arr is not None and len(narr_arr) > 0:
            mono_n = narr_arr.mean(axis=1)
            speech_mask = np.zeros(len(mono_mix), dtype=bool)
            if speech_windows:
                for st, en in speech_windows:
                    i0 = max(0, int(st * SR))
                    i1 = min(len(mono_mix), int(en * SR))
                    if i1 > i0:
                        speech_mask[i0:i1] = True
            else:
                n_pad = np.zeros(len(mono_mix), dtype=np.float64)
                k = min(len(mono_n), len(n_pad))
                n_pad[:k] = mono_n[:k]
                speech_mask = np.abs(n_pad) > 0.01

            n_len = min(len(mono_n), len(mono_mix))
            sp_idx = speech_mask[:n_len]
            if np.any(sp_idx):
                sp_rms = float(np.sqrt(np.mean(mono_n[:n_len][sp_idx] ** 2) + 1e-12))
                res['dialogue_rms_dbfs'] = round(20.0 * math.log10(sp_rms), 2)
                bg_idx = ~speech_mask
                if np.any(bg_idx):
                    bg_rms = float(np.sqrt(np.mean(mono_mix[bg_idx] ** 2) + 1e-12))
                    # Scale speech RMS to match mix level if loudnorm boosted mix relative to raw narration
                    mix_sp_rms = float(np.sqrt(np.mean(mono_mix[:n_len][sp_idx] ** 2) + 1e-12))
                    eff_sp = max(sp_rms, mix_sp_rms)
                    res['active_speech_snr_db'] = round(20.0 * math.log10(eff_sp / max(bg_rms, 1e-9)), 2)
    return res


def _write_mix_telemetry(
    proj_dir: Path,
    out_wav: Path,
    narration_path: Optional[Path],
    lines_data: object,
    sfx_plan: Optional[Mapping[str, Any]],
    choreo: Mapping[str, Any],
    duration: float,
    mode: str,
    allow_ffmpeg_probe: bool = True,
) -> Optional[dict[str, Any]]:
    """Measure loudness/peak/SNR and write data/mix_telemetry.json."""
    if not out_wav.is_file() or out_wav.stat().st_size <= 44:
        return None
    ebur = _measure_loudness_ebur128(out_wav) if allow_ffmpeg_probe else None
    fb = _compute_fallback_rms_and_snr(out_wav, narration_path, lines_data)
    lufs = ebur['integrated_lufs'] if ebur else fb['mix_rms_dbfs']
    tp = ebur['true_peak_dbfs'] if ebur else fb['mix_peak_dbfs']
    lra = ebur['lra_lu'] if ebur else 0.0
    payload = {
        'mode': mode,
        'duration_s': round(float(duration), 3),
        'integrated_lufs': lufs,
        'true_peak_dbfs': tp,
        'lra_lu': lra,
        'mix_rms_dbfs': fb['mix_rms_dbfs'],
        'dialogue_rms_dbfs': fb['dialogue_rms_dbfs'],
        'active_speech_snr_db': fb['active_speech_snr_db'],
        'clipping': bool(tp is not None and tp > -0.1),
        'youtube_loudnorm_target_lufs': -14.0,
        'sfx_event_count': len((sfx_plan or {}).get('sfx_events') or []),
        'ambience_segment_count': len((sfx_plan or {}).get('ambience_segments') or []),
        'music_segment_count': len((sfx_plan or {}).get('music_segments') or []),
        'bam_count': len(choreo.get('bam_times') or []),
        'huss_count': len(choreo.get('huss_times') or []),
        'subtle_sfx_count': len(choreo.get('subtle_cues') or []),
    }
    tel_path = proj_dir / 'data' / 'mix_telemetry.json'
    tel_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    return payload


def _synthesize_subtle_sfx_layer(cues: Sequence[Mapping[str, object]], duration: float, out_wav: Path) -> Optional[Path]:
    """Synthesize subtle whip-whoosh & countdown tick-tock SFX track synced cleanly with cues.json."""
    global rng
    if np is None or signal is None or wavfile is None:
        return None
    relevant = [c for c in cues if isinstance(c, Mapping) and str(c.get('type', '')).lower() in SUBTLE_VIRAL_SFX_LEVELS]
    if not relevant:
        return None
    if rng is None:
        rng = np.random.default_rng(11)
    n_samples = int(float(duration) * SR) + SR // 10
    layer = np.zeros((n_samples, 2), dtype=np.float64)
    for c in relevant:
        ctype = str(c.get('type', '')).lower()
        fn = FX.get(ctype)
        t_pos = _cue_time(c)
        if not fn or t_pos is None or t_pos < 0:
            continue
        dur_arg = _num(c.get('dur'))
        x = fn(**({'d': dur_arg} if dur_arg else {}))
        gain = _num(c.get('gain')) or 1.0
        lvl = SUBTLE_VIRAL_SFX_LEVELS[ctype]
        x = lp(x, 5200) * db(lvl) * gain / (np.abs(x).max() + 1e-9) * 0.85
        i = int(t_pos * SR)
        n = min(len(x), n_samples - i)
        if n > 0:
            pan = _num(c.get('pan')) or 0.0
            layer[i:i + n, 0] += x[:n] * (1.0 - max(0.0, pan))
            layer[i:i + n, 1] += x[:n] * (1.0 + min(0.0, pan))
    layer = np.tanh(layer * 1.1) / 1.1
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(out_wav, SR, (np.clip(layer, -1.0, 1.0) * 32767).astype(np.int16))
    return out_wav


# ---------- Master Audio Assembly ----------
def main() -> None:
    global DUR, N, cj, script, rng
    cues_path = P / 'data' / 'cues.json'
    script_path = P / 'script.json'

    if not cues_path.exists():
        print(f"Error: {cues_path} not found. Run 'node tools/capture.mjs cues' first.", file=sys.stderr)
        sys.exit(1)

    cj = json.loads(cues_path.read_text(encoding='utf-8'))
    script = json.loads(script_path.read_text(encoding='utf-8')) if script_path.exists() else {}

    DUR = float(cj.get('duration', 50.0))
    N = int(DUR * SR) + SR // 10

    out_wav = P / 'data' / 'mix.wav'
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    narration_path = P / 'data' / 'narration.wav'
    mus = script.get('music', 'slow')

    lines_data: object = None
    lines_path = P / 'data' / 'lines.json'
    if lines_path.exists():
        try:
            lines_data = json.loads(lines_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            lines_data = None

    choreo = choreograph_viral_audio(cj, lines_data=lines_data, script_data=script, duration=DUR)
    sfx_plan = _build_and_save_sfx_plan(P, script, lines_data, choreo, DUR)
    speech_windows = _speech_windows_from_lines(lines_data)

    # Viral path first: needs no numpy/scipy. Any failure falls through to the
    # exact synthesized mix below, so runs without downloads never break.
    if mus and mus != 'none':
        present, missing = find_sfx_assets(project_dir=P)
        try:
            has_narration = narration_path.is_file() and narration_path.stat().st_size > 0
            narration_size = narration_path.stat().st_size if has_narration else 0
        except OSError:
            has_narration = False
            narration_size = 0
        if not missing and has_narration:
            cache = None
            mix_cache_key = None
            use_loudnorm = bool(sfx_plan is not None)
            use_cache = (
                _asset_cache is not None
                and _asset_cache.is_cache_enabled()
                and narration_size > 44
                and bool(script.get('use_cache', True))
            )
            if use_cache and _asset_cache is not None:
                try:
                    cache = _asset_cache.AssetCache()
                    narr_hash = _asset_cache.hash_file(narration_path)
                    cues_hash = _asset_cache.canonical_json_hash({
                        'cues': cj,
                        'choreo': {
                            'bams': choreo['bam_times'],
                            'huss': choreo['huss_times'],
                            'subtle': choreo['subtle_cues'],
                            'tension_segments': choreo['tension_segments'],
                        },
                        'sfx_plan': {
                            'events': [(e.get('asset_id'), e.get('at_s')) for e in (sfx_plan or {}).get('sfx_events', [])],
                            'ambience': [(a.get('asset_id'), a.get('start_s')) for a in (sfx_plan or {}).get('ambience_segments', [])],
                        } if sfx_plan else None,
                    })
                    mix_profile = {
                        'mode': 'viral_contextual' if sfx_plan else 'viral',
                        'bgm_vol': BGM_VOLUME,
                        'bam_vol': BAM_VOLUME,
                        'huss_vol': HUSS_VOLUME,
                        'duck_bgm': True,
                        'apply_loudnorm': use_loudnorm,
                    }
                    mix_cache_key = _asset_cache.audio_mix_key(narr_hash, cues_hash, mix_profile=mix_profile)
                    if cache.copy_to(_asset_cache.CATEGORY_AUDIO_MIXES, mix_cache_key, out_wav):
                        _write_mix_telemetry(
                            P, out_wav, narration_path, lines_data, sfx_plan, choreo, DUR,
                            mode='viral_contextual' if sfx_plan else 'viral',
                            allow_ffmpeg_probe=False,
                        )
                        print(f"data/mix.wav: {DUR:.2f} s · viral mix (audio_mixes cache hit)")
                        return
                except Exception:
                    cache = None
                    mix_cache_key = None

            major_cuts = choreo['bam_times']
            twist = choreo['twist']
            huss_times = choreo['huss_times']
            amb_layer = _render_ambience_layer(
                sfx_plan, speech_windows, DUR, P / 'data' / '_ambience_layer.wav'
            ) if sfx_plan else None
            if sfx_plan:
                sfx_layer = _render_contextual_sfx_layer(
                    sfx_plan, choreo['subtle_cues'], DUR, P / 'data' / '_viral_sfx_layer.wav'
                )
            else:
                sfx_layer = _synthesize_subtle_sfx_layer(
                    choreo['subtle_cues'], DUR, P / 'data' / '_viral_sfx_layer.wav'
                )
            viral_cmd = build_viral_mix_command(
                narration=narration_path,
                bgm=present[BGM_FILE],
                bam=present[BAM_FILE],
                huss=present[HUSS_FILE],
                output=out_wav,
                duration=DUR,
                major_cuts=major_cuts,
                twist=twist,
                huss_times=huss_times,
                extra_audio=sfx_layer,
                duck_bgm=True,
                tension_segments=choreo['tension_segments'],
                ambience_audio=amb_layer,
                apply_loudnorm=use_loudnorm,
            )
            ran_ok = False
            try:
                subprocess.run(viral_cmd, check=True)
                ran_ok = True
            except subprocess.CalledProcessError:
                # Safe fallback filter chain without sidechaincompress/tension eval
                fallback_cmd = build_viral_mix_command(
                    narration=narration_path,
                    bgm=present[BGM_FILE],
                    bam=present[BAM_FILE],
                    huss=present[HUSS_FILE],
                    output=out_wav,
                    duration=DUR,
                    major_cuts=major_cuts,
                    twist=twist,
                    huss_times=huss_times,
                    extra_audio=sfx_layer,
                    duck_bgm=False,
                    ambience_audio=amb_layer,
                    apply_loudnorm=False,
                )
                try:
                    subprocess.run(fallback_cmd, check=True)
                    ran_ok = True
                except (OSError, subprocess.CalledProcessError) as exc:
                    print(
                        f"Warning: viral ffmpeg mix failed ({exc}); falling back to synthesized mix.",
                        file=sys.stderr,
                    )
            except OSError as exc:
                print(
                    f"Warning: viral ffmpeg mix failed ({exc}); falling back to synthesized mix.",
                    file=sys.stderr,
                )

            if ran_ok:
                if cache is not None and mix_cache_key and out_wav.is_file() and out_wav.stat().st_size > 44:
                    try:
                        cache.put_file(_asset_cache.CATEGORY_AUDIO_MIXES, mix_cache_key, out_wav, ext='.wav', metadata={'duration': DUR})
                    except Exception:
                        pass
                _write_mix_telemetry(
                    P, out_wav, narration_path, lines_data, sfx_plan, choreo, DUR,
                    mode='viral_contextual' if sfx_plan else 'viral',
                    allow_ffmpeg_probe=True,
                )
                print(
                    f"data/mix.wav: {DUR:.2f} s · viral mix · BGM {BGM_FILE} @ {BGM_VOLUME:g} looped (ducked) · "
                    f"bam @ {BAM_VOLUME:g} on {len(major_cuts)} major cuts · huss @ {_fmt_volume(HUSS_VOLUME)} "
                    f"at twist(s) {huss_times if huss_times else 'n/a'}"
                )
                return
        else:
            reasons: list[str] = []
            if missing:
                reasons.append(f"missing SFX assets: {', '.join(missing)}")
            if not has_narration:
                reasons.append(f"missing narration: {narration_path}")
            print(
                f"Warning: {'; '.join(reasons)}; using synthesized mix. "
                f"Fetch viral SFX with: {FETCH_SFX_CMD} (writes assets/sfx/bgm.mp3, bam.mp3, huss.mp3).",
                file=sys.stderr,
            )

    if np is None or signal is None or wavfile is None:
        raise SystemExit('Error: numpy and scipy are required for the synthesized mix (install requirements.txt).')
    rng = np.random.default_rng(11)

    mix = np.zeros((N, 2))

    # 1. Voice Narration
    vf = P / 'data' / 'narration.wav'
    voice = None
    if vf.exists():
        v = load_audio(vf)[:N]
        voice = np.zeros((N, 2))
        voice[:len(v)] = v
        rms = np.sqrt(np.mean(voice ** 2) + 1e-12)
        voice *= db(-19) / rms  # Broadcast standard voice level
        mix += voice

    # 1b. Scene Ambience Bed (-34 dB ducked under speech) when contextual SFX plan is present
    if sfx_plan:
        amb_path = _render_ambience_layer(sfx_plan, speech_windows, DUR, P / 'data' / '_ambience_layer.wav')
        if amb_path is not None:
            amb_arr = _load_wav_stereo_at_sr(amb_path, SR)
            if amb_arr is not None:
                n_amb = min(len(amb_arr), N)
                mix[:n_amb] += amb_arr[:n_amb]

    # 2. Emotional / Slow Cinematic Background Music Bed (dialogue >= 8 dB louder than music)
    if mus and mus != 'none':
        cid = script.get('channel', 'backpage')
        if sfx_plan and mus in ('slow', 'bed', 'ambient', 'tension', 'mood', 'contextual'):
            m_stereo = _render_emotional_music_bed(sfx_plan, cid, choreo, DUR)[:N]
        elif mus in ('slow', 'bed', 'ambient', 'tension'):
            m = music_slow(dur=DUR, cid=cid, tension_curve=choreo['tension_curve'])
            m_stereo = np.stack([m, m], 1)
        else:
            # Custom external audio file
            custom_file = P / mus
            if custom_file.exists():
                a = load_audio(custom_file)[:N]
                m = np.zeros(N)
                m[:len(a)] = a.mean(1)
                m /= (np.abs(m).max() + 1e-9)
                m_stereo = np.stack([m, m], 1)
            else:
                m = music_slow(dur=DUR, cid=cid, tension_curve=choreo['tension_curve'])
                m_stereo = np.stack([m, m], 1)

        if len(m_stereo) < N:
            padded = np.zeros((N, 2), dtype=np.float64)
            padded[:len(m_stereo)] = m_stereo
            m_stereo = padded
        # Music volume: -22 dBFS base, ducked >= 8 dB below -19 dBFS voice during active speech
        m_stereo = m_stereo[:N] * db(-22.0 if voice is not None else -17.5)
        if voice is not None:
            lev = np.abs(voice.mean(1))
            lev = signal.lfilter([1 - 0.9995], [1, -0.9995], lev)
            lev /= (lev.max() + 1e-9)
            m_stereo *= (1.0 - 0.62 * np.clip(lev * 3.5, 0.0, 1.0))[:, None]
        mix += m_stereo

    # 3. Contextual & Procedural Sound Effects (non-overlapping gap placement)
    placed_sfx_t: list[float] = []
    if sfx_plan:
        for ev in sfx_plan.get('sfx_events') or []:
            t_pos = _num(ev.get('at_s'))
            p = ev.get('path')
            if t_pos is None or not p:
                continue
            clip = _load_wav_stereo_at_sr(p, SR)
            if clip is None:
                continue
            vol = float(ev.get('volume', 0.36) or 0.36)
            scaled = clip / (np.abs(clip).max() + 1e-9) * min(0.55, vol) * db(-8.0)
            i = int(t_pos * SR)
            n = min(len(scaled), N - i)
            if n > 0 and i >= 0:
                mix[i:i + n] += scaled[:n]
                placed_sfx_t.append(float(t_pos))

    synth_cues = [
        c for c in choreo['subtle_cues']
        if not any(abs(float(_cue_time(c) or -99.0) - pt) < 0.40 for pt in placed_sfx_t)
    ]
    for bt in choreo['bam_times']:
        synth_cues.append({'t': bt, 'type': 'boom', 'gain': 0.95})
    for ht in choreo['huss_times']:
        synth_cues.append({'t': ht, 'type': 'subdrop', 'gain': 1.0})

    for c in synth_cues:
        fn = FX.get(c['type'])
        if not fn:
            continue
        x = fn(**({'d': c['dur']} if c.get('dur') else {}))
        x = lp(x, 5000) * db(LEVEL.get(c['type'], -16)) * c.get('gain', 1.0) / (np.abs(x).max() + 1e-9) * 0.9
        i = int(c['t'] * SR)
        n = min(len(x), N - i)
        if n > 0 and i >= 0:
            pan = c.get('pan', 0.0)
            mix[i:i + n, 0] += x[:n] * (1.0 - max(0.0, pan))
            mix[i:i + n, 1] += x[:n] * (1.0 + min(0.0, pan))

    # 4. Master Limiter & Normalization (-1.5 dBFS peak) + FFmpeg loudnorm=-14 LUFS when available
    mix = np.tanh(mix * 1.2) / 1.2
    mix *= db(-1.5) / (np.abs(mix).max() + 1e-9)

    wavfile.write(out_wav, SR, (np.clip(mix, -1.0, 1.0) * 32767).astype(np.int16))

    if shutil.which('ffmpeg') is not None and out_wav.is_file() and out_wav.stat().st_size > 44:
        tmp_norm = out_wav.with_name('_mix_loudnorm_tmp.wav')
        try:
            subprocess.run(
                [
                    'ffmpeg', '-v', 'error', '-y', '-i', str(out_wav),
                    '-af', f'loudnorm=I=-14:TP=-1.5:LRA=9,aresample={SR},alimiter=limit=0.89',
                    '-c:a', 'pcm_s16le', '-ar', str(SR),
                    str(tmp_norm),
                ],
                check=True,
            )
            if tmp_norm.is_file() and tmp_norm.stat().st_size > 44:
                os.replace(tmp_norm, out_wav)
        except (OSError, subprocess.CalledProcessError):
            if tmp_norm.exists():
                tmp_norm.unlink(missing_ok=True)

    _write_mix_telemetry(
        P, out_wav, narration_path, lines_data, sfx_plan, choreo, DUR,
        mode='synthesized_contextual' if sfx_plan else 'synthesized',
        allow_ffmpeg_probe=True,
    )
    print(f"data/mix.wav: {DUR:.2f} s · voice: {'yes' if voice is not None else 'NO'} · music: {mus} (slow cinematic bed) · {len(synth_cues)} cues")


if __name__ == '__main__':
    main()
