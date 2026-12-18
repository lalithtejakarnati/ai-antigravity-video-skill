"""Persistent YouTube Analytics & Metrics Collector.

Features:
1. Token scope inspection & channel_config["token_path"]-first resolution.
2. Core metrics collection via YouTube Data API v3:
   - views, likes, comments, duration, privacy status, uploadStatus, published_at.
3. Advanced metrics via YouTube Analytics API v2 (youtubeAnalytics.reports.query)
   when yt-analytics.readonly scope is granted:
   - estimatedMinutesWatched, averageViewDuration, averageViewPercentage, subscribersGained.
   - If scope is missing or query fails, cleanly logs and continues without crashing.
4. Multi-window observation snapshots at 24h, 72h, 7d, 14d, 30d video ages.
5. Per-channel top-performing themes, styles, and tags persisted to
   history/analytics_insights_{cid}.json.
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
OBSERVATION_WINDOWS = [
    ("24h", 24 * 3600),
    ("72h", 72 * 3600),
    ("7d", 7 * 86400),
    ("14d", 14 * 86400),
    ("30d", 30 * 86400),
]

_STOP_WORDS = frozenset({
    "the", "and", "for", "that", "with", "this", "from", "your", "into", "when",
    "what", "every", "never", "only", "after", "before", "over", "under", "about",
    "shorts", "compilation", "stories", "story", "part", "episode", "world", "town",
})

_THEME_PATTERNS = [
    ("in_this_town_rules", re.compile(r"\bin this town\b", re.IGNORECASE)),
    ("in_this_world_rules", re.compile(r"\bin this world\b", re.IGNORECASE)),
    ("in_this_city_rules", re.compile(r"\bin this city\b", re.IGNORECASE)),
    ("forbidden_warnings", re.compile(r"\b(never|banned|illegal|forbidden)\b", re.IGNORECASE)),
    ("money_and_wealth", re.compile(r"(\$|dollars?|cash|bank|rich|million|billion|price)", re.IGNORECASE)),
    ("ai_and_simulation", re.compile(r"\b(ai|simulation|glitch|code|server|hud|level|robot|android)\b", re.IGNORECASE)),
    ("sleep_and_midnight", re.compile(r"\b(sleep|midnight|3\s*am|awake|night|shadow|dream)\b", re.IGNORECASE)),
    ("lies_and_truth", re.compile(r"\b(lie|lies|truth|secret|promise)\b", re.IGNORECASE)),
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


def resolve_token_path(
    channel_config: Dict[str, Any],
    custom_fh: Optional[Path] = None,
    root_dir: Optional[Path] = None,
) -> Path:
    """Resolve channel OAuth token using channel_config['token_path'] first, then fallbacks."""
    cid = str(channel_config.get("id", "")).strip().lower()
    rdir = root_dir or ROOT_DIR
    fh = custom_fh or FH
    candidates: List[Path] = []

    cfg_tok = channel_config.get("token_path")
    if cfg_tok:
        tp = Path(str(cfg_tok))
        if tp.is_absolute():
            candidates.append(tp)
        else:
            candidates.append(rdir / tp)
        candidates.append(fh / "tokens" / tp.name)
        candidates.append(fh / tp.name)

    candidates.extend([
        rdir / "tokens" / f"token_{cid}.json",
        fh / "tokens" / f"token_{cid}.json",
        fh / f"token_{cid}.json",
    ])
    if cid in ("backpage", "onthebackpage"):
        candidates.extend([
            rdir / "tokens" / "token_onthebackpage.json",
            fh / "tokens" / "token_onthebackpage.json",
            fh / "token_onthebackpage.json",
        ])

    for cand in candidates:
        if cand.exists():
            return cand

    return candidates[0] if candidates else (rdir / "tokens" / f"token_{cid}.json")


def _build_youtube_analytics_service(token_path: Path) -> Any:
    """Construct authenticated YouTube Analytics v2 client from token file without mutating scopes."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_file(str(token_path), scopes=None)
    if not creds.valid and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtubeAnalytics", "v2", credentials=creds)


def query_youtube_analytics_metrics(
    analytics_service: Any,
    video_ids: List[str],
    now_utc: Optional[datetime] = None,
    lookback_days: int = 90,
) -> Dict[str, Dict[str, Any]]:
    """Safely query youtubeAnalytics.reports.query for per-video watch time & retention."""
    if not analytics_service or not video_ids:
        return {}

    now = now_utc or datetime.now(timezone.utc)
    start_date = (now - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    end_date = now.strftime("%Y-%m-%d")
    per_video: Dict[str, Dict[str, Any]] = {}

    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        try:
            resp = analytics_service.reports().query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,subscribersGained",
                dimensions="video",
                filters=f"video=={','.join(chunk)}",
                maxResults=200,
            ).execute()
        except Exception:
            continue

        headers = [h.get("name") for h in resp.get("columnHeaders", [])]
        rows = resp.get("rows", []) or []
        for row in rows:
            if not row:
                continue
            if headers and len(row) == len(headers):
                mapped = dict(zip(headers, row))
                vid = mapped.get("video")
            else:
                vid = row[0]
                mapped = {
                    "views": row[1] if len(row) > 1 else 0,
                    "estimatedMinutesWatched": row[2] if len(row) > 2 else 0.0,
                    "averageViewDuration": row[3] if len(row) > 3 else 0.0,
                    "averageViewPercentage": row[4] if len(row) > 4 else 0.0,
                    "likes": row[5] if len(row) > 5 else 0,
                    "subscribersGained": row[6] if len(row) > 6 else 0,
                }
            if not vid:
                continue
            per_video[str(vid)] = {
                "estimated_minutes_watched": float(mapped.get("estimatedMinutesWatched") or 0.0),
                "avg_view_duration": float(mapped.get("averageViewDuration") or 0.0),
                "avg_view_percentage": float(mapped.get("averageViewPercentage") or 0.0),
                "subscribers_gained": int(mapped.get("subscribersGained") or 0),
                "analytics_views": int(mapped.get("views") or 0),
            }
    return per_video


def _extract_themes_for_record(record: Dict[str, Any]) -> List[str]:
    text = f"{record.get('title', '')} {record.get('topic', '')}".strip()
    themes = [name for name, pat in _THEME_PATTERNS if pat.search(text)]
    if not themes and record.get("category_tag"):
        themes.append(str(record["category_tag"]).strip().lower().replace(" ", "_"))
    return themes or ["general"]


def _extract_tags_for_record(record: Dict[str, Any]) -> List[str]:
    tags: List[str] = []
    for raw_tag in record.get("tags", []) or []:
        t = str(raw_tag).strip().lower().lstrip("#")
        if t:
            tags.append(t)
    # Extract hashtags and meaningful keywords from title/topic
    title_src = f"{record.get('title', '')} {record.get('topic', '')}"
    for ht in re.findall(r"#([a-zA-Z0-9_]+)", title_src):
        low = ht.lower()
        if low not in tags:
            tags.append(low)
    for word in re.findall(r"[a-zA-Z]{4,}", title_src.lower()):
        if word not in _STOP_WORDS and word not in tags:
            tags.append(word)
    return tags[:8]


def compute_channel_insights(
    cid: str,
    history: List[Dict[str, Any]],
    analytics_api_used: bool = False,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute top-performing styles, themes, tags, and actionable recommendations."""
    now = now_utc or datetime.now(timezone.utc)
    valid = [r for r in history if isinstance(r, dict) and r.get("video_id")]

    style_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    theme_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    tag_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    format_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for rec in valid:
        style = str(rec.get("style") or "unknown")
        fmt = str(rec.get("format") or "short").lower()
        style_buckets[style].append(rec)
        format_buckets[fmt].append(rec)
        for theme in _extract_themes_for_record(rec):
            theme_buckets[theme].append(rec)
        for tag in _extract_tags_for_record(rec):
            tag_buckets[tag].append(rec)

    def _summarize(items: List[Dict[str, Any]]) -> Dict[str, Any]:
        count = len(items)
        views_sorted = sorted(int(x.get("views", 0) or 0) for x in items)
        total_views = sum(views_sorted)
        total_likes = sum(int(x.get("likes", 0) or 0) for x in items)
        avg_views = total_views / count if count else 0.0
        if count >= 4:
            trimmed = views_sorted[1:-1]
            damped_views = sum(trimmed) / len(trimmed)
        elif count == 3:
            damped_views = float(views_sorted[1])
        else:
            damped_views = avg_views
        like_rate = total_likes / max(total_views, 1)
        ret_vals = [
            float(x["avg_view_percentage"])
            for x in items
            if x.get("avg_view_percentage") is not None and float(x.get("avg_view_percentage", 0)) > 0
        ]
        avg_retention = sum(ret_vals) / len(ret_vals) if ret_vals else 0.0
        ret_factor = 1.0 + (min(avg_retention, 100.0) / 100.0) * 0.5
        score = damped_views * (1.0 + min(like_rate, 0.20) * 10.0) * ret_factor
        return {
            "count": count,
            "total_views": total_views,
            "total_likes": total_likes,
            "avg_views": round(avg_views, 1),
            "damped_views": round(damped_views, 1),
            "like_rate": round(like_rate, 4),
            "avg_retention_pct": round(avg_retention, 2) if ret_vals else None,
            "score": round(score, 2),
        }

    top_styles = sorted(
        ({"style": s, **_summarize(items)} for s, items in style_buckets.items()),
        key=lambda x: (x["score"], x["total_views"]),
        reverse=True,
    )
    top_themes = sorted(
        ({"theme": t, **_summarize(items)} for t, items in theme_buckets.items()),
        key=lambda x: (x["score"], x["total_views"]),
        reverse=True,
    )
    top_tags = sorted(
        ({"tag": tg, **_summarize(items)} for tg, items in tag_buckets.items() if len(items) >= 1),
        key=lambda x: (x["avg_views"], x["count"]),
        reverse=True,
    )[:15]
    format_breakdown = {fmt: _summarize(items) for fmt, items in format_buckets.items()}

    top_videos = [
        {
            "video_id": v.get("video_id"),
            "title": v.get("title"),
            "format": v.get("format"),
            "style": v.get("style"),
            "views": int(v.get("views", 0) or 0),
            "likes": int(v.get("likes", 0) or 0),
            "avg_view_percentage": v.get("avg_view_percentage"),
            "verified_public": bool(v.get("verified_public", False)),
        }
        for v in sorted(valid, key=lambda x: (int(x.get("views", 0) or 0), int(x.get("likes", 0) or 0)), reverse=True)[:5]
    ]

    recommendations: List[str] = []
    if top_styles:
        best_s = top_styles[0]
        recommendations.append(
            f"Top visual style is '{best_s['style']}' (damped_views={best_s['damped_views']}, score={best_s['score']})."
        )
    if top_themes:
        best_t = top_themes[0]
        recommendations.append(
            f"Highest-performing story motif is '{best_t['theme']}' ({best_t['avg_views']} avg views across {best_t['count']} videos)."
        )
    if not analytics_api_used:
        recommendations.append(
            "Re-authenticate token with yt-analytics.readonly scope to unlock watch-time & retention (%) optimization."
        )

    return {
        "channel_id": cid,
        "generated_at": now.isoformat(),
        "total_videos": len(valid),
        "verified_public_count": sum(1 for v in valid if v.get("verified_public") is True),
        "analytics_api_enabled": analytics_api_used,
        "format_breakdown": format_breakdown,
        "top_styles": top_styles,
        "top_themes": top_themes,
        "top_tags": top_tags,
        "top_videos": top_videos,
        "recommendations": recommendations,
    }


def save_channel_insights(
    cid: str,
    insights: Dict[str, Any],
    history_dir: Optional[Path] = None,
) -> Path:
    """Persist analytics insights JSON to history/analytics_insights_{cid}.json."""
    hdir = history_dir or HISTORY_DIR
    hdir.mkdir(parents=True, exist_ok=True)
    out_path = hdir / f"analytics_insights_{cid}.json"
    out_path.write_text(json.dumps(insights, indent=2), encoding="utf-8")
    return out_path


def sync_channel_analytics(
    channel_config: Dict[str, Any],
    youtube_service: Any = None,
    analytics_service: Any = None,
    *,
    history_dir: Optional[Path] = None,
    custom_fh: Optional[Path] = None,
    root_dir: Optional[Path] = None,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Collect live statistics, retention metrics, snapshots, and actionable insights."""
    cid = channel_config["id"]
    hdir = history_dir or HISTORY_DIR
    rdir = root_dir or ROOT_DIR

    if history_dir is not None:
        hfile = hdir / f"{cid}_published.json"
    elif channel_config.get("history_path"):
        hp = Path(str(channel_config["history_path"]))
        hfile = hp if hp.is_absolute() else rdir / hp
    else:
        hfile = hdir / f"{cid}_published.json"

    if not hfile.exists():
        return {"updated": 0, "total": 0, "analytics_api_used": False}

    try:
        history = json.loads(hfile.read_text(encoding="utf-8"))
    except Exception:
        return {"updated": 0, "total": 0, "analytics_api_used": False}

    video_ids = [r["video_id"] for r in history if isinstance(r, dict) and r.get("video_id")]
    if not video_ids:
        return {"updated": 0, "total": len(history), "analytics_api_used": False}

    # Resolve token via channel_config["token_path"] first
    tok_path = resolve_token_path(channel_config, custom_fh=custom_fh, root_dir=rdir)
    has_data, has_analytics, scopes = check_token_scopes(tok_path)

    if not has_analytics and analytics_service is None:
        print(f"[{cid}] Note: OAuth token ({tok_path.name}) does not include 'https://www.googleapis.com/auth/yt-analytics.readonly'.")
        print(f"[{cid}] Continuing with YouTube Data API v3 statistics (views, likes, comments, duration).")

    if youtube_service is None:
        try:
            from scripts.run_pipeline import get_youtube_service
            youtube_service = get_youtube_service(channel_config)
        except Exception as e:
            print(f"[{cid}] Warning: Could not initialize YouTube service for analytics sync: {e}")
            return {"updated": 0, "total": len(history), "analytics_api_used": False}

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # Batch query YouTube Data API v3 in chunks of 50
    stat_map: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        try:
            resp = youtube_service.videos().list(
                part="status,statistics,contentDetails,snippet",
                id=",".join(chunk),
            ).execute()
            for item in resp.get("items", []):
                stat_map[item["id"]] = item
        except Exception as e:
            print(f"[{cid}] Warning: videos.list batch query failed: {e}")

    # Optional YouTube Analytics API query when authorized or injected
    analytics_map: Dict[str, Dict[str, Any]] = {}
    analytics_api_used = False
    if has_analytics or analytics_service is not None:
        try:
            if analytics_service is None and tok_path.exists():
                analytics_service = _build_youtube_analytics_service(tok_path)
            if analytics_service is not None:
                analytics_map = query_youtube_analytics_metrics(
                    analytics_service,
                    video_ids=video_ids,
                    now_utc=now,
                )
                analytics_api_used = True
        except Exception as e:
            print(f"[{cid}] Note: YouTube Analytics API query skipped ({e}).")

    updated_count = 0
    for r in history:
        if not isinstance(r, dict):
            continue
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
        upload_status = status.get("uploadStatus")
        dur_raw = details.get("duration", "")
        duration_secs = parse_iso8601_duration(dur_raw) if dur_raw else r.get("duration", 0)

        r["views"] = views
        r["likes"] = likes
        r["comments"] = comments
        r["privacy"] = privacy
        if upload_status:
            r["upload_status"] = upload_status
            if privacy == "public" and upload_status == "processed":
                r["verified_public"] = True
                r["verification_status"] = "VERIFIED_PUBLIC"
                r["verified_at"] = now.isoformat()
        if duration_secs > 0:
            r["duration"] = duration_secs

        if vid in analytics_map:
            am = analytics_map[vid]
            r["estimated_minutes_watched"] = am["estimated_minutes_watched"]
            r["avg_view_duration"] = am["avg_view_duration"]
            r["avg_view_percentage"] = am["avg_view_percentage"]
            r["subscribers_gained"] = am["subscribers_gained"]

        # Multi-window observation snapshots
        pub_at_str = r.get("published_at") or snippet.get("publishedAt")
        if pub_at_str:
            try:
                pub_dt = datetime.fromisoformat(pub_at_str.replace("Z", "+00:00"))
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                age_seconds = (now - pub_dt).total_seconds()
                snapshots = r.setdefault("analytics_snapshots", {})

                for win_label, win_sec in OBSERVATION_WINDOWS:
                    if age_seconds >= win_sec and win_label not in snapshots:
                        snap_entry: Dict[str, Any] = {
                            "captured_at": now.isoformat(),
                            "age_seconds": round(age_seconds),
                            "views": views,
                            "likes": likes,
                            "comments": comments,
                        }
                        if vid in analytics_map:
                            snap_entry["avg_view_percentage"] = analytics_map[vid]["avg_view_percentage"]
                            snap_entry["estimated_minutes_watched"] = analytics_map[vid]["estimated_minutes_watched"]
                        snapshots[win_label] = snap_entry
            except Exception:
                pass

        r["last_analytics_sync"] = now.isoformat()
        updated_count += 1

    hfile.write_text(json.dumps(history, indent=2), encoding="utf-8")
    insights = compute_channel_insights(cid, history, analytics_api_used=analytics_api_used, now_utc=now)
    insights_path = save_channel_insights(cid, insights, history_dir=hdir)

    print(f"[{cid}] Synced live analytics for {updated_count}/{len(history)} videos (insights -> {insights_path.name}).")
    return {
        "updated": updated_count,
        "total": len(history),
        "analytics_api_used": analytics_api_used,
        "insights_path": str(insights_path),
        "insights": insights,
    }
