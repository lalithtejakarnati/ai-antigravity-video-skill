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
    assert voice.VIRAL_VOICE == "en-US-AndrewMultilingualNeural"
    assert voice.VIRAL_RATE == "+2%"
    assert voice.VIRAL_PITCH == "+1Hz"
    assert voice.VIRAL_SPEED == 1.02


# ------------------------------------------------------- _normalize_edge_prosody

def test_normalize_edge_prosody_viral_regression():
    """Widened pitch bounds still allow explicit +/-25Hz if explicitly requested."""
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


@pytest.mark.parametrize(
    ("channel_id", "fmt", "expected_voice", "expected_rate", "expected_pitch", "expected_speed"),
    [
        (None, "short", "en-US-AndrewMultilingualNeural", "+2%", "+1Hz", 1.02),
        (None, "long", "en-US-AndrewMultilingualNeural", "+0%", "+1Hz", 1.00),
        ("backpage", "short", "en-US-AndrewMultilingualNeural", "+3%", "+1Hz", 1.03),
        ("onthebackpage", "long", "en-US-AndrewMultilingualNeural", "+0%", "+1Hz", 1.00),
        ("promptlogic", "short", "en-US-BrianMultilingualNeural", "+3%", "+1Hz", 1.03),
        ("promptlogiclab", "long", "en-US-BrianMultilingualNeural", "+0%", "+1Hz", 1.00),
    ],
)
def test_resolve_defaults_are_natural(channel_id, fmt, expected_voice, expected_rate, expected_pitch, expected_speed):
    cfg = voice.resolve_voice_config(channel_id=channel_id, fmt=fmt)
    assert set(cfg) == RETURN_KEYS  # return-dict shape unchanged
    assert cfg["voice"] == expected_voice
    assert cfg["rate"] == expected_rate
    assert cfg["pitch"] == expected_pitch
    assert cfg["speed"] == expected_speed


CHANNEL_CONFIGS = [
    {
        "id": "backpage",
        "voice": "en-US-AndrewMultilingualNeural", "voice_speed": 1.02,
        "shorts_voice": "en-US-AndrewMultilingualNeural", "shorts_rate": "+3%",
        "shorts_pitch": "+1Hz", "shorts_voice_speed": 1.03,
        "long_voice": "en-US-AndrewMultilingualNeural", "long_rate": "+0%",
        "long_pitch": "+1Hz", "long_voice_speed": 1.00,
    },
    {
        "id": "promptlogic",
        "voice": "en-US-BrianMultilingualNeural", "voice_speed": 1.02,
        "shorts_voice": "en-US-BrianMultilingualNeural", "shorts_rate": "+3%",
        "shorts_pitch": "+1Hz", "shorts_voice_speed": 1.03,
        "long_voice": "en-US-BrianMultilingualNeural", "long_rate": "+0%",
        "long_pitch": "+1Hz", "long_voice_speed": 1.00,
    },
]


@pytest.mark.parametrize("fmt", ["short", "long"])
@pytest.mark.parametrize("channel_config", CHANNEL_CONFIGS, ids=["backpage", "promptlogic"])
def test_resolve_uses_natural_channel_config(fmt, channel_config):
    """Natural channel profiles preserve per-channel voice identity across short & long."""
    cfg = voice.resolve_voice_config(fmt=fmt, channel_config=channel_config)
    expected_voice = "en-US-AndrewMultilingualNeural" if channel_config["id"] == "backpage" else "en-US-BrianMultilingualNeural"
    assert cfg["voice"] == expected_voice
    assert cfg["pitch"] == "+1Hz"
    if fmt == "short":
        assert cfg["rate"] == "+3%"
        assert cfg["speed"] == 1.03
    else:
        assert cfg["rate"] == "+0%"
        assert cfg["speed"] == 1.00


@pytest.mark.parametrize("fmt", ["short", "long"])
def test_resolve_natural_block_story_style(fmt):
    cfg = voice.resolve_voice_config(
        channel_config=CHANNEL_CONFIGS[0], fmt=fmt, style="block-story")
    assert cfg["voice"] == "en-US-AndrewMultilingualNeural"
    assert cfg["pitch"] == "+1Hz"


def test_resolve_explicit_requested_wins():
    cfg = voice.resolve_voice_config(
        fmt="short", channel_id="backpage",
        requested_voice="en-US-GuyNeural", requested_rate="+5%",
        requested_pitch="-2Hz", requested_speed=0.95)
    assert cfg["voice"] == "en-US-GuyNeural"
    assert cfg["rate"] == "+5%"
    assert cfg["pitch"] == "-2Hz"
    assert cfg["speed"] == 0.95


def test_resolve_explicit_voice_only_keeps_natural_rate_pitch():
    """Explicit overrides are per-dimension: voice only -> natural channel rate/pitch stay."""
    cfg = voice.resolve_voice_config(fmt="long", requested_voice="en-US-BrianMultilingualNeural")
    assert cfg["voice"] == "en-US-BrianMultilingualNeural"
    assert cfg["rate"] == "+0%"
    assert cfg["pitch"] == "+1Hz"
    assert cfg["speed"] == 1.00


def test_resolve_explicit_rate_derives_consistent_speed():
    """requested_rate without requested_speed -> speed follows the rate."""
    cfg = voice.resolve_voice_config(fmt="short", requested_rate="+25%")
    assert cfg["rate"] == "+25%"
    assert cfg["speed"] == 1.25


# --------------------------------------------------- per-line expressive clamp

def test_effective_line_prosody_clamps_pitch_to_safe_max():
    """Base +18Hz + panic/hook +4Hz must land on the +22Hz safe cap, not above."""
    eff = voice._effective_line_prosody(
        "en-US-ChristopherNeural", 15, 18, {"rate_d": 7, "pitch_d": 4, "vol_d": 5}, 1.15)
    assert eff["pitch"] == "+22Hz"
    assert eff["rate"] == "+22%"
    assert eff["speed"] == pytest.approx(1.15 * 1.07)


def test_effective_line_prosody_clamps_extreme_deltas():
    eff = voice._effective_line_prosody(
        "en-US-ChristopherNeural", 15, 18, {"rate_d": 999, "pitch_d": 999}, 1.15)
    assert eff["pitch"] == "+22Hz"  # safe max, even for absurd deltas
    assert eff["rate"] == "+40%"
    assert eff["speed"] <= 1.32
    eff_lo = voice._effective_line_prosody(
        "en-US-ChristopherNeural", -20, -20, {"rate_d": -999, "pitch_d": -999}, 1.15)
    assert eff_lo["pitch"] == "-25Hz"
    assert eff_lo["rate"] == "-25%"
    assert eff_lo["speed"] >= 0.85


def test_effective_line_prosody_multilingual_zero_fallback():
    eff = voice._effective_line_prosody(
        "en-US-BrianMultilingualNeural", 3, 0, {"pitch_d": 0}, 1.03)
    assert eff["pitch"] == "+1Hz"


def test_synthesize_batch_passes_clamped_prosody_to_edge(monkeypatch):
    """Wiring: _synthesize_edge_batch must forward natural clamped rate/pitch per line."""
    captured = {}

    async def fake_edge(text, voice=None, speed=None, rate=None, pitch=None,
                        volume=None, is_question=False, sem=None):
        captured.update(rate=rate, pitch=pitch, volume=volume, speed=speed)
        return np.zeros(2400)

    monkeypatch.setattr(voice, "_synthesize_edge_async", fake_edge)
    expr = {"expr": "panic", "rate_d": 4, "pitch_d": 2, "vol_d": 2, "pre_pause": 0.0, "q": False}
    jobs = [(0, "Suddenly everything explodes!", expr)]
    out = asyncio.run(voice._synthesize_edge_batch(
        jobs, voice.VIRAL_VOICE, 2, 1, 1.02))
    assert len(out) == 1 and out[0] is not None
    assert captured["pitch"] == "+3Hz"  # natural +1Hz base +2Hz panic
    assert captured["rate"] == "+6%"   # natural +2% base +4% panic
    assert captured["volume"] is None  # Multilingual voices omit volume safely
    assert captured["speed"] == pytest.approx(1.02 * 1.04)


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
