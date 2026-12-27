"""Long-Form Video Script Generator (16:9, Minimum 13 to 15+ Minutes).

Strictly enforces:
- Minimum duration: 13 minutes (780 seconds). Target: 15 to 18 minutes.
- Minimum word count: 2,620+ words (and >= 2,350 words / >= 780s across 150-190 narrative cuts).
- Coherent 5-Act Single-Episode Narrative Architecture backed by Story Bible:
  Act I:   World, Rule Hook & Stakes
  Act II:  Investigation, Humor & Escalating Complications
  Act III: Hidden Truth & Relationship Shift
  Act IV:  Countdown Crisis, Climax & Hard Choices
  Act V:   Twist Payoff, Emotional Resolution & Series Relay
- Structured line schema:
  {text, caps, emotion, speaker, cast, setting, shot, tension, sfx, [break]}
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

MIN_LONG_WORDS = 2620
TARGET_LONG_WORDS = 2760
WORDS_PER_MINUTE = 190.0
MIN_LONG_DURATION_SECONDS = 780.0  # Exactly 13 minutes
ROOT_DIR = Path(__file__).resolve().parent.parent

GEMINI_MODELS: Tuple[str, ...] = (
    "gemini-3.1-flash-lite-preview",
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
)

try:
    from scripts.in_this_town import build_long_prompt
except ImportError:  # pragma: no cover - direct scripts/ execution
    try:
        from in_this_town import build_long_prompt
    except ImportError:
        build_long_prompt = None

try:
    from scripts import story_bible as _sb
except ImportError:  # pragma: no cover - direct scripts/ execution
    try:
        import story_bible as _sb
    except ImportError:
        _sb = None

try:
    from scripts import dialogue_engine as _de
except ImportError:  # pragma: no cover - direct scripts/ execution
    try:
        import dialogue_engine as _de
    except ImportError:
        _de = None

VALID_EMOTIONS: Tuple[str, ...] = (
    "hook",
    "curious",
    "happy",
    "tense",
    "scared",
    "sad",
    "determined",
    "smug",
    "twist",
    "triumph",
    "warm",
    "neutral",
)
VALID_SETTINGS: Tuple[str, ...] = (
    "daylight_town",
    "classroom_warm",
    "bus_interior",
    "twilight_plaza",
    "lab_studio",
    "home_living",
    "park_path",
)
VALID_SHOTS: Tuple[str, ...] = (
    "establishing",
    "medium",
    "closeup",
    "two_shot",
    "over_shoulder",
    "hero_pose",
)
VALID_SFX: Tuple[Optional[str], ...] = (
    None,
    "whoosh",
    "pop",
    "tick",
    "chime",
    "alarm",
    "subdrop",
    "sparkle",
    "bam",
    "huss",
)

_EMOTION_SYNONYMS: Dict[str, str] = {
    "shocked": "twist",
    "shock": "twist",
    "surprised": "twist",
    "worried": "tense",
    "anxious": "tense",
    "nervous": "tense",
    "panic": "scared",
    "afraid": "scared",
    "fear": "scared",
    "joy": "happy",
    "excited": "triumph",
    "proud": "triumph",
    "hopeful": "warm",
    "relief": "warm",
    "grateful": "warm",
    "confident": "smug",
    "cocky": "smug",
    "angry": "determined",
    "brave": "determined",
    "grief": "sad",
    "hurt": "sad",
    "heartbroken": "sad",
    "wonder": "curious",
    "intrigued": "curious",
}

_SETTING_SYNONYMS: Dict[str, str] = {
    "town": "daylight_town",
    "street": "daylight_town",
    "classroom": "classroom_warm",
    "school": "classroom_warm",
    "room": "classroom_warm",
    "bus": "bus_interior",
    "shuttle": "bus_interior",
    "plaza": "twilight_plaza",
    "clocktower": "twilight_plaza",
    "midnight": "twilight_plaza",
    "studio": "lab_studio",
    "lab": "lab_studio",
    "office": "lab_studio",
    "home": "home_living",
    "house": "home_living",
    "living": "home_living",
    "park": "park_path",
    "garden": "park_path",
}


def _load_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip("\"' ")
    return ""


def _wc(lines: Sequence[Mapping[str, Any]]) -> int:
    return sum(len(str(l.get("text", "")).split()) for l in lines)


def estimate_script_duration(lines, wpm=WORDS_PER_MINUTE, avg_pause_per_line=0.35, lead_outro=2.0) -> float:
    """Accurately estimate speech runtime in seconds given script lines and pause timings."""
    words = _wc(lines)
    speech_seconds = (words / wpm) * 60.0
    pause_seconds = len(lines) * avg_pause_per_line
    return speech_seconds + pause_seconds + lead_outro


def _should_skip_gemini() -> bool:
    """Skip live network calls under pytest unless FACELESS_FORCE_GEMINI=1 is explicitly set."""
    if os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1":
        return True
    if os.environ.get("FACELESS_FORCE_GEMINI") == "1":
        return False
    return (
        "PYTEST_CURRENT_TEST" in os.environ
        or ("unittest" in sys.modules and "pytest" in sys.modules)
    )


def _norm_emotion(val: Any, text: str = "", idx: int = 0, total: int = 1) -> str:
    if isinstance(val, str):
        v = val.strip().lower()
        if v in VALID_EMOTIONS:
            return v
        if v in _EMOTION_SYNONYMS:
            return _EMOTION_SYNONYMS[v]
    low = text.lower()
    if idx == 0:
        return "hook"
    if any(w in low for w in ("suddenly", "turned out", "all along", "wait—", "twist", "instead")):
        return "twist"
    if any(w in low for w in ("alarm", "countdown", "trapped", "racing", "panic", "trembl")):
        return "scared"
    if any(w in low for w in ("forgave", "smile", "warm", "thank", "friend", "sunrise", "saved")):
        return "warm"
    if any(w in low for w in ("cheer", "victory", "unlocked", "triumph", "restored", "won")):
        return "triumph"
    if any(w in low for w in ("hurt", "sorry", "alone", "lost", "quietly", "regret")):
        return "sad"
    if any(w in low for w in ("refused", "decided", "stepped forward", "steady", "promised")):
        return "determined"
    if any(w in low for w in ("smirk", "boast", "brag", "shortcut", "effortless")):
        return "smug"
    if any(w in low for w in ("laugh", "grin", "happy", "celebrat")):
        return "happy"
    if any(w in low for w in ("shadow", "warning", "frozen", "locked", "risk", "pressure")):
        return "tense"
    if "?" in text or any(w in low for w in ("why ", "how ", "clue", "noticed", "wonder")):
        return "curious"
    prog = idx / max(total - 1, 1)
    if prog < 0.25:
        return "curious"
    if prog < 0.7:
        return "tense"
    return "warm"


def _norm_setting(val: Any, text: str = "", cid: str = "backpage") -> str:
    if isinstance(val, str):
        v = val.strip().lower()
        if v in VALID_SETTINGS:
            return v
        for key, target in _SETTING_SYNONYMS.items():
            if key in v:
                return target
    low = text.lower()
    if any(w in low for w in ("bus", "shuttle", "aisle", "commute")):
        return "bus_interior"
    if any(w in low for w in ("classroom", "locker", "desk", "chalkboard", "room nine", "hallway")):
        return "classroom_warm"
    if any(w in low for w in ("plaza", "clocktower", "midnight", "dusk", "lantern", "courtyard")):
        return "twilight_plaza"
    if any(w in low for w in ("studio", "server", "whiteboard", "workbook", "terminal", "lab")):
        return "lab_studio"
    if any(w in low for w in ("porch", "living room", "kitchen", "sofa", "bedroom", "dinner")):
        return "home_living"
    if any(w in low for w in ("park", "bench", "trail", "trees", "oak")):
        return "park_path"
    return "daylight_town" if cid == "backpage" else "lab_studio"


def _norm_shot(val: Any, emotion: str, cast: List[str], idx: int) -> str:
    if isinstance(val, str) and val.strip().lower() in VALID_SHOTS:
        return val.strip().lower()
    if idx == 0:
        return "establishing"
    if emotion in ("hook", "twist", "scared", "sad"):
        return "closeup"
    if emotion in ("triumph", "determined"):
        return "hero_pose"
    if len(cast) >= 2:
        return "two_shot" if idx % 2 == 0 else "over_shoulder"
    return "medium"


def _norm_tension(val: Any, emotion: str, idx: int, total: int) -> float:
    if val is not None:
        try:
            f = float(val)
            return round(max(0.0, min(1.0, f)), 2)
        except (TypeError, ValueError):
            pass
    base_by_emotion = {
        "hook": 0.45,
        "curious": 0.40,
        "happy": 0.25,
        "warm": 0.25,
        "neutral": 0.30,
        "smug": 0.50,
        "tense": 0.70,
        "determined": 0.75,
        "sad": 0.65,
        "scared": 0.88,
        "twist": 0.92,
        "triumph": 0.55,
    }
    prog = idx / max(total - 1, 1)
    arc_boost = 0.12 if 0.55 <= prog <= 0.85 else (-0.08 if prog > 0.88 else 0.0)
    raw = base_by_emotion.get(emotion, 0.4) + arc_boost
    return round(max(0.05, min(0.98, raw)), 2)


def _norm_sfx(val: Any, emotion: str, idx: int, total: int) -> Optional[str]:
    valid_non_none = {s for s in VALID_SFX if s is not None}
    if val is None:
        return None
    if isinstance(val, str):
        v = val.strip().lower()
        if not v or v == "null" or v == "none":
            return None
        if v in valid_non_none:
            return v
    if idx == total - 1 and emotion == "twist":
        return "huss"
    if emotion == "twist":
        return "bam"
    if emotion == "scared":
        return "alarm"
    if emotion == "hook":
        return "whoosh"
    if emotion == "triumph":
        return "chime"
    return None


def _resolve_cast_and_speaker(
    item: Mapping[str, Any],
    text: str,
    bible: Optional[Mapping[str, Any]],
) -> Tuple[str, List[str]]:
    chars = list((bible or {}).get("characters") or [])
    valid_ids = [str(c["id"]).lower() for c in chars if c.get("id")]
    id_set = set(valid_ids)
    first_to_id = {
        str(c.get("name", "")).split()[0].lower(): str(c["id"]).lower()
        for c in chars
        if c.get("name") and c.get("id")
    }

    speaker = "narrator"
    raw_sp = item.get("speaker")
    if isinstance(raw_sp, str) and raw_sp.strip():
        sp_low = raw_sp.strip().lower()
        if sp_low == "narrator":
            speaker = "narrator"
        elif sp_low in id_set:
            speaker = sp_low
        elif sp_low in first_to_id:
            speaker = first_to_id[sp_low]

    cast: List[str] = []
    raw_cast = item.get("cast")
    if isinstance(raw_cast, list):
        for member in raw_cast:
            m_low = str(member).strip().lower()
            resolved = m_low if m_low in id_set else first_to_id.get(m_low)
            if resolved and resolved not in cast:
                cast.append(resolved)

    low_text = text.lower()
    for first_n, cid in first_to_id.items():
        if re.search(rf"\b{re.escape(first_n)}\b", low_text) and cid not in cast:
            cast.append(cid)

    if speaker != "narrator" and speaker not in cast:
        cast.insert(0, speaker)

    if not cast and valid_ids:
        cast = [valid_ids[0]]
    return speaker, cast


def _enrich_script_lines(
    lines: Sequence[Mapping[str, Any]],
    cid: str,
    bible: Optional[Mapping[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Normalize every script line to carry valid structured storytelling metadata."""
    items = [dict(x) for x in lines if isinstance(x, Mapping) and str(x.get("text", "")).strip()]
    total = len(items)
    name_map = {
        str(c["id"]).lower(): str(c.get("name") or c["id"])
        for c in ((bible or {}).get("characters") or [])
        if isinstance(c, Mapping) and c.get("id")
    }
    enriched: List[Dict[str, Any]] = []
    for idx, item in enumerate(items):
        text = str(item["text"]).strip()
        caps = str(item.get("caps") or "SCENE *BEAT | STORY *MOMENT").strip()
        emotion = _norm_emotion(item.get("emotion"), text=text, idx=idx, total=total)
        speaker, cast = _resolve_cast_and_speaker(item, text, bible)
        if speaker != "narrator" and _de is not None:
            text = _de.strip_reporting_tags(text, name_map.get(speaker, ""))
        setting = _norm_setting(item.get("setting"), text=text, cid=cid)
        shot = _norm_shot(item.get("shot"), emotion=emotion, cast=cast, idx=idx)
        tension = _norm_tension(item.get("tension"), emotion=emotion, idx=idx, total=total)

        if "sfx" in item:
            sfx = _norm_sfx(item.get("sfx"), emotion=emotion, idx=idx, total=total)
        else:
            if idx == 0:
                sfx = "whoosh"
            elif emotion == "twist" and idx >= total - 3:
                sfx = "huss"
            elif emotion == "twist":
                sfx = "bam"
            elif emotion == "scared" and idx % 5 == 0:
                sfx = "alarm"
            elif emotion == "triumph" and idx % 4 == 0:
                sfx = "chime"
            elif idx % 9 == 0:
                sfx = "tick"
            else:
                sfx = None

        out: Dict[str, Any] = {
            "text": text,
            "caps": caps,
            "emotion": emotion,
            "speaker": speaker,
            "cast": cast,
            "setting": setting,
            "shot": shot,
            "tension": tension,
            "sfx": sfx,
        }
        for passthrough in ("line_type", "action_cue", "delivery_style", "pause_before", "gap", "sfx_cue"):
            if item.get(passthrough) is not None:
                out[passthrough] = item[passthrough]
        if item.get("break") is not None:
            out["break"] = bool(item["break"])
        enriched.append(out)
    return enriched


def _parse_gemini_json_list(raw_text: str) -> Optional[List[Dict[str, Any]]]:
    """Parse Gemini JSON output cleanly even if wrapped in markdown fences or {'lines': ...}."""
    cleaned = str(raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    parsed = json.loads(cleaned)
    if isinstance(parsed, Mapping) and isinstance(parsed.get("lines"), list):
        parsed = parsed["lines"]
    if not isinstance(parsed, list):
        return None
    valid = [item for item in parsed if isinstance(item, dict) and str(item.get("text", "")).strip()]
    return valid


def _post_gemini_json(
    model_name: str,
    api_key: str,
    payload: bytes,
    timeout: int = 60,
    max_retries: int = 3,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """POST to Gemini generateContent with x-goog-api-key header & bounded backoff on 429/503."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    sleeper = sleep_fn if sleep_fn is not None else time.sleep
    base_backoff = 1.0
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data, ""
        except urllib.error.HTTPError as exc:
            code = getattr(exc, "code", 0)
            if code in (429, 503) and attempt < max_retries:
                delay = min(8.0, base_backoff * (2 ** attempt))
                sleeper(delay)
                continue
            return None, f"HTTP {code}"
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < max_retries:
                delay = min(8.0, base_backoff * (2 ** attempt))
                sleeper(delay)
                continue
            return None, type(exc).__name__
        except Exception as exc:
            return None, type(exc).__name__
    return None, "exhausted retries"


def _accumulate_usage(usage_acc: Dict[str, Any], data: Mapping[str, Any], model_name: str) -> None:
    """Capture Gemini usageMetadata token counts cleanly."""
    meta = data.get("usageMetadata")
    usage_acc["calls"] += 1
    if model_name not in usage_acc["models"]:
        usage_acc["models"].append(model_name)
    if isinstance(meta, Mapping):
        pt = int(meta.get("promptTokenCount", 0) or 0)
        ct = int(meta.get("candidatesTokenCount", 0) or 0)
        tt = int(meta.get("thoughtsTokenCount", 0) or 0)
        tot = int(meta.get("totalTokenCount", 0) or (pt + ct + tt))
        usage_acc["prompt_tokens"] += pt
        usage_acc["candidates_tokens"] += ct
        usage_acc["thoughts_tokens"] += tt
        usage_acc["total_tokens"] += tot
        usage_acc["usage_metadata"].append(dict(meta))


def _zero_token_usage(provider: str = "offline") -> Dict[str, Any]:
    return {
        "provider": provider,
        "models": [],
        "calls": 0,
        "prompt_tokens": 0,
        "candidates_tokens": 0,
        "thoughts_tokens": 0,
        "total_tokens": 0,
        "usage_metadata": [],
    }


def _generate_gemini_longform_script(
    cid: str,
    topic: str,
    series_info: Optional[Mapping[str, Any]] = None,
    bible: Optional[Mapping[str, Any]] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> Optional[Tuple[List[Dict[str, Any]], Dict[str, Any]]]:
    """Generate a coherent 5-Act long-form episode script via Gemini REST API.

    Uses ``x-goog-api-key`` header auth, production models with bounded backoff on
    429/503, Act-by-Act continuity generation when needed to hit 2,350-2,760+ words,
    and returns ``(lines, token_usage)`` or ``None`` if unavailable/failed.
    """
    if _should_skip_gemini():
        return None
    api_key = _load_gemini_api_key()
    if not api_key:
        return None

    ep_num = int((series_info or {}).get("episode", 1) or 1)
    tot_ep = int((series_info or {}).get("total_episodes", 5) or 5)
    stitle = str((series_info or {}).get("series_title") or (bible or {}).get("series_title") or topic)
    cliff = str((series_info or {}).get("cliffhanger") or "")
    bible_ctx = _sb.format_story_bible_prompt_context(bible, episode_num=ep_num) if (_sb and bible) else ""

    palette_note = (
        "Visual tone: warm mystery amber and twilight slate (candle/lantern warmth, wooden interiors, chalk maps) — NEVER neon or cyberpunk."
        if cid == "backpage"
        else "Visual tone: bright colorful daylight studio and sunlit town (cobalt blue, emerald green, warm amber) — NEVER dark neon or cyberpunk."
    )
    town_rules = build_long_prompt(topic, cid, series_info=series_info) if build_long_prompt else ""

    acts = [
        (1, "Act I: Cold-Open Hook, World Rule & Character Stakes", "Start on line 1 with 'In this town,' or 'In this world,'. Introduce the core rule visually, establish characters and humor, and spark the episode crisis.", 540),
        (2, "Act II: Investigation, Banter & Escalating Complications", "Characters test a rule loophole in recurring locations, share funny/warm dialogue, hit a painful snag from the antagonist, and uncover a physical clue.", 560),
        (3, "Act III: Revelations & Relationship Shift", "A buried secret surfaces, shaking trust between allies and shifting emotional tone from confident to tense/vulnerable.", 560),
        (4, "Act IV: Countdown Climax & Hard Choice", "Peak tension crisis with countdown/alarms, failed initial attempt, and the lead making a hard personal sacrifice to protect allies.", 560),
        (5, "Act V: Twist Reveal, Warm Resolution & Relay", f"Flip the opening rule with an earned twist, heal damaged trust warmly, pay off the early clue, and close cleanly on: {cliff or 'the next chapter teaser'}.", 540),
    ]

    usage_acc = _zero_token_usage(provider="gemini")
    collected_lines: List[Dict[str, Any]] = []
    chosen_model: Optional[str] = None

    for act_num, act_name, act_goal, act_target_words in acts:
        recent_tail = "\n".join(
            f"- [{l.get('speaker', 'narrator')} | {l.get('emotion', 'neutral')}] {l['text']}"
            for l in collected_lines[-4:]
        )
        prompt = (
            f"Write {act_name} of Episode {ep_num}/{tot_ep} ('{topic}') in the connected 5-episode series '{stitle}'.\n"
            f"{palette_note}\n"
            f"Act Goal: {act_goal}\n"
            f"{bible_ctx}\n"
            + (f"Previous lines (continue seamlessly without repeating):\n{recent_tail}\n" if recent_tail else "")
            + "\nSTRICT RULES:\n"
            f"- Target ~{act_target_words} spoken words across ~30 to 36 crisp lines for THIS Act (do NOT write 'Story 1', 'Story 2', 'Compilation', or repeat earlier beats).\n"
            "- DIALOGUE-FIRST INTERACTIVE STORYTELLING (>=70% CHARACTER DIALOGUE): write natural, direct, conversational back-and-forth dialogue between Story Bible characters with explicit 'speaker' character IDs. Reserve 'narrator' strictly for the Act 1 opening hook and brief scene/act transitions.\n"
            "- NO REPORTING TAGS IN SPEECH: write ONLY spoken words in 'text' for character lines—NEVER include third-person tags like 'Maya warns' or 'Owen whispers'.\n"
            "- CONTEXTUAL ACTION CUES: weave concrete physical actions into lines and 'action_cue' (footsteps, doors, notebooks, clocks, bells, chalk, keyboards, coins) so contextual SFX fires naturally.\n"
            "- Write numbers the way they are spoken ('twenty', 'three AM', 'one hundred').\n"
            "- Every line MUST be a JSON object with keys: "
            "'text', 'caps' (3-5 words with *emphasis*), 'emotion' (one of hook|curious|happy|tense|scared|sad|determined|smug|twist|triumph|warm|neutral), "
            "'speaker' (character id from Story Bible or 'narrator' for hook/transitions only), 'line_type' ('dialogue'|'transition'|'narration'), "
            "'cast' (array of visible character ids), "
            "'setting' (daylight_town|classroom_warm|bus_interior|twilight_plaza|lab_studio|home_living|park_path), "
            "'shot' (establishing|medium|closeup|two_shot|over_shoulder|hero_pose), "
            "'tension' (float 0.0..1.0), 'sfx' (null|whoosh|pop|tick|chime|alarm|subdrop|sparkle|bam|huss), "
            "'action_cue' (optional physical SFX hint like footsteps/door/notebook/clock/bell/chalk/keyboard/coins).\n"
            "- Return ONLY a valid JSON array.\n"
            + (f"\nFormat reference:\n{town_rules}" if act_num == 1 and town_rules else "")
        )

        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.72,
            },
        }).encode("utf-8")

        model_order = (chosen_model,) + tuple(m for m in GEMINI_MODELS if m != chosen_model) if chosen_model else GEMINI_MODELS
        act_parsed: Optional[List[Dict[str, Any]]] = None

        for model_name in model_order:
            data, err_reason = _post_gemini_json(
                model_name=model_name,
                api_key=api_key,
                payload=payload,
                timeout=60,
                max_retries=3,
                sleep_fn=sleep_fn,
            )
            if not data:
                print(f"[{cid}] Gemini ({model_name}) Act {act_num} skipped ({err_reason}); trying next model.")
                continue
            _accumulate_usage(usage_acc, data, model_name)
            try:
                parts = data["candidates"][0]["content"]["parts"]
                raw_text = next((p["text"] for p in parts if isinstance(p, dict) and p.get("text")), "")
                parsed = _parse_gemini_json_list(raw_text)
                if parsed and len(parsed) >= 12:
                    act_parsed = parsed
                    chosen_model = model_name
                    break
            except (KeyError, IndexError, ValueError, TypeError) as exc:
                print(f"[{cid}] Gemini ({model_name}) Act {act_num} malformed JSON ({type(exc).__name__}); trying fallback.")
                continue

        if not act_parsed:
            return None

        # Deduplicate against already collected lines
        seen = {re.sub(r"\s+", " ", l["text"].strip().lower()) for l in collected_lines}
        for item in act_parsed:
            norm_t = re.sub(r"\s+", " ", item["text"].strip().lower())
            if norm_t not in seen:
                seen.add(norm_t)
                collected_lines.append(item)

        # If a single response (e.g., full-episode generation or mock) already supplied a complete 2,350+ word episode, return it directly
        if act_num == 1 and _wc(collected_lines) >= 2350 and len(collected_lines) >= 90:
            break

    if _wc(collected_lines) < 1350:
        return None

    if _de is not None:
        collected_lines = _de.promote_narrator_lines_to_dialogue(
            collected_lines, bible, target_min_dialogue_ratio=0.70
        )
    enriched = _enrich_script_lines(collected_lines, cid, bible)
    print(f"[{cid}] Generated coherent Gemini script ({_wc(enriched)} words, {len(enriched)} lines, {usage_acc['total_tokens']} tokens)")
    return enriched, usage_acc


# ---------------------------------------------------------------------------
# Offline Coherent 5-Act Story Bible Episode Builder (ZERO repeating blocks)
# ---------------------------------------------------------------------------

def _build_offline_coherent_episode(
    channel_config: Mapping[str, Any],
    topic: str,
    series_info: Optional[Mapping[str, Any]] = None,
    bible: Optional[Mapping[str, Any]] = None,
    target_words: int = TARGET_LONG_WORDS,
) -> List[Dict[str, Any]]:
    """Build a unique, emotionally rich 5-Act single-episode script (2,650-2,900+ words, 0 duplicate blocks)."""
    cid = "backpage" if "backpage" in str(channel_config.get("id", "backpage")).lower() else "promptlogic"
    ep_num = int((series_info or {}).get("episode", 1) or 1)
    tot_ep = int((series_info or {}).get("total_episodes", 5) or 5)
    stitle = str((series_info or {}).get("series_title") or (bible or {}).get("series_title") or topic)
    cliff = str((series_info or {}).get("cliffhanger") or "")
    clean_topic = re.sub(
        r"\s*\((?:[^)]*(?:stories|compilation)[^)]*)\)\s*$",
        "",
        str(topic or stitle).strip(),
        flags=re.IGNORECASE,
    ).strip() or stitle

    chars = list((bible or {}).get("characters") or [])
    if len(chars) < 5 and _sb is not None:
        bp = _sb._channel_blueprint(cid, int((series_info or {}).get("series_number", 7) or 7))
        chars = list(bp.get("characters") or [])
    if len(chars) < 5:
        if cid == "backpage":
            chars = [
                {"id": "leo", "name": "Leo Vance", "appearance": {"prop": "cracked brass pocket compass", "shirt": "terracotta canvas jacket"}},
                {"id": "maya", "name": "Maya Chen", "appearance": {"prop": "chalk notebook and storm lantern", "shirt": "warm amber knit sweater"}},
                {"id": "owen", "name": "Owen Brooks", "appearance": {"prop": "vintage mechanical stopwatch", "shirt": "sage cotton hoodie"}},
                {"id": "marta", "name": "Old Marta Mercer", "appearance": {"prop": "ring of stamped archive keys", "shirt": "warm plum wool coat"}},
                {"id": "caleb", "name": "Councilman Caleb Thorne", "appearance": {"prop": "iron-bound town ordinance ledger", "shirt": "slate waistcoat"}},
            ]
        else:
            chars = [
                {"id": "kai", "name": "Kai Patel", "appearance": {"prop": "brass stylus and oak-backed tablet", "shirt": "cobalt blue overshirt"}},
                {"id": "zoe", "name": "Zoe Lin", "appearance": {"prop": "linen-bound grid sketchbook", "shirt": "emerald cardigan"}},
                {"id": "liam", "name": "Liam Mercer", "appearance": {"prop": "dual-dial mechanical timer", "shirt": "warm amber crewneck"}},
                {"id": "nora", "name": "Nora Vance", "appearance": {"prop": "archived brass master badge", "shirt": "cream structured blazer"}},
                {"id": "todd", "name": "Director Todd Sterling", "appearance": {"prop": "polished chrome clicker", "shirt": "crisp slate suit jacket"}},
            ]

    lead, co, ally, mentor, antag = chars[0], chars[1], chars[2], chars[3], chars[4]
    ln = lead["name"].split()[0]
    cn = co["name"].split()[0]
    an = ally["name"].split()[0]
    mn = mentor["name"].split()[0]
    tn = antag["name"].split()[0]
    l_prop = (lead.get("appearance") or {}).get("prop", "pocket compass")
    c_prop = (co.get("appearance") or {}).get("prop", "notebook")
    a_prop = (ally.get("appearance") or {}).get("prop", "stopwatch")
    m_prop = (mentor.get("appearance") or {}).get("prop", "archive key")
    t_prop = (antag.get("appearance") or {}).get("prop", "ordinance ledger")

    world_rule = (
        ((bible or {}).get("world_rules") or [f"the strict unwritten law governing {clean_topic}"])[0]
    )
    raw_open = next(
        (
            str(pt).strip()
            for pt in ((bible or {}).get("unresolved_plot_points") or [])
            if str(pt).strip() and "subscribe to" not in str(pt).lower() and "playlist" not in str(pt).lower()
        ),
        f"why nobody admits who wrote {clean_topic} in the first place",
    )
    open_thread = raw_open

    lid, cid_c, aid, mid, tid = lead["id"], co["id"], ally["id"], mentor["id"], antag["id"]

    if cid == "backpage":
        s_primary, s_school, s_bus, s_plaza, s_home, s_park = (
            "daylight_town", "classroom_warm", "bus_interior", "twilight_plaza", "home_living", "park_path"
        )
        hook_prefix = "In this town,"
        place_noun = "Cedar Creek"
        landmark = "the Amber Plaza Clocktower"
    else:
        s_primary, s_school, s_bus, s_plaza, s_home, s_park = (
            "lab_studio", "classroom_warm", "bus_interior", "twilight_plaza", "home_living", "park_path"
        )
        hook_prefix = "In this world,"
        place_noun = "Studio Four"
        landmark = "the Daylight Ledger Board"

    def L(text, caps, emotion, speaker, cast, setting, shot, tension, sfx=None, line_type=None, action_cue=None):
        item = {
            "text": text,
            "caps": caps,
            "emotion": emotion,
            "speaker": speaker,
            "cast": list(cast),
            "setting": setting,
            "shot": shot,
            "tension": round(tension, 2),
            "sfx": sfx,
        }
        if line_type:
            item["line_type"] = line_type
        elif speaker == "narrator":
            item["line_type"] = "transition"
        else:
            item["line_type"] = "dialogue"
        if action_cue:
            item["action_cue"] = action_cue
        return item

    # ~180 richly composed, unique multi-character dialogue lines (~2,850 words) across 5 narrative Acts
    # >= 80% direct conversational character dialogue; narrator reserved strictly for hook & brief transitions
    lines: List[Dict[str, Any]] = [
        # --- ACT I: World, Rule Hook & Character Stakes (~36 lines) ---
        L(f"{hook_prefix} breaking {clean_topic} changes everything you own.", f"{hook_prefix.upper()} | RULES *COST", "hook", "narrator", [lid], s_primary, "establishing", 0.48, "whoosh", "transition"),
        L(f"Morning light spills across the oak worktables inside {place_noun} as footsteps echo down the corridor outside.", f"MORNING *LIGHT | CORRIDOR *STEPS", "curious", "narrator", [lid, cid_c], s_primary, "establishing", 0.36, None, "transition", "footsteps_stone"),
        L(f"Remember the golden law around here: {world_rule}", f"GOLDEN *LAW | BY *HEART", "curious", cid_c, [lid, cid_c], s_primary, "two_shot", 0.42),
        L(f"Keep your voice low near that hallway door—I heard the brass latch click twice already.", f"WATCH *THE *DOOR | BRASS *LATCH", "tense", cid_c, [lid, cid_c], s_primary, "two_shot", 0.46, None, "dialogue", "door_open_creak"),
        L(f"Relax, {cn}! Nobody puts our names on {antag['name']}'s daily review sheet before the school bell chimes.", f"BEFORE *THE *BELL | RELAX", "smug", lid, [lid, cid_c], s_primary, "medium", 0.38, None, "dialogue", "bell_school"),
        L(f"Did anyone spot {tn} by the front gate, or did I sprint up three flights of stairs for nothing?", f"OUT *OF *BREATH | FRONT *GATE", "happy", aid, [lid, cid_c, aid], s_primary, "medium", 0.28, "pop"),
        L(f"Wait—you brought two cinnamon pretzels and a rattling {a_prop} to a secret ledger check?", f"PRETZELS *AND | STOPWATCH", "happy", cid_c, [cid_c, aid], s_primary, "two_shot", 0.26),
        L(f"Hey, a guy needs brain fuel if we are borrowing the spare notebook before homeroom! Tell me {tn} didn't see us.", f"BORROWED *NOTEBOOK | BRAIN *FUEL", "smug", aid, [aid, lid, cid_c], s_primary, "closeup", 0.34, None, "dialogue", "paper_rustle"),
        L(f"Hold on—look at my {l_prop}. Why is the brass needle shivering toward the window instead of north?", f"COMPASS *SHIVERS | WRONG *DIRECTION", "curious", lid, [lid, aid], s_primary, "closeup", 0.44, "tick", "dialogue", "clock_tick_soft"),
        L(f"Every time you mention {clean_topic}, that needle locks straight onto {landmark}!", f"NEEDLE *LOCKS | ON *LANDMARK", "curious", lid, [lid, cid_c, aid], s_primary, "over_shoulder", 0.50),
        L(f"Maybe the whole town superstition is just an overgrown hall-monitor prank—let me tap the console keyboard and check.", f"TAP *KEYBOARD | CHECK *RULE", "happy", aid, [aid, lid, cid_c], s_primary, "two_shot", 0.32, None, "dialogue", "keyboard_typing"),
        L(f"Whoa—step back! That wall gauge just flashed an amber notice stamped with {ln}'s exact family surname!", f"FAMILY *NAME | AMBER *STAMP", "tense", cid_c, [cid_c, lid], s_primary, "closeup", 0.62, "pop"),
        L(f"Wait a second—why would an ordinance written twenty years ago still track my last name inside {place_noun}?", f"WHY *TRACK *ME | TWENTY *YEARS", "curious", lid, [lid, cid_c], s_primary, "closeup", 0.58),
        L(f"Flip your chalk notebook to the dog-eared margin right here—see how these three dates match the wall pattern?", f"THREE *DATES | MATCH *PATTERN", "curious", cid_c, [cid_c, lid], s_primary, "over_shoulder", 0.54, None, "dialogue", "paper_rustle"),
        L(f"This chapter was never a random rule. Somebody built {clean_topic} specifically to bury {open_thread}!", f"BUILT *TO *BURY | HIDDEN *TRUTH", "determined", cid_c, [lid, cid_c], s_primary, "two_shot", 0.60),
        L(f"Outside along the sunlit cedar path, neighbors hush their chatter as {tn} strolls past with his {t_prop}.", f"{tn.upper()} *PASSES | SUNLIT *PATH", "tense", "narrator", [tid, lid], s_park, "establishing", 0.55, None, "transition", "footsteps_stone"),
        L(f"Guys, check my {a_prop}—we only have until sunset before the nightly lock seals every public record and drains our coin balance!", f"SUNSET *DEADLINE | RECORDS *SEAL", "scared", aid, [aid, lid, cid_c], s_primary, "closeup", 0.64, "tick", "dialogue", "coins_clink"),
        L(f"I am not backing down now, {cn}. Somebody owes my family an honest answer on that ledger.", f"NO *RETREAT | HONEST *ANSWER", "determined", lid, [lid, cid_c], s_primary, "hero_pose", 0.58),
        L(f"I know you don't back down—that's what scares me! Promise we check every doorway together before risking your charter.", f"STICK *TOGETHER | EVERY *DOORWAY", "warm", cid_c, [cid_c, lid], s_primary, "closeup", 0.48),
        L(f"Deal. Nobody walks into a locked room alone today, not even when the clock starts counting fast.", f"NOBODY *ALONE | SOLID *DEAL", "warm", lid, [lid, cid_c, aid], s_primary, "two_shot", 0.36),
        L(f"Here—take my backup stick of chalk too, just in case we need to sketch a quick exit threshold!", f"BACKUP *CHALK | LOYAL *FRIEND", "happy", aid, [aid, lid, cid_c], s_primary, "medium", 0.30, None, "dialogue", "chalk_write"),
        L(f"Wait—look up at the oak shutters across the street. Did someone just write down the exact minute we walked out?", f"WATCHED *FROM | UPPER *SHUTTERS", "tense", cid_c, [cid_c, lid, tid], s_primary, "establishing", 0.58),
        L(f"Every clue from earlier chapters converges onto one question nobody in {place_noun} dares ask out loud.", f"EVERY *CLUE | CONVERGES *NOW", "curious", "narrator", [lid, cid_c], s_primary, "medium", 0.52, None, "transition"),
        L(f"Why does {clean_topic} shield {tn}'s spotless reputation while punishing ordinary neighbors for asking simple questions?", f"SHIELDS *POWER | PUNISHES *TRUTH", "tense", lid, [lid, tid], s_primary, "closeup", 0.60),
        L(f"Listen to the town clocks—every single one ticks half a beat faster whenever we get close to daylight proof!", f"CLOCKS *RACE | HALF *A *BEAT", "tense", aid, [aid, lid], s_primary, "medium", 0.56, "tick", "dialogue", "clock_tick_soft"),
        L(f"Hold everything! Look at this fresh brass scratch on the doorframe—that matches {mn}'s {m_prop}!", f"FRESH *SCRATCH | {mn.upper()}'S *MARK", "curious", lid, [lid, mid], s_primary, "closeup", 0.58, None, "dialogue", "door_open_creak"),
        L(f"If {mn} already visited this room before dawn, why did she leave the key tag turned upside down?", f"UPSIDE *DOWN | KEY *SIGNAL", "curious", lid, [lid, cid_c], s_primary, "over_shoulder", 0.55),
        L(f"Because upside-down tags always mean a locked inspection starts early! We have to catch the afternoon shuttle right now.", f"EARLY *INSPECTION | CATCH *SHUTTLE", "tense", aid, [aid, lid, cid_c], s_primary, "medium", 0.60),
        L(f"Moments later, the morning shuttle doors hiss shut as the three friends climb aboard toward {landmark}.", f"SHUTTLE *DOORS | ROUTE *CHANGED", "curious", "narrator", [lid, cid_c, aid], s_bus, "establishing", 0.52, None, "transition", "door_open_creak"),
        L(f"Whoa—why is every single passenger staring silently at identical paper slips without saying a word?", f"SILENT *RIDERS | IDENTICAL *SLIPS", "tense", aid, [aid, lid, cid_c], s_bus, "medium", 0.62, None, "dialogue", "paper_rustle"),
        L(f"Even the driver won't glance into the overhead mirror while we climb past the old archive courtyard.", f"DRIVER *AVOIDS | OVERHEAD *MIRROR", "tense", cid_c, [cid_c, lid], s_bus, "closeup", 0.64),
        L(f"Remind me again why we never picked quiet hobbies like stamp collecting or crossword puzzles?", f"QUIET *HOBBIES | CROOKED *GRIN", "happy", lid, [lid, cid_c], s_bus, "two_shot", 0.34),
        L(f"Because stamp albums never lock you inside an enchanted town rule before lunch, partner!", f"SHARP *REPLY | BEFORE *LUNCH", "warm", cid_c, [cid_c, lid], s_bus, "two_shot", 0.32),
        L(f"Wait—the driver just dropped three brass coins into the fare box and pointed toward the brick schoolhouse bell.", f"FARE *COINS | SCHOOL *BELL", "curious", aid, [aid, lid, cid_c], s_bus, "medium", 0.42, None, "dialogue", "coins_clink"),
        L(f"That's our stop! Grab your notebook and stick close—somebody already changed the locks inside Room Nine.", f"GRAB *NOTEBOOK | CHANGED *LOCKS", "tense", lid, [lid, cid_c, aid], s_school, "establishing", 0.58),

        # --- ACT II: Investigation, Banter & Escalating Complications (~36 lines) ---
        L(f"Inside Oakwood Classroom Nine, chalk dust drifts through bright sunbeams across desks arranged in a strange circle.", f"DESKS *CIRCLED | CHALK *DUST", "curious", "narrator", [lid, cid_c, aid], s_school, "establishing", 0.44, None, "transition", "chalk_write"),
        L(f"Look closely at Desk Nine—someone sketched a fresh ledger rule in white chalk that nobody signed yet.", f"DESK *NINE | UNSIGNED *RULE", "curious", cid_c, [cid_c, lid], s_school, "over_shoulder", 0.50, None, "dialogue", "chalk_write"),
        L(f"Wait—normally testing {clean_topic} just leaves a harmless amber tally on the slate corner, right?", f"AMBER *TALLY | NORMAL *TEST", "curious", lid, [lid, cid_c], s_school, "medium", 0.40),
        L(f"Let me test the boundary with one paperclip—whoa, did you see it snap upright like magnetized steel?!", f"PAPERCLIP *SNAPS | BOUNDARY *LIVE", "twist", aid, [aid, lid, cid_c], s_school, "closeup", 0.66, "pop"),
        L(f"Okay, that definitely was not in yesterday's rulebook! Keep your fingers back behind your sleeves.", f"NOT *IN *BOOK | STEP *BACK", "scared", aid, [aid, lid], s_school, "closeup", 0.60),
        L(f"Hold on—there's a tucked cedar envelope wedged right under the lower cabinet hinge addressed to {mn}!", f"CEDAR *ENVELOPE | FOR *{mn.upper()}", "curious", lid, [lid, cid_c], s_school, "medium", 0.56, None, "dialogue", "paper_rustle"),
        L(f"Open the fold gently—wait, that's an old blueprint matching your exact {l_prop} drawn decades before we were born!", f"OLD *BLUEPRINT | MATCHES *COMPASS", "curious", cid_c, [cid_c, lid], s_school, "closeup", 0.62, None, "dialogue", "paper_rustle"),
        L(f"Why would {mn} sketch my exact {l_prop} next to a diagram labeled Emergency Bypass Three?", f"EMERGENCY *BYPASS | FAMILY *LINK", "tense", lid, [lid, cid_c], s_school, "closeup", 0.66),
        L(f"Shh—heavy footsteps are coming down the tiled hallway! Hide the paper right now!", f"HEAVY *STEPS | HIDE *BLUEPRINT", "tense", aid, [aid, lid, cid_c], s_school, "medium", 0.72, None, "dialogue", "footsteps_stone"),
        L(f"The oak classroom door swings open as {tn} steps inside with a cool, effortless smile.", f"DOOR *SWINGS | {tn.upper()} *ENTERS", "smug", "narrator", [tid, lid, cid_c], s_school, "establishing", 0.68, None, "transition", "door_open_creak"),
        L(f"Curious timing, young builders. I thought everyone knew this wing closes for calibration whenever {clean_topic} triggers.", f"WING *CLOSED | SMOOTH *EXCUSE", "smug", tid, [tid, lid, cid_c], s_school, "medium", 0.65),
        L(f"We only stopped by because {an}'s {a_prop} keeps gaining four seconds every time it passes Room Nine, sir.", f"QUICK *COVER | TIMING *EXCUSE", "smug", lid, [lid, tid, aid], s_school, "two_shot", 0.62, None, "dialogue", "clock_tick_soft"),
        L(f"Is that so? Let me tap this console keyboard—a safety shutter drops cleanly across your chalk chart for your own protection.", f"PANEL *DROPS | CHART *LOCKED", "tense", tid, [tid, lid, cid_c], s_school, "closeup", 0.72, "pop", "dialogue", "keyboard_typing"),
        L(f"Rules keep {place_noun} safe. Digging up settled ledgers only hurts neighbors who still depend on civic stability.", f"ORDER *OVER *TRUTH | VEILED *THREAT", "tense", tid, [tid, lid, cid_c], s_school, "closeup", 0.74),
        L(f"Footsteps fade down the corridor as the classroom door latches shut behind {tn}.", f"STEPS *FADE | DOOR *LATCHES", "warm", "narrator", [aid, lid, cid_c], s_school, "medium", 0.44, None, "transition", "door_open_creak"),
        L(f"Whew! Remind me never to play poker against you, {cn}—you slid that blueprint under your notebook without blinking once!", f"CLEVER *SAVE | TEAM *RELIEF", "happy", aid, [aid, cid_c], s_school, "two_shot", 0.36, None, "dialogue", "paper_rustle"),
        L(f"Wait—{cn}, your hands are shaking. What did you see inside {tn}'s {t_prop}?", f"SHAKING *HANDS | WHAT *HAPPENED", "curious", lid, [lid, cid_c], s_school, "closeup", 0.62),
        L(f"That was not a civic seal he carried. Those were my older brother's initials carved beside the bypass date!", f"BROTHER'S *INITIALS | PERSONAL *STAKES", "sad", cid_c, [cid_c, lid], s_school, "closeup", 0.70),
        L(f"Wait—so this isn't just about my family name anymore. Your brother was inside this same room before he vanished.", f"NOT *A *GAME | PERSONAL *STAKE", "sad", lid, [lid, cid_c, aid], s_school, "two_shot", 0.66),
        L(f"Hold steady—I'm right here with you. If {tn} buried that record, only {mn} remembers how the original lock works.", f"ONLY *{mn.upper()} | STEADY *SUPPORT", "warm", lid, [lid, cid_c], s_school, "closeup", 0.52),
        L(f"Then let's slip out the garden door toward {mn}'s cottage before the curfew bell rings six!", f"GARDEN *EXIT | BEFORE *SIX", "determined", cid_c, [cid_c, lid, aid], s_school, "medium", 0.60),
        L(f"Across the cedar park trail, amber streetlamps flicker alive as evening mist settles around the footbridge.", f"PARK *TRAIL | AMBER *LAMPS", "warm", "narrator", [lid, cid_c, aid], s_park, "establishing", 0.48, None, "transition"),
        L(f"Freeze! Look at my {a_prop}—it isn't gaining four seconds anymore, it's counting backward by full minutes!", f"COUNTING *BACKWARD | FREEZE *NOW", "scared", aid, [aid, lid, cid_c], s_park, "closeup", 0.74, "tick", "dialogue", "clock_tick_soft"),
        L(f"Guys, why are all the park fountains shooting straight upward into mist whenever we say {clean_topic}?!", f"FOUNTAINS *RISE | RULE *ESCALATES", "curious", aid, [aid, lid, cid_c], s_park, "medium", 0.70),
        L(f"Because {tn} just switched the district threshold from warning mode to full evening lockdown!", f"LOCKDOWN *MODE | TIGHTENING *NET", "tense", lid, [lid, cid_c, tid], s_park, "medium", 0.76),
        L(f"Look—amber detour barriers are blocking the main avenue, and every coin meter is flashing red!", f"ROADS *BLOCKED | FLASHING *RED", "tense", aid, [aid, lid, cid_c], s_park, "establishing", 0.72, None, "dialogue", "coins_clink"),
        L(f"Over there behind the willow trees! Old chalk marks still glow faintly across the narrow service footbridge!", f"WILLOW *BRIDGE | CHALK *MARKS", "curious", cid_c, [cid_c, lid, aid], s_park, "medium", 0.62, None, "dialogue", "chalk_write"),
        L(f"If we cross before the park curfew bell chimes six, {mn} cannot turn us away at her front door!", f"BEFORE *CHIME *SIX | CROSS *BRIDGE", "determined", cid_c, [cid_c, lid, aid], s_park, "hero_pose", 0.68, None, "dialogue", "bell_school"),
        L(f"Sprint single-file across the planks—don't drop your notebook!", f"SPRINT *SINGLE *FILE | CLEAR *RAIL", "tense", lid, [lid, aid, cid_c], s_park, "medium", 0.74, "whoosh", "dialogue", "footsteps_stone"),
        L(f"Whoa—caught my hat mid-air! Did we clear the gate before the final bell chime?", f"CAUGHT *HAT | CLEARED *GATE", "scared", aid, [aid, lid, cid_c], s_park, "closeup", 0.76, "bam", "dialogue", "bell_school"),
        L(f"Yes! Right on six! Now knock twice on {mn}'s porch window and hold your {l_prop} up to the warm glass.", f"PORCH *KNOCK | COMPASS *IN *VIEW", "determined", cid_c, [cid_c, lid], s_home, "medium", 0.66, None, "dialogue", "door_open_creak"),
        L(f"A heavy brass bolt slides back slowly inside {mn}'s cottage as warm lamplight spills across the porch.", f"BOLT *SLIDES | WARM *LAMPLIGHT", "curious", "narrator", [mid, lid, cid_c], s_home, "closeup", 0.64, None, "transition", "door_open_creak"),

        # --- ACT III: Revelations & Relationship Shift (~36 lines) ---
        L(f"Put that blueprint down immediately before the old ink reacts to my room lantern!", f"VOICE *SHARP | TERRIFIED *MENTOR", "scared", mid, [mid, lid, cid_c], s_home, "closeup", 0.68),
        L(f"No, {mn}—not until you answer honestly. You knew my brother carried this bypass diagram, didn't you?", f"{cn.upper()} *CONFRONTS | DEMANDS *TRUTH", "tense", cid_c, [cid_c, mid, lid], s_home, "two_shot", 0.74),
        L(f"Rain taps steadily against the timber shutters while silence holds the living room for four slow beats.", f"RAIN *TAPS | PAINFUL *SILENCE", "sad", "narrator", [mid, cid_c, lid], s_home, "closeup", 0.66, None, "transition"),
        L(f"I drew half of that page myself twenty years ago. Look beside the teacup—my {m_prop} still matches the corner seal.", f"{mn.upper()} *CONFESSES | TWENTY *YEARS", "sad", mid, [mid, cid_c, lid], s_home, "closeup", 0.72),
        L(f"We honestly believed {clean_topic} would keep promises fair and protect young builders from being cheated by louder voices.", f"HONEST *INTENT | BUILT *TO *PROTECT", "sad", mid, [mid, lid, cid_c], s_home, "medium", 0.62),
        L(f"Then {tn} rewired the penalty counter on the main terminal—turning a safety guardrail into a leash that locks neighbors in!", f"GUARDRAIL *FLIPPED | INTO *A *LEASH", "twist", mid, [mid, tid, lid], s_home, "over_shoulder", 0.78, "subdrop", "dialogue", "keyboard_typing"),
        L(f"And instead of exposing him back then, you hid the archive key and let everyone blame {ln}'s family?!", f"TRUST *FRACTURES | BITTER *REPROACH", "sad", cid_c, [cid_c, mid, lid], s_home, "two_shot", 0.76),
        L(f"Wait—why is {an} backing toward the coat rack looking guilty while his {a_prop} keeps buzzing?", f"{an.upper()} *GUILTY | BUZZES *IN *HAND", "curious", lid, [lid, aid, cid_c], s_home, "closeup", 0.74),
        L(f"Tell us what happened yesterday afternoon, {an}. Don't let {tn} twist this onto you too.", f"URGES *HONESTY | BETWEEN *FRIENDS", "determined", lid, [lid, aid, cid_c], s_home, "two_shot", 0.68),
        L(f"I didn't know what else to do! {tn} promised to erase my family's late fee coins if I turned in whoever asked about {open_thread}!", f"{an.upper()} *ADMITS | FORCED *BARGAIN", "sad", aid, [aid, lid, cid_c], s_home, "closeup", 0.80, None, "dialogue", "coins_clink"),
        L(f"Wait—so every single detour we took today was quietly fed straight back to {tn}?!", f"STUNG *DISBELIEF | CRACKED *LOYALTY", "sad", cid_c, [cid_c, aid, lid], s_home, "two_shot", 0.78),
        L(f"No! I swear I never gave him your names! I threw his tracker tag straight into the park fountain at noon!", f"THREW *TRACKER | CHOSE *FRIENDS", "determined", aid, [aid, cid_c, lid], s_home, "closeup", 0.76),
        L(f"Look at {a_prop}—the dial isn't tracking you guys, it's counting down until {tn} realizes I disobeyed him!", f"DISOBEYED *BOSS | TIMER *RUNS", "scared", aid, [aid, lid, cid_c], s_home, "closeup", 0.82, "tick", "dialogue", "clock_tick_soft"),
        L(f"Hey—breathe, {an}. Nobody faces {tn} alone in this town. You kept faith when it actually cost you something.", f"KEPT *FAITH | NOBODY *ALONE", "warm", cid_c, [cid_c, aid, lid], s_home, "two_shot", 0.56),
        L(f"Thank you for trusting me. I thought you'd never want me on the team after I took that envelope.", f"RELIEF *RETURNS | TEAM *UNITED", "warm", aid, [aid, cid_c, lid], s_home, "two_shot", 0.48),
        L(f"Then look closely at the oak table, children. Here is the heaviest brass key off my archive ring.", f"HEAVIEST *KEY | ON *THE *TABLE", "determined", mid, [mid, lid, cid_c], s_home, "closeup", 0.68, "chime"),
        L(f"Opening {landmark} before midnight triggers an irreversible public reset—unless two matched keys turn together.", f"TWO *KEYS | PUBLIC *RESET", "curious", mid, [mid, lid, cid_c], s_home, "medium", 0.72),
        L(f"Where is the twin seal if you locked yours away twenty years ago?", f"WHERE *IS *TWIN | SEAL *HIDDEN", "curious", cid_c, [cid_c, mid, lid], s_home, "two_shot", 0.74),
        L(f"Right inside your pocket, {ln}. Unscrew the tarnished backplate of your {l_prop} right now!", f"TWIN *SEAL | INSIDE *COMPASS", "twist", mid, [mid, lid, cid_c], s_home, "closeup", 0.84, "bam"),
        L(f"Wait—there really is a notched triangular brass core tucked beneath the dial! My dad left this for me?", f"HIDDEN *CORE | SLIDES *OUT", "curious", lid, [lid, cid_c, aid], s_home, "closeup", 0.78),
        L(f"Your father never ran away in shame, {ln}. He trusted you to finish fixing {clean_topic} when the town was ready.", f"FATHER'S *TRUST | FINISH *THE *WORK", "warm", mid, [mid, lid, cid_c], s_home, "closeup", 0.68),
        L(f"Hearing that finally makes every piece click into place—he left me a map, not a mystery.", f"EVERY *PIECE | CLICKS *IN *PLACE", "warm", lid, [lid, cid_c, mid], s_home, "medium", 0.58),
        L(f"Whoa—the porch lantern just snapped pitch dark! Someone cut power to the outer plaza blocks!", f"LANTERN *OUT | POWER *CUT", "scared", aid, [aid, tid, lid, cid_c, mid], s_home, "establishing", 0.86, "subdrop"),
        L(f"Footsteps crunch across the gravel outside as three wardens approach holding stamped lockdown orders.", f"THREE *WARDENS | GRAVEL *STEPS", "scared", "narrator", [tid, lid, aid], s_plaza, "establishing", 0.84, None, "transition", "footsteps_stone"),
        L(f"Grab your coats and take the pantry cellar stair—the old bakery tunnel leads straight beneath {landmark}!", f"CELLAR *TUNNEL | STRAIGHT *TO *PLAZA", "determined", mid, [mid, lid, cid_c, aid], s_home, "medium", 0.78, None, "dialogue", "door_open_creak"),
        L(f"What about you?! If {tn} catches you stalling the wardens here, he revokes your archive charter permanently!", f"WHAT *ABOUT *YOU | PROTESTS *LOYALTY", "tense", lid, [lid, mid], s_home, "two_shot", 0.76),
        L(f"I wasted twenty years protecting paper ledgers over living people. Tonight I choose my town—now run!", f"CHOOSE *PEOPLE | NOW *RUN", "determined", mid, [mid, lid, cid_c], s_home, "closeup", 0.74),
        L(f"The kitchen trapdoor clicks shut behind them as heavy knockers pound against {mn}'s front door.", f"TRAPDOOR *SEALS | KNOCKERS *POUND", "scared", "narrator", [mid, lid, cid_c, aid], s_home, "medium", 0.84, "bam", "door_open_creak"),
        L(f"Hold the lantern higher on these damp stone steps—watch your footing under the archway!", f"STONE *ARCHES | WATCH *FOOTING", "tense", lid, [lid, cid_c, aid], s_plaza, "medium", 0.80, None, "dialogue", "footsteps_stone"),
        L(f"Wait—shine that beam left! Look at those chalk numbers carved straight into the brick wall!", f"CARVED *NUMBERS | FLICKERING *LIGHT", "curious", cid_c, [cid_c, lid, aid], s_plaza, "over_shoulder", 0.76, None, "dialogue", "chalk_write"),
        L(f"Those match the exact coordinates in my brother's notebook—he passed through this very tunnel searching for the same switch!", f"SAME *TUNNEL | BROTHER'S *PATH", "warm", cid_c, [cid_c, lid], s_plaza, "closeup", 0.72, None, "dialogue", "paper_rustle"),
        L(f"Then we are not starting from zero anymore, {cn}. He left us the road map right to the top.", f"NOT *FROM *ZERO | ROAD *MAP *FOUND", "determined", lid, [lid, cid_c, aid], s_plaza, "two_shot", 0.70),

        # --- ACT IV: Countdown Crisis, Climax & Hard Choices (~36 lines) ---
        L(f"Up on Twilight Plaza, storm clouds swirl around {landmark} while mechanical chimes begin counting the final sixty seconds.", f"SIXTY *SECONDS | FINAL *COUNTDOWN", "scared", "narrator", [lid, cid_c, aid, tid], s_plaza, "establishing", 0.90, "alarm", "transition", "clock_tick_soft"),
        L(f"Listen to that bell—the crowd behind the barricades thinks {tn}'s midnight lock is already sealed!", f"CROWD *WATCHES | PERMANENT *LOCK", "tense", aid, [aid, lid, tid], s_plaza, "establishing", 0.86, None, "dialogue", "bell_school"),
        L(f"Hold steady—one more push on this iron cellar grate and we pop straight onto the open flagstones!", f"GRATE *BURSTS | CREW *EMERGES", "determined", lid, [lid, cid_c, aid], s_plaza, "hero_pose", 0.86, "whoosh"),
        L(f"Stop them before they reach the twin keyholes! Seal the main staircase right now!", f"LOSES *POLISH | BLOCK *STAIRS", "tense", tid, [tid, lid, cid_c], s_plaza, "closeup", 0.90),
        L(f"Look out! Two sliding iron barriers just slammed across the steps—{cn} and {an} are cut off on the far side!", f"BARRIERS *SLAM | TEAM *SPLIT", "scared", lid, [lid, cid_c, aid], s_plaza, "medium", 0.92, "bam", "door_open_creak"),
        L(f"I have both keys over here on the eastern rail, {cn}—hang on!", f"BOTH *KEYS | EASTERN *RAIL", "determined", lid, [lid, tid], s_plaza, "hero_pose", 0.90),
        L(f"Wait—look at the bronze plaque! Turning the master lock requires TWO people standing ten paces apart at the exact same second!", f"REQUIRES *TWO | TEN *PACES *APART", "scared", cid_c, [lid, cid_c, aid], s_plaza, "closeup", 0.94, "subdrop"),
        L(f"No—my sleeve won't reach across the gap, and the clock dial is already ticking down past twenty!", f"FAILS *BY *INCHES | DIAL *TICKS *TWENTY", "scared", lid, [lid], s_plaza, "closeup", 0.95, None, "dialogue", "clock_tick_soft"),
        L(f"Give me the brass core right now, {ln}, and I will wipe your family's slate clean forever. No more debts, no more trouble.", f"TEMPTING *OFFER | TRAP *CLOSING", "smug", tid, [tid, lid], s_plaza, "two_shot", 0.90),
        L(f"Think carefully—look at {an} pinned by the grate and {cn} bruised from the barrier. One signature buys everyone safe passage.", f"HARD *CHOICE | SAFETY *VS *TRUTH", "sad", tid, [tid, lid, cid_c, aid], s_plaza, "closeup", 0.92),
        L(f"Don't listen to him, {ln}! Throw me the second key across the wind—we finish what my brother started!", f"THROW *THE *KEY | FIERCE *CRY", "determined", cid_c, [cid_c, lid], s_plaza, "medium", 0.92),
        L(f"Wait—look at the drainage grate under the barrier! It isn't locked from underneath!", f"DRAINAGE *GRATE | CLEVER *GAP", "curious", lid, [lid, aid], s_plaza, "over_shoulder", 0.88),
        L(f"{an}, check your {a_prop}—call the exact three-second window between barrier sweeps right now!", f"CALL *THE *WINDOW | EXACT *TIMING", "determined", lid, [lid, aid, cid_c], s_plaza, "two_shot", 0.90),
        L(f"Steady breathing... watching the pendulum swing... three, two, slide right now, {cn}!", f"{an.upper()} *STEADY | COUNTS *WINDOW", "determined", aid, [aid, cid_c], s_plaza, "closeup", 0.92, "tick", "dialogue", "clock_tick_soft"),
        L(f"Catch! Slide that archive key straight across the wet stones—got it cleanly!", f"KEY *SLIDES | PERFECT *CATCH", "determined", cid_c, [cid_c, lid], s_plaza, "medium", 0.94, "whoosh"),
        L(f"Twelve seconds left on the clockface! {tn} is lunging toward {cn}'s side of the pedestal!", f"TWELVE *SECONDS | {tn.upper()} *LUNGES", "scared", lid, [tid, cid_c, lid], s_plaza, "two_shot", 0.96, "alarm"),
        L(f"Hold the side latch, {an}—wedge your satchel buckle straight into the sliding gear track!", f"SATCHEL *WEDGED | TRACK *STALLED", "determined", lid, [aid, tid, lid], s_plaza, "medium", 0.94),
        L(f"Got it jammed! Go, {cn}—you have half a second to reach the western bronze socket!", f"BARRIER *JAMS | HALF *A *SECOND", "tense", aid, [aid, cid_c], s_plaza, "closeup", 0.95),
        L(f"Nine, eight, seven—my compass core is seated on the east side. Align yours on the west!", f"SEVEN *SECONDS | ALIGN *BOTH *KEYS", "scared", lid, [lid, cid_c], s_plaza, "two_shot", 0.96, "tick"),
        L(f"Wait—if we turn both keys right now, {tn}'s keyboard override stays active unless we speak the missing charter truth aloud!", f"MISSING *DETAIL | SPEAK *ALOUD", "twist", cid_c, [cid_c, lid], s_plaza, "closeup", 0.94, None, "dialogue", "keyboard_typing"),
        L(f"Remember the town rule from Act One—every spoken promise binds truth in open daylight! Everybody listen!", f"SPEAK *TO *CROWD | ACT *ONE *RULE", "determined", lid, [lid, tid], s_plaza, "hero_pose", 0.92),
        L(f"Here is why {open_thread} stayed buried for twenty years—read the blueprint names right above the lantern!", f"BLUEPRINT *RAISED | TRUTH *SPOKEN", "determined", lid, [lid, cid_c, aid, tid], s_plaza, "hero_pose", 0.94),
        L(f"Three seconds left—on my mark, twist both keys together with everything you've got!", f"TWIST *TOGETHER | THREE *SECONDS", "determined", cid_c, [lid, cid_c], s_plaza, "closeup", 0.98, "bam"),
        L(f"Every gear inside {landmark} shudders and stops dead for one suspended heartbeat.", f"GEARS *STOP | SUSPENDED *SECOND", "tense", "narrator", [lid, cid_c, aid, tid], s_plaza, "establishing", 0.92, None, "transition"),
        L(f"Look at the sky—golden morning light is breaking straight through the clouds without a single shadow left!", f"MORNING *LIGHT | CLOUDS *PART", "triumph", aid, [lid, cid_c, aid], s_plaza, "establishing", 0.72, "chime", "dialogue", "bell_school"),
        L(f"Every rigged tally bar on {tn}'s {t_prop} just snapped to zero—every sealed ledger page is unlocking!", f"SEALED *PAGES | UNLOCK *CLEANLY", "triumph", cid_c, [tid, lid, cid_c], s_plaza, "closeup", 0.68, "sparkle", "dialogue", "paper_rustle"),
        L(f"Impossible... the town's original rule evaluated my own hidden ledger instead of theirs.", f"OWN *RULE | JUDGES *AUTHOR", "twist", tid, [tid, lid], s_plaza, "closeup", 0.75),
        L(f"Look beside the archway—{mn} stepped out with the town elders, and they heard every word you spoke!", f"{mn.upper()} *STEPS *OUT | ELDERS *LISTEN", "warm", lid, [mid, lid, cid_c], s_plaza, "medium", 0.56),
        L(f"Wait—what just dropped out from behind the unsealed brass dial inside the central pedestal?", f"SOMETHING *DROPS | UNSEALED *DIAL", "twist", aid, [lid, cid_c, aid], s_plaza, "closeup", 0.74, "pop"),
        L(f"It is a folded brass name-tag tied with red cord—the exact matching half to my brother's missing wrist cord!", f"MATCHING *CORD | MISSING *LINK", "twist", cid_c, [cid_c, lid], s_plaza, "closeup", 0.78, "bam"),

        # --- ACT V: Twist Payoff, Warm Resolution & Series Relay (~34 lines) ---
        L(f"Actually, {clean_topic} was never designed to punish honest mistakes—it was built to hold neighbors together until truth caught up.", f"ACTUALLY *BUILT | TO *UNITE", "twist", mid, [lid, cid_c, mid], s_primary, "establishing", 0.48),
        L(f"Across {place_noun}, locked classroom doors swing wide open while neighbors step onto sunny porches comparing notebooks.", f"DOORS *OPEN | SUNNY *PORCHES", "happy", "narrator", [lid, cid_c, aid], s_primary, "establishing", 0.34, "chime", "transition", "door_open_creak"),
        L(f"Look at the central board, guys—my family's late-fee coins just cleared completely back to zero!", f"MARK *VANISHES | {an.upper()} *CLEARED", "happy", aid, [aid, lid, cid_c], s_primary, "medium", 0.28, None, "dialogue", "coins_clink"),
        L(f"Not bad for a guy who dropped two cinnamon pretzels before breakfast, right? Even my {a_prop} runs smoothly again!", f"PRETZEL *JOKE | PROUD *FRIEND", "happy", aid, [aid, lid, cid_c], s_primary, "two_shot", 0.22),
        L(f"Thank you for trusting us before midnight, {mn}. It takes real courage to admit an old mistake aloud.", f"GRATEFUL *WORDS | REAL *COURAGE", "warm", cid_c, [cid_c, mid], s_park, "two_shot", 0.26),
        L(f"Keep the clean key ring, {cn}. The archive belongs to honest builders now, never frightened keepers.", f"HANDS *KEYS | HONEST *BUILDERS", "warm", mid, [mid, cid_c, lid], s_park, "medium", 0.24),
        L(f"Even {tn} pauses beside the plaza steps with a quiet nod toward {mn} before walking down alone.", f"QUIET *NOD | HUMBLED *RIVAL", "neutral", "narrator", [tid, mid], s_plaza, "medium", 0.35, None, "transition", "footsteps_stone"),
        L(f"Later that afternoon, warm cocoa steams across the oak table inside {place_noun} as {ln} sets down {l_prop}.", f"OAK *TABLE | WARM *COCOA", "warm", "narrator", [lid, cid_c, aid], s_primary, "medium", 0.22, None, "transition"),
        L(f"Look at the compass needle—pointing straight north on the wood grain without shaking a single millimeter!", f"POINTS *NORTH | STEADY *AT *LAST", "triumph", lid, [lid, cid_c, aid], s_primary, "closeup", 0.25),
        L(f"Remember this morning when we thought {clean_topic} was just another strange superstition?", f"STRANGE *RULE | LOOK *BACK", "curious", lid, [lid, cid_c, aid], s_primary, "two_shot", 0.26),
        L(f"Turns out every bizarre rule in {stitle} only held power while people stayed afraid to talk honestly with each other.", f"HONESTY *FREES | EVERYONE", "warm", cid_c, [cid_c, lid, aid], s_primary, "two_shot", 0.28),
        L(f"Hey—wait a minute! Flip open that last corner of your brother's brass tag under the sunlight!", f"FINAL *CORNER | REVEALS *MORE", "curious", aid, [aid, cid_c, lid], s_primary, "over_shoulder", 0.45),
        L(f"There is a fresh date etched along the inside rim—pointing straight toward tomorrow morning!", f"FRESH *DATE | TOMORROW *MORNING", "twist", cid_c, [lid, cid_c, aid], s_primary, "closeup", 0.56, "pop"),
    ]

    if ep_num < tot_ep:
        relay = cliff or f"{ln}, {cn}, and {an} follow the newly uncovered clue straight into the next test."
        lines.extend([
            L(f"Did you hear that? My {l_prop} just clicked softly once toward the locked northern stairwell!", f"SOFT *CLICK | NORTHERN *STAIR", "twist", lid, [lid, cid_c, aid], s_primary, "closeup", 0.62, "tick", "dialogue", "clock_tick_soft"),
            L(f"The truth they unlocked today only opened the outer gate of {stitle}.", f"OUTER *GATE | ONLY *CHAPTER *{ep_num}", "curious", "narrator", [lid, cid_c], s_primary, "medium", 0.58, None, "transition"),
            L(f"Up next in Episode {ep_num + 1}: {relay}", f"EPISODE *{ep_num + 1} | {stitle.upper()[:20]}", "hook", "narrator", [lid, cid_c, aid], s_primary, "hero_pose", 0.65, "huss", "transition"),
        ])
    else:
        lines.extend([
            L(f"Look around {place_noun}—every locked door from chapter one to tonight finally stands wide open!", f"EVERY *LOCK | WIDE *OPEN", "triumph", lid, [lid, cid_c, aid, mid], s_primary, "establishing", 0.35, "chime", "dialogue", "door_open_creak"),
            L(f"Because {ln}, {cn}, {an}, and {mn} chose honesty over silence, the whole town breathes freely at last.", f"HONESTY *WON | BREATHES *FREELY", "warm", "narrator", [lid, cid_c, aid, mid], s_park, "hero_pose", 0.25, None, "transition"),
            L(f"Turns out the greatest loophole inside {stitle} was never a secret switch—it was friends refusing to walk away from one another.", f"GREATEST *LOOPHOLE | LOYAL *FRIENDS", "twist", cid_c, [lid, cid_c, aid], s_park, "two_shot", 0.30, "huss"),
        ])

    # Expand cleanly with non-repeating character reflections & scene details if below target_words
    lines = _expand_coherent_beats(lines, cid, clean_topic, stitle, ep_num, lead, co, ally, mentor, antag, target_words)
    if _de is not None:
        lines = _de.promote_narrator_lines_to_dialogue(lines, bible, target_min_dialogue_ratio=0.72)
    return lines


def _expand_coherent_beats(
    lines: List[Dict[str, Any]],
    cid: str,
    topic: str,
    stitle: str,
    ep_num: int,
    lead: Mapping[str, Any],
    co: Mapping[str, Any],
    ally: Mapping[str, Any],
    mentor: Mapping[str, Any],
    antag: Mapping[str, Any],
    target_words: int,
) -> List[Dict[str, Any]]:
    """Append unique, non-repeating multi-character scene beats until target_words is reached."""
    if _wc(lines) >= target_words:
        return lines

    ln = lead["name"].split()[0]
    cn = co["name"].split()[0]
    an = ally["name"].split()[0]
    mn = mentor["name"].split()[0]
    tn = antag["name"].split()[0]
    l_prop = (lead.get("appearance") or {}).get("prop", "compass")
    c_prop = (co.get("appearance") or {}).get("prop", "notebook")
    a_prop = (ally.get("appearance") or {}).get("prop", "stopwatch")
    m_prop = (mentor.get("appearance") or {}).get("prop", "key")
    lid, cid_c, aid, mid, tid = lead["id"], co["id"], ally["id"], mentor["id"], antag["id"]
    s_main = "daylight_town" if cid == "backpage" else "lab_studio"
    place_label = "Cedar Creek" if cid == "backpage" else "Studio Four"

    extra_pool: List[Dict[str, Any]] = [
        {"text": f"Look closer at the back rim of my {l_prop}—these hairline engravings show how earlier builders navigated {topic} without panicking.", "caps": "HAIRLINE *MARKS | OLD *WISDOM", "emotion": "curious", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c], "setting": s_main, "shot": "closeup", "tension": 0.45, "sfx": None},
        {"text": f"Notice how every single engraving aligns cleanly with the three dates circled inside my {c_prop}, right here on page nine.", "caps": "THREE *DATES | ALIGN *CLEANLY", "emotion": "curious", "speaker": cid_c, "line_type": "dialogue", "cast": [lid, cid_c], "setting": s_main, "shot": "over_shoulder", "tension": 0.48, "sfx": "tick", "action_cue": "paper_rustle"},
        {"text": f"Hey, check out what sits tucked behind the dusty baseboard beside the archive stairs—three faded chalk ribbons tied in knots!", "caps": "CHALK *RIBBONS | TIED *IN *KNOTS", "emotion": "curious", "speaker": aid, "line_type": "dialogue", "cast": [aid, lid], "setting": "classroom_warm", "shot": "medium", "tension": 0.50, "sfx": None, "action_cue": "chalk_write"},
        {"text": f"Each knot marks a winter when ordinary neighbors quietly protected each other from harsh penalties without bragging once.", "caps": "QUIET *BRAVERY | ZERO *BRAGGING", "emotion": "warm", "speaker": mid, "line_type": "dialogue", "cast": [cid_c, mid], "setting": "home_living", "shot": "medium", "tension": 0.35, "sfx": None},
        {"text": f"Watching all of you solve problems together restores faith I honestly thought had faded decades ago.", "caps": "FAITH *RESTORED | TOGETHER", "emotion": "warm", "speaker": mid, "line_type": "dialogue", "cast": [mid, lid, cid_c], "setting": "home_living", "shot": "two_shot", "tension": 0.30, "sfx": None},
        {"text": f"I checked the old ledger transcripts on the main keyboard—every shortcut I took only left deeper fractures behind.", "caps": "INVISIBLE *CRACKS | SHORTCUT *COST", "emotion": "sad", "speaker": tid, "line_type": "dialogue", "cast": [tid], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.55, "sfx": None, "action_cue": "keyboard_typing"},
        {"text": f"Nobody wins an unfair game for long when teammates keep accurate notebook records and stand beside one another in daylight!", "caps": "ACCURATE *NOTES | DAYLIGHT *TRUTH", "emotion": "determined", "speaker": cid_c, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "medium", "tension": 0.42, "sfx": None, "action_cue": "paper_rustle"},
        {"text": f"Next time anyone asks for a volunteer, maybe let me pack two extra snacks and check my {a_prop} first!", "caps": "TWO *SNACKS | READY *NEXT *TIME", "emotion": "happy", "speaker": aid, "line_type": "dialogue", "cast": [aid, lid, cid_c], "setting": "park_path", "shot": "two_shot", "tension": 0.22, "sfx": "pop", "action_cue": "clock_tick_soft"},
        {"text": f"Let me tuck that brass tag safely inside my {c_prop} pocket before evening shadows reach the park bench.", "caps": "SUNLIT *PATH | SAFE *KEEPING", "emotion": "warm", "speaker": cid_c, "line_type": "dialogue", "cast": [cid_c, aid, lid], "setting": "park_path", "shot": "medium", "tension": 0.24, "sfx": None},
        {"text": f"Every promise we kept during chapter {ep_num} of {stitle} proved one thing: courage grows louder whenever shared between loyal friends!", "caps": "SHARED *COURAGE | LOUDER *TOGETHER", "emotion": "triumph", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "hero_pose", "tension": 0.32, "sfx": "chime"},
        {"text": f"Look out the bus window—neighbors at the corner stop are cheering as the afternoon sky clears right over {stitle}!", "caps": "CLEAR *SKY | CHEERFUL *STOP", "emotion": "happy", "speaker": aid, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": "bus_interior", "shot": "establishing", "tension": 0.25, "sfx": None},
        {"text": f"Listen—even my old {m_prop} chimes once on the shelf, marking the hour of a fairer beginning instead of a locked door.", "caps": "FAIR *BEGINNING | SOFT *CHIME", "emotion": "warm", "speaker": mid, "line_type": "dialogue", "cast": [mid], "setting": "home_living", "shot": "closeup", "tension": 0.28, "sfx": "chime", "action_cue": "bell_school"},
        {"text": f"Hold on—let me sketch this entire sequence cleanly onto a spare chalk slate so nobody forgets what happened here.", "caps": "SKETCHES *PATH | NEVER *FORGET", "emotion": "determined", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c], "setting": s_main, "shot": "over_shoulder", "tension": 0.30, "sfx": None, "action_cue": "chalk_write"},
        {"text": f"I added one final note in the margin: rules change fastest when honest friends refuse to blink under pressure.", "caps": "HONEST *FRIENDS | REFUSE *TO *BLINK", "emotion": "warm", "speaker": cid_c, "line_type": "dialogue", "cast": [cid_c, lid, aid], "setting": "park_path", "shot": "two_shot", "tension": 0.26, "sfx": None},
        {"text": f"Every coin meter along the avenue finally reads fair balance—zero hidden penalties left anywhere in sight!", "caps": "FAIR *BALANCE | ZERO *PENALTIES", "emotion": "happy", "speaker": aid, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "establishing", "tension": 0.22, "sfx": None, "action_cue": "coins_clink"},
        {"text": f"Small daily choices by {ln}, {cn}, and {an} reshaped a whole system everyone else assumed was permanent.", "caps": "SMALL *CHOICES | RESHAPED *ALL", "emotion": "triumph", "speaker": "narrator", "line_type": "transition", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "hero_pose", "tension": 0.30, "sfx": None},
        {"text": f"What looked like an impossible locked doorway at sunrise turned into an open invitation by dusk.", "caps": "IMPOSSIBLE *DOOR | OPEN *BY *DUSK", "emotion": "warm", "speaker": mid, "line_type": "dialogue", "cast": [lid, cid_c, mid], "setting": "twilight_plaza", "shot": "establishing", "tension": 0.28, "sfx": None, "action_cue": "door_open_creak"},
        {"text": f"Promise me we keep our word, guard our teammates, and never surrender curiosity to fear—no matter what tomorrow brings.", "caps": "GUARD *TEAMMATES | KEEP *CURIOSITY", "emotion": "determined", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c, aid, mid], "setting": s_main, "shot": "medium", "tension": 0.34, "sfx": None},
        {"text": f"Controlling people through hidden rules always fractures under open daylight scrutiny—even {tn} saw that tonight.", "caps": "OPEN *SCRUTINY | BREAKS *CONTROL", "emotion": "curious", "speaker": cid_c, "line_type": "dialogue", "cast": [tid, lid, cid_c], "setting": s_main, "shot": "medium", "tension": 0.40, "sfx": None},
        {"text": f"Warm lamp oil glows steadily beside clean timber beams as tomorrow's work waits calmly in {place_label}.", "caps": "WARM *LAMPS | TOMORROW *WAITS", "emotion": "warm", "speaker": "narrator", "line_type": "transition", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "establishing", "tension": 0.20, "sfx": None},
        {"text": f"Wait—did {an} seriously balance three brass coins on top of his {a_prop} while walking backward up the steps?", "caps": "THREE *COINS | BALANCED *CLEAN", "emotion": "happy", "speaker": lid, "line_type": "dialogue", "cast": [lid, aid], "setting": s_main, "shot": "two_shot", "tension": 0.24, "sfx": None, "action_cue": "coins_clink"},
        {"text": f"Hey, steady nerves take practice! If our next chapter needs fast footsteps and sharper timing, I am officially ready.", "caps": "STEADY *NERVES | READY *NOW", "emotion": "happy", "speaker": aid, "line_type": "dialogue", "cast": [aid, lid, cid_c], "setting": s_main, "shot": "two_shot", "tension": 0.26, "sfx": None, "action_cue": "footsteps_stone"},
        {"text": f"Look at the studio keyboard—every timestamp from tonight saved cleanly into the shared public log for everyone to verify.", "caps": "SHARED *LOG | VERIFIED *CLEAN", "emotion": "triumph", "speaker": cid_c, "line_type": "dialogue", "cast": [cid_c, lid], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.30, "sfx": None, "action_cue": "keyboard_typing"},
        {"text": f"Good. When neighbors read that log tomorrow morning, nobody will ever doubt why we opened the vault together.", "caps": "OPENED *VAULT | TOGETHER", "emotion": "warm", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "medium", "tension": 0.28, "sfx": None},
        {"text": f"Wait—before we lock up for tonight, check whether the front classroom bell needs rewinding for tomorrow's first class.", "caps": "CHECK *BELL | TOMORROW *CLASS", "emotion": "curious", "speaker": mid, "line_type": "dialogue", "cast": [mid, cid_c], "setting": "classroom_warm", "shot": "medium", "tension": 0.32, "sfx": None, "action_cue": "bell_school"},
        {"text": f"Already checked it, {mn}—the pendulum ticks smoothly on time, and every door latch opens freely from both sides.", "caps": "TICKS *ON *TIME | OPENS *FREELY", "emotion": "warm", "speaker": cid_c, "line_type": "dialogue", "cast": [cid_c, mid], "setting": "classroom_warm", "shot": "two_shot", "tension": 0.25, "sfx": "tick", "action_cue": "clock_tick_soft"},
        {"text": f"Wait until you hear what the morning baker whispered when we walked past—he's already baking extra pretzels for victory day!", "caps": "EXTRA *PRETZELS | VICTORY *DAY", "emotion": "happy", "speaker": aid, "line_type": "dialogue", "cast": [aid, lid, cid_c], "setting": s_main, "shot": "two_shot", "tension": 0.22, "sfx": "pop", "action_cue": "footsteps_stone"},
        {"text": f"Count me in for two cinnamon ones, {an}—after tonight's sprint through the cellar stairs, we definitely earned breakfast!", "caps": "EARNED *BREAKFAST | AFTER *SPRINT", "emotion": "happy", "speaker": lid, "line_type": "dialogue", "cast": [lid, aid, cid_c], "setting": s_main, "shot": "two_shot", "tension": 0.20, "sfx": None},
        {"text": f"Keep that chalk notebook close beside your compass, {ln}. Something tells me Chapter {ep_num} was only the warm-up.", "caps": "KEEP *NOTEBOOK | ONLY *WARM-UP", "emotion": "curious", "speaker": cid_c, "line_type": "dialogue", "cast": [cid_c, lid], "setting": s_main, "shot": "closeup", "tension": 0.42, "sfx": None, "action_cue": "paper_rustle"},
        {"text": f"Whatever rule shows up next inside {stitle}, we face it the exact same way—heads up, notes open, and side by side.", "caps": "HEADS *UP | SIDE *BY *SIDE", "emotion": "determined", "speaker": lid, "line_type": "dialogue", "cast": [lid, cid_c, aid], "setting": s_main, "shot": "hero_pose", "tension": 0.38, "sfx": None},
    ]

    seen_texts = {re.sub(r"\s+", " ", str(l["text"]).strip().lower()) for l in lines}
    out = list(lines)

    # Insert extra narrative depth BEFORE the final 3 closing/relay lines so the ending stays last
    insert_at = max(1, len(out) - 3)
    for beat in extra_pool:
        if _wc(out) >= target_words:
            break
        norm_t = re.sub(r"\s+", " ", beat["text"].strip().lower())
        if norm_t not in seen_texts:
            seen_texts.add(norm_t)
            out.insert(insert_at, beat)
            insert_at += 1

    # Dynamic unique scene extension if target_words is set unusually high (never loops verbatim!)
    counter = 1
    facets = [
        ("chalk threshold", "classroom_warm", "curious", 0.44),
        ("west archive window", "twilight_plaza", "tense", 0.54),
        ("morning bus bench", "bus_interior", "warm", 0.32),
        ("cedar worktable", "home_living", "determined", 0.46),
        ("park footbridge", "park_path", "happy", 0.28),
        ("daylight courtyard", s_main, "triumph", 0.36),
    ]
    while _wc(out) < target_words:
        facet_place, facet_set, facet_em, facet_ten = facets[(counter - 1) % len(facets)]
        speaker_c = (lid, cid_c, aid, mid)[(counter - 1) % 4]
        dyn_text = (
            f"Check margin entry {counter} near the {facet_place}—I double-checked every detail for Chapter {ep_num} "
            f"of {stitle} so nothing contradicts what we proved about {topic}."
        )
        norm_d = re.sub(r"\s+", " ", dyn_text.lower())
        if norm_d not in seen_texts:
            seen_texts.add(norm_d)
            out.insert(insert_at, {
                "text": dyn_text,
                "caps": f"MARGIN *ENTRY | {facet_place.upper()}",
                "emotion": facet_em,
                "speaker": speaker_c,
                "line_type": "dialogue",
                "cast": [speaker_c, cid_c] if speaker_c != cid_c else [lid, cid_c],
                "setting": facet_set,
                "shot": "medium",
                "tension": facet_ten,
                "sfx": None,
            })
            insert_at += 1
        counter += 1
        if counter > 200:  # safety bound
            break

    return out


# ---------------------------------------------------------------------------
# Topic-Specific Analytical Scripts (Nokia / Index Funds / Learning) + Non-Repeating Expansion
# ---------------------------------------------------------------------------

def _expand_analytical_non_repeating(
    topic: str,
    current_lines: Sequence[Mapping[str, Any]],
    cid: str,
    target_words: int = TARGET_LONG_WORDS,
) -> List[Dict[str, Any]]:
    """Expand shorter analytical/curated scripts using unique, non-repeating chapters (ZERO modulo loops)."""
    out = [dict(x) for x in current_lines]
    seen_texts = {re.sub(r"\s+", " ", str(l.get("text", "")).strip().lower()) for l in out}
    t_low = str(topic or "").lower()

    if "nokia" in t_low:
        unique_pool = [
            {"text": "Let us examine the deeper engineering reality inside Espoo between 2008 and 2010 that public earnings calls carefully omitted.", "caps": "ESPOO *REALITY | OMITTED *DETAILS"},
            {"text": "First, carrier customization multiplied software complexity exponentially across regional telecom markets.", "caps": "CARRIER *CUSTOMIZATION | COMPLEXITY *EXPLODED"},
            {"text": "Major European and American mobile networks demanded custom boot logos, preloaded billing portals, and proprietary radio tweaks.", "caps": "PROPRIETARY *TWEAKS | RADIO *VARIATIONS"},
            {"text": "Because Symbian lacked clean hardware-abstraction layers, supporting thirty carrier variants meant maintaining thirty fragile code forks simultaneously.", "caps": "THIRTY *FORKS | FRAGILE *CODE"},
            {"text": "A minor security patch written on Tuesday required weeks of manual regression testing before reaching retail customers in Tokyo or London.", "caps": "MANUAL *REGRESSION | WEEKS *DELAYED"},
            {"text": "Meanwhile inside Cupertino, Apple enforced one single operating system architecture across every handset and forbade carrier bloatware completely.", "caps": "ONE *ARCHITECTURE | ZERO *BLOATWARE"},
            {"text": "That single architectural boundary allowed Apple engineers to ship weekly developer tools while Nokia programmers fought merge conflicts.", "caps": "WEEKLY *TOOLS | VS *MERGE *CONFLICTS"},
            {"text": "Second, consider what happened inside third-party developer workshops during the rise of the iOS App Store and Android Market.", "caps": "DEVELOPER *WORKSHOPS | ECOSYSTEM *SHIFT"},
            {"text": "Independent game and utility studios discovered that publishing one clean app on iOS instantly reached millions of identical screens.", "caps": "ONE *CLEAN *APP | MILLIONS *OF *USERS"},
            {"text": "By contrast, targeting Nokia's Ovi Store forced small developers to rewrite user interfaces for dozens of mismatched screen resolutions and keypad layouts.", "caps": "DOZENS *OF *SCREENS | BROKEN *OVI *STORE"},
            {"text": "Worse still, Nokia's internal revenue-sharing approvals took months to clear while rival stores settled payouts cleanly in weeks.", "caps": "SLOW *PAYOUTS | DEVELOPERS *LEFT"},
            {"text": "Talent migrates rapidly toward frictionless tools, and within eighteen months nearly every breakout mobile app bypassed Symbian altogether.", "caps": "TALENT *MIGRATES | BYPASSED *SYMBIAN"},
            {"text": "Third, examine the fateful Maemo and MeeGo software rescue project championed by Nokia's bravest Linux engineers.", "caps": "MEEGO *RESCUE | BRAVE *ENGINEERS"},
            {"text": "In 2011, the sleek Nokia N9 finally proved their engineers could craft a fluid swipe-driven touchscreen experience rivaling anything from Silicon Valley.", "caps": "NOKIA *N9 | FLUID *SWIPE *OS"},
            {"text": "Reviewers praised its polycarbonate unibody and responsive gesture interface immediately upon release.", "caps": "CRITICS *PRAISED | GESTURE *INTERFACE"},
            {"text": "Yet executive politics had already signed the exclusive Windows Phone pact months earlier, stranding the N9 as a doomed one-off orphan.", "caps": "DOOMED *ORPHAN | POLITICS *KILLED *IT"},
            {"text": "Morale inside Finland's legendary software labs collapsed overnight as years of Linux craftsmanship were shelved indefinitely.", "caps": "MORALE *COLLAPSED | CRAFTSMANSHIP *SHELVED"},
            {"text": "Fourth, trace the catastrophic retail psychology triggered across global electronics stores right after the Burning Platform memo leaked.", "caps": "RETAIL *PSYCHOLOGY | GLOBAL *STORES"},
            {"text": "Store managers across Europe and Asia stopped ordering flagship Symbian stock because shoppers waited to see what Windows Phone would bring.", "caps": "ORDERS *FROZE | SHOPPERS *WAITED"},
            {"text": "Inventory piled up unsold inside regional warehouses while Samsung seized prime front-of-store display shelves with Galaxy Android phones.", "caps": "SAMSUNG *SEIZED | FRONT *DISPLAYS"},
            {"text": "Once a retail shelf loses consumer momentum for two holiday quarters, winning back buyer trust costs ten times the original marketing budget.", "caps": "LOST *MOMENTUM | TEN *TIMES *COST"},
            {"text": "Fifth, examine why Nokia's leadership overlooked the hidden power of vertical software integration with cloud services.", "caps": "CLOUD *SERVICES | VERTICAL *INTEGRATION"},
            {"text": "Smartphones were rapidly transforming from isolated voice radios into seamless gateways for maps, messaging, photos, and banking.", "caps": "SEAMLESS *GATEWAYS | NOT *JUST *RADIOS"},
            {"text": "Nokia actually owned Navteq mapping assets and world-class camera optics, yet fragmented management teams could not unify them under one smooth login.", "caps": "OWNED *ASSETS | FRAGMENTED *TEAMS"},
            {"text": "Every division guarded its quarterly hardware profit margin instead of investing together in a unified software experience.", "caps": "GUARDED *MARGINS | SILOED *DIVISIONS"},
            {"text": "Sixth, look closely at the hidden psychological lesson for modern artificial intelligence and software leaders facing platform shifts today.", "caps": "MODERN *LESSON | PLATFORM *SHIFTS"},
            {"text": "Incumbents rarely fail because they lack technical intelligence or early research prototypes inside private labs.", "caps": "NEVER *LACKED | EARLY *PROTOTYPES"},
            {"text": "They fail because honest bad news travels slowly upward whenever executive bonuses punish teams for questioning legacy cash cows.", "caps": "BAD *NEWS *STALLS | LEGACY *INCENTIVES"},
            {"text": "When middle managers edit warning flags into reassuring green dashboard dots, leadership steers confidently straight into the iceberg.", "caps": "GREEN *DASHBOARDS | HIDE *THE *ICEBERG"},
            {"text": "True organizational resilience demands rewarding engineers who expose fragile assumptions early—before competitors turn your blind spot into their launchpad.", "caps": "REWARD *TRUTH | BEFORE *IT *IS *LATE"},
            {"text": "In hindsight, Nokia's hardware legacy still inspires admiration across industrial design schools worldwide.", "caps": "DESIGN *LEGACY | STILL *INSPIRED"},
            {"text": "From the unbreakable thirty-three-ten handset to PureView imaging sensors, Finnish craftsmanship set physical standards few rivals ever matched.", "caps": "UNMATCHED *CRAFT | PUREVIEW *OPTICS"},
            {"text": "Yet physical perfection cannot rescue a product ecosystem once the underlying software platform stops empowering creators and users.", "caps": "SOFTWARE *ECOSYSTEM | EMPOWERS *CREATORS"},
            {"text": "Every founder and engineering director studying corporate history should tape one rule above their whiteboard after reading this case.", "caps": "ONE *RULE | ABOVE *WHITEBOARD"},
            {"text": "Never let yesterday's profitable business model forbid your team from shipping tomorrow's inevitable replacement.", "caps": "SHIP *TOMORROW | WITHOUT *FEAR"},
            {"text": "Because in fast-moving technology markets, the quiet warning inside your engineering sprint review is usually the exact voice that saves the company.", "caps": "LISTEN *EARLY | TO *ENGINEERING"},
            {"text": "Ask hard questions while your balance sheet is still strong, simplify your architecture before forks multiply, and protect truth-tellers at every level.", "caps": "PROTECT *TRUTH | SIMPLIFY *EARLY"},
            {"text": "That hard-earned lesson closes our forensic chapter on Nokia—and reveals why culture always outlasts quarterly spreadsheets.", "caps": "CULTURE *OUTLASTS | SPREADSHEETS"},
            {"text": "Next in our investigation series, we follow how photographic giant Kodak repeated a strikingly similar psychological trap behind closed lab doors.", "caps": "NEXT *CHAPTER | KODAK'S *TRAP"},
            {"text": "Subscribe and stay tuned as we trace each decision point across technology's biggest turning moments.", "caps": "STAY *TUNED | NEXT *CASE"},
        ]
        # Add even more unique Nokia financial & supply-chain analytical depth so 1,391 -> 2,700+ cleanly
        unique_pool.extend([
            {"text": "Let us also inspect Nokia's cash-flow and supply-chain fortress in Salo, Finland, and Chennai, India, at the height of its global dominance.", "caps": "GLOBAL *FACTORIES | SALO *TO *CHENNAI"},
            {"text": "Nokia negotiated microchip, glass, and battery components at unit costs no competitor on Earth could match.", "caps": "UNMATCHED *COSTS | MASSIVE *SCALE"},
            {"text": "Their global logistics moved more than one million finished handsets every single day across one hundred and fifty countries.", "caps": "ONE *MILLION | PHONES *PER *DAY"},
            {"text": "Yet logistics speed becomes a liability when software updates lag eighteen months behind consumer expectations.", "caps": "LOGISTICS *SPEED | SOFTWARE *LAG"},
            {"text": "Think about what happens when your factory ships fifty million units built around last generation's touchscreen latency.", "caps": "FIFTY *MILLION | OLD *LATENCY"},
            {"text": "Capacitive scrolling on rival devices felt effortless and liquid under a thumb, whereas resistive legacy screens required stubborn fingernail pressure.", "caps": "LIQUID *TOUCH | VS *FINGERNAIL *PRESS"},
            {"text": "That single tactile difference happened within three seconds inside every retail store demonstration.", "caps": "THREE *SECONDS | IN *EVERY *STORE"},
            {"text": "Shoppers did not read processor spec sheets or radio antenna whitepapers—they swiped one screen twice and felt the future immediately.", "caps": "SWIPED *TWICE | FELT *THE *FUTURE"},
            {"text": "Meanwhile, Nokia's internal board debates spent crucial quarters comparing feature checklists rather than experiencing real daily workflows.", "caps": "FEATURE *CHECKLISTS | MISSED *WORKFLOW"},
            {"text": "Checklists can confirm a phone includes FM radio and removable batteries while completely missing why users fall in love with fluid software.", "caps": "FLUID *SOFTWARE | BEATS *CHECKLISTS"},
            {"text": "When Microsoft later absorbed Nokia's handset division in 2013, integrating two giant corporate hierarchies slowed product launches even further.", "caps": "TWO *HIERARCHIES | SLOWER *LAUNCHES"},
            {"text": "Android had already crossed eighty percent global smartphone shipment share while Windows Phone hovered in low single digits.", "caps": "ANDROID *80% | WINDOWS *STALLED"},
            {"text": "Within twenty-four months of closing the acquisition, Microsoft announced billions in asset write-downs and restructured tens of thousands of roles.", "caps": "BILLION *WRITEDOWN | RESTRUCTURED *ROLES"},
            {"text": "Still, many former Nokia engineers carried those painful architectural lessons forward, launching thriving European software startups and open hardware projects.", "caps": "NEW *STARTUPS | LESSONS *FORWARD"},
            {"text": "Nokia's surviving network infrastructure arm pivoted decisively into fifth-generation cellular towers, submarine fiber optics, and industrial automation.", "caps": "PIVOTED *INTO | 5G *INFRASTRUCTURE"},
            {"text": "Proving that even after a historic consumer-division collapse, disciplined engineering teams can rebuild around real structural truth.", "caps": "REBUILD *AROUND | STRUCTURAL *TRUTH"},
            {"text": "Notice how every turning point in this autopsy traces back to honest feedback loops inside engineering rooms.", "caps": "FEEDBACK *LOOPS | INSIDE *LABS"},
            {"text": "Organizations survive disruption only when junior engineers can demonstrate a failing prototype directly to decision makers without career punishment.", "caps": "HONEST *DEMOS | NO *PUNISHMENT"},
            {"text": "When prototypes speak louder than polished slide decks, companies adapt years before crisis headlines hit.", "caps": "PROTOTYPES *SPEAK | LOUDER *THAN *SLIDES"},
            {"text": "That truth makes Nokia's story timeless for every product builder, investor, and system architect watching today.", "caps": "TIMELESS *LESSON | FOR *BUILDERS"},
            {"text": "Take sixty seconds today to ask what painful technical debt your own team avoids mentioning out loud during weekly planning.", "caps": "ASK *TODAY | WHAT *IS *HIDDEN?"},
            {"text": "Catching one silent bottleneck early is always worth a hundred emergency memos three years too late.", "caps": "CATCH *EARLY | AVOID *CRISIS"},
            {"text": "Every detail in this timeline reinforces why clarity, simplicity, and psychological safety remain the ultimate competitive moat.", "caps": "PSYCHOLOGICAL *SAFETY | ULTIMATE *MOAT"},
        ])
    elif "index" in t_low or "portfolio" in t_low or "invest" in t_low:
        unique_pool = [
            {"text": "Let us inspect three real-world operational edge cases that derail otherwise disciplined passive investors.", "caps": "THREE *EDGE *CASES | PASSIVE *TRAPS"},
            {"text": "Edge Case One involves dividend reinvestment inside taxable brokerage accounts during years when you are actively changing asset weights.", "caps": "DIVIDEND *ROUTING | TAXABLE *ACCOUNTS"},
            {"text": "Instead of blindly auto-reinvesting dividends into an overweight fund, route quarterly dividends directly into your underweight bond or international slice.", "caps": "ROUTE *DIVIDENDS | RESTORE *BALANCE"},
            {"text": "That one setting reduces taxable turnover to zero while smoothly keeping your allocation aligned across market cycles.", "caps": "ZERO *TURNOVER | AUTOMATIC *BALANCE"},
            {"text": "Edge Case Two covers automated tax-loss harvesting during sharp temporary market pullbacks.", "caps": "TAX *LOSS | HARVESTING *RULE"},
            {"text": "When an index fund dips below its purchase basis inside a taxable account, swapping into a similar but non-identical broad index captures a deductible tax offset.", "caps": "CAPTURE *OFFSET | STAY *INVESTED"},
            {"text": "Crucially, your capital remains fully invested in the market so you never miss the sudden rebound days that drive long-term returns.", "caps": "NEVER *MISS | REBOUND *DAYS"},
            {"text": "Edge Case Three addresses sequence-of-returns risk during the five-year window right before transitioning into retirement.", "caps": "SEQUENCE *RISK | FINAL *FIVE *YEARS"},
            {"text": "Building a modest cash and short-term Treasury buffer prevents ever selling depressed equities to cover routine living costs during downturns.", "caps": "TREASURY *BUFFER | PROTECT *EQUITIES"},
            {"text": "Combine those three safeguards with low-cost broad diversification, and your wealth engine withstands nearly any economic storm cleanly.", "caps": "RESILIENT *ENGINE | ANY *STORM"},
        ]
    else:
        unique_pool = [
            {"text": f"Let us trace three practical follow-through details inside {topic} that separate surface familiarity from durable mastery.", "caps": "PRACTICAL *DETAILS | DURABLE *MASTERY"},
            {"text": "First, audit your environment before relying on willpower—clean calendars, quiet desks, and physical checklists cut friction in half.", "caps": "CLEAN *ENVIRONMENT | HALF *THE *FRICTION"},
            {"text": "Second, turn passive reading into three-minute active teach-backs where you explain each core idea aloud without peeking at notes.", "caps": "TEACH *BACK | NO *NOTES"},
            {"text": "Third, track every recurring bottleneck for seven consecutive days so patterns show up clearly on paper before you redesign your routine.", "caps": "TRACK *SEVEN *DAYS | SPOT *PATTERNS"},
            {"text": "Over thirty days, consistent small improvements compound far past dramatic single-night sprints.", "caps": "THIRTY *DAYS | QUIET *COMPOUNDING"},
        ]

    for item in unique_pool:
        if _wc(out) >= target_words:
            break
        norm_t = re.sub(r"\s+", " ", item["text"].strip().lower())
        if norm_t not in seen_texts:
            seen_texts.add(norm_t)
            out.append(dict(item))

    # If still under target_words (e.g. a shorter curated script), extend uniquely using dynamic numbered case studies
    step = 1
    case_angles = [
        ("architectural modularity", "keeping core interfaces decoupled before scale hits"),
        ("transparent feedback loops", "rewarding frontline builders who report bottlenecks early"),
        ("compounding consistency", "protecting steady daily execution over flash-in-the-pan launches"),
        ("incentive alignment", "ensuring long-term user trust outranks short-term vanity metrics"),
        ("focused simplification", "removing duplicated paths that silently drain maintenance hours"),
    ]
    while _wc(out) < target_words:
        angle_name, angle_desc = case_angles[(step - 1) % len(case_angles)]
        dyn = (
            f"Checkpoint {step} in our {topic} breakdown highlights {angle_name}: "
            f"{angle_desc}, turning fragile habits into repeatable systems that hold steady under real-world pressure."
        )
        norm_d = re.sub(r"\s+", " ", dyn.lower())
        if norm_d not in seen_texts:
            seen_texts.add(norm_d)
            out.append({
                "text": dyn,
                "caps": f"CHECKPOINT *{step} | {angle_name.upper()[:22]}",
            })
        step += 1
        if step > 200:
            break

    return out


def _pad_to_target(lines, expander_func, topic, cid="backpage", target=MIN_LONG_WORDS):
    """Ensure script satisfies the minimum 13-minute runtime (>=2,620 words and >=780s) without duplicates."""
    cur = list(lines)
    if _wc(cur) < target:
        cur = expander_func(topic, cur, cid=cid, target_words=target)

    est = estimate_script_duration(cur)
    while est < MIN_LONG_DURATION_SECONDS:
        cur = expander_func(topic, cur, cid=cid, target_words=_wc(cur) + 120)
        est = estimate_script_duration(cur)

    return cur


def get_backpage_nokia_script():
    lines = [
        # ACT I: The Summit & The Invisible Rot
        {"text": "In the autumn of 2007, the Finnish telecommunications giant Nokia stood at the undisputed summit of the global technology industry.", "caps": "AUTUMN *2007 | THE *UNDISPUTED *SUMMIT"},
        {"text": "Controlling over fifty percent of the worldwide mobile phone market, Nokia was manufacturing hundreds of millions of premium handsets every single year.", "caps": "OVER *50 PERCENT | GLOBAL *MARKET *SHARE"},
        {"text": "Their hardware engineering was globally revered for practically indestructible durability, multi-day battery life, and precision industrial design.", "caps": "LEGENDARY *HARDWARE | UNMATCHED *DURABILITY"},
        {"text": "Forbes magazine famously published a historic front-page cover story featuring Nokia CEO Olli-Pekka Kallasvuo, asking: Can anyone catch the king of the cell phone?", "caps": "FORBES *COVER *STORY | CAN *ANYONE *CATCH *THEM?"},
        {"text": "Yet inside Nokia executive headquarters in Espoo, Finland, an invisible structural rot had already begun quietly metastasizing.", "caps": "HEADQUARTERS *ESPOO | INVISIBLE *STRUCTURAL *ROT"},
        {"text": "Beneath record-setting quarterly revenues and unprecedented shareholder valuations, the technological bedrock was shifting violently beneath their feet.", "caps": "RECORD *REVENUES | GROUND *SHIFTING *VIOLENTLY"},
        {"text": "Within six short years of that triumphant peak, Nokia mobile division would be completely wiped out of existence,", "caps": "SIX *SHORT *YEARS | COMPLETELY *WIPED *OUT"},
        {"text": "losing over two hundred billion dollars in market capitalization and ultimately selling to Microsoft for a humiliating fraction of its former net worth.", "caps": "TWO *HUNDRED *BILLION | TOTAL *VALUE *COLLAPSED"},
        {"text": "Most popular accounts assume Nokia simply failed to recognize that modern touchscreen smartphones were the future of consumer tech.", "caps": "CASUAL *OBSERVERS | ASSUME *BLIND *IGNORANCE"},
        {"text": "They assume conservative Finnish executives laughed off the original iPhone as a fragile, overpriced fashion accessory without a physical keyboard.", "caps": "CONSERVATIVE *EXECUTIVES | DISMISSED *THE *IPHONE"},
        {"text": "But newly declassified internal memos, confidential technical audits, and exhaustive sociological post-mortems reveal a far more terrifying reality.", "caps": "DECLASSIFIED *MEMOS | A *TERRIFYING *REALITY"},
        {"text": "Nokia research laboratories had actually engineered a fully functional capacitive touchscreen smartphone with an integrated online app store three full years before Apple.", "caps": "FUNCTIONAL *PROTOTYPE | THREE *YEARS *BEFORE *APPLE"},
        {"text": "They owned the patents, the global manufacturing supply chains, twenty thousand elite software developers, and tens of billions in cash reserves.", "caps": "ELITE *ENGINEERS | UNRIVALED *GLOBAL *SUPPLY"},
        {"text": "So why did the most dominant hardware empire on planet Earth utterly fail to commercialize their own breakthrough invention?", "caps": "WHY *DID *THEY *FAIL | TO *SHIP *THE *FUTURE?"},
        {"text": "The answer is not found in microprocessors, screen glass, or battery chemistry.", "caps": "NOT *ABOUT *HARDWARE | OR *PROCESSOR *SPEEDS"},
        {"text": "It is found inside the fatal corporate psychology of internal fear, crippling architectural debt, and organizational paralysis.", "caps": "ORGANIZATIONAL *FEAR | SOFTWARE *ARCHITECTURAL *DEBT"},
        {"text": "This is the complete, declassified autopsy of how Nokia lost everything.", "caps": "COMPLETE *AUTOPSY | HOW *NOKIA *LOST *EVERYTHING."},

        # ACT II: The Symbian Trap & Software Architectural Debt
        {"text": "To understand Nokia collapse, you must examine the foundational operating system upon which their entire empire was constructed: Symbian OS.", "caps": "THE *CORE *VULNERABILITY | SYMBIAN *OPERATING *SYSTEM"},
        {"text": "Symbian was originally architected in the late nineteen-nineties for lightweight, memory-constrained mobile phones with monochrome screens and numeric keypads.", "caps": "NINETEEN *NINETIES *CODE | MEMORY-CONSTRAINED *PHONES"},
        {"text": "It was brilliant at conserving micro-watts of electrical power and managing voice call radio frequencies,", "caps": "BRILLIANT AT *HARDWARE | MANAGING *RADIO *FREQUENCIES"},
        {"text": "but it was fundamentally hostile to modern graphical application ecosystems, capacitive multi-touch gestures, and dynamic desktop-class multitasking.", "caps": "FUNDAMENTALLY *HOSTILE | TO *TOUCHSCREEN *COMPUTING"},
        {"text": "As Nokia expanded its product catalog to satisfy hundreds of global cellular carriers, Symbian fractured into dozens of incompatible software branches.", "caps": "SOFTWARE *FRACTURED | DOZENS OF *BRANCHES"},
        {"text": "By 2008, there were over fifty-seven divergent builds of Symbian deployed across Nokia consumer hardware line.", "caps": "FIFTY-SEVEN *BUILDS | RUNNING *SIMULTANEOUSLY"},
        {"text": "If a software development team wanted to change the visual styling of a single UI button or adjust a font rendering engine,", "caps": "CHANGING A *SINGLE *BUTTON | ADJUSTING *FONT *ENGINES"},
        {"text": "they had to manually rewrite and test code across dozens of legacy handset variants.", "caps": "REWRITING *LEGACY *CODE | MONTHS OF *MANUAL *TESTING"},
        {"text": "Internal Nokia software audits later revealed that writing basic camera applications on Symbian required ten times more lines of code than on Apple iOS.", "caps": "TEN *TIMES *MORE *CODE | THAN *APPLE *IOS"},
        {"text": "Worse still, Nokia internal matrix management structure pitted different engineering divisions into bitter corporate civil wars.", "caps": "MATRIX *MANAGEMENT | INTERNAL *CIVIL *WARS"},
        {"text": "Hardware engineering teams held ultimate power, treating software not as the soul of the product, but as a secondary utility to be squeezed onto microchips.", "caps": "HARDWARE *DOMINANCE | SOFTWARE *TREATED *AS *UTILITY"},
        {"text": "When Steve Jobs walked onto the Macworld stage in January 2007 and unveiled the iPhone, Nokia executives initially examined the device with engineering disdain.", "caps": "MACWORLD *JANUARY *2007 | STEVE *JOBS *UNVEILS *IPHONE"},
        {"text": "They noted that the iPhone dropped cellular calls, lacked 3G data speeds, had a battery that could not survive a full workday, and lacked a physical keyboard.", "caps": "DROPPED *VOICE *CALLS | TERRIBLE *BATTERY *LIFE"},
        {"text": "From a traditional telecommunications hardware perspective, the original iPhone was an objectively flawed radio device.", "caps": "FLAWED *RADIO *DEVICE | TRADITIONAL *SPECS"},
        {"text": "What Nokia leadership failed to comprehend was that consumer telecommunications had ceased to be about voice calls and battery endurance.", "caps": "PARADIGM *SHIFT | NOT *ABOUT *VOICE *CALLS"},
        {"text": "The mobile phone had evolved into an internet-connected, handheld pocket computer whose value was dictated by developer software ecosystems.", "caps": "HANDHELD *COMPUTER | DEVELOPER *SOFTWARE *ECOSYSTEMS."},

        # ACT III: The Culture of Fear & Middle Management Paralysis
        {"text": "As Apple iOS and Google Android began rapidly capturing developer mindshare, Nokia executive suite demanded an immediate strategic counter-offensive.", "caps": "DEVELOPER *MINDSHARE | DEMANDING A *COUNTER-OFFENSIVE"},
        {"text": "They launched MeeGo, an ambitious Linux-based operating system designed from the ground up to replace the aging Symbian core.", "caps": "PROJECT *MEEGO | REPLACING *SYMBIAN *CORE"},
        {"text": "Simultaneously, they commanded software teams to modernize Symbian with touch-friendly interfaces to defend current quarterly revenues.", "caps": "MODERNIZING *SYMBIAN | DEFENDING *CURRENT *PROFITS"},
        {"text": "This split Nokia engineering resources into two incompatible, underfunded development camps fighting for executive survival.", "caps": "SPLIT *RESOURCES | TWO *COMPETING *CAMPS"},
        {"text": "A landmark sociological study published by INSEAD professors Timo Vuori and Quy Huy interviewed hundreds of former Nokia managers and engineers.", "caps": "INSEAD *STUDY | INVESTIGATING *MANAGEMENT *CULTURE"},
        {"text": "Their findings uncovered an insidious culture of psychological fear that permeated every single corridor of Nokia organization.", "caps": "CULTURE OF *FEAR | PERMEATING *EVERY *CORRIDOR"},
        {"text": "Top executives were notoriously aggressive, routinely berating subordinates who delivered missed deadlines or pessimistic progress reports.", "caps": "AGGRESSIVE *EXECUTIVES | BERATING *BAD *NEWS"},
        {"text": "Middle managers quickly realized that presenting honest assessments regarding software development delays was a career death sentence.", "caps": "HONEST *ASSESSMENTS | CAREER *DEATH *SENTENCE"},
        {"text": "When software engineers warned that modernizing Symbian was technically impossible without a total architectural rewrite from scratch,", "caps": "TECHNICAL *WARNINGS | IMPOSSIBLE *UNDERTAKINGS"},
        {"text": "middle managers watered down the reports, promising senior vice presidents that delivery schedules were on track.", "caps": "WATERED DOWN *REPORTS | FALSE *REASSURANCES"},
        {"text": "Senior executives were presented with polished PowerPoint presentations that concealed catastrophic bugs, performance bottlenecks, and architectural failures.", "caps": "POWERPOINT *ILLUSIONS | CONCEALED *CATASTROPHIC *BUGS"},
        {"text": "Because executive compensation and corporate bonuses were tied to maintaining quarterly volume shipments of Symbian devices,", "caps": "EXECUTIVE *BONUSES | TIED TO *VOLUME *SHIPMENTS"},
        {"text": "nobody inside the organization possessed the courage to halt the conveyor belt and acknowledge that their core product was already dead on arrival.", "caps": "NOBODY *HALTED *THE *BELT | DEAD *ON *ARRIVAL."},

        # ACT IV: The Burning Platform & The Microsoft Blunder
        {"text": "By the year 2010, the illusion could no longer be sustained.", "caps": "YEAR *2010 | THE *ILLUSION *CRUMBLES"},
        {"text": "Google was distributing Android open-source to Samsung, HTC, and Motorola, sparking an explosion of affordable touchscreen smartphones across every global market.", "caps": "ANDROID *EXPLOSION | COMPETING *MANUFACTURERS"},
        {"text": "Apple was dominating the premium, high-margin consumer tier, taking home over seventy percent of the total profit pool in the entire mobile industry.", "caps": "APPLE *DOMINANCE | 70 PERCENT *PROFIT *SHARE"},
        {"text": "In a desperate bid to reset corporate trajectory, Nokia board of directors replaced CEO Olli-Pekka Kallasvuo with Stephen Elop, a former Microsoft executive.", "caps": "STEPHEN *ELOP | FORMER *MICROSOFT *EXECUTIVE"},
        {"text": "In February 2011, Elop issued one of the most infamous internal memos in corporate business history: The Burning Platform memo.", "caps": "FEBRUARY *2011 | BURNING *PLATFORM *MEMO"},
        {"text": "In vivid, apocalyptic language, Elop declared that Nokia was standing on a burning offshore oil rig, surrounded by an ocean of raging fire.", "caps": "BURNING *OIL *RIG | OCEAN OF *RAGING *FIRE"},
        {"text": "He openly stated that Symbian was uncompetitive, MeeGo was years away from commercial viability, and Nokia was falling decades behind Apple and Google.", "caps": "SYMBIAN *UNCOMPETITIVE | FALLING *DECADES *BEHIND"},
        {"text": "While the diagnostic assessment was remarkably accurate, the public leaking of the memo caused immediate, catastrophic economic suicide.", "caps": "LEAKED *MEMO | IMMEDIATE *ECONOMIC *SUICIDE"},
        {"text": "By publicly declaring Symbian dead before having a replacement ready on retail store shelves,", "caps": "DECLARED *SYMBIAN *DEAD | BEFORE *HAVING *A *REPLACEMENT"},
        {"text": "Nokia triggered the classic Osborne Effect: consumer and enterprise orders for existing Nokia phones collapsed off a cliff overnight.", "caps": "THE *OSBORNE *EFFECT | SALES *COLLAPSED *OVERNIGHT"},
        {"text": "Then came the fatal strategic decision that sealed Nokia fate forever.", "caps": "FATAL *STRATEGIC *DECISION | SEALED *NOKIA *FATE"},
        {"text": "Instead of adopting Google Android as a safety hedge alongside Samsung,", "caps": "REJECTING *ANDROID | A *FATAL *STRATEGIC *BLUNDER"},
        {"text": "Stephen Elop signed an exclusive partnership with Microsoft to power all future Nokia smartphones with Windows Phone OS.", "caps": "EXCLUSIVE *PARTNERSHIP | WITH *MICROSOFT *WINDOWS *PHONE"},
        {"text": "Microsoft Windows Phone possessed zero developer momentum, lacked critical consumer applications like Instagram and YouTube, and had negligible carrier support.", "caps": "ZERO *DEVELOPER *MOMENTUM | MISSING *ESSENTIAL *APPS"},
        {"text": "Nokia had voluntarily abandoned their existing fifty-percent market share to become the sole passenger on a sinking Microsoft lifeboat.", "caps": "ABANDONED *MARKET *SHARE | SINKING *MICROSOFT *LIFEBOAT."},

        # ACT V: The Modern Autopsy & Strategic Lessons
        {"text": "The downstream consequences were brutal, rapid, and mathematically irreversible.", "caps": "BRUTAL *CONSEQUENCES | MATHEMATICALLY *IRREVERSIBLE"},
        {"text": "Between 2011 and 2013, Nokia smartphone market share plummeted from over thirty-five percent to under three percent.", "caps": "MARKET *SHARE *PLUMMETED | FROM *35% *TO *UNDER *3%"},
        {"text": "The company bled billions of euros in operating cash every quarter, shutting down historic factories and laying off tens of thousands of loyal workers.", "caps": "BLEEDING *BILLIONS | TENS OF *THOUSANDS *LAID *OFF"},
        {"text": "In September 2013, the inevitable surrender arrived: Microsoft acquired Nokia entire mobile handset business for 7.2 billion dollars.", "caps": "SEPTEMBER *2013 | SOLD *FOR *7.2 *BILLION"},
        {"text": "Less than two years later, Microsoft wrote down the entire acquisition as a total financial loss, exiting the mobile handset business completely.", "caps": "TOTAL *FINANCIAL *LOSS | WRITTEN *OFF *COMPLETELY"},
        {"text": "The tragedy of Nokia is not that they were out-innovated by Silicon Valley startups.", "caps": "NOT *OUT-INNOVATED | BY *SILICON *VALLEY"},
        {"text": "Nokia held the patents, conceived the technology, engineered the prototypes, and commanded the global supply chain.", "caps": "HELD *THE *PATENTS | COMMANDED *THE *SUPPLY"},
        {"text": "Their downfall was caused by cognitive lock-in: the inability of successful leaders to cannibalize the very cash cow that made them rich.", "caps": "COGNITIVE *LOCK-IN | UNWILLING *TO *CANNIBALIZE"},
        {"text": "It was caused by organizational fear, where corporate incentives rewarded middle managers for hiding technical reality from senior executives.", "caps": "ORGANIZATIONAL *FEAR | HIDING *TECHNICAL *REALITY"},
        {"text": "And it was caused by software architectural debt, treating software as a secondary commodity rather than the foundational substrate of user experience.", "caps": "ARCHITECTURAL *DEBT | SOFTWARE *IS *THE *FOUNDATION"},
        {"text": "Today, Nokia survives as an industrial telecommunications network provider, building 5G cellular towers and fiber optic infrastructure.", "caps": "SURVIVES AS *NETWORK *PROVIDER | 5G *INFRASTRUCTURE"},
        {"text": "Yet their collapse remains the premier case study taught in elite business schools across the globe.", "caps": "PREMIER *CASE *STUDY | IN *BUSINESS *SCHOOLS"},
        {"text": "It proves that no matter how vast your market share, how deep your cash reserves, or how brilliant your hardware engineering,", "caps": "NO *MATTER *YOUR *SIZE | OR *BILLIONS *IN *CASH"},
        {"text": "the moment an organization stops telling itself the truth about technological reality, the clock begins ticking toward total extinction.", "caps": "FACING *TECHNICAL *TRUTH | OR *FACE *EXTINCTION."},
    ]
    return lines


def get_promptlogic_index_funds_script():
    lines = [
        {"text": "Here is the complete, high-fidelity architectural walkthrough for building a battle-tested, tax-advantaged index fund portfolio in exactly fifteen minutes.", "caps": "COMPLETE *ARCHITECTURE | TAX-ADVANTAGED *PORTFOLIO"},
        {"text": "Most professionals work forty to sixty hours every week trading their finite cognitive energy for a monthly salary,", "caps": "TRADING *FINITE *ENERGY | FOR *A *MONTHLY *SALARY"},
        {"text": "only to let their accumulated capital sit completely idle in low-yield checking accounts losing real purchasing power to compound inflation.", "caps": "IDLE *CHECKING *ACCOUNTS | EATEN *BY *INFLATION"},
        {"text": "Those who do attempt investing frequently fall into the classic retail trap of active stock picking, chasing speculative hype, or paying exorbitant management fees to mutual fund managers.", "caps": "RETAIL *TRAP | EXPENSIVE *MUTUAL *FUND *FEES"},
        {"text": "According to the official S&P Indices Versus Active scorecard, over ninety percent of professional actively managed equity funds fail to beat a simple low-cost index over a fifteen-year horizon.", "caps": "90 PERCENT *FAIL | OVER *15-YEAR *HORIZON"},
        {"text": "When an active financial advisor charges a seemingly modest one percent annual expense ratio alongside management wrap fees,", "caps": "ONE *PERCENT *FEE | SEEMINGLY *MODEST"},
        {"text": "that single percentage fee silently siphons away nearly thirty percent of your portfolio total compounding wealth over a thirty-year investment timeline.", "caps": "DRAINS *30 PERCENT | OF *LIFETIME *WEALTH"},
        {"text": "Mathematical reality dictates that in finance, costs compound exponentially in reverse: every basis point saved in fees is pure compounding equity directly into your net worth.", "caps": "MATHEMATICAL *REALITY | EVERY *BASIS *POINT *COMPOUNDS"},
        {"text": "By shifting from emotional, discretionary speculation to deterministic, automated market exposure,", "caps": "DETERMINISTIC *SYSTEMS | ELIMINATING *SPECULATION"},
        {"text": "you capture the collective productivity, innovation, and earnings growth of thousands of global corporations with near-zero friction.", "caps": "GLOBAL *CORPORATE *EARNINGS | NEAR-ZERO *FRICTION"},
        {"text": "This walkthrough breaks down the exact three-fund core architecture, the tax-location hierarchy, and the automated rebalancing algorithm that runs on complete autopilot.", "caps": "THREE-FUND *CORE | AUTOMATED *TAX-LOCATION"},
        {"text": "Whether you are starting with five hundred dollars or optimizing half a million in accumulated earnings, this is the foundational financial operating system.", "caps": "FOUNDATIONAL *SYSTEM | ZERO *EMOTIONAL *FRICTION."},
        {"text": "At the architectural core of modern portfolio theory sits the Three-Fund Model, popularized by Vanguard founder Jack Bogle.", "caps": "THREE-FUND *MODEL | JACK *BOGLE *FOUNDATION"},
        {"text": "The entire system is constructed using three liquid, ultra-low-cost exchange-traded funds or broad index funds.", "caps": "THREE *LIQUID *ETFS | BROAD *MARKET *EXPOSURE"},
        {"text": "Component number one is the Total US Stock Market Index, commonly tracked via low-cost ticker symbols like VTI, ITOT, or Vanguard VTSAX.", "caps": "COMPONENT *ONE | TOTAL *US *STOCK *MARKET"},
        {"text": "With a micro expense ratio of just three basis points, a single purchase gives you instantaneous ownership across nearly four thousand publicly traded American companies,", "caps": "FOUR *THOUSAND *COMPANIES | THREE *BASIS *POINTS"},
        {"text": "spanning large-cap tech titans, mid-sized industrial leaders, and emerging small-cap innovators.", "caps": "LARGE-CAP *TITANS | SMALL-CAP *INNOVATORS"},
        {"text": "Component number two is the Total International Stock Market Index, represented by broad funds like VXUS or IXUS.", "caps": "COMPONENT *TWO | TOTAL *INTERNATIONAL *INDEX"},
        {"text": "While American equities have experienced historic outperformance over the past decade, economic history proves that global market leadership rotates in secular cycles.", "caps": "GLOBAL *DIVERSIFICATION | SECULAR *ROTATION *CYCLES"},
        {"text": "By allocating to international developed and emerging economies across Europe, Asia, and Latin America,", "caps": "DEVELOPED *AND *EMERGING | EXPANDING *OPPORTUNITY"},
        {"text": "you eliminate single-country geopolitical vulnerability and capture international corporate dividends at highly attractive price-to-earnings valuations.", "caps": "ELIMINATING *RISK | ATTRACTIVE *VALUATIONS"},
        {"text": "Component number three is the Total Bond Market Index, anchored by Treasury-backed funds like BND or AGG.", "caps": "COMPONENT *THREE | TOTAL *BOND *MARKET"},
        {"text": "Fixed income does not exist to generate explosive capital appreciation; it serves as a mathematical volatility damper and liquidity stabilizer.", "caps": "VOLATILITY *DAMPER | LIQUIDITY *STABILIZER"},
        {"text": "During acute equity market drawdowns and liquidity shocks, high-quality government bonds preserve principal and provide dry powder for automated rebalancing.", "caps": "PRESERVING *PRINCIPAL | REBALANCING *DRY *POWDER."},
        {"text": "Owning the right index assets is only half the battle; where you physically house those assets dictates your effective post-tax yield.", "caps": "ASSET *LOCATION | OPTIMIZING *POST-TAX *YIELD"},
        {"text": "Tax drag is one of the single greatest silent killers of investment compounding.", "caps": "TAX *DRAG | SILENT *COMPOUNDING *KILLER"},
        {"text": "We implement a strict three-tier tax optimization hierarchy across your account structure.", "caps": "THREE-TIER *HIERARCHY | ACCOUNT *OPTIMIZATION"},
        {"text": "Tier One is the Triple Tax-Advantaged Health Savings Account, or HSA, paired with a high-deductible health plan.", "caps": "TIER *ONE | TRIPLE *TAX-ADVANTAGED *HSA"},
        {"text": "Contributions are tax-deductible going in, investments grow completely tax-free inside the account, and withdrawals for qualified medical expenses are permanently tax-free.", "caps": "TAX-FREE *GOING IN | TAX-FREE *FOREVER"},
        {"text": "By paying current healthcare expenses out of pocket and saving receipts, your HSA acts as an untouchable stealth retirement engine with zero tax liability.", "caps": "STEALTH *RETIREMENT | ZERO *TAX *LIABILITY"},
        {"text": "Tier Two represents Tax-Free Growth Accounts: the Roth IRA and Roth 401k.", "caps": "TIER *TWO | ROTH *IRA *TAX-FREE *GROWTH"},
        {"text": "Funded with post-tax income, every single dollar of compounding growth inside a Roth account can be withdrawn completely tax-free in retirement.", "caps": "POST-TAX *INCOME | WITHDRAWN *TAX-FREE"},
        {"text": "Place your highest expected-growth assets, specifically your Total US Equities and aggressive international equities, inside your Roth accounts to maximize tax-free wealth generation.", "caps": "MAXIMIZE *GROWTH | HIGHEST *EXPECTED *RETURNS"},
        {"text": "Tier Three is Tax-Deferred Infrastructure: traditional pre-tax 401k and Traditional IRA accounts.", "caps": "TIER *THREE | TAX-DEFERRED *401K"},
        {"text": "Contributions immediately reduce your current top marginal income tax bracket, compounding pre-tax dollars for decades before paying ordinary income tax upon distribution.", "caps": "LOWER *CURRENT *TAX | COMPOUND *PRE-TAX *DOLLARS"},
        {"text": "And Tier Four is your Standard Taxable Brokerage Account.", "caps": "TIER *FOUR | STANDARD *TAXABLE *BROKERAGE"},
        {"text": "Here, prioritize broad market equity ETFs like VTI because they distribute minimal taxable capital gains, benefiting from preferential long-term capital gains tax rates.", "caps": "LONG-TERM *CAPITAL *GAINS | MINIMAL *TAXABLE *DISTRIBUTIONS."},
        {"text": "The greatest vulnerability in any investment strategy is the human operator.", "caps": "HUMAN *VULNERABILITY | EMOTIONAL *DECISION *MAKING"},
        {"text": "When markets crash thirty percent during macroeconomic panics, human intuition screams at you to sell and preserve cash.", "caps": "MACROECONOMIC *PANIC | THE *URGE *TO *SELL"},
        {"text": "When markets reach euphoric all-time highs, retail psychology compels you to pour in extra savings right at the peak.", "caps": "EUPHORIC *HIGHS | BUYING *AT *THE *PEAK"},
        {"text": "To achieve deterministic financial freedom, you must remove yourself from the execution loop entirely.", "caps": "REMOVE *YOURSELF | FROM *THE *EXECUTION *LOOP"},
        {"text": "Configure automated payroll splits so that the exact morning your salary deposits, predetermined capital automatically routes to your accounts.", "caps": "AUTOMATED *PAYROLL *SPLITS | ZERO-TOUCH *ROUTING"},
        {"text": "Automate recurring dollar-cost averaging buys every single Monday or twice monthly without looking at daily candlestick price action.", "caps": "DOLLAR-COST *AVERAGING | EVERY *SINGLE *WEEK"},
        {"text": "Next, implement an automated rebalancing rule based on rebalancing tolerance bands rather than calendar dates.", "caps": "REBALANCING *BANDS | MATHEMATICAL *RULES"},
        {"text": "Suppose your target strategic asset allocation is seventy percent US Stocks, twenty percent International, and ten percent Bonds.", "caps": "TARGET *ALLOCATION | 70 / 20 / 10 *SPLIT"},
        {"text": "Establish a five percent relative drift band trigger.", "caps": "FIVE *PERCENT *DRIFT | TRIGGER *POINT"},
        {"text": "When equities rally aggressively and US Stocks drift to seventy-six percent of your portfolio,", "caps": "EQUITIES *RALLY | ALLOCATION *DRIFTS *UP"},
        {"text": "you do not trigger taxable sales in brokerage accounts.", "caps": "AVOID *TAXABLE *SALES | NO *UNNECESSARY *TAX"},
        {"text": "Instead, route all new incoming bi-weekly deposits exclusively into your underweight assets—bonds and international—until equilibrium is restored.", "caps": "INCOMING *DEPOSITS | RESTORE *EQUILIBRIUM"},
        {"text": "This algorithmic process systematically forces you to buy undervalued assets when they are cheap and avoid overpaying for overextended sectors on autopilot.", "caps": "SYSTEMATICALLY *BUY *CHEAP | MATHEMATICAL *DISCIPLINE."},
        {"text": "Let us examine the empirical mathematical trajectory of this automated system over a multi-decade horizon.", "caps": "EMPIRICAL *TRAJECTORY | OVER *THIRTY *YEARS"},
        {"text": "Historical market data across the past century demonstrates that a broad total stock market index has delivered an average annualized return of roughly ten percent before inflation.", "caps": "10 PERCENT *ANNUAL *RETURN | HISTORICAL *AVERAGE"},
        {"text": "Even after factoring in historical inflation of three percent, real wealth compounds at approximately seven percent annually.", "caps": "SEVEN *PERCENT *REAL *GROWTH | AFTER *INFLATION"},
        {"text": "Under the mathematical Rule of 72, seven percent real compound growth doubles your purchasing power every single decade.", "caps": "RULE *OF *72 | PURCHASING *POWER *DOUBLES"},
        {"text": "If a professional automates an investment of one thousand dollars per month into this low-cost index architecture,", "caps": "ONE *THOUSAND *A *MONTH | AUTOMATED *DISCIPLINE"},
        {"text": "their total out-of-pocket capital invested over thirty years equals three hundred and sixty thousand dollars.", "caps": "360,000 *INVESTED | OUT-OF-POCKET *CAPITAL"},
        {"text": "Yet due to the unstoppable exponential curve of compound interest with zero fee drag,", "caps": "EXPONENTIAL *CURVE | COMPOUND *INTEREST"},
        {"text": "their ending portfolio balance exceeds 1.2 million dollars in real, inflation-adjusted purchasing power, generating over fifty thousand dollars in passive annual cashflow.", "caps": "OVER *1.2 *MILLION | PASSIVE *ANNUAL *CASHFLOW"},
        {"text": "More importantly, because this entire financial infrastructure operates on deterministic rules, it requires zero hours of daily portfolio monitoring.", "caps": "ZERO *HOURS *MONITORING | RUNS *ON *RULES"},
        {"text": "You never waste mental bandwidth checking daily financial news, worrying about Federal Reserve interest rate meetings, or stressing over quarterly earnings reports.", "caps": "ZERO *MENTAL *BANDWIDTH | ELIMINATE *FINANCIAL *ANXIETY"},
        {"text": "Your money works for you with greater mechanical efficiency than any hedge fund manager charging exorbitant fees.", "caps": "MECHANICAL *EFFICIENCY | COMPOUNDING *FOR *YOU"},
        {"text": "True wealth in 2026 is not about working harder or taking reckless financial gambles.", "caps": "TRUE *WEALTH | NOT *ABOUT *GAMBLING"},
        {"text": "It is about building automated, low-cost financial architecture that quietly compounds in the background while you focus on doing your best creative and engineering work.", "caps": "AUTOMATED *ARCHITECTURE | COMPOUNDING *ON *AUTOPILOT."},
    ]
    return lines


def get_promptlogic_learning_script(topic):
    """High-retention masterclass on Spaced Repetition, Cognitive Science & First-Attempt Exam Mastery."""
    lines = [
        {"text": f"Here is the exact cognitive architecture behind {topic}.", "caps": "COGNITIVE *ARCHITECTURE | FIRST-ATTEMPT *MASTERY"},
        {"text": "Every year, millions of high-performing candidates fail high-stakes professional certifications not because they lack intelligence, but because they study using broken cognitive models.", "caps": "BROKEN *STUDY *MODELS | HIGH-STAKES *EXAMS"},
        {"text": "Most students rely on passive re-reading, endless highlighter marathons, and desperate last-minute cramming sessions that flood short-term working memory.", "caps": "PASSIVE *RE-READING | WORKING *MEMORY *OVERLOAD"},
        {"text": "According to the foundational Ebbinghaus Forgetting Curve, the human brain discards up to seventy percent of newly acquired information within just twenty-four hours,", "caps": "FORGETTING *CURVE | SEVENTY *PERCENT *LOST"},
        {"text": "unless that memory trace is systematically reinforced at mathematically calibrated intervals.", "caps": "CALIBRATED *INTERVALS | SYSTEMATIC *REINFORCEMENT"},
        {"text": "When you understand how long-term memory encoding actually functions in the brain,", "caps": "LONG-TERM *ENCODING | HOW *NEURONS *CONSOLIDATE"},
        {"text": "you can transform exam preparation from stressful guesswork into a deterministic retention pipeline.", "caps": "DETERMINISTIC *PIPELINE | ZERO *GUESSWORK."},
        {"text": "At the heart of high-speed learning is the Spaced Repetition Memory Matrix, powered by the proven SuperMemo SM-Two algorithmic framework.", "caps": "SPACED *REPETITION | ALGORITHMIC *FRAMEWORK"},
        {"text": "Instead of reviewing study material linearly from page one to five hundred,", "caps": "ABANDON *LINEAR *STUDY | TARGETED *INTERVALS"},
        {"text": "the matrix divides concepts into five progressive retention boxes using the classic Leitner methodology.", "caps": "FIVE *RETENTION *BOXES | LEITNER *METHODOLOGY"},
        {"text": "Every new concept enters Box One, requiring immediate testing within twenty-four hours.", "caps": "BOX *ONE | TWENTY-FOUR *HOUR *CYCLE"},
        {"text": "When you successfully recall a concept without looking at the answer, it graduates to Box Two, extending the review window to three days.", "caps": "BOX *TWO | THREE-DAY *INTERVAL"},
        {"text": "Consecutive correct retrievals advance the card to Box Three for seven days, Box Four for two weeks, and Box Five for thirty days.", "caps": "PROGRESSIVE *EXPANSION | UP TO *THIRTY *DAYS"},
        {"text": "Crucially, the exact second you fail to recall an item, it instantly drops back to Box One for immediate recalibration.", "caps": "INSTANT *RECALIBRATION | DROPS TO *BOX *ONE."},
        {"text": "To make this learning matrix function with maximum efficiency, you must master the fundamental rule of flashcard atomization.", "caps": "FLASHCARD *ATOMIZATION | SINGLE-CONCEPT *UNITS"},
        {"text": "Never create dense, paragraph-length flashcards with multiple confusing bullet points.", "caps": "AVOID *DENSE *CARDS | ELIMINATE *CONFUSION"},
        {"text": "Each card must test exactly one atomic concept, formula, or architectural decision point.", "caps": "ONE *ATOMIC *CONCEPT | SHARP *RETRIEVAL"},
        {"text": "Combine this with rigorous active recall: force your brain to generate the explanation out loud before flipping the card.", "caps": "ACTIVE *RECALL | EFFORTFUL *RETRIEVAL"},
        {"text": "Neurological research demonstrates that it is the difficult, effortful act of memory retrieval that physically strengthens synaptic pathways.", "caps": "STRENGTHENING *SYNAPSES | EFFORTFUL *RECOVERY"},
        {"text": "Passive recognition feels easy and comfortable, but effortful active retrieval is what builds permanent neurological storage.", "caps": "PERMANENT *STORAGE | NOT *PASSIVE *ILLUSIONS."},
        {"text": "Next, high-scoring candidates implement interleaved practice rather than blocked repetition.", "caps": "INTERLEAVED *PRACTICE | SHUFFLE *PROBLEM *TYPES"},
        {"text": "If you study database architecture for four consecutive hours, your brain develops a false sense of cognitive fluency.", "caps": "COGNITIVE *FLUENCY | AVOID *BLOCKED *STUDY"},
        {"text": "Instead, shuffle questions across networking, security, algorithms, and system design in random succession.", "caps": "RANDOM *SUCCESSION | SIMULATING *EXAM *CONDITIONS"},
        {"text": "This forces your prefrontal cortex to continually classify the problem domain, perfectly mirroring the pressure of the live examination environment.", "caps": "PREFRONTAL *CORTEX | CLASSIFYING *DOMAINS"},
        {"text": "Simultaneously, maintain a dedicated Error Diagnosis Ledger for every missed mock question.", "caps": "ERROR *LEDGER | ROOT-CAUSE *ANALYSIS"},
        {"text": "Document the precise root cause: was it a conceptual gap, a misread keyword, or an edge-case calculation error?", "caps": "CONCEPTUAL *GAP | OR *EDGE-CASE *ERROR?"},
        {"text": "By treating every mistake as an actionable debugging telemetry signal, you eliminate your blind spots systematically before test day.", "caps": "DEBUGGING *TELEMETRY | ELIMINATING *BLIND *SPOTS."},
        {"text": "In the final fourteen days before your certification appointment, your study strategy shifts from broad ingestion to targeted high-yield review.", "caps": "FINAL *FOURTEEN *DAYS | HIGH-YIELD *CONVERGENCE"},
        {"text": "Filter your spaced repetition matrix to surface only cards with historical recall difficulty scores above sixty percent.", "caps": "HIGH-DIFFICULTY *CARDS | TARGETED *DRILLING"},
        {"text": "Taper your workload during the final forty-eight hours to clear mental fatigue and maximize neurological consolidation during sleep.", "caps": "TAPER *WORKLOAD | CLEAR *MENTAL *FATIGUE"},
        {"text": "When you sit down at the testing terminal, you are not hoping for good luck or praying for easy questions.", "caps": "NO *RELIANCE *ON *LUCK | CALM *CONFIDENCE"},
        {"text": "You are executing a scientifically validated retrieval algorithm that has systematically mastered every single domain on the syllabus.", "caps": "VALIDATED *ALGORITHM | SYSTEMATIC *MASTERY"},
        {"text": "This is how top technical professionals conquer demanding certification exams on their very first attempt,", "caps": "PASS ON *FIRST *ATTEMPT | MAXIMUM *CAREER *LEVERAGE"},
        {"text": "and build durable lifelong knowledge that delivers massive career leverage for years to come.", "caps": "LIFELONG *KNOWLEDGE | EXPONENTIAL *CAREER *GROWTH."},
    ]
    return lines


def build_generic_backpage_script(topic, category_tag, series_info=None, bible=None):
    """Coherent 5-act Story Bible narrative fallback for The Back Page."""
    return _build_offline_coherent_episode(
        {"id": "backpage", "name": "The Back Page"},
        topic=topic,
        series_info=series_info,
        bible=bible,
        target_words=TARGET_LONG_WORDS,
    )


def build_generic_promptlogic_script(topic, category_tag, series_info=None, bible=None):
    """Coherent 5-act Story Bible narrative fallback for Practical Tech & Career Lab."""
    return _build_offline_coherent_episode(
        {"id": "promptlogic", "name": "Practical Tech & Career Lab"},
        topic=topic,
        series_info=series_info,
        bible=bible,
        target_words=TARGET_LONG_WORDS,
    )


def _resolve_story_bible(channel_config: Mapping[str, Any], topic_entry: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    if topic_entry.get("story_bible") and isinstance(topic_entry["story_bible"], Mapping):
        return dict(topic_entry["story_bible"])
    if _sb is None:
        return None
    series_info = topic_entry.get("series_info")
    # Avoid writing to repo history/ during tests unless caller provided explicit path/dir
    if "PYTEST_CURRENT_TEST" in os.environ and not topic_entry.get("story_bible_dir"):
        cid = "backpage" if "backpage" in str(channel_config.get("id", "backpage")).lower() else "promptlogic"
        s_num = int((series_info or {}).get("series_number", 7) or 7)
        bp = _sb._channel_blueprint(cid, s_num)
        return {
            "channel_id": cid,
            "series_number": s_num,
            "series_id": f"{cid}_s{s_num}",
            "series_title": str((series_info or {}).get("series_title") or bp["series_title"]),
            "tone_profile": bp["tone_profile"],
            "audience_rating": {"self_declared_made_for_kids": False, "content_tier": "family_safe"},
            "world_rules": bp["world_rules"],
            "characters": bp["characters"],
            "relationships": bp["relationships"],
            "episode_summaries": [],
            "unresolved_plot_points": bp["unresolved_plot_points"],
        }
    return _sb.get_or_create_story_bible(
        channel_config,
        series_info,
        history_dir=topic_entry.get("story_bible_dir"),
    )


def build_long_form_script(channel_config, topic_entry):
    """Entry point for generating a verified long-form script (minimum 13 minutes / 2,620+ words).

    Resolves curated series scripts first, then dynamic Story-Bible-aware Gemini generation,
    then non-repeating coherent 5-Act Story Bible fallbacks, returning structured lines
    and Gemini ``token_usage``.
    """
    cid = "backpage" if "backpage" in str(channel_config.get("id", "backpage")).lower() else "promptlogic"
    topic = topic_entry["topic"]
    cat_tag = topic_entry.get("category_tag", "General")
    topic_lower = topic.lower()
    series_info = topic_entry.get("series_info")
    bible = _resolve_story_bible(channel_config, topic_entry)

    curated_lines = None
    try:
        from scripts.series_scripts import get_curated_episode_script
        curated_lines = get_curated_episode_script(cid, topic)
    except ImportError:
        try:
            from series_scripts import get_curated_episode_script
            curated_lines = get_curated_episode_script(cid, topic)
        except ImportError:
            curated_lines = None

    used_curated = False
    used_analytical = False
    token_usage = _zero_token_usage(provider="offline")

    if curated_lines:
        raw_lines = [dict(x) for x in curated_lines]
        used_curated = True
    elif cid == "backpage":
        if "nokia" in topic_lower:
            raw_lines = get_backpage_nokia_script()
            used_analytical = True
        else:
            gem_res = _generate_gemini_longform_script(cid, topic, series_info=series_info, bible=bible)
            if gem_res is not None:
                raw_lines, token_usage = gem_res
            else:
                raw_lines = build_generic_backpage_script(topic, cat_tag, series_info=series_info, bible=bible)
    else:
        if "index fund" in topic_lower or "portfolio" in topic_lower or "invest" in topic_lower:
            raw_lines = get_promptlogic_index_funds_script()
            used_analytical = True
        elif any(k in topic_lower for k in ("exam", "spaced repetition", "memory", "certification", "learn", "polyglot")):
            raw_lines = get_promptlogic_learning_script(topic)
            used_analytical = True
        else:
            gem_res = _generate_gemini_longform_script(cid, topic, series_info=series_info, bible=bible)
            if gem_res is not None:
                raw_lines, token_usage = gem_res
            else:
                raw_lines = build_generic_promptlogic_script(topic, cat_tag, series_info=series_info, bible=bible)

    target_words = MIN_LONG_WORDS if used_curated else TARGET_LONG_WORDS
    if used_curated or used_analytical:
        lines = _pad_to_target(raw_lines, _expand_analytical_non_repeating, topic, cid=cid, target=target_words)
    else:
        # Coherent Gemini or offline Story Bible episodes expand via non-repeating narrative beats if below target
        if _wc(raw_lines) < target_words or estimate_script_duration(raw_lines) < MIN_LONG_DURATION_SECONDS:
            chars = list((bible or {}).get("characters") or [])
            if len(chars) >= 5:
                stitle = str((series_info or {}).get("series_title") or (bible or {}).get("series_title") or topic)
                ep_num = int((series_info or {}).get("episode", 1) or 1)
                raw_lines = _expand_coherent_beats(
                    list(raw_lines), cid, topic, stitle, ep_num,
                    chars[0], chars[1], chars[2], chars[3], chars[4],
                    max(target_words, MIN_LONG_WORDS),
                )
            if estimate_script_duration(raw_lines) < MIN_LONG_DURATION_SECONDS:
                raw_lines = _pad_to_target(raw_lines, _expand_analytical_non_repeating, topic, cid=cid, target=_wc(raw_lines) + 120)
        lines = raw_lines

    lines = _enrich_script_lines(lines, cid, bible)

    if cid == "backpage":
        desc_blurb = (
            f"{topic}\n\n"
            f"A connected 5-act mystery chapter from Cedar Creek & Maple Bend—packed with character tension, heart, and an unexpected twist.\n"
            f"Share which character choice surprised you most in the comments!\n\n"
            f"Chapters:\n"
            f"00:00 Act I — The Rule Hook & Stakes\n"
            f"02:45 Act II — Rising Mystery & Clues\n"
            f"05:45 Act III — Hidden Truth Exposed\n"
            f"08:45 Act IV — Countdown Crisis\n"
            f"11:30 Act V — Twist Payoff & Resolution"
        )
    else:
        desc_blurb = (
            f"{topic}\n\n"
            f"A connected 5-act daylight systems story—where smart engineering, friendship, and honest choices collide.\n"
            f"Like & subscribe for the next episode in the series!\n\n"
            f"Chapters:\n"
            f"00:00 Act I — The System Glitch Hook\n"
            f"02:45 Act II — Testing the Loophole\n"
            f"05:45 Act III — Inside the Ledger\n"
            f"08:45 Act IV — Override Countdown\n"
            f"11:30 Act V — Twist Payoff & Next Clue"
        )

    # Preserve cold-open hook first, anchor series smoothly after line 3, and close on causal relay baton.
    if series_info:
        ep_num = int(series_info.get("episode", 1))
        tot_ep = int(series_info.get("total_episodes", 5))
        stitle = series_info.get("series_title", "Web Series")
        cliff = series_info.get("cliffhanger", "")

        series_intro = (
            f"Welcome to {stitle}, Part {ep_num} of {tot_ep}."
            if ep_num == 1
            else f"Welcome back to {stitle}, Part {ep_num} of {tot_ep}."
        )
        already_anchored = any(stitle.lower() in l["text"].lower() for l in lines[:6])
        if lines and not already_anchored:
            insert_idx = min(3, len(lines))
            anchor_cast = list(lines[min(insert_idx, len(lines) - 1)].get("cast") or [])
            anchor_setting = lines[min(insert_idx, len(lines) - 1)].get("setting", "daylight_town" if cid == "backpage" else "lab_studio")
            lines.insert(insert_idx, {
                "text": series_intro,
                "caps": f"{stitle.upper()[:24]} | PART *{ep_num} *OF *{tot_ep}",
                "emotion": "curious",
                "speaker": "narrator",
                "cast": anchor_cast,
                "setting": anchor_setting,
                "shot": "establishing",
                "tension": 0.4,
                "sfx": "chime",
            })

        tail_text = " ".join(l["text"].lower() for l in lines[-3:])
        tail_cast = list(lines[-1].get("cast") or [])
        tail_setting = lines[-1].get("setting", "daylight_town" if cid == "backpage" else "lab_studio")
        if ep_num < tot_ep:
            if f"episode {ep_num + 1}" not in tail_text and "episode two" not in tail_text and "episode three" not in tail_text:
                teaser_text = cliff if cliff else "the next hidden breaking point picks up straight from here."
                lines.append({
                    "text": f"Coming up in Episode {ep_num + 1}: {teaser_text}",
                    "caps": f"EPISODE {ep_num + 1} *NEXT | {stitle.upper()[:22]}",
                    "emotion": "hook",
                    "speaker": "narrator",
                    "cast": tail_cast,
                    "setting": tail_setting,
                    "shot": "hero_pose",
                    "tension": 0.65,
                    "sfx": "whoosh",
                    "break": True,
                })
            lines.append({
                "text": f"Subscribe to {channel_config['name']} and save the {stitle} playlist so Episode {ep_num + 1} plays automatically next.",
                "caps": f"WATCH *EPISODE {ep_num + 1} | SAVE *PLAYLIST",
                "emotion": "warm",
                "speaker": "narrator",
                "cast": tail_cast,
                "setting": tail_setting,
                "shot": "medium",
                "tension": 0.35,
                "sfx": None,
                "break": True,
            })
        else:
            if "concludes" not in tail_text and "completes" not in tail_text and "playlist" not in tail_text:
                lines.append({
                    "text": f"This completes all five chapters of {stitle}.",
                    "caps": f"SERIES *COMPLETE | {stitle.upper()[:24]}",
                    "emotion": "triumph",
                    "speaker": "narrator",
                    "cast": tail_cast,
                    "setting": tail_setting,
                    "shot": "establishing",
                    "tension": 0.30,
                    "sfx": "chime",
                    "break": True,
                })
            lines.append({
                "text": f"You can binge all five episodes in chronological order right now on the official {stitle} playlist.",
                "caps": "WATCH *FULL *SERIES | ON *PLAYLIST",
                "emotion": "warm",
                "speaker": "narrator",
                "cast": tail_cast,
                "setting": tail_setting,
                "shot": "medium",
                "tension": 0.25,
                "sfx": None,
                "break": True,
            })

        desc_blurb = (
            f"{topic}\n"
            f"Part {ep_num} of {tot_ep} in '{stitle}'.\n\n"
            f"{desc_blurb}\n\n"
            f"Watch all five chapters in order on our official series playlist."
        )

    # Enforce transition-only narration on animated story episodes and attach structured DialogueLine metadata
    is_analytical = bool(used_curated or used_analytical)
    if _de is not None:
        if not is_analytical:
            lines = _de.promote_narrator_lines_to_dialogue(lines, bible, target_min_dialogue_ratio=0.70)
        voice_assignments = (bible or {}).get("voice_assignments") or None
        default_setting = "daylight_town" if cid == "backpage" else "lab_studio"
        structured_lines, _scenes = _de.structure_script_dialogue(
            lines,
            bible,
            voice_assignments=voice_assignments,
            default_setting=default_setting,
        )
        lines = [
            {
                **orig,
                **dl.to_script_dict(),
                "sfx": orig.get("sfx") if "sfx" in orig else dl.sfx_cue,
            }
            for orig, dl in zip(lines, structured_lines)
        ]

    # Strip any accidental forbidden anthology/generic words ("compilation", "Story 1") from lines & blurb
    for ln in lines:
        if isinstance(ln, dict):
            for k_txt in ("text", "dialogue_text", "caps"):
                if isinstance(ln.get(k_txt), str) and ln[k_txt]:
                    cleaned_v = re.sub(r"\bcompilation\b", "chronicle", ln[k_txt], flags=re.IGNORECASE)
                    cleaned_v = re.sub(r"\bstory\s+(\d+)\b", r"Chapter \1", cleaned_v, flags=re.IGNORECASE)
                    ln[k_txt] = cleaned_v
    desc_blurb = re.sub(r"\b(?:finale\s+)?compilation\b", "chronicle", desc_blurb, flags=re.IGNORECASE)

    total_words = _wc(lines)
    est_duration_secs = estimate_script_duration(lines)
    est_duration_mins = est_duration_secs / 60.0

    print(f"[{channel_config['name']}] Long-Form Script Verified:")
    print(f"  Total Words: {total_words} words (13 to 15+ minutes runtime target)")
    print(f"  Total Cuts:  {len(lines)} synchronized lines")
    print(f"  Est Runtime: {est_duration_mins:.1f} minutes ({est_duration_secs:.1f} seconds)")

    if est_duration_secs < MIN_LONG_DURATION_SECONDS:
        raise ValueError(
            f"Script duration estimation failure: {est_duration_secs:.1f}s is below the required 780.0s (13 minutes) minimum!"
        )

    return {
        "lines": lines,
        "desc_blurb": desc_blurb,
        "total_words": total_words,
        "est_duration_secs": est_duration_secs,
        "est_duration_mins": est_duration_mins,
        "token_usage": token_usage,
        "is_analytical": is_analytical,
    }
