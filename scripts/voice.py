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
import argparse, asyncio, hashlib, inspect, io, json, os, random, re, shutil, subprocess, sys, tempfile, urllib.request, wave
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

    if is_edge:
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
        k = None
        vec = None
        lang = 'en-gb' if voice.startswith('b') else 'en-us'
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
        (x if (idx in already_stripped or x is None) else _strip_dead_air_array(x))
        for idx, x in enumerate(group_audio)
    ]

    out = [np.zeros(int(S.get('lead', 0.4) * SR))]; t = len(out[0]) / SR; lines = [None] * len(script_lines)
    for idx, g in enumerate(groups):
        expr_cfg = group_exprs[idx]
        if expr_cfg['pre_pause'] > 0 and g[0] > 0:
            pause_arr = np.zeros(int(expr_cfg['pre_pause'] * SR))
            out.append(pause_arr)
            t += len(pause_arr) / SR
        x = group_audio[idx]
        cuts = [0.0]
        if len(g) > 1:                                    # find each cut inside the sentence
            if is_edge:
                lens = np.array([max(1.0, float(len(script_lines[i]['text'].split()))) for i in g], dtype=float)
            else:
                e = expr_cfg
                sp = _effective_line_prosody(voice, base_rate_pct, base_pitch_hz, e, speed)['speed']
                if k is None:
                    k = _get_kokoro()
                    vec = _load_kokoro_voice_vec(voice)
                lens = np.array([len(trim(np.asarray(k.create(script_lines[i]['text'], voice=vec, speed=sp, lang=lang)[0], dtype=np.float64))) for i in g], dtype=float)
            pauses = silences(x)
            for c in np.cumsum(lens)[:-1] / lens.sum() * len(x) / SR:
                near = [p for p in pauses if abs((p[0] + p[1]) / 2 - c) < 0.4]
                if near: p = min(near, key=lambda p: abs((p[0] + p[1]) / 2 - c)); cuts.append((p[0], p[1]))
                else: cuts.append((c, c))
        n = len(x) / SR
        for j, i in enumerate(g):
            a = 0.0 if j == 0 else cuts[j][1]; b = n if j == len(g) - 1 else cuts[j + 1][0]
            lines[i] = {
                'i': i,
                'text': script_lines[i]['text'],
                'start': round(t + a, 3),
                'end': round(t + b, 3),
                'expr': expr_cfg['expr'],
                'emotion': expr_cfg.get('emotion', expr_cfg['expr']),
                'speaker': expr_cfg.get('speaker', 'narrator'),
            }
            print(f'{i:2d} {lines[i]["start"]:6.2f}-{lines[i]["end"]:6.2f} [{expr_cfg["expr"]:13s}] {script_lines[i]["text"]}', flush=True)
        gap = np.zeros(int(float(script_lines[g[-1]].get('gap', S.get('gap', 0.3))) * SR))
        out += [x, gap]; t += (len(x) + len(gap)) / SR
    outro = np.zeros(int(float(S.get('outro', 0.9)) * SR)); out.append(outro)
    y = np.concatenate(out); y = y / (np.abs(y).max() + 1e-9) * 0.9
    (P / 'data').mkdir(exist_ok=True)
    wavfile.write(P / 'data/narration.wav', SR, (y * 32767).astype(np.int16))
    dur = len(y) / SR
    rate_desc = rate or f"{int(round((speed - 1.0) * 100)):+d}%"
    pitch_desc = pitch or "+0Hz"
    (P / 'data/lines.json').write_text(json.dumps({'duration': round(dur, 3), 'voice': voice, 'speed': speed, 'rate': rate_desc, 'pitch': pitch_desc, 'lines': lines}, indent=1))

    total_chars = sum(len(txt) for txt in group_texts)
    cache_hits = min(len(groups), int(batch_stats.get('cache_hits', 0)))
    cached_chars = min(total_chars, int(batch_stats.get('cached_chars', 0)))
    uncached_chars = max(0, total_chars - cached_chars)
    cost_per_1m = float(os.environ.get('FACELESS_TTS_COST_PER_1M_CHARS', '0') or 0.0)
    estimated_tts_usd = round((uncached_chars / 1_000_000.0) * cost_per_1m, 6)
    telemetry = {
        'tts_chars': total_chars,
        'tts_segments': len(groups),
        'cache_hits': cache_hits,
        'cache_misses': max(0, len(groups) - cache_hits),
        'cached_chars': cached_chars,
        'uncached_chars': uncached_chars,
        'estimated_tts_usd': estimated_tts_usd,
        'voice': voice,
        'engine': 'edge-tts' if is_edge else 'kokoro',
        'duration_s': round(dur, 3),
    }
    (P / 'data/tts_telemetry.json').write_text(json.dumps(telemetry, indent=2), encoding='utf-8')
    print(f'data/narration.wav ({dur:.2f} s, {voice} rate={rate_desc} pitch={pitch_desc}) + data/lines.json + data/tts_telemetry.json. Next: words.py')


if __name__ == '__main__':
    main()
