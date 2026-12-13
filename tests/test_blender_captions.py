"""Unit tests for the Blender-replace caption helpers wired into run_pipeline."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.run_pipeline import _ass_from_words, _ass_timestamp


def test_ass_timestamp_minutes_and_centiseconds():
    assert _ass_timestamp(0) == "0:00:00.00"
    assert _ass_timestamp(65.25) == "0:01:05.25"
    assert _ass_timestamp(3661.5) == "1:01:01.50"


def test_ass_groups_words_by_line_and_escapes_braces():
    words = [
        {"w": "In", "line": 0, "s": 0.1, "e": 0.3},
        {"w": "this", "line": 0, "s": 0.3, "e": 0.6},
        {"w": "Run", "line": 1, "s": 0.8, "e": 1.0},
    ]
    lines = ["In this town, {no} running \\ ever!", "Run!"]
    ass = _ass_from_words(words, lines, 1080, 1920)
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert "Dialogue: 0,0:00:00.10,0:00:00.60,Default,,0,0,0,,In this town, (no) running   ever!" in ass
    assert "Dialogue: 0,0:00:00.80,0:00:01.00,Default,,0,0,0,,Run!" in ass


def test_ass_long_resolution():
    ass = _ass_from_words([{"w": "Hi", "line": 0, "s": 0.0, "e": 0.5}], ["Hi"], 1920, 1080)
    assert "PlayResX: 1920" in ass
    assert "PlayResY: 1080" in ass


def test_ass_word_pop_chunks_and_channel_colors():
    words = [
        {"w": "In", "line": 0, "s": 0.0, "e": 0.15},
        {"w": "this", "line": 0, "s": 0.15, "e": 0.35},
        {"w": "town", "line": 0, "s": 0.35, "e": 0.65},
        {"w": "zero", "line": 1, "s": 0.80, "e": 1.10},
        {"w": "rules", "line": 1, "s": 1.10, "e": 1.45},
    ]
    lines = ["In this town", "zero rules"]
    caps = ["In this *town", "*zero rules"]

    ass_bp = _ass_from_words(words, lines, 1080, 1920, line_caps=caps, channel_id="backpage", word_pop=True)
    assert "In this" in ass_bp
    assert "{\\c&H003BD4FF&}TOWN{\\c&H00FFFFFF&}" in ass_bp
    assert "{\\c&H003BD4FF&}ZERO{\\c&H00FFFFFF&}" in ass_bp
    assert "\\fscx86\\fscy86" in ass_bp

    ass_pl = _ass_from_words(words, lines, 1080, 1920, line_caps=caps, channel_id="promptlogic", word_pop=True)
    assert "{\\c&H00E8D14F&}TOWN{\\c&H00FFFFFF&}" in ass_pl
    assert "{\\c&H00E8D14F&}ZERO{\\c&H00FFFFFF&}" in ass_pl
