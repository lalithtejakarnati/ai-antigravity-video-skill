"""End-to-end integration tests for upgraded run_pipeline + StoryBible + Remotion + QA + Scheduler."""
import json
import sys
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import job_store  # noqa: E402
import run_pipeline  # noqa: E402
import scheduler_worker  # noqa: E402
import story_bible  # noqa: E402


def test_verify_channel_auth_fails_closed_on_id_mismatch():
    """OAuth connected to the wrong Brand Channel ID must abort fail-closed."""
    fake_yt = MagicMock()
    fake_yt.channels.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": "UC_WRONG_CHANNEL_999",
                "snippet": {"title": "Wrong Channel", "customUrl": "@wrong"},
                "statistics": {},
            }
        ]
    }
    conf = {
        "id": "backpage",
        "name": "The Back Page",
        "handle": "@onthebackpage",
        "channel_id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
    }
    with patch.object(run_pipeline, "get_youtube_service", return_value=fake_yt):
        assert run_pipeline.verify_channel_auth(conf) is None


def test_headless_credentials_fail_fast_without_loopback_hang(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Missing refresh token in headless CI/worker fails immediately instead of 86400s loopback block."""
    monkeypatch.setenv("HEADLESS", "1")
    monkeypatch.setattr(run_pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(run_pipeline, "FH", tmp_path / "fh")
    secrets_p = tmp_path / "client_secrets.json"
    secrets_p.write_text('{"installed":{"client_id":"abc"}}', encoding="utf-8")
    monkeypatch.setattr(run_pipeline, "CLIENT_SECRETS_FILE", secrets_p)

    conf = {"id": "backpage", "name": "The Back Page", "token_path": "tokens/missing.json"}
    with pytest.raises(RuntimeError, match="Headless"):
        run_pipeline.get_channel_credentials(conf)


def test_series_mode_restores_popped_long_topic_on_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Failed --series build must restore popped [LONG] queue line rather than leaking topics."""
    q_dir = tmp_path / "topics"
    h_dir = tmp_path / "history"
    c_dir = tmp_path / "channels"
    q_dir.mkdir()
    h_dir.mkdir()
    c_dir.mkdir()

    q_file = q_dir / "backpage_queue.txt"
    q_file.write_text("[LONG] Category 4: Preserve Me On Series Failure\n", encoding="utf-8")
    (h_dir / "backpage_published.json").write_text("[]", encoding="utf-8")
    conf = {
        "id": "backpage",
        "name": "The Back Page",
        "handle": "@onthebackpage",
        "channel_id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
        "queue_path": "topics/backpage_queue.txt",
        "history_path": "history/backpage_published.json",
        "token_path": "tokens/token_backpage.json",
        "default_style": "block-story",
        "shorts_publish_utc": "11:45:00",
        "longform_publish_utc": "10:00:00",
    }
    (c_dir / "backpage.json").write_text(json.dumps(conf), encoding="utf-8")

    monkeypatch.setattr(run_pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(run_pipeline, "TOPICS_DIR", q_dir)
    monkeypatch.setattr(run_pipeline, "HISTORY_DIR", h_dir)
    monkeypatch.setattr(run_pipeline, "CHANNELS_DIR", c_dir)
    monkeypatch.setattr(run_pipeline, "run_preflight_secrets_check", lambda *_a, **_k: (True, []))
    monkeypatch.setattr(run_pipeline, "verify_channel_auth", lambda *_a, **_k: {"id": conf["channel_id"], "title": "The Back Page"})
    monkeypatch.setattr(run_pipeline, "check_budget_available", lambda *_a, **_k: (True, {}))
    monkeypatch.setattr(run_pipeline, "create_or_resume_job", lambda **_k: {"job_id": "job_test_1", "completed_stages": []})
    monkeypatch.setattr(run_pipeline, "mark_stage_done", lambda *_a, **_k: {})
    monkeypatch.setattr(run_pipeline, "mark_job_failed", lambda *_a, **_k: {})

    fake_series_state = {
        "series_number": 7,
        "series_title": "The Whispering Clocktower",
        "series_style": "block-story",
        "current_episode": 1,
        "total_episodes": 5,
        "series_playlist_id": None,
        "episode_outline": [
            {
                "episode": 1,
                "title": "The First Chime",
                "display_title": "The First Chime",
                "category_tag": "Category 4",
                "cliffhanger": "Shadows gather under Cedar Bridge.",
            }
        ],
    }
    with patch("scripts.series.get_or_init_series_state", return_value=fake_series_state), \
         patch.object(run_pipeline, "build_and_render_video", side_effect=RuntimeError("simulated crash")):
        out = run_pipeline.run_channel_pipeline("backpage", requested_format="long", series=True, sync_stats=False)

    assert out is None
    assert "[LONG] Category 4: Preserve Me On Series Failure" in q_file.read_text(encoding="utf-8")


def test_build_and_render_resumes_completed_stages_without_wiping_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """When resume_job holds completed early stages + artifacts on disk, pipeline resumes instead of rmtree."""
    fake_home = tmp_path / "home"
    proj_dir = fake_home / "faceless-shorts" / "backpage-resume-test-topic"
    (proj_dir / "data").mkdir(parents=True)
    (proj_dir / "renders").mkdir(parents=True)

    (proj_dir / "script.json").write_text(
        json.dumps({"channel": "backpage", "format": "short", "style": "block-story", "aspect": "9:16", "lines": [{"text": "In this town clocks pause.", "caps": "clocks *pause"}]}),
        encoding="utf-8",
    )
    (proj_dir / "data" / "pipeline_meta.json").write_text(
        json.dumps({"title": "Resume Test Topic #shorts", "description": "desc", "lines": [{"text": "In this town clocks pause.", "caps": "clocks *pause"}]}),
        encoding="utf-8",
    )
    (proj_dir / "data" / "narration.wav").write_bytes(b"RIFFdemo")
    (proj_dir / "data" / "lines.json").write_text(json.dumps({"duration": 35.0, "lines": []}), encoding="utf-8")
    (proj_dir / "data" / "words.json").write_text("[]", encoding="utf-8")
    (proj_dir / "data" / "cues.json").write_text("[]", encoding="utf-8")
    (proj_dir / "data" / "mix.wav").write_bytes(b"RIFFmix")

    out_mp4 = proj_dir / "renders" / "backpage-resume-test-topic.mp4"
    out_mp4.write_bytes(b"\x00" * 150_000)
    thumb_jpg = proj_dir / "renders" / "backpage-resume-test-topic_thumb.jpg"
    thumb_jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 2048)

    monkeypatch.setenv("HOME", str(fake_home))
    subprocess_calls = []

    def _spy_subproc(cmd, *a, **kw):
        subprocess_calls.append(cmd)
        return MagicMock(returncode=0)

    monkeypatch.setattr(run_pipeline.subprocess, "run", _spy_subproc)
    monkeypatch.setattr(run_pipeline, "mark_stage_done", lambda *_a, **_k: {})

    resume_job = {
        "job_id": "resume_job_1",
        "completed_stages": ["story_bible", "script", "continuity", "tts", "words", "mix", "render", "thumbnail"],
    }
    res = run_pipeline.build_and_render_video(
        {"id": "backpage", "name": "The Back Page", "voice": "en-US-ChristopherNeural", "default_style": "block-story"},
        {"topic": "Resume Test Topic", "format": "short", "aspect": "9:16"},
        style="block-story",
        job_id="resume_job_1",
        resume_job=resume_job,
    )

    assert subprocess_calls == []  # All stages cleanly skipped via checkpoint artifacts!
    assert res["mp4_path"] == out_mp4
    assert res["thumb_path"] == thumb_jpg


def test_qa_failure_blocks_upload_inside_run_channel_pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Broken rendered artifacts must be blocked by validate_video_qa before upload_to_youtube can execute."""
    monkeypatch.setattr(run_pipeline, "run_preflight_secrets_check", lambda *_a, **_k: (True, []))
    monkeypatch.setattr(run_pipeline, "verify_channel_auth", lambda *_a, **_k: {"id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ", "title": "The Back Page"})
    monkeypatch.setattr(run_pipeline, "check_budget_available", lambda *_a, **_k: (True, {}))
    monkeypatch.setattr(run_pipeline, "load_channel_config", lambda cid: {
        "id": cid, "name": "The Back Page", "handle": "@onthebackpage", "channel_id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
        "default_style": "block-story", "shorts_style": "block-story", "shorts_publish_utc": "11:45:00",
    })
    monkeypatch.setattr(run_pipeline, "select_topic_entry", lambda **_k: {"topic": "Broken Render Check", "format": "short", "aspect": "9:16"})
    monkeypatch.setattr(run_pipeline, "restore_topic_to_queue", lambda *_a, **_k: None)
    monkeypatch.setattr(run_pipeline, "_cleanup_build_dir", lambda *_a, **_k: None)
    monkeypatch.setattr(run_pipeline, "create_or_resume_job", lambda **_k: {"job_id": "qa_block_job", "completed_stages": []})
    failed_marks = []
    monkeypatch.setattr(run_pipeline, "mark_stage_done", lambda *_a, **_k: {})
    monkeypatch.setattr(run_pipeline, "mark_job_failed", lambda *a, **k: failed_marks.append(a))

    fake_mp4 = tmp_path / "broken.mp4"
    fake_mp4.write_bytes(b"not-a-valid-mp4")
    monkeypatch.setattr(run_pipeline, "build_and_render_video", lambda *_a, **_k: {
        "mp4_path": fake_mp4,
        "thumb_path": None,
        "title": "Story 1 Test #shorts",
        "description": "d",
        "est_duration_secs": 40.0,
        "topic": "Broken Render Check",
        "category_tag": "Category 4",
        "format": "short",
        "aspect": "9:16",
        "style": "block-story",
        "proj_dir": tmp_path,
        "lines": [{"text": "Story 1 begins."}],
    })
    upload_spy = MagicMock()
    monkeypatch.setattr(run_pipeline, "upload_to_youtube", upload_spy)

    out = run_pipeline.run_channel_pipeline("backpage", requested_format="short", sync_stats=False)
    assert out is None
    assert upload_spy.call_count == 0
    assert any(call[0] == "qa_block_job" and call[1] == "qa" for call in failed_marks)


def test_scheduler_http_dashboard_server_endpoints(tmp_path: Path):
    """Scheduler control-center HTTP server serves dashboard HTML, /api/health, and /api/status."""
    dash_dir = tmp_path / "dashboard"
    hist_dir = tmp_path / "history"
    dash_dir.mkdir()
    hist_dir.mkdir()
    (dash_dir / "index.html").write_text("<html><body><h1>Control Center</h1></body></html>", encoding="utf-8")
    (dash_dir / "status.json").write_text(json.dumps({"channels": [{"id": "backpage"}], "ok": True}), encoding="utf-8")
    (hist_dir / "worker_health.json").write_text(json.dumps({"status": "healthy"}), encoding="utf-8")
    (hist_dir / "jobs_state.json").write_text(json.dumps({"jobs": {}}), encoding="utf-8")

    srv = scheduler_worker.create_http_server(
        host="127.0.0.1",
        port=0,
        dashboard_dir=dash_dir,
        history_dir=hist_dir,
    )
    import threading
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        port = srv.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            health = json.loads(r.read().decode("utf-8"))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5) as r:
            status = json.loads(r.read().decode("utf-8"))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            html = r.read().decode("utf-8")
        assert health["status"] == "healthy"
        assert status["ok"] is True
        assert "Control Center" in html
    finally:
        srv.shutdown()
        srv.server_close()
