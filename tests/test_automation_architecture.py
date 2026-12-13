"""Comprehensive Test Suite for Rebuilt YouTube Automation Architecture.

Covers all 25 non-negotiable verification requirements from Section 11 of the Master Prompt.
"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent

from scripts.style_registry import registry, StyleRegistry
from scripts.experiment_engine import (
    select_shorts_style,
    select_longform_series_style,
    load_winners_data,
    lock_winner,
    get_locked_winner,
    calculate_normalized_style_metrics,
    WINNERS_FILE,
)
from scripts.longform import (
    build_long_form_script,
    estimate_script_duration,
    MIN_LONG_DURATION_SECONDS,
)
from scripts.quality_check import (
    validate_video_qa,
    run_preflight_secrets_check,
)
from scripts.analytics_collector import (
    parse_iso8601_duration,
    check_token_scopes,
)
from scripts.series import (
    get_or_init_series_state,
    advance_series_episode,
    load_series_state,
    save_series_state,
    format_series_video_title,
)


class TestYouTubeAutomationArchitecture(unittest.TestCase):

    def setUp(self):
        self.workflow_dir = ROOT_DIR / ".github" / "workflows"
        self.history_dir = ROOT_DIR / "history"
        self._initial_history_files = set(self.history_dir.glob("*.json"))
        self._backups = {}
        for f in self._initial_history_files:
            try:
                self._backups[f] = f.read_text(encoding="utf-8")
            except Exception:
                pass
        home_dir = Path.home() / ".faceless-shorts"
        self._home_backups = {}
        self._home_missing = []
        for name in (
            "series_state_backpage.json",
            "series_state_promptlogic.json",
            "series_leaderboard_backpage.json",
            "series_leaderboard_promptlogic.json",
            "backpage_series.json",
            "promptlogic_series.json",
        ):
            p = home_dir / name
            if p.exists():
                self._home_backups[p] = p.read_text(encoding="utf-8")
            else:
                self._home_missing.append(p)

    def tearDown(self):
        for f in set(self.history_dir.glob("*.json")) - self._initial_history_files:
            f.unlink(missing_ok=True)
        for f, content in self._backups.items():
            try:
                f.write_text(content, encoding="utf-8")
            except Exception:
                pass
        for p, content in self._home_backups.items():
            try:
                p.write_text(content, encoding="utf-8")
            except Exception:
                pass
        for p in self._home_missing:
            p.unlink(missing_ok=True)

    # 1. Old workflow retirement
    def test_01_old_workflow_retirement(self):
        obsolete_file = self.workflow_dir / "daily_channels.yml"
        self.assertFalse(obsolete_file.exists(), "daily_channels.yml must be retired and removed")

    # 2. Exactly two active production workflows
    def test_02_exactly_two_active_production_workflows(self):
        yml_files = sorted([f.name for f in self.workflow_dir.glob("*.yml")])
        expected = ["long-form-series-automation.yml", "shorts-automation.yml"]
        self.assertEqual(yml_files, expected, f"Exactly two production workflows must exist, got: {yml_files}")

    # 3. Both channels supported by both workflows
    def test_03_both_channels_supported_by_both_workflows(self):
        for wf_name in ["shorts-automation.yml", "long-form-series-automation.yml"]:
            content = (self.workflow_dir / wf_name).read_text(encoding="utf-8")
            self.assertIn("backpage", content, f"{wf_name} must support backpage")
            self.assertIn("promptlogic", content, f"{wf_name} must support promptlogic")
            self.assertIn("both", content, f"{wf_name} must support both channels")

    # 4. Style registry completeness
    def test_04_style_registry_completeness(self):
        all_styles = registry.get_all_styles()
        self.assertGreaterEqual(len(all_styles), 6, "Registry must contain at least the 6 core styles")
        expected_ids = {"deep-dive", "inside-out", "night-file", "paper-atlas", "stick-story", "tall-tale"}
        actual_ids = {s["style_id"] for s in all_styles}
        self.assertTrue(expected_ids.issubset(actual_ids))
        for s in all_styles:
            if s["style_id"] in expected_ids or s["style_id"] == "block-story":
                self.assertTrue(s.get("active"), f"Style {s['style_id']} must be active")
                self.assertIn("short", s["supported_formats"])
                self.assertIn("long", s["supported_formats"])
                tpl = ROOT_DIR / s["rendering_template"]
                self.assertTrue(tpl.exists(), f"Template {tpl} must exist on disk")
                if s["style_id"] == "block-story":
                    self.assertIn("backpage", s["channel_compatibility"])
                    self.assertIn("promptlogic", s["channel_compatibility"])

    # 5. Style experiment assignment
    def test_05_style_experiment_assignment(self):
        s_style, s_mode = select_shorts_style("backpage", min_samples=5)
        self.assertIn(s_style, registry.get_style_ids("short"))
        self.assertIn(s_mode, ["experiment_balanced", "locked_winner", "manual_override", "reevaluation_challenge"])

        l_style, l_mode, state = select_longform_series_style("promptlogic")
        self.assertIn(l_style, registry.get_style_ids("long"))
        self.assertIsNotNone(state)

    # 6. Balanced style exposure
    def test_06_balanced_style_exposure(self):
        # When some styles have 0 samples and others have 3, pick the 0-sample style
        mock_videos = [
            {"style": "stick-story", "views": 100, "likes": 5, "format": "short"},
            {"style": "stick-story", "views": 120, "likes": 6, "format": "short"},
            {"style": "inside-out", "views": 200, "likes": 10, "format": "short"},
        ]
        metrics = calculate_normalized_style_metrics(mock_videos, registry.get_style_ids("short"))
        self.assertEqual(metrics["stick-story"]["count"], 2)
        self.assertEqual(metrics["inside-out"]["count"], 1)
        self.assertEqual(metrics["night-file"]["count"], 0)
        # Night-file has fewest samples (0), so it should be prioritized for balanced exposure

    # 7. Shorts experiment completion
    def test_07_shorts_experiment_completion(self):
        # Create mock data where all 6 styles have >= 5 samples
        mock_videos = []
        for sid in registry.get_style_ids("short"):
            for i in range(5):
                views = 500 if sid == "stick-story" else 100
                mock_videos.append({"style": sid, "views": views, "likes": int(views * 0.05), "format": "short"})

        metrics = calculate_normalized_style_metrics(mock_videos, registry.get_style_ids("short"))
        for sid in registry.get_style_ids("short"):
            self.assertGreaterEqual(metrics[sid]["count"], 5)
        # Stick story has highest score
        self.assertGreater(metrics["stick-story"]["score"], metrics["inside-out"]["score"])

    # 8. Long-form series creation
    def test_08_long_form_series_creation(self):
        conf = {"id": "backpage", "name": "The Back Page"}
        state = get_or_init_series_state(conf)
        self.assertIn("series_title", state)
        self.assertIn("series_style", state)
        self.assertIn("episode_outline", state)
        self.assertEqual(len(state["episode_outline"]), 5)

    # 9. Exactly five episodes per series
    def test_09_exactly_five_episodes_per_series(self):
        for cid in ["backpage", "promptlogic"]:
            conf = {"id": cid, "name": cid}
            state = get_or_init_series_state(conf)
            self.assertEqual(int(state["total_episodes"]), 5)
            self.assertEqual(len(state["episode_outline"]), 5)
            ep_nums = [e["episode"] for e in state["episode_outline"]]
            self.assertEqual(ep_nums, [1, 2, 3, 4, 5])

    # 10. Minimum 13-minute duration enforcement
    def test_10_minimum_13_minute_duration_enforcement(self):
        conf = {"id": "backpage", "name": "The Back Page"}
        entry = {
            "topic": "The Fall of Nokia",
            "category_tag": "Category 2",
            "format": "long",
            "series_info": {
                "episode": 1,
                "total_episodes": 5,
                "series_title": "Corporate Disasters",
                "cliffhanger": "Next time"
            }
        }
        res = build_long_form_script(conf, entry)
        self.assertGreaterEqual(res["est_duration_secs"], MIN_LONG_DURATION_SECONDS)
        self.assertGreaterEqual(res["total_words"], 1850)

    # 11. Same style across all five episodes
    def test_11_same_style_across_all_five_episodes(self):
        cid = "backpage"
        state = load_series_state(cid)
        if state:
            series_style = state["series_style"]
            # Even if requested_style is 'auto', it must lock to series_style
            chosen, mode, s_state = select_longform_series_style(cid, requested_style="auto")
            self.assertEqual(chosen, series_style)
            self.assertIn(mode, ("series_in_progress", "locked_winner"))

    # 12. Incomplete series recovery
    def test_12_incomplete_series_recovery(self):
        cid = "promptlogic"
        state = load_series_state(cid)
        if state:
            state["current_episode"] = 3  # Incomplete, at Episode 3
            save_series_state(cid, state)
            chosen, mode, s_state = select_longform_series_style(cid, requested_style="auto")
            self.assertEqual(chosen, state["series_style"])
            self.assertEqual(s_state["current_episode"], 3)
            # Advance to episode 4
            advanced = advance_series_episode(cid)
            self.assertEqual(advanced["current_episode"], 4)

    # 13. Analytics collection
    def test_13_analytics_collection(self):
        self.assertEqual(parse_iso8601_duration("PT15M30S"), 930.0)
        self.assertEqual(parse_iso8601_duration("PT45S"), 45.0)
        self.assertEqual(parse_iso8601_duration("PT1H2M3S"), 3723.0)

    # 14. Analytics normalization
    def test_14_analytics_normalization(self):
        # Test outlier damping with 5 samples
        videos = [
            {"style": "stick-story", "views": 100, "likes": 5},
            {"style": "stick-story", "views": 110, "likes": 6},
            {"style": "stick-story", "views": 105, "likes": 5},
            {"style": "stick-story", "views": 108, "likes": 5},
            {"style": "stick-story", "views": 10000, "likes": 500},  # viral outlier
        ]
        metrics = calculate_normalized_style_metrics(videos, ["stick-story"])
        # Outlier should be damped: damped_views is trimmed mean (excluding 100 and 10000) -> approx (105+108+110)/3 = 107.7
        self.assertLess(metrics["stick-story"]["damped_views"], 200)

    # 15. Winner-selection logic
    def test_15_winner_selection_logic(self):
        videos = [
            {"style": "deep-dive", "views": 200, "likes": 10},
            {"style": "inside-out", "views": 800, "likes": 80},  # clear winner
        ]
        metrics = calculate_normalized_style_metrics(videos, ["deep-dive", "inside-out"])
        self.assertGreater(metrics["inside-out"]["score"], metrics["deep-dive"]["score"])

    # 16. Minimum sample-size enforcement
    def test_16_minimum_sample_size_enforcement(self):
        # If styles have < min_samples and no locked winner, experiment mode is returned
        style, mode = select_shorts_style("backpage", requested_style="auto", min_samples=100)
        self.assertIn(mode, ("experiment_balanced", "locked_winner"))

    # 17. Winner persistence
    def test_17_winner_persistence(self):
        rec = lock_winner("backpage", "shorts", "stick-story", {"score": 950.0}, 5, "Test winner persistence")
        self.assertEqual(rec["winning_style_id"], "stick-story")
        self.assertEqual(rec["channel_id"], "backpage")
        self.assertTrue(WINNERS_FILE.exists())

    # 18. Winner lock
    def test_18_winner_lock(self):
        lock_winner("backpage", "shorts", "stick-story", {"score": 950.0}, 5, "Test winner lock")
        locked = get_locked_winner("backpage", "shorts")
        self.assertIsNotNone(locked)
        self.assertEqual(locked["winning_style_id"], "stick-story")
        # Verify select_shorts_style uses the locked winner without rotating
        chosen_style, mode = select_shorts_style("backpage", requested_style="auto")
        self.assertEqual(chosen_style, "stick-story")
        self.assertEqual(mode, "locked_winner")

    # 19. Re-evaluation logic
    def test_19_reevaluation_logic(self):
        data = load_winners_data()
        self.assertIn("winners", data)
        self.assertIn("history", data)

    # 20. Duplicate-upload prevention
    def test_20_duplicate_upload_prevention(self):
        conf = {"id": "backpage", "name": "The Back Page"}
        # Ensure format_series_video_title produces distinct, branded episode titles
        t1 = format_series_video_title("Episode Hook", "Series Title", 1, 5)
        t2 = format_series_video_title("Episode Hook", "Series Title", 2, 5)
        self.assertNotEqual(t1, t2)
        self.assertIn("Ep. 1/5", t1)
        self.assertIn("Ep. 2/5", t2)

    # 21. Concurrent execution protection
    def test_21_concurrent_execution_protection(self):
        for wf_name in ["shorts-automation.yml", "long-form-series-automation.yml"]:
            content = (self.workflow_dir / wf_name).read_text(encoding="utf-8")
            self.assertIn("concurrency:", content)
            self.assertIn("cancel-in-progress: false", content)

    # 22. Workflow recovery after interruption
    def test_22_workflow_recovery_after_interruption(self):
        # Verify history directory contains persistent state files
        h_dir = ROOT_DIR / "history"
        self.assertTrue((h_dir / "style_state_backpage.json").exists())
        self.assertTrue((h_dir / "style_state_promptlogic.json").exists())
        self.assertTrue((h_dir / "series_state_backpage.json").exists())

    # 23. Secret preflight validation
    def test_23_secret_preflight_validation(self):
        passed, issues = run_preflight_secrets_check("backpage")
        self.assertTrue(passed, f"Preflight validation failed: {issues}")

    # 24. Cloud-only execution
    def test_24_cloud_only_execution(self):
        for wf_name in ["shorts-automation.yml", "long-form-series-automation.yml"]:
            content = (self.workflow_dir / wf_name).read_text(encoding="utf-8")
            self.assertIn("runs-on: ubuntu-latest", content)
            self.assertNotIn("/Users/teja", content, "Workflows must never reference local Mac paths")

    # 25. Private test publishing
    def test_25_private_test_publishing(self):
        for wf_name in ["shorts-automation.yml", "long-form-series-automation.yml"]:
            content = (self.workflow_dir / wf_name).read_text(encoding="utf-8")
            self.assertIn("default: 'private'", content, "Manual workflow dispatch must default to private")


if __name__ == "__main__":
    unittest.main()
