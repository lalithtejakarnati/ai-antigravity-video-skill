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
import argparse, json, os, re, sys, urllib.request
from pathlib import Path
import numpy as np
from scipy.io import wavfile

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


def ensure_models():
    KDIR.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        p = KDIR / name
        if p.exists() and p.stat().st_size > 1_000_000: continue
        print(f'downloading {name} (once)...', flush=True)
        tmp = p.with_suffix('.part'); urllib.request.urlretrieve(url, tmp); tmp.rename(p)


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


def synthesize_edge(text, voice, speed=1.0, rate=None, pitch=None):
    import asyncio, edge_tts, tempfile, subprocess, time
    if rate is not None:
        rate_str = str(rate).strip()
        if not rate_str.endswith('%'):
            rate_str += '%'
        if not (rate_str.startswith('+') or rate_str.startswith('-')):
            rate_str = f"+{rate_str}"
    else:
        rate_pct = int(round((speed - 1.0) * 100))
        rate_str = f"+{rate_pct}%" if rate_pct >= 0 else f"{rate_pct}%"

    if pitch is not None:
        pitch_str = str(pitch).strip()
        if not pitch_str.lower().endswith('hz'):
            pitch_str += 'Hz'
        if not (pitch_str.startswith('+') or pitch_str.startswith('-')):
            pitch_str = f"+{pitch_str}"
    else:
        pitch_str = "+0Hz"

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f_mp3, \
         tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f_wav:
        mp3_path = f_mp3.name
        wav_path = f_wav.name

    async def _save():
        for attempt in range(5):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate_str, pitch=pitch_str)
                await comm.save(mp3_path)
                if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 100:
                    return
            except Exception as e:
                if attempt == 4:
                    raise
                await asyncio.sleep(1.0 * (attempt + 1))

    try:
        try:
            asyncio.run(_save())
        except Exception as err:
            print(f"[voice] Edge-TTS notice: {err}. Falling back to high-fidelity local Kokoro voice...", flush=True)
            ensure_models()
            from kokoro_onnx import Kokoro
            k = Kokoro(str(KDIR / 'kokoro-v1.0.onnx'), str(KDIR / 'voices-v1.0.bin'))
            return trim(np.asarray(k.create(text, voice='am_michael', speed=speed, lang='en-us')[0], dtype=np.float64))

        subprocess.run(["ffmpeg", "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        sr, arr = wavfile.read(wav_path)
        arr = arr.astype(np.float64) / 32768.0
        return trim(arr)
    finally:
        if os.path.exists(mp3_path): os.unlink(mp3_path)
        if os.path.exists(wav_path): os.unlink(wav_path)


def resolve_voice_config(channel_id=None, fmt="short", style=None, requested_voice=None, requested_rate=None, requested_pitch=None, requested_speed=None, channel_config=None):
    """Resolve the voice profile based on channel, format (short/long), and visual style.

    Enforces:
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
                voice = "en-US-BrianMultilingualNeural"
                rate = "+2%"
                pitch = "-2Hz"
                speed = 1.02
                desc = "calm, deadpan 'In This Town' storytelling voice (block-story style override)"
            else:
                voice = "en-US-AndrewMultilingualNeural"
                rate = "-4%"
                pitch = "-1Hz"
                speed = 0.96
                desc = "warm, authoritative global documentary narrator"
        elif cid in ("promptlogic", "promptlogiclab"):
            voice = (channel_config.get("long_voice") if channel_config else None) or "en-US-GuyNeural"
            rate = (channel_config.get("long_rate") if channel_config else None) or "+3%"
            pitch = (channel_config.get("long_pitch") if channel_config else None) or "+2Hz"
            speed = (channel_config.get("long_voice_speed") if channel_config else None) or 1.03
            desc = "bright, lively, energetic tech & finance explainer delivery (Long-Form)"
        else:
            voice = requested_voice or "en-US-AndrewMultilingualNeural"
            rate = "-4%"
            pitch = "-1Hz"
            speed = 0.96
            desc = "default long-form voice"
    else:
        # Shorts (--format short)
        if cid in ("backpage", "onthebackpage"):
            voice = (channel_config.get("shorts_voice") if channel_config else None) or "en-US-BrianMultilingualNeural"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+3%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "-1Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.03
            desc = "crisp, deadpan 'In This Town' / viral storytelling cadence tailored for global US/UK/CA/AU Shorts feeds"
        elif cid in ("promptlogic", "promptlogiclab"):
            voice = (channel_config.get("shorts_voice") if channel_config else None) or "en-US-GuyNeural"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+4%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "+0Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.04
            desc = "fast, energetic, crystal-clear tech & finance delivery (Shorts)"
        else:
            voice = (channel_config.get("shorts_voice") if channel_config else None) or requested_voice or "am_michael"
            rate = (channel_config.get("shorts_rate") if channel_config else None) or "+0%"
            pitch = (channel_config.get("shorts_pitch") if channel_config else None) or "+0Hz"
            speed = (channel_config.get("shorts_voice_speed") if channel_config else None) or 1.0
            desc = "default explainer"

    if requested_voice:
        voice = requested_voice
    if requested_rate:
        rate = requested_rate
    if requested_pitch:
        pitch = requested_pitch
    if requested_speed is not None:
        speed = requested_speed

    return {
        "voice": voice,
        "rate": rate,
        "pitch": pitch,
        "speed": speed,
        "description": desc,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project', nargs='?'); ap.add_argument('--list', action='store_true'); ap.add_argument('--download', action='store_true')
    ap.add_argument('--voice'); ap.add_argument('--speed', type=float)
    ap.add_argument('--rate'); ap.add_argument('--pitch')
    a = ap.parse_args()
    if a.list:
        for k, v in GOOD.items(): print(f'{k:12s} {v}')
        print(f'{"en-US-BrianMultilingualNeural":30s} MS Edge Neural, Crisp Deadpan Storyteller (The Back Page Shorts; Long-Form Block-Story / Prompt Logic Long-Form)')
        print(f'{"en-US-GuyNeural":30s} MS Edge Neural, Fast Energetic Tech Male (Prompt & Logic Lab Shorts)')
        print(f'{"en-US-AndrewMultilingualNeural":30s} MS Edge Neural, Warm Authoritative Documentary (The Back Page Long-Form)')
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

    if not voice or (cid and not a.voice):
        vcfg = resolve_voice_config(channel_id=cid, fmt=fmt, style=style, requested_voice=voice, requested_rate=rate, requested_pitch=pitch, requested_speed=speed)
        voice = vcfg["voice"]
        if rate is None: rate = vcfg["rate"]
        if pitch is None: pitch = vcfg["pitch"]
        if speed is None: speed = vcfg["speed"]

    if speed is None:
        speed = 1.0

    if 'neural' in voice.lower() or voice.startswith('en-'):
        say = lambda text: synthesize_edge(text, voice=voice, speed=speed, rate=rate, pitch=pitch)
    else:
        ensure_models()
        from kokoro_onnx import Kokoro
        k = Kokoro(str(KDIR / 'kokoro-v1.0.onnx'), str(KDIR / 'voices-v1.0.bin'))
        lang = 'en-gb' if voice.startswith('b') else 'en-us'
        say = lambda text: trim(np.asarray(k.create(text, voice=voice, speed=speed, lang=lang)[0], dtype=np.float64))
    # group the lines into whole sentences (a line ending in . ? ! closes one; "break": true forces a close)
    groups, cur = [], []
    for i, ln in enumerate(S['lines']):
        cur.append(i)
        if re.search(r'[.?!]["\')]*$', ln['text'].strip()) or ln.get('break') or i == len(S['lines']) - 1: groups.append(cur); cur = []
    out = [np.zeros(int(S.get('lead', 0.4) * SR))]; t = len(out[0]) / SR; lines = [None] * len(S['lines'])
    for g in groups:
        x = say(' '.join(S['lines'][i]['text'] for i in g))
        cuts = [0.0]
        if len(g) > 1:                                    # find each cut inside the sentence
            if 'neural' in voice.lower() or voice.startswith('en-'):
                lens = np.array([max(1.0, float(len(S['lines'][i]['text'].split()))) for i in g], dtype=float)
            else:
                lens = np.array([len(say(S['lines'][i]['text'])) for i in g], dtype=float)
            pauses = silences(x)
            for c in np.cumsum(lens)[:-1] / lens.sum() * len(x) / SR:
                near = [p for p in pauses if abs((p[0] + p[1]) / 2 - c) < 0.4]
                if near: p = min(near, key=lambda p: abs((p[0] + p[1]) / 2 - c)); cuts.append((p[0], p[1]))
                else: cuts.append((c, c))
        n = len(x) / SR
        for j, i in enumerate(g):
            a = 0.0 if j == 0 else cuts[j][1]; b = n if j == len(g) - 1 else cuts[j + 1][0]
            lines[i] = {'i': i, 'text': S['lines'][i]['text'], 'start': round(t + a, 3), 'end': round(t + b, 3)}
            print(f'{i:2d} {lines[i]["start"]:6.2f}-{lines[i]["end"]:6.2f}  {S["lines"][i]["text"]}', flush=True)
        gap = np.zeros(int(float(S['lines'][g[-1]].get('gap', S.get('gap', 0.3))) * SR))
        out += [x, gap]; t += (len(x) + len(gap)) / SR
    outro = np.zeros(int(float(S.get('outro', 0.9)) * SR)); out.append(outro)
    y = np.concatenate(out); y = y / (np.abs(y).max() + 1e-9) * 0.9
    (P / 'data').mkdir(exist_ok=True)
    wavfile.write(P / 'data/narration.wav', SR, (y * 32767).astype(np.int16))
    dur = len(y) / SR
    rate_desc = rate or f"{int(round((speed - 1.0) * 100)):+d}%"
    pitch_desc = pitch or "+0Hz"
    (P / 'data/lines.json').write_text(json.dumps({'duration': round(dur, 3), 'voice': voice, 'speed': speed, 'rate': rate_desc, 'pitch': pitch_desc, 'lines': lines}, indent=1))
    print(f'data/narration.wav ({dur:.2f} s, {voice} rate={rate_desc} pitch={pitch_desc}) + data/lines.json. Next: words.py')


if __name__ == '__main__':
    main()
