"""Structured Multi-Character Dialogue Engine & Transition-Only Narration Policy.

Provides typed data structures (DialogueLine, SceneBlock), third-person reporting-tag
sanitization, scene grouping, dialogue-to-narration policy enforcement, and continuity
validation across both YouTube channels and formats (16:9 Long-Form & 9:16 Shorts).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

DIALOGUE_TYPES = ("dialogue", "narration", "transition")

# Emotions supported by Voice, Three.js CastRig, and Audio Mixing
VALID_EMOTIONS = (
    "hook",
    "curious",
    "happy",
    "warm",
    "sad",
    "smug",
    "determined",
    "tense",
    "scared",
    "twist",
    "triumph",
    "neutral",
)

# Common inline attribution clauses emitted by older script builders / LLMs
# e.g., "Wait until the bell rings, Maya warns, tapping her chalk..."
_REPORTING_VERBS = (
    r"warns|whispers|replies|says|mutters|answers|asks|admits|calls|shouts|"
    r"murmurs|laughs|sighs|adds|sighs|interrupts|squeaks|teases|promises|"
    r"exclaims|snaps|notes|breathes|grins|nods"
)


@dataclass
class DialogueLine:
    """Strongly typed dialogue or transition unit ready for multi-voice TTS."""

    line_id: str
    scene_id: str
    line_type: str  # "dialogue" | "narration" | "transition"
    character_id: str
    speaker_name: str
    dialogue_text: str
    voice_provider: str = "edge_tts"
    voice_id: str = "en-US-ChristopherNeural"
    emotion: str = "neutral"
    delivery_style: str = "conversational"
    pronunciation_hints: Dict[str, str] = field(default_factory=dict)
    addressee_ids: List[str] = field(default_factory=list)
    pause_before_s: float = 0.06
    pause_after_s: float = 0.24
    sfx_cue: Optional[str] = None
    setting: str = "daylight_town"
    shot: str = "medium"
    tension: float = 0.35
    cast: List[str] = field(default_factory=list)
    caps: str = ""
    start_s: Optional[float] = None
    end_s: Optional[float] = None
    audio_status: str = "pending"

    def to_script_dict(self) -> Dict[str, Any]:
        """Serialize back into backward-compatible script.json line dict with rich dialogue fields."""
        payload = {
            "line_id": self.line_id,
            "scene_id": self.scene_id,
            "line_type": self.line_type,
            "text": self.dialogue_text,
            "dialogue_text": self.dialogue_text,
            "caps": self.caps,
            "emotion": self.emotion,
            "delivery_style": self.delivery_style,
            "speaker": self.character_id,
            "character_id": self.character_id,
            "speaker_name": self.speaker_name,
            "addressee_ids": list(self.addressee_ids),
            "voice_provider": self.voice_provider,
            "voice_id": self.voice_id,
            "pronunciation_hints": dict(self.pronunciation_hints),
            "pause_before": round(float(self.pause_before_s), 3),
            "gap": round(float(self.pause_after_s), 3),
            "sfx": self.sfx_cue,
            "sfx_cue": self.sfx_cue,
            "setting": self.setting,
            "shot": self.shot,
            "tension": round(float(self.tension), 2),
            "cast": list(self.cast),
            "audio_status": self.audio_status,
        }
        return payload

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SceneBlock:
    """Logical animation scene containing ordered DialogueLines and ambience metadata."""

    scene_id: str
    setting: str
    location: str
    ambience: str
    participants: List[str] = field(default_factory=list)
    lines: List[DialogueLine] = field(default_factory=list)
    transition_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "setting": self.setting,
            "location": self.location,
            "ambience": self.ambience,
            "participants": list(self.participants),
            "transition_summary": self.transition_summary,
            "lines": [ln.to_dict() for ln in self.lines],
        }


_SETTING_TO_LOCATION_AND_AMBIENCE: Dict[str, Tuple[str, str]] = {
    "daylight_town": ("Amber Creek Main Street", "amb_daylight_town"),
    "classroom_warm": ("Oakwood Classroom Nine", "amb_classroom_warm"),
    "bus_interior": ("Morning Town Shuttle", "amb_bus_cabin"),
    "twilight_plaza": ("Amber Plaza Clocktower", "amb_twilight_plaza"),
    "lab_studio": ("Studio Four Workshop", "amb_lab_studio"),
    "home_living": ("Warm Timber Living Room", "amb_home_warm"),
    "park_path": ("Greenbelt Cedar Path", "amb_park_breeze"),
}


def strip_reporting_tags(text: str, speaker_name: str = "") -> str:
    """Remove third-person stage/reporting clauses from character-spoken lines.

    Example:
      'Wait until the bell rings, Maya warns, tapping her chalk notebook.'
      -> 'Wait until the bell rings!'
    Leaves genuine first-person/second-person dialogue clean and natural.
    """
    raw = str(text or "").strip()
    if not raw:
        return ""

    # Strip surrounding quotation marks when the whole line was quoted
    if len(raw) >= 2 and raw[0] in ('"', "“") and raw[-1] in ('"', "”"):
        raw = raw[1:-1].strip()

    first_name = speaker_name.strip().split()[0] if speaker_name and speaker_name.strip() else ""
    name_pat = rf"(?:{re.escape(first_name)}|he|she|they)" if first_name else r"(?:[A-Z][a-z]+|he|she|they)"

    # Handle trailing ", Name warns, doing action..."
    m_mid = re.search(
        rf",\s*{name_pat}\s+(?:{_REPORTING_VERBS})\b.*$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_mid and m_mid.start() >= 10:
        head = raw[:m_mid.start()].strip().rstrip(",")
        if head and head[-1] not in ".!?":
            head += "."
        return head

    # Handle trailing ", Name warns."
    raw = re.sub(
        rf",?\s*\b{name_pat}\s+(?:{_REPORTING_VERBS})(?:\s+[a-z]+){{0,3}}[.!?]?$",
        "",
        raw,
        flags=re.IGNORECASE,
    ).strip()

    # Handle leading "Name warns: ..." -> keep spoken part
    m_lead = re.match(
        rf"^{name_pat}\s+(?:{_REPORTING_VERBS})(?:\s+[a-z]+){{0,3}}\s*:\s*(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_lead:
        raw = m_lead.group(1).strip()

    if len(raw) >= 2 and raw[0] in ('"', "“") and raw[-1] in ('"', "”"):
        raw = raw[1:-1].strip()

    if raw and raw[-1] not in ".!?":
        raw += "."
    return raw


def _infer_delivery_style(emotion: str, text: str) -> str:
    low = text.lower()
    if any(w in low for w in ("whisper", "shh", "quietly", "psst")):
        return "whisper"
    if "..." in text or "sigh" in low:
        return "reflective_sigh"
    mapping = {
        "hook": "energetic_urgent",
        "curious": "inquisitive",
        "happy": "bright_upbeat",
        "warm": "gentle_warm",
        "sad": "soft_sorrowful",
        "smug": "playful_dry",
        "determined": "firm_resoluteness",
        "tense": "tense_measured",
        "scared": "fast_breathless",
        "twist": "dramatic_shock",
        "triumph": "exultant_confident",
        "neutral": "conversational",
    }
    return mapping.get(str(emotion or "neutral").lower(), "conversational")


def _infer_line_type(
    raw_item: Mapping[str, Any],
    speaker: str,
    idx: int,
    total: int,
) -> str:
    explicit = str(raw_item.get("line_type") or "").strip().lower()
    if explicit in DIALOGUE_TYPES:
        return explicit
    if speaker != "narrator":
        return "dialogue"
    if idx == 0 or idx == total - 1:
        return "transition"
    return "narration"


def build_name_lookup(bible: Optional[Mapping[str, Any]]) -> Tuple[Dict[str, str], List[str]]:
    chars = list((bible or {}).get("characters") or [])
    names: Dict[str, str] = {"narrator": "Narrator"}
    cast_ids: List[str] = []
    for c in chars:
        if not isinstance(c, Mapping) or not c.get("id"):
            continue
        cid = str(c["id"]).strip().lower()
        cname = str(c.get("name") or cid.title()).strip()
        names[cid] = cname
        if cid not in cast_ids:
            cast_ids.append(cid)
    return names, cast_ids


def promote_narrator_lines_to_dialogue(
    lines: Sequence[Mapping[str, Any]],
    bible: Optional[Mapping[str, Any]],
    target_min_dialogue_ratio: float = 0.70,
) -> List[Dict[str, Any]]:
    """Convert excessive narrator exposition into direct interactive cast dialogue.

    Preserves opening hook (index 0) and scene transitions where helpful, while letting
    characters voice reactions, discoveries, questions, and exchanges cleanly.
    """
    raw = [dict(x) for x in lines]
    if not raw:
        return raw

    names, cast_ids = build_name_lookup(bible)
    if len(cast_ids) < 2:
        return raw

    dialogue_count = sum(1 for item in raw if str(item.get("speaker") or "narrator").lower() != "narrator")
    if dialogue_count / max(1, len(raw)) >= target_min_dialogue_ratio:
        return raw

    # Turn middle narrator lines into natural speaking turns for characters already on stage
    prev_setting = None
    turn_cursor = 0
    for idx, item in enumerate(raw):
        sp = str(item.get("speaker") or "narrator").strip().lower()
        setting = str(item.get("setting") or "daylight_town")
        is_scene_change = prev_setting is not None and setting != prev_setting
        prev_setting = setting

        if idx == 0 or idx == len(raw) - 1 or is_scene_change:
            continue
        if sp != "narrator":
            continue

        text = str(item.get("text") or "").strip()
        low = text.lower()
        # Keep brief stage-setting transitions as narrator when text explicitly transitions acts/scenes
        if any(p in low for p in ("act ", "chapter ", "meanwhile", "moments later", "across town", "in this town", "in this world")):
            item["line_type"] = "transition"
            continue

        cast_here = [str(c).lower() for c in (item.get("cast") or []) if str(c).lower() in names and str(c).lower() != "narrator"]
        pool = cast_here if cast_here else cast_ids
        chosen = pool[turn_cursor % len(pool)]
        turn_cursor += 1
        item["speaker"] = chosen
        item["character_id"] = chosen
        item["line_type"] = "dialogue"

        dialogue_count += 1
        if dialogue_count / max(1, len(raw)) >= target_min_dialogue_ratio:
            break

    return raw


def structure_script_dialogue(
    lines: Sequence[Mapping[str, Any]],
    bible: Optional[Mapping[str, Any]],
    voice_assignments: Optional[Mapping[str, Mapping[str, Any]]] = None,
    default_setting: str = "daylight_town",
) -> Tuple[List[DialogueLine], List[SceneBlock]]:
    """Build DialogueLine and SceneBlock structures from raw script lines + voice assignments."""
    names, cast_ids = build_name_lookup(bible)
    voices = voice_assignments or {}
    total = len(lines)

    out_lines: List[DialogueLine] = []
    scenes: List[SceneBlock] = []
    scene_idx = 0
    current_setting = None
    current_scene: Optional[SceneBlock] = None

    for idx, raw in enumerate(lines):
        setting = str(raw.get("setting") or default_setting)
        sp_raw = str(raw.get("speaker") or raw.get("character_id") or "narrator").strip().lower()
        if sp_raw not in names:
            sp_raw = "narrator"

        if current_scene is None or setting != current_setting:
            scene_idx += 1
            loc, amb = _SETTING_TO_LOCATION_AND_AMBIENCE.get(
                setting, ("Amber Town Street", "amb_daylight_town")
            )
            current_setting = setting
            current_scene = SceneBlock(
                scene_id=f"scene_{scene_idx:03d}",
                setting=setting,
                location=loc,
                ambience=amb,
                participants=[],
                lines=[],
            )
            scenes.append(current_scene)

        sp_name = names.get(sp_raw, sp_raw.title())
        ltype = _infer_line_type(raw, sp_raw, idx, total)
        raw_text = str(raw.get("dialogue_text") or raw.get("text") or "").strip()
        spoken = strip_reporting_tags(raw_text, sp_name) if ltype == "dialogue" else raw_text

        cast_list = [str(c).strip().lower() for c in (raw.get("cast") or []) if str(c).strip()]
        if sp_raw != "narrator" and sp_raw not in cast_list:
            cast_list.insert(0, sp_raw)
        if not cast_list and cast_ids:
            cast_list = [cast_ids[0]]

        for c in cast_list:
            if c != "narrator" and c not in current_scene.participants:
                current_scene.participants.append(c)

        addressees = [c for c in cast_list if c != sp_raw and c != "narrator"]
        if not addressees and len(cast_ids) >= 2:
            addressees = [c for c in cast_ids if c != sp_raw][:1]

        vinfo = voices.get(sp_raw) or voices.get("narrator") or {}
        v_provider = str(raw.get("voice_provider") or vinfo.get("provider") or "edge_tts")
        v_id = str(raw.get("voice_id") or vinfo.get("provider_voice_id") or vinfo.get("voice_id") or "en-US-ChristopherNeural")

        emotion = str(raw.get("emotion") or "neutral").strip().lower()
        delivery = str(raw.get("delivery_style") or _infer_delivery_style(emotion, spoken))

        # Turn-taking timing: snappy cinematic back-and-forth with brief breaths on scene switches
        prev_sp = out_lines[-1].character_id if out_lines else None
        is_scene_start = len(current_scene.lines) == 0 and idx > 0
        default_pre = 0.12 if is_scene_start else (0.06 if (prev_sp and prev_sp != sp_raw) else 0.0)
        pause_before = float(raw.get("pause_before", default_pre) or default_pre)
        default_gap = 0.16 if is_scene_start else (0.08 if ltype == "dialogue" else 0.12)
        pause_after = float(raw.get("gap", default_gap) or default_gap)

        dl = DialogueLine(
            line_id=str(raw.get("line_id") or f"ln_{idx:04d}"),
            scene_id=current_scene.scene_id,
            line_type=ltype,
            character_id=sp_raw,
            speaker_name=sp_name,
            dialogue_text=spoken,
            voice_provider=v_provider,
            voice_id=v_id,
            emotion=emotion,
            delivery_style=delivery,
            pronunciation_hints=dict(vinfo.get("pronunciation_hints") or raw.get("pronunciation_hints") or {}),
            addressee_ids=addressees,
            pause_before_s=max(0.0, min(0.6, pause_before)),
            pause_after_s=max(0.08, min(0.9, pause_after)),
            sfx_cue=raw.get("sfx_cue") or raw.get("sfx"),
            setting=setting,
            shot=str(raw.get("shot") or "medium"),
            tension=float(raw.get("tension", 0.35) or 0.35),
            cast=cast_list,
            caps=str(raw.get("caps") or "").strip(),
            start_s=raw.get("start"),
            end_s=raw.get("end"),
            audio_status=str(raw.get("audio_status") or "pending"),
        )
        out_lines.append(dl)
        current_scene.lines.append(dl)

    return out_lines, scenes


def analyze_dialogue_distribution(
    lines: Sequence[DialogueLine | Mapping[str, Any]],
    min_dialogue_ratio: float = 0.60,
    min_distinct_speakers: int = 2,
) -> Dict[str, Any]:
    """Audit speaker variety, dialogue-vs-narration ratio, and voice separation."""
    total = len(lines)
    if total == 0:
        return {
            "total_lines": 0,
            "dialogue_lines": 0,
            "narration_lines": 0,
            "transition_lines": 0,
            "dialogue_ratio": 0.0,
            "distinct_speakers": [],
            "distinct_voices": [],
            "passes_dialogue_policy": False,
            "issues": ["Script has zero lines."],
        }

    dialogue_n = 0
    narration_n = 0
    transition_n = 0
    speakers: List[str] = []
    voices: List[str] = []

    for item in lines:
        if isinstance(item, DialogueLine):
            sp = item.character_id
            ltype = item.line_type
            vid = item.voice_id
        else:
            sp = str(item.get("character_id") or item.get("speaker") or "narrator").lower()
            ltype = str(item.get("line_type") or ("dialogue" if sp != "narrator" else "narration")).lower()
            vid = str(item.get("voice_id") or "")
        if sp != "narrator" and ltype == "dialogue":
            dialogue_n += 1
        elif ltype == "transition":
            transition_n += 1
        else:
            narration_n += 1
        if sp != "narrator" and sp not in speakers:
            speakers.append(sp)
        if vid and sp != "narrator" and vid not in voices:
            voices.append(vid)

    ratio = round(dialogue_n / float(total), 3)
    issues: List[str] = []
    if ratio < min_dialogue_ratio:
        issues.append(
            f"Dialogue ratio {ratio:.2f} below policy minimum {min_dialogue_ratio:.2f}; narration is too heavy."
        )
    if len(speakers) < min_distinct_speakers:
        issues.append(
            f"Only {len(speakers)} speaking character(s) ({speakers}); require >= {min_distinct_speakers}."
        )
    if voices and len(voices) < min(len(speakers), min_distinct_speakers):
        issues.append(
            f"Character voice collision: {len(speakers)} speakers share only {len(voices)} unique voice IDs ({voices})."
        )

    return {
        "total_lines": total,
        "dialogue_lines": dialogue_n,
        "narration_lines": narration_n,
        "transition_lines": transition_n,
        "dialogue_ratio": ratio,
        "distinct_speakers": speakers,
        "distinct_voices": voices,
        "passes_dialogue_policy": len(issues) == 0,
        "issues": issues,
    }


def validate_dialogue_and_continuity(
    structured_lines: Sequence[DialogueLine | Mapping[str, Any]],
    bible: Optional[Mapping[str, Any]] = None,
    min_dialogue_ratio: float = 0.60,
    min_distinct_speakers: int = 2,
) -> Dict[str, Any]:
    """Validate structured dialogue integrity against the Story Bible cast."""
    audit = analyze_dialogue_distribution(
        structured_lines,
        min_dialogue_ratio=min_dialogue_ratio,
        min_distinct_speakers=min_distinct_speakers,
    )
    names, _ = build_name_lookup(bible)
    unknown_speakers = set()
    voice_by_char: Dict[str, str] = {}
    inconsistent_voices: List[str] = []

    for item in structured_lines:
        if isinstance(item, DialogueLine):
            sp = item.character_id
            vid = item.voice_id
        else:
            sp = str(item.get("character_id") or item.get("speaker") or "narrator").lower()
            vid = str(item.get("voice_id") or "")
        if bible and sp not in names:
            unknown_speakers.add(sp)
        if vid and sp != "narrator":
            if sp in voice_by_char and voice_by_char[sp] != vid:
                inconsistent_voices.append(f"{sp}: {voice_by_char[sp]} != {vid}")
            voice_by_char[sp] = vid

    issues = list(audit["issues"])
    if unknown_speakers:
        issues.append(f"Speakers missing from Story Bible: {sorted(unknown_speakers)}")
    if inconsistent_voices:
        issues.append(f"Inconsistent mid-episode character voices: {inconsistent_voices}")

    audit["issues"] = issues
    audit["voice_by_character"] = voice_by_char
    audit["ok"] = len(issues) == 0
    return audit
