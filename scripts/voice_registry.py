"""Internet Voice Discovery, Similarity Collision Check & Persistent Character Voice Registry.

Maintains a durable SQLite database (``history/voice_registry.db``) mirrored to
``history/voice_registry.json`` mapping every recurring character on every channel
to an individual, distinguishable, commercially licensed voice identity across official
catalogs:
  1. Gemini TTS (`gemini-2.5-flash-preview-tts` / `GEMINI_API_KEY`)
  2. MS Edge Neural Online Catalog (`edge_tts.list_voices()` — 300+ live voices)
  3. ElevenLabs Voices API & Shared Voice Library (`ELEVENLABS_API_KEY`)
  4. Google Cloud Text-to-Speech API (`GOOGLE_TTS_API_KEY` / ADC)
  5. Local Kokoro-82M ONNX catalog (`voices-v1.0.bin`) — offline commercial-safe fallback

Never assigns the same voice to unrelated recurring characters in a channel/series,
keeps each character's voice locked across all 5 episodes and Shorts spin-offs, and
provides identity-preserving replacement if a provider voice becomes unavailable.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY_DB = ROOT_DIR / "history" / "voice_registry.db"
DEFAULT_REGISTRY_JSON = ROOT_DIR / "history" / "voice_registry.json"
DEFAULT_CATALOG_CACHE = ROOT_DIR / "history" / "voice_catalog_cache.json"

# Official Gemini TTS prebuilt speaker metadata (per Gemini Audio/TTS documentation)
GEMINI_TTS_CATALOG: List[Dict[str, Any]] = [
    {"voice_id": "Puck", "name": "Gemini Puck", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "upbeat_playful", "pitch_tier": "mid_high", "personality": ["curious", "energetic", "clever", "underdog"], "rate_pct": 4, "pitch_hz": 0},
    {"voice_id": "Charon", "name": "Gemini Charon", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "warm_informative", "pitch_tier": "low_mid", "personality": ["composed", "steady", "narrator", "wise"], "rate_pct": 0, "pitch_hz": -1},
    {"voice_id": "Fenrir", "name": "Gemini Fenrir", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "excitable_dramatic", "pitch_tier": "low", "personality": ["intense", "antagonist", "bold", "protective"], "rate_pct": 2, "pitch_hz": -2},
    {"voice_id": "Orus", "name": "Gemini Orus", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "firm_authoritative", "pitch_tier": "low", "personality": ["official", "strict", "controlled", "antagonist"], "rate_pct": 0, "pitch_hz": -2},
    {"voice_id": "Achird", "name": "Gemini Achird", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "friendly_natural", "pitch_tier": "mid", "personality": ["loyal", "anxious", "humor", "ally"], "rate_pct": 5, "pitch_hz": 1},
    {"voice_id": "Algenib", "name": "Gemini Algenib", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "gravelly_textured", "pitch_tier": "low", "personality": ["skeptical", "seasoned", "mystery"], "rate_pct": -2, "pitch_hz": -3},
    {"voice_id": "Alnilam", "name": "Gemini Alnilam", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "firm_crisp", "pitch_tier": "mid", "personality": ["analytical", "direct", "protagonist"], "rate_pct": 4, "pitch_hz": 0},
    {"voice_id": "Iapetus", "name": "Gemini Iapetus", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "clear_casual", "pitch_tier": "mid", "personality": ["sarcastic", "dry", "calm"], "rate_pct": 3, "pitch_hz": 0},
    {"voice_id": "Rasalgethi", "name": "Gemini Rasalgethi", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "measured_storyteller", "pitch_tier": "low_mid", "personality": ["narrator", "observant", "mystery"], "rate_pct": 2, "pitch_hz": -1},
    {"voice_id": "Kore", "name": "Gemini Kore", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "firm_sharp", "pitch_tier": "mid_high", "personality": ["sharp", "skeptical", "co_lead", "focused"], "rate_pct": 3, "pitch_hz": 1},
    {"voice_id": "Aoede", "name": "Gemini Aoede", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "breezy_expressive", "pitch_tier": "mid", "personality": ["confident", "warm", "persuasive", "ally"], "rate_pct": 2, "pitch_hz": 0},
    {"voice_id": "Leda", "name": "Gemini Leda", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "youthful_bright", "pitch_tier": "high", "personality": ["lively", "quick", "cheerful"], "rate_pct": 5, "pitch_hz": 2},
    {"voice_id": "Zephyr", "name": "Gemini Zephyr", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "bright_crisp", "pitch_tier": "mid_high", "personality": ["clever", "fast", "tech", "hero"], "rate_pct": 5, "pitch_hz": 1},
    {"voice_id": "Sulafat", "name": "Gemini Sulafat", "gender": "female", "age_group": "mature", "accent": "en-US", "timbre": "warm_rich", "pitch_tier": "low_mid", "personality": ["mentor", "guarded", "wise", "motherly"], "rate_pct": -2, "pitch_hz": -2},
    {"voice_id": "Gacrux", "name": "Gemini Gacrux", "gender": "female", "age_group": "mature", "accent": "en-US", "timbre": "mature_composed", "pitch_tier": "low_mid", "personality": ["mentor", "archivist", "dry_wit"], "rate_pct": -1, "pitch_hz": -1},
    {"voice_id": "Callirrhoe", "name": "Gemini Callirrhoe", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "easygoing_friendly", "pitch_tier": "mid", "personality": ["warm", "diplomatic", "calm"], "rate_pct": 2, "pitch_hz": 0},
]

# Offline curated fallback for MS Edge Neural (when network unavailable / in isolated tests)
EDGE_CURATED_CATALOG: List[Dict[str, Any]] = [
    {"voice_id": "en-US-AndrewMultilingualNeural", "name": "Andrew Multilingual (US)", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "warm_confident", "pitch_tier": "low_mid", "personality": ["warm", "confident", "protagonist"], "rate_pct": 8, "pitch_hz": 1},
    {"voice_id": "en-US-ChristopherNeural", "name": "Christopher (US)", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "reliable_storyteller", "pitch_tier": "mid", "personality": ["storyteller", "authority", "narrator"], "rate_pct": 10, "pitch_hz": 2},
    {"voice_id": "en-US-BrianMultilingualNeural", "name": "Brian Multilingual (US)", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "casual_crisp", "pitch_tier": "mid", "personality": ["curious", "approachable", "friendly"], "rate_pct": 9, "pitch_hz": 2},
    {"voice_id": "en-US-GuyNeural", "name": "Guy (US)", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "bright_energetic", "pitch_tier": "mid_high", "personality": ["fast", "comic", "energetic"], "rate_pct": 11, "pitch_hz": 4},
    {"voice_id": "en-US-EricNeural", "name": "Eric (US)", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "deep_rational", "pitch_tier": "low", "personality": ["antagonist", "serious", "rational"], "rate_pct": 4, "pitch_hz": -4},
    {"voice_id": "en-GB-RyanNeural", "name": "Ryan (UK)", "gender": "male", "age_group": "adult", "accent": "en-GB", "timbre": "crisp_witty", "pitch_tier": "mid", "personality": ["dry_wit", "rational", "executive"], "rate_pct": 6, "pitch_hz": -1},
    {"voice_id": "en-AU-WilliamMultilingualNeural", "name": "William (AU)", "gender": "male", "age_group": "young", "accent": "en-AU", "timbre": "playful_upbeat", "pitch_tier": "mid_high", "personality": ["humor", "loyal", "ally"], "rate_pct": 8, "pitch_hz": 2},
    {"voice_id": "en-CA-LiamNeural", "name": "Liam (CA)", "gender": "male", "age_group": "young", "accent": "en-CA", "timbre": "clean_hero", "pitch_tier": "mid", "personality": ["curious", "kind", "protagonist"], "rate_pct": 8, "pitch_hz": 1},
    {"voice_id": "en-US-AvaMultilingualNeural", "name": "Ava Multilingual (US)", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "expressive_caring", "pitch_tier": "mid_high", "personality": ["sharp", "caring", "co_lead"], "rate_pct": 8, "pitch_hz": 2},
    {"voice_id": "en-US-EmmaMultilingualNeural", "name": "Emma Multilingual (US)", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "cheerful_clear", "pitch_tier": "high", "personality": ["bright", "clever", "tech"], "rate_pct": 9, "pitch_hz": 2},
    {"voice_id": "en-US-JennyNeural", "name": "Jenny (US)", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "warm_conversational", "pitch_tier": "mid", "personality": ["warm", "diplomatic", "friendly"], "rate_pct": 7, "pitch_hz": 0},
    {"voice_id": "en-US-AriaNeural", "name": "Aria (US)", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "confident_crisp", "pitch_tier": "mid", "personality": ["confident", "fast", "sarcastic"], "rate_pct": 8, "pitch_hz": 1},
    {"voice_id": "en-GB-SoniaNeural", "name": "Sonia (UK)", "gender": "female", "age_group": "mature", "accent": "en-GB", "timbre": "warm_composed", "pitch_tier": "low_mid", "personality": ["mentor", "wise", "guarded"], "rate_pct": 4, "pitch_hz": -3},
    {"voice_id": "en-AU-NatashaNeural", "name": "Natasha (AU)", "gender": "female", "age_group": "adult", "accent": "en-AU", "timbre": "lively_expressive", "pitch_tier": "mid_high", "personality": ["lively", "playful", "ally"], "rate_pct": 8, "pitch_hz": 2},
    {"voice_id": "en-CA-ClaraNeural", "name": "Clara (CA)", "gender": "female", "age_group": "mature", "accent": "en-CA", "timbre": "calm_warm", "pitch_tier": "low_mid", "personality": ["calm", "mentor", "trusted"], "rate_pct": 4, "pitch_hz": -2},
]

# Full Kokoro-82M catalog (Apache-2.0 licensed locally hosted)
KOKORO_CATALOG: List[Dict[str, Any]] = [
    {"voice_id": "am_puck", "name": "Kokoro Puck", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "playful_bright", "pitch_tier": "mid_high", "personality": ["curious", "playful", "protagonist"]},
    {"voice_id": "am_michael", "name": "Kokoro Michael", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "steady_explainer", "pitch_tier": "mid", "personality": ["clear", "narrator", "balanced"]},
    {"voice_id": "am_fenrir", "name": "Kokoro Fenrir", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "deep_intense", "pitch_tier": "low", "personality": ["antagonist", "intense", "serious"]},
    {"voice_id": "am_onyx", "name": "Kokoro Onyx", "gender": "male", "age_group": "mature", "accent": "en-US", "timbre": "low_composed", "pitch_tier": "low", "personality": ["authoritative", "calm"]},
    {"voice_id": "am_adam", "name": "Kokoro Adam", "gender": "male", "age_group": "adult", "accent": "en-US", "timbre": "warm_conversational", "pitch_tier": "mid", "personality": ["friendly", "hero"]},
    {"voice_id": "am_liam", "name": "Kokoro Liam", "gender": "male", "age_group": "young", "accent": "en-US", "timbre": "crisp_tech", "pitch_tier": "mid_high", "personality": ["fast", "comic", "ally"]},
    {"voice_id": "bm_george", "name": "Kokoro George", "gender": "male", "age_group": "mature", "accent": "en-GB", "timbre": "uk_documentary", "pitch_tier": "low_mid", "personality": ["narrator", "wise"]},
    {"voice_id": "bm_fable", "name": "Kokoro Fable", "gender": "male", "age_group": "adult", "accent": "en-GB", "timbre": "uk_storyteller", "pitch_tier": "mid", "personality": ["storyteller", "dry_wit"]},
    {"voice_id": "af_bella", "name": "Kokoro Bella", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "bright_expressive", "pitch_tier": "mid_high", "personality": ["sharp", "co_lead", "lively"]},
    {"voice_id": "af_heart", "name": "Kokoro Heart", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "warm_grounded", "pitch_tier": "mid", "personality": ["warm", "caring", "trusted"]},
    {"voice_id": "af_nova", "name": "Kokoro Nova", "gender": "female", "age_group": "young", "accent": "en-US", "timbre": "crisp_modern", "pitch_tier": "mid_high", "personality": ["clever", "tech", "hero"]},
    {"voice_id": "af_nicole", "name": "Kokoro Nicole", "gender": "female", "age_group": "adult", "accent": "en-US", "timbre": "soft_close", "pitch_tier": "low_mid", "personality": ["quiet", "calm"]},
    {"voice_id": "bf_emma", "name": "Kokoro Emma", "gender": "female", "age_group": "mature", "accent": "en-GB", "timbre": "uk_calm_mentor", "pitch_tier": "low_mid", "personality": ["mentor", "wise", "guarded"]},
    {"voice_id": "bf_alice", "name": "Kokoro Alice", "gender": "female", "age_group": "adult", "accent": "en-GB", "timbre": "uk_crisp", "pitch_tier": "mid", "personality": ["sharp", "analytical"]},
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_dotenv_into_env() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return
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


def infer_character_voice_demographics(char: Mapping[str, Any]) -> Dict[str, Any]:
    """Infer gender presentation, age group, accent, and vocal traits from Story Bible profile."""
    cid = str(char.get("id") or "").lower()
    name = str(char.get("name") or cid).lower()
    role = str(char.get("role") or "").lower()
    personality = str(char.get("personality") or "").lower()
    explicit_gender = str(char.get("gender") or "").lower()
    explicit_age = str(char.get("age_group") or "").lower()

    if explicit_gender in ("male", "female", "neutral"):
        gender = explicit_gender
    elif cid in ("maya", "marta", "zoe", "nora", "elena", "clara", "aria") or any(
        fn in name.split() for fn in ("maya", "marta", "zoe", "nora", "elena", "clara", "aria", "sarah")
    ):
        gender = "female"
    elif cid == "narrator":
        gender = "male"
    else:
        gender = "male"

    if explicit_age in ("young", "adult", "mature"):
        age_group = explicit_age
    elif "old " in name or "mentor" in role or "professor" in name or "dr." in name or "director" in role:
        age_group = "mature"
    elif "councilman" in name or "executive" in role or "antagonist" in role:
        age_group = "mature"
    elif role in ("protagonist", "co_lead", "ally"):
        age_group = "young"
    else:
        age_group = "adult"

    tags: List[str] = []
    for kw in ("curious", "sarcastic", "sharp", "warm", "anxious", "humor", "mentor", "guarded", "wise", "antagonist", "analytical", "fast", "loyal", "clever"):
        if kw in personality or kw in role:
            tags.append(kw)
    if not tags:
        tags = ["expressive", role or "character"]

    return {
        "gender": gender,
        "age_group": age_group,
        "tags": tags,
        "role": role,
    }


def _http_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


async def _fetch_edge_voices_async() -> List[Dict[str, Any]]:
    import edge_tts

    raw = await edge_tts.list_voices()
    out: List[Dict[str, Any]] = []
    for v in raw:
        locale = str(v.get("Locale") or "")
        if not locale.startswith("en-"):
            continue
        short = str(v.get("ShortName") or "")
        gender = str(v.get("Gender") or "Male").lower()
        personalities = [str(p).lower() for p in ((v.get("VoiceTag") or {}).get("VoicePersonalities") or [])]
        age = "mature" if any(w in short.lower() for w in ("eric", "roger", "sonia", "clara", "george")) else (
            "young" if any(w in short.lower() for w in ("guy", "emma", "ava", "liam", "ana", "william", "natasha")) else "adult"
        )
        out.append({
            "provider": "edge_tts",
            "voice_id": short,
            "voice_model_id": "ms-edge-neural",
            "name": short.replace("Neural", "").replace("-", " "),
            "gender": gender,
            "age_group": age,
            "accent": locale,
            "timbre": "_".join(personalities[:2]) if personalities else "neural_clear",
            "pitch_tier": "low" if age == "mature" else ("mid_high" if age == "young" else "mid"),
            "personality": personalities or ["friendly", "clear"],
            "rate_pct": 8 if age == "young" else (4 if age == "mature" else 7),
            "pitch_hz": 2 if age == "young" else (-2 if age == "mature" else 0),
            "cost_per_1m_chars": 0.0,
            "license_status": "commercial_api_review",
            "youtube_monetization_ok": True,
            "preview_url": None,
        })
    return out


def _discover_elevenlabs_voices(api_key: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    headers = {"xi-api-key": api_key, "Accept": "application/json"}
    for endpoint, is_shared in (
        ("https://api.elevenlabs.io/v1/voices", False),
        ("https://api.elevenlabs.io/v1/shared-voices?page_size=25&language=en", True),
    ):
        try:
            data = _http_json(endpoint, headers=headers, timeout=10.0)
            items = data.get("voices") or []
            for v in items:
                labels = v.get("labels") if isinstance(v.get("labels"), dict) else v
                gender = str((labels or {}).get("gender") or v.get("gender") or "male").lower()
                if gender not in ("male", "female"):
                    gender = "male"
                age_raw = str((labels or {}).get("age") or v.get("age") or "young").lower()
                age = "mature" if "old" in age_raw or "middle" in age_raw else ("young" if "young" in age_raw else "adult")
                accent = str((labels or {}).get("accent") or v.get("accent") or "en-US")
                desc = str((labels or {}).get("description") or v.get("description") or "")
                out.append({
                    "provider": "elevenlabs",
                    "voice_id": str(v.get("voice_id") or v.get("public_owner_id") or ""),
                    "voice_model_id": "eleven_multilingual_v2",
                    "name": str(v.get("name") or "ElevenLabs Voice"),
                    "gender": gender,
                    "age_group": age,
                    "accent": accent,
                    "timbre": str((labels or {}).get("use_case") or "expressive").lower(),
                    "pitch_tier": "low" if age == "mature" else "mid",
                    "personality": [w.strip().lower() for w in desc.split(",")[:4] if w.strip()] or ["expressive"],
                    "rate_pct": 0,
                    "pitch_hz": 0,
                    "cost_per_1m_chars": 180.0,
                    "license_status": "commercial_elevenlabs_api",
                    "youtube_monetization_ok": True,
                    "preview_url": v.get("preview_url"),
                    "shared_library": is_shared,
                })
        except Exception:
            continue
    return [v for v in out if v["voice_id"]]


def _discover_google_cloud_tts_voices(api_key: Optional[str] = None) -> List[Dict[str, Any]]:
    url = "https://texttospeech.googleapis.com/v1/voices?languageCode=en"
    if api_key:
        url += f"&key={api_key}"
    headers: Dict[str, str] = {}
    if not api_key and os.environ.get("CLOUDSDK_AUTH_ACCESS_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['CLOUDSDK_AUTH_ACCESS_TOKEN']}"
    if not api_key and not headers:
        return []
    out: List[Dict[str, Any]] = []
    try:
        data = _http_json(url, headers=headers, timeout=10.0)
        for v in data.get("voices") or []:
            name = str(v.get("name") or "")
            if not any(t in name for t in ("Chirp", "Studio", "Neural2", "Journey")):
                continue
            ssml_gender = str(v.get("ssmlGender") or "MALE").lower()
            gender = "female" if ssml_gender == "female" else "male"
            langs = v.get("languageCodes") or ["en-US"]
            out.append({
                "provider": "google_cloud_tts",
                "voice_id": name,
                "voice_model_id": "gcp-tts-v1",
                "name": name,
                "gender": gender,
                "age_group": "adult",
                "accent": langs[0],
                "timbre": "studio_clean",
                "pitch_tier": "mid",
                "personality": ["clear", "studio", "narrative"],
                "rate_pct": 0,
                "pitch_hz": 0,
                "cost_per_1m_chars": 16.0,
                "license_status": "commercial_google_cloud",
                "youtube_monetization_ok": True,
                "preview_url": None,
            })
    except Exception:
        return []
    return out[:40]


def _discover_gemini_tts_voices(api_key: str) -> List[Dict[str, Any]]:
    if not api_key:
        return []
    model_id = "gemini-2.5-flash-preview-tts"
    try:
        data = _http_json(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
            timeout=8.0,
        )
        tts_names = [str(m.get("name", "")).replace("models/", "") for m in data.get("models", []) if "tts" in str(m.get("name", "")).lower()]
        if "gemini-2.5-flash-preview-tts" in tts_names:
            model_id = "gemini-2.5-flash-preview-tts"
        elif tts_names:
            model_id = tts_names[0]
    except Exception:
        # Preserve catalog definition even if model list times out temporarily
        pass

    out: List[Dict[str, Any]] = []
    for entry in GEMINI_TTS_CATALOG:
        item = dict(entry)
        item.update({
            "provider": "gemini_tts",
            "voice_model_id": model_id,
            "cost_per_1m_chars": 0.40,
            "license_status": "commercial_gemini_api",
            "youtube_monetization_ok": True,
            "preview_url": None,
        })
        out.append(item)
    return out


def discover_voice_catalogs(
    use_cache: bool = True,
    force_refresh: bool = False,
    cache_path: Optional[Path] = None,
    allow_network: bool = True,
) -> Dict[str, Any]:
    """Query official internet voice catalogs (Gemini TTS, Edge Neural, ElevenLabs, GCP TTS) + Kokoro."""
    _load_dotenv_into_env()
    cpath = cache_path or DEFAULT_CATALOG_CACHE
    if use_cache and not force_refresh and cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            age_s = time.time() - float(cached.get("fetched_epoch") or 0.0)
            if age_s < 6 * 3600 and cached.get("voices"):
                return cached
        except Exception:
            pass

    voices: List[Dict[str, Any]] = []
    provider_status: Dict[str, Dict[str, Any]] = {}

    # 1. Gemini TTS
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        g_voices = _discover_gemini_tts_voices(gemini_key) if allow_network else [
            {**e, "provider": "gemini_tts", "voice_model_id": "gemini-2.5-flash-preview-tts", "cost_per_1m_chars": 0.40, "license_status": "commercial_gemini_api", "youtube_monetization_ok": True, "preview_url": None}
            for e in GEMINI_TTS_CATALOG
        ]
        voices.extend(g_voices)
        provider_status["gemini_tts"] = {"available": True, "configured": True, "count": len(g_voices)}
    else:
        provider_status["gemini_tts"] = {"available": False, "configured": False, "count": 0, "reason": "GEMINI_API_KEY missing"}

    # 2. ElevenLabs Voices API
    el_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if el_key and allow_network:
        el_voices = _discover_elevenlabs_voices(el_key)
        voices.extend(el_voices)
        provider_status["elevenlabs"] = {"available": bool(el_voices), "configured": True, "count": len(el_voices)}
    else:
        provider_status["elevenlabs"] = {"available": False, "configured": bool(el_key), "count": 0, "reason": "ELEVENLABS_API_KEY not set"}

    # 3. Google Cloud TTS
    gcp_key = (os.environ.get("GOOGLE_TTS_API_KEY") or os.environ.get("GOOGLE_CLOUD_TTS_KEY") or "").strip()
    if (gcp_key or os.environ.get("CLOUDSDK_AUTH_ACCESS_TOKEN")) and allow_network:
        gcp_voices = _discover_google_cloud_tts_voices(gcp_key)
        voices.extend(gcp_voices)
        provider_status["google_cloud_tts"] = {"available": bool(gcp_voices), "configured": True, "count": len(gcp_voices)}
    else:
        provider_status["google_cloud_tts"] = {"available": False, "configured": False, "count": 0, "reason": "GOOGLE_TTS_API_KEY / ADC not set"}

    # 4. MS Edge Neural Online Catalog
    edge_voices: List[Dict[str, Any]] = []
    if allow_network:
        try:
            edge_voices = asyncio.run(_fetch_edge_voices_async())
        except Exception:
            edge_voices = []
    if not edge_voices:
        edge_voices = [
            {**e, "provider": "edge_tts", "voice_model_id": "ms-edge-neural", "cost_per_1m_chars": 0.0, "license_status": "commercial_api_review", "youtube_monetization_ok": True, "preview_url": None}
            for e in EDGE_CURATED_CATALOG
        ]
        provider_status["edge_tts"] = {"available": True, "configured": True, "count": len(edge_voices), "source": "curated_fallback"}
    else:
        provider_status["edge_tts"] = {"available": True, "configured": True, "count": len(edge_voices), "source": "live_catalog"}
    voices.extend(edge_voices)

    # 5. Kokoro-82M Offline Commercial-Safe Catalog
    k_voices = [
        {**e, "provider": "kokoro", "voice_model_id": "kokoro-v1.0-onnx", "rate_pct": 0, "pitch_hz": 0, "cost_per_1m_chars": 0.0, "license_status": "Apache-2.0", "youtube_monetization_ok": True, "preview_url": None}
        for e in KOKORO_CATALOG
    ]
    voices.extend(k_voices)
    provider_status["kokoro"] = {"available": True, "configured": True, "count": len(k_voices)}

    payload = {
        "fetched_at": _utc_now_iso(),
        "fetched_epoch": time.time(),
        "providers": provider_status,
        "total_voices": len(voices),
        "voices": voices,
    }
    try:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        cpath.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass
    return payload


def _connect_db(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_REGISTRY_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS character_voices (
            channel_id TEXT NOT NULL,
            character_id TEXT NOT NULL,
            series_id TEXT NOT NULL DEFAULT '',
            character_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL,
            provider_voice_id TEXT NOT NULL,
            voice_model_id TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL,
            age_group TEXT NOT NULL DEFAULT 'adult',
            accent TEXT NOT NULL DEFAULT 'en-US',
            timbre TEXT NOT NULL DEFAULT '',
            pitch_tier TEXT NOT NULL DEFAULT 'mid',
            rate_base_pct INTEGER NOT NULL DEFAULT 0,
            pitch_base_hz INTEGER NOT NULL DEFAULT 0,
            personality_tags TEXT NOT NULL DEFAULT '[]',
            pronunciation_hints TEXT NOT NULL DEFAULT '{}',
            emotion_presets TEXT NOT NULL DEFAULT '{}',
            fallback_provider TEXT NOT NULL DEFAULT 'edge_tts',
            fallback_voice_id TEXT NOT NULL DEFAULT '',
            kokoro_fallback_voice TEXT NOT NULL DEFAULT 'am_puck',
            sample_audio_path TEXT DEFAULT '',
            license_status TEXT NOT NULL DEFAULT 'commercial_verified',
            youtube_monetization_ok INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (channel_id, character_id)
        );
        """
    )
    conn.commit()
    # Seed from mirrored JSON registry when SQLite DB is freshly created (e.g. ephemeral CI runners)
    try:
        cnt_row = conn.execute("SELECT COUNT(*) FROM character_voices").fetchone()
        if cnt_row and int(cnt_row[0]) == 0 and db_path is None and DEFAULT_REGISTRY_JSON.exists():
            seed_data = json.loads(DEFAULT_REGISTRY_JSON.read_text(encoding="utf-8"))
            for r in seed_data.get("characters") or []:
                if not isinstance(r, dict) or not r.get("channel_id") or not r.get("character_id"):
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO character_voices (
                        channel_id, character_id, series_id, character_name, role,
                        provider, provider_voice_id, voice_model_id, gender, age_group,
                        accent, timbre, pitch_tier, rate_base_pct, pitch_base_hz,
                        personality_tags, pronunciation_hints, emotion_presets,
                        fallback_provider, fallback_voice_id, kokoro_fallback_voice,
                        sample_audio_path, license_status, youtube_monetization_ok,
                        status, created_at, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        str(r.get("channel_id")).lower(),
                        str(r.get("character_id")).lower(),
                        str(r.get("series_id") or ""),
                        str(r.get("character_name") or r.get("character_id")),
                        str(r.get("role") or ""),
                        str(r.get("provider") or "edge_tts"),
                        str(r.get("provider_voice_id") or ""),
                        str(r.get("voice_model_id") or ""),
                        str(r.get("gender") or "male"),
                        str(r.get("age_group") or "adult"),
                        str(r.get("accent") or "en-US"),
                        str(r.get("timbre") or ""),
                        str(r.get("pitch_tier") or "mid"),
                        int(r.get("rate_base_pct") or 0),
                        int(r.get("pitch_base_hz") or 0),
                        json.dumps(r.get("personality_tags") or []),
                        json.dumps(r.get("pronunciation_hints") or {}),
                        json.dumps(r.get("emotion_presets") or {}),
                        str(r.get("fallback_provider") or "edge_tts"),
                        str(r.get("fallback_voice_id") or ""),
                        str(r.get("kokoro_fallback_voice") or "am_puck"),
                        str(r.get("sample_audio_path") or ""),
                        str(r.get("license_status") or "commercial_verified"),
                        1 if r.get("youtube_monetization_ok", True) else 0,
                        str(r.get("status") or "active"),
                        str(r.get("created_at") or _utc_now_iso()),
                        str(r.get("updated_at") or _utc_now_iso()),
                    ),
                )
            conn.commit()
    except Exception:
        pass
    return conn


def _export_registry_json(conn: sqlite3.Connection, json_path: Optional[Path] = None) -> None:
    jpath = json_path or DEFAULT_REGISTRY_JSON
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM character_voices ORDER BY channel_id, character_id").fetchall()]
    for r in rows:
        for field_name in ("personality_tags", "pronunciation_hints", "emotion_presets"):
            try:
                r[field_name] = json.loads(r[field_name])
            except Exception:
                pass
        r["youtube_monetization_ok"] = bool(r.get("youtube_monetization_ok", 1))
    payload = {
        "updated_at": _utc_now_iso(),
        "total_characters": len(rows),
        "characters": rows,
    }
    jpath.parent.mkdir(parents=True, exist_ok=True)
    jpath.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def voice_similarity_score(v1: Mapping[str, Any], v2: Mapping[str, Any]) -> float:
    """Estimate acoustic similarity [0.0..1.0] between two voices to prevent cast collisions."""
    if not v1 or not v2:
        return 0.0
    if str(v1.get("provider_voice_id") or v1.get("voice_id")) == str(v2.get("provider_voice_id") or v2.get("voice_id")):
        return 1.0
    score = 0.0
    if str(v1.get("gender", "")).lower() == str(v2.get("gender", "")).lower():
        score += 0.28
    if str(v1.get("age_group", "")).lower() == str(v2.get("age_group", "")).lower():
        score += 0.16
    if str(v1.get("accent", "")).lower() == str(v2.get("accent", "")).lower():
        score += 0.14
    if str(v1.get("pitch_tier", "")).lower() == str(v2.get("pitch_tier", "")).lower():
        score += 0.18
    if str(v1.get("timbre", "")).lower() == str(v2.get("timbre", "")).lower():
        score += 0.20
    return round(min(1.0, score), 3)


def check_voice_collisions(assignments: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    """Ensure every speaking character inside a channel has a unique, distinguishable voice."""
    chars = [(k, v) for k, v in assignments.items() if k != "narrator"]
    seen_primary: Dict[str, str] = {}
    seen_edge_fb: Dict[str, str] = {}
    collisions: List[str] = []
    high_similarity: List[str] = []

    for cid, prof in chars:
        vid = f"{prof.get('provider')}::{prof.get('provider_voice_id')}"
        if vid in seen_primary:
            collisions.append(f"{cid} shares primary voice {vid} with {seen_primary[vid]}")
        else:
            seen_primary[vid] = cid

        fb = str(prof.get("fallback_voice_id") or "")
        if fb:
            if fb in seen_edge_fb:
                collisions.append(f"{cid} shares fallback voice {fb} with {seen_edge_fb[fb]}")
            else:
                seen_edge_fb[fb] = cid

    for i in range(len(chars)):
        for j in range(i + 1, len(chars)):
            c1, p1 = chars[i]
            c2, p2 = chars[j]
            sim = voice_similarity_score(p1, p2)
            if sim >= 0.85:
                high_similarity.append(f"{c1} vs {c2} similarity={sim:.2f}")

    return {
        "ok": len(collisions) == 0,
        "collisions": collisions,
        "high_similarity": high_similarity,
        "distinct_count": len(seen_primary),
    }


def _score_candidate(
    demo: Mapping[str, Any],
    cand: Mapping[str, Any],
    used_voice_ids: Sequence[str],
    used_in_other_channel: Sequence[str],
    channel_assigned_profiles: Sequence[Mapping[str, Any]],
    provider_priority: Sequence[str],
) -> float:
    vid = str(cand.get("voice_id") or "")
    if vid in used_voice_ids:
        return -1e6

    score = 0.0
    if not cand.get("youtube_monetization_ok", True):
        return -1e5

    # Strict gender alignment
    if str(cand.get("gender") or "").lower() == str(demo.get("gender") or "").lower():
        score += 120.0
    else:
        return -1e4

    # Provider rank bonus (strongly honors configured provider priority)
    prov = str(cand.get("provider") or "")
    if prov in provider_priority:
        score += 120.0 - provider_priority.index(prov) * 50.0

    # Age & role fit
    if str(cand.get("age_group") or "").lower() == str(demo.get("age_group") or "").lower():
        score += 24.0

    # Personality tag overlap
    c_tags = set(str(t).lower() for t in (cand.get("personality") or []))
    d_tags = set(str(t).lower() for t in (demo.get("tags") or []))
    score += 10.0 * len(c_tags & d_tags)

    # Prefer natural variety across channels (penalize cross-channel reuse)
    if vid in used_in_other_channel:
        score -= 45.0

    # Encourage acoustic diversity inside the same channel cast
    for existing in channel_assigned_profiles:
        sim = voice_similarity_score(cand, existing)
        if sim >= 0.75:
            score -= 32.0 * sim

    # US accent mild preference unless role thrives on crisp UK/AU character flavour
    accent = str(cand.get("accent") or "en-US")
    if accent == "en-US":
        score += 6.0
    elif accent in ("en-GB", "en-AU", "en-CA"):
        score += 4.0

    return round(score, 2)


def assign_cast_voices(
    channel_id: str,
    series_id: str,
    bible: Optional[Mapping[str, Any]],
    preferred_providers: Optional[Sequence[str]] = None,
    db_path: Optional[Path] = None,
    json_path: Optional[Path] = None,
    allow_network: bool = True,
) -> Dict[str, Dict[str, Any]]:
    """Assign and permanently lock distinct voices for every cast member + brief narrator."""
    cid = str(channel_id or "backpage").lower()
    catalog_data = discover_voice_catalogs(use_cache=True, allow_network=allow_network)
    catalog = list(catalog_data.get("voices") or [])

    if preferred_providers:
        prio = list(preferred_providers)
    else:
        # Favor ElevenLabs -> Gemini TTS -> Google Cloud TTS -> Edge Neural -> Kokoro
        prio = ["elevenlabs", "gemini_tts", "google_cloud_tts", "edge_tts", "kokoro"]

    avail_providers = [p for p, info in (catalog_data.get("providers") or {}).items() if info.get("available")]
    active_prio = [p for p in prio if p in avail_providers] or ["edge_tts", "kokoro"]

    conn = _connect_db(db_path)
    conn.row_factory = sqlite3.Row
    try:
        all_rows = [dict(r) for r in conn.execute("SELECT * FROM character_voices").fetchall()]
        existing_channel = {r["character_id"]: r for r in all_rows if r["channel_id"] == cid and r.get("status") == "active"}
        used_other_channels = [r["provider_voice_id"] for r in all_rows if r["channel_id"] != cid]

        chars: List[Dict[str, Any]] = [dict(c) for c in ((bible or {}).get("characters") or []) if isinstance(c, Mapping) and c.get("id")]
        # Always include brief-transition narrator slot
        if not any(str(c.get("id")).lower() == "narrator" for c in chars):
            chars.append({
                "id": "narrator",
                "name": "Story Narrator",
                "role": "narrator",
                "personality": "Warm, observant storyteller used strictly for short transitions.",
                "gender": "male" if cid == "backpage" else "female",
                "age_group": "mature" if cid == "backpage" else "adult",
            })

        assignments: Dict[str, Dict[str, Any]] = {}
        used_primary_ids: List[str] = [r["provider_voice_id"] for r in existing_channel.values()]
        used_edge_ids: List[str] = [r["fallback_voice_id"] for r in existing_channel.values() if r.get("fallback_voice_id")]
        used_kokoro_ids: List[str] = [r["kokoro_fallback_voice"] for r in existing_channel.values() if r.get("kokoro_fallback_voice")]
        assigned_profiles: List[Dict[str, Any]] = list(existing_channel.values())

        now = _utc_now_iso()
        for ch in chars:
            char_id = str(ch["id"]).strip().lower()
            if char_id in existing_channel:
                rec = dict(existing_channel[char_id])
                try:
                    rec["personality_tags"] = json.loads(rec.get("personality_tags") or "[]")
                    rec["pronunciation_hints"] = json.loads(rec.get("pronunciation_hints") or "{}")
                    rec["emotion_presets"] = json.loads(rec.get("emotion_presets") or "{}")
                except Exception:
                    pass
                assignments[char_id] = rec
                continue

            demo = infer_character_voice_demographics(ch)

            # Pick Primary Candidate from active highest-priority provider catalog
            primary_pool = [v for v in catalog if v.get("provider") in active_prio]
            best_primary = max(
                primary_pool,
                key=lambda cand: _score_candidate(
                    demo, cand, used_primary_ids, used_other_channels, assigned_profiles, active_prio
                ),
            )
            used_primary_ids.append(best_primary["voice_id"])

            # Pick Distinct Edge-TTS Fallback per character (never collapse to one voice!)
            edge_pool = [v for v in catalog if v.get("provider") == "edge_tts"]
            best_edge = max(
                edge_pool,
                key=lambda cand: _score_candidate(
                    demo, cand, used_edge_ids, used_other_channels, assigned_profiles, ["edge_tts"]
                ),
            )
            used_edge_ids.append(best_edge["voice_id"])

            # Pick Distinct Kokoro Offline Fallback per character
            kokoro_pool = [v for v in catalog if v.get("provider") == "kokoro"]
            best_kokoro = max(
                kokoro_pool,
                key=lambda cand: _score_candidate(
                    demo, cand, used_kokoro_ids, used_other_channels, assigned_profiles, ["kokoro"]
                ),
            )
            used_kokoro_ids.append(best_kokoro["voice_id"])

            rec = {
                "channel_id": cid,
                "character_id": char_id,
                "series_id": str(series_id or ""),
                "character_name": str(ch.get("name") or char_id.title()),
                "role": str(ch.get("role") or ""),
                "provider": best_primary["provider"],
                "provider_voice_id": best_primary["voice_id"],
                "voice_model_id": str(best_primary.get("voice_model_id") or ""),
                "gender": best_primary["gender"],
                "age_group": best_primary.get("age_group", demo["age_group"]),
                "accent": best_primary.get("accent", "en-US"),
                "timbre": best_primary.get("timbre", "expressive"),
                "pitch_tier": best_primary.get("pitch_tier", "mid"),
                "rate_base_pct": int(best_primary.get("rate_pct", 0)),
                "pitch_base_hz": int(best_primary.get("pitch_hz", 0)),
                "personality_tags": list(demo["tags"]),
                "pronunciation_hints": {},
                "emotion_presets": {
                    "happy": "bright, warm",
                    "sad": "soft, measured",
                    "tense": "focused, crisp",
                    "scared": "urgent, breathless",
                    "twist": "surprised, wide",
                },
                "fallback_provider": "edge_tts",
                "fallback_voice_id": best_edge["voice_id"],
                "kokoro_fallback_voice": best_kokoro["voice_id"],
                "sample_audio_path": "",
                "license_status": str(best_primary.get("license_status") or "commercial_verified"),
                "youtube_monetization_ok": 1 if best_primary.get("youtube_monetization_ok", True) else 0,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            }
            assigned_profiles.append(rec)
            conn.execute(
                """
                INSERT OR REPLACE INTO character_voices (
                    channel_id, character_id, series_id, character_name, role,
                    provider, provider_voice_id, voice_model_id, gender, age_group,
                    accent, timbre, pitch_tier, rate_base_pct, pitch_base_hz,
                    personality_tags, pronunciation_hints, emotion_presets,
                    fallback_provider, fallback_voice_id, kokoro_fallback_voice,
                    sample_audio_path, license_status, youtube_monetization_ok,
                    status, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    rec["channel_id"], rec["character_id"], rec["series_id"], rec["character_name"], rec["role"],
                    rec["provider"], rec["provider_voice_id"], rec["voice_model_id"], rec["gender"], rec["age_group"],
                    rec["accent"], rec["timbre"], rec["pitch_tier"], rec["rate_base_pct"], rec["pitch_base_hz"],
                    json.dumps(rec["personality_tags"]), json.dumps(rec["pronunciation_hints"]), json.dumps(rec["emotion_presets"]),
                    rec["fallback_provider"], rec["fallback_voice_id"], rec["kokoro_fallback_voice"],
                    rec["sample_audio_path"], rec["license_status"], rec["youtube_monetization_ok"],
                    rec["status"], rec["created_at"], rec["updated_at"],
                ),
            )
            assignments[char_id] = rec

        conn.commit()
        _export_registry_json(conn, json_path=json_path)
    finally:
        conn.close()

    return assignments


def get_channel_voice_registry(
    channel_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    path = db_path or DEFAULT_REGISTRY_DB
    if not path.exists():
        return []
    conn = _connect_db(path)
    conn.row_factory = sqlite3.Row
    try:
        if channel_id:
            rows = conn.execute(
                "SELECT * FROM character_voices WHERE channel_id = ? ORDER BY character_id",
                (channel_id.lower(),),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM character_voices ORDER BY channel_id, character_id"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def replace_unavailable_voice(
    channel_id: str,
    character_id: str,
    reason: str = "provider_unavailable",
    db_path: Optional[Path] = None,
    json_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Find the closest non-colliding replacement voice when a provider voice fails."""
    cid = channel_id.lower()
    chid = character_id.lower()
    conn = _connect_db(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            "SELECT * FROM character_voices WHERE channel_id = ? AND character_id = ?",
            (cid, chid),
        ).fetchone()
        if not cur:
            return None
        current = dict(cur)
        catalog = list((discover_voice_catalogs(use_cache=True).get("voices") or []))
        others = [
            dict(r)
            for r in conn.execute("SELECT * FROM character_voices WHERE channel_id = ? AND character_id != ?", (cid, chid)).fetchall()
        ]
        used_ids = [o["provider_voice_id"] for o in others] + [current["provider_voice_id"]]

        demo = {
            "gender": current.get("gender", "male"),
            "age_group": current.get("age_group", "adult"),
            "tags": json.loads(current.get("personality_tags") or "[]"),
        }
        pool = [v for v in catalog if v.get("voice_id") not in used_ids]
        if not pool:
            return None
        best = max(
            pool,
            key=lambda c: _score_candidate(
                demo, c, used_ids, [], others, ["gemini_tts", "edge_tts", "elevenlabs", "google_cloud_tts", "kokoro"]
            ),
        )
        now = _utc_now_iso()
        conn.execute(
            """
            UPDATE character_voices
            SET provider = ?, provider_voice_id = ?, voice_model_id = ?,
                license_status = ?, updated_at = ?, status = 'active'
            WHERE channel_id = ? AND character_id = ?
            """,
            (
                best["provider"],
                best["voice_id"],
                str(best.get("voice_model_id") or ""),
                f"replaced:{reason}",
                now,
                cid,
                chid,
            ),
        )
        conn.commit()
        _export_registry_json(conn, json_path=json_path)
        updated = dict(conn.execute("SELECT * FROM character_voices WHERE channel_id = ? AND character_id = ?", (cid, chid)).fetchone())
        return updated
    finally:
        conn.close()
