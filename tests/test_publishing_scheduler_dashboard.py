"""Tests for hardened YouTube publishing, live publication verification,
analytics/experimentation, autonomous cloud scheduler worker, operational dashboard,
Docker deployment, and GitHub Actions workflows.

All filesystem mutations run strictly inside pytest's tmp_path.
"""
from __future__ import annotations

import json
import os
import stat
import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml
from googleapiclient.errors import HttpError

ROOT_DIR = Path(__file__).resolve().parent.parent


def _fake_http_error(status: int, reason: str = "error") -> HttpError:
    resp = MagicMock()
    resp.status = status
    resp.reason = reason
    return HttpError(resp=resp, content=json.dumps({"error": {"message": reason}}).encode("utf-8"))


# ---------------------------------------------------------------------------
# 1. Channel Configs
# ---------------------------------------------------------------------------

def test_channel_configs_kids_flag_and_cohesive_promptlogic():
    bp = json.loads((ROOT_DIR / "channels" / "backpage.json").read_text(encoding="utf-8"))
    pl = json.loads((ROOT_DIR / "channels" / "promptlogic.json").read_text(encoding="utf-8"))

    assert bp.get("self_declared_made_for_kids") is False
    assert pl.get("self_declared_made_for_kids") is False

    # Required preserved fields
    for key in (
        "id", "channel_id", "handle", "token_path", "queue_path", "history_path",
        "shorts_publish_utc", "longform_publish_utc", "supported_styles", "locked_style",
    ):
        assert key in pl and pl[key]

    assert pl.get("story_universe")
    assert pl.get("audience")
    vs = pl.get("visual_style", {})
    assert vs.get("theme") == "colorful-daylight"
    colors = vs.get("colors", {})
    assert colors.get("accent") == "#2563EB"
    assert colors.get("mint") == "#10B981"
    assert colors.get("amber") == "#F59E0B"
    assert "no neon" in vs.get("rules", ["", ""])[1].lower()


# ---------------------------------------------------------------------------
# 2. Hardened scripts/upload_youtube.py
# ---------------------------------------------------------------------------

def _setup_isolated_channels(tmp_path: Path) -> Path:
    cdir = tmp_path / "channels"
    cdir.mkdir(parents=True, exist_ok=True)
    for name in ("backpage.json", "promptlogic.json"):
        (cdir / name).write_text((ROOT_DIR / "channels" / name).read_text(encoding="utf-8"), encoding="utf-8")
    return cdir


def test_upload_fail_closed_on_channel_id_mismatch(tmp_path: Path):
    from scripts import upload_youtube as uy

    cdir = _setup_isolated_channels(tmp_path)
    video_file = tmp_path / "clip.mp4"
    video_file.write_bytes(b"fake-mp4-data-001")

    mock_yt = MagicMock()
    mock_yt.channels.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "UC_WRONG_CHANNEL_999", "snippet": {"title": "Wrong Channel", "customUrl": "@wrong"}}]
    }

    with patch.object(uy, "get_youtube_service", return_value=mock_yt):
        with pytest.raises(ValueError, match="Channel ID mismatch"):
            uy.upload_video(
                video_path=str(video_file),
                title="Test Video",
                channel="backpage",
                custom_fh=tmp_path,
                channels_dir=cdir,
                root_dir=tmp_path,
            )

    mock_yt.videos.return_value.insert.assert_not_called()


def test_upload_headless_fail_fast_and_0600_token_permissions(tmp_path: Path, monkeypatch):
    from scripts import upload_youtube as uy

    cdir = _setup_isolated_channels(tmp_path)
    tokens_dir = tmp_path / "tokens"
    tokens_dir.mkdir(parents=True, exist_ok=True)
    (tmp_path / "client_secrets.json").write_text('{"installed":{"client_id":"cid","client_secret":"cs"}}', encoding="utf-8")

    # Case A: Headless fail-fast when token missing refresh_token
    bad_tok = tokens_dir / "token_promptlogic.json"
    bad_tok.write_text(json.dumps({"token": "expired", "expiry": "2020-01-01T00:00:00Z"}), encoding="utf-8")
    monkeypatch.setenv("HEADLESS", "1")
    with patch.object(uy, "run_robust_auth_flow") as mock_flow:
        with pytest.raises(RuntimeError, match="Headless/CI fail-fast"):
            uy.get_credentials("promptlogic", custom_fh=tmp_path, channels_dir=cdir)
        mock_flow.assert_not_called()

    # Case B: Refresh succeeds and writes token file with strict 0o600 mode
    good_tok = tokens_dir / "token_promptlogic.json"
    good_tok.write_text(
        json.dumps({
            "token": "old",
            "refresh_token": "ref-placeholder",
            "client_id": "cid",
            "client_secret": "cs",
            "scopes": uy.RECOMMENDED_SCOPES,
            "expiry": "2020-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )
    os.chmod(good_tok, 0o644)

    mock_creds = MagicMock()
    mock_creds.valid = False
    mock_creds.expired = True
    mock_creds.refresh_token = "ref-placeholder"
    mock_creds.to_json.return_value = json.dumps({"token": "new", "refresh_token": "ref-placeholder"})

    with patch("scripts.upload_youtube.Credentials.from_authorized_user_file", return_value=mock_creds):
        creds = uy.get_credentials("promptlogic", custom_fh=tmp_path, channels_dir=cdir)
        assert creds is mock_creds
        assert stat.S_IMODE(good_tok.stat().st_mode) == 0o600


def test_upload_made_for_kids_401_recovery_and_error_surfacing(tmp_path: Path):
    from scripts import upload_youtube as uy

    cdir = _setup_isolated_channels(tmp_path)
    tokens_dir = tmp_path / "tokens"
    tokens_dir.mkdir(parents=True, exist_ok=True)
    tok_file = tokens_dir / "token_promptlogic.json"
    tok_file.write_text(
        json.dumps({
            "token": "t",
            "refresh_token": "r",
            "client_id": "cid",
            "client_secret": "cs",
            "scopes": uy.SCOPES,  # intentionally lacks force-ssl
        }),
        encoding="utf-8",
    )

    video_file = tmp_path / "sample.mp4"
    video_file.write_bytes(b"mp4-payload-123")
    thumb_file = tmp_path / "thumb.jpg"
    thumb_file.write_bytes(b"jpg-payload-123")

    captured_bodies = []

    def _make_yt(fail_401_once: bool):
        yt = MagicMock()
        yt.channels.return_value.list.return_value.execute.return_value = {
            "items": [{
                "id": "UCeUHOazenFjyyNgOvVq91ng",
                "snippet": {"title": "Practical Tech & Career Lab", "customUrl": "@promptlogiclab"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UUeUHOazen"}},
            }]
        }
        yt.playlistItems.return_value.list.return_value.execute.return_value = {"items": []}

        def _insert(part=None, body=None, media_body=None):
            captured_bodies.append(body)
            req = MagicMock()
            if fail_401_once:
                req.next_chunk.side_effect = [_fake_http_error(401, "Unauthorized")]
            else:
                req.next_chunk.side_effect = [_fake_http_error(503, "Backend Error"), (None, {"id": "VID_OK_01"})]
            return req

        yt.videos.return_value.insert.side_effect = _insert
        yt.thumbnails.return_value.set.return_value.execute.side_effect = RuntimeError("Not phone verified")
        return yt

    yt_initial = _make_yt(fail_401_once=True)
    yt_refreshed = _make_yt(fail_401_once=False)

    with patch.object(uy, "get_youtube_service", return_value=yt_initial), \
         patch.object(uy, "_refresh_service_on_401", return_value=yt_refreshed) as mock_401, \
         patch("scripts.upload_youtube.time.sleep", return_value=None):
        res = uy.upload_video(
            video_path=str(video_file),
            title="Configurable Kids Test",
            channel="promptlogic",
            thumbnail_path=str(thumb_file),
            series_title="Test Series",
            episode=1,
            made_for_kids=True,
            custom_fh=tmp_path,
            channels_dir=cdir,
            root_dir=tmp_path,
        )

    mock_401.assert_called_once()
    assert res["video_id"] == "VID_OK_01"
    assert res["made_for_kids"] is True
    assert captured_bodies[0]["status"]["selfDeclaredMadeForKids"] is True
    assert res["thumbnail_uploaded"] is False
    assert "Not phone verified" in res["thumbnail_error"]
    assert res["playlist_id"] is None
    assert "youtube.force-ssl" in res["playlist_error"]
    assert res["scope_status"]["has_force_ssl"] is False


def test_upload_duplicate_detection_sha256_and_api(tmp_path: Path):
    from scripts import upload_youtube as uy

    cdir = _setup_isolated_channels(tmp_path)
    video_a = tmp_path / "video_a.mp4"
    video_a.write_bytes(b"identical-bytes-for-sha256-test")

    mock_yt = MagicMock()
    mock_yt.channels.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
            "snippet": {"title": "The Back Page", "customUrl": "@onthebackpage"},
            "contentDetails": {"relatedPlaylists": {"uploads": "UUnNlqx4"}},
        }]
    }
    mock_yt.playlistItems.return_value.list.return_value.execute.return_value = {"items": []}
    mock_req = MagicMock()
    mock_req.next_chunk.return_value = (None, {"id": "VID_FIRST"})
    mock_yt.videos.return_value.insert.return_value = mock_req

    with patch.object(uy, "get_youtube_service", return_value=mock_yt):
        res = uy.upload_video(
            video_path=str(video_a),
            title="Rule One",
            channel="backpage",
            publish_at="2026-12-18T11:45:00Z",
            custom_fh=tmp_path,
            channels_dir=cdir,
            root_dir=tmp_path,
        )
    assert res["video_id"] == "VID_FIRST"
    assert res["made_for_kids"] is False

    # 1. Local SHA-256 duplicate block
    with patch.object(uy, "get_youtube_service", return_value=mock_yt):
        with pytest.raises(ValueError, match="Duplicate upload detected"):
            uy.upload_video(
                video_path=str(video_a),
                title="Different Title Same Bytes",
                channel="backpage",
                custom_fh=tmp_path,
                channels_dir=cdir,
                root_dir=tmp_path,
            )

    # 2. Remote YouTube API duplicate block (different bytes, same title + publishAt)
    video_b = tmp_path / "video_b.mp4"
    video_b.write_bytes(b"re-encoded-different-bytes")
    mock_yt.playlistItems.return_value.list.return_value.execute.return_value = {
        "items": [{"snippet": {"title": "Rule One", "resourceId": {"videoId": "VID_FIRST"}}}]
    }
    mock_yt.videos.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "VID_FIRST",
            "snippet": {"title": "Rule One", "publishedAt": "2026-12-18T03:00:00Z"},
            "status": {"publishAt": "2026-12-18T11:45:00Z"},
        }]
    }

    with patch.object(uy, "get_youtube_service", return_value=mock_yt):
        with pytest.raises(ValueError, match="Duplicate upload detected"):
            uy.upload_video(
                video_path=str(video_b),
                title="Rule One",
                channel="backpage",
                publish_at="2026-12-18T11:45:00Z",
                custom_fh=tmp_path,
                channels_dir=cdir,
                root_dir=tmp_path,
            )


# ---------------------------------------------------------------------------
# 3. Live Publication Verifier
# ---------------------------------------------------------------------------

def test_publication_verifier_overdue_stuck_private_remediation_and_never_false_public(tmp_path: Path):
    from scripts import publication_verifier as pv

    hdir = tmp_path / "history"
    hdir.mkdir(parents=True, exist_ok=True)
    alerts_file = hdir / "alerts.json"
    now = datetime(2026, 12, 17, 12, 30, 0, tzinfo=timezone.utc)

    records = [
        {
            "video_id": "VID_LIVE",
            "title": "Live Video",
            "publish_at": "2026-12-17T10:00:00Z",
            "published_at": "2026-12-17T06:00:00Z",
            "privacy": "private",
        },
        {
            "video_id": "VID_WAIT",
            "title": "Future Scheduled Video",
            "publish_at": "2026-12-17T17:00:00Z",
            "published_at": "2026-12-17T10:00:00Z",
            "privacy": "private",
        },
        {
            "video_id": "VID_STUCK",
            "title": "Stuck Overdue Private Video",
            "publish_at": "2026-12-17T11:45:00Z",  # 45m overdue > 10m grace
            "published_at": "2026-12-17T08:00:00Z",
            "privacy": "private",
        },
        {
            "video_id": "VID_FAIL",
            "title": "Failed Processing Video",
            "publish_at": "2026-12-17T11:00:00Z",
            "published_at": "2026-12-17T08:00:00Z",
            "privacy": "private",
        },
    ]
    (hdir / "backpage_published.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Pass 1: without force-ssl scope -> STUCK_PRIVATE must alert, NEVER falsely claim public
    mock_yt = MagicMock()
    mock_yt.videos.return_value.list.return_value.execute.return_value = {
        "items": [
            {"id": "VID_LIVE", "status": {"privacyStatus": "public", "uploadStatus": "processed"}, "processingDetails": {"processingStatus": "succeeded"}, "snippet": {}},
            {"id": "VID_WAIT", "status": {"privacyStatus": "private", "uploadStatus": "processed", "publishAt": "2026-12-17T17:00:00Z"}, "processingDetails": {"processingStatus": "succeeded"}, "snippet": {}},
            {"id": "VID_STUCK", "status": {"privacyStatus": "private", "uploadStatus": "processed", "publishAt": "2026-12-17T11:45:00Z"}, "processingDetails": {"processingStatus": "succeeded"}, "snippet": {}},
            {"id": "VID_FAIL", "status": {"privacyStatus": "private", "uploadStatus": "failed", "failureReason": "codec"}, "processingDetails": {"processingStatus": "failed"}, "snippet": {}},
        ]
    }

    res1 = pv.verify_channel_publications(
        "backpage",
        youtube_service=mock_yt,
        history_dir=hdir,
        alerts_file=alerts_file,
        now_utc=now,
        auto_remediate=True,
        granted_scopes=["https://www.googleapis.com/auth/youtube.readonly"],
    )
    assert res1["verified_public"] == 1
    assert res1["scheduled_waiting"] == 1
    assert res1["stuck_private"] == 1
    assert res1["processing_failed"] == 1
    mock_yt.videos.return_value.update.assert_not_called()

    alerts = json.loads(alerts_file.read_text(encoding="utf-8"))
    alert_types = {a["alert_type"] for a in alerts if not a.get("resolved")}
    assert "STUCK_PRIVATE" in alert_types
    assert "PROCESSING_FAILED" in alert_types

    # Pass 2: with force-ssl scope, update succeeds AND re-query confirms public + processed
    mock_yt2 = MagicMock()
    mock_yt2.videos.return_value.list.return_value.execute.side_effect = [
        {
            "items": [
                {"id": "VID_WAIT", "status": {"privacyStatus": "private", "uploadStatus": "processed"}, "processingDetails": {}, "snippet": {}},
                {"id": "VID_STUCK", "status": {"privacyStatus": "private", "uploadStatus": "processed"}, "processingDetails": {}, "snippet": {}},
                {"id": "VID_FAIL", "status": {"privacyStatus": "private", "uploadStatus": "failed", "failureReason": "codec"}, "processingDetails": {}, "snippet": {}},
            ]
        },
        {
            "items": [
                {"id": "VID_STUCK", "status": {"privacyStatus": "public", "uploadStatus": "processed"}, "processingDetails": {"processingStatus": "succeeded"}, "snippet": {}},
            ]
        },
    ]

    res2 = pv.verify_channel_publications(
        "backpage",
        youtube_service=mock_yt2,
        history_dir=hdir,
        alerts_file=alerts_file,
        now_utc=now + timedelta(minutes=5),
        auto_remediate=True,
        granted_scopes=["https://www.googleapis.com/auth/youtube.force-ssl"],
    )
    mock_yt2.videos.return_value.update.assert_called_once_with(
        part="status",
        body={"id": "VID_STUCK", "status": {"privacyStatus": "public"}},
    )
    assert res2["remediated"] == 1
    updated = {r["video_id"]: r for r in json.loads((hdir / "backpage_published.json").read_text(encoding="utf-8"))}
    assert updated["VID_STUCK"]["verified_public"] is True
    assert updated["VID_STUCK"]["verification_status"] == "VERIFIED_PUBLIC"
    assert updated["VID_FAIL"]["verified_public"] is False
    assert updated["VID_FAIL"]["verification_status"] == "PROCESSING_FAILED"

    # Pass 3: Even if videos().update succeeds, if videos().list STILL sees private, NEVER mark verified_public=True!
    (hdir / "promptlogic_published.json").write_text(
        json.dumps([{
            "video_id": "VID_STILL_PRIV",
            "title": "Still Private After Update",
            "publish_at": "2026-12-17T10:00:00Z",
            "published_at": "2026-12-17T06:00:00Z",
            "privacy": "private",
        }]),
        encoding="utf-8",
    )
    mock_yt3 = MagicMock()
    mock_yt3.videos.return_value.list.return_value.execute.side_effect = [
        {"items": [{"id": "VID_STILL_PRIV", "status": {"privacyStatus": "private", "uploadStatus": "processed"}, "processingDetails": {}, "snippet": {}}]},
        {"items": [{"id": "VID_STILL_PRIV", "status": {"privacyStatus": "private", "uploadStatus": "processed"}, "processingDetails": {}, "snippet": {}}]},
    ]
    res3 = pv.verify_channel_publications(
        "promptlogic",
        youtube_service=mock_yt3,
        history_dir=hdir,
        alerts_file=alerts_file,
        now_utc=now,
        auto_remediate=True,
        granted_scopes=["https://www.googleapis.com/auth/youtube.force-ssl"],
    )
    assert res3["remediated"] == 0
    assert res3["stuck_private"] == 1
    pl_recs = json.loads((hdir / "promptlogic_published.json").read_text(encoding="utf-8"))
    assert pl_recs[0]["verified_public"] is False
    assert pl_recs[0]["verification_status"] == "STUCK_PRIVATE"


# ---------------------------------------------------------------------------
# 4. Analytics Collector & Experiment Engine
# ---------------------------------------------------------------------------

def test_analytics_collector_token_path_and_insights(tmp_path: Path):
    from scripts import analytics_collector as ac

    assert ac.parse_iso8601_duration("PT15M30S") == 930.0
    assert ac.parse_iso8601_duration("PT45S") == 45.0
    assert ac.parse_iso8601_duration("PT1H2M3S") == 3723.0

    hdir = tmp_path / "history"
    tdir = tmp_path / "tokens"
    hdir.mkdir(parents=True, exist_ok=True)
    tdir.mkdir(parents=True, exist_ok=True)

    tok_file = tdir / "token_backpage.json"
    tok_file.write_text(
        json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/yt-analytics.readonly"]}),
        encoding="utf-8",
    )

    (hdir / "backpage_published.json").write_text(
        json.dumps([
            {
                "video_id": "V1",
                "title": "In This Town You Get 1,000,000 Steps #shorts",
                "topic": "In This Town You Get 1,000,000 Steps",
                "category_tag": "Category 4",
                "format": "short",
                "style": "block-story",
                "published_at": "2026-12-10T10:00:00Z",
                "views": 100,
                "likes": 5,
            }
        ]),
        encoding="utf-8",
    )

    cfg = {
        "id": "backpage",
        "token_path": str(tok_file),
        "history_path": str(hdir / "backpage_published.json"),
    }
    resolved = ac.resolve_token_path(cfg, root_dir=tmp_path, custom_fh=tmp_path)
    assert resolved == tok_file

    mock_yt = MagicMock()
    mock_yt.videos.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "V1",
            "statistics": {"viewCount": "2400", "likeCount": "140", "commentCount": "18"},
            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
            "contentDetails": {"duration": "PT46S"},
            "snippet": {"publishedAt": "2026-12-10T10:00:00Z"},
        }]
    }
    mock_ya = MagicMock()
    mock_ya.reports.return_value.query.return_value.execute.return_value = {
        "columnHeaders": [
            {"name": "video"}, {"name": "views"}, {"name": "estimatedMinutesWatched"},
            {"name": "averageViewDuration"}, {"name": "averageViewPercentage"},
            {"name": "likes"}, {"name": "subscribersGained"},
        ],
        "rows": [["V1", 2400, 1800.5, 42.1, 91.5, 140, 12]],
    }

    res = ac.sync_channel_analytics(
        cfg,
        youtube_service=mock_yt,
        analytics_service=mock_ya,
        history_dir=hdir,
        custom_fh=tmp_path,
        root_dir=tmp_path,
        now_utc=datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert res["updated"] == 1
    assert res["analytics_api_used"] is True
    insights_file = hdir / "analytics_insights_backpage.json"
    assert insights_file.exists()
    insights = json.loads(insights_file.read_text(encoding="utf-8"))
    assert insights["analytics_api_enabled"] is True
    assert insights["top_styles"][0]["style"] == "block-story"
    assert insights["top_styles"][0]["avg_retention_pct"] == 91.5

    # Graceful fallback when yt-analytics.readonly scope is absent
    tok_no_ya = tdir / "token_no_ya.json"
    tok_no_ya.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.readonly"]}), encoding="utf-8")
    has_data, has_ya, _ = ac.check_token_scopes(tok_no_ya)
    assert has_data is True and has_ya is False
    res_no_ya = ac.sync_channel_analytics(
        {**cfg, "token_path": str(tok_no_ya)},
        youtube_service=mock_yt,
        history_dir=hdir,
        custom_fh=tmp_path,
        root_dir=tmp_path,
        now_utc=datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc),
    )
    assert res_no_ya["updated"] == 1
    assert res_no_ya["analytics_api_used"] is False


def test_experiment_engine_reevaluation_switches_winner_with_damped_retention(tmp_path: Path):
    from scripts import experiment_engine as ee

    hdir = tmp_path / "history"
    hdir.mkdir(parents=True, exist_ok=True)
    wfile = hdir / "style_winners.json"

    # Initial lock on stick-story with 20 uploads since lock
    ee.lock_winner("backpage", "shorts", "stick-story", {"score": 100.0}, 5, "Initial", winners_file=wfile)
    for _ in range(20):
        ee.increment_uploads_since_lock("backpage", "shorts", winners_file=wfile)

    videos = []
    for i in range(5):
        videos.append({
            "video_id": f"S{i}", "format": "short", "style": "stick-story",
            "views": 200, "likes": 10, "avg_view_percentage": 55.0,
        })
    for i in range(5):
        videos.append({
            "video_id": f"B{i}", "format": "short", "style": "block-story",
            "views": 950 if i < 4 else 50000,  # outlier damped
            "likes": 90,
            "avg_view_percentage": 92.0,
        })
    (hdir / "backpage_published.json").write_text(json.dumps(videos), encoding="utf-8")

    reeval = ee.check_and_run_reevaluation(
        "backpage",
        format_type="shorts",
        reevaluation_interval=20,
        min_samples=5,
        history_dir=hdir,
        winners_file=wfile,
    )
    assert reeval["triggered"] is True
    assert reeval["action"] == "switched_winner"
    assert reeval["winning_style_id"] == "block-story"
    assert reeval["metrics"]["block-story"]["damped_views"] < 5000  # viral outlier damped


# ---------------------------------------------------------------------------
# 5. Scheduler Worker (Timezone, Missed Schedules, Lease, Retries, HTTP)
# ---------------------------------------------------------------------------

def test_scheduler_worker_missed_schedule_detection_in_ist(tmp_path: Path):
    from scripts import scheduler_worker as sw

    channels = {
        "backpage": {
            "id": "backpage",
            "name": "The Back Page",
            "longform_publish_utc": "10:00:00",  # 3:30 PM IST (trigger 6h prior = 04:00 UTC / 9:30 AM IST)
            "shorts_publish_utc": "11:45:00",    # 5:15 PM IST (trigger 3h prior = 08:45 UTC / 2:15 PM IST)
        }
    }
    # Current time: 2026-12-17 09:30 UTC (3:00 PM IST) -> both long (04:00 UTC) and short (08:45 UTC) triggers passed!
    now = datetime(2026, 12, 17, 9, 30, 0, tzinfo=timezone.utc)
    history = {
        "backpage": [
            # Long already covered for 2026-12-17 IST; short is NOT covered!
            {"video_id": "L1", "format": "long", "publish_at": "2026-12-17T10:00:00Z"},
            # Yesterday 2026-12-16 covered for both
            {"video_id": "L0", "format": "long", "publish_at": "2026-12-16T10:00:00Z"},
            {"video_id": "S0", "format": "short", "publish_at": "2026-12-16T11:45:00Z"},
        ]
    }

    due = sw.detect_missed_schedules(
        channels,
        history,
        {"jobs": []},
        now_utc=now,
        timezone_name="Asia/Kolkata",
        lookback_hours=24,
    )
    assert len(due) == 1
    assert due[0]["channel_id"] == "backpage"
    assert due[0]["format"] == "short"
    assert due[0]["target_date"] == "2026-12-17"
    assert due[0]["reason"] == "missed_schedule"


def test_scheduler_worker_lease_lock_retries_and_webhook_alerts(tmp_path: Path):
    from scripts import scheduler_worker as sw

    lock_path = tmp_path / "worker_lease.lock"
    t0 = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)

    lock1 = sw.PersistentLeaseLock(lock_path, ttl_seconds=60, owner_id="worker-1")
    lock2 = sw.PersistentLeaseLock(lock_path, ttl_seconds=60, owner_id="worker-2")
    assert lock1.acquire(now_utc=t0) is True
    assert lock2.acquire(now_utc=t0 + timedelta(seconds=10)) is False
    # Expired lock can be reclaimed
    assert lock2.acquire(now_utc=t0 + timedelta(seconds=120)) is True
    lock2.release()

    jobs_file = tmp_path / "jobs_state.json"
    alerts_file = tmp_path / "alerts.json"
    attempts = {"count": 0}

    def flaky_runner(cid: str, fmt: str):
        attempts["count"] += 1
        if attempts["count"] < 3:
            return 1, f"transient failure #{attempts['count']}"
        return 0, "ok"

    job_spec = {"job_id": "backpage-short-2026-12-17", "channel_id": "backpage", "format": "short", "target_date": "2026-12-17"}
    res_ok = sw.run_job_with_retries(
        job_spec,
        jobs_file=jobs_file,
        alerts_file=alerts_file,
        runner_fn=flaky_runner,
        max_retries=3,
        base_delay_seconds=0.01,
        sleep_fn=lambda _: None,
    )
    assert res_ok["status"] == "succeeded"
    assert res_ok["attempts"] == 3

    # Always-failing runner triggers alert & webhook
    with patch("scripts.scheduler_worker.send_alert_webhook", return_value=True) as mock_wh:
        res_fail = sw.run_job_with_retries(
            {"job_id": "promptlogic-long-2026-12-17", "channel_id": "promptlogic", "format": "long", "target_date": "2026-12-17"},
            jobs_file=jobs_file,
            alerts_file=alerts_file,
            runner_fn=lambda c, f: (1, "quotaExceeded"),
            max_retries=2,
            base_delay_seconds=0.01,
            sleep_fn=lambda _: None,
            webhook_url="https://example.invalid/webhook",
        )
    assert res_fail["status"] == "failed"
    assert mock_wh.call_count == 1
    alerts = json.loads(alerts_file.read_text(encoding="utf-8"))
    assert any(a["alert_type"] == "JOB_FAILED" and a["channel_id"] == "promptlogic" for a in alerts)


def test_scheduler_worker_full_tick_in_tmp_path(tmp_path: Path):
    from scripts import scheduler_worker as sw

    cdir = _setup_isolated_channels(tmp_path)
    hdir = tmp_path / "history"
    ddir = tmp_path / "dashboard"
    tdir = tmp_path / "topics"
    hdir.mkdir(parents=True, exist_ok=True)
    tdir.mkdir(parents=True, exist_ok=True)

    # Seed empty history & run tick at 12:00 UTC (5:30 PM IST) -> all 4 daily slots are due
    ran = []

    def ok_runner(cid: str, fmt: str):
        ran.append((cid, fmt))
        return 0, "ok"

    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    tick_res = sw.run_worker_tick(
        root_dir=tmp_path,
        channels_dir=cdir,
        history_dir=hdir,
        dashboard_dir=ddir,
        timezone_name="Asia/Kolkata",
        lookback_hours=24,
        produce_enabled=True,
        verify_enabled=True,
        runner_fn=ok_runner,
        sleep_fn=lambda _: None,
        now_utc=now,
    )
    assert tick_res["status"] == "healthy"
    assert len(ran) == 4
    assert (hdir / "worker_health.json").exists()
    assert (hdir / "jobs_state.json").exists()
    assert (ddir / "status.json").exists()
    assert (ddir / "index.html").exists()
    assert not (hdir / "worker_lease.lock").exists()  # released cleanly


def test_scheduler_worker_http_server_endpoints(tmp_path: Path):
    from scripts import build_dashboard as bd
    from scripts import scheduler_worker as sw

    cdir = _setup_isolated_channels(tmp_path)
    hdir = tmp_path / "history"
    ddir = tmp_path / "dashboard"
    tdir = tmp_path / "topics"
    hdir.mkdir(parents=True, exist_ok=True)
    tdir.mkdir(parents=True, exist_ok=True)

    (hdir / "worker_health.json").write_text(json.dumps({"status": "healthy", "last_heartbeat": "2026-12-17T12:00:00Z"}), encoding="utf-8")
    (hdir / "jobs_state.json").write_text(json.dumps({"jobs": [{"job_id": "j1", "status": "succeeded"}]}), encoding="utf-8")
    bd.build_dashboard(root_dir=tmp_path, output_dir=ddir, channels_dir=cdir, history_dir=hdir, topics_dir=tdir)

    srv = sw.create_http_server(
        host="127.0.0.1",
        port=0,
        root_dir=tmp_path,
        channels_dir=cdir,
        history_dir=hdir,
        dashboard_dir=ddir,
    )
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            html_body = r.read().decode("utf-8")
            assert r.status == 200
            assert "YouTube Automation Control Center" in html_body

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5) as r:
            st = json.loads(r.read().decode("utf-8"))
            assert "channels" in st and "backpage" in st["channels"]

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            hl = json.loads(r.read().decode("utf-8"))
            assert hl["status"] == "healthy"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/jobs", timeout=5) as r:
            jb = json.loads(r.read().decode("utf-8"))
            assert jb["jobs"][0]["job_id"] == "j1"
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# 6. Dashboard Builder & Schema
# ---------------------------------------------------------------------------

def test_build_dashboard_schema_and_zero_cdn_html(tmp_path: Path):
    from scripts import build_dashboard as bd

    cdir = _setup_isolated_channels(tmp_path)
    hdir = tmp_path / "history"
    tdir = tmp_path / "topics"
    ddir = tmp_path / "dashboard"
    hdir.mkdir(parents=True, exist_ok=True)
    tdir.mkdir(parents=True, exist_ok=True)

    (hdir / "backpage_published.json").write_text(
        json.dumps([
            {
                "video_id": "V_PUB",
                "title": "Public Verified Ep 1",
                "format": "long",
                "style": "block-story",
                "privacy": "public",
                "verified_public": True,
                "verification_status": "VERIFIED_PUBLIC",
                "views": 1500,
                "likes": 80,
                "publish_at": "2026-12-17T10:00:00Z",
            },
            {
                "video_id": "V_STUCK",
                "title": "Overdue Short",
                "format": "short",
                "style": "block-story",
                "privacy": "private",
                "verified_public": False,
                "verification_status": "STUCK_PRIVATE",
                "publish_at": "2026-12-17T11:45:00Z",
            },
        ]),
        encoding="utf-8",
    )
    (hdir / "series_state_backpage.json").write_text(
        json.dumps({
            "series_number": 6,
            "series_title": "In This World: Unbroken Secret Rules",
            "series_style": "block-story",
            "current_episode": 4,
            "total_episodes": 5,
            "episode_outline": [{"episode": i, "title": f"Ep {i}"} for i in range(1, 6)],
        }),
        encoding="utf-8",
    )
    (hdir / "story_bible_backpage.json").write_text(
        json.dumps({
            "universe": "In This Town",
            "characters": [{"id": "leo", "name": "Leo"}, {"id": "maya", "name": "Maya"}],
            "settings": ["daylight_town", "classroom_warm"],
        }),
        encoding="utf-8",
    )
    (hdir / "cost_ledger.json").write_text(
        json.dumps({
            "daily_budget_usd": 5.0,
            "daily_quota_limit": 10000,
            "entries": [
                {"timestamp": "2026-12-17T06:00:00Z", "service": "gemini", "cost_usd": 0.42, "quota_units": 1650}
            ],
        }),
        encoding="utf-8",
    )
    (hdir / "alerts.json").write_text(
        json.dumps([
            {
                "id": "STUCK_PRIVATE:backpage:V_STUCK",
                "alert_type": "STUCK_PRIVATE",
                "severity": "warning",
                "channel_id": "backpage",
                "video_id": "V_STUCK",
                "message": "Video remained private past publishAt",
                "recommended_action": "Publish in Studio",
                "resolved": False,
                "refresh_token": "MUST_BE_STRIPPED",
            }
        ]),
        encoding="utf-8",
    )
    (tdir / "backpage_queue.txt").write_text("[SHORT] Category 4: In This Town Rule One\n", encoding="utf-8")

    out = bd.build_dashboard(
        root_dir=tmp_path,
        output_dir=ddir,
        channels_dir=cdir,
        history_dir=hdir,
        topics_dir=tdir,
        now_utc=datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc),
    )

    status_path = Path(out["status_path"])
    html_path = Path(out["html_path"])
    assert status_path.exists()
    assert html_path.exists()

    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert "channels" in status and "backpage" in status["channels"] and "promptlogic" in status["channels"]
    assert status["uploads"]["verified_public_count"] == 1
    assert status["uploads"]["stuck_private_count"] == 1
    assert status["costs"]["today_usd"] == 0.42
    assert status["costs"]["quota_units_today"] == 1650
    assert status["channels"]["backpage"]["story_bible"]["character_count"] == 2
    assert status["channels"]["backpage"]["queues"]["short_count"] == 1
    assert "MUST_BE_STRIPPED" not in status_path.read_text(encoding="utf-8")

    html_text = html_path.read_text(encoding="utf-8")
    assert "<script src=" not in html_text  # zero external JS CDN dependencies
    assert "In This World: Unbroken Secret Rules" in html_text
    assert "V_PUB" in html_text


# ---------------------------------------------------------------------------
# 7. Workflows & Docker Validation
# ---------------------------------------------------------------------------

def test_github_workflows_hardened_and_remotion_checked():
    wf_dir = ROOT_DIR / ".github" / "workflows"
    yml_files = sorted(p.name for p in wf_dir.glob("*.yml"))
    assert yml_files == ["long-form-series-automation.yml", "shorts-automation.yml"]

    for name in yml_files:
        raw = (wf_dir / name).read_text(encoding="utf-8")
        assert "/Users/teja" not in raw
        assert "git push origin main || true" not in raw
        assert "git checkout --ours -- history/style_winners.json" not in raw
        assert "node remotion/render.mjs --mode=check" in raw
        assert "publication_verifier.py --verify-due" in raw
        assert "build_dashboard.py" in raw
        assert "runs-on: ubuntu-latest" in raw
        assert "cancel-in-progress: false" in raw
        assert "default: 'private'" in raw

        parsed = yaml.safe_load(raw)
        assert "verify-and-dashboard" in parsed["jobs"]
        vd_job = parsed["jobs"]["verify-and-dashboard"]
        assert "always()" in str(vd_job.get("if", ""))


def test_docker_deployment_files_valid():
    dockerfile = (ROOT_DIR / "Dockerfile").read_text(encoding="utf-8")
    compose = yaml.safe_load((ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8"))
    dockerignore = (ROOT_DIR / ".dockerignore").read_text(encoding="utf-8")

    assert "FROM python:3.11-slim" in dockerfile
    assert "setup_22.x" in dockerfile
    assert "chromium" in dockerfile
    assert "ffmpeg" in dockerfile
    assert "fc-cache" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "scripts/scheduler_worker.py" in dockerfile

    assert "scheduler-worker" in compose["services"]
    assert "8787" in str(compose["services"]["scheduler-worker"]["ports"])
    assert ".env" in dockerignore
    assert "tokens/*.json" in dockerignore
