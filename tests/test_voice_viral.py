"""Offline tests for the viral voice profile in scripts/voice.py.

Covers: the +18Hz pitch-clamp regression, resolve_voice_config precedence
(explicit requested_* > VIRAL defaults > legacy channel_config Andrew/Guy
values), per-line expressive pitch clamping, and strip_dead_air (FFmpeg
command construction + graceful missing-ffmpeg no-op). edge_tts / ffmpeg
are mocked -- no network, no audio synthesis.
"""
import asyncio
import importlib.util
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent


def _stub_scipy_if_missing():
    """voice.py imports scipy at module level; stub it on Pythons without it
    (the functions under test here never call into scipy)."""
    try:
        import scipy.io.wavfile  # noqa: F401
        import scipy.signal  # noqa: F401
        return
    except Exception:
        pass
    scipy = types.ModuleType("scipy")
    signal = types.ModuleType("scipy.signal")
    io = types.ModuleType("scipy.io")
    wavfile = types.ModuleType("scipy.io.wavfile")
    signal.butter = lambda *a, **k: (None, None)
    signal.lfilter = lambda b, a, x: x
    wavfile.write = lambda path, sr, data: None
    wavfile.read = lambda path: (24000, np.zeros(0, dtype=np.int16))
    scipy.signal, scipy.io, io.wavfile = signal, io, wavfile
    sys.modules.setdefault("scipy", scipy)
    sys.modules.setdefault("scipy.signal", signal)
    sys.modules.setdefault("scipy.io", io)
    sys.modules.setdefault("scipy.io.wavfile", wavfile)


_stub_scipy_if_missing()
_spec = importlib.util.spec_from_file_location("voice_viral_under_test", ROOT / "scripts" / "voice.py")
voice = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(voice)


# ---------------------------------------------------------------- constants

def test_viral_constants():
    assert voice.VIRAL_VOICE == "en-US-ChristopherNeural"
    assert voice.VIRAL_RATE == "+15%"
    assert voice.VIRAL_PITCH == "+18Hz"
    assert voice.VIRAL_SPEED == 1.15


# ------------------------------------------------------- _normalize_edge_prosody

def test_normalize_edge_prosody_viral_regression():
    """Regression: pitch clamp was [-10, +10]Hz, truncating +18Hz to +10Hz."""
    rate_str, pitch_str, vol_str = voice._normalize_edge_prosody("en-US-ChristopherNeural", 15, 18)
    assert rate_str == "+15%"
    assert pitch_str == "+18Hz"
    assert vol_str is None


def test_normalize_edge_prosody_widened_bounds():
    assert voice._normalize_edge_prosody("en-US-ChristopherNeural", 999, 999)[1] == "+25Hz"
    assert voice._normalize_edge_prosody("en-US-ChristopherNeural", 999, 999)[0] == "+40%"
    assert voice._normalize_edge_prosody("en-US-ChristopherNeural", -999, -999)[1] == "-25Hz"
    assert voice._normalize_edge_prosody("en-US-ChristopherNeural", -999, -999)[0] == "-25%"


def test_normalize_edge_prosody_multilingual_zero_fallback_preserved():
    _, pitch_str, _ = voice._normalize_edge_prosody("en-US-AndrewMultilingualNeural", 0, 0)
    assert pitch_str == "+1Hz"


# ------------------------------------------------------- resolve_voice_config

RETURN_KEYS = {"voice", "rate", "pitch", "speed", "kokoro_voice", "description"}


@pytest.mark.parametrize("fmt", ["short", "long"])
@pytest.mark.parametrize("channel_id", [None, "backpage", "onthebackpage", "promptlogic", "promptlogiclab"])
def test_resolve_defaults_are_viral(fmt, channel_id):
    cfg = voice.resolve_voice_config(channel_id=channel_id, fmt=fmt)
    assert set(cfg) == RETURN_KEYS  # return-dict shape unchanged
    assert cfg["voice"] == "en-US-ChristopherNeural"
    assert cfg["rate"] == "+15%"
    assert cfg["pitch"] == "+18Hz"
    assert cfg["speed"] == 1.15  # consistent with +15%


LEGACY_CONFIGS = [
    {  # The Back Page legacy (channels/backpage.json values)
        "id": "backpage",
        "voice": "en-US-AndrewMultilingualNeural", "voice_speed": 1.10,
        "shorts_voice": "en-US-AndrewMultilingualNeural", "shorts_rate": "+15%",
        "shorts_pitch": "+1Hz", "shorts_voice_speed": 1.15,
        "long_voice": "en-US-AndrewMultilingualNeural", "long_rate": "+10%",
        "long_pitch": "+1Hz", "long_voice_speed": 1.10,
    },
    {  # Prompt & Logic Lab legacy (channels/promptlogic.json values)
        "id": "promptlogic",
        "voice": "en-US-GuyNeural", "voice_speed": 1.11,
        "shorts_voice": "en-US-GuyNeural", "shorts_rate": "+15%",
        "shorts_pitch": "+2Hz", "shorts_voice_speed": 1.15,
        "long_voice": "en-US-GuyNeural", "long_rate": "+11%",
        "long_pitch": "+2Hz", "long_voice_speed": 1.11,
    },
]


@pytest.mark.parametrize("fmt", ["short", "long"])
@pytest.mark.parametrize("channel_config", LEGACY_CONFIGS, ids=["backpage", "promptlogic"])
def test_resolve_viral_beats_legacy_channel_config(fmt, channel_config):
    """Precedence: explicit requested_* > VIRAL defaults > legacy channel_config."""
    cfg = voice.resolve_voice_config(fmt=fmt, channel_config=channel_config)
    assert cfg["voice"] == "en-US-ChristopherNeural"
    assert cfg["rate"] == "+15%"
    assert cfg["pitch"] == "+18Hz"
    assert cfg["speed"] == 1.15


@pytest.mark.parametrize("fmt", ["short", "long"])
def test_resolve_viral_beats_legacy_block_story_style(fmt):
    cfg = voice.resolve_voice_config(
        channel_config=LEGACY_CONFIGS[0], fmt=fmt, style="block-story")
    assert cfg["voice"] == "en-US-ChristopherNeural"
    assert cfg["pitch"] == "+18Hz"


def test_resolve_explicit_requested_wins():
    cfg = voice.resolve_voice_config(
        fmt="short", channel_id="backpage",
        requested_voice="en-US-GuyNeural", requested_rate="+5%",
        requested_pitch="-2Hz", requested_speed=0.95)
    assert cfg["voice"] == "en-US-GuyNeural"
    assert cfg["rate"] == "+5%"
    assert cfg["pitch"] == "-2Hz"
    assert cfg["speed"] == 0.95


def test_resolve_explicit_voice_only_keeps_viral_rate_pitch():
    """Explicit overrides are per-dimension: voice only -> viral rate/pitch stay."""
    cfg = voice.resolve_voice_config(fmt="long", requested_voice="en-US-BrianMultilingualNeural")
    assert cfg["voice"] == "en-US-BrianMultilingualNeural"
    assert cfg["rate"] == "+15%"
    assert cfg["pitch"] == "+18Hz"
    assert cfg["speed"] == 1.15


def test_resolve_explicit_rate_derives_consistent_speed():
    """requested_rate without requested_speed -> speed follows the rate."""
    cfg = voice.resolve_voice_config(fmt="short", requested_rate="+25%")
    assert cfg["rate"] == "+25%"
    assert cfg["speed"] == 1.25


# --------------------------------------------------- per-line expressive clamp

def test_effective_line_prosody_clamps_pitch_to_safe_max():
    """Base +18Hz + panic/hook +4Hz must land on the +22Hz safe cap, not above."""
    eff = voice._effective_line_prosody(
        voice.VIRAL_VOICE, 15, 18, {"rate_d": 7, "pitch_d": 4, "vol_d": 5}, 1.15)
    assert eff["pitch"] == "+22Hz"
    assert eff["rate"] == "+22%"
    assert eff["speed"] == pytest.approx(1.15 * 1.07)


def test_effective_line_prosody_clamps_extreme_deltas():
    eff = voice._effective_line_prosody(
        voice.VIRAL_VOICE, 15, 18, {"rate_d": 999, "pitch_d": 999}, 1.15)
    assert eff["pitch"] == "+22Hz"  # safe max, even for absurd deltas
    assert eff["rate"] == "+40%"
    assert eff["speed"] <= 1.32
    eff_lo = voice._effective_line_prosody(
        voice.VIRAL_VOICE, -20, -20, {"rate_d": -999, "pitch_d": -999}, 1.15)
    assert eff_lo["pitch"] == "-25Hz"
    assert eff_lo["rate"] == "-25%"
    assert eff_lo["speed"] >= 0.85


def test_effective_line_prosody_multilingual_zero_fallback():
    eff = voice._effective_line_prosody(
        "en-US-BrianMultilingualNeural", 3, 0, {"pitch_d": 0}, 1.03)
    assert eff["pitch"] == "+1Hz"


def test_synthesize_batch_passes_clamped_prosody_to_edge(monkeypatch):
    """Wiring: _synthesize_edge_batch must forward the clamped rate/pitch
    (what _synthesize_edge_async passes to edge_tts.Communicate) per line."""
    captured = {}

    async def fake_edge(text, voice=None, speed=None, rate=None, pitch=None,
                        volume=None, is_question=False, sem=None):
        captured.update(rate=rate, pitch=pitch, volume=volume, speed=speed)
        return np.zeros(2400)

    monkeypatch.setattr(voice, "_synthesize_edge_async", fake_edge)
    expr = {"expr": "panic", "rate_d": 7, "pitch_d": 4, "vol_d": 5, "pre_pause": 0.0, "q": False}
    jobs = [(0, "Suddenly everything explodes!", expr)]
    out = asyncio.run(voice._synthesize_edge_batch(
        jobs, voice.VIRAL_VOICE, 15, 18, 1.15))
    assert len(out) == 1 and out[0] is not None
    assert captured["pitch"] == "+22Hz"  # +18 base +4 panic, capped at safe max
    assert captured["rate"] == "+22%"
    assert captured["volume"] == "+5%"
    assert captured["speed"] == pytest.approx(1.15 * 1.07)


# ---------------------------------------------------------------- strip_dead_air

def _fake_ffmpeg_run_factory(captured):
    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        Path(cmd[-1]).write_bytes(Path(cmd[cmd.index("-i") + 1]).read_bytes())
        return subprocess.CompletedProcess(cmd, 0)
    return fake_run


def test_strip_dead_air_command(monkeypatch, tmp_path):
    src = tmp_path / "in.wav"; dst = tmp_path / "out.wav"
    src.write_bytes(b"RIFF-fake-wav")
    captured = {}
    monkeypatch.setattr(voice.shutil, "which", lambda exe: "/usr/bin/ffmpeg")
    monkeypatch.setattr(voice.subprocess, "run", _fake_ffmpeg_run_factory(captured))

    assert voice.strip_dead_air(src, dst) is True
    cmd = captured["cmd"]
    assert cmd[0] == "ffmpeg"
    assert str(src) in cmd and str(dst) in cmd
    assert cmd[cmd.index("-af") + 1] == voice.DEAD_AIR_FILTER
    assert "silenceremove=" in voice.DEAD_AIR_FILTER
    assert "areverse" in voice.DEAD_AIR_FILTER  # leading-trim applied to tail via reverse
    assert voice.DEAD_AIR_FILTER.count("silenceremove=") == 2
    assert cmd[cmd.index("-ar") + 1] == str(voice.SR)
    assert cmd[cmd.index("-ac") + 1] == "1"


def test_strip_dead_air_missing_ffmpeg_is_noop(monkeypatch, tmp_path, capsys):
    src = tmp_path / "in.wav"; dst = tmp_path / "out.wav"
    src.write_bytes(b"original-audio")
    monkeypatch.setattr(voice.shutil, "which", lambda exe: None)

    assert voice.strip_dead_air(src, dst) is False
    assert dst.read_bytes() == b"original-audio"  # preserved via copy
    assert "WARNING" in capsys.readouterr().out


def test_strip_dead_air_missing_ffmpeg_same_path_noop(monkeypatch, tmp_path):
    src = tmp_path / "in.wav"
    src.write_bytes(b"original-audio")
    monkeypatch.setattr(voice.shutil, "which", lambda exe: None)
    assert voice.strip_dead_air(src, src) is False
    assert src.read_bytes() == b"original-audio"


def test_strip_dead_air_ffmpeg_failure_keeps_original(monkeypatch, tmp_path, capsys):
    src = tmp_path / "in.wav"; dst = tmp_path / "out.wav"
    src.write_bytes(b"original-audio")
    monkeypatch.setattr(voice.shutil, "which", lambda exe: "/usr/bin/ffmpeg")

    def boom(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(voice.subprocess, "run", boom)
    assert voice.strip_dead_air(src, dst) is False
    assert dst.read_bytes() == b"original-audio"
    assert "WARNING" in capsys.readouterr().out


def test_strip_dead_air_array_missing_ffmpeg_returns_original(monkeypatch):
    monkeypatch.setattr(voice.shutil, "which", lambda exe: None)
    x = np.linspace(-0.5, 0.5, 24000)
    out = voice._strip_dead_air_array(x)
    assert out is x  # untouched, timings remain valid


def test_strip_dead_air_filter_documented_exact_chain():
    assert voice.DEAD_AIR_FILTER == (
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:start_silence=0.02"
        ":stop_periods=-1:stop_duration=0.05:stop_threshold=-50dB:stop_silence=0.02,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:start_silence=0.02,"
        "areverse"
    )
