"""Comprehensive offline tests for emotional voice prosody, asset caching, and viral audio choreography."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import types
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent


def _stub_scipy_if_missing() -> None:
    try:
        import scipy.io.wavfile  # noqa: F401
        import scipy.signal  # noqa: F401
        return
    except Exception:
        pass
    scipy = types.ModuleType("scipy")
    signal = types.ModuleType("scipy.signal")
    io_mod = types.ModuleType("scipy.io")
    wavfile = types.ModuleType("scipy.io.wavfile")
    signal.butter = lambda *a, **k: (None, None)
    signal.lfilter = lambda b, a, x: x
    wavfile.write = lambda path, sr, data: None
    wavfile.read = lambda path: (24000, np.zeros(0, dtype=np.int16))
    scipy.signal, scipy.io, io_mod.wavfile = signal, io_mod, wavfile
    sys.modules.setdefault("scipy", scipy)
    sys.modules.setdefault("scipy.signal", signal)
    sys.modules.setdefault("scipy.io", io_mod)
    sys.modules.setdefault("scipy.io.wavfile", wavfile)


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_stub_scipy_if_missing()
asset_cache = _load_module("asset_cache_under_test", "scripts/asset_cache.py")
voice = _load_module("voice_emotion_under_test", "scripts/voice.py")
mix = _load_module("mix_emotion_under_test", "scripts/mix.py")


def _write_pcm_wav(path: Path, sr: int = 24000, duration_s: float = 0.25, freq: float = 220.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = max(120, int(sr * duration_s))
    t = np.arange(n, dtype=np.float64) / sr
    samples = (0.3 * np.sin(2.0 * np.pi * freq * t) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return path


# ----------------------------------------------------------------- asset_cache


def test_asset_cache_keys_are_deterministic_and_sensitive(tmp_path, monkeypatch):
    monkeypatch.setenv("FACELESS_CACHE_DIR", str(tmp_path / "cache"))
    k1 = asset_cache.tts_segment_key("en-US-ChristopherNeural", "+15%", "+18Hz", "Hello world", "warm")
    k2 = asset_cache.tts_segment_key("en-US-ChristopherNeural", "+15%", "+18Hz", "Hello world", "warm")
    k_diff_emo = asset_cache.tts_segment_key("en-US-ChristopherNeural", "+15%", "+18Hz", "Hello world", "sad")
    k_diff_pitch = asset_cache.tts_segment_key("en-US-ChristopherNeural", "+15%", "+16Hz", "Hello world", "warm")
    assert len(k1) == 64
    assert k1 == k2
    assert k1 != k_diff_emo
    assert k1 != k_diff_pitch

    wa1 = asset_cache.word_alignment_key("abc123")
    wa2 = asset_cache.word_alignment_key("abc123")
    assert wa1 == wa2 and len(wa1) == 64

    mx1 = asset_cache.audio_mix_key("narr1", "cues1", {"duck": True})
    mx2 = asset_cache.audio_mix_key("narr1", "cues1", {"duck": True})
    mx3 = asset_cache.audio_mix_key("narr1", "cues2", {"duck": True})
    assert mx1 == mx2 and mx1 != mx3

    rb = asset_cache.remotion_bundle_key({"fps": 30, "template": "block-story"})
    th = asset_cache.thumbnail_key("framehash", "clean-daylight")
    st = asset_cache.reusable_stem_key("bgm_backpage", {"bpm": 94})
    assert len({rb, th, st}) == 3


def test_asset_cache_hits_misses_bytes_saved_and_summary(tmp_path, monkeypatch):
    cache_root = tmp_path / "cache"
    monkeypatch.setenv("FACELESS_CACHE_DIR", str(cache_root))
    cache = asset_cache.AssetCache()
    assert cache.root == cache_root

    key = asset_cache.tts_segment_key("v1", "+15%", "+18Hz", "Test segment", "curious")
    assert cache.get_bytes(asset_cache.CATEGORY_TTS_SEGMENTS, key) is None

    payload = b"RIFF" + (b"\x01\x02" * 512)
    stored_path = cache.put_bytes(
        asset_cache.CATEGORY_TTS_SEGMENTS,
        key,
        payload,
        ext=".wav",
        metadata={"chars": 12},
    )
    assert stored_path.is_file()

    # Two hits should accumulate bytes_saved = 2 * len(payload)
    got1 = cache.get_bytes(asset_cache.CATEGORY_TTS_SEGMENTS, key)
    got2 = cache.get_bytes(asset_cache.CATEGORY_TTS_SEGMENTS, key)
    assert got1 == payload
    assert got2 == payload

    # Also verify word_alignments JSON + remotion_bundles dir + thumbnails/reusable_stems
    wkey = asset_cache.word_alignment_key("narrhash")
    cache.put_json(asset_cache.CATEGORY_WORD_ALIGNMENTS, wkey, [{"w": "hello", "s": 0.0, "e": 0.3}])
    assert cache.get_json(asset_cache.CATEGORY_WORD_ALIGNMENTS, wkey) == [{"w": "hello", "s": 0.0, "e": 0.3}]

    bundle_src = tmp_path / "bundle_src"
    bundle_src.mkdir()
    (bundle_src / "index.js").write_text("console.log('ok');", encoding="utf-8")
    bkey = asset_cache.remotion_bundle_key({"ver": 1})
    cache.put_dir(asset_cache.CATEGORY_REMOTION_BUNDLES, bkey, bundle_src)
    assert (cache.get_path(asset_cache.CATEGORY_REMOTION_BUNDLES, bkey) / "index.js").exists()

    stats = json.loads((cache_root / "cache_stats.json").read_text(encoding="utf-8"))
    assert stats["misses"] == 1
    assert stats["hits"] == 4  # 2 wav + 1 json + 1 bundle
    assert stats["bytes_saved"] >= 2 * len(payload)

    summary = asset_cache.get_cache_summary()
    assert summary["cache_dir"] == str(cache_root)
    assert summary["hits"] == 4
    assert summary["misses"] == 1
    assert summary["hit_rate"] == pytest.approx(0.8)
    assert summary["bytes_saved"] == stats["bytes_saved"]
    assert summary["total_files"] >= 3
    assert asset_cache.CATEGORY_TTS_SEGMENTS in summary["by_category"]


# ---------------------------------------------- voice emotion, speaker, bounds


def test_script_authored_emotion_overrides_regex_guessing():
    # Text contains regex triggers ("In this town", "exploded", "screamed")
    # that would normally map to hook/panic, but explicit "sad" must win.
    res_sad = voice._classify_vocal_expression(
        "In this town the sirens screamed and everything exploded!",
        idx=0,
        total=6,
        emotion="sad",
        speaker="narrator",
    )
    assert res_sad["expr"] == "sad"
    assert res_sad["source"] == "script"
    assert res_sad["rate_d"] < 0
    assert res_sad["pitch_d"] < 0

    res_tense = voice._classify_vocal_expression("She opened the door.", idx=2, total=6, emotion="tense")
    res_scared = voice._classify_vocal_expression("She opened the door.", idx=2, total=6, emotion="scared")
    assert res_tense["rate_d"] > 0 and res_scared["rate_d"] >= res_tense["rate_d"]

    res_warm = voice._classify_vocal_expression("Everything was finally safe.", idx=4, total=6, emotion="warm")
    res_triumph = voice._classify_vocal_expression("She won the golden key.", idx=4, total=6, emotion="triumph")
    assert res_warm["pitch_d"] > 0 and res_triumph["pitch_d"] > 0

    res_twist = voice._classify_vocal_expression("The mirror blinked back.", idx=5, total=6, emotion="twist")
    assert res_twist["pre_pause"] >= 0.12

    # Without authored emotion, regex still functions normally
    res_fallback = voice._classify_vocal_expression("In this town you never blink.", idx=0, total=6)
    assert res_fallback["expr"] == "hook"
    assert res_fallback["source"] == "regex"


@pytest.mark.parametrize("emotion", voice.CANONICAL_EMOTIONS)
def test_all_canonical_emotions_supported_and_clamped(emotion):
    res = voice._classify_vocal_expression(
        "Neutral line of story text.",
        idx=2,
        total=6,
        emotion=emotion,
        speaker="character_a",
    )
    assert res["expr"] == emotion
    assert res["emotion"] == emotion
    assert res["source"] == "script"
    eff = voice._effective_line_prosody(voice.VIRAL_VOICE, 15, 18, res, 1.15)
    assert -25 <= int(eff["pitch"].replace("Hz", "")) <= voice.VIRAL_SAFE_PITCH_MAX_HZ
    assert -25 <= int(eff["rate"].replace("%", "")) <= 40


def test_speaker_pitch_nuance_and_dialogue_pre_pause_within_safe_clamps():
    lines = [
        {"text": "Opening narration line.", "emotion": "hook", "speaker": "narrator"},
        {"text": "Did you hear the bell ring?", "emotion": "curious", "speaker": "maya"},
        {"text": "I heard it from the lab.", "emotion": "tense", "speaker": "leo"},
        {"text": "Wait until midnight!", "emotion": "scared", "speaker": "maya"},
    ]
    offsets = voice.build_speaker_offsets(lines)
    assert offsets["maya"] != offsets["leo"]
    assert offsets["maya"] in (-2, -1, 1, 2)
    assert offsets["leo"] in (-2, -1, 1, 2)
    assert voice.speaker_pitch_offset("narrator", offsets) == 0

    prev_spk = None
    for idx, ln in enumerate(lines):
        expr = voice.resolve_line_expression(
            ln, idx=idx, total=len(lines), prev_speaker=prev_spk, speaker_offsets=offsets
        )
        prev_spk = expr["speaker"]
        if idx == 0:
            assert expr["pre_pause"] == 0.0
        else:
            assert 0.08 <= expr["pre_pause"] <= voice.DIALOGUE_PRE_PAUSE_MAX

        # Verify Edge-TTS prosody bounds remain safely clamped even atop +18Hz VIRAL_PITCH
        eff = voice._effective_line_prosody(voice.VIRAL_VOICE, 15, 18, expr, 1.15)
        pitch_num = int(eff["pitch"].replace("Hz", ""))
        rate_num = int(eff["rate"].replace("%", ""))
        assert voice.EDGE_PITCH_MIN_HZ <= pitch_num <= voice.VIRAL_SAFE_PITCH_MAX_HZ
        assert voice.EDGE_RATE_MIN_PCT <= rate_num <= voice.EDGE_RATE_MAX_PCT
        assert 0.85 <= eff["speed"] <= 1.32

        # Also check Multilingual voice avoids 0Hz rejection
        eff_ml = voice._effective_line_prosody("en-US-AndrewMultilingualNeural", 0, 0, expr, 1.0)
        assert eff_ml["pitch"] != "+0Hz" and eff_ml["pitch"] != "0Hz"


def test_group_script_lines_splits_on_speaker_or_emotion_changes():
    lines = [
        {"text": "I walked into the hall,", "emotion": "curious", "speaker": "narrator"},
        {"text": "where nobody answered,", "emotion": "sad", "speaker": "maya"},
        {"text": "until the lights snapped on.", "emotion": "twist", "speaker": "narrator"},
    ]
    groups = voice._group_script_lines(lines)
    assert groups == [[0], [1], [2]]

    uniform = [
        {"text": "I walked into the hall,", "emotion": "curious", "speaker": "narrator"},
        {"text": "where nobody answered.", "emotion": "curious", "speaker": "narrator"},
    ]
    assert voice._group_script_lines(uniform) == [[0, 1]]


def test_voice_main_caches_segments_and_writes_tts_telemetry(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("FACELESS_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("FACELESS_CACHE_ENABLED", "1")

    proj = tmp_path / "proj1"
    proj.mkdir()
    script_obj = {
        "channel": "backpage",
        "format": "short",
        "style": "block-story",
        "lines": [
            {"text": "Wait, why did everyone freeze?", "emotion": "curious", "speaker": "maya"},
            {"text": "Because the clock stopped at midnight.", "emotion": "sad", "speaker": "narrator"},
            {"text": "Suddenly it ticked backwards!", "emotion": "twist", "speaker": "leo"},
        ],
    }
    (proj / "script.json").write_text(json.dumps(script_obj), encoding="utf-8")

    synth_calls = []

    async def fake_edge(text, voice=None, speed=1.0, rate=None, pitch=None, volume=None,
                        is_question=False, sem=None, cadence=None):
        synth_calls.append((text, rate, pitch, cadence))
        t = np.arange(int(0.35 * 24000), dtype=np.float64) / 24000.0
        return 0.4 * np.sin(2.0 * np.pi * 240.0 * t)

    monkeypatch.setattr(voice, "_synthesize_edge_async", fake_edge)
    monkeypatch.setattr(voice, "_strip_dead_air_array", lambda x: x)

    monkeypatch.setattr(sys, "argv", ["voice.py", str(proj)])
    voice.main()

    assert len(synth_calls) == 3
    assert (proj / "data" / "narration.wav").is_file()
    lines_out = json.loads((proj / "data" / "lines.json").read_text(encoding="utf-8"))
    assert [ln["emotion"] for ln in lines_out["lines"]] == ["curious", "sad", "twist"]
    assert [ln["speaker"] for ln in lines_out["lines"]] == ["maya", "narrator", "leo"]

    telem1 = json.loads((proj / "data" / "tts_telemetry.json").read_text(encoding="utf-8"))
    assert telem1["tts_segments"] == 3
    assert telem1["cache_hits"] == 0
    assert telem1["tts_chars"] == sum(len(ln["text"]) for ln in script_obj["lines"])
    assert telem1["estimated_tts_usd"] >= 0.0

    # Second run (even in a new project folder) must reuse all 3 cached WAV segments
    proj2 = tmp_path / "proj2"
    proj2.mkdir()
    (proj2 / "script.json").write_text(json.dumps(script_obj), encoding="utf-8")
    synth_calls.clear()
    monkeypatch.setattr(sys, "argv", ["voice.py", str(proj2)])
    voice.main()

    assert synth_calls == []
    telem2 = json.loads((proj2 / "data" / "tts_telemetry.json").read_text(encoding="utf-8"))
    assert telem2["cache_hits"] == 3
    assert telem2["tts_segments"] == 3
    assert telem2["estimated_tts_usd"] == 0.0

    summary = asset_cache.get_cache_summary(cache_dir)
    assert summary["hits"] == 3
    assert summary["bytes_saved"] > 0

    # Corrupt one cached WAV file -> must recover by re-synthesizing & overwriting cleanly
    tts_wavs = list((cache_dir / "tts_segments").rglob("*.wav"))
    assert len(tts_wavs) == 3
    tts_wavs[0].write_bytes(b"corrupt-not-wav")
    proj3 = tmp_path / "proj3"
    proj3.mkdir()
    (proj3 / "script.json").write_text(json.dumps(script_obj), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["voice.py", str(proj3)])
    voice.main()

    assert len(synth_calls) == 1
    telem3 = json.loads((proj3 / "data" / "tts_telemetry.json").read_text(encoding="utf-8"))
    assert telem3["cache_hits"] == 2


# ------------------------------------------- mix choreography, bam cap, huss


def test_mix_stops_70_vine_boom_spam_long_and_short():
    # Long-form 840s video with 75 boom cues every 10s
    cues_long = {
        "duration": 840.0,
        "format": "16:9",
        "cues": [{"type": "vineboom", "t": float(i * 10 + 5)} for i in range(75)],
    }
    script_long = {
        "format": "long",
        "lines": [
            {"text": "Story one begins peacefully.", "emotion": "hook", "tension": 0.4},
            {"text": "Wait, the door vanished!", "emotion": "twist", "tension": 0.95, "sfx": "bam"},
            {"text": "Story two is calm again.", "emotion": "warm", "tension": 0.2},
            {"text": "Subscribe for more compilations!", "emotion": "happy", "tension": 0.3},
        ],
    }
    lines_long = {
        "duration": 840.0,
        "lines": [
            {"i": 0, "start": 1.0, "end": 5.0, "text": script_long["lines"][0]["text"]},
            {"i": 1, "start": 125.0, "end": 130.0, "text": script_long["lines"][1]["text"]},
            {"i": 2, "start": 400.0, "end": 410.0, "text": script_long["lines"][2]["text"]},
            {"i": 3, "start": 830.0, "end": 838.0, "text": script_long["lines"][3]["text"]},
        ],
    }
    choreo = mix.choreograph_viral_audio(cues_long, lines_data=lines_long, script_data=script_long)
    bams = choreo["bam_times"]
    assert len(bams) <= mix.MAX_BAMS_LONG == 8
    assert 125.0 in bams  # high-tension sfx='bam' + emotion='twist' prioritized
    for a, b in zip(bams, bams[1:]):
        assert b - a >= mix.MIN_BAM_SPACING_LONG - 1e-6

    # extract_major_cuts must also obey the budget on 75 booms
    ext_bams, ext_twist = mix.extract_major_cuts(cues_long, lines_long, script_long)
    assert len(ext_bams) <= 8
    assert ext_twist == 125.0  # never 830.0 promo line

    # Short-form 50s video with 60 boom cues every 0.8s
    cues_short = {
        "duration": 50.0,
        "cues": [{"type": "boom", "t": round(0.8 * i + 0.5, 2)} for i in range(60)],
    }
    choreo_short = mix.choreograph_viral_audio(cues_short)
    assert len(choreo_short["bam_times"]) <= mix.MAX_BAMS_SHORT == 3


def test_huss_placed_on_genuine_twists_never_on_outro_promo():
    script_data = {
        "format": "long",
        "lines": [
            {"text": "Rule one in this town: never look up at noon.", "emotion": "hook", "tension": 0.5},
            {"text": "Then the sky displayed a giant countdown.", "emotion": "tense", "tension": 0.75, "sfx": "tick"},
            {"text": "Turns out the mayor had sold the clouds.", "emotion": "twist", "tension": 0.92},
            {"text": "Later, the clock rewound to morning.", "emotion": "warm", "tension": 0.35, "sfx": "chime"},
            {"text": "And inside the vault sat his own reflection.", "emotion": "twist", "tension": 0.96, "sfx": "huss"},
            {"text": "Comment your favorite rule below and subscribe for part two!", "emotion": "happy", "tension": 0.4},
        ],
    }
    lines_data = {
        "duration": 300.0,
        "lines": [
            {"i": 0, "start": 0.5, "end": 12.0, "text": script_data["lines"][0]["text"]},
            {"i": 1, "start": 45.0, "end": 70.0, "text": script_data["lines"][1]["text"]},
            {"i": 2, "start": 110.0, "end": 140.0, "text": script_data["lines"][2]["text"]},
            {"i": 3, "start": 180.0, "end": 210.0, "text": script_data["lines"][3]["text"]},
            {"i": 4, "start": 250.0, "end": 280.0, "text": script_data["lines"][4]["text"]},
            {"i": 5, "start": 286.0, "end": 297.0, "text": script_data["lines"][5]["text"]},
        ],
    }
    # Even if cues.json mistakenly puts a boom or twist_at on the promo line (286.0)!
    cues_data = {
        "duration": 300.0,
        "twist_at": 286.0,
        "cues": [
            {"type": "boom", "t": 110.0},
            {"type": "boom", "t": 250.0},
            {"type": "boom", "t": 286.0},
        ],
    }

    choreo = mix.choreograph_viral_audio(cues_data, lines_data=lines_data, script_data=script_data)
    assert 5 in choreo["outro_promo_indices"]
    assert 286.0 not in choreo["huss_times"]
    assert choreo["twist"] != 286.0
    assert set(choreo["huss_times"]) == {110.0, 250.0}
    # Subtle script sfx hints ("tick" at 45.0, "chime" at 180.0) were merged
    subtle_types = {(c["t"], c["type"]) for c in choreo["subtle_cues"]}
    assert (45.0, "tick") in subtle_types
    assert (180.0, "chime") in subtle_types


def test_dynamic_sidechain_ducking_command_and_real_ffmpeg_mix(tmp_path, monkeypatch):
    argv = mix.build_viral_mix_command(
        narration="narr.wav",
        bgm="bgm.mp3",
        bam="bam.mp3",
        huss="huss.mp3",
        output="mix.wav",
        duration=12.0,
        major_cuts=[2.0, 7.0],
        huss_times=[4.0, 10.0],
        duck_bgm=True,
        tension_segments=[(0.0, 4.0, 0.9), (4.0, 10.0, 1.18)],
    )
    graph = argv[argv.index("-filter_complex") + 1]
    assert "sidechaincompress=" in graph
    assert "asplit=2[narr][narr_sc]" in graph
    assert "between(t,4.000,10.000)" in graph
    assert "asplit=2[hussraw0][hussraw1]" in graph

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed on PATH")

    # End-to-end real ffmpeg execution + audio_mixes caching verification
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("FACELESS_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("FACELESS_CACHE_ENABLED", "1")

    proj = tmp_path / "mixproj"
    sfx = proj / "assets" / "sfx"
    _write_pcm_wav(proj / "data" / "narration.wav", sr=48000, duration_s=3.0, freq=330.0)
    _write_pcm_wav(sfx / "bgm.mp3", sr=48000, duration_s=1.5, freq=160.0)  # real wav bytes work with -i
    _write_pcm_wav(sfx / "bam.mp3", sr=48000, duration_s=0.3, freq=80.0)
    _write_pcm_wav(sfx / "huss.mp3", sr=48000, duration_s=0.3, freq=520.0)
    (proj / "data" / "cues.json").write_text(
        json.dumps({"duration": 3.0, "cues": [{"type": "vineboom", "t": 1.0}]}),
        encoding="utf-8",
    )
    (proj / "script.json").write_text(
        json.dumps({
            "lines": [
                {"text": "Something strange happened.", "emotion": "tense", "tension": 0.7, "sfx": "whoosh"},
                {"text": "The door opened by itself.", "emotion": "twist", "tension": 0.95, "sfx": "huss"},
                {"text": "Subscribe for more stories!", "emotion": "happy", "tension": 0.3},
            ]
        }),
        encoding="utf-8",
    )
    (proj / "data" / "lines.json").write_text(
        json.dumps({
            "duration": 3.0,
            "lines": [
                {"i": 0, "start": 0.2, "end": 1.0, "text": "Something strange happened."},
                {"i": 1, "start": 1.2, "end": 2.1, "text": "The door opened by itself."},
                {"i": 2, "start": 2.3, "end": 2.9, "text": "Subscribe for more stories!"},
            ],
        }),
        encoding="utf-8",
    )

    monkeypatch.setenv("SFX_DIR", str(sfx))
    monkeypatch.setattr(mix, "P", proj)
    mix.main()
    out_wav = proj / "data" / "mix.wav"
    assert out_wav.is_file() and out_wav.stat().st_size > 1000

    # Second run must hit audio_mixes cache without calling ffmpeg subprocess
    out_wav.unlink()
    with patch.object(mix.subprocess, "run") as mock_run:
        mix.main()
    mock_run.assert_not_called()
    assert out_wav.is_file() and out_wav.stat().st_size > 1000
    assert asset_cache.get_cache_summary(cache_dir)["hits"] >= 1


def test_mix_sidechain_failure_falls_back_to_safe_filter_and_synth_fallback(tmp_path, monkeypatch):
    # 1. Mock sidechaincompress failure -> retries once with non-sidechain viral command
    proj = tmp_path / "fallback_proj"
    sfx = proj / "assets" / "sfx"
    _write_pcm_wav(proj / "data" / "narration.wav", sr=48000, duration_s=1.0, freq=300.0)
    for name in mix.SFX_FILES:
        _write_pcm_wav(sfx / name, sr=48000, duration_s=0.4, freq=180.0)
    (proj / "data" / "cues.json").write_text(
        json.dumps({"duration": 2.0, "cues": [{"type": "vineboom", "t": 0.8}]}),
        encoding="utf-8",
    )
    (proj / "script.json").write_text("{}", encoding="utf-8")

    monkeypatch.setenv("SFX_DIR", str(sfx))
    monkeypatch.setenv("FACELESS_CACHE_ENABLED", "0")
    monkeypatch.setattr(mix, "P", proj)

    seen_cmds = []

    def flaky_ffmpeg(cmd, **kwargs):
        seen_cmds.append(cmd)
        if len(seen_cmds) == 1:
            raise subprocess.CalledProcessError(1, cmd)
        return subprocess.CompletedProcess(cmd, 0)

    with patch.object(mix.subprocess, "run", side_effect=flaky_ffmpeg):
        mix.main()

    assert len(seen_cmds) == 2
    assert "sidechaincompress=" in seen_cmds[0][seen_cmds[0].index("-filter_complex") + 1]
    assert "sidechaincompress=" not in seen_cmds[1][seen_cmds[1].index("-filter_complex") + 1]

    # 2. Missing viral SFX assets -> synthesized fallback renders mix.wav cleanly
    #    even with asset_cache unavailable (standalone tools/mix.py simulation)
    proj_synth = tmp_path / "synth_proj"
    empty_sfx = tmp_path / "empty_sfx"
    empty_sfx.mkdir()
    _write_pcm_wav(proj_synth / "data" / "narration.wav", sr=48000, duration_s=2.0, freq=260.0)
    (proj_synth / "data" / "cues.json").write_text(
        json.dumps({"duration": 2.5, "cues": [{"type": "boom", "t": 0.6}, {"type": "boom", "t": 1.2}]}),
        encoding="utf-8",
    )
    (proj_synth / "script.json").write_text(
        json.dumps({
            "channel": "promptlogic",
            "lines": [
                {"text": "Watch this automation run.", "emotion": "hook", "tension": 0.6, "sfx": "whoosh"},
                {"text": "Everything worked instantly!", "emotion": "triumph", "tension": 0.9, "sfx": "sparkle"},
            ],
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("SFX_DIR", str(empty_sfx))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mix, "P", proj_synth)
    monkeypatch.setattr(mix, "_asset_cache", None)
    mix.main()
    assert (proj_synth / "data" / "mix.wav").is_file()
    assert (proj_synth / "data" / "mix.wav").stat().st_size > 10000
