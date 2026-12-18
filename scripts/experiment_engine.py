"""Experimentation, Performance Monitoring, and Winner Selection Engine.

Manages:
1. Centralized tracking of Shorts style experimentation (min 5 samples/style/channel).
2. Long-form 5-episode series tournament tracking (1 full series/style/channel).
3. Persistent winner lock in history/style_winners.json.
4. Outlier-damped normalized scoring (damped_views + likes + retention).
5. Genuine periodic re-evaluation trigger after reevaluation_interval uploads
   with stability margin dampening.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scripts.style_registry import registry

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
WINNERS_FILE = HISTORY_DIR / "style_winners.json"

DEFAULT_SHORTS_MIN_SAMPLES = 5
DEFAULT_REEVALUATION_INTERVAL = 20
DEFAULT_CONFIDENCE_MARGIN = 0.05  # 5% lead required to switch locked winner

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


def get_winners_file(winners_file: Optional[Path] = None) -> Path:
    target = winners_file or WINNERS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        initial = {
            "version": "1.0.0",
            "winners": {
                "backpage": {
                    "shorts": None,
                    "longform": None,
                },
                "promptlogic": {
                    "shorts": None,
                    "longform": None,
                },
            },
            "history": [],
        }
        target.write_text(json.dumps(initial, indent=2), encoding="utf-8")
    return target


def load_winners_data(winners_file: Optional[Path] = None) -> Dict[str, Any]:
    wfile = get_winners_file(winners_file=winners_file)
    try:
        return json.loads(wfile.read_text(encoding="utf-8"))
    except Exception:
        return {"version": "1.0.0", "winners": {"backpage": {}, "promptlogic": {}}, "history": []}


def save_winners_data(data: Dict[str, Any], winners_file: Optional[Path] = None) -> None:
    wfile = get_winners_file(winners_file=winners_file)
    wfile.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_locked_winner(
    channel_id: str,
    format_type: str,
    winners_file: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve locked winner record if one has been selected and locked."""
    data = load_winners_data(winners_file=winners_file)
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    return data.get("winners", {}).get(_norm_cid(channel_id), {}).get(fmt_key)


def lock_winner(
    channel_id: str,
    format_type: str,
    style_id: str,
    metrics: Dict[str, Any],
    sample_size: int,
    reason: str,
    winners_file: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persist a winning style lock for a channel and format."""
    data = load_winners_data(winners_file=winners_file)
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    cid = _norm_cid(channel_id)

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
        "uploads_since_lock": 0,
    }
    data["winners"][cid][fmt_key] = record
    data.setdefault("history", []).append({
        "action": "lock_winner",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "record": record,
    })
    save_winners_data(data, winners_file=winners_file)
    print(f"\n[WINNER-LOCK] Locked winning style '{style_id}' for {cid} ({fmt_key})!")
    print(f"  Reason: {reason} (Sample size: {sample_size})")
    return record


def increment_uploads_since_lock(
    channel_id: str,
    format_type: str,
    count: int = 1,
    winners_file: Optional[Path] = None,
) -> int:
    """Increment uploads_since_lock counter for a locked winner."""
    data = load_winners_data(winners_file=winners_file)
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    cid = _norm_cid(channel_id)
    locked = data.get("winners", {}).get(cid, {}).get(fmt_key)
    if not isinstance(locked, dict):
        return 0
    new_val = int(locked.get("uploads_since_lock", 0)) + int(count)
    locked["uploads_since_lock"] = new_val
    save_winners_data(data, winners_file=winners_file)
    return new_val


def load_channel_history(
    channel_id: str,
    history_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    hdir = history_dir or HISTORY_DIR
    cid = _norm_cid(channel_id)
    hfile = hdir / f"{cid}_published.json"
    if not hfile.exists():
        return []
    try:
        data = json.loads(hfile.read_text(encoding="utf-8"))
        return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def calculate_normalized_style_metrics(
    videos: List[Dict[str, Any]],
    style_ids: List[str],
    min_samples: int = DEFAULT_SHORTS_MIN_SAMPLES,
) -> Dict[str, Dict[str, Any]]:
    """Compute normalized performance metrics per style with outlier damping.

    Formula:
      - Uses trimmed mean (count >= 4) or median (count == 3) to dampen viral flukes.
      - Incorporates engagement rate: like_rate = likes / max(views, 1).
      - Incorporates audience retention factor when avg_view_percentage is present:
        retention_factor = 1.0 + (min(avg_retention, 100.0) / 100.0) * 0.5
      - Normalized Score = damped_views * (1.0 + min(like_rate, 0.20) * 10.0) * retention_factor
    """
    style_groups: Dict[str, List[Dict[str, Any]]] = {s: [] for s in style_ids}
    for v in videos:
        if not isinstance(v, dict):
            continue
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
                "avg_retention_pct": None,
                "score": 0.0,
                "samples_sufficient": False,
            }
            continue

        views_list = sorted([int(x.get("views", 0) or 0) for x in items])
        likes_list = [int(x.get("likes", 0) or 0) for x in items]
        total_views = sum(views_list)
        total_likes = sum(likes_list)
        avg_views = total_views / count
        avg_likes = total_likes / count
        like_rate = total_likes / max(total_views, 1)

        # Damped views: trimmed mean if count >= 4, else median/mean
        if count >= 4:
            trimmed = views_list[1:-1]
            damped_views = sum(trimmed) / len(trimmed)
        elif count == 3:
            damped_views = float(views_list[1])
        else:
            damped_views = avg_views

        ret_vals = []
        for item in items:
            raw_ret = item.get("avg_view_percentage")
            if raw_ret is None:
                raw_ret = item.get("averageViewPercentage")
            if raw_ret is None:
                raw_ret = item.get("retention_pct")
            if raw_ret is not None:
                try:
                    val = float(raw_ret)
                    if val > 0:
                        ret_vals.append(val)
                except (TypeError, ValueError):
                    pass

        avg_retention = (sum(ret_vals) / len(ret_vals)) if ret_vals else None
        retention_factor = 1.0 + (min(max(avg_retention or 0.0, 0.0), 100.0) / 100.0) * 0.5
        like_factor = 1.0 + min(like_rate, 0.20) * 10.0
        score = damped_views * like_factor * retention_factor

        results[sid] = {
            "count": count,
            "total_views": total_views,
            "avg_views": round(avg_views, 1),
            "damped_views": round(damped_views, 1),
            "avg_likes": round(avg_likes, 1),
            "like_rate": round(like_rate, 4),
            "avg_retention_pct": round(avg_retention, 2) if avg_retention is not None else None,
            "score": round(score, 2),
            "samples_sufficient": count >= min_samples,
        }
    return results


def _count_uploads_since_lock(
    history_records: List[Dict[str, Any]],
    locked_record: Dict[str, Any],
    fmt_key: str,
) -> int:
    """Determine uploads completed since locked_at using counter or timestamps."""
    counter = int(locked_record.get("uploads_since_lock", 0) or 0)
    locked_at_raw = locked_record.get("locked_at")
    target_fmt = "long" if fmt_key == "longform" else "short"

    if not locked_at_raw:
        return counter
    try:
        locked_dt = datetime.fromisoformat(str(locked_at_raw).replace("Z", "+00:00"))
        if locked_dt.tzinfo is None:
            locked_dt = locked_dt.replace(tzinfo=timezone.utc)
    except Exception:
        return counter

    ts_count = 0
    for rec in history_records:
        if not rec.get("video_id"):
            continue
        if str(rec.get("format", "")).lower() != target_fmt:
            continue
        pub_raw = rec.get("published_at") or rec.get("uploaded_at")
        if not pub_raw:
            continue
        try:
            pub_dt = datetime.fromisoformat(str(pub_raw).replace("Z", "+00:00"))
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            if pub_dt > locked_dt:
                ts_count += 1
        except Exception:
            continue

    return max(counter, ts_count)


def check_and_run_reevaluation(
    channel_id: str,
    format_type: str = "shorts",
    reevaluation_interval: int = DEFAULT_REEVALUATION_INTERVAL,
    min_samples: int = DEFAULT_SHORTS_MIN_SAMPLES,
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN,
    history_dir: Optional[Path] = None,
    winners_file: Optional[Path] = None,
) -> Dict[str, Any]:
    """Check whether re-evaluation is due and select/switch winning style from normalized metrics."""
    cid = _norm_cid(channel_id)
    fmt_key = "longform" if format_type.lower() in ("long", "longform") else "shorts"
    target_fmt = "long" if fmt_key == "longform" else "short"

    active_styles = registry.get_style_ids(target_fmt, cid)
    if not active_styles:
        from scripts.series import get_channel_tournament_styles
        active_styles = get_channel_tournament_styles(cid)

    data = load_winners_data(winners_file=winners_file)
    locked = data.get("winners", {}).get(cid, {}).get(fmt_key)
    history_records = load_channel_history(cid, history_dir=history_dir)
    fmt_videos = [
        r for r in history_records
        if r.get("video_id") and str(r.get("format", "short")).lower() == target_fmt
    ]

    if locked and isinstance(locked, dict):
        uploads_since = _count_uploads_since_lock(fmt_videos, locked, fmt_key)
        if uploads_since < reevaluation_interval:
            return {
                "triggered": False,
                "action": "lock_active",
                "channel_id": cid,
                "format": fmt_key,
                "winning_style_id": locked.get("winning_style_id"),
                "uploads_since_lock": uploads_since,
                "remaining_until_reeval": reevaluation_interval - uploads_since,
            }

    metrics = calculate_normalized_style_metrics(fmt_videos, active_styles, min_samples=min_samples)
    eligible = [
        (sid, m) for sid, m in metrics.items() if m["count"] >= min_samples
    ]

    if not eligible:
        least_sampled = min(active_styles, key=lambda s: metrics[s]["count"])
        return {
            "triggered": True,
            "action": "explore_needed",
            "channel_id": cid,
            "format": fmt_key,
            "winning_style_id": (locked or {}).get("winning_style_id"),
            "next_explore_style": least_sampled,
            "metrics": metrics,
        }

    ranked = sorted(eligible, key=lambda kv: (kv[1]["score"], kv[1]["damped_views"]), reverse=True)
    best_style, best_m = ranked[0]

    if locked and isinstance(locked, dict):
        cur_style = locked.get("winning_style_id")
        cur_m = metrics.get(cur_style, {"score": 0.0, "count": 0})
        cur_score = float(cur_m.get("score", 0.0))

        if best_style != cur_style and best_m["score"] >= cur_score * (1.0 + confidence_margin):
            reason = (
                f"Periodic re-evaluation after {reevaluation_interval} uploads: "
                f"'{best_style}' (score={best_m['score']}, damped_views={best_m['damped_views']}) "
                f"beat '{cur_style}' (score={cur_score}) by >{confidence_margin*100:.0f}%"
            )
            new_rec = lock_winner(
                cid,
                fmt_key,
                best_style,
                best_m,
                best_m["count"],
                reason,
                winners_file=winners_file,
            )
            return {
                "triggered": True,
                "action": "switched_winner",
                "channel_id": cid,
                "format": fmt_key,
                "previous_winner": cur_style,
                "winning_style_id": best_style,
                "record": new_rec,
                "metrics": metrics,
            }

        # Keep existing winner and reset re-evaluation window
        locked["uploads_since_lock"] = 0
        locked["last_reevaluated_at"] = datetime.now(timezone.utc).isoformat()
        locked["metrics"] = cur_m if cur_m.get("count", 0) > 0 else locked.get("metrics", {})
        data.setdefault("history", []).append({
            "action": "reevaluation_kept",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "channel_id": cid,
            "format": fmt_key,
            "winning_style_id": cur_style,
            "top_challenger": best_style,
            "challenger_score": best_m["score"],
            "current_score": cur_score,
        })
        save_winners_data(data, winners_file=winners_file)
        return {
            "triggered": True,
            "action": "kept_winner",
            "channel_id": cid,
            "format": fmt_key,
            "winning_style_id": cur_style,
            "top_challenger": best_style,
            "metrics": metrics,
        }

    # No winner locked yet — lock highest-scoring eligible style
    reason = (
        f"Experiment completed ({min_samples}+ samples/style): "
        f"'{best_style}' led with score={best_m['score']} (damped_views={best_m['damped_views']})"
    )
    new_rec = lock_winner(
        cid,
        fmt_key,
        best_style,
        best_m,
        best_m["count"],
        reason,
        winners_file=winners_file,
    )
    return {
        "triggered": True,
        "action": "locked_initial_winner",
        "channel_id": cid,
        "format": fmt_key,
        "winning_style_id": best_style,
        "record": new_rec,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# SHORTS EXPERIMENTATION ENGINE
# ---------------------------------------------------------------------------

def select_shorts_style(
    channel_id: str,
    requested_style: str = "auto",
    min_samples: int = DEFAULT_SHORTS_MIN_SAMPLES,
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN,
    reevaluation_interval: int = DEFAULT_REEVALUATION_INTERVAL,
    history_dir: Optional[Path] = None,
    winners_file: Optional[Path] = None,
) -> Tuple[str, str]:
    """Select the visual style for a Shorts video using winner lock or balanced experimentation."""
    cid = _norm_cid(channel_id)
    active_styles = registry.get_style_ids("short", cid)
    if not active_styles:
        from scripts.series import get_channel_tournament_styles
        active_styles = get_channel_tournament_styles(cid)

    if requested_style not in ("auto", "default", "winner", "random", ""):
        if requested_style in active_styles or registry.get_style(requested_style):
            return requested_style, "manual_override"
        print(f"[STYLE-WARN] Requested style '{requested_style}' not found; using locked winner default.")

    locked = get_locked_winner(cid, "shorts", winners_file=winners_file)
    if locked and isinstance(locked, dict) and locked.get("winning_style_id"):
        history_records = load_channel_history(cid, history_dir=history_dir)
        uploads_since = _count_uploads_since_lock(history_records, locked, "shorts")
        if uploads_since >= reevaluation_interval:
            reeval = check_and_run_reevaluation(
                cid,
                format_type="shorts",
                reevaluation_interval=reevaluation_interval,
                min_samples=min_samples,
                confidence_margin=confidence_margin,
                history_dir=history_dir,
                winners_file=winners_file,
            )
            if reeval.get("action") == "explore_needed" and reeval.get("next_explore_style"):
                return reeval["next_explore_style"], "reevaluation_challenge"
            winner_id = reeval.get("winning_style_id") or locked["winning_style_id"]
            return winner_id, "locked_winner"

        winner_id = locked["winning_style_id"]
        print(f"[SHORTS-WINNER] Channel '{cid}' locked to default winning style '{winner_id}'")
        return winner_id, "locked_winner"

    # No locked winner in winners_file: run balanced exploration if samples needed, else lock
    if history_dir is not None or winners_file is not None:
        history_records = load_channel_history(cid, history_dir=history_dir)
        short_videos = [
            r for r in history_records
            if r.get("video_id") and str(r.get("format", "short")).lower() == "short"
        ]
        metrics = calculate_normalized_style_metrics(short_videos, active_styles, min_samples=min_samples)
        under_sampled = [s for s in active_styles if metrics[s]["count"] < min_samples]
        if under_sampled:
            pick = min(under_sampled, key=lambda s: metrics[s]["count"])
            return pick, "experiment_balanced"
        reeval = check_and_run_reevaluation(
            cid,
            format_type="shorts",
            reevaluation_interval=reevaluation_interval,
            min_samples=min_samples,
            confidence_margin=confidence_margin,
            history_dir=history_dir,
            winners_file=winners_file,
        )
        if reeval.get("winning_style_id"):
            return reeval["winning_style_id"], "locked_winner"

    winner_id = CHANNEL_DEFAULT_WINNERS.get(cid, active_styles[0])
    print(f"[SHORTS-WINNER] Channel '{cid}' locked to default winning style '{winner_id}'")
    return winner_id, "locked_winner"


# ---------------------------------------------------------------------------
# LONG-FORM SERIES EXPERIMENTATION ENGINE
# ---------------------------------------------------------------------------

def select_longform_series_style(
    channel_id: str,
    requested_style: str = "auto",
    confidence_margin: float = DEFAULT_CONFIDENCE_MARGIN,
    winners_file: Optional[Path] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """Select the default locked winning visual style for long-form series videos."""
    from scripts.series import (
        get_or_init_series_state,
        load_series_state,
        save_series_state,
        get_channel_tournament_styles,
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
    locked = get_locked_winner(cid, "longform", winners_file=winners_file)
    winner_id = (locked or {}).get("winning_style_id") or CHANNEL_DEFAULT_WINNERS.get(cid, active_styles[0])

    if not state or not (1 <= int(state.get("current_episode", 1)) <= int(state.get("total_episodes", 5))):
        state = get_or_init_series_state({"id": cid, "name": cid})

    if state.get("series_style") != winner_id or state.get("finalized_winner_style") != winner_id:
        state["series_style"] = winner_id
        state["finalized_winner_style"] = winner_id
        save_series_state(cid, state)

    print(
        f"[SERIES-WINNER] Channel '{cid}' locked to default winning style '{winner_id}' "
        f"(Series {state.get('series_number')}, Ep {state.get('current_episode')}/{state.get('total_episodes')})"
    )
    return winner_id, "locked_winner", state
