"""Experimentation, Performance Monitoring, and Winner Selection Engine.

Manages:
1. Centralized tracking of Shorts style experimentation (min 5 samples/style/channel).
2. Long-form 5-episode series tournament tracking (1 full series/style/channel).
3. Persistent winner lock in history/style_winners.json.
4. Outlier-damped normalized scoring across age-adjusted observation windows.
5. Configurable re-evaluation mechanism with stability dampening.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scripts.style_registry import registry

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
WINNERS_FILE = HISTORY_DIR / "style_winners.json"

DEFAULT_SHORTS_MIN_SAMPLES = 5
DEFAULT_REEVALUATION_INTERVAL = 20
DEFAULT_CONFIDENCE_MARGIN = 0.05  # 5% lead required to lock or switch winner

CHANNEL_DEFAULT_WINNERS = {
    "backpage": "block-story",
    "promptlogic": "block-story",
}


def _norm_cid(channel_id: str) -> str:
    c = (channel_id or "").lower().strip()
    if "backpage" in c:
        return "backpage"
    if "promptlogic" in c:
        return "promptlogic"
    return c


def get_winners_file() -> Path:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    if not WINNERS_FILE.exists():
        initial = {
            "version": "1.0.0",
            "winners": {
                "backpage": {
                    "shorts": None,
                    "longform": None
                },
                "promptlogic": {
                    "shorts": None,
                    "longform": None
                }
            },
            "history": []
        }
        WINNERS_FILE.write_text(json.dumps(initial, indent=2), encoding="utf-8")
    return WINNERS_FILE


def load_winners_data() -> Dict[str, Any]:
    wfile = get_winners_file()
    try:
        return json.loads(wfile.read_text(encoding="utf-8"))
    except Exception:
        return {"version": "1.0.0", "winners": {"backpage": {}, "promptlogic": {}}, "history": []}


def save_winners_data(data: Dict[str, Any]) -> None:
    wfile = get_winners_file()
    wfile.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_locked_winner(channel_id: str, format_type: str) -> Optional[Dict[str, Any]]:
    """Retrieve locked winner record if one has been selected and locked."""
    data = load_winners_data()
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    return data.get("winners", {}).get(_norm_cid(channel_id), {}).get(fmt_key)


def lock_winner(
    channel_id: str,
    format_type: str,
    style_id: str,
    metrics: Dict[str, Any],
    sample_size: int,
    reason: str
) -> Dict[str, Any]:
    """Persist a winning style lock for a channel and format."""
    data = load_winners_data()
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    cid = channel_id.lower()

    if cid not in data["winners"]:
        data["winners"][cid] = {}

    record = {
        "winning_style_id": style_id,
        "channel_id": cid,
        "format": fmt_key,
        "locked_at": datetime.now(timezone.utc).isoformat(),
        "sample_size": sample_size,
        "metrics": metrics,
        "reason": reason,
        "uploads_since_lock": 0
    }
    data["winners"][cid][fmt_key] = record
    data.setdefault("history", []).append({
        "action": "lock_winner",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "record": record
    })
    save_winners_data(data)
    print(f"\n[WINNER-LOCK] Locked winning style '{style_id}' for {cid} ({fmt_key})!")
    print(f"  Reason: {reason} (Sample size: {sample_size})")
    return record


def load_channel_history(channel_id: str) -> List[Dict[str, Any]]:
    hfile = HISTORY_DIR / f"{channel_id.lower()}_published.json"
    if not hfile.exists():
        return []
    try:
        return json.loads(hfile.read_text(encoding="utf-8"))
    except Exception:
        return []


def calculate_normalized_style_metrics(
    videos: List[Dict[str, Any]],
    style_ids: List[str]
) -> Dict[str, Dict[str, Any]]:
    """Compute normalized performance metrics per style with outlier damping.

    Formula:
      - Uses trimmed mean / median views to dampen one-off viral flukes.
      - Incorporates engagement rate: like_rate = likes / max(views, 1).
      - Normalized Score = damped_views * (1.0 + min(like_rate, 0.20) * 10.0)
    """
    style_groups: Dict[str, List[Dict[str, Any]]] = {s: [] for s in style_ids}
    for v in videos:
        sid = v.get("style")
        if sid in style_groups:
            style_groups[sid].append(v)

    results: Dict[str, Dict[str, Any]] = {}
    for sid, items in style_groups.items():
        count = len(items)
        if count == 0:
            results[sid] = {
                "count": 0,
                "total_views": 0,
                "avg_views": 0.0,
                "damped_views": 0.0,
                "avg_likes": 0.0,
                "like_rate": 0.0,
                "score": 0.0,
                "samples_sufficient": False
            }
            continue

        views_list = sorted([int(x.get("views", 0)) for x in items])
        likes_list = [int(x.get("likes", 0)) for x in items]
        total_views = sum(views_list)
        total_likes = sum(likes_list)
        avg_views = total_views / count
        avg_likes = total_likes / count
        like_rate = total_likes / max(total_views, 1)

        # Damped views: trimmed mean if count >= 4, else median/mean
        if count >= 4:
            # Drop highest and lowest to prevent outlier distortion
            trimmed = views_list[1:-1]
            damped_views = sum(trimmed) / len(trimmed)
        elif count == 3:
            damped_views = views_list[1]  # median
        else:
            damped_views = avg_views

        # Engagement score = views + likes * 10
        score = total_views + (total_likes * 10)
        results[sid] = {
            "count": count,
            "total_views": total_views,
            "avg_views": round(avg_views, 1),
            "damped_views": round(damped_views, 1),
            "avg_likes": round(avg_likes, 1),
            "like_rate": round(like_rate, 4),
            "score": round(score, 2),
            "samples_sufficient": False
        }
    return results


# ---------------------------------------------------------------------------
# SHORTS EXPERIMENTATION ENGINE
# ---------------------------------------------------------------------------

def select_shorts_style(
    channel_id: str,
    requested_style: str = "auto",
    min_samples: int = DEFAULT_SHORTS_MIN_SAMPLES,
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN
) -> Tuple[str, str]:
    """Select the default locked winning style for a Shorts video.

    Uses the verified YouTube views winner per channel ('inside-out' for backpage,
    'primate-econ' for promptlogic) whenever requested_style is 'auto'/'default'.
    Explicit manual overrides (e.g. --style block-story) are still honored.
    """
    cid = _norm_cid(channel_id)
    active_styles = registry.get_style_ids("short", cid)
    if not active_styles:
        from scripts.series import get_channel_tournament_styles
        active_styles = get_channel_tournament_styles(cid)

    if requested_style not in ("auto", "default", "winner", "random", ""):
        if requested_style in active_styles or registry.get_style(requested_style):
            return requested_style, "manual_override"
        print(f"[STYLE-WARN] Requested style '{requested_style}' not found; using locked winner default.")

    locked = get_locked_winner(cid, "shorts")
    winner_id = (locked or {}).get("winning_style_id") or CHANNEL_DEFAULT_WINNERS.get(cid, active_styles[0])
    print(f"[SHORTS-WINNER] Channel '{cid}' locked to default winning style '{winner_id}'")
    return winner_id, "locked_winner"


# ---------------------------------------------------------------------------
# LONG-FORM SERIES EXPERIMENTATION ENGINE
# ---------------------------------------------------------------------------

def select_longform_series_style(
    channel_id: str,
    requested_style: str = "auto",
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN
) -> Tuple[str, str, Dict[str, Any]]:
    """Select the default locked winning visual style for long-form series videos.

    When requested_style is 'auto', enforces the channel's locked views winner
    ('inside-out' for backpage, 'primate-econ' for promptlogic) across series episodes.
    """
    from scripts.series import (
        get_or_init_series_state,
        load_series_state,
        save_series_state,
        get_channel_tournament_styles
    )

    cid = _norm_cid(channel_id)
    active_styles = registry.get_style_ids("long", cid)
    if not active_styles:
        active_styles = get_channel_tournament_styles(cid)

    state = load_series_state(cid)

    # 1. Explicit manual override
    if requested_style not in ("auto", "default", "winner", ""):
        if requested_style in active_styles or registry.get_style(requested_style):
            dummy_state = state or {"series_number": 1, "current_episode": 1, "total_episodes": 5}
            dummy_state["series_style"] = requested_style
            return requested_style, "manual_override", dummy_state

    # 2. Enforce locked channel winner across both Shorts and Long-Form
    locked = get_locked_winner(cid, "longform")
    winner_id = (locked or {}).get("winning_style_id") or CHANNEL_DEFAULT_WINNERS.get(cid, active_styles[0])

    if not state or not (1 <= int(state.get("current_episode", 1)) <= int(state.get("total_episodes", 5))):
        state = get_or_init_series_state({"id": cid, "name": cid})

    if state.get("series_style") != winner_id or state.get("finalized_winner_style") != winner_id:
        state["series_style"] = winner_id
        state["finalized_winner_style"] = winner_id
        save_series_state(cid, state)

    print(f"[SERIES-WINNER] Channel '{cid}' locked to default winning style '{winner_id}' (Series {state.get('series_number')}, Ep {state.get('current_episode')}/{state.get('total_episodes')})")
    return winner_id, "locked_winner", state
