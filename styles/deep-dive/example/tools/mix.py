"""Slow Cinematic Soundtrack Mixer for Videos.

Synthesizes:
1. Spoken narration (normalized to -19 dBFS).
2. Soft procedural sound effects matched to visual cues (whoosh, alarm, thud, sparkle, pop, tock).
3. Slow, warm, atmospheric cinematic background music bed (~62 BPM) ducked smoothly under the voice.

All synthesized locally with numpy and scipy (zero external audio files or downloads needed).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile

P = Path(sys.argv[1] if len(sys.argv) > 1 else '.')
SR = 48000
rng = np.random.default_rng(11)

cues_path = P / 'data' / 'cues.json'
script_path = P / 'script.json'

if not cues_path.exists():
    print(f"Error: {cues_path} not found. Run 'node tools/capture.mjs cues' first.", file=sys.stderr)
    sys.exit(1)

cj = json.loads(cues_path.read_text(encoding='utf-8'))
script = json.loads(script_path.read_text(encoding='utf-8')) if script_path.exists() else {}

DUR = float(cj.get('duration', 50.0))
N = int(DUR * SR) + SR // 10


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


FX = dict(
    inhale=inhale, heartbeat=heartbeat, whoosh=whoosh, slide=slide, pop=pop, plop=plop,
    gulp=gulp, boing=boing, bubbles=bubbles, sizzle=sizzle, sparkle=sparkle, thud=thud,
    slam=slam, tock=tock, zip=zip_, alarm=alarm
)

LEVEL = dict(
    inhale=-15, heartbeat=-8, whoosh=-17, slide=-19, pop=-14, plop=-15, gulp=-11,
    boing=-15, bubbles=-21, sizzle=-18, sparkle=-17, thud=-11, slam=-9, tock=-18,
    zip=-14, alarm=-17
)


# ---------- SLOW CINEMATIC BACKGROUND MUSIC BED ----------
def music_slow(dur=DUR, cid='backpage'):
    """Slow cinematic background music bed (~62 BPM):
    Rich warm analog pads, deep 55 Hz sub-bass, and sparse, gentle bell/chime accents.
    """
    bpm = 62.0
    beat = 60.0 / bpm
    bar = beat * 4.0  # ~3.87 seconds per chord bar

    is_bp = 'backpage' in str(cid).lower()
    if is_bp:
        # The Back Page: atmospheric minor/mystery progression (Am9 -> Cmaj7 -> Dm9 -> Bm7)
        chords = [
            [110.00, 164.81, 196.00, 246.94],  # A2, E3, G3, B3
            [130.81, 196.00, 246.94, 329.63],  # C3, G3, B3, E4
            [146.83, 220.00, 261.63, 329.63],  # D3, A3, C4, E4
            [123.47, 185.00, 246.94, 293.66],  # B2, F#3, B3, D4
        ]
    else:
        # PromptLogic: ambient cyber/scientific progression (Cmaj9 -> Em7 -> Am9 -> Fmaj7)
        chords = [
            [130.81, 196.00, 246.94, 293.66],  # C3, G3, B3, D4
            [164.81, 246.94, 293.66, 392.00],  # E3, B3, D4, G4
            [110.00, 164.81, 220.00, 261.63],  # A2, E3, A3, C4
            [174.61, 220.00, 261.63, 329.63],  # F3, A3, C4, E4
        ]

    total_samples = N
    x = np.zeros(total_samples)
    t_full = np.arange(total_samples) / SR

    # Subtle analog sub drone
    sub_drone = (
        np.sin(2 * np.pi * 55.0 * t_full) * 0.14 +
        np.sin(2 * np.pi * 65.41 * t_full + 0.6) * 0.08
    )
    x[:len(sub_drone)] += lp(sub_drone, 150)

    nb = int(np.ceil(dur / bar)) + 1
    for b in range(nb):
        st = int(b * bar * SR)
        if st >= total_samples:
            break
        ch = chords[b % len(chords)]
        bar_len = min(int(bar * SR), total_samples - st)
        t_bar = np.arange(bar_len) / SR

        # Slow breathing swell envelope
        pad_env = np.sin(np.pi * np.linspace(0, 1, bar_len)) ** 1.3
        pad = np.zeros(bar_len)
        for f in ch:
            # Gentle chorused detune for cinematic width and warmth
            pad += (
                np.sin(2 * np.pi * f * t_bar) * 0.45 +
                np.sin(2 * np.pi * (f * 1.002) * t_bar) * 0.25 +
                np.sin(2 * np.pi * (f * 0.998) * t_bar) * 0.25
            )
        x[st:st + bar_len] += pad * pad_env * 0.16

        # Sparse ambient bell/chime accents (only 2 delicate notes per bar)
        accent_offsets = [0.25, bar * 0.52]
        accent_notes = [ch[2] * 2, ch[3] * 2]
        for note_idx, off_sec in enumerate(accent_offsets):
            ast = st + int(off_sec * SR)
            note_len = int(2.6 * SR)
            if ast + note_len <= total_samples:
                nt = np.arange(note_len) / SR
                nf = accent_notes[note_idx]
                accent = (
                    np.sin(2 * np.pi * nf * nt) +
                    0.22 * np.sin(4 * np.pi * nf * nt) +
                    0.06 * np.sin(6 * np.pi * nf * nt)
                ) * env(note_len, 0.008, 3.8) * 0.08
                x[ast:ast + note_len] += accent

    x = lp(x, 1900)  # Gentle low-pass keeps it warm and out of vocal range

    # Smooth fade-in and fade-out
    fi = int(1.2 * SR)
    if total_samples > fi:
        x[:fi] *= np.linspace(0, 1, fi)
    fo = int(2.2 * SR)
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


# ---------- Master Audio Assembly ----------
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
mus = script.get('music', 'slow')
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

    # Music volume: -26 dBFS (warm, calm, non-distracting background bed)
    m = np.stack([m, m], 1) * db(-26 if voice is not None else -22)
    if voice is not None:
        # Smooth dynamic vocal ducking
        lev = np.abs(voice.mean(1))
        lev = signal.lfilter([1 - 0.9995], [1, -0.9995], lev)
        lev /= (lev.max() + 1e-9)
        # Ducks down during speech, gently breathes up during natural pauses
        m *= (1.0 - 0.50 * np.clip(lev * 3.5, 0.0, 1.0))[:, None]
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

out_wav = P / 'data' / 'mix.wav'
out_wav.parent.mkdir(parents=True, exist_ok=True)
wavfile.write(out_wav, SR, (mix * 32767).astype(np.int16))
print(f"data/mix.wav: {DUR:.2f} s · voice: {'yes' if voice is not None else 'NO'} · music: {mus} (slow cinematic bed) · {len(cj.get('cues', []))} cues")
