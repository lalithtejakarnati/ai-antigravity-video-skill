"""Tests for scripts/in_this_town.py (pure, offline, deterministic)."""
import pytest

from scripts.in_this_town import (
    CUT_MAX_SECONDS,
    CUT_MIN_SECONDS,
    HOOK_MAX_SECONDS,
    MAX_RECURRING_PLACES,
    WORDS_PER_SECOND,
    build_long_prompt,
    build_short_prompt,
    estimate_line_seconds,
    validate_script,
)


def _line(text, caps="close-up of the hero's shocked face in the diner"):
    return {"text": text, "caps": caps}


def _clean_short_lines():
    """25 lines: hook + 23 body lines (5-6 words) + twist final line.

    Total = 3 + 23*6 + 6 = 147 words -> 58.8s at 2.5 wps (within 45-60s).
    Only two known places (diner, town square) across text and caps.
    """
    body = [
        "At the diner, nobody pays money.",
        "Old Marta rings the bell twice.",
        "In the square, clocks run backwards.",
    ]
    lines = [_line("In this town...")]
    for i in range(23):
        lines.append(_line(body[i % len(body)]))
    lines.append(_line("Then I realized I caused it."))
    return lines


def _messages(findings, needle):
    return [msg for _, msg in findings if needle in msg.lower()]


# --- constants ---------------------------------------------------------------

def test_constants():
    assert HOOK_MAX_SECONDS == 1.5
    assert CUT_MIN_SECONDS == 1.5
    assert CUT_MAX_SECONDS == 2.5
    assert MAX_RECURRING_PLACES <= 3
    assert WORDS_PER_SECOND == 2.5


# --- duration estimate --------------------------------------------------------

def test_estimate_line_seconds():
    assert estimate_line_seconds("") == 0.0
    assert estimate_line_seconds("one two three four five") == pytest.approx(2.0)
    assert estimate_line_seconds("In this town...") == pytest.approx(3 / 2.5)


# --- hook ---------------------------------------------------------------------

def test_hook_pass_on_clean_script():
    findings = validate_script(_clean_short_lines())
    assert _messages(findings, "first line") == []
    assert _messages(findings, "hook") == []
    assert findings == []


def test_hook_fail_without_in_this_town_prefix():
    lines = _clean_short_lines()
    lines[0] = _line("This is a story about silence.")
    findings = validate_script(lines)
    errors = [msg for sev, msg in findings if sev == "error"]
    assert any("first line" in msg for msg in errors)


def test_hook_too_long_warns():
    lines = _clean_short_lines()
    lines[0] = _line("In this town, everyone whispers names at midnight forever.")
    findings = validate_script(lines)
    assert _messages(findings, "hook")
    # Prefix is fine, so this is a warning, not an error.
    assert not any(sev == "error" for sev, msg in findings if "hook" in msg)


def test_empty_script_is_error():
    findings = validate_script([])
    assert findings and findings[0][0] == "error"


# --- per-line cut duration ----------------------------------------------------

def test_line_duration_out_of_range_warns():
    lines = _clean_short_lines()
    lines[3] = _line("Short.")  # 1 word -> 0.4s, under the cut minimum
    lines[5] = _line(" ".join(["word"] * 12))  # 12 words -> 4.8s, over max
    findings = validate_script(lines)
    assert _messages(findings, "line 4")
    assert _messages(findings, "line 6")


# --- twist ending -------------------------------------------------------------

def test_twist_detected_in_clean_script():
    findings = validate_script(_clean_short_lines())
    assert _messages(findings, "twist") == []


def test_missing_twist_warns():
    lines = _clean_short_lines()
    lines[-1] = _line("And everyone went home happy tonight.")
    findings = validate_script(lines)
    assert _messages(findings, "twist")


# --- recurring places ---------------------------------------------------------

def test_place_count_over_limit_warns():
    lines = _clean_short_lines()
    lines[1] = _line("At the library, nobody speaks above whispers.")
    lines[2] = _line("In the park, benches face the wrong way.")
    lines[3] = _line("At the hospital, mirrors show someone else.")
    # diner (caps/body) + town square + library + park + hospital = 5 places
    findings = validate_script(lines)
    assert _messages(findings, "distinct places")


def test_place_count_within_limit_is_quiet():
    findings = validate_script(_clean_short_lines())
    assert _messages(findings, "distinct places") == []


# --- short prompts: both channels ---------------------------------------------

def test_short_prompt_backpage_dark_mystery():
    prompt = build_short_prompt("the ghost town of Blackwood", "backpage")
    low = prompt.lower()
    assert "the ghost town of blackwood" in low
    assert "dark mystery" in low
    assert "in this town" in low
    assert "45-60" in prompt or ("45" in prompt and "60" in prompt)
    assert "1.5" in prompt and "2.5" in prompt
    assert "recurring" in low
    assert "twist" in low
    assert "face" in low
    assert '"text"' in prompt and '"caps"' in prompt


def test_short_prompt_promptlogic_tech_career():
    prompt = build_short_prompt("surviving layoff season in tech", "promptlogic")
    low = prompt.lower()
    assert "surviving layoff season in tech" in low
    assert "tech" in low and "career" in low
    assert "in this town" in low
    assert "twist" in low


def test_short_prompt_uses_clean_topic_name():
    prompt = build_short_prompt(
        "the_ghost_of_blackwood_village", "backpage",
        clean_topic_name="Blackwood Village",
    )
    assert "Blackwood Village" in prompt


# --- long prompts -------------------------------------------------------------

def test_long_prompt_structure_and_length_guarantee():
    prompt = build_long_prompt("the ghost town of Blackwood", "backpage")
    low = prompt.lower()
    assert "5 act" in low or "5-act" in low
    assert "13" in prompt and "18" in prompt
    assert "act 1" in low and "act 5" in low
    assert "escalat" in low
    assert "recurring" in low
    assert "twist" in low
    # Short-format length must not leak into the long prompt.
    assert "45-60" not in prompt


def test_long_prompt_series_info_dict_and_string():
    by_dict = build_long_prompt(
        "Blackwood", "promptlogic",
        series_info={"series_title": "Town Rules", "episode": 3},
    )
    assert "Town Rules" in by_dict and "3" in by_dict
    assert "career" in by_dict.lower()

    by_string = build_long_prompt("Blackwood", "backpage", series_info="Episode 2 of 5")
    assert "Episode 2 of 5" in by_string


def test_long_vs_short_prompt_differ():
    short = build_short_prompt("Blackwood", "backpage")
    long = build_long_prompt("Blackwood", "backpage")
    assert short != long
    assert "45" in short and "45-60" not in long
    assert "13" in long


def test_long_validation_uses_long_total_target():
    # A 25-line short script is far under the 13-18min long-form target.
    findings = validate_script(_clean_short_lines(), is_long=True)
    assert _messages(findings, "total length")
    # The same lines are in range as a short.
    short_findings = validate_script(_clean_short_lines(), is_long=False)
    assert _messages(short_findings, "total length") == []
