"""Contextual Sound Design Engine & Licensed Sound Library.

Maintains a searchable, commercial-safe original SFX, Scene Ambience, and
Emotional Music bed library under ``assets/sfx/catalog/`` indexed by
``assets/sfx/library_manifest.json``.

Also analyzes scripts and line timings to place contextual SFX into natural
spoken pauses/transitions (never drowning out active dialogue) and map scene
settings & emotional curves to coherent ambience and score beds.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_DIR = ROOT_DIR / "assets" / "sfx" / "catalog"
DEFAULT_MANIFEST_PATH = ROOT_DIR / "assets" / "sfx" / "library_manifest.json"
SR = 48000

_ACTION_KEYWORD_RULES: List[Tuple[re.Pattern[str], str, float]] = [
    (re.compile(r"\b(walk(?:ed|ing)?|footsteps?|step(?:ped|ping)?|corridor|hallway)\b", re.I), "footsteps_stone", 0.42),
    (re.compile(r"\b(door|doorway|knock|open(?:ed|s)?|shut(?:s)?|latch|hinge)\b", re.I), "door_open_creak", 0.45),
    (re.compile(r"\b(paper|page|blueprint|notebook|envelope|ledger|slip)\b", re.I), "paper_rustle", 0.36),
    (re.compile(r"\b(chalk|slate|board|draw(?:ing)?|sketch)\b", re.I), "chalk_write", 0.34),
    (re.compile(r"\b(clock|watch|stopwatch|tick|timer|countdown|seconds?|midnight)\b", re.I), "clock_tick_soft", 0.44),
    (re.compile(r"\b(bell|schoolhouse|homeroom|chime|alarm)\b", re.I), "bell_school", 0.46),
    (re.compile(r"\b(key(?:board)?|typing|type|screen|console|laptop|terminal)\b", re.I), "keyboard_typing", 0.35),
    (re.compile(r"\b(coin|dollar|price|credit|balance|paid|pay)\b", re.I), "coins_clink", 0.42),
    (re.compile(r"\b(drop(?:ped|s)?|thud|slam|snap(?:ped|s)?)\b", re.I), "object_thud", 0.48),
    (re.compile(r"\b(rain|drizzle|storm|puddle)\b", re.I), "rain_splash", 0.32),
]

_SETTING_TO_AMBIENCE: Dict[str, str] = {
    "daylight_town": "amb_daylight_town",
    "twilight_plaza": "amb_twilight_plaza",
    "classroom_warm": "amb_classroom_warm",
    "lab_studio": "amb_lab_studio",
    "park_path": "amb_park_breeze",
    "home_living": "amb_home_warm",
    "bus_interior": "amb_bus_cabin",
}

_EMOTION_TO_MOOD: Dict[str, str] = {
    "happy": "mood_happy",
    "warm": "mood_peaceful",
    "sad": "mood_sad",
    "tense": "mood_suspense",
    "scared": "mood_suspense",
    "twist": "mood_climax",
    "triumph": "mood_climax",
    "determined": "mood_emotional",
    "smug": "mood_funny",
    "curious": "mood_peaceful",
    "hook": "mood_suspense",
    "neutral": "mood_peaceful",
}


def _env_fade(x: np.ndarray, fade_in_s: float = 0.012, fade_out_s: float = 0.04) -> np.ndarray:
    y = x.astype(np.float64, copy=True)
    n = len(y)
    fi = min(n // 2, int(fade_in_s * SR))
    fo = min(n // 2, int(fade_out_s * SR))
    if fi > 1:
        y[:fi] *= np.linspace(0.0, 1.0, fi)
    if fo > 1:
        y[-fo:] *= np.linspace(1.0, 0.0, fo)
    return y


def _bp(noise: np.ndarray, lo: float, hi: float, order: int = 3) -> np.ndarray:
    sos = signal.butter(order, [max(25.0, lo), min(SR * 0.45, hi)], btype="bandpass", fs=SR, output="sos")
    return signal.sosfilt(sos, noise)


def _lp(sig: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    sos = signal.butter(order, min(SR * 0.45, cutoff), btype="low", fs=SR, output="sos")
    return signal.sosfilt(sos, sig)


def _synth_foley_assets(rng: np.random.Generator) -> Dict[str, Tuple[np.ndarray, Dict[str, Any]]]:
    assets: Dict[str, Tuple[np.ndarray, Dict[str, Any]]] = {}

    def _add(name: str, wav: np.ndarray, cat: str, tags: List[str], desc: str):
        peak = float(np.max(np.abs(wav))) + 1e-9
        norm = _env_fade(wav / peak * 0.78, fade_in_s=0.008, fade_out_s=0.03)
        assets[name] = (
            norm,
            {
                "id": name,
                "category": cat,
                "tags": tags,
                "description": desc,
                "duration_s": round(len(norm) / SR, 3),
                "sample_rate": SR,
                "license": "CC0-Original-Synthetic",
                "commercial_ok": True,
            },
        )

    # 1. Footsteps on stone (3 crisp natural steps)
    fs = np.zeros(int(1.05 * SR))
    for step_t, pitch_m in ((0.05, 1.0), (0.38, 0.92), (0.72, 1.06)):
        i0 = int(step_t * SR)
        m = int(0.09 * SR)
        t = np.arange(m) / SR
        hit = np.sin(2 * np.pi * 115 * pitch_m * t) * np.exp(-t * 36) * 0.6
        grit = _bp(rng.standard_normal(m), 700, 2600) * np.exp(-t * 48) * 0.5
        fs[i0 : i0 + m] += hit + grit
    _add("footsteps_stone", fs, "foley", ["walk", "steps", "corridor", "town"], "Three light footsteps on stone pavement")

    # 2. Door creak & warm latch
    t = np.arange(int(0.65 * SR)) / SR
    latch = _bp(rng.standard_normal(len(t)), 900, 3200) * np.exp(-((t - 0.04) ** 2) / 0.0002) * 0.7
    creak_freq = 220 + 95 * np.sin(2 * np.pi * 4.2 * t)
    creak = signal.sawtooth(2 * np.pi * np.cumsum(creak_freq) / SR) * 0.25 * np.exp(-t * 4.5) * (t > 0.08)
    _add("door_open_creak", latch + _lp(creak, 1800), "foley", ["door", "room", "enter", "latch"], "Door latch click followed by gentle wood creak")

    # 3. Paper rustle / notebook turn
    t = np.arange(int(0.45 * SR)) / SR
    env = np.sin(np.pi * t / 0.45) ** 1.3 * (0.65 + 0.35 * np.sin(2 * np.pi * 17 * t))
    paper = _bp(rng.standard_normal(len(t)), 1600, 6200) * env
    _add("paper_rustle", paper, "foley", ["paper", "notebook", "blueprint", "page"], "Crisp page turn / blueprint unfold")

    # 4. Chalk write on board
    t = np.arange(int(0.48 * SR)) / SR
    strokes = sum(np.exp(-((t - c) ** 2) / 0.0018) for c in (0.08, 0.21, 0.35))
    chalk = _bp(rng.standard_normal(len(t)), 2400, 5600) * strokes
    _add("chalk_write", chalk, "foley", ["chalk", "classroom", "write", "sketch"], "Three quick chalk marks on a slate board")

    # 5. Soft mechanical clock ticks (2 gentle ticks)
    clk = np.zeros(int(0.75 * SR))
    for i, c in enumerate((0.06, 0.44)):
        i0 = int(c * SR)
        m = int(0.05 * SR)
        tt = np.arange(m) / SR
        tone = 2100 if i == 0 else 1650
        clk[i0 : i0 + m] += np.sin(2 * np.pi * tone * tt) * np.exp(-tt * 75)
    _add("clock_tick_soft", clk, "foley", ["clock", "tick", "timer", "stopwatch"], "Warm mechanical pocket-watch tick-tock")

    # 6. Warm school / town bell chime
    t = np.arange(int(1.2 * SR)) / SR
    bell = (
        np.sin(2 * np.pi * 659.25 * t) * 0.55
        + np.sin(2 * np.pi * 987.77 * t) * 0.30
        + np.sin(2 * np.pi * 1318.5 * t) * 0.18
    ) * np.exp(-t * 2.8)
    _add("bell_school", bell, "foley", ["bell", "chime", "school", "clocktower"], "Warm resonant town/school bell chime")

    # 7. Keyboard typing burst
    kb = np.zeros(int(0.55 * SR))
    for k_t in (0.05, 0.13, 0.21, 0.31, 0.40, 0.48):
        i0 = int(k_t * SR)
        m = int(0.03 * SR)
        tt = np.arange(m) / SR
        kb[i0 : i0 + m] += _bp(rng.standard_normal(m), 1800, 5200) * np.exp(-tt * 110)
    _add("keyboard_typing", kb, "foley", ["keyboard", "type", "computer", "lab"], "Light tactile laptop typing burst")

    # 8. Coins clink
    t = np.arange(int(0.45 * SR)) / SR
    coin = (np.sin(2 * np.pi * 3450 * t) + 0.7 * np.sin(2 * np.pi * 5180 * t)) * np.exp(-t * 14)
    _add("coins_clink", coin, "foley", ["coin", "money", "price", "metal"], "Crisp brass coin clink")

    # 9. Soft object thud
    t = np.arange(int(0.28 * SR)) / SR
    thud = np.sin(2 * np.pi * (120 * np.exp(-t * 9) + 45) * t) * np.exp(-t * 18)
    _add("object_thud", thud, "foley", ["drop", "thud", "impact", "snap"], "Warm grounded wood/table thud")

    # 10. Rain splash
    t = np.arange(int(0.65 * SR)) / SR
    rs = _bp(rng.standard_normal(len(t)), 1400, 5500) * np.sin(np.pi * t / 0.65)
    _add("rain_splash", rs, "foley", ["rain", "water", "storm"], "Soft rain gust / splash")

    # 11. Cinematic transition cues (whoosh, pop, sparkle, subdrop, alarm, bam)
    t = np.arange(int(0.42 * SR)) / SR
    w_env = np.sin(np.pi * t / 0.42) ** 1.6
    _add("whoosh_transition", _bp(rng.standard_normal(len(t)), 350, 2200) * w_env, "transition", ["whoosh", "cut", "scene"], "Airy whoosh scene transition")

    t = np.arange(int(0.11 * SR)) / SR
    _add("pop_ui", np.sin(2 * np.pi * np.cumsum(380 + 420 * np.exp(-t * 30)) / SR) * np.exp(-t * 35), "ui", ["pop", "appear", "reveal"], "Clean rounded visual pop")

    t = np.arange(int(0.65 * SR)) / SR
    sparkle = sum(np.sin(2 * np.pi * f * np.maximum(0.0, t - d)) * np.exp(-np.maximum(0.0, t - d) * 6.5) * (t >= d) for f, d in ((1046.5, 0.0), (1318.5, 0.06), (1567.98, 0.12), (2093.0, 0.18)))
    _add("sparkle_discovery", sparkle, "accent", ["sparkle", "chime", "eureka", "win"], "Bright ascending harmonic sparkle")

    t = np.arange(int(0.55 * SR)) / SR
    _add("subdrop_impact", np.sin(2 * np.pi * np.cumsum(110 - 65 * (t / 0.55)) / SR) * np.exp(-t * 4.5), "accent", ["subdrop", "twist", "reveal"], "Smooth warm sub-bass dramatic drop")

    t = np.arange(int(0.50 * SR)) / SR
    _add("alarm_alert", (np.sin(2 * np.pi * 880 * t) * 0.55 + np.sin(2 * np.pi * 660 * t) * 0.45) * (0.5 + 0.5 * np.sin(2 * np.pi * 8 * t)) * np.exp(-t * 3.5), "accent", ["alarm", "warning", "danger"], "Gentle tension warning pulse")

    # Warm bam / impact accent
    t = np.arange(int(0.45 * SR)) / SR
    bam = np.sin(2 * np.pi * np.cumsum(135 * np.exp(-t * 10) + 42) / SR) * np.exp(-t * 5.2)
    _add("bam_accent", bam, "accent", ["bam", "boom", "twist", "impact"], "Clean cinematic low accent boom")

    # Scene Ambience Beds (6.0s smooth loopable backgrounds)
    amb_specs = {
        "amb_daylight_town": (280, 1400, 196.0, "Warm sunny neighborhood air + distant birds"),
        "amb_twilight_plaza": (160, 720, 146.83, "Evening breeze and gentle square resonance"),
        "amb_classroom_warm": (140, 520, 130.81, "Quiet warm wooden room tone"),
        "amb_lab_studio": (200, 900, 164.81, "Clean bright creative workshop room tone"),
        "amb_park_breeze": (400, 2200, 220.0, "Soft rustling cedar leaves in daylight park"),
        "amb_home_warm": (120, 460, 110.0, "Cozy evening living room stillness"),
        "amb_bus_cabin": (65, 240, 73.42, "Soft low town-shuttle cabin hum"),
    }
    t_amb = np.arange(int(6.0 * SR)) / SR
    loop_win = np.sin(np.pi * t_amb / 6.0) ** 0.35
    for aid, (lo, hi, hum_hz, desc) in amb_specs.items():
        air = _bp(rng.standard_normal(len(t_amb)), lo, hi, order=2) * 0.65
        hum = np.sin(2 * np.pi * hum_hz * t_amb) * 0.08 * (0.8 + 0.2 * np.sin(2 * np.pi * 0.35 * t_amb))
        _add(aid, (air + hum) * loop_win, "ambience", [aid.replace("amb_", ""), "ambience", "roomtone"], desc)

    # Emotional Background Music Beds (8.0s clean warm harmonic loops)
    mood_chords: Dict[str, Tuple[List[float], str]] = {
        "mood_happy": ([261.63, 329.63, 392.00, 523.25], "Warm bright C-major storytelling progression"),
        "mood_peaceful": ([220.00, 261.63, 329.63, 392.00], "Gentle Am7 peaceful acoustic pad"),
        "mood_sad": ([220.00, 261.63, 311.13, 392.00], "Reflective tender minor-seventh chord bed"),
        "mood_suspense": ([146.83, 174.61, 207.65, 261.63], "Measured D-diminished suspense tension pulse"),
        "mood_funny": ([293.66, 369.99, 440.00, 523.25], "Playful light pizzicato-style D7 bounce"),
        "mood_emotional": ([196.00, 246.94, 293.66, 369.99], "Heartfelt Gmaj7 uplifting emotional swell"),
        "mood_climax": ([174.61, 220.00, 261.63, 349.23], "Rich cinematic F-major resolution chord bed"),
    }
    t_m = np.arange(int(8.0 * SR)) / SR
    fade_m = np.sin(np.pi * t_m / 8.0) ** 0.28
    for mid, (freqs, desc) in mood_chords.items():
        pad = np.zeros_like(t_m)
        pulse_rate = 1.6 if "suspense" in mid or "funny" in mid else 0.75
        pulse = 0.75 + 0.25 * np.sin(2 * np.pi * pulse_rate * t_m)
        for fi, f in enumerate(freqs):
            pad += np.sin(2 * np.pi * f * t_m) * (0.45 / (1 + 0.4 * fi))
        _add(mid, _lp(pad * pulse * fade_m, 1400), "music", [mid.replace("mood_", ""), "bgm", "score"], desc)

    return assets


def ensure_sfx_library(
    catalog_dir: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate/verify all commercial-safe catalog WAVs and write library_manifest.json."""
    cdir = catalog_dir or DEFAULT_CATALOG_DIR
    mpath = manifest_path or DEFAULT_MANIFEST_PATH
    cdir.mkdir(parents=True, exist_ok=True)
    mpath.parent.mkdir(parents=True, exist_ok=True)

    if mpath.exists():
        try:
            existing = json.loads(mpath.read_text(encoding="utf-8"))
            items = existing.get("assets") or {}
            if len(items) >= 20 and all((cdir / Path(v["path"]).name).exists() for v in items.values()):
                return existing
        except Exception:
            pass

    rng = np.random.default_rng(4242)
    synthesized = _synth_foley_assets(rng)
    entries: Dict[str, Any] = {}
    for asset_id, (wav, meta) in synthesized.items():
        wav_path = cdir / f"{asset_id}.wav"
        pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype(np.int16)
        wavfile.write(wav_path, SR, pcm)
        sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()[:16]
        meta["path"] = str(wav_path)
        meta["sha256"] = sha
        entries[asset_id] = meta

    manifest = {
        "schema_version": 1,
        "license_policy": "All catalog items are CC0 original synthesized assets verified safe for commercial YouTube monetization.",
        "asset_count": len(entries),
        "assets": entries,
    }
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def search_sfx_library(
    query: str = "",
    category: Optional[str] = None,
    manifest_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Search the SFX manifest by category or tag/description keywords."""
    manifest = ensure_sfx_library(manifest_path=manifest_path)
    q = query.strip().lower()
    out: List[Dict[str, Any]] = []
    for item in (manifest.get("assets") or {}).values():
        if category and item.get("category") != category:
            continue
        if q:
            hay = " ".join([str(item.get("id", "")), str(item.get("description", ""))] + list(item.get("tags") or [])).lower()
            if q not in hay:
                continue
        out.append(item)
    return out


def _map_legacy_sfx_token(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    mapping = {
        "whoosh": "whoosh_transition",
        "pop": "pop_ui",
        "tick": "clock_tick_soft",
        "chime": "bell_school",
        "sparkle": "sparkle_discovery",
        "alarm": "alarm_alert",
        "subdrop": "subdrop_impact",
        "bam": "bam_accent",
        "huss": "sparkle_discovery",
    }
    return mapping.get(str(token).strip().lower(), str(token).strip().lower())


def _find_safe_gap_timestamp(
    target_t: float,
    speech_windows: Sequence[Tuple[float, float]],
    duration_s: float,
) -> Tuple[float, bool]:
    """Snap target_t into a nearby quiet gap before speech onset if one exists within +-0.22s.

    Returns (placed_time_s, overlaps_speech).
    """
    t = max(0.02, min(max(0.05, duration_s - 0.15), target_t))
    for st, en in speech_windows:
        if st <= t <= en:
            # Prefer placing cleanly 0.08s BEFORE speech begins if that stays after previous speech
            candidate_pre = max(0.02, st - 0.08)
            if not any(s <= candidate_pre <= e for s, e in speech_windows):
                return round(candidate_pre, 3), False
            return round(t, 3), True
    return round(t, 3), False


def plan_scene_sound_design(
    script_data: Mapping[str, Any],
    lines_data: Mapping[str, Any],
    duration_s: float,
    manifest_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Analyze scene context, spoken text verbs, and dialogue pauses to plan non-intrusive SFX/ambience."""
    manifest = ensure_sfx_library(manifest_path=manifest_path)
    catalog = manifest.get("assets") or {}

    raw_script_lines = list(script_data.get("lines") or [])
    timed_lines = list(lines_data.get("lines") or [])

    speech_windows: List[Tuple[float, float]] = []
    for tl in timed_lines:
        st = float(tl.get("start", 0.0) or 0.0)
        en = float(tl.get("end", st) or st)
        if en > st:
            speech_windows.append((st, en))

    sfx_events: List[Dict[str, Any]] = []
    ambience_segments: List[Dict[str, Any]] = []
    music_segments: List[Dict[str, Any]] = []

    last_sfx_time: Dict[str, float] = {}
    prev_setting: Optional[str] = None
    max_sfx = 8 if duration_s < 120.0 else 36

    for idx, tl in enumerate(timed_lines):
        if len(sfx_events) >= max_sfx:
            break
        sl = raw_script_lines[idx] if idx < len(raw_script_lines) else {}
        text = str(tl.get("text") or sl.get("text") or "")
        st = float(tl.get("start", 0.0) or 0.0)
        en = float(tl.get("end", st) or st)
        setting = str(sl.get("setting") or "daylight_town")
        emotion = str(tl.get("emotion") or sl.get("emotion") or "neutral").lower()

        # Scene ambience & mood continuity segments
        if setting != prev_setting:
            amb_id = _SETTING_TO_AMBIENCE.get(setting, "amb_daylight_town")
            if ambience_segments:
                ambience_segments[-1]["end_s"] = round(st, 3)
            ambience_segments.append({
                "asset_id": amb_id,
                "setting": setting,
                "start_s": round(max(0.0, st), 3),
                "end_s": round(duration_s, 3),
                "volume": 0.06,
                "path": (catalog.get(amb_id) or {}).get("path"),
                "license": "CC0-Original-Synthetic",
            })

            mood_id = _EMOTION_TO_MOOD.get(emotion, "mood_peaceful")
            if not music_segments or music_segments[-1]["asset_id"] != mood_id:
                if music_segments:
                    music_segments[-1]["end_s"] = round(st, 3)
                music_segments.append({
                    "asset_id": mood_id,
                    "emotion": emotion,
                    "start_s": round(max(0.0, st), 3),
                    "end_s": round(duration_s, 3),
                    "volume": 0.16,
                    "path": (catalog.get(mood_id) or {}).get("path"),
                    "license": "CC0-Original-Synthetic",
                })
            prev_setting = setting

            # Place gentle whoosh right before scene change (in quiet gap)
            if idx > 0 and "whoosh_transition" in catalog and (st - last_sfx_time.get("whoosh_transition", -99.0)) >= 3.5:
                placed, over = _find_safe_gap_timestamp(st - 0.10, speech_windows, duration_s)
                vol = 0.24 if over else 0.36
                sfx_events.append({
                    "asset_id": "whoosh_transition",
                    "at_s": placed,
                    "reason": f"scene_transition:{setting}",
                    "volume": vol,
                    "ducked_under_speech": over,
                    "path": catalog["whoosh_transition"]["path"],
                    "license": "CC0-Original-Synthetic",
                })
                last_sfx_time["whoosh_transition"] = placed

        # Contextual foley detection from dialogue/action text
        chosen_foley: Optional[Tuple[str, float, str]] = None
        for pattern, asset_id, base_vol in _ACTION_KEYWORD_RULES:
            if pattern.search(text) and asset_id in catalog:
                chosen_foley = (asset_id, base_vol, "context_action")
                break
        if chosen_foley is None:
            explicit = _map_legacy_sfx_token(sl.get("sfx_cue") or sl.get("sfx"))
            if explicit and explicit in catalog:
                chosen_foley = (explicit, 0.42, "authored_cue")

        if chosen_foley:
            aid, base_vol, reason = chosen_foley
            cooldown = 3.2 if duration_s < 120.0 else 8.0
            if (st - last_sfx_time.get(aid, -99.0)) >= cooldown:
                # Place slightly after line start or before line start to avoid masking opening consonant
                target = max(0.02, en - 0.05) if "rustle" in aid or "thud" in aid else st - 0.08
                placed, over = _find_safe_gap_timestamp(target, speech_windows, duration_s)
                eff_vol = round(base_vol * (0.55 if over else 0.90), 3)
                sfx_events.append({
                    "asset_id": aid,
                    "at_s": placed,
                    "reason": reason,
                    "line_index": idx,
                    "volume": eff_vol,
                    "ducked_under_speech": over,
                    "path": catalog[aid]["path"],
                    "license": "CC0-Original-Synthetic",
                })
                last_sfx_time[aid] = placed

    if not ambience_segments:
        amb_id = "amb_daylight_town"
        ambience_segments.append({
            "asset_id": amb_id,
            "setting": "daylight_town",
            "start_s": 0.0,
            "end_s": round(duration_s, 3),
            "volume": 0.06,
            "path": (catalog.get(amb_id) or {}).get("path"),
            "license": "CC0-Original-Synthetic",
        })

    if not music_segments:
        mood_id = "mood_peaceful"
        music_segments.append({
            "asset_id": mood_id,
            "emotion": "neutral",
            "start_s": 0.0,
            "end_s": round(duration_s, 3),
            "volume": 0.16,
            "path": (catalog.get(mood_id) or {}).get("path"),
            "license": "CC0-Original-Synthetic",
        })

    return {
        "duration_s": round(duration_s, 3),
        "sfx_events": sorted(sfx_events, key=lambda e: e["at_s"]),
        "ambience_segments": ambience_segments,
        "music_segments": music_segments,
        "all_licensed": True,
    }
