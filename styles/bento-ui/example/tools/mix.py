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
import subprocess
import sys
from pathlib import Path
from typing import Mapping, Optional, Sequence, Union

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


def extract_major_cuts(
    cues_data: object,
    lines_data: object = None,
) -> tuple[list[float], Optional[float]]:
    """Return (major_cut_times, twist_time) for the viral mix.

    Cuts, in priority order: an explicit major_cuts/cuts list in cues.json;
    cues flagged major/is_major/scene_cut/major_cut or typed *cut*; plus
    boom / vineboom cues (impact/reveal beats) when present; otherwise
    data/lines.json line starts (boundaries) excluding t=0. Twist: an explicit twist* field or
    twist-flagged cue if present, else the last major cut, else None.
    Times are sorted, de-duplicated and >= 0.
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
        if cue_type in ('boom', 'vineboom'):
            boom_times.append(t)
        if cue.get('twist') or cue.get('is_twist') or cue_type == 'twist':
            twist_times.append(t)

    cuts.extend(boom_times)
    if not cuts and lines_data is not None:
        lines = lines_data.get('lines', []) if isinstance(lines_data, Mapping) else lines_data
        if isinstance(lines, (list, tuple)):
            cuts = [t for t in (_cue_time(line) for line in lines) if t is not None and t > 0]

    major_cuts = sorted({t for t in cuts if t >= 0})
    explicit_twist = _explicit_times(cues_data, 'twist_at', 'twist_time', 'twist')
    line_times: list[float] = []
    line_twists: list[float] = []
    if lines_data is not None:
        raw_lines = lines_data.get('lines', []) if isinstance(lines_data, Mapping) else lines_data
        if isinstance(raw_lines, (list, tuple)):
            for ln in raw_lines:
                if not isinstance(ln, Mapping):
                    continue
                lt = _cue_time(ln)
                if lt is not None and lt > 2.0:
                    line_times.append(lt)
                    if str(ln.get('expr', '')).lower() in ('twist', 'panic'):
                        line_twists.append(lt)

    # If cues only contained t=0 opening boom, add a couple mid/late scene-turn booms cleanly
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
) -> list[str]:
    """Pure: argv for ONE ffmpeg viral mix (narration + looped BGM + stingers + optional dynamic SFX layer).

    BGM is stream_loop-ed and trimmed to ``duration`` at BGM_VOLUME under the
    narration; bam is delayed (adelay) to each major cut at BAM_VOLUME; huss
    is delayed to the twist at HUSS_VOLUME. Streams are normalised to stereo
    48 kHz, mixed with amix normalize=0, then soft-limited with alimiter
    (mirrors the synthesized path's tanh limiter + -1 dBFS peak).
    Bam/huss inputs are omitted when they have no placement.
    """
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f'duration must be a positive number, got {duration!r}')
    cuts = sorted({float(t) for t in major_cuts if _num(t) is not None and 0 <= float(t) < duration})
    twist_time: Optional[float] = None
    if twist is not None:
        parsed = _num(twist)
        if parsed is not None and 0 <= parsed < duration:
            twist_time = parsed

    has_bam = bam is not None and bool(cuts)
    has_huss = huss is not None and twist_time is not None
    has_extra = extra_audio is not None
    next_idx = 2
    idx_bam = next_idx if has_bam else None
    if has_bam:
        next_idx += 1
    idx_huss = next_idx if has_huss else None
    if has_huss:
        next_idx += 1
    idx_extra = next_idx if has_extra else None

    dur_s = f'{duration:.3f}'
    norm = f'aresample={SR},aformat=channel_layouts=stereo'
    filters: list[str] = [
        f'[0:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[narr]',
        f'[1:a]{norm},volume={_fmt_volume(BGM_VOLUME)},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[bgm]',
    ]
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
        delay_ms = int(round(float(twist_time) * 1000))  # type: ignore[arg-type]
        filters.append(
            f'[{idx_huss}:a]{norm},volume={_fmt_volume(HUSS_VOLUME)},adelay={delay_ms}|{delay_ms},'
            f'apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[huss]'
        )
        labels.append('huss')
    if has_extra:
        filters.append(
            f'[{idx_extra}:a]{norm},apad,atrim=0:{dur_s},asetpts=PTS-STARTPTS[sfx]'
        )
        labels.append('sfx')

    mix_inputs = ''.join(f'[{label}]' for label in labels)
    filters.append(
        f'{mix_inputs}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[mixraw]'
    )
    filters.append('[mixraw]alimiter=limit=0.89[out]')

    argv: list[str] = ['ffmpeg', '-v', 'error', '-y', '-i', str(narration), '-stream_loop', '-1', '-i', str(bgm)]
    if has_bam:
        argv += ['-i', str(bam)]
    if has_huss:
        argv += ['-i', str(huss)]
    if has_extra:
        argv += ['-i', str(extra_audio)]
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


def music_slow(dur=DUR, cid='backpage'):
    """Viral @therealkai37 / @Gneef / @DripDyl / @GreenBroRants surreal storytelling BGM bed:
    - backpage (@onthebackpage): 94 BPM F#maj7 Temporex-'Numbers'-inspired hazy detuned e-piano + nostalgic bell hook + cozy lo-fi indie groove.
    - promptlogic (@promptlogiclab): 100 BPM Gmaj/Em9 quirky dream-synth keys + marimba pluck arpeggio + warm bounce bass.
    """
    is_bp = 'backpage' in str(cid).lower()
    total_samples = N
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

    # Viral path first: needs no numpy/scipy. Any failure falls through to the
    # exact synthesized mix below, so runs without downloads never break.
    if mus and mus != 'none':
        present, missing = find_sfx_assets(project_dir=P)
        try:
            has_narration = narration_path.is_file() and narration_path.stat().st_size > 0
        except OSError:
            has_narration = False
        if not missing and has_narration:
            lines_data: object = None
            lines_path = P / 'data' / 'lines.json'
            if lines_path.exists():
                try:
                    lines_data = json.loads(lines_path.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    lines_data = None
            major_cuts, twist = extract_major_cuts(cj, lines_data)
            sfx_layer = _synthesize_subtle_sfx_layer(
                cj.get('cues', []), DUR, P / 'data' / '_viral_sfx_layer.wav'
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
                extra_audio=sfx_layer,
            )
            try:
                subprocess.run(viral_cmd, check=True)
                print(
                    f"data/mix.wav: {DUR:.2f} s · viral mix · BGM {BGM_FILE} @ {BGM_VOLUME:g} looped · "
                    f"bam @ {BAM_VOLUME:g} on {len(major_cuts)} major cuts · huss @ {_fmt_volume(HUSS_VOLUME)} "
                    f"at twist {twist if twist is not None else 'n/a'}"
                )
                return
            except (OSError, subprocess.CalledProcessError) as exc:
                print(
                    f"Warning: viral ffmpeg mix failed ({exc}); falling back to synthesized mix.",
                    file=sys.stderr,
                )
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

    # 2. Slow Cinematic Background Music Bed
    if mus and mus != 'none':
        cid = script.get('channel', 'backpage')
        if mus in ('slow', 'bed', 'ambient', 'tension'):
            m = music_slow(dur=DUR, cid=cid)
        else:
            # Custom external audio file
            custom_file = P / mus
            if custom_file.exists():
                a = load_audio(custom_file)[:N]
                m = np.zeros(N)
                m[:len(a)] = a.mean(1)
                m /= (np.abs(m).max() + 1e-9)
            else:
                m = music_slow(dur=DUR, cid=cid)

        # Music volume: -19.5 dBFS (catchy @Gneef/@therealkai37 surreal keys bed, ducked smoothly under voice)
        m = np.stack([m, m], 1) * db(-19.5 if voice is not None else -17.5)
        if voice is not None:
            # Smooth dynamic vocal ducking
            lev = np.abs(voice.mean(1))
            lev = signal.lfilter([1 - 0.9995], [1, -0.9995], lev)
            lev /= (lev.max() + 1e-9)
            # Ducks down ~52% during speech, breathes right back up during pauses
            m *= (1.0 - 0.52 * np.clip(lev * 3.5, 0.0, 1.0))[:, None]
        mix += m

    # 3. Procedural Sound Effects
    for c in cj.get('cues', []):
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

    # 4. Master Limiter & Normalization (-1 dBFS peak)
    mix = np.tanh(mix * 1.2) / 1.2
    mix *= db(-1) / (np.abs(mix).max() + 1e-9)

    wavfile.write(out_wav, SR, (mix * 32767).astype(np.int16))
    print(f"data/mix.wav: {DUR:.2f} s · voice: {'yes' if voice is not None else 'NO'} · music: {mus} (slow cinematic bed) · {len(cj.get('cues', []))} cues")


if __name__ == '__main__':
    main()
