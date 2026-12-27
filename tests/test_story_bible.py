"""Tests for Story Bible, Series 7+ coherent arcs, Longform generator, and In This Town validators.

All tests are strictly isolated using ``tmp_path`` and ``monkeypatch`` so repository
``history/*.json`` and ``~/.faceless-shorts/*`` are never mutated.
"""
from __future__ import annotations

import io
import json
import re
import urllib.error
from pathlib import Path
from typing import Any, Dict, List

import pytest
from PIL import Image

from scripts import in_this_town as itt
from scripts import longform as lf
from scripts import series as sr
from scripts import story_bible as sb


def _sample_coherent_lines(bible: Dict[str, Any], ep_num: int = 1) -> List[Dict[str, Any]]:
    chars = bible["characters"]
    c0, c1, c2 = chars[0]["id"], chars[1]["id"], chars[2]["id"]
    n0, n1, n2 = chars[0]["name"].split()[0], chars[1]["name"].split()[0], chars[2]["name"].split()[0]
    setting = "daylight_town" if bible["channel_id"] == "backpage" else "lab_studio"
    return [
        {
            "text": f"In this town, {n0} discovers an unspoken rule binding Chapter {ep_num}.",
            "caps": "UNSPOKEN *RULE | CHAPTER *STARTS",
            "emotion": "hook",
            "speaker": "narrator",
            "cast": [c0],
            "setting": setting,
            "shot": "establishing",
            "tension": 0.45,
            "sfx": "whoosh",
        },
        {
            "text": f"Wait—why is this brass dial pointing straight at the old archive, {n0} asks {n1}.",
            "caps": "BRASS *DIAL | POINTS *ARCHIVE",
            "emotion": "curious",
            "speaker": c0,
            "cast": [c0, c1],
            "setting": setting,
            "shot": "two_shot",
            "tension": 0.55,
            "sfx": "tick",
        },
        {
            "text": f"Careful, {n1} warns softly, while {n2} drops his notebook onto the floor in sudden panic.",
            "caps": "SUDDEN *PANIC | DROPPED *BOOK",
            "emotion": "scared",
            "speaker": c1,
            "cast": [c0, c1, c2],
            "setting": "classroom_warm",
            "shot": "closeup",
            "tension": 0.85,
            "sfx": "alarm",
        },
        {
            "text": f"Remember our promise, {n0} says steadily, refusing to abandon {n2} before the clock strikes.",
            "caps": "REFUSES *RETREAT | STEADY *PROMISE",
            "emotion": "determined",
            "speaker": c0,
            "cast": [c0, c2],
            "setting": "twilight_plaza",
            "shot": "hero_pose",
            "tension": 0.90,
            "sfx": "bam",
        },
        {
            "text": f"Actually, turning both keys together opened the vault door cleanly from the inside.",
            "caps": "VAULT *OPENED | EARNED *TWIST",
            "emotion": "twist",
            "speaker": "narrator",
            "cast": [c0, c1, c2],
            "setting": "twilight_plaza",
            "shot": "closeup",
            "tension": 0.72,
            "sfx": "chime",
        },
        {
            "text": f"Laughing with relief in warm sunlight, {n1} and {n0} thank {n2} for staying loyal to the end.",
            "caps": "WARM *SUNLIGHT | LOYAL *FRIENDS",
            "emotion": "warm",
            "speaker": "narrator",
            "cast": [c0, c1, c2],
            "setting": "park_path",
            "shot": "two_shot",
            "tension": 0.25,
            "sfx": None,
        },
    ]


def _count_repeated_3line_blocks(lines: List[Dict[str, Any]]) -> int:
    normed = [re.sub(r"\s+", " ", l["text"].strip().lower()) for l in lines]
    seen = set()
    repeats = 0
    for i in range(len(normed) - 2):
        blk = (normed[i], normed[i + 1], normed[i + 2])
        if blk in seen:
            repeats += 1
        else:
            seen.add(blk)
    return repeats


# ---------------------------------------------------------------------------
# 1. Story Bible schema, creation & persistence
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cid,name", [("backpage", "The Back Page"), ("promptlogic", "Practical Tech & Career Lab")])
def test_story_bible_creation_schema_and_persistence(tmp_path: Path, cid: str, name: str):
    bible_path = tmp_path / f"story_bible_{cid}.json"
    state = {"series_number": 7}
    bible = sb.get_or_create_story_bible({"id": cid, "name": name}, state, path=bible_path)

    assert bible_path.exists()
    loaded = sb.load_story_bible(cid, path=bible_path)
    assert loaded is not None
    assert loaded["channel_id"] == cid
    assert loaded["series_number"] == 7
    assert loaded["series_id"].startswith(f"{cid}_s7_")
    assert loaded["series_title"]

    # Audience rating & tone profile
    ar = loaded["audience_rating"]
    assert isinstance(ar["self_declared_made_for_kids"], bool)
    assert ar["content_tier"] in sb.VALID_CONTENT_TIERS
    assert loaded["tone_profile"]

    # Characters & 6-field appearance
    assert len(loaded["characters"]) >= 4
    for char in loaded["characters"]:
        for key in ("id", "name", "role", "appearance", "personality", "motivation"):
            assert key in char and char[key]
        app = char["appearance"]
        for app_k in ("skin", "hair", "shirt", "pants", "accent", "prop"):
            assert app_k in app and app[app_k]

    # Relationships, 5 episode summaries, unresolved plot points, timeline, shorts spin-offs
    assert len(loaded["relationships"]) >= 3
    assert len(loaded["episode_summaries"]) == 5
    for idx, ep_s in enumerate(loaded["episode_summaries"], start=1):
        assert ep_s["episode"] == idx
        assert ep_s["act_role"] == sb.ARC_ROLES[idx]
        assert ep_s["title"]
        assert "story 1" not in ep_s["title"].lower()
        assert "compilation" not in ep_s["title"].lower()
        assert "(6 stories)" not in ep_s["title"].lower()
    assert loaded["unresolved_plot_points"]
    assert len(loaded["timeline"]) == 5
    assert len(loaded["shorts_spin_offs"]) >= 2

    # Strictly no neon/cyberpunk aesthetics anywhere
    raw_dump = bible_path.read_text(encoding="utf-8").lower()
    assert "neon" not in raw_dump
    assert "cyberpunk" not in raw_dump


def test_story_bible_sanitizes_legacy_compilation_titles(tmp_path: Path):
    bible_path = tmp_path / "story_bible_backpage.json"
    legacy_state = {
        "series_number": 7,
        "series_title": "In This Town: Strange Rules (6 Stories)",
        "episode_outline": [
            {"episode": 1, "title": "Story 1: Weird Clock (Compilation)", "display_title": "Story 1 (6 Stories)"},
            {"episode": 2, "title": "Episode 2", "display_title": "Story 2"},
            {"episode": 3, "title": "The Locked Archway", "display_title": "The Locked Archway (6 Stories)"},
            {"episode": 4, "title": "Midnight Toll at Cedar Bridge", "display_title": "Midnight Toll at Cedar Bridge"},
            {"episode": 5, "title": "Sunrise Over Cedar Creek", "display_title": "Sunrise Over Cedar Creek"},
        ],
    }
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, legacy_state, path=bible_path)
    assert "(6 stories)" not in bible["series_title"].lower()
    assert "compilation" not in bible["series_title"].lower()
    for ep_s in bible["episode_summaries"]:
        t_low = ep_s["title"].lower()
        assert "(6 stories)" not in t_low
        assert "compilation" not in t_low
        assert not re.match(r"^(story|episode)\s+\d+$", t_low)


# ---------------------------------------------------------------------------
# 2. Continuity validator tests
# ---------------------------------------------------------------------------

def test_validate_continuity_passes_coherent_episode(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")
    lines = _sample_coherent_lines(bible, ep_num=1)
    res = sb.validate_continuity(bible, lines, 1, bible["episode_summaries"][0]["title"])
    assert res["passed"] is True, res["errors"]
    assert res["errors"] == []


@pytest.mark.parametrize("bad_title,bad_line", [
    ("Story 1", "Leo walks down the road."),
    ("Random Tales (Compilation)", "Leo walks down the road."),
    ("The Golden Thread on Cedar Street", "Story One: Leo wakes up at noon."),
    ("The Golden Thread on Cedar Street", "Story 2: Maya opens her desk drawer."),
])
def test_validate_continuity_rejects_generic_labels(tmp_path: Path, bad_title: str, bad_line: str):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")
    lines = _sample_coherent_lines(bible, ep_num=1)
    lines[1]["text"] = bad_line
    res = sb.validate_continuity(bible, lines, 1, bad_title)
    assert res["passed"] is False
    assert any("generic" in e.lower() or "anthology" in e.lower() or "compilation" in e.lower() for e in res["errors"])


def test_validate_continuity_rejects_character_and_trait_contradictions(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")

    # Unknown speaker
    lines = _sample_coherent_lines(bible, ep_num=1)
    lines[1]["speaker"] = "phantom_stranger"
    res = sb.validate_continuity(bible, lines, 1, "The Golden Thread on Cedar Street")
    assert res["passed"] is False
    assert any("unknown speaker" in e.lower() for e in res["errors"])

    # Visual trait contradiction (Maya has curly chestnut bob, not blonde hair)
    lines2 = _sample_coherent_lines(bible, ep_num=2)
    lines2[2]["text"] = "Maya brushed her bright blonde hair back while checking the chalk notebook."
    res2 = sb.validate_continuity(bible, lines2, 2, "Three Unopened Envelopes in Room Nine")
    assert res2["passed"] is False
    assert any("appearance" in e.lower() or "hair" in e.lower() for e in res2["errors"])

    # Relationship amnesia in Episode 2
    lines3 = _sample_coherent_lines(bible, ep_num=2)
    lines3[1]["text"] = "Leo stared at Maya like a complete stranger they had never met before."
    res3 = sb.validate_continuity(bible, lines3, 2, "Three Unopened Envelopes in Room Nine")
    assert res3["passed"] is False
    assert any("relationship" in e.lower() for e in res3["errors"])


def test_validate_continuity_rejects_closed_event_contradictions(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")
    # Mark Episode 1 closed event: vault unlocked
    bible["episode_summaries"][0]["status"] = "completed"
    bible["episode_summaries"][0]["closed_events"] = [
        "The cedar vault door was unlocked by Maya and Leo in Episode 1"
    ]

    lines = _sample_coherent_lines(bible, ep_num=2)
    lines[2]["text"] = "Maya admitted the cedar vault door was still locked and never unlocked by anyone."
    res = sb.validate_continuity(bible, lines, 2, "Three Unopened Envelopes in Room Nine")
    assert res["passed"] is False
    assert any("contradicts closed event" in e.lower() for e in res["errors"])

    # Also catch unresolved_plot_points contradicting closed event
    bible["unresolved_plot_points"].append("Whether the cedar vault door remains locked forever")
    res_open = sb.validate_continuity(bible, _sample_coherent_lines(bible, ep_num=2), 2, "Three Unopened Envelopes in Room Nine")
    assert res_open["passed"] is False
    assert any("contradicts closed event" in e.lower() for e in res_open["errors"])


def test_validate_continuity_rejects_flat_emotions_and_repetition(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "promptlogic", "name": "Practical Tech & Career Lab"}, {"series_number": 7}, path=tmp_path / "b.json")
    lines = _sample_coherent_lines(bible, ep_num=1)
    for l in lines:
        l["emotion"] = "neutral"
        l["tension"] = 0.5
    res = sb.validate_continuity(bible, lines, 1, "The Zero-Error Morning at Studio Four")
    assert res["passed"] is False
    assert any("flat" in e.lower() for e in res["errors"])

    # Verbatim 3-line block repetition
    lines_rep = _sample_coherent_lines(bible, ep_num=1)
    lines_rep.extend([dict(lines_rep[1]), dict(lines_rep[2]), dict(lines_rep[3])])
    res_rep = sb.validate_continuity(bible, lines_rep, 1, "The Zero-Error Morning at Studio Four")
    assert res_rep["passed"] is False
    assert any("repeated" in e.lower() for e in res_rep["errors"])


# ---------------------------------------------------------------------------
# 3. Episode completion & Shorts spin-off derivation
# ---------------------------------------------------------------------------

def test_record_episode_completion_across_five_episodes(tmp_path: Path):
    bible_path = tmp_path / "story_bible_promptlogic.json"
    bible = sb.get_or_create_story_bible({"id": "promptlogic", "name": "Practical Tech & Career Lab"}, {"series_number": 7}, path=bible_path)

    for ep in range(1, 6):
        ep_title = bible["episode_summaries"][ep - 1]["title"]
        lines = _sample_coherent_lines(bible, ep_num=ep)
        bible = sb.record_episode_completion(bible, ep, ep_title, lines, path=bible_path)

    reloaded = sb.load_story_bible("promptlogic", path=bible_path)
    assert reloaded is not None
    assert all(s["status"] == "completed" for s in reloaded["episode_summaries"])
    assert all(len(s["dialogue_highlights"]) >= 1 for s in reloaded["episode_summaries"])
    assert len(reloaded["timeline"]) == 5
    assert all(t["status"] == "completed" for t in reloaded["timeline"])
    # Episode 5 finale resolves main open threads cleanly
    assert reloaded["unresolved_plot_points"] == []
    assert len(reloaded["resolved_plot_points"]) >= 3
    assert len(reloaded["shorts_spin_offs"]) >= 5


def test_derive_short_concept_from_bible_standalone(tmp_path: Path):
    bible_path = tmp_path / "story_bible_backpage.json"
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=bible_path)
    short = sb.derive_short_concept_from_bible({"id": "backpage", "name": "The Back Page"}, bible=bible)

    assert short["series_id"] == bible["series_id"]
    assert short["topic"].lower().startswith(("in this town", "in this world"))
    assert short["featured_characters"]
    assert short["setting"] in sb.VALID_SETTINGS
    assert "self-contained" in short["standalone_premise"].lower() or "standalone" in short["standalone_premise"].lower()
    assert "neon" not in short["prompt_context"].lower()


# ---------------------------------------------------------------------------
# 4. series.py: EP 10+ badge, Series 7+ coherent catalog & Story Bible sync
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ep_num,expected_label", [(1, "EP 01"), (5, "EP 05"), (10, "EP 10"), (12, "EP 12")])
def test_stamp_thumbnail_badge_formats_all_episode_numbers(tmp_path: Path, ep_num: int, expected_label: str, capsys):
    img_path = tmp_path / f"thumb_{ep_num}.jpg"
    Image.new("RGB", (1280, 720), (30, 32, 36)).save(img_path, "JPEG")
    ok = sr.stamp_thumbnail_badge(img_path, ep_num, channel_id="backpage")
    assert ok is True
    captured = capsys.readouterr().out
    assert expected_label in captured
    assert "EP 010" not in captured
    # Verify pixel modification in top-right badge region
    stamped = Image.open(img_path)
    assert stamped.getpixel((1280 - 100, 80)) != (30, 32, 36)


def test_series_7_plus_catalog_and_procedural_generator_coherent_arcs():
    expected_roles = [
        "Episode 1: World & Characters",
        "Episode 2: Escalating Complications",
        "Episode 3: Revelations & Relationship Shift",
        "Episode 4: Climax & Hard Choices",
        "Episode 5: Resolution & Aftermath",
    ]
    for cid in ("backpage", "promptlogic"):
        for s_num in (7, 8, 9, 10, 11, 14):
            cat = sr.get_channel_series_catalog(cid, s_num, "block-story")
            assert len(cat["episode_outline"]) == 5
            stitle_low = cat["series_title"].lower()
            assert "(6 stories)" not in stitle_low
            assert "compilation" not in stitle_low
            assert "neon" not in stitle_low
            for idx, ep in enumerate(cat["episode_outline"]):
                assert ep["episode"] == idx + 1
                assert ep["act_role"] == expected_roles[idx]
                blob = f"{ep['title']} {ep['display_title']} {ep['cliffhanger']}".lower()
                assert "(6 stories)" not in blob
                assert "compilation" not in blob
                assert "story 1" not in blob
                assert "story 2" not in blob
                assert "neon" not in blob
                assert "cyberpunk" not in blob


def test_series_state_lifecycle_with_story_bible_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sr, "HISTORY_DIR", tmp_path)
    monkeypatch.setattr(sr, "FH", tmp_path)
    monkeypatch.setattr(sr, "_get_locked_winner_style", lambda _cid: "block-story")

    # 1. Seed a legacy Series 6 completed state at Ep 5 -> verify reading backward compatibility
    legacy_s6 = sr.get_channel_series_catalog("backpage", 6, "block-story")
    s6_state = {
        "series_number": 6,
        "series_title": legacy_s6["series_title"],
        "series_playlist_id": None,
        "series_style": "block-story",
        "current_episode": 5,
        "total_episodes": 5,
        "episode_outline": legacy_s6["episode_outline"],
        "tested_series_styles": ["block-story"],
        "finalized_winner_style": "block-story",
    }
    sr.save_series_state("backpage", s6_state)
    loaded_s6 = sr.get_or_init_series_state({"id": "backpage", "name": "The Back Page"})
    assert loaded_s6["series_number"] == 6
    assert loaded_s6["current_episode"] == 5

    # Advance Ep 5 -> marks Series 6 complete (current_episode == 6)
    sr.advance_series_episode("backpage")
    # Next get_or_init_series_state transitions to Series 7 coherent arc + Story Bible in tmp_path
    s7 = sr.get_or_init_series_state({"id": "backpage", "name": "The Back Page"})
    assert s7["series_number"] == 7
    assert s7["current_episode"] == 1
    assert s7.get("story_bible_id")
    bible_file = tmp_path / "story_bible_backpage.json"
    assert bible_file.exists()

    ctx = sr.get_episode_story_context({"id": "backpage", "name": "The Back Page"}, s7, episode_num=1, history_dir=tmp_path)
    assert ctx["series_number"] == 7
    assert len(ctx["characters"]) >= 4

    # Advance Ep 1 with lines -> Story Bible updates Ep 1 to completed inside tmp_path
    bible = sb.load_story_bible("backpage", history_dir=tmp_path)
    assert bible is not None
    sr.advance_series_episode("backpage", script_lines=_sample_coherent_lines(bible, ep_num=1))
    updated_bible = sb.load_story_bible("backpage", history_dir=tmp_path)
    assert updated_bible is not None
    assert updated_bible["episode_summaries"][0]["status"] == "completed"


# ---------------------------------------------------------------------------
# 5. longform.py: Non-repeating offline coherent episodes & mocked Gemini fixes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cid,ep_num", [("backpage", 1), ("backpage", 5), ("promptlogic", 1), ("promptlogic", 5)])
def test_offline_coherent_episodes_no_duplicates_and_structured_schema(tmp_path: Path, cid: str, ep_num: int):
    conf = {"id": cid, "name": "The Back Page" if cid == "backpage" else "Practical Tech & Career Lab"}
    cat = sr.get_channel_series_catalog(cid, 7, "block-story")
    ep_item = cat["episode_outline"][ep_num - 1]
    bible = sb.get_or_create_story_bible(conf, {"series_number": 7, **cat}, path=tmp_path / f"bible_{cid}.json")
    entry = {
        "topic": ep_item["title"],
        "category_tag": cat["category_tag"],
        "format": "long",
        "story_bible": bible,
        "series_info": {
            "series_number": 7,
            "series_title": cat["series_title"],
            "episode": ep_num,
            "total_episodes": 5,
            "cliffhanger": ep_item["cliffhanger"],
        },
    }
    res = lf.build_long_form_script(conf, entry)
    lines = res["lines"]

    assert res["total_words"] >= 2350
    assert res["total_words"] >= lf.MIN_LONG_WORDS
    assert res["est_duration_secs"] >= lf.MIN_LONG_DURATION_SECONDS
    assert res["token_usage"]["provider"] == "offline"
    assert _count_repeated_3line_blocks(lines) == 0

    for l in lines:
        for req_k in ("text", "caps", "emotion", "speaker", "cast", "setting", "shot", "tension", "sfx"):
            assert req_k in l
        assert l["emotion"] in sb.VALID_EMOTIONS
        assert l["setting"] in sb.VALID_SETTINGS
        assert l["shot"] in sb.VALID_SHOTS
        assert 0.0 <= float(l["tension"]) <= 1.0
        assert l["sfx"] in sb.VALID_SFX
        assert isinstance(l["cast"], list)
        blob = f"{l['text']} {l['caps']}".lower()
        assert "neon" not in blob
        assert "cyberpunk" not in blob

    cont = sb.validate_continuity(bible, lines, ep_num, ep_item["title"])
    assert cont["passed"] is True, cont["errors"]

    itt_findings = itt.validate_story_continuity_and_emotion(lines, series_bible=bible, is_long=True)
    itt_errors = [msg for sev, msg in itt_findings if sev == itt.SEVERITY_ERROR]
    assert itt_errors == []


def test_offline_nokia_analytical_script_zero_repeated_blocks():
    conf = {"id": "backpage", "name": "The Back Page"}
    entry = {
        "topic": "The Fall of Nokia",
        "category_tag": "Category 2",
        "format": "long",
        "series_info": {
            "episode": 1,
            "total_episodes": 5,
            "series_title": "Corporate Disasters",
            "cliffhanger": "Next time we investigate Kodak.",
        },
    }
    res = lf.build_long_form_script(conf, entry)
    assert res["total_words"] >= lf.MIN_LONG_WORDS
    assert res["est_duration_secs"] >= lf.MIN_LONG_DURATION_SECONDS
    assert _count_repeated_3line_blocks(res["lines"]) == 0


def test_gemini_header_auth_models_backoff_and_usage_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    secret_key = "fake-gemini-key-secret-999"
    monkeypatch.setenv("FACELESS_FORCE_GEMINI", "1")
    monkeypatch.delenv("FACELESS_OFFLINE_SCRIPTS", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", secret_key)

    sleep_calls: List[float] = []
    monkeypatch.setattr(lf.time, "sleep", lambda d: sleep_calls.append(d))

    conf = {"id": "promptlogic", "name": "Practical Tech & Career Lab"}
    bible = sb.get_or_create_story_bible(conf, {"series_number": 7}, path=tmp_path / "bible.json")

    def _make_act_payload(act_idx: int) -> Dict[str, Any]:
        emotions = ["hook", "curious", "tense", "scared", "determined", "twist", "warm", "triumph"]
        items = []
        for j in range(34):
            em = emotions[(j + act_idx) % len(emotions)]
            sp = "kai" if j % 3 == 0 else ("zoe" if j % 3 == 1 else "narrator")
            items.append({
                "text": (
                    f"Act {act_idx} beat {j}: Kai and Zoe examine daylight ledger clue number {act_idx * 100 + j} "
                    f"while Liam double-checks the wooden studio console before Director Todd locks the noon gate."
                ),
                "caps": f"ACT *{act_idx} | BEAT *{j}",
                "emotion": em,
                "speaker": sp,
                "cast": ["kai", "zoe", "liam"],
                "setting": "lab_studio" if act_idx < 4 else "twilight_plaza",
                "shot": "two_shot" if j % 2 == 0 else "closeup",
                "tension": round(0.25 + ((j + act_idx) % 7) * 0.1, 2),
                "sfx": "tick" if j % 5 == 0 else None,
            })
        return {
            "candidates": [{"content": {"parts": [{"text": json.dumps(items)}]}}],
            "usageMetadata": {
                "promptTokenCount": 100,
                "candidatesTokenCount": 400,
                "thoughtsTokenCount": 50,
                "totalTokenCount": 550,
            },
        }

    captured_requests: List[Dict[str, Any]] = []
    call_count = {"n": 0}

    class _MockResp:
        def __init__(self, body_dict: Dict[str, Any]):
            self._bytes = json.dumps(body_dict).encode("utf-8")

        def read(self) -> bytes:
            return self._bytes

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=60):
        call_count["n"] += 1
        captured_requests.append({
            "url": req.full_url,
            "headers": {k.lower(): v for k, v in req.header_items()},
        })
        if call_count["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"rate limit"))
        if call_count["n"] == 2:
            raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b"busy"))
        act_num = min(5, call_count["n"] - 2)
        return _MockResp(_make_act_payload(act_num))

    monkeypatch.setattr(lf.urllib.request, "urlopen", _fake_urlopen)

    entry = {
        "topic": "The Zero-Error Morning at Studio Four",
        "category_tag": "Category 1",
        "format": "long",
        "story_bible": bible,
        "series_info": {
            "series_number": 7,
            "series_title": bible["series_title"],
            "episode": 1,
            "total_episodes": 5,
            "cliffhanger": "Next episode uncovers Todd's hidden ledger lock.",
        },
    }
    res = lf.build_long_form_script(conf, entry)

    # Verify x-goog-api-key header, NEVER query param, production model used
    assert len(captured_requests) == 7  # 2 retries (429, 503) + 5 Acts
    for r in captured_requests:
        assert "?key=" not in r["url"]
        assert secret_key not in r["url"]
        assert lf.GEMINI_MODELS[0] in r["url"]
        assert r["headers"].get("x-goog-api-key") == secret_key

    # Bounded exponential backoff executed
    assert sleep_calls == [1.0, 2.0]

    # Usage metadata summed across 5 successful Act calls
    usage = res["token_usage"]
    assert usage["provider"] == "gemini"
    assert usage["calls"] == 5
    assert usage["prompt_tokens"] == 500
    assert usage["candidates_tokens"] == 2000
    assert usage["thoughts_tokens"] == 250
    assert usage["total_tokens"] == 2750
    assert lf.GEMINI_MODELS[0] in usage["models"]

    assert res["total_words"] >= 2350
    assert res["est_duration_secs"] >= lf.MIN_LONG_DURATION_SECONDS

    # API key never leaked to stdout/stderr
    out_err = capsys.readouterr()
    assert secret_key not in out_err.out
    assert secret_key not in out_err.err


def test_gemini_model_fallback_and_single_call_full_episode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    secret_key = "fake-gemini-fallback-key"
    monkeypatch.setenv("FACELESS_FORCE_GEMINI", "1")
    monkeypatch.delenv("FACELESS_OFFLINE_SCRIPTS", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", secret_key)
    monkeypatch.setattr(lf.time, "sleep", lambda _d: None)

    conf = {"id": "backpage", "name": "The Back Page"}
    bible = sb.get_or_create_story_bible(conf, {"series_number": 7}, path=tmp_path / "b.json")

    emotions = ["hook", "curious", "tense", "scared", "determined", "twist", "warm", "triumph"]
    full_items = []
    for j in range(120):
        em = emotions[j % len(emotions)]
        sp = "leo" if j % 3 == 0 else ("maya" if j % 3 == 1 else "narrator")
        full_items.append({
            "text": (
                f"Scene beat {j}: Leo and Maya trace clue number {j + 10} past Old Marta's lantern porch "
                f"while Owen checks his vintage stopwatch before Councilman Caleb seals Cedar Creek Plaza."
            ),
            "caps": f"SCENE *{j} | CLUE *FOUND",
            "emotion": em,
            "speaker": sp,
            "cast": ["leo", "maya", "owen"],
            "setting": "twilight_plaza" if j > 60 else "daylight_town",
            "shot": "two_shot" if j % 2 == 0 else "closeup",
            "tension": round(0.25 + (j % 7) * 0.1, 2),
            "sfx": "tick" if j % 10 == 0 else None,
        })

    models_hit: List[str] = []

    class _Resp:
        def __init__(self, body_dict: Dict[str, Any]):
            self._bytes = json.dumps(body_dict).encode("utf-8")

        def read(self) -> bytes:
            return self._bytes

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=60):
        models_hit.append(req.full_url)
        if f"{lf.GEMINI_MODELS[0]}:" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"not found"))
        return _Resp({
            "candidates": [{"content": {"parts": [{"text": json.dumps(full_items)}]}}],
            "usageMetadata": {"promptTokenCount": 250, "candidatesTokenCount": 1400, "totalTokenCount": 1650},
        })

    monkeypatch.setattr(lf.urllib.request, "urlopen", _fake_urlopen)

    entry = {
        "topic": "The Golden Thread on Cedar Street",
        "category_tag": "Category 4",
        "format": "long",
        "story_bible": bible,
        "series_info": {
            "series_number": 7,
            "series_title": bible["series_title"],
            "episode": 1,
            "total_episodes": 5,
            "cliffhanger": "Next episode opens Room Nine.",
        },
    }
    res = lf.build_long_form_script(conf, entry)
    assert len(models_hit) == 2
    assert lf.GEMINI_MODELS[0] in models_hit[0]
    assert lf.GEMINI_MODELS[1] in models_hit[1]
    assert res["token_usage"]["calls"] == 1
    assert res["token_usage"]["total_tokens"] == 1650
    assert res["total_words"] >= 2350
    assert res["est_duration_secs"] >= lf.MIN_LONG_DURATION_SECONDS


# ---------------------------------------------------------------------------
# 6. in_this_town.py: validate_story_continuity_and_emotion & bible prompts
# ---------------------------------------------------------------------------

def test_in_this_town_validate_story_continuity_and_emotion(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")
    clean = _sample_coherent_lines(bible, ep_num=1)
    findings = itt.validate_story_continuity_and_emotion(clean, series_bible=bible, is_long=False)
    assert [f for f in findings if f[0] == itt.SEVERITY_ERROR] == []

    # Rejects generic label
    bad_label = _sample_coherent_lines(bible, ep_num=1)
    bad_label[1]["text"] = "Story 2: Maya opens the school locker."
    f_label = itt.validate_story_continuity_and_emotion(bad_label, series_bible=bible)
    assert any(sev == "error" and "story 2" in msg.lower() for sev, msg in f_label)

    # Rejects monotone emotions
    flat_em = _sample_coherent_lines(bible, ep_num=1)
    for l in flat_em:
        l["emotion"] = "neutral"
        l["tension"] = 0.4
    f_flat = itt.validate_story_continuity_and_emotion(flat_em, series_bible=bible)
    assert any(sev == "error" and "flat" in msg.lower() for sev, msg in f_flat)

    # Rejects invalid enum
    bad_enum = _sample_coherent_lines(bible, ep_num=1)
    bad_enum[0]["setting"] = "cyberpunk_neon_alley"
    f_enum = itt.validate_story_continuity_and_emotion(bad_enum, series_bible=bible)
    assert any(sev == "error" and "setting" in msg.lower() for sev, msg in f_enum)


def test_in_this_town_prompts_accept_story_bible(tmp_path: Path):
    bible = sb.get_or_create_story_bible({"id": "backpage", "name": "The Back Page"}, {"series_number": 7}, path=tmp_path / "b.json")
    sp = itt.build_short_prompt("The Golden Thread", "backpage", series_bible=bible)
    lp = itt.build_long_prompt("The Golden Thread", "backpage", series_info={"series_title": bible["series_title"], "episode": 1}, series_bible=bible)
    assert "Leo Vance" in sp
    assert "Leo Vance" in lp
    assert "45-60" not in lp


def test_cta_closing_beat_never_triggers_continuity_contradiction(tmp_path: Path):
    """Regression guard for Dec 26 CI failure: CTA Subscribe line must never poison closed_events/relay_seed."""
    conf = {"id": "backpage", "name": "The Back Page"}
    cat = sr.get_channel_series_catalog("backpage", 7, "block-story")
    bible = sb.get_or_create_story_bible(conf, {"series_number": 7, **cat}, path=tmp_path / "bible.json")
    ep3_lines = _sample_coherent_lines(bible, ep_num=3)
    ep3_lines.append({
        "text": "Subscribe to The Back Page and save the The Clockmaker's Ledger playlist so Episode 4 plays automatically next.",
        "speaker": "narrator",
        "emotion": "warm",
        "cast": ["leo"],
        "setting": "daylight_town",
        "shot": "hero_pose",
        "tension": 0.25,
    })
    updated = sb.record_episode_completion(
        bible,
        episode_num=3,
        episode_title=cat["episode_outline"][2]["title"],
        script_lines=ep3_lines,
        path=tmp_path / "bible.json",
    )
    for pt in updated.get("unresolved_plot_points") or []:
        assert "subscribe to" not in str(pt).lower()
        assert "playlist" not in str(pt).lower()
    ep4_entry = {
        "topic": cat["episode_outline"][3]["title"],
        "category_tag": cat["category_tag"],
        "format": "long",
        "story_bible": updated,
        "series_info": {
            "series_number": 7,
            "series_title": cat["series_title"],
            "episode": 4,
            "total_episodes": 5,
            "cliffhanger": cat["episode_outline"][3]["cliffhanger"],
        },
    }
    res4 = lf.build_long_form_script(conf, ep4_entry)
    cont = sb.validate_continuity(updated, res4["lines"], episode_num=4, episode_title=ep4_entry["topic"])
    assert cont["passed"] is True, cont

