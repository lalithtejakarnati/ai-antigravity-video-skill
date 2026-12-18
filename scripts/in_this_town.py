"""``In This Town`` viral story rules for both channels and both formats.

Pure, offline, deterministic helpers (no I/O, no network, no LLM calls):
prompt builders that instruct an LLM, plus a validator for the scripts it
returns.  Nothing here pauses for human approval -- callers wire the prompt
into their existing LLM step and use :func:`validate_script` findings to
regenerate-or-proceed automatically.

Parent integration (exact calls, after this module lands)::

    # Shorts (scripts/run_pipeline.py prompt step):
    from scripts.in_this_town import build_short_prompt, validate_script

    prompt = build_short_prompt(topic, channel_id, clean_topic_name=clean_name)
    # ... existing LLM call returns lines: [{"text": ..., "caps": ...}, ...]
    findings = validate_script(lines, is_long=False)
    errors = [f for f in findings if f[0] == "error"]  # regenerate if any

    # Long-form (scripts/longform.py prompt step):
    from scripts.in_this_town import build_long_prompt

    prompt = build_long_prompt(topic, channel_id, series_info=series_info)
    findings = validate_script(lines, is_long=True)

Rule tensions, documented rather than hidden: ``HOOK_MAX_SECONDS`` is 1.5 s
while duration is estimated at ``WORDS_PER_SECOND`` (2.5 words/s), so a
compliant hook line is at most ~3 spoken words (the bare ``"In this town..."``
phrase).  The builders instruct the LLM accordingly, and the validator
reports an over-long hook as a warning (the prefix is the hard requirement).
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Union

# --- Viral-format constants (single source of truth for prompts + validator)
HOOK_MAX_SECONDS = 1.5
CUT_MIN_SECONDS = 1.5
CUT_MAX_SECONDS = 2.5
MAX_RECURRING_PLACES = 3

# Duration estimates: spoken words per second used for every estimate here.
WORDS_PER_SECOND = 2.5

SHORT_MIN_SECONDS = 45
SHORT_MAX_SECONDS = 60
LONG_MIN_SECONDS = 13 * 60
LONG_MAX_SECONDS = 18 * 60

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

# A finding is a (severity, message) pair; severity is "error" or "warning".
Finding = tuple[str, str]

_HOOK_RE = re.compile(
    r"^\s*in\s+this\s+(town|school|world|city|village|office|company)\b",
    re.IGNORECASE,
)

# Heuristic twist signals in a closing line: reveal / reversal phrasing.
_TWIST_RE = re.compile(
    r"(\bexcept\s+(me|him|her|them|us|one)\b"
    r"|\bsuddenly\b"
    r"|\bactually\b"
    r"|\bhowever\b"
    r"|\bturned\s+out\b"
    r"|\ball\s+along\b"
    r"|\bwas\s+never\b|\bwere\s+never\b"
    r"|\bthe\s+truth\b"
    r"|\brealized\b"
    r"|\binstead\b"
    r"|\bit\s+was\s+me\b"
    r"|\bi\s+was\s+the\b"
    r"|\bthe\s+last\s+rule\b"
    r"|\bthe\s+final\s+rule\b"
    r"|\bmy\s+own\s+name\b|\bhis\s+own\s+name\b|\bher\s+own\s+name\b"
    r"|\bin\s+the\s+mirror\b)",
    re.IGNORECASE,
)

# Known place nouns for the distinct-places heuristic (multi-word first so
# "town square" counts once, not as "town" + "square").
_PLACE_ALIASES = (
    "town hall", "city hall", "bus stop", "train station", "high school",
    "coffee shop", "gas station", "police station", "fire station",
    "town square", "market square", "school", "library", "hospital",
    "clinic", "church", "chapel", "bakery", "diner", "cafe", "café",
    "restaurant", "office", "warehouse", "factory", "market", "shop",
    "store", "mall", "park", "garden", "forest", "beach", "street",
    "alley", "square", "station", "hotel", "motel", "house", "home",
    "kitchen", "bedroom", "hallway", "rooftop", "roof", "basement",
    "attic", "classroom", "gym", "studio", "theater", "cinema", "museum",
    "zoo", "farm", "barn", "bridge", "tunnel", "cave", "island",
    "village", "town", "city",
)
_PLACE_RE = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in _PLACE_ALIASES) + r")\b",
    re.IGNORECASE,
)

_CHANNEL_FRAMING = {
    "backpage": (
        "Channel framing (backpage): dark mystery. The town's rule is eerie or "
        "unsettling, the stakes feel dangerous, and an ordinary detail turns "
        "sinister. Keep it mysterious, not gore for its own sake."
    ),
    "promptlogic": (
        "Channel framing (promptlogic): same 'In this town' structure reframed "
        "to a tech/career topic. The 'town' is the tech industry / a company / "
        "the job market; its rules are workplace and career rules (hiring, "
        "meetings, layoffs, promotions, shipping code). The hero navigates "
        "that world, rules escalate with their career stakes, and the twist "
        "lands on the tech/career lesson of the topic."
    ),
}
_DEFAULT_FRAMING = (
    "Channel framing: keep the 'In this town' rule-world structure and apply "
    "it to the topic in this channel's voice."
)


def _channel_framing(channel_id: str) -> str:
    """Return the framing block for a channel (safe fallback if unknown)."""
    return _CHANNEL_FRAMING.get(
        str(channel_id or "").strip().lower(), _DEFAULT_FRAMING
    )


def _format_series_info(series_info: Union[str, Mapping[str, Any], None]) -> str:
    """Render optional long-form series context as prompt lines (pure)."""
    if series_info is None:
        return ""
    if isinstance(series_info, str):
        text = series_info.strip()
        return f"\nSeries context:\n{text}\n" if text else ""
    if isinstance(series_info, Mapping):
        parts = [
            f"- {key}: {value}"
            for key, value in sorted(series_info.items(), key=lambda kv: str(kv[0]))
            if value not in (None, "")
        ]
        return "\nSeries context:\n" + "\n".join(parts) + "\n" if parts else ""
    return f"\nSeries context:\n{series_info}\n"


def estimate_line_seconds(text: str) -> float:
    """Estimate spoken duration of one line: word count / WORDS_PER_SECOND.

    ``WORDS_PER_SECOND`` is 2.5 (assumed spoken pace for this pipeline's
    estimates; documented here so every duration in this module agrees).
    Empty/blank text estimates to 0.0 seconds.
    """
    if not text:
        return 0.0
    word_count = len(str(text).split())
    return word_count / WORDS_PER_SECOND


def _line_field(line: Any, field: str) -> str:
    """Read ``text``/``caps`` from a pipeline line dict (tolerates plain str)."""
    if isinstance(line, Mapping):
        value = line.get(field, "")
        return str(value) if value is not None else ""
    if field == "text" and isinstance(line, str):
        return line
    return ""


def _distinct_places(lines: Sequence[Any]) -> set[str]:
    """Distinct known-place nouns mentioned across all line texts and caps."""
    places: set[str] = set()
    for line in lines:
        blob = f"{_line_field(line, 'text')} {_line_field(line, 'caps')}"
        for match in _PLACE_RE.findall(blob):
            places.add(match.lower().replace("café", "cafe"))
    return places


def _shared_rules_block() -> str:
    """The 'In This Town' rules shared by the short and long prompts."""
    return (
        "IN THIS TOWN RULES (apply all of them):\n"
        f"- LINE 1 IS THE HOOK: start with \"In this town, ...\" stating one "
        f"impossible rule as if it were normal, in at most ~3 spoken words so "
        f"it lands within {HOOK_MAX_SECONDS}s (example first line: "
        f"\"In this town...\").\n"
        "- ESCALATING RULES: state the town's rule(s) through concrete scenes "
        "with named people and exact numbers. Each new rule or consequence is "
        "stranger / costlier than the last; plant 2-3 details early that "
        "return later.\n"
        f"- FEW RECURRING PLACES: use at most {MAX_RECURRING_PLACES} distinct "
        "recurring places, named consistently word-for-word every time, and "
        "revisit them instead of inventing a new place per line.\n"
        f"- ONE LINE = ONE CUT: every line is exactly one sentence / one cut "
        f"of {CUT_MIN_SECONDS}-{CUT_MAX_SECONDS}s (about "
        f"{round(CUT_MIN_SECONDS * WORDS_PER_SECOND)}-"
        f"{round(CUT_MAX_SECONDS * WORDS_PER_SECOND)} spoken words at "
        f"{WORDS_PER_SECOND} words/s). One visible change per line.\n"
        "- READABLE FACES IN CAPS: every line's caps must show a big, readable "
        "face/expression (who is on screen, where, feeling) readable with the "
        "sound off; the rule should be visible on the hero in the first "
        "seconds.\n"
        "- ONLY VISIBLE ACTIONS: describe actions a blocky character can "
        "actually perform on screen (walks, runs, points, looks shocked or "
        "scared, cheers, thinks, sits). Never narrate invisible or impossible "
        "motion (flipping, flying, transforming, teleporting) — the "
        "animation must match the words in every cut.\n"
        "- MULTI-CHARACTER DIRECT DIALOGUE (>=70%): characters speak directly "
        "to each other in natural, conversational dialogue using explicit "
        "\"speaker\" character IDs (never a narrator reading the whole story). "
        "Reserve \"narrator\" strictly for the opening \"In this town...\" hook "
        "and brief scene transitions.\n"
        "- NO INLINE REPORTING TAGS: write only spoken dialogue inside \"text\" "
        "(never third-person tags like \"Maya warns\" or \"Owen whispers\").\n"
        "- CONTEXTUAL ACTION CUES: weave concrete physical actions into lines "
        "and optional \"action_cue\" / \"sfx\" cues (footsteps, doors, "
        "notebooks, clocks, bells, chalk, keyboards, coins) to trigger "
        "authentic foley sound design.\n"
        "- SUDDEN TWIST ENDING: the final line flips the opening rule or "
        "reveals what the planted details meant (\"... except me\" style). "
        "End on a line that invites a comment or a part 2."
    )


def _output_format_block() -> str:
    return (
        "OUTPUT FORMAT: output ONLY a JSON list, one object per line/cut, "
        "each with {\"text\": <spoken sentence with NO reporting tags>, "
        "\"speaker\": <explicit character id or \"narrator\" for hook/transitions only>, "
        "\"caps\": <visual: big readable face/expression, the recurring place, "
        "the one visible change>, "
        "\"emotion\": <hook|curious|happy|tense|scared|sad|determined|smug|twist|triumph|warm|neutral>, "
        "\"setting\": <recurring place id>, \"shot\": <camera framing>, "
        "\"action_cue\": <optional SFX cue like footsteps/door/notebook/clock/bell/chalk/keyboard/coins>}. "
        "No commentary before or after the JSON."
    )


def build_short_prompt(
    topic: str,
    channel_id: str,
    clean_topic_name: str | None = None,
    series_bible: Mapping[str, Any] | None = None,
) -> str:
    """Prompt an LLM for a 45-60s 'In This Town' Shorts/long-safe script.

    ``clean_topic_name`` (when given) is the human-readable subject to use
    instead of the raw ``topic`` string. Pure string building; no I/O.
    """
    subject = (clean_topic_name or topic or "").strip()
    word_min = round(SHORT_MIN_SECONDS * WORDS_PER_SECOND)
    word_max = round(SHORT_MAX_SECONDS * WORDS_PER_SECOND)
    bible_note = ""
    if isinstance(series_bible, Mapping):
        chars = [
            f"{c.get('name')} ({c.get('id')})"
            for c in (series_bible.get("characters") or [])
            if isinstance(c, Mapping) and c.get("name")
        ]
        if chars:
            bible_note = (
                f"Story Bible Universe ('{series_bible.get('series_title', '')}'): "
                f"keep standalone clarity for new viewers while featuring consistent characters: {', '.join(chars[:4])}. "
                "Preserve clean visual palette (no neon/cyberpunk glow)."
            )
    lines = [
        "Write a viral 'In This Town' multi-character interactive story script for a "
        f"{SHORT_MIN_SECONDS}-{SHORT_MAX_SECONDS}s short video "
        f"(about {word_min}-{word_max} spoken words at "
        f"{WORDS_PER_SECOND} words/s; >=70% direct character dialogue using "
        "explicit \"speaker\" character IDs, no narrator reading the whole story) "
        f"about: {subject}.",
        _channel_framing(channel_id),
        bible_note,
        _shared_rules_block(),
        _output_format_block(),
    ]
    return "\n\n".join(part for part in lines if part)


def build_long_prompt(
    topic: str,
    channel_id: str,
    series_info: Union[str, Mapping[str, Any], None] = None,
    series_bible: Mapping[str, Any] | None = None,
) -> str:
    """Prompt an LLM for a 13-18min 'In This Town' long-form script.

    Scales the same rules onto the existing longform 5-act structure without
    weakening its length guarantee: Act 1 hook/rule, Acts 2-4 escalating
    rules and town life, Act 5 payoff and twist. Pure string building.
    """
    subject = str(topic or "").strip()
    word_min = round(LONG_MIN_SECONDS * WORDS_PER_SECOND)
    word_max = round(LONG_MAX_SECONDS * WORDS_PER_SECOND)
    bible_note = ""
    if isinstance(series_bible, Mapping):
        chars = [
            f"{c.get('name')} ({c.get('id')}, role={c.get('role', '')})"
            for c in (series_bible.get("characters") or [])
            if isinstance(c, Mapping) and c.get("name")
        ]
        if chars:
            bible_note = (
                f"Story Bible Continuity ('{series_bible.get('series_title', '')}'): "
                f"consistent characters={', '.join(chars)}; "
                "never use generic 'Story 1'/'Story 2'/'Compilation' labels; preserve rich emotional arcs and clean palette (no neon/cyberpunk)."
            )
    lines = [
        "Write a viral 'In This Town' multi-character interactive long-form story script in 5 acts "
        f"for a {LONG_MIN_SECONDS // 60}-{LONG_MAX_SECONDS // 60} minute video "
        f"(about {word_min}-{word_max} spoken words at "
        f"{WORDS_PER_SECOND} words/s; never shorten below "
        f"{LONG_MIN_SECONDS // 60} minutes; >=70% direct character dialogue using "
        "explicit \"speaker\" character IDs, narrator strictly for hook/transitions) "
        f"about: {subject}.",
        _channel_framing(channel_id),
        bible_note,
        _shared_rules_block(),
        (
            "5-ACT STRUCTURE (escalate the rules across the acts):\n"
            "- Act 1: the 'In this town...' hook, how the rule works with a "
            "concrete numbered example, and the hero (often the exception).\n"
            "- Act 2: town life under the rule - a legend, a habit, the "
            "recurring places and their people.\n"
            "- Act 3: the stakes grow - a small case and a huge case of the "
            "rule; a person/character the viewer meets again; planted "
            "details return.\n"
            "- Act 4: the problem peaks - tries that fail, the last chance, "
            "the highest-stakes rule yet.\n"
            "- Act 5: the big moment and the sudden twist ending that flips "
            "Act 1; end inviting a comment or a next episode."
        ),
        _output_format_block(),
        _format_series_info(series_info).strip(),
    ]
    return "\n\n".join(part for part in lines if part)


def validate_script(
    lines: Sequence[Any],
    is_long: bool = False,
) -> list[Finding]:
    """Validate 'In This Town' script lines; return (severity, message) findings.

    ``lines`` are pipeline dicts ``{"text": ..., "caps": ...}`` (plain
    strings are also tolerated). Checks: first-line 'In this town...' hook
    and its estimated seconds (words / 2.5 wps vs HOOK_MAX_SECONDS), per-line
    cut duration near CUT_MIN..CUT_MAX seconds (line 1 judged by the hook
    rule instead), a final-line twist heuristic, a distinct-places heuristic
    (<= MAX_RECURRING_PLACES known place nouns), and total estimated length
    (45-60s short, 13-18min long). Empty input is a single error finding.
    Pure and deterministic; the input is never mutated.
    """
    findings: list[Finding] = []
    script = list(lines) if lines else []
    if not script:
        return [(SEVERITY_ERROR, "script is empty: no lines to validate")]

    # Hook: prefix (hard error) and estimated seconds (warning over the max).
    first_text = _line_field(script[0], "text").strip()
    if not _HOOK_RE.match(first_text):
        findings.append((
            SEVERITY_ERROR,
            "first line must start with the 'In this town...' hook",
        ))
    hook_seconds = estimate_line_seconds(first_text)
    if hook_seconds > HOOK_MAX_SECONDS:
        findings.append((
            SEVERITY_WARNING,
            f"hook line estimates to {hook_seconds:.1f}s, over the "
            f"{HOOK_MAX_SECONDS}s hook limit at {WORDS_PER_SECOND} words/s",
        ))

    # Per-line cut durations (line 1 is covered by the hook check above).
    for index, line in enumerate(script[1:], start=2):
        seconds = estimate_line_seconds(_line_field(line, "text"))
        if not CUT_MIN_SECONDS <= seconds <= CUT_MAX_SECONDS:
            findings.append((
                SEVERITY_WARNING,
                f"line {index} estimates to {seconds:.1f}s, outside the "
                f"{CUT_MIN_SECONDS}-{CUT_MAX_SECONDS}s cut range",
            ))

    # Twist ending heuristic on the final line.
    last_text = _line_field(script[-1], "text")
    if not _TWIST_RE.search(last_text):
        findings.append((
            SEVERITY_WARNING,
            "final line has no twist signal (reveal/reversal phrasing such as "
            "'except me', 'suddenly', 'turned out', 'all along')",
        ))

    # Distinct recurring places heuristic across text + caps.
    places = _distinct_places(script)
    if len(places) > MAX_RECURRING_PLACES:
        findings.append((
            SEVERITY_WARNING,
            f"script mentions {len(places)} distinct places "
            f"({', '.join(sorted(places))}), over the "
            f"{MAX_RECURRING_PLACES} recurring-place limit",
        ))

    # Total estimated length (format-specific guarantee).
    total_seconds = sum(
        estimate_line_seconds(_line_field(line, "text")) for line in script
    )
    low, high = (
        (LONG_MIN_SECONDS, LONG_MAX_SECONDS)
        if is_long
        else (SHORT_MIN_SECONDS, SHORT_MAX_SECONDS)
    )
    if not low <= total_seconds <= high:
        findings.append((
            SEVERITY_WARNING,
            f"estimated total length {total_seconds:.0f}s is outside the "
            f"{low}-{high}s target for {'long-form' if is_long else 'short'}",
        ))

    return findings


_VALID_EMOTIONS = frozenset({
    "hook", "curious", "happy", "tense", "scared", "sad",
    "determined", "smug", "twist", "triumph", "warm", "neutral",
})
_VALID_SETTINGS = frozenset({
    "daylight_town", "classroom_warm", "bus_interior", "twilight_plaza",
    "lab_studio", "home_living", "park_path",
})
_VALID_SHOTS = frozenset({
    "establishing", "medium", "closeup", "two_shot", "over_shoulder", "hero_pose",
})
_VALID_SFX = frozenset({
    "whoosh", "pop", "tick", "chime", "alarm", "subdrop", "sparkle", "bam", "huss",
})
_TENSION_EMOTIONS = frozenset({"tense", "scared", "sad", "determined", "twist"})
_WARM_RELEASE_EMOTIONS = frozenset({"happy", "triumph", "warm", "twist", "curious"})

_GENERIC_ANTHOLOGY_RE = (
    re.compile(r"\bstory\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.IGNORECASE),
    re.compile(r"\b(?:bonus|next)\s+story\s*:", re.IGNORECASE),
    re.compile(r"\bcompilation\b", re.IGNORECASE),
    re.compile(r"\(\s*\d+\s+(?:surreal\s+|town\s+|world\s+|unreal\s+)?stories[^)]*\)", re.IGNORECASE),
)


def validate_story_continuity_and_emotion(
    lines: Sequence[Any],
    series_bible: Mapping[str, Any] | None = None,
    is_long: bool = False,
) -> list[Finding]:
    """Validate emotional variety, character consistency, non-repetition, and zero generic labels.

    Pure and deterministic; returns ``(severity, message)`` findings compatible with
    :func:`validate_script`.
    """
    findings: list[Finding] = []
    script = list(lines) if lines else []
    if not script:
        return [(SEVERITY_ERROR, "script is empty: no lines to validate")]

    texts: list[str] = []
    emotions_seen: list[str] = []
    tensions: list[float] = []

    for idx, line in enumerate(script, start=1):
        text = _line_field(line, "text").strip()
        caps = _line_field(line, "caps").strip()
        if not text:
            findings.append((SEVERITY_ERROR, f"line {idx} has empty text"))
            continue
        texts.append(text)

        blob = f"{text} {caps}"
        for pat in _GENERIC_ANTHOLOGY_RE:
            m = pat.search(blob)
            if m:
                findings.append((
                    SEVERITY_ERROR,
                    f"line {idx} contains generic anthology label '{m.group(0)}'",
                ))
                break

        if isinstance(line, Mapping):
            if "emotion" in line and line["emotion"] is not None:
                em = str(line["emotion"]).strip().lower()
                if em not in _VALID_EMOTIONS:
                    findings.append((SEVERITY_ERROR, f"line {idx} has invalid emotion '{line['emotion']}'"))
                else:
                    emotions_seen.append(em)

            if "setting" in line and line["setting"] is not None:
                st = str(line["setting"]).strip()
                if st not in _VALID_SETTINGS:
                    findings.append((SEVERITY_ERROR, f"line {idx} has invalid setting '{line['setting']}'"))

            if "shot" in line and line["shot"] is not None:
                sh = str(line["shot"]).strip()
                if sh not in _VALID_SHOTS:
                    findings.append((SEVERITY_ERROR, f"line {idx} has invalid shot '{line['shot']}'"))

            if "sfx" in line and line["sfx"] is not None:
                sfx = str(line["sfx"]).strip()
                if sfx and sfx not in _VALID_SFX:
                    findings.append((SEVERITY_ERROR, f"line {idx} has invalid sfx '{line['sfx']}'"))

            if "tension" in line and line["tension"] is not None:
                try:
                    t_val = float(line["tension"])
                    if not (0.0 <= t_val <= 1.0):
                        findings.append((SEVERITY_ERROR, f"line {idx} tension {t_val} outside 0.0..1.0"))
                    else:
                        tensions.append(t_val)
                except (TypeError, ValueError):
                    findings.append((SEVERITY_ERROR, f"line {idx} has non-numeric tension '{line['tension']}'"))

            if "speaker" in line and line["speaker"] is not None:
                if not str(line["speaker"]).strip():
                    findings.append((SEVERITY_ERROR, f"line {idx} has empty speaker"))

            if "cast" in line and line["cast"] is not None:
                if not isinstance(line["cast"], list):
                    findings.append((SEVERITY_ERROR, f"line {idx} 'cast' must be a list of character ids"))

    # Non-repetition checks: no repeated multi-line blocks and no excessive duplicate lines
    normed = [re.sub(r"\s+", " ", t.lower()) for t in texts]
    if len(normed) >= 6:
        seen_blocks: set[tuple[str, ...]] = set()
        repeat_blocks = 0
        window = 3
        for i in range(len(normed) - window + 1):
            blk = tuple(normed[i : i + window])
            if blk in seen_blocks:
                repeat_blocks += 1
            else:
                seen_blocks.add(blk)
        if repeat_blocks > 0:
            findings.append((
                SEVERITY_ERROR,
                f"script contains {repeat_blocks} verbatim repeated 3-line block(s)",
            ))

        unique_ratio = len(set(normed)) / len(normed)
        min_ratio = 0.88 if is_long else 0.82
        if unique_ratio < min_ratio:
            findings.append((
                SEVERITY_ERROR,
                f"excessive line repetition: only {unique_ratio:.0%} unique lines",
            ))

    # Emotional variety & tension movement
    if emotions_seen:
        distinct = set(emotions_seen)
        non_neutral = distinct - {"neutral"}
        min_distinct = 3 if len(script) >= 6 else 2
        if len(non_neutral) < min_distinct:
            findings.append((
                SEVERITY_ERROR,
                f"flat emotional variety: only {len(non_neutral)} non-neutral emotion(s) ({sorted(non_neutral)})",
            ))
        if len(script) >= 4 and not (distinct & _TENSION_EMOTIONS):
            findings.append((
                SEVERITY_ERROR,
                "script lacks tension/conflict emotion movement",
            ))
        if len(script) >= 4 and not (distinct & _WARM_RELEASE_EMOTIONS):
            findings.append((
                SEVERITY_ERROR,
                "script lacks warmth/curiosity/resolution emotion movement",
            ))
    elif len(texts) >= 5:
        joined = " ".join(normed)
        has_tension = any(
            w in joined
            for w in ("alarm", "afraid", "scared", "panic", "whisper", "risk", "freeze", "crisis", "trapped", "countdown", "tense", "locked")
        )
        has_release = any(
            w in joined
            for w in ("laugh", "smile", "warm", "forgave", "forgive", "trust", "helped", "saved", "relief", "thank", "friend", "truth", "sunrise")
        )
        if not has_tension or not has_release:
            findings.append((
                SEVERITY_ERROR,
                "script lacks emotional variety across tension and resolution beats",
            ))

    if len(tensions) >= 4 and (max(tensions) - min(tensions)) < 0.2:
        findings.append((
            SEVERITY_ERROR,
            f"flat tension curve ({min(tensions):.2f}..{max(tensions):.2f}); must escalate and release",
        ))

    # Story Bible character consistency & closed-event continuity
    if series_bible is not None:
        try:
            from scripts import story_bible as _sb
        except ImportError:  # pragma: no cover
            try:
                import story_bible as _sb
            except ImportError:
                _sb = None
        if _sb is not None:
            completed_eps = [
                int(e.get("episode", 0))
                for e in (series_bible.get("episode_summaries") or [])
                if e.get("status") == "completed"
            ]
            ep_num = max(completed_eps) + 1 if completed_eps else 1
            char_errs, char_warns = _sb._check_character_traits(series_bible, script, ep_num)
            for msg in char_errs:
                findings.append((SEVERITY_ERROR, msg))
            for msg in char_warns:
                findings.append((SEVERITY_WARNING, msg))
            for msg in _sb._check_closed_event_contradictions(series_bible, texts, ep_num):
                findings.append((SEVERITY_ERROR, msg))

    return findings
