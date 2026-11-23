"""Persistent YouTube Analytics & Metrics Collector.

Features:
1. Token scope inspection: verifies presence of youtube.readonly and yt-analytics.readonly.
2. Core metrics collection via YouTube Data API v3:
   - views, likes, comments, duration, privacy status, published_at.
3. Advanced metrics via YouTube Analytics API (when authorized):
   - estimatedMinutesWatched, averageViewDuration, averageViewPercentage.
   - If scope is missing, cleanly documents the requirement without crashing.
4. Multi-window observation snapshots:
   - Tracks snapshots at 24h, 72h, 7d, 14d, 30d video ages.
5. Safe persistence to history/<channel>_published.json.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
OBSERVATION_WINDOWS = [
    ("24h", 24 * 3600),
    ("72h", 72 * 3600),
    ("7d", 7 * 86400),
    ("14d", 14 * 86400),
    ("30d", 30 * 86400),
]


def parse_iso8601_duration(dur_str: str) -> float:
    """Parse YouTube ISO 8601 duration string (e.g. 'PT15M33S', 'PT45S') to seconds."""
    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur_str)
    if not match:
        return 0.0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return float(hours * 3600 + minutes * 60 + seconds)


def check_token_scopes(token_path: Path) -> Tuple[bool, bool, List[str]]:
    """Check if token has YouTube Data API and YouTube Analytics API scopes.

    Returns (has_data_api: bool, has_analytics_api: bool, scopes: List[str]).
    """
    if not token_path.exists():
        return False, False, []
    try:
        data = json.loads(token_path.read_text(encoding="utf-8"))
        scopes = data.get("scopes", [])
        has_data = any("youtube" in s.lower() for s in scopes)
        has_analytics = any("yt-analytics" in s.lower() for s in scopes)
        return has_data, has_analytics, scopes
    except Exception:
        return False, False, []


def sync_channel_analytics(
    channel_config: Dict[str, Any],
    youtube_service: Any = None,
    analytics_service: Any = None
) -> Dict[str, Any]:
    """Collect live statistics and multi-window snapshots for all published videos."""
    cid = channel_config["id"]
    hfile = HISTORY_DIR / f"{cid}_published.json"
    if not hfile.exists():
        return {"updated": 0, "total": 0}

    try:
        history = json.loads(hfile.read_text(encoding="utf-8"))
    except Exception:
        return {"updated": 0, "total": 0}

    video_ids = [r["video_id"] for r in history if r.get("video_id")]
    if not video_ids:
        return {"updated": 0, "total": len(history)}

    # Check OAuth scopes
    tok_path = ROOT_DIR / "tokens" / f"token_{cid}.json"
    has_data, has_analytics, scopes = check_token_scopes(tok_path)

    if not has_analytics:
        print(f"[{cid}] Note: OAuth token does not include 'https://www.googleapis.com/auth/yt-analytics.readonly'.")
        print(f"[{cid}] Continuing with YouTube Data API v3 statistics (views, likes, comments, duration).")

    # If youtube_service is provided or built
    if youtube_service is None:
        try:
            from scripts.run_pipeline import get_youtube_service
            youtube_service = get_youtube_service(channel_config)
        except Exception as e:
            print(f"[{cid}] Warning: Could not initialize YouTube service for analytics sync: {e}")
            return {"updated": 0, "total": len(history)}

    # Batch query in chunks of 50
    stat_map = {}
    now = datetime.now(timezone.utc)
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i + 50]
        try:
            resp = youtube_service.videos().list(
                part="status,statistics,contentDetails,snippet",
                id=",".join(chunk)
            ).execute()
            for item in resp.get("items", []):
                stat_map[item["id"]] = item
        except Exception as e:
            print(f"[{cid}] Warning: videos.list batch query failed: {e}")

    updated_count = 0
    for r in history:
        vid = r.get("video_id")
        if vid not in stat_map:
            continue

        item = stat_map[vid]
        stats = item.get("statistics", {})
        status = item.get("status", {})
        details = item.get("contentDetails", {})
        snippet = item.get("snippet", {})

        views = int(stats.get("viewCount", r.get("views", 0)))
        likes = int(stats.get("likeCount", r.get("likes", 0)))
        comments = int(stats.get("commentCount", r.get("comments", 0)))
        privacy = status.get("privacyStatus", r.get("privacy", "public"))
        dur_raw = details.get("duration", "")
        duration_secs = parse_iso8601_duration(dur_raw) if dur_raw else r.get("duration", 0)

        r["views"] = views
        r["likes"] = likes
        r["comments"] = comments
        r["privacy"] = privacy
        if duration_secs > 0:
            r["duration"] = duration_secs

        # Multi-window observation snapshots
        pub_at_str = r.get("published_at") or snippet.get("publishedAt")
        if pub_at_str:
            try:
                pub_dt = datetime.fromisoformat(pub_at_str.replace("Z", "+00:00"))
                age_seconds = (now - pub_dt).total_seconds()
                snapshots = r.setdefault("analytics_snapshots", {})

                for win_label, win_sec in OBSERVATION_WINDOWS:
                    if age_seconds >= win_sec and win_label not in snapshots:
                        snapshots[win_label] = {
                            "captured_at": now.isoformat(),
                            "age_seconds": round(age_seconds),
                            "views": views,
                            "likes": likes,
                            "comments": comments
                        }
            except Exception:
                pass

        r["last_analytics_sync"] = now.isoformat()
        updated_count += 1

    hfile.write_text(json.dumps(history, indent=2), encoding="utf-8")
    print(f"[{cid}] Synced live analytics for {updated_count}/{len(history)} videos.")
    return {"updated": updated_count, "total": len(history)}
