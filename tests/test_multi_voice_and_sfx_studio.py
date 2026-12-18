"""Integration tests for Multi-Character Voice Acting, Discovery, Registry, SFX & QA."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_dashboard  # noqa: E402
import dialogue_engine  # noqa: E402
import quality_check  # noqa: E402
import sfx_library  # noqa: E402
import story_bible  # noqa: E402
import voice_registry  # noqa: E402


def test_voice_discovery_and_collision_prevention(tmp_path: Path):
    cache_path = tmp_path / "voice_catalog_cache.json"
    catalog = voice_registry.discover_voice_catalogs(
        use_cache=False,
        cache_path=cache_path,
        allow_network=False,
    )
    assert catalog["total_voices"] >= 20
    assert "edge_tts" in catalog["providers"]
    assert "kokoro" in catalog["providers"]

    bible_bp = story_bible.get_or_create_story_bible("backpage", history_dir=tmp_path)
    bible_pl = story_bible.get_or_create_story_bible("promptlogic", history_dir=tmp_path)

    va_bp = bible_bp["voice_assignments"]
    va_pl = bible_pl["voice_assignments"]

    # Every non-narrator cast member must have a unique voice & matching gender
    col_bp = voice_registry.check_voice_collisions(va_bp)
    col_pl = voice_registry.check_voice_collisions(va_pl)
    assert col_bp["ok"], f"Backpage collision: {col_bp}"
    assert col_pl["ok"], f"Promptlogic collision: {col_pl}"
    assert va_bp["leo"]["gender"] == "male"
    assert va_bp["maya"]["gender"] == "female"
    assert va_bp["leo"]["provider_voice_id"] != va_bp["owen"]["provider_voice_id"]
    assert va_bp["maya"]["provider_voice_id"] != va_bp["marta"]["provider_voice_id"]
    assert va_pl["kai"]["gender"] == "male"
    assert va_pl["zoe"]["gender"] == "female"

    # Cross-episode persistence: calling again returns the exact locked voice IDs
    bible_bp_ep2 = story_bible.get_or_create_story_bible("backpage", history_dir=tmp_path)
    for char_id in ("leo", "maya", "owen", "marta", "caleb"):
        assert (
            bible_bp_ep2["voice_assignments"][char_id]["provider_voice_id"]
            == va_bp[char_id]["provider_voice_id"]
        )


def test_voice_replacement_on_unavailable_provider(tmp_path: Path):
    db_path = tmp_path / "voice_registry.db"
    json_path = tmp_path / "voice_registry.json"
    bible = story_bible.get_or_create_story_bible("backpage", history_dir=tmp_path)
    va = voice_registry.assign_cast_voices(
        "backpage",
        bible["series_id"],
        bible,
        db_path=db_path,
        json_path=json_path,
        allow_network=False,
    )
    old_id = va["maya"]["provider_voice_id"]
    replaced = voice_registry.replace_unavailable_voice(
        "backpage",
        "maya",
        reason="voice_deprecated",
        db_path=db_path,
        json_path=json_path,
    )
    assert replaced is not None
    assert replaced["provider_voice_id"] != old_id
    assert replaced["gender"] == "female"
    assert replaced["provider_voice_id"] != va["marta"]["provider_voice_id"]


def test_dialogue_engine_strips_reporting_tags_and_enforces_ratio(tmp_path: Path):
    clean = dialogue_engine.strip_reporting_tags(
        "Wait until the bell rings, Maya warns, tapping her chalk notebook.",
        speaker_name="Maya Chen",
    )
    assert "warns" not in clean.lower()
    assert "Wait until the bell rings" in clean

    bible = story_bible.get_or_create_story_bible("backpage", history_dir=tmp_path)
    raw_lines = [
        {"text": "In this town, every promise leaves a mark.", "speaker": "narrator", "setting": "daylight_town", "emotion": "hook"},
        {"text": "Did you hear the clock strike thirteen?", "speaker": "leo", "setting": "daylight_town", "emotion": "curious"},
        {"text": "Yeah, the hallway door clicked shut right after, Maya warns.", "speaker": "maya", "setting": "classroom_warm", "emotion": "tense"},
        {"text": "My stopwatch just stopped cold!", "speaker": "owen", "setting": "classroom_warm", "emotion": "scared"},
    ]
    structured, scenes = dialogue_engine.structure_script_dialogue(
        raw_lines, bible, voice_assignments=bible["voice_assignments"]
    )
    assert len(structured) == 4
    assert len(scenes) == 2
    assert structured[2].dialogue_text == "Yeah, the hallway door clicked shut right after."
    audit = dialogue_engine.validate_dialogue_and_continuity(structured, bible)
    assert audit["ok"], audit["issues"]
    assert audit["dialogue_ratio"] >= 0.70
    assert len(audit["distinct_voices"]) >= 3


def test_contextual_sfx_library_and_gap_planning(tmp_path: Path):
    cat_dir = tmp_path / "catalog"
    manifest_path = tmp_path / "library_manifest.json"
    manifest = sfx_library.ensure_sfx_library(catalog_dir=cat_dir, manifest_path=manifest_path)
    assert manifest["asset_count"] >= 25
    assert all(item["commercial_ok"] is True for item in manifest["assets"].values())

    found = sfx_library.search_sfx_library(query="clock", category="foley", manifest_path=manifest_path)
    assert any(item["id"] == "clock_tick_soft" for item in found)

    script_data = {
        "lines": [
            {"text": "I heard heavy footsteps down the corridor.", "setting": "classroom_warm", "emotion": "tense"},
            {"text": "Open that wooden door slowly before the bell chimes.", "setting": "twilight_plaza", "emotion": "scared"},
        ]
    }
    lines_data = {
        "lines": [
            {"start": 0.30, "end": 2.40, "emotion": "tense", "speaker": "leo"},
            {"start": 3.10, "end": 5.50, "emotion": "scared", "speaker": "maya"},
        ]
    }
    plan = sfx_library.plan_scene_sound_design(script_data, lines_data, 6.2, manifest_path=manifest_path)
    assert plan["all_licensed"] is True
    assert len(plan["sfx_events"]) >= 2
    assert any(ev["asset_id"] == "footsteps_stone" for ev in plan["sfx_events"])
    assert len(plan["ambience_segments"]) == 2
    assert len(plan["music_segments"]) >= 1
    # Verify SFX snapped into pre-speech quiet gap where possible
    footstep_ev = next(ev for ev in plan["sfx_events"] if ev["asset_id"] == "footsteps_stone")
    assert 0.0 <= footstep_ev["at_s"] <= 0.30


def test_quality_check_detects_voice_collision_and_validates_sfx(tmp_path: Path):
    proj = tmp_path / "proj"
    (proj / "data").mkdir(parents=True)
    # Valid multi-voice + SFX project
    (proj / "data" / "lines.json").write_text(json.dumps({
        "duration": 6.0,
        "lines": [
            {"start": 0.2, "end": 2.0, "speaker": "leo", "voice_id": "Puck"},
            {"start": 2.3, "end": 4.2, "speaker": "maya", "voice_id": "Kore"},
        ],
    }))
    (proj / "data" / "sfx_plan.json").write_text(json.dumps({
        "duration_s": 6.0,
        "all_licensed": True,
        "sfx_events": [{"asset_id": "footsteps_stone", "at_s": 0.12}],
    }))
    metrics = {}
    ok, issues = quality_check.check_voice_and_sfx_qa(proj, metrics_out=metrics)
    assert ok, issues
    assert metrics["distinct_voice_count"] == 2

    # Inject duplicate voice collision across Leo & Maya
    (proj / "data" / "lines.json").write_text(json.dumps({
        "duration": 6.0,
        "lines": [
            {"start": 0.2, "end": 2.0, "speaker": "leo", "voice_id": "Puck"},
            {"start": 2.3, "end": 4.2, "speaker": "maya", "voice_id": "Puck"},
        ],
    }))
    ok2, issues2 = quality_check.check_voice_and_sfx_qa(proj)
    assert not ok2
    assert any("collision" in i.lower() for i in issues2)


def test_dashboard_includes_voice_registry_and_providers(tmp_path: Path):
    hdir = tmp_path / "history"
    hdir.mkdir(parents=True)
    story_bible.get_or_create_story_bible("backpage", history_dir=hdir)
    vr = build_dashboard.collect_voice_registry_summary(hdir)
    vp = build_dashboard.collect_voice_providers_status(hdir)
    assert "backpage" in vr["by_channel"]
    assert len(vr["by_channel"]["backpage"]) >= 5
    assert "edge_tts" in vp["providers"]
    html_out = build_dashboard.render_dashboard_html({
        "generated_at": "2026-12-18T00:00:00Z",
        "overall_health": "HEALTHY",
        "channels": {},
        "jobs": {"jobs": []},
        "alerts": {"alerts": []},
        "costs": {},
        "voice_registry": vr,
        "voice_providers": vp,
        "render_telemetry": {},
    })
    assert "Persistent Character Voice Registry" in html_out
    assert "Leo Vance" in html_out
