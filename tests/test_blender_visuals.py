"""Tests for scripts/blender_visuals.py -- subprocess is always mocked."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import blender_visuals as bv  # noqa: E402


def _completed(returncode=0):
    result = mock.Mock()
    result.returncode = returncode
    return result


class BlenderVisualsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name) / "proj"
        (self.project / "data").mkdir(parents=True)
        # Fake blox-kit inside the project so kit discovery succeeds anywhere.
        fake_kit = self.project / "blox-kit"
        fake_kit.mkdir()
        (fake_kit / "run.py").write_text("# fake kit\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _write_script(self, lines):
        (self.project / "script.json").write_text(
            json.dumps({"lines": lines}), encoding="utf-8"
        )

    def _write_timings(self, lines, duration=9.0):
        (self.project / "data" / "lines.json").write_text(
            json.dumps({"duration": duration, "lines": lines}), encoding="utf-8"
        )

    def _default_lines(self):
        return [
            {"text": "In this town nobody runs.", "caps": "No *RUNNING | this *town"},
            {"text": "Suddenly the alarms flash red across the street.", "caps": "*ALARMS | street"},
            {"text": "Leo takes one final step outside.", "caps": "One *STEP"},
        ]

    def _render_ok(self, create_frames=True, **kwargs):
        """Run render_project with blender found and subprocess mocked to succeed."""
        created = {}

        def fake_run(cmd, env=None, check=False, timeout=None):
            if cmd and cmd[0] == "ffmpeg":
                Path(cmd[-1]).write_bytes(b"fake-mp4")
                return _completed(0)
            created["cmd"] = cmd
            created["env"] = env
            if create_frames:
                # Simulate kit rendering <staged>/frames/00000.jpg...
                staged = Path(cmd[2])
                duration = float(json.loads((staged / "timed.json").read_text())["dur"])
                frame_count = int(duration * 30) + (1 if duration * 30 != int(duration * 30) else 0)
                frames = staged / "frames"
                frames.mkdir(parents=True, exist_ok=True)
                for i in range(frame_count):
                    (frames / f"{i:05d}.jpg").write_bytes(b"fake-jpg")
            return _completed(0)

        with mock.patch.object(bv.shutil, "which", return_value="/fake/blender"), mock.patch.object(
            bv.subprocess, "run", side_effect=fake_run
        ) as run_mock:
            result = bv.render_project(self.project, **kwargs)
        created["run_mock"] = run_mock
        return result, created

    # -- short vs long command -------------------------------------------

    def test_short_command_resolution_fps_engine(self):
        self._write_script(self._default_lines())
        result, created = self._render_ok(is_long=False, blender_bin="blender")

        cmd = created["cmd"]
        self.assertEqual(cmd[0], sys.executable)
        self.assertNotIn("-b", cmd)
        self.assertNotIn("--python", cmd)
        self.assertTrue(cmd[1].endswith("blox-kit/run.py"))
        self.assertTrue(cmd[2].endswith("blender_project"))
        for stage in ("shots", "voice", "compile", "render"):
            self.assertIn(stage, cmd)
        self.assertNotIn("post", cmd)  # pipeline owns final mix/captions

        env = created["env"]
        self.assertEqual(env["BLOX_WIDTH"], "1080")
        self.assertEqual(env["BLOX_HEIGHT"], "1920")
        self.assertEqual(env["BLOX_FPS"], "30")
        self.assertEqual(env["BLOX_ENGINE"], "BLENDER_EEVEE_NEXT")
        self.assertEqual(env["BLENDER"], "/fake/blender")

        self.assertEqual(result, self.project / "renders" / "blender_visuals.mp4")
        self.assertTrue(result.is_file())

        plan = json.loads((self.project / "data" / "render_plan.json").read_text())
        self.assertEqual((plan["width"], plan["height"], plan["fps"]), (1080, 1920, 30))
        self.assertEqual(plan["engine"], "BLENDER_EEVEE_NEXT")
        self.assertEqual(plan["status"], "rendered")

    def test_long_command_resolution_and_env_engine(self):
        self._write_script(self._default_lines())
        with mock.patch.dict(bv.os.environ, {"BLOX_ENGINE": "BLENDER_WORKBENCH"}):
            _result, created = self._render_ok(is_long=True, blender_bin="blender")

        env = created["env"]
        self.assertEqual(env["BLOX_WIDTH"], "1920")
        self.assertEqual(env["BLOX_HEIGHT"], "1080")
        self.assertEqual(env["BLOX_FPS"], "30")
        self.assertEqual(env["BLOX_ENGINE"], "BLENDER_WORKBENCH")

        manifest = json.loads((self.project / "data" / "blender_scenes.json").read_text())
        self.assertEqual((manifest["width"], manifest["height"], manifest["fps"]), (1920, 1080, 30))
        self.assertTrue(manifest["is_long"])

    def test_engine_param_overrides_env(self):
        self._write_script(self._default_lines())
        with mock.patch.dict(bv.os.environ, {"BLOX_ENGINE": "BLENDER_WORKBENCH"}):
            _result, created = self._render_ok(
                is_long=False, engine="BLENDER_EEVEE_NEXT", blender_bin="blender"
            )
        self.assertEqual(created["env"]["BLOX_ENGINE"], "BLENDER_EEVEE_NEXT")

    def test_engine_fallback_retries_with_workbench(self):
        self._write_script(self._default_lines())
        calls = []

        def flaky_run(cmd, env=None, check=False, timeout=None):
            if cmd and cmd[0] == "ffmpeg":
                Path(cmd[-1]).write_bytes(b"fake-mp4")
                return _completed(0)
            calls.append(env["BLOX_ENGINE"])
            if len(calls) == 1:
                return _completed(1)
            staged = Path(cmd[2])
            duration = float(json.loads((staged / "timed.json").read_text())["dur"])
            frame_count = int(duration * 30) + (1 if duration * 30 != int(duration * 30) else 0)
            frames = staged / "frames"
            frames.mkdir(parents=True, exist_ok=True)
            for i in range(frame_count):
                (frames / f"{i:05d}.jpg").write_bytes(b"fake-jpg")
            return _completed(0)

        with mock.patch.object(bv.shutil, "which", return_value="/fake/blender"), mock.patch.object(
            bv.subprocess, "run", side_effect=flaky_run
        ):
            result = bv.render_project(self.project, blender_bin="blender", strict=False)

        self.assertEqual(calls, ["BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"])
        self.assertEqual(result.name, "blender_visuals.mp4")
        plan = json.loads((self.project / "data" / "render_plan.json").read_text())
        self.assertEqual(plan["attempts"][0]["returncode"], 1)
        self.assertEqual(plan["attempts"][1]["engine"], "BLENDER_WORKBENCH")

    # -- dry run ----------------------------------------------------------

    def test_dry_run_writes_manifest_and_plan_without_subprocess(self):
        self._write_script(self._default_lines())
        with mock.patch.object(bv.subprocess, "run") as run_mock, mock.patch.object(
            bv.shutil, "which", return_value="/fake/blender"
        ):
            with self.assertWarns(UserWarning):
                result = bv.render_project(self.project, dry_run=True)

        run_mock.assert_not_called()
        self.assertEqual(result, self.project / "renders" / "blender_visuals.mp4")
        self.assertFalse(result.exists())  # dry run renders nothing

        manifest_path = self.project / "data" / "blender_scenes.json"
        plan_path = self.project / "data" / "render_plan.json"
        self.assertTrue(manifest_path.is_file())
        self.assertTrue(plan_path.is_file())

        plan = json.loads(plan_path.read_text())
        self.assertEqual(plan["status"], "planned")
        self.assertEqual(plan["reason"], "dry_run")
        self.assertEqual(plan["command"][0], sys.executable)
        self.assertTrue(plan["command"][1].endswith("blox-kit/run.py"))
        self.assertNotIn("--python", plan["command"])
        self.assertEqual(plan["env"]["BLENDER"], "/fake/blender")
        self.assertEqual(plan["env"]["BLOX_ENGINE"], "BLENDER_EEVEE_NEXT")

    # -- missing blender fallback -----------------------------------------

    def test_missing_blender_fallback_returns_path_without_raising(self):
        self._write_script(self._default_lines())
        with mock.patch.object(bv.shutil, "which", return_value=None), mock.patch.object(
            bv.subprocess, "run"
        ) as run_mock:
            with self.assertWarns(UserWarning):
                result = bv.render_project(self.project, blender_bin="blender", strict=False)

        run_mock.assert_not_called()
        self.assertTrue(str(result).endswith("blender_visuals.mp4"))
        plan = json.loads((self.project / "data" / "render_plan.json").read_text())
        self.assertIn("blender binary not found", plan["reason"])

    def test_missing_blender_strict_raises(self):
        self._write_script(self._default_lines())
        with mock.patch.object(bv.shutil, "which", return_value=None), mock.patch.object(
            bv.subprocess, "run"
        ):
            with self.assertRaises(RuntimeError):
                bv.render_project(self.project, blender_bin="blender", strict=True)
        # Manifest/plan are still written before raising.
        self.assertTrue((self.project / "data" / "blender_scenes.json").is_file())
        self.assertTrue((self.project / "data" / "render_plan.json").is_file())

    # -- manifest from fixture lines.json ---------------------------------

    def test_manifest_from_lines_json_timings(self):
        lines = self._default_lines()
        self._write_script(lines)
        self._write_timings(
            [
                {"i": 0, "text": lines[0]["text"], "start": 0.0, "end": 2.0, "expr": "hook"},
                {"i": 1, "text": lines[1]["text"], "start": 2.0, "end": 5.5, "expr": "twist"},
                {"i": 2, "text": lines[2]["text"], "start": 5.5, "end": 7.0, "expr": "casual"},
            ],
            duration=7.0,
        )
        with self.assertWarns(UserWarning):  # dry-run path also exercises manifest
            bv.render_project(self.project, dry_run=True)

        manifest = json.loads((self.project / "data" / "blender_scenes.json").read_text())
        scenes = manifest["scenes"]
        self.assertEqual(len(scenes), 3)
        self.assertEqual([s["duration"] for s in scenes], [2.0, 3.5, 1.5])
        self.assertEqual([s["duration_source"] for s in scenes], ["lines.json"] * 3)
        self.assertEqual([s["expression"] for s in scenes], ["hook", "twist", "casual"])
        self.assertTrue(scenes[0]["camera"]["close_on_face"])   # hook
        self.assertTrue(scenes[1]["camera"]["close_on_face"])   # twist
        self.assertFalse(scenes[2]["camera"]["close_on_face"])  # casual
        self.assertEqual(scenes[0]["caps"], "No *RUNNING | this *town")
        self.assertEqual(scenes[0]["cap_hints"], ["No *RUNNING", "this *town"])
        self.assertEqual(scenes[0]["place"], "Park")  # "town" no longer forces Street (recycled sign)
        self.assertEqual(manifest["total_duration"], 7.0)

    def test_manifest_fallback_duration_clamped_without_timings(self):
        self._write_script(
            [
                {"text": "Short line.", "caps": "SHORT"},
                {"text": " ".join(["word"] * 40), "caps": "LONG"},
            ]
        )
        manifest = bv.build_scenes(self.project, is_long=False)
        scenes = manifest["scenes"]
        for scene in scenes:
            self.assertGreaterEqual(scene["duration"], 1.5)
            self.assertLessEqual(scene["duration"], 2.5)
            self.assertEqual(scene["duration_source"], "fallback_clamped_1.5_2.5s")
        self.assertEqual(scenes[0]["duration"], 1.5)
        self.assertEqual(scenes[1]["duration"], 2.5)
        self.assertEqual(scenes[0]["expression"], "hook")
        self.assertTrue(scenes[0]["close_on_face"])

    def test_staged_blox_project_has_timed_spec(self):
        self._write_script(self._default_lines())
        manifest = bv.build_scenes(self.project)
        staged = bv.stage_blox_project(self.project, manifest)
        spec = json.loads((staged / "timed.json").read_text())
        self.assertEqual(len(spec["shots"]), 3)
        self.assertEqual(spec["shots"][0]["cam"], "mcu")  # hook -> medium close-up (cu crops)
        self.assertEqual(spec["shots"][0]["subject"], "Lead")
        self.assertTrue((staged / "shots.py").is_file())
        self.assertTrue((staged / "words.json").is_file())


    def test_resolution_env_override(self):
        with mock.patch.dict(bv.os.environ, {"BLOX_WIDTH": "1280", "BLOX_HEIGHT": "720"}):
            self.assertEqual(bv._resolution(is_long=True), (1280, 720))
        with mock.patch.dict(bv.os.environ, {"BLOX_WIDTH": "bogus", "BLOX_HEIGHT": "720"}):
            self.assertEqual(bv._resolution(is_long=True), (1920, 1080))

    def test_fps_env_override(self):
        self._write_script(self._default_lines())
        with mock.patch.dict(bv.os.environ, {"BLOX_FPS": "15"}):
            manifest = bv.build_scenes(self.project, is_long=True)
        self.assertEqual(manifest["fps"], 15)
        self.assertEqual(bv._expected_frame_count(manifest), int(manifest["total_duration"] * 15 + 0.999) if manifest["total_duration"] * 15 != int(manifest["total_duration"] * 15) else int(manifest["total_duration"] * 15))

    def test_render_timeout_stops_attempts_and_falls_back(self):
        self._write_script(self._default_lines())

        def timeout_run(cmd, env=None, check=False, timeout=None):
            raise subprocess.TimeoutExpired(cmd, timeout)

        with mock.patch.dict(bv.os.environ, {"BLOX_RENDER_TIMEOUT_SECONDS": "5"}), mock.patch.object(
            bv.shutil, "which", return_value="/fake/blender"
        ), mock.patch.object(bv.subprocess, "run", side_effect=timeout_run) as run_mock:
            result = bv.render_project(self.project, blender_bin="blender", strict=False)

        self.assertEqual(run_mock.call_count, 1)  # no fallback-engine retry after timeout
        self.assertFalse(result.exists())
        plan = json.loads((self.project / "data" / "render_plan.json").read_text())
        self.assertEqual(plan["status"], "failed")
        self.assertEqual(len(plan["attempts"]), 1)
        self.assertEqual(plan["attempts"][0]["returncode"], -9)
        self.assertEqual(plan["attempts"][0]["timeout_seconds"], 5)

    def test_incomplete_frames_fail_encode(self):
        self._write_script(self._default_lines())
        result, _created = self._render_ok(create_frames=False, blender_bin="blender")
        self.assertFalse(result.exists())
        plan = json.loads((self.project / "data" / "render_plan.json").read_text())
        self.assertEqual(plan["status"], "failed")
        self.assertIn("incomplete blox frames", plan["encode_error"])

    def test_staged_words_converted_to_blox_triples(self):
        self._write_script(self._default_lines())
        (self.project / "data" / "words.json").write_text(
            json.dumps([
                {"w": "In", "line": 0, "s": 0.1, "e": 0.3},
                {"w": "town", "line": 0, "s": 0.3, "e": 0.6},
            ])
        )
        manifest = bv.build_scenes(self.project)
        staged = bv.stage_blox_project(self.project, manifest)
        words = json.loads((staged / "words.json").read_text())
        self.assertEqual(words, [["In", 0.1, 0.3], ["town", 0.3, 0.6]])


    def test_anim_mood_and_place_rotation(self):
        self.assertEqual(bv._anim_for("Leo sprints down the street.", "", "casual"), "run")
        self.assertEqual(bv._anim_for("Suddenly everyone gasps.", "", "casual"), "shock")
        self.assertEqual(bv._anim_for("Anything.", "", "twist"), "shock")
        self.assertEqual(bv._anim_for("Anything.", "", "panic"), "scared")
        self.assertEqual(bv._mood_for("Walking home at midnight in the dark.", ""), "night")
        self.assertEqual(bv._mood_for("A calm morning.", ""), "sunny")
        places = {bv._infer_place("blah blah", "", i) for i in range(5)}
        self.assertGreater(len(places), 2)  # not always Street

    def test_blox_spec_dynamic_actor(self):
        self._write_script([
            {"text": "In this town Leo walks to school.", "caps": "Leo *WALKS"},
            {"text": "Suddenly the bell rings and everyone sprints!", "caps": "*SPRINT | bell"},
        ])
        manifest = bv.build_scenes(self.project)
        spec = bv._blox_spec(manifest)
        a0 = spec["shots"][0]["actors"][0]
        self.assertEqual(a0["anim"], "walk")
        self.assertIn("walkTo", a0)
        a1 = spec["shots"][1]["actors"][0]
        self.assertEqual(a1["anim"], "shock")
        self.assertNotEqual(a0["at"], a1["at"])

    def test_blox_spec_rich_cast_reactions_fx_and_clash_spacing(self):
        (self.project / "script.json").write_text(
            json.dumps({
                "channel": "promptlogic",
                "lines": [
                    {"text": "In this world nobody speaks near grandma.", "caps": "*WORLD | *GRANDMA"},
                    {"text": "Wait lightning strikes and Maya gasps beside the principal!", "caps": "*LIGHTNING | *MAYA"},
                    {"text": "Everyone signs a secret rule at the bathroom mirror.", "caps": "*MIRROR | *RULE"},
                ],
            }),
            encoding="utf-8",
        )
        manifest = bv.build_scenes(self.project)
        spec = bv._blox_spec(manifest)
        self.assertIn("Grandma", spec["cast"])
        self.assertIn("Maya", spec["cast"])
        self.assertIn("Principal", spec["cast"])
        self.assertEqual(spec["cast"]["Lead"]["hair"], "cap")

        s1 = spec["shots"][1]
        self.assertEqual(s1["move"], "crash_in")
        self.assertTrue(s1.get("flash"))
        self.assertIn("faceAt", s1["actors"][0])
        self.assertIn("animAt", s1["actors"][0])
        self.assertEqual(len(s1["actors"]), 2)
        dx = abs(s1["actors"][0]["at"][0] - s1["actors"][1]["at"][0])
        self.assertGreaterEqual(dx, 2.8)
        self.assertEqual(spec["shots"][2]["set"], "Bathroom")


if __name__ == "__main__":
    unittest.main()
