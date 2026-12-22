"""Narration for $0 on this computer: Kokoro-82M text-to-speech (Apache-2.0) via kokoro-onnx or MS Edge Neural TTS.

  scripts/py scripts/voice.py <project>          script.json -> data/narration.wav + data/lines.json (exact line times)
  scripts/py scripts/voice.py --list             voices that narrate well
  scripts/py scripts/voice.py --download         only fetch the model files (~340 MB, once)

script.json: { "voice": "en-US-BrianMultilingualNeural", "speed": 1.03, "rate": "+3%", "pitch": "-1Hz", "lead": 0.45, "outro": 0.9, "gap": 0.32,
               "lines": [ { "text": "What if you swallow gum?", "caps": "...", "gap": 0.3 }, ... ] }
One line = one CUT, not one sentence: a sentence can run across several lines ("It slides down your throat and lands
in your stomach," / "where acid gets to work on it."). Lines are grouped into whole sentences and each sentence is
spoken in ONE pass, so the intonation flows naturally; then every cut inside a sentence is found in the audio (snapped
to the nearest pause, else placed by length). "gap" (on a sentence's last line) = the pause after that sentence.
Write numbers the way they're SAID. Then run words.py for the word timings.
"""
import argparse, asyncio, base64, hashlib, inspect, io, json, os, random, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request, wave
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile

try:
    from scripts import asset_cache as _asset_cache  # type: ignore[no-redef]
except ImportError:
    try:
        import asset_cache as _asset_cache  # type: ignore[no-redef]
    except ImportError:
        _voice_script_dir = str(Path(__file__).resolve().parent)
        if _voice_script_dir not in sys.path:
            sys.path.insert(0, _voice_script_dir)
        try:
            import asset_cache as _asset_cache  # type: ignore[no-redef]
        except ImportError:
            _asset_cache = None  # type: ignore[assignment]

try:
    from scripts import voice_registry as _voice_registry  # type: ignore[no-redef]
except ImportError:
    try:
        import voice_registry as _voice_registry  # type: ignore[no-redef]
    except ImportError:
        _voice_registry = None  # type: ignore[assignment]

try:
    from scripts import cost_tracker as _cost_tracker  # type: ignore[no-redef]
except ImportError:
    try:
        import cost_tracker as _cost_tracker  # type: ignore[no-redef]
    except ImportError:
        _cost_tracker = None  # type: ignore[assignment]

HOME = Path(os.environ.get('FACELESS_HOME', Path.home() / '.faceless-shorts'))
KDIR = HOME / 'kokoro'
FILES = {
    'kokoro-v1.0.onnx': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx',
    'voices-v1.0.bin': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin',
}
GOOD = {
    'am_michael': 'US male, steady explainer (default)', 'am_puck': 'US male, lively, playful', 'am_fenrir': 'US male, deeper',
    'am_onyx': 'US male, low', 'af_heart': 'US female, warm (best overall)', 'af_bella': 'US female, bright',
    'af_nicole': 'US female, soft and close', 'bm_george': 'UK male, documentary', 'bm_fable': 'UK male, storyteller',
    'bf_emma': 'UK female, calm',
}
SR = 24000
_KOKORO_CACHE = {}

# Viral voice profile (both channels, both formats). See resolve_voice_config
# for the precedence contract: explicit requested_* > these VIRAL_* defaults >
# legacy channel_config values (shorts_*/long_* carrying Andrew/Guy voices).
VIRAL_VOICE = "en-US-ChristopherNeural"
VIRAL_RATE = "+15%"
VIRAL_PITCH = "+18Hz"
VIRAL_SPEED = 1.15  # exactly consistent with VIRAL_RATE (+15%)

# Edge-TTS prosody bounds. Pitch is normalised to [-25, +25] Hz (the old
# [-10, +10] Hz clamp silently truncated the viral +18Hz); per-line expressive
# variation is additionally capped at VIRAL_SAFE_PITCH_MAX_HZ so a hook/panic
# inflection (+4 Hz over the +18 Hz base) stays at +22 Hz instead of overshooting.
EDGE_RATE_MIN_PCT, EDGE_RATE_MAX_PCT = -25, 40
EDGE_PITCH_MIN_HZ, EDGE_PITCH_MAX_HZ = -25, 25
VIRAL_SAFE_PITCH_MAX_HZ = 22


def ensure_models():
    KDIR.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        p = KDIR / name
        if p.exists() and p.stat().st_size > 1_000_000: continue
        print(f'downloading {name} (once)...', flush=True)
        tmp = p.with_suffix('.part'); urllib.request.urlretrieve(url, tmp); tmp.rename(p)


def _get_kokoro():
    ensure_models()
    if 'inst' not in _KOKORO_CACHE:
        from kokoro_onnx import Kokoro
        _KOKORO_CACHE['inst'] = Kokoro(str(KDIR / 'kokoro-v1.0.onnx'), str(KDIR / 'voices-v1.0.bin'))
    return _KOKORO_CACHE['inst']


def _load_kokoro_voice_vec(voice_spec):
    """Support single voice ID or viral blend specs like 'am_puck+am_adam'."""
    d = np.load(KDIR / 'voices-v1.0.bin')
    parts = [p.strip() for p in str(voice_spec).split('+') if p.strip()]
    vecs = [d[p] for p in parts if p in d.files]
    if not vecs:
        vecs = [d['am_puck']]
    return sum(vecs) / float(len(vecs))


def trim(x, thr=0.008):
    """cut leading/trailing silence so line start/end times are exact"""
    idx = np.where(np.abs(x) > thr)[0]
    if not len(idx): return x
    a = max(0, idx[0] - int(0.01 * SR)); b = min(len(x), idx[-1] + int(0.03 * SR)); return x[a:b]


def silences(x, thr=0.012, min_len=0.06):
    """pauses inside speech: [(start_s, end_s)] where the 10 ms RMS stays under thr for >= min_len"""
    hop = int(0.01 * SR); n = len(x) // hop
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1)); quiet = rms < thr * np.abs(x).max()
    out, st = [], None
    for f, q in enumerate(quiet):
        if q and st is None: st = f
        if (not q or f == n - 1) and st is not None:
            if (f - st) * 0.01 >= min_len: out.append((st * 0.01, f * 0.01))
            st = None
    return out


# Dead-air strip (exact FFmpeg filter chain):
#   silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:start_silence=0.02:stop_periods=-1:stop_duration=0.05:stop_threshold=-50dB:stop_silence=0.02
#     trims leading dead air and collapses internal silences longer than
#     stop_duration to ~stop_silence (a short breath is kept, long pauses go);
#   areverse + the same leading trim + areverse again
#     applies the leading trim to the (reversed) tail, i.e. trims trailing
#     dead air, then restores sample order.
DEAD_AIR_FILTER = (
    "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:start_silence=0.02"
    ":stop_periods=-1:stop_duration=0.05:stop_threshold=-50dB:stop_silence=0.02,"
    "areverse,"
    "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:start_silence=0.02,"
    "areverse"
)


def strip_dead_air(src, dst, ffmpeg="ffmpeg"):
    """Strip dead air from wav ``src`` into ``dst`` via FFmpeg silenceremove/areverse.

    Returns True on success. Graceful no-op (returns False, input preserved:
    copied to ``dst`` when ``dst`` differs from ``src``) when ffmpeg is not on
    PATH or the FFmpeg run fails -- callers must keep working on the original
    audio, just without the tightened pacing.
    """
    src, dst = str(src), str(dst)
    if shutil.which(ffmpeg) is None:
        print(f"[voice] WARNING: ffmpeg not found; skipping dead-air strip ({src})", flush=True)
        if dst != src and os.path.exists(src):
            shutil.copyfile(src, dst)
        return False
    cmd = [ffmpeg, "-y", "-i", src, "-af", DEAD_AIR_FILTER, "-ar", str(SR), "-ac", "1", dst]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except (OSError, subprocess.CalledProcessError) as err:
        print(f"[voice] WARNING: dead-air strip failed ({err}); keeping original audio ({src})", flush=True)
        if dst != src and os.path.exists(src):
            shutil.copyfile(src, dst)
        return False
    if not (os.path.exists(dst) and os.path.getsize(dst) > 0):
        print(f"[voice] WARNING: dead-air strip produced no output; keeping original audio ({src})", flush=True)
        if dst != src and os.path.exists(src):
            shutil.copyfile(src, dst)
        return False
    return True


def _strip_dead_air_array(x):
    """In-memory wrapper around strip_dead_air for one sentence-group array.

    Applied to every group BEFORE line cuts/timings are measured in main(), so
    data/lines.json stays exact on the trimmed audio. The synthetic
    lead/gap/outro/pre_pause silences are inserted during assembly *after*
    this runs, so their semantics are untouched. No-op fallback (original
    array returned unchanged) when ffmpeg is unavailable/fails.
    """
    if x is None or len(x) < int(0.1 * SR):
        return x
    tmp_in = tmp_out = None
    try:
        fd, tmp_in = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        fd, tmp_out = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        pcm = (np.clip(np.asarray(x, dtype=np.float64), -1.0, 1.0) * 32767).astype(np.int16)
        wavfile.write(tmp_in, SR, pcm)
        if not strip_dead_air(tmp_in, tmp_out):
            return x
        _, arr = wavfile.read(tmp_out)
        return arr.astype(np.float64) / 32768.0
    except Exception as err:
        print(f"[voice] WARNING: dead-air strip skipped ({err}); keeping original audio", flush=True)
        return x
    finally:
        for p in (tmp_in, tmp_out):
            if p and os.path.exists(p):
                os.unlink(p)


def _apply_question_inflection(x, rise_semitones=1.35):
    """Subtle upward pitch glide over the final ~260ms so questions naturally lift like human speech."""
    if len(x) < int(0.35 * SR):
        return x
    tail_n = min(int(0.26 * SR), len(x) // 2)
    head = x[:-tail_n]
    tail = x[-tail_n:].astype(np.float64)
    ratio = 2.0 ** (rise_semitones / 12.0)
    src_x = np.cumsum(np.linspace(1.0, min(1.11, 1.0 + (ratio - 1.0) * 0.72), tail_n))
    src_x = np.clip(src_x, 0, tail_n - 1)
    warped = np.interp(src_x, np.arange(tail_n), tail)
    xf = min(int(0.03 * SR), tail_n // 3)
    w = np.linspace(0, 1, xf)
    warped[:xf] = tail[:xf] * (1 - w) + warped[:xf] * w
    return np.concatenate([head, warped])


def _polish_voice(x, presence_db=2.2, cadence=None):
    """Studio crispness EQ: high-pass rumble cut (<85Hz), calibrated presence shelf, smooth glue."""
    if len(x) < 100:
        return x
    eff_presence = float(presence_db)
    lowpass_hz = None
    if cadence == 'gentle_warm':
        eff_presence = 1.15
        lowpass_hz = 6200.0
    elif cadence == 'bright':
        eff_presence = 2.9
    elif cadence == 'brisk_breathy':
        eff_presence = 2.65
    elif cadence == 'dramatic':
        eff_presence = 1.8

    bh, ah = signal.butter(2, 85.0 / (SR / 2.0), 'high')
    y = signal.lfilter(bh, ah, x.astype(np.float64))
    f0, Q = 3400.0, 1.1
    A = 10.0 ** (eff_presence / 40.0)
    w0 = 2.0 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2.0 * Q)
    b0, b1, b2 = 1.0 + alpha * A, -2.0 * np.cos(w0), 1.0 - alpha * A
    a0, a1, a2 = 1.0 + alpha / A, -2.0 * np.cos(w0), 1.0 - alpha / A
    y = signal.lfilter([b0 / a0, b1 / a0, b2 / a0], [1.0, a1 / a0, a2 / a0], y)
    if lowpass_hz is not None and lowpass_hz < SR / 2.0 - 200.0:
        bl, al = signal.butter(2, lowpass_hz / (SR / 2.0), 'low')
        y = signal.lfilter(bl, al, y)
    return np.tanh(y * 1.15) / 1.15


def _parse_pct(s, default=0):
    m = re.search(r'([+-]?\d+)', str(s or ''))
    return int(m.group(1)) if m else default


CANONICAL_EMOTIONS = (
    'hook', 'curious', 'happy', 'tense', 'scared', 'sad',
    'determined', 'smug', 'twist', 'triumph', 'warm', 'neutral',
)

EMOTION_PROSODY_MAP = {
    'hook':           {'rate_d': +2, 'pitch_d': +3, 'vol_d': +4, 'pre_pause': 0.0,  'cadence': 'bright'},
    'curious':        {'rate_d': +1, 'pitch_d': +2, 'vol_d': +1, 'pre_pause': 0.04, 'cadence': 'bright'},
    'happy':          {'rate_d': +3, 'pitch_d': +3, 'vol_d': +3, 'pre_pause': 0.02, 'cadence': 'bright'},
    'tense':          {'rate_d': +5, 'pitch_d': +1, 'vol_d': +1, 'pre_pause': 0.04, 'cadence': 'brisk_breathy'},
    'scared':         {'rate_d': +8, 'pitch_d': +4, 'vol_d': +3, 'pre_pause': 0.04, 'cadence': 'brisk_breathy'},
    'sad':            {'rate_d': -8, 'pitch_d': -4, 'vol_d': -2, 'pre_pause': 0.10, 'cadence': 'gentle_warm'},
    'determined':     {'rate_d': +3, 'pitch_d': -1, 'vol_d': +3, 'pre_pause': 0.03, 'cadence': 'steady'},
    'smug':           {'rate_d': +2, 'pitch_d': -1, 'vol_d': +1, 'pre_pause': 0.05, 'cadence': 'dry'},
    'twist':          {'rate_d': -6, 'pitch_d': -4, 'vol_d': +2, 'pre_pause': 0.14, 'cadence': 'dramatic'},
    'triumph':        {'rate_d': +3, 'pitch_d': +4, 'vol_d': +4, 'pre_pause': 0.04, 'cadence': 'bright'},
    'warm':           {'rate_d': -2, 'pitch_d': +2, 'vol_d': +1, 'pre_pause': 0.04, 'cadence': 'bright'},
    'neutral':        {'rate_d': 0,  'pitch_d': 0,  'vol_d': 0,  'pre_pause': 0.0,  'cadence': 'neutral'},
    # Legacy expression aliases preserved seamlessly
    'panic':          {'rate_d': +8, 'pitch_d': +4, 'vol_d': +5, 'pre_pause': 0.04, 'cadence': 'brisk_breathy'},
    'eerie_deadpan':  {'rate_d': -6, 'pitch_d': -5, 'vol_d': 0,  'pre_pause': 0.09, 'cadence': 'gentle_warm'},
    'sarcastic_smug': {'rate_d': +2, 'pitch_d': -1, 'vol_d': +1, 'pre_pause': 0.05, 'cadence': 'dry'},
    'win_hyped':      {'rate_d': +2, 'pitch_d': +3, 'vol_d': +4, 'pre_pause': 0.04, 'cadence': 'bright'},
    'casual':         {'rate_d': +2, 'pitch_d': 0,  'vol_d': +1, 'pre_pause': 0.0,  'cadence': 'neutral'},
}

_SPEAKER_PITCH_SLOTS = (-2, -1, 1, 2)
DIALOGUE_PRE_PAUSE_DEFAULT = 0.08
DIALOGUE_PRE_PAUSE_MAX = 0.25


def _speaker_slot_pref(speaker_key):
    digest = hashlib.sha256(speaker_key.encode('utf-8')).digest()
    return digest[0] % len(_SPEAKER_PITCH_SLOTS)


def build_speaker_offsets(lines):
    """Assign deterministic subtle +/-1..2Hz pitch offsets per distinct non-narrator speaker."""
    offsets = {}
    used = set()
    for ln in lines or ():
        if not isinstance(ln, dict):
            continue
        raw = str(ln.get('speaker') or '').strip()
        key = raw.lower()
        if not key or key == 'narrator' or key in offsets:
            continue
        pref = _speaker_slot_pref(key)
        chosen = None
        for step in range(len(_SPEAKER_PITCH_SLOTS)):
            cand = _SPEAKER_PITCH_SLOTS[(pref + step) % len(_SPEAKER_PITCH_SLOTS)]
            if cand not in used:
                chosen = cand
                used.add(cand)
                break
        if chosen is None:
            chosen = _SPEAKER_PITCH_SLOTS[pref]
        offsets[key] = chosen
    return offsets


def speaker_pitch_offset(speaker, speaker_offsets=None):
    """Return subtle safe per-character pitch nuance (+/-1..2Hz) when speaker != narrator."""
    key = str(speaker or '').strip().lower()
    if not key or key == 'narrator':
        return 0
    if speaker_offsets and key in speaker_offsets:
        return int(speaker_offsets[key])
    return _SPEAKER_PITCH_SLOTS[_speaker_slot_pref(key)]


def _regex_vocal_expression(text, idx=0, total=10):
    """Fallback regex delivery classifier when script lines do not author an explicit emotion."""
    low = text.lower().strip()
    is_q = low.endswith('?')
    is_ex = low.endswith('!')

    if idx == 0 or re.search(r'\b(story (?:one|two|three|four|five|six|seven)|in this (?:town|world|city)|what if|rule one)\b', low):
        return {'expr': 'hook', 'rate_d': +2, 'pitch_d': +3, 'vol_d': +4, 'pre_pause': 0.0, 'q': is_q, 'cadence': 'bright'}
    if re.search(r'\b(wait|suddenly|boom|clang|zap|before she can|out of nowhere|turned|actually|plot twist)\b', low) or (
        total >= 6 and idx >= max(2, total - 3) and re.search(r'\b(then |inside |except |truth|realized|was me|all along|own name|whisper|knocks|stares)\b', low)
    ):
        if re.search(r'\b(scream|chase|bees|siren|alarm|flashes red|sparks|fire|dives|sprint|nine,\s*eight|three,\s*two|countdown|seconds left)\b', low):
            return {'expr': 'panic', 'rate_d': +8, 'pitch_d': +4, 'vol_d': +5, 'pre_pause': 0.04, 'q': is_q, 'cadence': 'brisk_breathy'}
        return {'expr': 'twist', 'rate_d': -6, 'pitch_d': -4, 'vol_d': +2, 'pre_pause': 0.14, 'q': is_q, 'cadence': 'dramatic'}
    if re.search(r'\b(chase|sprints?|racing|panic|scream|alarm|flashes red|angry|furious|stampede|sweat|sparks|fire|dives|nine,\s*eight|three,\s*two|step one|countdown|seconds left)\b', low):
        return {'expr': 'panic', 'rate_d': +8, 'pitch_d': +4, 'vol_d': +5, 'pre_pause': 0.03, 'q': is_q, 'cadence': 'brisk_breathy'}
    if re.search(r'\b(hit zero|solid stone|freeze|frozen|midnight|shadow|clone|whisper|dark|trapped|locked|past due)\b', low):
        return {'expr': 'eerie_deadpan', 'rate_d': -6, 'pitch_d': -5, 'vol_d': 0, 'pre_pause': 0.09, 'q': is_q, 'cadence': 'gentle_warm'}
    if re.search(r'\b(meanwhile|smartly|instead|pretend|billionaire|nobody|so )\b', low):
        return {'expr': 'sarcastic_smug', 'rate_d': +2, 'pitch_d': -1, 'vol_d': +1, 'pre_pause': 0.05, 'q': is_q, 'cadence': 'dry'}
    if re.search(r'\b(hero|gold|emerald|buys the entire|escapes|comment|follow|subscribe|like|part two)\b', low) or is_ex:
        return {'expr': 'win_hyped', 'rate_d': +2, 'pitch_d': +3, 'vol_d': +4, 'pre_pause': 0.04, 'q': is_q, 'cadence': 'bright'}
    return {'expr': 'casual', 'rate_d': +2, 'pitch_d': +1 if is_q else 0, 'vol_d': +1, 'pre_pause': 0.0, 'q': is_q, 'cadence': 'neutral'}


def _classify_vocal_expression(
    text,
    idx=0,
    total=10,
    emotion=None,
    speaker=None,
    prev_speaker=None,
    speaker_offsets=None,
):
    """Map narrative/dialogue line to calibrated vocal delivery.

    Authored ``emotion`` and ``speaker`` in script.json take precedence over
    regex classification; regex guessing runs only when ``emotion`` is omitted.
    """
    is_q = str(text or '').lower().strip().endswith('?')
    emo_key = str(emotion).strip().lower() if emotion is not None else ''
    if emo_key in EMOTION_PROSODY_MAP:
        spec = EMOTION_PROSODY_MAP[emo_key]
        out = {
            'expr': emo_key,
            'rate_d': int(spec['rate_d']),
            'pitch_d': int(spec['pitch_d']) + (1 if is_q and emo_key == 'neutral' else 0),
            'vol_d': int(spec['vol_d']),
            'pre_pause': float(spec['pre_pause']),
            'q': is_q,
            'cadence': spec['cadence'],
            'source': 'script',
        }
    else:
        out = _regex_vocal_expression(str(text or ''), idx=idx, total=total)
        out['source'] = 'regex'

    spk_name = str(speaker or 'narrator').strip() or 'narrator'
    spk_low = spk_name.lower()
    spk_pitch_d = speaker_pitch_offset(spk_low, speaker_offsets=speaker_offsets)
    out['pitch_d'] = int(out['pitch_d']) + int(spk_pitch_d)

    if idx == 0:
        out['pre_pause'] = 0.0
    else:
        prev_low = str(prev_speaker or 'narrator').strip().lower() if prev_speaker is not None else None
        is_dialogue_turn = (spk_low != 'narrator') or (prev_low is not None and prev_low != spk_low)
        if is_dialogue_turn:
            out['pre_pause'] = max(float(out['pre_pause']), DIALOGUE_PRE_PAUSE_DEFAULT)
        out['pre_pause'] = round(max(0.0, min(DIALOGUE_PRE_PAUSE_MAX, float(out['pre_pause']))), 3)

    out['emotion'] = out['expr']
    out['speaker'] = spk_name
    out['speaker_pitch_d'] = int(spk_pitch_d)
    return out


def resolve_line_expression(line, idx=0, total=10, prev_speaker=None, speaker_offsets=None):
    """Extract authored emotion/speaker from a script.json line dict before falling back to regex."""
    if not isinstance(line, dict):
        return _classify_vocal_expression(str(line), idx=idx, total=total)
    return _classify_vocal_expression(
        line.get('text', ''),
        idx=idx,
        total=total,
        emotion=line.get('emotion'),
        speaker=line.get('speaker'),
        prev_speaker=prev_speaker,
        speaker_offsets=speaker_offsets,
    )


def _group_script_lines(script_lines):
    """Group lines into whole sentences, breaking cleanly on forced breaks or speaker/emotion changes."""
    groups, cur = [], []
    total = len(script_lines)
    for i, ln in enumerate(script_lines):
        cur.append(i)
        text = str(ln.get('text', '')).strip()
        ends_sentence = bool(re.search(r'[.?!]["\')]*$', text))
        forced_break = bool(ln.get('break'))
        is_last = (i == total - 1)
        boundary_change = False
        if not is_last:
            nxt = script_lines[i + 1]
            cur_spk = str(ln.get('speaker') or '').strip().lower()
            nxt_spk = str(nxt.get('speaker') or '').strip().lower()
            cur_emo = str(ln.get('emotion') or '').strip().lower()
            nxt_emo = str(nxt.get('emotion') or '').strip().lower()
            if cur_spk != nxt_spk or cur_emo != nxt_emo:
                boundary_change = True
        if ends_sentence or forced_break or boundary_change or is_last:
            groups.append(cur)
            cur = []
    return groups


def _normalize_edge_prosody(voice, rate_pct, pitch_hz, vol_pct=None):
    """Build valid Edge-TTS rate/pitch/volume strings avoiding 0Hz rejections on Multilingual voices.

    Pitch is clamped to [-25, +25] Hz so the viral +18Hz survives intact (the
    previous [-10, +10] Hz clamp truncated it to +10Hz); the Multilingual
    0 Hz -> +1 Hz safe fallback is preserved below.
    """
    r_pct = max(EDGE_RATE_MIN_PCT, min(EDGE_RATE_MAX_PCT, int(rate_pct)))
    p_hz = max(EDGE_PITCH_MIN_HZ, min(EDGE_PITCH_MAX_HZ, int(pitch_hz)))
    if p_hz == 0 and 'multilingual' in str(voice).lower():
        p_hz = 1
    rate_str = f"{r_pct:+d}%"
    pitch_str = f"{p_hz:+d}Hz"
    vol_str = None
    if vol_pct is not None and int(vol_pct) != 0 and 'multilingual' not in str(voice).lower():
        vol_str = f"{max(-20, min(20, int(vol_pct))):+d}%"
    return rate_str, pitch_str, vol_str


def _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, expr_cfg=None, speed=1.15):
    """Effective per-line Edge-TTS prosody: base +/- expressive deltas, clamped sane.

    Effective pitch is capped at VIRAL_SAFE_PITCH_MAX_HZ (+22 Hz) on the high
    side (base +18 Hz + panic/hook +4 Hz lands exactly on the cap) and floored
    at EDGE_PITCH_MIN_HZ (-25 Hz); rate is clamped to [-25%, +40%]. The
    returned speed stays consistent with the *delta-adjusted* rate (existing
    derivation: ``speed * (1 + rate_d/100)``, clamped to [0.85, 1.32]) so the
    Kokoro fallback and Edge rate never disagree about tempo.
    """
    e = expr_cfg or {}
    rate_d, pitch_d = int(e.get('rate_d', 0)), int(e.get('pitch_d', 0))
    rate_pct = max(EDGE_RATE_MIN_PCT, min(EDGE_RATE_MAX_PCT, int(base_rate_pct) + rate_d))
    pitch_hz = max(EDGE_PITCH_MIN_HZ, min(VIRAL_SAFE_PITCH_MAX_HZ, int(base_pitch_hz) + pitch_d))
    if pitch_hz == 0 and 'multilingual' in str(voice).lower():
        pitch_hz = -1 if pitch_d < 0 else 1
    rate_str, pitch_str, vol_str = _normalize_edge_prosody(
        voice, rate_pct, pitch_hz, int(e.get('vol_d', 0)) if e.get('vol_d') else None)
    eff_speed = max(0.85, min(1.32, float(speed) * (1.0 + rate_d / 100.0)))
    return {'rate': rate_str, 'pitch': pitch_str, 'volume': vol_str, 'speed': eff_speed}


effective_line_prosody = _effective_line_prosody


def _float_audio_to_wav_bytes(arr, sr=SR):
    buf = io.BytesIO()
    pcm = (np.clip(np.asarray(arr, dtype=np.float64), -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _wav_bytes_to_float_audio(data):
    if not data or len(data) <= 44:
        return None
    try:
        with wave.open(io.BytesIO(data), 'rb') as wf:
            if wf.getsampwidth() != 2 or wf.getnframes() <= 0:
                return None
            nch = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError, OSError):
        return None
    arr = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr if len(arr) > 0 else None


def _clean_edge_text(text):
    """Sanitize characters (em-dashes/curly quotes) that occasionally cause Bing Edge NoAudioReceived."""
    cleaned = str(text).replace("—", ", ").replace("–", ", ")
    cleaned = cleaned.replace("“", '"').replace("”", '"').replace("’", "'")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


async def _synthesize_edge_async(text, voice, speed=1.0, rate=None, pitch=None, volume=None, is_question=False, sem=None, cadence=None):
    import edge_tts

    r_pct = _parse_pct(rate, int(round((speed - 1.0) * 100))) if rate is not None else int(round((speed - 1.0) * 100))
    p_hz = _parse_pct(pitch, 1 if 'multilingual' in str(voice).lower() else 0) if pitch is not None else (1 if 'multilingual' in str(voice).lower() else 0)
    v_pct = _parse_pct(volume, 0) if volume is not None else None
    rate_str, pitch_str, vol_str = _normalize_edge_prosody(voice, r_pct, p_hz, v_pct)
    safe_rate, safe_pitch, _ = _normalize_edge_prosody(voice, max(-15, min(25, r_pct)), 1 if p_hz >= 0 else -1, None)

    kwargs_candidates = []
    if vol_str:
        kwargs_candidates.append((text, {'rate': rate_str, 'pitch': pitch_str, 'volume': vol_str}))
    kwargs_candidates.append((text, {'rate': rate_str, 'pitch': pitch_str}))
    if (safe_rate, safe_pitch) != (rate_str, pitch_str):
        kwargs_candidates.append((text, {'rate': safe_rate, 'pitch': safe_pitch}))
    cleaned_txt = _clean_edge_text(text)
    kwargs_candidates.append((cleaned_txt, {'rate': '+10%', 'pitch': '+1Hz'}))
    kwargs_candidates.append((cleaned_txt, {'rate': '+8%', 'pitch': '-1Hz'}))

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f_mp3, \
         tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f_wav:
        mp3_path = f_mp3.name
        wav_path = f_wav.name

    async def _attempt_once(txt, kw):
        comm = edge_tts.Communicate(txt, voice, connect_timeout=12, receive_timeout=25, **kw)
        await comm.save(mp3_path)
        return os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100

    try:
        last_err = None
        # Retry across rounds with gentle jittered backoff (clears Bing anti-burst throttling cleanly)
        for attempt in range(5):
            txt, kw = kwargs_candidates[min(attempt, len(kwargs_candidates) - 1)]
            try:
                if sem is not None:
                    async with sem:
                        await asyncio.sleep(random.uniform(0.05, 0.18))
                        ok = await _attempt_once(txt, kw)
                else:
                    ok = await _attempt_once(txt, kw)
                if ok:
                    last_err = None
                    break
            except Exception as e:
                last_err = e
                wait_s = min(6.0, 0.7 * (attempt + 1) + random.uniform(0.15, 0.55))
                await asyncio.sleep(wait_s)
        if last_err is not None or not os.path.exists(mp3_path) or os.path.getsize(mp3_path) <= 100:
            raise last_err or RuntimeError("Edge-TTS produced empty audio")

        await asyncio.to_thread(
            subprocess.run,
            ["ffmpeg", "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        sr, arr = wavfile.read(wav_path)
        arr = trim(arr.astype(np.float64) / 32768.0)
        if is_question:
            arr = _apply_question_inflection(arr, rise_semitones=1.35)
        return _polish_voice(arr, cadence=cadence)
    finally:
        if os.path.exists(mp3_path): os.unlink(mp3_path)
        if os.path.exists(wav_path): os.unlink(wav_path)


def synthesize_edge(text, voice, speed=1.0, rate=None, pitch=None, volume=None, kokoro_voice='am_puck+am_adam', is_question=False):
    try:
        return asyncio.run(_synthesize_edge_async(text, voice, speed=speed, rate=rate, pitch=pitch, volume=volume, is_question=is_question))
    except Exception as err:
        print(f"[voice] Edge-TTS unavailable ({err}). Using expressive Kokoro ({kokoro_voice})...", flush=True)
        k = _get_kokoro()
        vec = _load_kokoro_voice_vec(kokoro_voice)
        k_lang = 'en-gb' if str(kokoro_voice).startswith('b') else 'en-us'
        raw = trim(np.asarray(k.create(text, voice=vec, speed=speed, lang=k_lang)[0], dtype=np.float64))
        if is_question:
            raw = _apply_question_inflection(raw)
        return _polish_voice(raw)


async def _synthesize_edge_batch(jobs, voice, base_rate_pct, base_pitch_hz, speed, kokoro_voice='am_puck+am_adam', max_concurrency=4, cache=None, stats=None):
    """Synthesize all sentence groups concurrently with a single consistent Edge voice (or clean full-track Kokoro offline fallback)."""
    sem = asyncio.Semaphore(max_concurrency)
    cache_keys = {}
    ordered = [None] * len(jobs)
    miss_jobs = []
    cache_hits = 0
    cached_chars = 0
    already_stripped = set()

    for idx, text, expr_cfg in jobs:
        e = expr_cfg or {}
        eff = _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, e, speed)
        emo = str(e.get('emotion') or e.get('expr') or 'neutral').strip().lower() or 'neutral'
        ckey = None
        if cache is not None and _asset_cache is not None and getattr(cache, 'enabled', True):
            ckey = _asset_cache.tts_segment_key(
                voice=voice,
                rate=eff['rate'],
                pitch=eff['pitch'],
                text=text,
                emotion=emo,
            )
            cache_keys[idx] = (ckey, eff, emo)
            cached_bytes = cache.get_bytes(_asset_cache.CATEGORY_TTS_SEGMENTS, ckey)
            if cached_bytes is not None:
                arr = _wav_bytes_to_float_audio(cached_bytes)
                if arr is not None:
                    ordered[idx] = arr
                    cache_hits += 1
                    cached_chars += len(text)
                    already_stripped.add(idx)
                    continue
        miss_jobs.append((idx, text, expr_cfg, eff, ckey, emo))

    if stats is not None:
        stats['cache_hits'] = int(stats.get('cache_hits', 0)) + cache_hits
        stats['cached_chars'] = int(stats.get('cached_chars', 0)) + cached_chars
        stats['already_stripped'] = already_stripped

    if not miss_jobs:
        return ordered

    sig_params = inspect.signature(_synthesize_edge_async).parameters
    accepts_cadence = 'cadence' in sig_params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values()
    )

    async def _run_job(idx, text, expr_cfg, eff):
        e = expr_cfg or {}
        # Per-line prosody: base +/- expressive deltas, pitch clamped to the
        # documented safe max (+22 Hz), rate clamped sane, speed consistent.
        try:
            kwargs = {
                'voice': voice,
                'speed': eff['speed'],
                'rate': eff['rate'],
                'pitch': eff['pitch'],
                'volume': eff['volume'],
                'is_question': bool(e.get('q')),
                'sem': sem,
            }
            if accepts_cadence and e.get('cadence'):
                kwargs['cadence'] = e.get('cadence')
            arr = await _synthesize_edge_async(text, **kwargs)
            return idx, arr, None
        except Exception as err:
            return idx, None, err

    results = await asyncio.gather(*(_run_job(idx, txt, cfg, eff) for idx, txt, cfg, eff, _, _ in miss_jobs))
    miss_by_idx = {idx: (txt, cfg, eff, ckey, emo) for idx, txt, cfg, eff, ckey, emo in miss_jobs}
    failed = []
    for idx, arr, err in results:
        if arr is not None:
            ordered[idx] = arr
            if cache is not None and _asset_cache is not None and getattr(cache, 'enabled', True):
                txt, cfg, eff, ckey, emo = miss_by_idx[idx]
                if ckey:
                    clean_arr = _strip_dead_air_array(arr)
                    ordered[idx] = clean_arr
                    already_stripped.add(idx)
                    cache.put_bytes(
                        _asset_cache.CATEGORY_TTS_SEGMENTS,
                        ckey,
                        _float_audio_to_wav_bytes(clean_arr),
                        ext='.wav',
                        metadata={'voice': voice, 'emotion': emo, 'chars': len(txt), 'already_trimmed': True},
                        overwrite=True,
                    )
        else:
            txt, cfg, eff, ckey, emo = miss_by_idx[idx]
            failed.append((idx, txt, cfg, err))

    # Retry isolated failures one by one after a brief cooldown so we NEVER switch speakers mid-video
    if failed and len(failed) < len(jobs):
        print(f"[voice] Retrying {len(failed)} transient Edge-TTS item(s) with primary voice {voice}...", flush=True)
        await asyncio.sleep(2.5)
        still_failed = []
        for idx, txt, cfg, prev_err in failed:
            e = cfg or {}
            sp = _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, e, speed)['speed']
            try:
                retry_kwargs = {
                    'voice': voice,
                    'speed': sp,
                    'rate': f"{max(-10, min(20, base_rate_pct)):+d}%",
                    'pitch': '+1Hz' if base_pitch_hz >= 0 else '-1Hz',
                    'volume': None,
                    'is_question': bool(e.get('q')),
                    'sem': None,
                }
                if accepts_cadence and e.get('cadence'):
                    retry_kwargs['cadence'] = e.get('cadence')
                arr = await _synthesize_edge_async(_clean_edge_text(txt), **retry_kwargs)
                ordered[idx] = arr
            except Exception as err2:
                still_failed.append((idx, txt, cfg, err2))
        failed = still_failed

    if failed:
        if len(failed) == len(jobs):
            print(f"[voice] Edge-TTS unreachable offline; rendering entire track consistently with Kokoro ({kokoro_voice}).", flush=True)
        else:
            print(f"[voice] Warning: {len(failed)} sentence(s) fell back to Kokoro after repeated Edge failures.", flush=True)
        k = _get_kokoro()
        vec = _load_kokoro_voice_vec(kokoro_voice)
        k_lang = 'en-gb' if str(kokoro_voice).startswith('b') else 'en-us'
        for idx, txt, cfg, _ in failed:
            e = cfg or {}
            sp = _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, e, speed)['speed']
            raw = trim(np.asarray(k.create(txt, voice=vec, speed=sp, lang=k_lang)[0], dtype=np.float64))
            if e.get('q'):
                raw = _apply_question_inflection(raw)
            ordered[idx] = _polish_voice(raw, cadence=e.get('cadence'))

    return ordered


# ---------------------------------------------------------------------------
# Multi-Character, Multi-Provider Synthesis (.env, Gemini TTS, ElevenLabs, GCP)
# ---------------------------------------------------------------------------

GEMINI_DEFAULT_TTS_MODEL = "gemini-2.5-flash-preview-tts"
GEMINI_PREBUILT_VOICES = (
    "Puck", "Charon", "Fenrir", "Orus", "Achird", "Algenib", "Alnilam", "Iapetus",
    "Rasalgethi", "Kore", "Aoede", "Leda", "Zephyr", "Sulafat", "Gacrux", "Callirrhoe",
)
_GEMINI_VOICE_SET = {v.lower(): v for v in GEMINI_PREBUILT_VOICES}

_EDGE_DISTINCT_FALLBACKS = (
    "en-US-AndrewMultilingualNeural",
    "en-US-AvaMultilingualNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-EmmaMultilingualNeural",
    "en-US-ChristopherNeural",
    "en-US-JennyNeural",
    "en-US-GuyNeural",
    "en-US-AriaNeural",
    "en-US-EricNeural",
    "en-GB-SoniaNeural",
    "en-GB-RyanNeural",
    "en-AU-NatashaNeural",
    "en-AU-WilliamMultilingualNeural",
    "en-CA-LiamNeural",
    "en-CA-ClaraNeural",
)

_KOKORO_DISTINCT_FALLBACKS = (
    "am_puck",
    "af_bella",
    "am_michael",
    "af_heart",
    "am_fenrir",
    "bf_emma",
    "am_adam",
    "af_nova",
    "bm_george",
    "af_nicole",
    "am_liam",
    "bf_alice",
    "am_onyx",
    "bm_fable",
)

_GEMINI_EMOTION_PROMPTS = {
    "hook": "energetic, intriguing",
    "curious": "curious, inquisitive",
    "happy": "warm, upbeat",
    "warm": "gentle, warm",
    "sad": "soft, reflective",
    "smug": "playful, dry",
    "determined": "firm, resolute",
    "tense": "tense, measured",
    "scared": "urgent, breathless",
    "panic": "urgent, breathless",
    "twist": "dramatic, surprised",
    "triumph": "bright, triumphant",
    "eerie_deadpan": "calm, eerie deadpan",
    "sarcastic_smug": "dry, sarcastic",
    "win_hyped": "excited, upbeat",
}

_TTS_PROVIDER_ALIASES = {
    "auto": "auto",
    "edge": "edge_tts",
    "edge-tts": "edge_tts",
    "edge_tts": "edge_tts",
    "gemini": "gemini_tts",
    "gemini-tts": "gemini_tts",
    "gemini_tts": "gemini_tts",
    "elevenlabs": "elevenlabs",
    "eleven_labs": "elevenlabs",
    "google_cloud_tts": "google_cloud_tts",
    "google-cloud-tts": "google_cloud_tts",
    "gcp_tts": "google_cloud_tts",
    "kokoro": "kokoro",
    "kokoro_onnx": "kokoro",
}


class ProviderRateLimitError(RuntimeError):
    """Raised when a cloud TTS provider returns HTTP 429 or transient quota throttling."""


def _normalize_provider_name(provider):
    raw = str(provider or "").strip().lower()
    return _TTS_PROVIDER_ALIASES.get(raw, raw or "auto")


def _load_dotenv_if_unset():
    """Load API keys and TTS settings from repo or CWD .env if not already in os.environ."""
    candidates = [
        Path(__file__).resolve().parent.parent / ".env",
        Path.cwd() / ".env",
    ]
    seen = set()
    for env_file in candidates:
        try:
            resolved = str(env_file.resolve())
        except OSError:
            resolved = str(env_file)
        if resolved in seen or not env_file.is_file():
            continue
        seen.add(resolved)
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and not os.environ.get(k):
                    os.environ[k] = v
        except OSError:
            pass


def _resample_to_sr(arr, src_sr, dst_sr=SR):
    if arr is None or len(arr) == 0 or int(src_sr) == int(dst_sr):
        return arr
    src_n = len(arr)
    dst_n = max(1, int(round(src_n * float(dst_sr) / float(src_sr))))
    return np.interp(
        np.linspace(0.0, src_n - 1, dst_n),
        np.arange(src_n, dtype=np.float64),
        arr.astype(np.float64),
    )


def _decode_pcm_l16_or_wav(raw_bytes, mime_type=""):
    """Decode raw L16 PCM or WAV bytes returned by Gemini/Google TTS into 24kHz float64 array."""
    if not raw_bytes:
        return None
    if raw_bytes[:4] == b"RIFF":
        arr = _wav_bytes_to_float_audio(raw_bytes)
        if arr is not None:
            try:
                with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                    src_sr = wf.getframerate()
                arr = _resample_to_sr(arr, src_sr, SR)
            except Exception:
                pass
        return arr
    sample_rate = SR
    m = re.search(r"rate=(\d+)", str(mime_type or ""), re.IGNORECASE)
    if m:
        try:
            sample_rate = max(8000, int(m.group(1)))
        except ValueError:
            sample_rate = SR
    usable = len(raw_bytes) - (len(raw_bytes) % 2)
    if usable <= 0:
        return None
    arr = np.frombuffer(raw_bytes[:usable], dtype="<i2").astype(np.float64) / 32768.0
    if sample_rate != SR:
        arr = _resample_to_sr(arr, sample_rate, SR)
    return arr if len(arr) > 0 else None


def _decode_mp3_bytes_to_float_audio(mp3_bytes):
    """Convert MP3 audio bytes (e.g. ElevenLabs) into 24kHz mono float64 via ffmpeg."""
    if not mp3_bytes or len(mp3_bytes) < 64:
        raise RuntimeError("Empty MP3 audio payload")
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg binary is required to decode MP3 TTS audio")
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f_mp3, \
         tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f_wav:
        mp3_path = f_mp3.name
        wav_path = f_wav.name
    try:
        Path(mp3_path).write_bytes(mp3_bytes)
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        _, arr = wavfile.read(wav_path)
        return arr.astype(np.float64) / 32768.0
    finally:
        if os.path.exists(mp3_path):
            os.unlink(mp3_path)
        if os.path.exists(wav_path):
            os.unlink(wav_path)


def _equalize_turn_rms(arr, target_dbfs=-19.0, max_gain_db=18.0, min_gain_db=-18.0):
    """Balance active speech RMS across speakers/providers to ~ -19 dBFS before concatenation."""
    if arr is None or len(arr) == 0:
        return arr
    x = np.asarray(arr, dtype=np.float64)
    abs_x = np.abs(x)
    peak = float(abs_x.max()) if len(x) else 0.0
    if peak < 1e-6:
        return x
    active = x[abs_x > max(0.005, peak * 0.05)]
    sample_slice = active if len(active) >= 64 else x
    rms = float(np.sqrt(np.mean(sample_slice ** 2) + 1e-12))
    if rms < 1e-6:
        return x
    target_rms = 10.0 ** (float(target_dbfs) / 20.0)
    gain = target_rms / rms
    gain = max(10.0 ** (float(min_gain_db) / 20.0), min(10.0 ** (float(max_gain_db) / 20.0), gain))
    out = x * gain
    out_peak = float(np.abs(out).max())
    if out_peak > 0.91:
        out = out * (0.91 / out_peak)
    return np.clip(out, -0.95, 0.95)


def _build_gemini_delivery_prompt(text, delivery_style="", emotion="neutral", is_question=False):
    """Build gentle delivery direction for Gemini TTS without altering the words spoken."""
    spoken = str(text or "").strip()
    if not spoken:
        return spoken
    emo_key = str(emotion or "neutral").strip().lower()
    style_raw = str(delivery_style or "").strip()
    hints = []
    if style_raw and style_raw.lower() not in ("conversational", "neutral", "default"):
        hints.append(style_raw.replace("_", " ").lower())
    emo_hint = _GEMINI_EMOTION_PROMPTS.get(emo_key)
    if emo_hint and emo_hint not in " ".join(hints):
        hints.append(emo_hint)
    if not hints:
        return spoken
    tone = ", ".join(hints[:2])
    return f"Speak in a {tone} tone: {spoken}"


def _synthesize_gemini_tts(
    text,
    voice_name,
    model=GEMINI_DEFAULT_TTS_MODEL,
    delivery_style="",
    emotion="neutral",
    is_question=False,
    cadence=None,
    timeout=30.0,
):
    """Synthesize speech via Gemini TTS REST API (L16 24kHz PCM -> float64 normalized)."""
    _load_dotenv_if_unset()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    clean_model = str(model or GEMINI_DEFAULT_TTS_MODEL).replace("models/", "").strip() or GEMINI_DEFAULT_TTS_MODEL
    canonical_voice = _GEMINI_VOICE_SET.get(str(voice_name or "").strip().lower(), str(voice_name or "Puck").strip() or "Puck")
    prompt_text = _build_gemini_delivery_prompt(
        text, delivery_style=delivery_style, emotion=emotion, is_question=is_question
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": canonical_voice,
                    }
                }
            },
        },
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        err_body = ""
        try:
            err_body = err.read().decode("utf-8", errors="ignore")[:240]
        except Exception:
            pass
        if err.code == 429:
            raise ProviderRateLimitError(f"Gemini TTS HTTP 429 rate limited: {err_body}") from err
        raise RuntimeError(f"Gemini TTS HTTP {err.code}: {err_body}") from err
    except urllib.error.URLError as err:
        raise RuntimeError(f"Gemini TTS network error: {err.reason}") from err

    inline = None
    for cand in resp_data.get("candidates") or []:
        parts = ((cand.get("content") or {}).get("parts")) or []
        for part in parts:
            idata = part.get("inlineData") or part.get("inline_data")
            if isinstance(idata, dict) and idata.get("data"):
                inline = idata
                break
        if inline:
            break
    if not inline:
        raise RuntimeError("Gemini TTS response contained no inlineData audio")

    raw_bytes = base64.b64decode(inline["data"])
    mime_type = str(inline.get("mimeType") or inline.get("mime_type") or "audio/L16;codec=pcm;rate=24000")
    arr = _decode_pcm_l16_or_wav(raw_bytes, mime_type=mime_type)
    if arr is None or len(arr) < 120:
        raise RuntimeError("Gemini TTS decoded empty audio buffer")
    arr = trim(arr)
    return _polish_voice(arr, cadence=cadence)


def _synthesize_elevenlabs_tts(
    text,
    voice_id,
    model_id="eleven_multilingual_v2",
    stability=0.5,
    similarity_boost=0.75,
    style=0.0,
    is_question=False,
    cadence=None,
    timeout=30.0,
):
    """Synthesize speech via ElevenLabs REST API (MP3 -> ffmpeg 24kHz mono float64)."""
    _load_dotenv_if_unset()
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is not configured")
    vid = str(voice_id or "").strip()
    if not vid:
        raise RuntimeError("ElevenLabs voice_id missing")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}"
    payload = {
        "text": str(text),
        "model_id": str(model_id or "eleven_multilingual_v2"),
        "voice_settings": {
            "stability": float(stability),
            "similarity_boost": float(similarity_boost),
            "style": float(style),
            "use_speaker_boost": True,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            mp3_bytes = resp.read()
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise ProviderRateLimitError(f"ElevenLabs HTTP 429 rate limited") from err
        raise RuntimeError(f"ElevenLabs TTS HTTP {err.code}") from err
    except urllib.error.URLError as err:
        raise RuntimeError(f"ElevenLabs TTS network error: {err.reason}") from err

    arr = trim(_decode_mp3_bytes_to_float_audio(mp3_bytes))
    if len(arr) < 120:
        raise RuntimeError("ElevenLabs TTS decoded empty audio")
    return _polish_voice(arr, cadence=cadence)


def _synthesize_google_cloud_tts(
    text,
    voice_name,
    language_code=None,
    speaking_rate=1.0,
    pitch=0.0,
    is_question=False,
    cadence=None,
    timeout=30.0,
):
    """Synthesize speech via Google Cloud Text-to-Speech API (LINEAR16 24kHz -> float64)."""
    _load_dotenv_if_unset()
    api_key = (os.environ.get("GOOGLE_TTS_API_KEY") or os.environ.get("GOOGLE_CLOUD_TTS_KEY") or "").strip()
    token = os.environ.get("CLOUDSDK_AUTH_ACCESS_TOKEN", "").strip()
    if not api_key and not token:
        raise RuntimeError("GOOGLE_TTS_API_KEY / CLOUDSDK_AUTH_ACCESS_TOKEN is not configured")

    vname = str(voice_name or "en-US-Neural2-J").strip()
    if not language_code:
        parts = vname.split("-")
        language_code = f"{parts[0]}-{parts[1]}" if len(parts) >= 2 else "en-US"

    url = "https://texttospeech.googleapis.com/v1/text:synthesize"
    headers = {"Content-Type": "application/json"}
    if api_key:
        url += f"?key={api_key}"
    elif token:
        headers["Authorization"] = f"Bearer {token}"

    audio_cfg = {
        "audioEncoding": "LINEAR16",
        "sampleRateHertz": SR,
    }
    if "chirp" not in vname.lower() and "journey" not in vname.lower():
        if abs(float(speaking_rate) - 1.0) > 1e-3:
            audio_cfg["speakingRate"] = max(0.5, min(2.0, float(speaking_rate)))
        if abs(float(pitch)) > 1e-3:
            audio_cfg["pitch"] = max(-20.0, min(20.0, float(pitch)))

    payload = {
        "input": {"text": str(text)},
        "voice": {"languageCode": language_code, "name": vname},
        "audioConfig": audio_cfg,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise ProviderRateLimitError("Google Cloud TTS HTTP 429 rate limited") from err
        raise RuntimeError(f"Google Cloud TTS HTTP {err.code}") from err
    except urllib.error.URLError as err:
        raise RuntimeError(f"Google Cloud TTS network error: {err.reason}") from err

    b64 = resp_data.get("audioContent")
    if not b64:
        raise RuntimeError("Google Cloud TTS returned empty audioContent")
    arr = _decode_pcm_l16_or_wav(base64.b64decode(b64), mime_type=f"audio/L16;rate={SR}")
    if arr is None or len(arr) < 120:
        raise RuntimeError("Google Cloud TTS decoded empty audio")
    arr = trim(arr)
    if is_question:
        arr = _apply_question_inflection(arr, rise_semitones=1.1)
    return _polish_voice(arr, cadence=cadence)


def _synthesize_kokoro_sync(text, kokoro_voice="am_puck", speed=1.0, is_question=False, cadence=None):
    k = _get_kokoro()
    vec = _load_kokoro_voice_vec(kokoro_voice)
    k_lang = "en-gb" if str(kokoro_voice).startswith("b") else "en-us"
    raw = trim(np.asarray(k.create(text, voice=vec, speed=speed, lang=k_lang)[0], dtype=np.float64))
    if is_question:
        raw = _apply_question_inflection(raw)
    return _polish_voice(raw, cadence=cadence)


class _AsyncRateLimiter:
    """Async interval pacer enforcing FACELESS_GEMINI_TTS_MAX_RPS."""

    def __init__(self, max_rps):
        rps = float(max_rps or 0.0)
        self._min_interval = (1.0 / rps) if rps > 0 else 0.0
        self._lock = asyncio.Lock()
        self._next_time = 0.0

    async def wait(self):
        if self._min_interval <= 0.0:
            return
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            if now < self._next_time:
                await asyncio.sleep(self._next_time - now)
                now = loop.time()
            self._next_time = max(now, self._next_time) + self._min_interval


def _infer_provider_from_voice_id(voice_id):
    vid = str(voice_id or "").strip()
    if not vid:
        return "edge_tts"
    if vid.lower() in _GEMINI_VOICE_SET:
        return "gemini_tts"
    if vid.startswith(("am_", "af_", "bm_", "bf_")) or "+" in vid:
        return "kokoro"
    if "neural" in vid.lower() or re.match(r"^[a-z]{2}-[A-Z]{2}-", vid):
        if any(tag in vid for tag in ("Chirp", "Studio", "Neural2", "Journey", "Wavenet")):
            return "google_cloud_tts"
        return "edge_tts"
    if len(vid) >= 18 and vid.isalnum():
        return "elevenlabs"
    return "edge_tts"


def _pick_unused_voice(pool, used_ids, seed_key):
    unused = [v for v in pool if v not in used_ids]
    choices = unused if unused else list(pool)
    idx = hashlib.sha256(str(seed_key).encode("utf-8")).digest()[0] % len(choices)
    chosen = choices[idx]
    used_ids.add(chosen)
    return chosen


def _normalize_cast_voice_spec(
    char_id,
    raw_spec,
    used_edge_ids,
    used_kokoro_ids,
    used_gemini_ids,
    default_voice,
    default_rate_pct,
    default_pitch_hz,
    default_kokoro,
    primary_override="auto",
):
    raw = dict(raw_spec) if isinstance(raw_spec, dict) else ({"voice_id": str(raw_spec)} if raw_spec else {})
    cid = str(char_id or "narrator").strip().lower() or "narrator"

    vid = str(raw.get("provider_voice_id") or raw.get("voice_id") or raw.get("voice") or "").strip()
    prov = _normalize_provider_name(raw.get("provider") or raw.get("voice_provider") or "")
    if prov == "auto":
        prov = _infer_provider_from_voice_id(vid) if vid else "edge_tts"
    if not vid:
        vid = default_voice if cid == "narrator" else _pick_unused_voice(_EDGE_DISTINCT_FALLBACKS, used_edge_ids, cid)

    fb_edge = str(raw.get("fallback_voice_id") or "").strip()
    if not fb_edge:
        if prov == "edge_tts" and vid:
            fb_edge = vid
            used_edge_ids.add(fb_edge)
        else:
            fb_edge = _pick_unused_voice(_EDGE_DISTINCT_FALLBACKS, used_edge_ids, f"{cid}:edge")
    else:
        used_edge_ids.add(fb_edge)

    fb_kokoro = str(raw.get("kokoro_fallback_voice") or raw.get("kokoro_voice") or "").strip()
    if not fb_kokoro:
        if prov == "kokoro" and vid:
            fb_kokoro = vid
            used_kokoro_ids.add(fb_kokoro)
        elif cid == "narrator" and default_kokoro:
            fb_kokoro = default_kokoro
            used_kokoro_ids.add(fb_kokoro)
        else:
            fb_kokoro = _pick_unused_voice(_KOKORO_DISTINCT_FALLBACKS, used_kokoro_ids, f"{cid}:kokoro")
    else:
        used_kokoro_ids.add(fb_kokoro)

    gemini_voice = vid if prov == "gemini_tts" else _pick_unused_voice(GEMINI_PREBUILT_VOICES, used_gemini_ids, f"{cid}:gem")
    used_gemini_ids.add(gemini_voice)

    rate_base = raw.get("rate_base_pct")
    if rate_base is None:
        rate_base = raw.get("rate_pct")
    pitch_base = raw.get("pitch_base_hz")
    if pitch_base is None:
        pitch_base = raw.get("pitch_hz")

    # Respect VOICE_PRIMARY_PROVIDER override cleanly without collapsing characters
    ov = _normalize_provider_name(primary_override)
    if ov == "edge_tts":
        prov = "edge_tts"
        vid = fb_edge
    elif ov == "kokoro":
        prov = "kokoro"
        vid = fb_kokoro
    elif ov == "gemini_tts" and os.environ.get("GEMINI_API_KEY", "").strip():
        prov = "gemini_tts"
        vid = gemini_voice
    elif ov in ("elevenlabs", "google_cloud_tts") and prov != ov:
        pass  # Keep per-character IDs unless already mapped to that provider

    if rate_base is None:
        rate_base = int(default_rate_pct) if (cid == "narrator" and vid == default_voice) else 8
    if pitch_base is None:
        pitch_base = int(default_pitch_hz) if (cid == "narrator" and vid == default_voice) else 1

    return {
        "character_id": cid,
        "provider": prov,
        "voice_id": vid,
        "voice_model_id": str(raw.get("voice_model_id") or GEMINI_DEFAULT_TTS_MODEL),
        "rate_base_pct": int(rate_base),
        "pitch_base_hz": int(pitch_base),
        "fallback_provider": "edge_tts",
        "fallback_voice_id": fb_edge,
        "kokoro_fallback_voice": fb_kokoro,
        "delivery_style": str(raw.get("delivery_style") or ""),
        "pronunciation_hints": dict(raw.get("pronunciation_hints") or {}),
    }


def _resolve_cast_voice_map(
    proj_dir,
    script_obj,
    channel_id,
    default_voice,
    default_rate_pct,
    default_pitch_hz,
    default_kokoro,
):
    """Resolve speaker -> voice profile map from script.json, Story Bible, or line annotations.

    Returns None when neither character_voices, story_bible, line-level voice
    assignments, nor VOICE_PRIMARY_PROVIDER override are present (preserving
    legacy single-voice Edge/Kokoro behavior cleanly).
    """
    primary_override = _normalize_provider_name(
        os.environ.get("VOICE_PRIMARY_PROVIDER") or script_obj.get("voice_primary_provider") or "auto"
    )
    script_lines = list(script_obj.get("lines") or [])
    raw_char_voices = script_obj.get("character_voices")
    has_char_voices = isinstance(raw_char_voices, dict) and len(raw_char_voices) > 0
    has_line_voices = any(
        isinstance(ln, dict) and (ln.get("voice_provider") or ln.get("voice_id"))
        for ln in script_lines
    )

    bible = script_obj.get("story_bible") if isinstance(script_obj.get("story_bible"), dict) else None
    bible_path = Path(proj_dir) / "story_bible.json"
    if bible is None and bible_path.is_file():
        try:
            loaded_bible = json.loads(bible_path.read_text(encoding="utf-8"))
            if isinstance(loaded_bible, dict):
                bible = loaded_bible
        except Exception:
            bible = None
    has_story_bible = isinstance(bible, dict) and bool(bible.get("characters"))

    if not has_char_voices and not has_story_bible and not has_line_voices and primary_override == "auto":
        return None

    seed_map = {}
    if has_char_voices:
        for k, v in raw_char_voices.items():
            seed_map[str(k).strip().lower()] = v
    elif has_story_bible and _voice_registry is not None:
        series_id = str(script_obj.get("series_id") or bible.get("series_id") or "")
        reg_db_env = os.environ.get("FACELESS_VOICE_REGISTRY_DB", "").strip()
        reg_db = Path(reg_db_env) if reg_db_env else None
        allow_net = os.environ.get("FACELESS_OFFLINE", "").strip().lower() not in ("1", "true", "yes")
        try:
            assigned = _voice_registry.assign_cast_voices(
                channel_id=str(channel_id or "backpage"),
                series_id=series_id,
                bible=bible,
                db_path=reg_db,
                allow_network=allow_net,
            )
            seed_map.update({str(k).strip().lower(): v for k, v in assigned.items()})
        except Exception as err:
            print(f"[voice] WARNING: voice_registry lookup failed ({err}); falling back to line/curated cast map", flush=True)

    # Also merge any line-level voice_provider / voice_id annotations
    for ln in script_lines:
        if not isinstance(ln, dict):
            continue
        sp = str(ln.get("character_id") or ln.get("speaker") or "narrator").strip().lower() or "narrator"
        if sp not in seed_map:
            entry = {}
            if ln.get("voice_provider"):
                entry["provider"] = ln.get("voice_provider")
            if ln.get("voice_id"):
                entry["voice_id"] = ln.get("voice_id")
            if ln.get("delivery_style"):
                entry["delivery_style"] = ln.get("delivery_style")
            seed_map[sp] = entry

    used_edge_ids = set()
    used_kokoro_ids = set()
    used_gemini_ids = set()
    cast_map = {}

    # Seed used IDs from explicitly provided entries first to prevent collisions
    for sp, spec in seed_map.items():
        if isinstance(spec, dict):
            fb = str(spec.get("fallback_voice_id") or "").strip()
            if fb:
                used_edge_ids.add(fb)
            kf = str(spec.get("kokoro_fallback_voice") or spec.get("kokoro_voice") or "").strip()
            if kf:
                used_kokoro_ids.add(kf)
            pv = str(spec.get("provider_voice_id") or spec.get("voice_id") or "").strip()
            if pv in _GEMINI_VOICE_SET.values():
                used_gemini_ids.add(pv)

    for sp, spec in seed_map.items():
        cast_map[sp] = _normalize_cast_voice_spec(
            sp,
            spec,
            used_edge_ids=used_edge_ids,
            used_kokoro_ids=used_kokoro_ids,
            used_gemini_ids=used_gemini_ids,
            default_voice=default_voice,
            default_rate_pct=default_rate_pct,
            default_pitch_hz=default_pitch_hz,
            default_kokoro=default_kokoro,
            primary_override=primary_override,
        )

    # Ensure every speaker appearing in script_lines has a normalized entry
    for ln in script_lines:
        if not isinstance(ln, dict):
            continue
        sp = str(ln.get("character_id") or ln.get("speaker") or "narrator").strip().lower() or "narrator"
        if sp not in cast_map:
            cast_map[sp] = _normalize_cast_voice_spec(
                sp,
                {},
                used_edge_ids=used_edge_ids,
                used_kokoro_ids=used_kokoro_ids,
                used_gemini_ids=used_gemini_ids,
                default_voice=default_voice,
                default_rate_pct=default_rate_pct,
                default_pitch_hz=default_pitch_hz,
                default_kokoro=default_kokoro,
                primary_override=primary_override,
            )

    return cast_map


def _select_gemini_longform_indices(jobs, max_turns=36):
    """Select key emotional/hero/short turns for Gemini TTS in long-form (>45 groups)."""
    total = len(jobs)
    if total <= 45:
        return set(range(total))
    selected = set()
    scored = []
    for item in jobs:
        idx, text, expr_cfg = item[0], item[1], (item[2] or {})
        emo = str(expr_cfg.get("emotion") or expr_cfg.get("expr") or "neutral").lower()
        spk = str(expr_cfg.get("speaker") or "narrator").lower()
        if idx < 3 or idx >= total - 2:
            selected.add(idx)
            continue
        score = 0
        if emo in ("hook", "twist", "scared", "panic", "triumph"):
            score += 4
        elif emo in ("tense", "sad", "determined"):
            score += 2
        if spk != "narrator":
            score += 2
        if len(str(text)) <= 140:
            score += 1
        if score >= 3:
            scored.append((score, -len(str(text)), idx))
    scored.sort(reverse=True)
    for _, _, idx in scored:
        if len(selected) >= max(5, int(max_turns)):
            break
        selected.add(idx)
    return selected


async def _synthesize_multi_voice_batch(
    jobs,
    base_rate_pct=0,
    base_pitch_hz=0,
    speed=1.0,
    cache=None,
    stats=None,
    gemini_max_concurrency=2,
    edge_max_concurrency=4,
    is_long_form=False,
):
    """Synthesize multi-character turns across Gemini TTS, ElevenLabs, GCP TTS, Edge Neural, and Kokoro.

    Preserves distinct per-character voices on all fallbacks, applies per-turn RMS
    equalization (-19 dBFS) and dead-air stripping, and caches by actual
    (provider, voice_id, rate, pitch, text, emotion).
    """
    _load_dotenv_if_unset()
    ordered = [None] * len(jobs)
    turn_results = {}
    already_stripped = set()

    gemini_rps = float(os.environ.get("FACELESS_GEMINI_TTS_MAX_RPS", "2.0") or "2.0")
    gemini_sem = asyncio.Semaphore(max(1, int(gemini_max_concurrency)))
    gemini_limiter = _AsyncRateLimiter(gemini_rps)
    edge_sem = asyncio.Semaphore(max(1, int(edge_max_concurrency)))
    cloud_sem = asyncio.Semaphore(3)

    longform_max_gem = int(os.environ.get("FACELESS_GEMINI_LONGFORM_MAX_TURNS", "36") or "36")
    gemini_priority_indices = _select_gemini_longform_indices(jobs, max_turns=longform_max_gem)
    gemini_throttled_state = {"tripped": False, "429_count": 0}

    sig_params = inspect.signature(_synthesize_edge_async).parameters
    accepts_cadence = "cadence" in sig_params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values()
    )

    def _job_parts(job):
        if len(job) >= 4:
            return job[0], job[1], job[2] or {}, job[3] or {}
        idx, text, expr_cfg = job[0], job[1], job[2] or {}
        return idx, text, expr_cfg, {
            "character_id": str(expr_cfg.get("speaker") or "narrator").lower(),
            "provider": "edge_tts",
            "voice_id": VIRAL_VOICE,
            "voice_model_id": GEMINI_DEFAULT_TTS_MODEL,
            "rate_base_pct": base_rate_pct,
            "pitch_base_hz": base_pitch_hz,
            "fallback_provider": "edge_tts",
            "fallback_voice_id": VIRAL_VOICE,
            "kokoro_fallback_voice": "am_puck",
            "delivery_style": "",
        }

    def _make_cache_key(prov, vid, eff_rate, eff_pitch, text, emo, delivery_style=""):
        if _asset_cache is None:
            return None
        extra = {"provider": prov}
        if prov == "gemini_tts" and delivery_style:
            extra["delivery_style"] = delivery_style
        return _asset_cache.tts_segment_key(
            voice=vid,
            rate=eff_rate,
            pitch=eff_pitch,
            text=text,
            emotion=emo,
            **extra,
        )

    async def _run_edge_for_spec(text, expr_cfg, voice_id, rate_b, pitch_b):
        eff = _effective_line_prosody(voice_id, rate_b, pitch_b, expr_cfg, speed)
        kwargs = {
            "voice": voice_id,
            "speed": eff["speed"],
            "rate": eff["rate"],
            "pitch": eff["pitch"],
            "volume": eff["volume"],
            "is_question": bool(expr_cfg.get("q")),
            "sem": edge_sem,
        }
        if accepts_cadence and expr_cfg.get("cadence"):
            kwargs["cadence"] = expr_cfg.get("cadence")
        arr = await _synthesize_edge_async(text, **kwargs)
        return arr, eff

    async def _process_one(job):
        idx, text, expr_cfg, vspec = _job_parts(job)
        emo = str(expr_cfg.get("emotion") or expr_cfg.get("expr") or "neutral").strip().lower() or "neutral"
        delivery_style = str(expr_cfg.get("delivery_style") or vspec.get("delivery_style") or "").strip()
        rate_b = int(vspec.get("rate_base_pct", base_rate_pct))
        pitch_b = int(vspec.get("pitch_base_hz", base_pitch_hz))

        target_prov = _normalize_provider_name(vspec.get("provider") or "edge_tts")
        target_vid = str(vspec.get("voice_id") or vspec.get("fallback_voice_id") or VIRAL_VOICE)
        fb_edge_vid = str(vspec.get("fallback_voice_id") or VIRAL_VOICE)
        fb_kokoro_vid = str(vspec.get("kokoro_fallback_voice") or "am_puck")

        # Long-form Gemini quota protection: route non-hero turns directly to distinct Edge voice
        if target_prov == "gemini_tts" and (
            (len(jobs) > 45 and idx not in gemini_priority_indices)
            or gemini_throttled_state["tripped"]
            or not os.environ.get("GEMINI_API_KEY", "").strip()
        ):
            target_prov = "edge_tts"
            target_vid = fb_edge_vid

        # Build candidate attempts in priority order without ever collapsing characters
        attempts = []
        if target_prov == "gemini_tts":
            attempts.append(("gemini_tts", target_vid))
            attempts.append(("edge_tts", fb_edge_vid))
            attempts.append(("kokoro", fb_kokoro_vid))
        elif target_prov == "elevenlabs":
            if os.environ.get("ELEVENLABS_API_KEY", "").strip():
                attempts.append(("elevenlabs", target_vid))
            attempts.append(("edge_tts", fb_edge_vid))
            attempts.append(("kokoro", fb_kokoro_vid))
        elif target_prov == "google_cloud_tts":
            if os.environ.get("GOOGLE_TTS_API_KEY", "").strip() or os.environ.get("CLOUDSDK_AUTH_ACCESS_TOKEN", "").strip():
                attempts.append(("google_cloud_tts", target_vid))
            attempts.append(("edge_tts", fb_edge_vid))
            attempts.append(("kokoro", fb_kokoro_vid))
        elif target_prov == "kokoro":
            attempts.append(("kokoro", target_vid or fb_kokoro_vid))
        else:
            attempts.append(("edge_tts", target_vid))
            attempts.append(("kokoro", fb_kokoro_vid))

        # 1. Check cache across candidate providers before hitting network
        if cache is not None and _asset_cache is not None and getattr(cache, "enabled", True):
            for cand_prov, cand_vid in attempts:
                cand_eff = _effective_line_prosody(cand_vid, rate_b, pitch_b, expr_cfg, speed)
                ckey = _make_cache_key(
                    cand_prov, cand_vid, cand_eff["rate"], cand_eff["pitch"], text, emo,
                    delivery_style=delivery_style,
                )
                if not ckey:
                    continue
                cached_bytes = cache.get_bytes(_asset_cache.CATEGORY_TTS_SEGMENTS, ckey)
                if cached_bytes is not None:
                    arr = _wav_bytes_to_float_audio(cached_bytes)
                    if arr is not None:
                        return idx, arr, cand_prov, cand_vid, True, len(text)

        # 2. Synthesize with graceful per-character fallback chain
        last_err = None
        for cand_prov, cand_vid in attempts:
            if cand_prov == "gemini_tts" and gemini_throttled_state["tripped"]:
                continue
            cand_eff = _effective_line_prosody(cand_vid, rate_b, pitch_b, expr_cfg, speed)
            try:
                if cand_prov == "gemini_tts":
                    async with gemini_sem:
                        await gemini_limiter.wait()
                        arr = await asyncio.to_thread(
                            _synthesize_gemini_tts,
                            text,
                            cand_vid,
                            model=str(vspec.get("voice_model_id") or GEMINI_DEFAULT_TTS_MODEL),
                            delivery_style=delivery_style,
                            emotion=emo,
                            is_question=bool(expr_cfg.get("q")),
                            cadence=expr_cfg.get("cadence"),
                        )
                elif cand_prov == "elevenlabs":
                    async with cloud_sem:
                        arr = await asyncio.to_thread(
                            _synthesize_elevenlabs_tts,
                            text,
                            cand_vid,
                            model_id=str(vspec.get("voice_model_id") or "eleven_multilingual_v2"),
                            is_question=bool(expr_cfg.get("q")),
                            cadence=expr_cfg.get("cadence"),
                        )
                elif cand_prov == "google_cloud_tts":
                    async with cloud_sem:
                        arr = await asyncio.to_thread(
                            _synthesize_google_cloud_tts,
                            text,
                            cand_vid,
                            speaking_rate=cand_eff["speed"],
                            is_question=bool(expr_cfg.get("q")),
                            cadence=expr_cfg.get("cadence"),
                        )
                elif cand_prov == "edge_tts":
                    arr, cand_eff = await _run_edge_for_spec(text, expr_cfg, cand_vid, rate_b, pitch_b)
                elif cand_prov == "kokoro":
                    arr = await asyncio.to_thread(
                        _synthesize_kokoro_sync,
                        text,
                        cand_vid,
                        speed=cand_eff["speed"],
                        is_question=bool(expr_cfg.get("q")),
                        cadence=expr_cfg.get("cadence"),
                    )
                else:
                    raise RuntimeError(f"Unsupported TTS provider: {cand_prov}")

                clean_arr = _strip_dead_air_array(arr)
                clean_arr = _equalize_turn_rms(clean_arr, target_dbfs=-19.0)
                if cache is not None and _asset_cache is not None and getattr(cache, "enabled", True):
                    ckey = _make_cache_key(
                        cand_prov, cand_vid, cand_eff["rate"], cand_eff["pitch"], text, emo,
                        delivery_style=delivery_style,
                    )
                    if ckey:
                        cache.put_bytes(
                            _asset_cache.CATEGORY_TTS_SEGMENTS,
                            ckey,
                            _float_audio_to_wav_bytes(clean_arr),
                            ext=".wav",
                            metadata={
                                "provider": cand_prov,
                                "voice": cand_vid,
                                "emotion": emo,
                                "chars": len(text),
                                "already_trimmed": True,
                            },
                            overwrite=True,
                        )
                return idx, clean_arr, cand_prov, cand_vid, False, len(text)
            except ProviderRateLimitError as rle:
                last_err = rle
                if cand_prov == "gemini_tts":
                    gemini_throttled_state["429_count"] += 1
                    gemini_throttled_state["tripped"] = True
                    print(f"[voice] Gemini TTS rate limited on group {idx}; falling back to {fb_edge_vid}: {rle}", flush=True)
            except Exception as err:
                last_err = err
                print(f"[voice] {cand_prov} ({cand_vid}) failed on group {idx}: {err}; trying next character fallback", flush=True)

        raise RuntimeError(f"All TTS providers failed for group {idx}: {last_err}")

    results = list(await asyncio.gather(*(_process_one(job) for job in jobs)))

    # Guarantee 100% single-voice consistency per character across the entire episode
    voices_seen_by_spk = {}
    for pos, (idx, arr, used_prov, used_vid, is_hit, n_chars) in enumerate(results):
        _, _, expr_cfg, vspec = _job_parts(jobs[idx])
        spk = str(vspec.get("character_id") or expr_cfg.get("speaker") or "narrator").lower()
        voices_seen_by_spk.setdefault(spk, set()).add((used_prov, used_vid))

    inconsistent_spks = {spk for spk, vset in voices_seen_by_spk.items() if len(vset) > 1}
    if inconsistent_spks:
        for spk in sorted(inconsistent_spks):
            spk_positions = [
                pos for pos, (idx, _, _, _, _, _) in enumerate(results)
                if str((_job_parts(jobs[idx])[3]).get("character_id") or (_job_parts(jobs[idx])[2]).get("speaker") or "narrator").lower() == spk
            ]
            # First try keeping all turns of `spk` on Edge-TTS fallback; if any turn requires Kokoro, unify ALL turns onto Kokoro
            _, _, _, first_vspec = _job_parts(jobs[results[spk_positions[0]][0]])
            target_fb_vid = str(first_vspec.get("fallback_voice_id") or VIRAL_VOICE)
            target_kokoro_vid = str(first_vspec.get("kokoro_fallback_voice") or "am_puck")
            use_kokoro_for_all = False
            temp_updates = {}
            for pos in spk_positions:
                idx, arr, used_prov, used_vid, is_hit, n_chars = results[pos]
                _, j_text, expr_cfg, vspec = _job_parts(jobs[idx])
                if used_prov == "edge_tts" and used_vid == target_fb_vid:
                    continue
                rate_b = int(vspec.get("rate_base_pct", base_rate_pct))
                pitch_b = int(vspec.get("pitch_base_hz", base_pitch_hz))
                try:
                    fb_arr, _ = await _run_edge_for_spec(j_text, expr_cfg, target_fb_vid, rate_b, pitch_b)
                    fb_arr = _equalize_turn_rms(_strip_dead_air_array(fb_arr), target_dbfs=-19.0)
                    temp_updates[pos] = (idx, fb_arr, "edge_tts", target_fb_vid, False, len(j_text))
                except Exception:
                    use_kokoro_for_all = True
                    break

            if use_kokoro_for_all:
                for pos in spk_positions:
                    idx, arr, used_prov, used_vid, is_hit, n_chars = results[pos]
                    _, j_text, expr_cfg, _ = _job_parts(jobs[idx])
                    if used_prov == "kokoro" and used_vid == target_kokoro_vid:
                        continue
                    fb_arr = await asyncio.to_thread(
                        _synthesize_kokoro_sync, j_text, target_kokoro_vid, speed=speed, is_question=bool(expr_cfg.get("q"))
                    )
                    fb_arr = _equalize_turn_rms(_strip_dead_air_array(fb_arr), target_dbfs=-19.0)
                    results[pos] = (idx, fb_arr, "kokoro", target_kokoro_vid, False, len(j_text))
            else:
                for pos, val in temp_updates.items():
                    results[pos] = val

    cache_hits = 0
    cached_chars = 0
    provider_breakdown = {}
    speaker_voices = {}

    for idx, arr, used_prov, used_vid, is_hit, n_chars in results:
        ordered[idx] = arr
        already_stripped.add(idx)
        turn_results[idx] = {
            "provider": used_prov,
            "voice_id": used_vid,
            "cache_hit": bool(is_hit),
            "chars": int(n_chars),
        }
        if is_hit:
            cache_hits += 1
            cached_chars += int(n_chars)

        pb = provider_breakdown.setdefault(
            used_prov,
            {"segments": 0, "chars": 0, "uncached_chars": 0, "cache_hits": 0, "estimated_usd": 0.0},
        )
        pb["segments"] += 1
        pb["chars"] += int(n_chars)
        if is_hit:
            pb["cache_hits"] += 1
        else:
            pb["uncached_chars"] += int(n_chars)

        _, _, expr_cfg, vspec = _job_parts(jobs[idx])
        spk = str(vspec.get("character_id") or expr_cfg.get("speaker") or "narrator").lower()
        sv = speaker_voices.setdefault(
            spk,
            {
                "provider": used_prov,
                "voice_id": used_vid,
                "fallback_provider": vspec.get("fallback_provider", "edge_tts"),
                "fallback_voice_id": vspec.get("fallback_voice_id", ""),
                "kokoro_fallback_voice": vspec.get("kokoro_fallback_voice", ""),
                "segments": 0,
                "chars": 0,
            },
        )
        sv["segments"] += 1
        sv["chars"] += int(n_chars)

    if stats is not None:
        stats["cache_hits"] = int(stats.get("cache_hits", 0)) + cache_hits
        stats["cached_chars"] = int(stats.get("cached_chars", 0)) + cached_chars
        stats["already_stripped"] = already_stripped
        stats["turn_results"] = turn_results
        stats["provider_breakdown"] = provider_breakdown
        stats["speaker_voices"] = speaker_voices

    return ordered


def resolve_voice_config(channel_id=None, fmt="short", style=None, requested_voice=None, requested_rate=None, requested_pitch=None, requested_speed=None, channel_config=None):
    """Resolve the voice profile based on channel, format (short/long), and visual style.

    Viral profile takes precedence for BOTH channels and BOTH formats.
    Precedence (highest first, per dimension):
      1. Explicit ``requested_voice`` / ``requested_rate`` / ``requested_pitch``
         / ``requested_speed`` arguments.
      2. VIRAL defaults: VIRAL_VOICE (en-US-ChristopherNeural), VIRAL_RATE
         (+15%), VIRAL_PITCH (+18Hz), speed 1.15 (consistent with +15%).
      3. Legacy channel_config values (``shorts_voice``/``long_voice`` etc.,
         which still carry the old Andrew/Guy voices) and the historical
         per-channel defaults described below -- only reached if a VIRAL_*
         constant were ever emptied; the viral overlay below supersedes them.
    The per-channel branches below compute that legacy tier; the viral
    overlay and then the explicit requested_* overrides are applied after.

    Legacy profiles (superseded by the viral overlay above):
    1. The Back Page (backpage / @onthebackpage) — Long-Form (--format long):
       - Default voice: en-US-AndrewMultilingualNeural with rate="-4%" (0.96x) and pitch="-1Hz"
         (warm, authoritative global documentary narrator).
       - Style override: When block-story is active, switch to en-US-BrianMultilingualNeural with
         rate="+2%" and pitch="-2Hz" to match the calm, deadpan "In This Town" storytelling voice.
    2. The Prompt & Logic Lab (promptlogic / @promptlogiclab) — Long-Form (--format long):
       - en-US-BrianMultilingualNeural with rate="-3%" (0.97x) and pitch="+0Hz"
         (smooth, conversational podcast-host delivery for deep dives).
    3. Shorts (--format short):
       - The Back Page (backpage / @onthebackpage):
         en-US-BrianMultilingualNeural with rate="+3%" (1.03x) and pitch="-1Hz"
         (crisp, deadpan "In This Town" / viral storytelling cadence tailored for global US/UK/CA/AU Shorts feeds).
       - The Prompt & Logic Lab (promptlogic / @promptlogiclab):
         en-US-GuyNeural with rate="+4%" (1.04x) and pitch="+0Hz"
         (fast, energetic, crystal-clear tech & finance delivery).
    """
    if channel_config and isinstance(channel_config, dict):
        cid = channel_config.get("id", channel_id or "").lower()
    else:
        cid = (channel_id or "").lower()

    is_long = (fmt or "").lower() == "long"

    if is_long:
        if cid in ("backpage", "onthebackpage"):
            if style == "block-story":
                voice = (channel_config.get("long_voice") if channel_config else None) or "en-US-AndrewMultilingualNeural"
                rate = (channel_config.get("long_rate") if channel_config else None) or "+10%"
                pitch = (channel_config.get("long_pitch") if channel_config else None) or "+1Hz"
                speed = (channel_config.get("long_voice_speed") if channel_config else None) or 1.10
                kokoro_voice = "am_puck+am_adam"
                desc = "expressive 'In This Town' viral storytelling narrator (@Gneef / @therealkai37 cadence)"
            else:
                voice = "en-US-AndrewMultilingualNeural"
                rate = "-4%"
                pitch = "-1Hz"
                speed = 0.96
                kokoro_voice = "am_michael"
                desc = "warm, authoritative global documentary narrator"
        elif cid in ("promptlogic", "promptlogiclab"):
            if style == "block-story":
                voice = (channel_config.get("long_voice") if channel_config else None) or "en-US-GuyNeural"
                rate = (channel_config.get("long_rate") if channel_config else None) or "+11%"
                pitch = (channel_config.get("long_pitch") if channel_config else None) or "+2Hz"
                speed = (channel_config.get("long_voice_speed") if channel_config else None) or 1.11
                kokoro_voice = "am_puck+am_liam"
                desc = "bright, animated surreal simulation storyteller"
            else:
                voice = (channel_config.get("long_voice") if channel_config else None) or "en-US-GuyNeural"
                rate = (channel_config.get("long_rate") if channel_config else None) or "+3%"
                pitch = (channel_config.get("long_pitch") if channel_config else None) or "+2Hz"
                speed = (channel_config.get("long_voice_speed") if channel_config else None) or 1.03
                kokoro_voice = "am_michael"
                desc = "bright, lively, energetic tech & finance explainer delivery (Long-Form)"
        else:
            voice = requested_voice or "en-US-AndrewMultilingualNeural"
            rate = "+8%"
            pitch = "+0Hz"
            speed = 1.08
            kokoro_voice = "am_puck+am_adam"
            desc = "default long-form voice"
    else:
        # Shorts (--format short)
        if cid in ("backpage", "onthebackpage"):
            voice = (channel_config.get("shorts_voice") if channel_config else None) or "en-US-AndrewMultilingualNeural"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+15%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "+1Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.15
            kokoro_voice = "am_puck+am_adam"
            desc = "snappy expressive 'In This Town' viral Shorts storyteller (@Gneef / @therealkai37 style)"
        elif cid in ("promptlogic", "promptlogiclab"):
            voice = (channel_config.get("shorts_voice") if channel_config else None) or "en-US-GuyNeural"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+15%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "+2Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.15
            kokoro_voice = "am_puck+am_liam"
            desc = "bright, animated sci-fi/simulation viral Shorts storyteller"
        else:
            voice = (channel_config.get("shorts_voice") if channel_config else None) or requested_voice or "en-US-AndrewMultilingualNeural"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+15%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "+1Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.15
            kokoro_voice = "am_puck+am_adam"
            desc = "default storyteller"

    # Viral overlay (tier 2): BOTH channels, BOTH formats. Supersedes every
    # legacy branch value above, including channel_config shorts_*/long_*
    # Andrew/Guy values. ``VIRAL_* or legacy`` keeps the legacy tier as the
    # documented fallback if a viral constant is ever emptied.
    voice = VIRAL_VOICE or voice
    rate = VIRAL_RATE or rate
    pitch = VIRAL_PITCH or pitch
    if requested_rate is None and requested_speed is None:
        speed = VIRAL_SPEED  # 1.15, exactly consistent with VIRAL_RATE +15%
    desc = f"viral {VIRAL_VOICE} narrator (rate {VIRAL_RATE}, pitch {VIRAL_PITCH}); legacy profile: {desc}"

    # Explicit overrides (tier 1) win per-dimension over the viral defaults.
    if requested_voice:
        voice = requested_voice
    if requested_rate:
        rate = requested_rate
        if requested_speed is None:
            # Keep speed consistent with the requested rate (+15% -> 1.15).
            speed = round(1.0 + _parse_pct(requested_rate, _parse_pct(VIRAL_RATE, 15)) / 100.0, 4)
    if requested_pitch:
        pitch = requested_pitch
    if requested_speed is not None:
        speed = requested_speed

    return {
        "voice": voice,
        "rate": rate,
        "pitch": pitch,
        "speed": speed,
        "kokoro_voice": kokoro_voice,
        "description": desc,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project', nargs='?'); ap.add_argument('--list', action='store_true'); ap.add_argument('--download', action='store_true')
    ap.add_argument('--voice'); ap.add_argument('--speed', type=float)
    ap.add_argument('--rate'); ap.add_argument('--pitch')
    ap.add_argument('--no-cache', action='store_true', help='Disable reusable TTS segment caching for this run')
    a = ap.parse_args()
    if a.list:
        for k, v in GOOD.items(): print(f'{k:12s} {v}')
        print(f'{"en-US-BrianMultilingualNeural":30s} MS Edge Neural, Crisp Deadpan Storyteller (The Back Page Shorts; Long-Form Block-Story / Prompt Logic Long-Form)')
        print(f'{"en-US-GuyNeural":30s} MS Edge Neural, Fast Energetic Tech Male (Prompt & Logic Lab Shorts)')
        print(f'{"en-US-AndrewMultilingualNeural":30s} MS Edge Neural, Warm Authoritative Documentary (The Back Page Long-Form)')
        print(f'{VIRAL_VOICE:30s} MS Edge Neural, Viral narrator rate {VIRAL_RATE} pitch {VIRAL_PITCH} (default: both channels, short + long)')
        return
    if a.download:
        ensure_models()
        return
    if not a.project: ap.error('project folder missing')
    _load_dotenv_if_unset()
    P = Path(a.project); S = json.loads((P / 'script.json').read_text())

    cid = S.get('channel') or S.get('channel_id')
    fmt = S.get('format') or ('long' if S.get('aspect') == '16:9' else 'short')
    style = S.get('style')

    voice = a.voice or S.get('voice')
    speed = a.speed if a.speed is not None else S.get('speed')
    rate = a.rate or S.get('rate')
    pitch = a.pitch or S.get('pitch')

    kokoro_fb = 'am_puck'
    if not voice or (cid and not a.voice):
        vcfg = resolve_voice_config(channel_id=cid, fmt=fmt, style=style, requested_voice=voice, requested_rate=rate, requested_pitch=pitch, requested_speed=speed)
        voice = vcfg["voice"]
        kokoro_fb = vcfg.get("kokoro_voice", "am_puck")
        if rate is None: rate = vcfg["rate"]
        if pitch is None: pitch = vcfg["pitch"]
        if speed is None: speed = vcfg["speed"]

    if speed is None:
        speed = 1.0

    base_rate_pct = _parse_pct(rate, int(round((speed - 1.0) * 100)))
    base_pitch_hz = _parse_pct(pitch, 0)
    explicit_voice_expr = S.get('voice_expressions')
    expressive = (style == 'block-story' or not style) if explicit_voice_expr is None else bool(explicit_voice_expr)
    is_edge = ('neural' in voice.lower() or voice.startswith('en-'))

    script_lines = S['lines']
    groups = _group_script_lines(script_lines)
    total_lines = len(script_lines)
    speaker_offsets = build_speaker_offsets(script_lines)
    group_texts = [' '.join(script_lines[i]['text'] for i in g) for g in groups]

    group_exprs = []
    prev_speaker = None
    for idx, g in enumerate(groups):
        first_ln = script_lines[g[0]]
        grp_txt = group_texts[idx]
        authored_emotion = first_ln.get('emotion')
        authored_speaker = first_ln.get('speaker')
        if explicit_voice_expr is False:
            cfg = {
                'expr': 'neutral',
                'emotion': 'neutral',
                'speaker': str(authored_speaker or 'narrator').strip() or 'narrator',
                'speaker_pitch_d': 0,
                'rate_d': 0,
                'pitch_d': 0,
                'vol_d': 0,
                'pre_pause': 0.0,
                'q': grp_txt.strip().endswith('?'),
                'cadence': 'neutral',
                'source': 'disabled',
            }
        elif authored_emotion is not None or authored_speaker is not None or expressive:
            cfg = _classify_vocal_expression(
                grp_txt,
                idx=g[0],
                total=total_lines,
                emotion=authored_emotion,
                speaker=authored_speaker,
                prev_speaker=prev_speaker,
                speaker_offsets=speaker_offsets,
            )
        else:
            cfg = {
                'expr': 'neutral',
                'emotion': 'neutral',
                'speaker': 'narrator',
                'speaker_pitch_d': 0,
                'rate_d': 0,
                'pitch_d': 0,
                'vol_d': 0,
                'pre_pause': 0.0,
                'q': grp_txt.strip().endswith('?'),
                'cadence': 'neutral',
                'source': 'flat',
            }
        if first_ln.get('delivery_style'):
            cfg['delivery_style'] = str(first_ln.get('delivery_style'))
        group_exprs.append(cfg)
        prev_speaker = cfg.get('speaker', 'narrator')

    use_cache = (
        not a.no_cache
        and bool(S.get('use_cache', True))
        and _asset_cache is not None
        and _asset_cache.is_cache_enabled()
    )
    cache = _asset_cache.AssetCache() if use_cache else None
    batch_stats = {'cache_hits': 0, 'cached_chars': 0, 'already_stripped': set()}

    cast_voice_map = None if a.voice else _resolve_cast_voice_map(
        P, S, cid, voice, base_rate_pct, base_pitch_hz, kokoro_fb
    )
    k = None
    vec = None
    lang = 'en-gb' if voice.startswith('b') else 'en-us'

    if cast_voice_map is not None:
        multi_jobs = []
        for idx, g in enumerate(groups):
            first_ln = script_lines[g[0]]
            spk_key = str(
                first_ln.get('character_id')
                or group_exprs[idx].get('speaker')
                or first_ln.get('speaker')
                or 'narrator'
            ).strip().lower() or 'narrator'
            vspec = cast_voice_map.get(spk_key) or cast_voice_map.get('narrator') or {
                'character_id': spk_key,
                'provider': 'edge_tts' if is_edge else 'kokoro',
                'voice_id': voice,
                'rate_base_pct': base_rate_pct,
                'pitch_base_hz': base_pitch_hz,
                'fallback_provider': 'edge_tts',
                'fallback_voice_id': voice,
                'kokoro_fallback_voice': kokoro_fb,
            }
            multi_jobs.append((idx, group_texts[idx], group_exprs[idx], vspec))
        group_audio = asyncio.run(
            _synthesize_multi_voice_batch(
                multi_jobs,
                base_rate_pct=base_rate_pct,
                base_pitch_hz=base_pitch_hz,
                speed=speed,
                cache=cache,
                stats=batch_stats,
                gemini_max_concurrency=2,
                edge_max_concurrency=4,
                is_long_form=(str(fmt or '').lower() == 'long'),
            )
        )
    elif is_edge:
        batch_jobs = [(idx, group_texts[idx], group_exprs[idx]) for idx in range(len(groups))]
        group_audio = asyncio.run(
            _synthesize_edge_batch(
                batch_jobs,
                voice,
                base_rate_pct,
                base_pitch_hz,
                speed,
                kokoro_voice=kokoro_fb,
                max_concurrency=4,
                cache=cache,
                stats=batch_stats,
            )
        )
    else:
        group_audio = []
        for idx, grp_text in enumerate(group_texts):
            e = group_exprs[idx]
            eff = _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, e, speed)
            emo = str(e.get('emotion') or e.get('expr') or 'neutral').strip().lower() or 'neutral'
            ckey = None
            arr = None
            if cache is not None and _asset_cache is not None:
                ckey = _asset_cache.tts_segment_key(
                    voice=voice,
                    rate=eff['rate'],
                    pitch=eff['pitch'],
                    text=grp_text,
                    emotion=emo,
                )
                cached_bytes = cache.get_bytes(_asset_cache.CATEGORY_TTS_SEGMENTS, ckey)
                if cached_bytes is not None:
                    arr = _wav_bytes_to_float_audio(cached_bytes)
                    if arr is not None:
                        batch_stats['cache_hits'] += 1
                        batch_stats['cached_chars'] += len(grp_text)
                        batch_stats['already_stripped'].add(idx)
            if arr is None:
                if k is None:
                    k = _get_kokoro()
                    vec = _load_kokoro_voice_vec(voice)
                sp = eff['speed']
                raw = trim(np.asarray(k.create(grp_text, voice=vec, speed=sp, lang=lang)[0], dtype=np.float64))
                if e.get('q'):
                    raw = _apply_question_inflection(raw)
                arr = _strip_dead_air_array(_polish_voice(raw, cadence=e.get('cadence')))
                batch_stats['already_stripped'].add(idx)
                if cache is not None and _asset_cache is not None and ckey:
                    cache.put_bytes(
                        _asset_cache.CATEGORY_TTS_SEGMENTS,
                        ckey,
                        _float_audio_to_wav_bytes(arr),
                        ext='.wav',
                        metadata={'voice': voice, 'emotion': emo, 'chars': len(grp_text), 'already_trimmed': True},
                        overwrite=True,
                    )
            group_audio.append(arr)

    # Strip dead air from each sentence-group BEFORE any line timing is
    # measured, so data/lines.json stays exact on the trimmed audio. Segments
    # loaded from cache or already stripped prior to caching are skipped.
    already_stripped = batch_stats.get('already_stripped') or set()
    group_audio = [
        _equalize_turn_rms(x if (idx in already_stripped or x is None) else _strip_dead_air_array(x))
        for idx, x in enumerate(group_audio)
    ]

    turn_results = batch_stats.get('turn_results') or {}
    out = [np.zeros(int(S.get('lead', 0.4) * SR))]; t = len(out[0]) / SR; lines = [None] * len(script_lines)
    for idx, g in enumerate(groups):
        expr_cfg = group_exprs[idx]
        t_res = turn_results.get(idx) or {
            'provider': 'edge_tts' if is_edge else 'kokoro',
            'voice_id': voice,
            'cache_hit': False,
            'chars': len(group_texts[idx]),
        }
        used_provider = t_res['provider']
        used_voice_id = t_res['voice_id']

        if expr_cfg['pre_pause'] > 0 and g[0] > 0:
            pause_arr = np.zeros(int(expr_cfg['pre_pause'] * SR))
            out.append(pause_arr)
            t += len(pause_arr) / SR
        x = group_audio[idx]
        cuts = [0.0]
        if len(g) > 1:                                    # find each cut inside the sentence
            if used_provider != 'kokoro':
                lens = np.array([max(1.0, float(len(script_lines[i]['text'].split()))) for i in g], dtype=float)
            else:
                e = expr_cfg
                sp = _effective_line_prosody(used_voice_id, base_rate_pct, base_pitch_hz, e, speed)['speed']
                if k is None:
                    k = _get_kokoro()
                k_vec = _load_kokoro_voice_vec(used_voice_id)
                k_lang = 'en-gb' if str(used_voice_id).startswith('b') else 'en-us'
                lens = np.array([len(trim(np.asarray(k.create(script_lines[i]['text'], voice=k_vec, speed=sp, lang=k_lang)[0], dtype=np.float64))) for i in g], dtype=float)
            pauses = silences(x)
            for c in np.cumsum(lens)[:-1] / lens.sum() * len(x) / SR:
                near = [p for p in pauses if abs((p[0] + p[1]) / 2 - c) < 0.4]
                if near: p = min(near, key=lambda p: abs((p[0] + p[1]) / 2 - c)); cuts.append((p[0], p[1]))
                else: cuts.append((c, c))
        n = len(x) / SR
        for j, i in enumerate(g):
            a = 0.0 if j == 0 else cuts[j][1]; b = n if j == len(g) - 1 else cuts[j + 1][0]
            ln_raw = script_lines[i]
            spk_name = str(ln_raw.get('speaker') or expr_cfg.get('speaker') or 'narrator')
            char_id = str(ln_raw.get('character_id') or spk_name).strip().lower() or 'narrator'
            line_type = str(ln_raw.get('line_type') or ('dialogue' if char_id != 'narrator' else 'narration'))
            scene_id = str(ln_raw.get('scene_id') or 'scene_001')
            lines[i] = {
                'i': i,
                'text': ln_raw['text'],
                'start': round(t + a, 3),
                'end': round(t + b, 3),
                'expr': expr_cfg['expr'],
                'emotion': expr_cfg.get('emotion', expr_cfg['expr']),
                'speaker': spk_name,
                'character_id': char_id,
                'voice_provider': used_provider,
                'voice_id': used_voice_id,
                'line_type': line_type,
                'scene_id': scene_id,
            }
            print(f'{i:2d} {lines[i]["start"]:6.2f}-{lines[i]["end"]:6.2f} [{expr_cfg["expr"]:13s}] ({used_provider}:{used_voice_id}) {ln_raw["text"]}', flush=True)
        gap = np.zeros(int(float(script_lines[g[-1]].get('gap', S.get('gap', 0.3))) * SR))
        out += [x, gap]; t += (len(x) + len(gap)) / SR
    outro = np.zeros(int(float(S.get('outro', 0.9)) * SR)); out.append(outro)
    y = np.concatenate(out); y = y / (np.abs(y).max() + 1e-9) * 0.9
    (P / 'data').mkdir(exist_ok=True)
    wavfile.write(P / 'data/narration.wav', SR, (y * 32767).astype(np.int16))
    dur = len(y) / SR
    rate_desc = rate or f"{int(round((speed - 1.0) * 100)):+d}%"
    pitch_desc = pitch or "+0Hz"

    provider_breakdown = dict(batch_stats.get('provider_breakdown') or {})
    speaker_voices = dict(batch_stats.get('speaker_voices') or {})
    if not provider_breakdown:
        single_prov = 'edge_tts' if is_edge else 'kokoro'
        total_c = sum(len(txt) for txt in group_texts)
        chits = min(len(groups), int(batch_stats.get('cache_hits', 0)))
        cchars = min(total_c, int(batch_stats.get('cached_chars', 0)))
        provider_breakdown[single_prov] = {
            'segments': len(groups),
            'chars': total_c,
            'uncached_chars': max(0, total_c - cchars),
            'cache_hits': chits,
            'estimated_usd': 0.0,
        }
    if not speaker_voices:
        for idx, g in enumerate(groups):
            ln_raw = script_lines[g[0]]
            spk = str(ln_raw.get('character_id') or group_exprs[idx].get('speaker') or 'narrator').strip().lower() or 'narrator'
            sv = speaker_voices.setdefault(
                spk,
                {
                    'provider': 'edge_tts' if is_edge else 'kokoro',
                    'voice_id': voice,
                    'fallback_provider': 'edge_tts',
                    'fallback_voice_id': voice,
                    'kokoro_fallback_voice': kokoro_fb,
                    'segments': 0,
                    'chars': 0,
                },
            )
            sv['segments'] += 1
            sv['chars'] += len(group_texts[idx])

    lines_payload = {
        'duration': round(dur, 3),
        'voice': voice,
        'speed': speed,
        'rate': rate_desc,
        'pitch': pitch_desc,
        'speaker_voices': speaker_voices,
        'lines': lines,
    }
    (P / 'data/lines.json').write_text(json.dumps(lines_payload, indent=1))

    total_chars = sum(len(txt) for txt in group_texts)
    cache_hits = min(len(groups), int(batch_stats.get('cache_hits', 0)))
    cached_chars = min(total_chars, int(batch_stats.get('cached_chars', 0)))
    uncached_chars = max(0, total_chars - cached_chars)
    env_cost_per_1m = float(os.environ.get('FACELESS_TTS_COST_PER_1M_CHARS', '0') or 0.0)
    estimated_tts_usd = 0.0
    for prov_name, pdata in provider_breakdown.items():
        unch = int(pdata.get('uncached_chars', 0))
        if env_cost_per_1m > 0.0:
            p_usd = round((unch / 1_000_000.0) * env_cost_per_1m, 6)
        elif _cost_tracker is not None:
            p_usd = round(_cost_tracker.estimate_tts_cost_usd(prov_name, unch), 6)
        else:
            fallback_rates = {'gemini_tts': 0.40, 'elevenlabs': 180.0, 'google_cloud_tts': 16.0}
            p_usd = round((unch / 1_000_000.0) * fallback_rates.get(prov_name, 0.0), 6)
        pdata['estimated_usd'] = p_usd
        estimated_tts_usd += p_usd
    estimated_tts_usd = round(estimated_tts_usd, 6)

    used_providers = list(provider_breakdown.keys())
    if len(used_providers) > 1:
        engine_label = 'multi'
    elif used_providers == ['edge_tts']:
        engine_label = 'edge-tts'
    elif used_providers:
        engine_label = used_providers[0]
    else:
        engine_label = 'edge-tts' if is_edge else 'kokoro'

    telemetry = {
        'tts_chars': total_chars,
        'tts_segments': len(groups),
        'cache_hits': cache_hits,
        'cache_misses': max(0, len(groups) - cache_hits),
        'cached_chars': cached_chars,
        'uncached_chars': uncached_chars,
        'estimated_tts_usd': estimated_tts_usd,
        'voice': voice,
        'engine': engine_label,
        'duration_s': round(dur, 3),
        'speaker_voices': speaker_voices,
        'providers': provider_breakdown,
        'provider_breakdown': provider_breakdown,
    }
    (P / 'data/tts_telemetry.json').write_text(json.dumps(telemetry, indent=2), encoding='utf-8')
    print(f'data/narration.wav ({dur:.2f} s, {engine_label}, {len(speaker_voices)} voice(s), rate={rate_desc} pitch={pitch_desc}) + data/lines.json + data/tts_telemetry.json. Next: words.py')


if __name__ == '__main__':
    main()
