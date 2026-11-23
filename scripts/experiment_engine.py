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
    return data.get("winners", {}).get(channel_id.lower(), {}).get(fmt_key)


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

        score = damped_views * (1.0 + min(like_rate, 0.20) * 10.0)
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
    """Select the appropriate style for a Shorts video.

    Returns:
      (chosen_style_id, selection_mode) where selection_mode is one of:
      - 'manual_override'
      - 'locked_winner'
      - 'experiment_balanced'
      - 'reevaluation_challenge'
    """
    active_styles = registry.get_style_ids("short", channel_id)
    if not active_styles:
        active_styles = ["stick-story", "inside-out", "deep-dive", "paper-atlas", "night-file", "tall-tale"]

    if requested_style != "auto":
        if requested_style in active_styles:
            return requested_style, "manual_override"
        print(f"[STYLE-WARN] Requested style '{requested_style}' is not in active registry; using auto selection.")

    # 1. Check if a winner is already locked
    locked = get_locked_winner(channel_id, "shorts")
    if locked:
        winner_id = locked["winning_style_id"]
        # Increment usage counter
        data = load_winners_data()
        entry = data.get("winners", {}).get(channel_id.lower(), {}).get("shorts")
        if entry:
            entry["uploads_since_lock"] = entry.get("uploads_since_lock", 0) + 1
            save_winners_data(data)

            # Check if periodic re-evaluation is triggered
            if entry["uploads_since_lock"] >= DEFAULT_REEVALUATION_INTERVAL:
                print(f"[STYLE-REEVAL] Periodic re-evaluation threshold ({DEFAULT_REEVALUATION_INTERVAL} uploads) reached for {channel_id} Shorts.")
                # Run evaluation to verify winner stability
                history = [v for v in load_channel_history(channel_id) if v.get("format", "short") == "short"]
                metrics = calculate_normalized_style_metrics(history, active_styles)
                ranked = sorted(active_styles, key=lambda s: metrics[s]["score"], reverse=True)
                top = ranked[0]
                if top != winner_id and metrics[top]["score"] > metrics[winner_id]["score"] * (1.0 + confidence_margin):
                    reason = f"Re-evaluation challenger '{top}' outperformed locked winner '{winner_id}' by >{confidence_margin*100}%"
                    lock_winner(channel_id, "shorts", top, metrics[top], metrics[top]["count"], reason)
                    return top, "reevaluation_challenge"
                else:
                    entry["uploads_since_lock"] = 0
                    save_winners_data(data)

        if winner_id in active_styles:
            return winner_id, "locked_winner"

    # 2. Experiment Phase: Evaluate existing published Shorts
    history = [v for v in load_channel_history(channel_id) if v.get("format", "short") == "short"]
    metrics = calculate_normalized_style_metrics(history, active_styles)

    # Check if experiment is complete (all active styles have >= min_samples)
    incomplete_styles = [s for s in active_styles if metrics[s]["count"] < min_samples]
    if incomplete_styles:
        # Balanced distribution: select the style with the lowest count
        incomplete_styles.sort(key=lambda s: (metrics[s]["count"], s))
        chosen = incomplete_styles[0]
        curr_count = metrics[chosen]["count"]
        print(f"[SHORTS-EXP] Channel '{channel_id}' in Experiment Phase ({len(active_styles) - len(incomplete_styles)}/{len(active_styles)} styles completed >= {min_samples} samples)")
        print(f"  Selecting style '{chosen}' (current samples: {curr_count}/{min_samples}) for balanced exposure.")
        return chosen, "experiment_balanced"

    # All styles have reached min_samples: evaluate and lock winner!
    for s in active_styles:
        metrics[s]["samples_sufficient"] = True

    ranked = sorted(active_styles, key=lambda s: metrics[s]["score"], reverse=True)
    winner_style = ranked[0]
    runner_up = ranked[1] if len(ranked) > 1 else None

    lead_pct = 0.0
    if runner_up and metrics[runner_up]["score"] > 0:
        lead_pct = (metrics[winner_style]["score"] - metrics[runner_up]["score"]) / metrics[runner_up]["score"]

    reason = (
        f"Experiment cycle complete ({min_samples}+ samples per style). "
        f"Winner '{winner_style}' scored {metrics[winner_style]['score']:.1f} "
        f"(avg {metrics[winner_style]['avg_views']:.1f} views, {metrics[winner_style]['like_rate']*100:.1f}% likes), "
        f"leading runner-up '{runner_up}' by {lead_pct*100:.1f}%."
    )
    lock_winner(channel_id, "shorts", winner_style, metrics[winner_style], metrics[winner_style]["count"], reason)
    return winner_style, "locked_winner"


# ---------------------------------------------------------------------------
# LONG-FORM SERIES EXPERIMENTATION ENGINE
# ---------------------------------------------------------------------------

def select_longform_series_style(
    channel_id: str,
    requested_style: str = "auto",
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN
) -> Tuple[str, str, Dict[str, Any]]:
    """Select the visual style for a long-form 5-episode series.

    Strict Requirements:
      - All 5 episodes of a single series MUST use the same style ID.
      - If an in-progress series exists (episodes 1-5), preserve and return its style!
      - If series is complete or new series requested, tournament tests next untested style.
      - Once all styles have completed a 5-episode series, winner is locked.

    Returns:
      (chosen_style_id, selection_mode, series_state)
    """
    from scripts.series import (
        get_or_init_series_state,
        load_series_state,
        SERIES_TOURNAMENT_STYLES
    )

    active_styles = registry.get_style_ids("long", channel_id)
    if not active_styles:
        active_styles = list(SERIES_TOURNAMENT_STYLES)

    # 1. Check existing in-progress series state
    state = load_series_state(channel_id)
    if state:
        cur_ep = int(state.get("current_episode", 1))
        tot_ep = int(state.get("total_episodes", 5))
        if 1 <= cur_ep <= tot_ep:
            series_style = state.get("series_style")
            if series_style:
                print(f"[SERIES-RESUME] Resuming active series '{state.get('series_title')}' (Episode {cur_ep}/{tot_ep}) with locked series style: '{series_style}'")
                return series_style, "series_in_progress", state

    # 2. Check manual override
    if requested_style != "auto" and requested_style in active_styles:
        dummy_state = state or {"series_number": 1, "current_episode": 1, "total_episodes": 5}
        dummy_state["series_style"] = requested_style
        return requested_style, "manual_override", dummy_state

    # 3. Check if long-form winner is locked
    locked = get_locked_winner(channel_id, "longform")
    if locked:
        winner_id = locked["winning_style_id"]
        if winner_id in active_styles:
            init_state = get_or_init_series_state({"id": channel_id, "name": channel_id})
            init_state["series_style"] = winner_id
            return winner_id, "locked_winner", init_state

    # 4. Long-form Tournament Exploration:
    # Check which styles have completed full 5-episode series
    tested_styles = list(state.get("tested_series_styles", [])) if state else []
    untested = [s for s in active_styles if s not in tested_styles]

    if untested:
        chosen_style = untested[0]
        init_state = get_or_init_series_state({"id": channel_id, "name": channel_id})
        init_state["series_style"] = chosen_style
        print(f"[SERIES-EXP] Channel '{channel_id}' Tournament Phase: Testing untested style '{chosen_style}' ({len(tested_styles)}/{len(active_styles)} completed)")
        return chosen_style, "tournament_exploration", init_state

    # All styles have completed full series: evaluate aggregate series performance!
    history = [v for v in load_channel_history(channel_id) if v.get("format", "long") == "long"]
    metrics = calculate_normalized_style_metrics(history, active_styles)
    ranked = sorted(active_styles, key=lambda s: metrics[s]["score"], reverse=True)
    winner_style = ranked[0]
    runner_up = ranked[1] if len(ranked) > 1 else None

    reason = (
        f"Long-form tournament complete (all {len(active_styles)} styles completed full 5-episode series). "
        f"Winner '{winner_style}' scored {metrics[winner_style]['score']:.1f} across long-form series."
    )
    lock_winner(channel_id, "longform", winner_style, metrics[winner_style], metrics[winner_style]["count"], reason)
    init_state = get_or_init_series_state({"id": channel_id, "name": channel_id})
    init_state["series_style"] = winner_style
    return winner_style, "locked_winner", init_state
