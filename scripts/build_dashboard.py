#!/usr/bin/env python3
"""Operational Control Center Dashboard Aggregator & Static HTML Renderer.

Aggregates:
- channels/*.json
- history/*_published.json
- history/series_state_*.json
- history/story_bible_*.json
- history/jobs_state.json
- history/cost_ledger.json
- history/alerts.json
- history/analytics_insights_*.json
- history/worker_health.json
- history/style_winners.json
- topics/*_queue.txt

Outputs:
- dashboard/status.json
- dashboard/index.html (self-contained responsive editorial UI, zero external JS CDNs)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parent.parent
CHANNELS_DIR = ROOT_DIR / "channels"
HISTORY_DIR = ROOT_DIR / "history"
TOPICS_DIR = ROOT_DIR / "topics"
DASHBOARD_DIR = ROOT_DIR / "dashboard"

VOICE_PROVIDER_DISPLAY = (
    ("gemini_tts", "Gemini TTS"),
    ("edge_tts", "Edge-TTS"),
    ("elevenlabs", "ElevenLabs"),
    ("google_cloud_tts", "Google Cloud TTS"),
    ("kokoro", "Kokoro-82M"),
)

SENSITIVE_KEY_TOKENS = (
    "refresh_token",
    "access_token",
    "client_secret",
    "api_key",
    "password",
    "private_key",
    "webhook_url",
    "authorization",
)


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _sanitize_public_data(obj: Any) -> Any:
    """Recursively strip any credential/secret keys before persisting dashboard status."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(tok in kl for tok in SENSITIVE_KEY_TOKENS):
                continue
            if kl == "token":
                continue
            cleaned[k] = _sanitize_public_data(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_public_data(x) for x in obj]
    return obj


def _parse_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _compute_next_slot(
    utc_hhmmss: Optional[str],
    published_records: List[Dict[str, Any]],
    fmt: str,
    now_utc: datetime,
    tz: ZoneInfo,
) -> Dict[str, Any]:
    if not utc_hhmmss:
        return {"configured": False}
    parts = [int(x) for x in str(utc_hhmmss).strip().split(":")]
    hh, mm = parts[0], parts[1]
    ss = parts[2] if len(parts) > 2 else 0

    occupied_dates = set()
    for rec in published_records:
        if str(rec.get("format", "")).lower() != fmt or not rec.get("video_id"):
            continue
        dt = _parse_dt(rec.get("publish_at") or rec.get("published_at"))
        if dt:
            occupied_dates.add(dt.astimezone(tz).date())

    today_local = now_utc.astimezone(tz).date()
    chosen_dt = None
    for day_offset in range(0, 14):
        target_date = today_local + timedelta(days=day_offset)
        cand = datetime(target_date.year, target_date.month, target_date.day, hh, mm, ss, tzinfo=timezone.utc)
        if cand.astimezone(tz).date() > target_date:
            cand -= timedelta(days=1)
        elif cand.astimezone(tz).date() < target_date:
            cand += timedelta(days=1)
        if target_date in occupied_dates:
            continue
        if cand >= now_utc - timedelta(minutes=5):
            chosen_dt = cand
            break

    if chosen_dt is None:
        chosen_dt = datetime(today_local.year, today_local.month, today_local.day, hh, mm, ss, tzinfo=timezone.utc) + timedelta(days=1)

    local_dt = chosen_dt.astimezone(tz)
    return {
        "configured": True,
        "slot_utc_hhmmss": utc_hhmmss,
        "next_utc": chosen_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "next_local": local_dt.strftime("%Y-%m-%d %I:%M %p %Z"),
        "today_covered": today_local in occupied_dates,
        "minutes_until": round((chosen_dt - now_utc).total_seconds() / 60.0, 1),
    }


def _load_channels(channels_dir: Path) -> Dict[str, Dict[str, Any]]:
    channels: Dict[str, Dict[str, Any]] = {}
    if not channels_dir.exists():
        return channels
    for p in sorted(channels_dir.glob("*.json")):
        if p.name in ("channels_config.json", "onthebackpage.json"):
            continue
        data = _read_json(p)
        if isinstance(data, dict) and data.get("id"):
            cid = str(data["id"]).lower()
            channels[cid] = data
    return channels


def _parse_queue_file(queue_path: Path) -> Dict[str, Any]:
    if not queue_path.exists():
        return {"short_count": 0, "long_count": 0, "total_count": 0, "short_items": [], "long_items": []}
    lines = [ln.strip() for ln in queue_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    shorts = [ln for ln in lines if ln.upper().startswith("[SHORT]")]
    longs = [ln for ln in lines if ln.upper().startswith("[LONG]")]
    other = [ln for ln in lines if not ln.upper().startswith("[SHORT]") and not ln.upper().startswith("[LONG]")]
    return {
        "short_count": len(shorts),
        "long_count": len(longs),
        "other_count": len(other),
        "total_count": len(lines),
        "short_items": shorts[:10],
        "long_items": longs[:10],
    }


def _summarize_story_bible(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {"present": False, "characters": [], "settings": [], "rules": [], "summary": "No story bible file yet."}
    chars = raw.get("characters", [])
    if isinstance(chars, dict):
        chars_list = [{"id": k, **(v if isinstance(v, dict) else {"name": str(v)})} for k, v in chars.items()]
    elif isinstance(chars, list):
        chars_list = chars
    else:
        chars_list = []

    settings = raw.get("settings") or raw.get("locations") or []
    if isinstance(settings, dict):
        settings_list = list(settings.keys())
    elif isinstance(settings, list):
        settings_list = settings
    else:
        settings_list = []

    rules = raw.get("rules") or raw.get("world_rules") or raw.get("continuity_rules") or []
    unresolved = raw.get("unresolved_plot_points") or []
    tone = raw.get("tone_profile") or {}
    return {
        "present": True,
        "universe": raw.get("universe") or raw.get("title") or raw.get("series_title") or "",
        "characters": chars_list[:10],
        "character_count": len(chars_list),
        "settings": settings_list[:10],
        "rules": rules[:6] if isinstance(rules, list) else [],
        "unresolved_plot_points": unresolved[:5] if isinstance(unresolved, list) else [],
        "aesthetic": tone.get("aesthetic", ""),
        "summary": raw.get("summary") or f"{len(chars_list)} recurring characters · {len(rules) if isinstance(rules, list) else 0} world rules.",
    }


def _summarize_costs(raw_ledger: Any, now_utc: datetime, tz: ZoneInfo) -> Dict[str, Any]:
    today_str = now_utc.astimezone(tz).strftime("%Y-%m-%d")
    month_prefix = now_utc.astimezone(tz).strftime("%Y-%m")
    daily_budget = float(os.environ.get("COST_DAILY_LIMIT_USD", "10.0") or 10.0)
    daily_quota_limit = int(os.environ.get("YT_DAILY_QUOTA_LIMIT", "10000") or 10000)

    entries: List[Dict[str, Any]] = []
    if isinstance(raw_ledger, dict):
        daily_budget = float(
            raw_ledger.get("daily_budget_usd")
            or raw_ledger.get("daily_limit_usd")
            or daily_budget
        )
        daily_quota_limit = int(
            raw_ledger.get("daily_quota_limit")
            or raw_ledger.get("yt_daily_quota_limit")
            or daily_quota_limit
        )
        if isinstance(raw_ledger.get("entries"), list):
            entries = [e for e in raw_ledger["entries"] if isinstance(e, dict)]
        elif isinstance(raw_ledger.get("records"), list):
            entries = [e for e in raw_ledger["records"] if isinstance(e, dict)]
    elif isinstance(raw_ledger, list):
        entries = [e for e in raw_ledger if isinstance(e, dict)]

    total_usd = 0.0
    today_usd = 0.0
    month_usd = 0.0
    quota_today = 0
    quota_total = 0
    by_service: Dict[str, float] = {}

    for e in entries:
        cost = float(e.get("cost_usd", e.get("usd", 0.0)) or 0.0)
        q_units = int(e.get("quota_units", e.get("youtube_quota_units", 0)) or 0)
        service = str(e.get("service", e.get("provider", "other")))
        ts = _parse_dt(e.get("timestamp") or e.get("created_at") or e.get("date"))
        total_usd += cost
        quota_total += q_units
        by_service[service] = round(by_service.get(service, 0.0) + cost, 4)
        if ts:
            local_day = ts.astimezone(tz).strftime("%Y-%m-%d")
            if local_day == today_str:
                today_usd += cost
                quota_today += q_units
            if local_day.startswith(month_prefix):
                month_usd += cost

    # Support pre-aggregated totals if cost_ledger.json stores them directly
    if isinstance(raw_ledger, dict) and not entries:
        total_usd = float(raw_ledger.get("total_usd", 0.0) or 0.0)
        today_usd = float(raw_ledger.get("today_usd", 0.0) or 0.0)
        month_usd = float(raw_ledger.get("month_usd", total_usd) or total_usd)
        quota_today = int(raw_ledger.get("quota_units_today", raw_ledger.get("quota_units_used", 0)) or 0)
        quota_total = int(raw_ledger.get("quota_units_used", quota_today) or quota_today)
        if isinstance(raw_ledger.get("by_service"), dict):
            by_service = raw_ledger["by_service"]

    return {
        "total_usd": round(total_usd, 4),
        "today_usd": round(today_usd, 4),
        "month_usd": round(month_usd, 4),
        "daily_budget_usd": daily_budget,
        "budget_pct": round(min(100.0, (today_usd / max(daily_budget, 0.01)) * 100.0), 1),
        "quota_units_today": quota_today,
        "quota_units_total": quota_total,
        "daily_quota_limit": daily_quota_limit,
        "quota_pct": round(min(100.0, (quota_today / max(daily_quota_limit, 1)) * 100.0), 1),
        "by_service": by_service,
        "entries": entries[-25:],
    }


def _summarize_jobs(raw_jobs: Any) -> Dict[str, Any]:
    if isinstance(raw_jobs, dict):
        items = raw_jobs.get("jobs", [])
        if not isinstance(items, list):
            items = list(raw_jobs.values()) if all(isinstance(v, dict) for v in raw_jobs.values()) else []
        active_job = raw_jobs.get("active_job")
    elif isinstance(raw_jobs, list):
        items = [j for j in raw_jobs if isinstance(j, dict)]
        active_job = None
    else:
        items = []
        active_job = None

    items = [j for j in items if isinstance(j, dict)]
    summary = {
        "total": len(items),
        "succeeded": sum(1 for j in items if j.get("status") in ("succeeded", "completed", "skipped_daily_limit")),
        "failed": sum(1 for j in items if j.get("status") in ("failed", "dead_letter")),
        "running": sum(1 for j in items if j.get("status") == "running"),
        "retrying": sum(1 for j in items if j.get("status") == "retrying"),
    }
    recent = sorted(
        items,
        key=lambda j: str(j.get("updated_at") or j.get("finished_at") or j.get("completed_at") or j.get("started_at") or ""),
        reverse=True,
    )[:25]
    failed = [j for j in recent if j.get("status") in ("failed", "dead_letter")]
    return {
        "summary": summary,
        "active_job": active_job,
        "recent": recent,
        "failed": failed,
    }


def collect_voice_providers_status(history_dir: Path) -> Dict[str, Any]:
    """Load discovered voice provider availability from voice_catalog_cache.json or voice_registry."""
    cache_path = history_dir / "voice_catalog_cache.json"
    raw_catalog = _read_json(cache_path, default=None)
    if not isinstance(raw_catalog, dict) or not isinstance(raw_catalog.get("providers"), dict):
        try:
            try:
                from scripts import voice_registry as vr
            except ImportError:
                import voice_registry as vr
            raw_catalog = vr.discover_voice_catalogs(
                use_cache=True,
                cache_path=cache_path,
                allow_network=False,
            )
        except Exception:
            raw_catalog = {}

    raw_providers = (raw_catalog or {}).get("providers") or {}
    providers_out: Dict[str, Dict[str, Any]] = {}
    for pid, label in VOICE_PROVIDER_DISPLAY:
        info = raw_providers.get(pid) if isinstance(raw_providers.get(pid), dict) else {}
        providers_out[pid] = {
            "id": pid,
            "label": label,
            "available": bool(info.get("available", False)),
            "configured": bool(info.get("configured", False)),
            "count": int(info.get("count", 0) or 0),
            "source": info.get("source"),
            "reason": info.get("reason"),
        }

    return {
        "fetched_at": (raw_catalog or {}).get("fetched_at"),
        "total_voices": int((raw_catalog or {}).get("total_voices", 0) or 0),
        "available_provider_count": sum(1 for p in providers_out.values() if p["available"]),
        "providers": providers_out,
    }


def collect_voice_registry_summary(history_dir: Path) -> Dict[str, Any]:
    """Load persistent per-channel character voice assignments from voice_registry.db / .json."""
    rows: List[Dict[str, Any]] = []
    db_path = history_dir / "voice_registry.db"
    json_path = history_dir / "voice_registry.json"

    if db_path.exists():
        try:
            try:
                from scripts import voice_registry as vr
            except ImportError:
                import voice_registry as vr
            rows = vr.get_channel_voice_registry(db_path=db_path)
        except Exception:
            rows = []

    if not rows:
        raw_json = _read_json(json_path, default={})
        if isinstance(raw_json, dict) and isinstance(raw_json.get("characters"), list):
            rows = [r for r in raw_json["characters"] if isinstance(r, dict)]
        elif isinstance(raw_json, list):
            rows = [r for r in raw_json if isinstance(r, dict)]

    normalized: List[Dict[str, Any]] = []
    by_channel: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        cid = str(r.get("channel_id") or "default").lower()
        status_val = str(r.get("status") or "active")
        locked_val = bool(r.get("locked", status_val == "active"))
        item = {
            "channel_id": cid,
            "character_id": str(r.get("character_id") or ""),
            "character_name": str(r.get("character_name") or r.get("character_id") or ""),
            "role": str(r.get("role") or ""),
            "provider": str(r.get("provider") or ""),
            "provider_voice_id": str(r.get("provider_voice_id") or r.get("voice_id") or ""),
            "voice_model_id": str(r.get("voice_model_id") or ""),
            "gender": str(r.get("gender") or ""),
            "age_group": str(r.get("age_group") or ""),
            "accent": str(r.get("accent") or ""),
            "timbre": str(r.get("timbre") or ""),
            "fallback_provider": str(r.get("fallback_provider") or "edge_tts"),
            "fallback_voice_id": str(r.get("fallback_voice_id") or ""),
            "kokoro_fallback_voice": str(r.get("kokoro_fallback_voice") or ""),
            "license_status": str(r.get("license_status") or "commercial_verified"),
            "youtube_monetization_ok": bool(r.get("youtube_monetization_ok", True)),
            "status": status_val,
            "locked": locked_val,
            "updated_at": r.get("updated_at"),
        }
        normalized.append(item)
        by_channel.setdefault(cid, []).append(item)

    return {
        "total_characters": len(normalized),
        "channels_covered": sorted(by_channel.keys()),
        "by_channel": by_channel,
        "characters": normalized,
    }


def enrich_status_with_voice_summary(status_data: Dict[str, Any], history_dir: Path) -> Dict[str, Any]:
    """Ensure status payloads (e.g. /api/status) include voice_providers and voice_registry summaries."""
    out = dict(status_data)
    if "voice_providers" not in out:
        out["voice_providers"] = collect_voice_providers_status(history_dir)
    if "voice_registry" not in out:
        out["voice_registry"] = collect_voice_registry_summary(history_dir)
    return _sanitize_public_data(out)


def _num_or_none(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return round(f, 2) if f == f else None
    except (TypeError, ValueError):
        return None


def _collect_render_telemetry(
    root_dir: Path,
    history_dir: Path,
    jobs_recent: Sequence[Dict[str, Any]],
    all_uploads: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Aggregate recent render performance & audio telemetry (FPS, render duration, LUFS, SNR, SFX)."""
    records: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    def _add_record(rec: Dict[str, Any]) -> None:
        fps = _num_or_none(rec.get("fps") or rec.get("avg_fps"))
        render_s = _num_or_none(rec.get("render_duration_s") or rec.get("elapsed_s") or rec.get("render_time_s"))
        lufs = _num_or_none(rec.get("lufs") or rec.get("integrated_lufs"))
        peak = _num_or_none(rec.get("true_peak_dbtp") or rec.get("peak_dbtp"))
        snr = _num_or_none(
            rec.get("dialogue_snr_db")
            or rec.get("dialogue_bgm_separation_db")
            or rec.get("dialogue_to_bgm_separation_db")
            or rec.get("snr_db")
        )
        sfx_raw = rec.get("sfx_count") or rec.get("sfx_event_count")
        sfx_cnt = int(sfx_raw) if sfx_raw is not None and not isinstance(sfx_raw, bool) else None
        if all(v is None for v in (fps, render_s, lufs, snr, sfx_cnt)):
            return
        label = str(rec.get("label") or rec.get("title") or rec.get("project") or rec.get("job_id") or "render")
        cid = str(rec.get("channel_id") or "-")
        ts = str(rec.get("timestamp") or rec.get("updated_at") or rec.get("rendered_at") or "")
        dedup_key = f"{cid}:{label}:{ts}"
        if dedup_key in seen_keys:
            return
        seen_keys.add(dedup_key)
        records.append({
            "label": label,
            "channel_id": cid,
            "format": str(rec.get("format") or "-").lower(),
            "fps": fps,
            "render_duration_s": render_s,
            "lufs": lufs,
            "true_peak_dbtp": peak,
            "dialogue_snr_db": snr,
            "sfx_count": sfx_cnt,
            "timestamp": ts,
        })

    # 1. Explicit history/render_telemetry.json (or qa_telemetry.json)
    for fname in ("render_telemetry.json", "qa_telemetry.json"):
        raw = _read_json(history_dir / fname, default=None)
        items = (
            raw.get("records") or raw.get("recent") or raw.get("renders") or []
            if isinstance(raw, dict)
            else (raw if isinstance(raw, list) else [])
        )
        for item in items:
            if isinstance(item, dict):
                _add_record(item)

    # 2. Job metadata / artifacts in jobs_state.json
    for j in jobs_recent:
        meta = j.get("metadata") if isinstance(j.get("metadata"), dict) else {}
        arts = j.get("artifacts") if isinstance(j.get("artifacts"), dict) else {}
        combined = {**arts, **meta}
        if combined:
            _add_record({
                **combined,
                "label": combined.get("title") or meta.get("topic") or j.get("job_id"),
                "channel_id": j.get("channel_id"),
                "format": j.get("format"),
                "timestamp": j.get("updated_at") or j.get("finished_at") or j.get("completed_at"),
            })

    # 3. Upload records carrying QA/render telemetry
    for u in all_uploads:
        _add_record({
            **u,
            "label": u.get("title") or u.get("video_id"),
            "timestamp": u.get("published_at") or u.get("publish_at"),
        })

    # 4. Bounded scan of recent project data directories (qa_report.json / mix_telemetry.json / sfx_plan.json)
    for parent_name in ("projects", "output"):
        p_root = root_dir / parent_name
        if not p_root.is_dir():
            continue
        try:
            proj_dirs = sorted(
                [d for d in p_root.iterdir() if d.is_dir() and (d / "data").is_dir()],
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )[:10]
        except OSError:
            proj_dirs = []
        for pdir in proj_dirs:
            qa_rep = _read_json(pdir / "data" / "qa_report.json", default={}) or {}
            mix_tel = _read_json(pdir / "data" / "mix_telemetry.json", default={}) or {}
            sfx_plan = _read_json(pdir / "data" / "sfx_plan.json", default={}) or {}
            r_tel = _read_json(pdir / "data" / "render_telemetry.json", default={}) or {}
            smooth = qa_rep.get("smoothness") if isinstance(qa_rep.get("smoothness"), dict) else {}
            aud = qa_rep.get("audio") if isinstance(qa_rep.get("audio"), dict) else {}
            vsfx = qa_rep.get("voice_and_sfx") if isinstance(qa_rep.get("voice_and_sfx"), dict) else {}
            _add_record({
                "label": pdir.name,
                "channel_id": r_tel.get("channel_id") or "-",
                "format": qa_rep.get("format") or r_tel.get("format") or "-",
                "fps": r_tel.get("fps") or smooth.get("avg_fps"),
                "render_duration_s": r_tel.get("render_duration_s") or r_tel.get("elapsed_s"),
                "lufs": aud.get("integrated_lufs") or mix_tel.get("integrated_lufs"),
                "true_peak_dbtp": aud.get("true_peak_dbtp") or mix_tel.get("true_peak_dbtp"),
                "dialogue_snr_db": (
                    aud.get("dialogue_bgm_separation_db")
                    or mix_tel.get("dialogue_bgm_separation_db")
                    or mix_tel.get("dialogue_snr_db")
                ),
                "sfx_count": (
                    vsfx.get("sfx_event_count")
                    if vsfx.get("sfx_event_count") is not None
                    else (len(sfx_plan.get("sfx_events") or []) if isinstance(sfx_plan, dict) and "sfx_events" in sfx_plan else None)
                ),
                "timestamp": r_tel.get("timestamp") or datetime.fromtimestamp(pdir.stat().st_mtime, tz=timezone.utc).isoformat(),
            })

    records.sort(key=lambda r: str(r.get("timestamp") or ""), reverse=True)
    recent = records[:15]

    def _avg(vals: List[Optional[float]]) -> Optional[float]:
        clean = [v for v in vals if v is not None]
        return round(sum(clean) / len(clean), 2) if clean else None

    sfx_vals = [r["sfx_count"] for r in recent if r.get("sfx_count") is not None]
    return {
        "count": len(recent),
        "summary": {
            "avg_fps": _avg([r.get("fps") for r in recent]),
            "avg_render_duration_s": _avg([r.get("render_duration_s") for r in recent]),
            "avg_lufs": _avg([r.get("lufs") for r in recent]),
            "avg_dialogue_snr_db": _avg([r.get("dialogue_snr_db") for r in recent]),
            "total_sfx_count": sum(sfx_vals) if sfx_vals else 0,
        },
        "recent": recent,
    }


def collect_dashboard_status(
    *,
    root_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    topics_dir: Optional[Path] = None,
    timezone_name: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Aggregate all operational files into a clean dashboard status payload."""
    rdir = root_dir or ROOT_DIR
    cdir = channels_dir or (rdir / "channels")
    hdir = history_dir or (rdir / "history")
    tdir = topics_dir or (rdir / "topics")
    tz_str = timezone_name or os.environ.get("WORKER_TIMEZONE", "Asia/Kolkata")
    tz = ZoneInfo(tz_str)
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    raw_channels = _load_channels(cdir)
    if not raw_channels:
        raw_channels = {
            "backpage": {"id": "backpage", "name": "The Back Page", "handle": "@onthebackpage"},
            "promptlogic": {"id": "promptlogic", "name": "Practical Tech & Career Lab", "handle": "@promptlogiclab"},
        }

    style_winners = _read_json(hdir / "style_winners.json", default={"winners": {}, "history": []})
    raw_alerts = _read_json(hdir / "alerts.json", default=[])
    alerts_list = raw_alerts.get("alerts", []) if isinstance(raw_alerts, dict) else (raw_alerts if isinstance(raw_alerts, list) else [])
    alerts_list = [a for a in alerts_list if isinstance(a, dict)]

    raw_jobs = _read_json(hdir / "jobs_state.json", default={"jobs": []})
    jobs_summary = _summarize_jobs(raw_jobs)

    raw_cost = _read_json(hdir / "cost_ledger.json", default={"entries": []})
    cost_summary = _summarize_costs(raw_cost, now, tz)

    raw_health = _read_json(hdir / "worker_health.json", default={})
    if not isinstance(raw_health, dict):
        raw_health = {}

    voice_providers = collect_voice_providers_status(hdir)
    voice_registry = collect_voice_registry_summary(hdir)

    last_hb = _parse_dt(raw_health.get("last_heartbeat"))
    hb_age_sec = round((now - last_hb).total_seconds(), 1) if last_hb else None
    worker_status = raw_health.get("status") or ("healthy" if (hb_age_sec is not None and hb_age_sec < 900) else "offline")

    channels_out: Dict[str, Any] = {}
    all_uploads: List[Dict[str, Any]] = []
    next_publish_slots: List[Dict[str, Any]] = []

    for cid, cfg in raw_channels.items():
        hist_rel = cfg.get("history_path")
        hfile = (hdir / f"{cid}_published.json") if history_dir is not None else (
            (rdir / hist_rel) if hist_rel else (hdir / f"{cid}_published.json")
        )
        raw_pub = _read_json(hfile, default=[])
        pub_records = [r for r in raw_pub if isinstance(r, dict) and r.get("video_id")] if isinstance(raw_pub, list) else []

        # Enrich upload records with normalized verification classification
        enriched_uploads: List[Dict[str, Any]] = []
        for rec in pub_records:
            v_status = rec.get("verification_status")
            if not v_status:
                if rec.get("verified_public") is True:
                    v_status = "VERIFIED_PUBLIC"
                elif rec.get("publish_at"):
                    pub_dt = _parse_dt(rec.get("publish_at"))
                    if pub_dt and now > pub_dt + timedelta(minutes=10) and rec.get("privacy") == "private":
                        v_status = "STUCK_PRIVATE"
                    elif rec.get("privacy") == "public":
                        v_status = "UNVERIFIED_PUBLIC"
                    else:
                        v_status = "SCHEDULED_WAITING"
                else:
                    v_status = "UNVERIFIED_PUBLIC" if rec.get("privacy") == "public" else "PRIVATE_OR_UNLISTED"

            item = {
                "channel_id": cid,
                "channel_name": cfg.get("name", cid),
                "video_id": rec.get("video_id"),
                "title": rec.get("title"),
                "format": str(rec.get("format") or "short").lower(),
                "style": rec.get("style"),
                "privacy": rec.get("privacy"),
                "publish_at": rec.get("publish_at"),
                "published_at": rec.get("published_at") or rec.get("uploaded_at"),
                "verified_public": bool(rec.get("verified_public", False)),
                "verified_at": rec.get("verified_at"),
                "verification_status": v_status,
                "verification_error": rec.get("verification_error"),
                "views": int(rec.get("views", 0) or 0),
                "likes": int(rec.get("likes", 0) or 0),
                "comments": int(rec.get("comments", 0) or 0),
                "avg_view_percentage": rec.get("avg_view_percentage"),
                "url": rec.get("url") or rec.get("watch_url") or f"https://youtu.be/{rec.get('video_id')}",
                "studio_url": rec.get("studio_url") or f"https://studio.youtube.com/video/{rec.get('video_id')}/edit",
            }
            enriched_uploads.append(item)
            all_uploads.append(item)

        series_raw = _read_json(hdir / f"series_state_{cid}.json", default={}) or {}
        story_bible_raw = _read_json(hdir / f"story_bible_{cid}.json", default=None)
        if story_bible_raw is None:
            story_bible_raw = _read_json(hdir / "story_bible.json", default=None)
        story_bible = _summarize_story_bible(story_bible_raw)

        queue_rel = cfg.get("queue_path")
        qfile = (tdir / f"{cid}_queue.txt") if topics_dir is not None else (
            (rdir / queue_rel) if queue_rel else (tdir / f"{cid}_queue.txt")
        )
        queue_info = _parse_queue_file(qfile)
        insights = _read_json(hdir / f"analytics_insights_{cid}.json", default={}) or {}

        next_long = _compute_next_slot(cfg.get("longform_publish_utc"), pub_records, "long", now, tz)
        next_short = _compute_next_slot(cfg.get("shorts_publish_utc"), pub_records, "short", now, tz)

        for fmt_key, slot_info in (("long", next_long), ("short", next_short)):
            if slot_info.get("configured"):
                next_publish_slots.append({
                    "channel_id": cid,
                    "channel_name": cfg.get("name", cid),
                    "handle": cfg.get("handle", ""),
                    "format": fmt_key,
                    **slot_info,
                })

        cur_ep = int(series_raw.get("current_episode", 1) or 1)
        tot_ep = int(series_raw.get("total_episodes", 5) or 5)
        completed_ep = min(tot_ep, max(0, cur_ep - 1))

        channels_out[cid] = {
            "id": cid,
            "name": cfg.get("name", cid),
            "handle": cfg.get("handle", ""),
            "channel_id": cfg.get("channel_id", ""),
            "self_declared_made_for_kids": bool(cfg.get("self_declared_made_for_kids", False)),
            "story_universe": cfg.get("story_universe") or cfg.get("target_audience", ""),
            "audience": cfg.get("audience") or cfg.get("target_audience", ""),
            "locked_style": cfg.get("locked_style") or cfg.get("default_style", "block-story"),
            "visual_style": cfg.get("visual_style", {}),
            "schedule": {
                "long_utc": cfg.get("longform_publish_utc"),
                "long_ist_label": cfg.get("longform_publish_ist_label"),
                "short_utc": cfg.get("shorts_publish_utc"),
                "short_ist_label": cfg.get("shorts_publish_ist_label"),
                "next_long": next_long,
                "next_short": next_short,
            },
            "series": {
                "series_number": series_raw.get("series_number", 1),
                "series_title": series_raw.get("series_title", "Not initialized"),
                "series_style": series_raw.get("series_style", cfg.get("locked_style", "block-story")),
                "series_playlist_id": series_raw.get("series_playlist_id"),
                "current_episode": cur_ep,
                "total_episodes": tot_ep,
                "episodes_completed": completed_ep,
                "episode_outline": series_raw.get("episode_outline", []),
            },
            "story_bible": story_bible,
            "queues": queue_info,
            "uploads": {
                "total_videos": len(enriched_uploads),
                "shorts_count": sum(1 for u in enriched_uploads if u["format"] == "short"),
                "long_count": sum(1 for u in enriched_uploads if u["format"] == "long"),
                "verified_public_count": sum(1 for u in enriched_uploads if u["verification_status"] == "VERIFIED_PUBLIC"),
                "scheduled_waiting_count": sum(1 for u in enriched_uploads if u["verification_status"] == "SCHEDULED_WAITING"),
                "stuck_private_count": sum(1 for u in enriched_uploads if u["verification_status"] == "STUCK_PRIVATE"),
                "processing_failed_count": sum(1 for u in enriched_uploads if u["verification_status"] == "PROCESSING_FAILED"),
                "total_views": sum(u["views"] for u in enriched_uploads),
                "total_likes": sum(u["likes"] for u in enriched_uploads),
                "recent": sorted(enriched_uploads, key=lambda x: str(x.get("published_at") or ""), reverse=True)[:12],
            },
            "analytics_insights": insights,
            "voice_cast": voice_registry.get("by_channel", {}).get(cid, []),
        }

    all_sorted = sorted(
        all_uploads,
        key=lambda x: str(x.get("publish_at") or x.get("published_at") or ""),
        reverse=True,
    )
    next_publish_slots.sort(key=lambda x: str(x.get("next_utc") or ""))

    render_telemetry = _collect_render_telemetry(
        rdir,
        hdir,
        jobs_summary.get("recent") or [],
        all_sorted,
    )

    open_alerts = [a for a in alerts_list if not a.get("resolved", False)]
    status_payload = {
        "generated_at": now.isoformat(),
        "timezone": tz_str,
        "channels": channels_out,
        "uploads": {
            "total": len(all_sorted),
            "verified_public_count": sum(1 for u in all_sorted if u["verification_status"] == "VERIFIED_PUBLIC"),
            "scheduled_waiting_count": sum(1 for u in all_sorted if u["verification_status"] == "SCHEDULED_WAITING"),
            "stuck_private_count": sum(1 for u in all_sorted if u["verification_status"] == "STUCK_PRIVATE"),
            "processing_failed_count": sum(1 for u in all_sorted if u["verification_status"] == "PROCESSING_FAILED"),
            "scheduled_waiting": [u for u in all_sorted if u["verification_status"] == "SCHEDULED_WAITING"][:30],
            "verified_public": [u for u in all_sorted if u["verification_status"] == "VERIFIED_PUBLIC"][:30],
            "stuck_private": [u for u in all_sorted if u["verification_status"] == "STUCK_PRIVATE"][:30],
            "processing_failed": [u for u in all_sorted if u["verification_status"] == "PROCESSING_FAILED"][:30],
            "recent_all": all_sorted[:50],
        },
        "jobs": jobs_summary,
        "costs": cost_summary,
        "alerts": sorted(open_alerts, key=lambda a: str(a.get("last_seen_at") or ""), reverse=True)[:50],
        "alerts_total_open": len(open_alerts),
        "worker_health": {
            "status": worker_status,
            "last_heartbeat": raw_health.get("last_heartbeat"),
            "heartbeat_age_seconds": hb_age_sec,
            "uptime_seconds": raw_health.get("uptime_seconds", 0),
            "pid": raw_health.get("pid"),
            "hostname": raw_health.get("hostname"),
            "timezone": raw_health.get("timezone", tz_str),
            "last_tick_duration_s": raw_health.get("last_tick_duration_s"),
            "missed_schedules": raw_health.get("missed_schedules", []),
            "active_job": raw_health.get("active_job") or jobs_summary.get("active_job"),
            "errors": raw_health.get("errors", []),
        },
        "next_publish_slots": next_publish_slots,
        "style_winners": style_winners,
        "voice_providers": voice_providers,
        "voice_registry": voice_registry,
        "render_telemetry": render_telemetry,
    }
    return _sanitize_public_data(status_payload)


def render_dashboard_html(status: Optional[Dict[str, Any]] = None) -> str:
    """Render a self-contained responsive editorial HTML dashboard with zero external JS CDNs."""
    payload = _sanitize_public_data(status or {})
    safe_json = json.dumps(payload).replace("</", "<\\/")
    generated_label = html.escape(str(payload.get("generated_at") or "Live fetch"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>YouTube Studio Operations Control Center</title>
  <style>
    :root {{
      --bg: #F6F7F9;
      --surface: #FFFFFF;
      --surface-alt: #F1F5F9;
      --border: #E2E8F0;
      --ink: #0F172A;
      --muted: #475569;
      --subtle: #64748B;
      --backpage: #D97706;
      --backpage-bg: #FEF3C7;
      --promptlogic: #2563EB;
      --promptlogic-bg: #DBEAFE;
      --ok: #059669;
      --ok-bg: #D1FAE5;
      --warn: #D97706;
      --warn-bg: #FEF3C7;
      --err: #DC2626;
      --err-bg: #FEE2E2;
      --radius: 12px;
      --shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      max-width: 1380px;
      margin: 0 auto;
      padding: 20px 24px 48px;
    }}
    header.topbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 20px;
      box-shadow: var(--shadow);
      margin-bottom: 18px;
    }}
    .brand h1 {{
      margin: 0;
      font-size: 1.25rem;
      font-weight: 700;
      letter-spacing: -0.02em;
    }}
    .brand .sub {{
      font-size: 0.84rem;
      color: var(--muted);
      margin-top: 2px;
    }}
    .topbar-controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }}
    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      background: var(--surface-alt);
      color: var(--muted);
      border: 1px solid var(--border);
    }}
    .pill.ok {{ background: var(--ok-bg); color: #065F46; border-color: #A7F3D0; }}
    .pill.warn {{ background: var(--warn-bg); color: #92400E; border-color: #FDE68A; }}
    .pill.err {{ background: var(--err-bg); color: #991B1B; border-color: #FECACA; }}
    .pill.info {{ background: var(--promptlogic-bg); color: #1E40AF; border-color: #BFDBFE; }}
    button.btn {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink);
      padding: 7px 13px;
      border-radius: 8px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
    }}
    button.btn:hover {{ background: var(--surface-alt); }}
    button.btn.active {{ background: var(--ink); color: #FFF; border-color: var(--ink); }}

    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .kpi {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
      box-shadow: var(--shadow);
    }}
    .kpi .label {{ font-size: 0.76rem; font-weight: 600; color: var(--subtle); text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi .value {{ font-size: 1.55rem; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
    .kpi .hint {{ font-size: 0.78rem; color: var(--muted); margin-top: 2px; }}

    .section-title {{
      font-size: 0.95rem;
      font-weight: 700;
      color: var(--ink);
      margin: 22px 0 10px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    .slots-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .slot-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 15px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .channels-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
      gap: 16px;
      margin-bottom: 18px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
    }}
    .channel-card.backpage {{ border-top: 4px solid var(--backpage); }}
    .channel-card.promptlogic {{ border-top: 4px solid var(--promptlogic); }}
    .ch-head {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .ch-head h2 {{ margin: 0; font-size: 1.12rem; }}
    .ch-meta {{ font-size: 0.8rem; color: var(--muted); }}
    .sub-box {{
      background: var(--surface-alt);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 11px 13px;
      margin-top: 12px;
    }}
    .sub-box h3 {{
      margin: 0 0 6px;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
    }}
    .ep-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }}
    .ep-pill {{
      font-size: 0.75rem;
      padding: 4px 8px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
    }}
    .ep-pill.done {{ background: var(--ok-bg); color: #065F46; border-color: #A7F3D0; }}
    .ep-pill.active {{ background: var(--promptlogic-bg); color: #1E40AF; border-color: #93C5FD; font-weight: 700; }}
    .bar-track {{
      width: 100%;
      height: 10px;
      background: var(--border);
      border-radius: 999px;
      overflow: hidden;
      margin: 6px 0;
    }}
    .bar-fill {{
      height: 100%;
      background: var(--promptlogic);
      border-radius: 999px;
      transition: width 0.25s ease;
    }}
    .bar-fill.warn {{ background: var(--warn); }}
    .bar-fill.err {{ background: var(--err); }}
    .bar-fill.ok {{ background: var(--ok); }}

    .two-col {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
      gap: 16px;
      margin-bottom: 18px;
    }}
    .table-wrap {{
      overflow-x: auto;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.84rem;
    }}
    th, td {{
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }}
    th {{
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--subtle);
      background: var(--surface-alt);
    }}
    tr:last-child td {{ border-bottom: none; }}
    a {{ color: var(--promptlogic); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    ul.clean {{ margin: 6px 0 0; padding-left: 18px; font-size: 0.82rem; color: var(--muted); }}
    .alert-item {{
      border: 1px solid var(--border);
      border-left: 4px solid var(--warn);
      border-radius: 8px;
      padding: 10px 12px;
      margin-bottom: 8px;
      background: #FFFBEB;
      font-size: 0.84rem;
    }}
    .alert-item.critical {{ border-left-color: var(--err); background: #FEF2F2; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 0.79rem; }}
    .empty {{ color: var(--subtle); font-size: 0.84rem; padding: 10px 0; }}
    @media (max-width: 720px) {{
      .channels-grid, .two-col {{ grid-template-columns: 1fr; }}
      .wrap {{ padding: 12px; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <div class="brand">
        <h1>YouTube Automation Control Center</h1>
        <div class="sub">Dual-Channel Cloud Production, Live Publication Verification &amp; Series Telemetry &middot; Snapshot: <span id="generated-at">{generated_label}</span></div>
      </div>
      <div class="topbar-controls">
        <span id="worker-badge" class="pill">Worker: checking...</span>
        <span id="tz-badge" class="pill info">TZ: Asia/Kolkata</span>
        <button class="btn" id="refresh-btn" type="button">Refresh Now</button>
      </div>
    </header>

    <section class="kpi-grid" id="kpi-grid"></section>

    <div class="section-title"><span>Next Publish Slots</span><span class="ch-meta" id="worker-hb-meta"></span></div>
    <section class="slots-grid" id="slots-grid"></section>

    <div class="section-title"><span>Channel Status, 5-Episode Series, Story Bible &amp; Queues</span></div>
    <section class="channels-grid" id="channels-grid"></section>

    <div class="section-title">
      <span>Uploads &amp; Live Publication Verification</span>
      <div id="upload-filters" style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn active" data-filter="all" type="button">All</button>
        <button class="btn" data-filter="VERIFIED_PUBLIC" type="button">Verified Public</button>
        <button class="btn" data-filter="SCHEDULED_WAITING" type="button">Scheduled Waiting</button>
        <button class="btn" data-filter="STUCK_PRIVATE" type="button">Stuck Private</button>
        <button class="btn" data-filter="PROCESSING_FAILED" type="button">Failed</button>
      </div>
    </div>
    <section class="table-wrap" style="margin-bottom:18px;">
      <table>
        <thead>
          <tr>
            <th>Channel</th>
            <th>Format</th>
            <th>Title &amp; Video</th>
            <th>Publish Slot</th>
            <th>Verification Status</th>
            <th>Metrics</th>
          </tr>
        </thead>
        <tbody id="uploads-tbody"></tbody>
      </table>
    </section>

    <section class="two-col">
      <div class="card">
        <div class="section-title" style="margin-top:0;"><span>Cost &amp; Quota Utilization</span></div>
        <div id="cost-panel"></div>
      </div>
      <div class="card">
        <div class="section-title" style="margin-top:0;"><span>Actionable Alerts &amp; Worker Health</span></div>
        <div id="alerts-panel"></div>
      </div>
    </section>

    <div class="section-title">
      <span>Voice Providers &amp; Persistent Character Voice Registry</span>
      <span class="ch-meta" id="voice-catalog-meta"></span>
    </div>
    <section class="slots-grid" id="voice-providers-grid" style="margin-bottom:12px;"></section>
    <section class="table-wrap" style="margin-bottom:18px;">
      <table>
        <thead>
          <tr>
            <th>Channel</th>
            <th>Character &amp; Role</th>
            <th>Provider &amp; Voice ID</th>
            <th>Gender / Accent</th>
            <th>Fallback Voice</th>
            <th>License &amp; Lock</th>
          </tr>
        </thead>
        <tbody id="voice-registry-tbody"></tbody>
      </table>
    </section>

    <div class="section-title">
      <span>Recent Render Performance &amp; Audio Telemetry</span>
      <span class="ch-meta" id="render-telemetry-summary"></span>
    </div>
    <section class="table-wrap" style="margin-bottom:18px;">
      <table>
        <thead>
          <tr>
            <th>Render / Project</th>
            <th>Channel / Format</th>
            <th>FPS</th>
            <th>Render Duration</th>
            <th>Loudness (LUFS / Peak)</th>
            <th>Dialogue SNR</th>
            <th>SFX Count</th>
          </tr>
        </thead>
        <tbody id="render-telemetry-tbody"></tbody>
      </table>
    </section>

    <div class="section-title"><span>Scheduler Jobs &amp; Retry History</span></div>
    <section class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Job ID</th>
            <th>Channel / Format</th>
            <th>Target Date</th>
            <th>Status</th>
            <th>Attempts</th>
            <th>Last Update / Error</th>
          </tr>
        </thead>
        <tbody id="jobs-tbody"></tbody>
      </table>
    </section>
  </div>

  <script id="dashboard-data" type="application/json">{safe_json}</script>
  <script>
    (function () {{
      let activeFilter = "all";
      let currentData = null;

      function esc(val) {{
        return String(val == null ? "" : val)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }}

      function statusBadge(st) {{
        if (st === "VERIFIED_PUBLIC" || st === "succeeded" || st === "completed" || st === "healthy") return '<span class="pill ok">' + esc(st) + '</span>';
        if (st === "SCHEDULED_WAITING" || st === "retrying" || st === "running" || st === "pending" || st === "skipped_daily_limit") return '<span class="pill info">' + esc(st) + '</span>';
        if (st === "STUCK_PRIVATE" || st === "degraded") return '<span class="pill warn">' + esc(st) + '</span>';
        if (st === "PROCESSING_FAILED" || st === "failed" || st === "dead_letter" || st === "offline") return '<span class="pill err">' + esc(st) + '</span>';
        return '<span class="pill">' + esc(st || "unknown") + '</span>';
      }}

      function render(data) {{
        if (!data || typeof data !== "object") return;
        currentData = data;

        const genEl = document.getElementById("generated-at");
        if (genEl && data.generated_at) genEl.textContent = data.generated_at;

        const wh = data.worker_health || {{}};
        const wb = document.getElementById("worker-badge");
        const wState = wh.status || "offline";
        wb.className = "pill " + (wState === "healthy" ? "ok" : (wState === "degraded" ? "warn" : "err"));
        wb.textContent = "Worker: " + wState;

        document.getElementById("tz-badge").textContent = "TZ: " + (data.timezone || "Asia/Kolkata");
        const hbMeta = document.getElementById("worker-hb-meta");
        hbMeta.textContent = wh.last_heartbeat ? ("Last heartbeat: " + wh.last_heartbeat) : "No worker heartbeat recorded yet";

        const ups = data.uploads || {{}};
        const jobs = (data.jobs && data.jobs.summary) || {{}};
        const costs = data.costs || {{}};
        const alertsCount = data.alerts_total_open || (data.alerts || []).length || 0;

        document.getElementById("kpi-grid").innerHTML = [
          {{ label: "Verified Public", val: ups.verified_public_count || 0, hint: "Confirmed live via videos.list" }},
          {{ label: "Scheduled Waiting", val: ups.scheduled_waiting_count || 0, hint: "Queued for publishAt slot" }},
          {{ label: "Stuck / Failed", val: (ups.stuck_private_count || 0) + (ups.processing_failed_count || 0), hint: alertsCount + " open alerts" }},
          {{ label: "Jobs Succeeded / Failed", val: (jobs.succeeded || 0) + " / " + (jobs.failed || 0), hint: (jobs.total || 0) + " total tracked runs" }},
          {{ label: "Spend Today / Month", val: "$" + Number(costs.today_usd || 0).toFixed(2) + " / $" + Number(costs.month_usd || 0).toFixed(2), hint: "Daily budget $" + Number(costs.daily_budget_usd || 5).toFixed(2) }},
          {{ label: "YT API Quota Today", val: (costs.quota_units_today || 0).toLocaleString(), hint: "of " + (costs.daily_quota_limit || 10000).toLocaleString() + " daily units" }},
        ].map(k => '<div class="kpi"><div class="label">' + esc(k.label) + '</div><div class="value">' + esc(k.val) + '</div><div class="hint">' + esc(k.hint) + '</div></div>').join("");

        const slots = data.next_publish_slots || [];
        document.getElementById("slots-grid").innerHTML = slots.length ? slots.map(s =>
          '<div class="slot-card">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;">' +
              '<strong>' + esc(s.channel_name) + ' &middot; ' + esc(String(s.format || "").toUpperCase()) + '</strong>' +
              (s.today_covered ? '<span class="pill ok">Today Covered</span>' : '<span class="pill info">Upcoming</span>') +
            '</div>' +
            '<div class="mono">' + esc(s.next_local || s.next_utc) + '</div>' +
            '<div class="ch-meta">UTC: ' + esc(s.next_utc) + ' (in ' + esc(s.minutes_until) + 'm)</div>' +
          '</div>'
        ).join("") : '<div class="empty">No publish slots configured.</div>';

        const chMap = data.channels || {{}};
        const chKeys = Object.keys(chMap);
        document.getElementById("channels-grid").innerHTML = chKeys.length ? chKeys.map(cid => {{
          const ch = chMap[cid];
          const ser = ch.series || {{}};
          const sb = ch.story_bible || {{}};
          const q = ch.queues || {{}};
          const u = ch.uploads || {{}};
          const ins = ch.analytics_insights || {{}};
          const outline = ser.episode_outline || [];
          const curEp = Number(ser.current_episode || 1);
          const totEp = Number(ser.total_episodes || 5);
          const pct = Math.min(100, Math.round((Number(ser.episodes_completed || 0) / Math.max(totEp, 1)) * 100));

          const epPills = outline.map(e => {{
            const epN = Number(e.episode || 0);
            const cls = epN < curEp ? "done" : (epN === curEp ? "active" : "");
            return '<span class="ep-pill ' + cls + '" title="' + esc(e.title) + '">Ep ' + epN + '</span>';
          }}).join("");

          const topStyle = (ins.top_styles && ins.top_styles[0]) ? (ins.top_styles[0].style + " (" + ins.top_styles[0].avg_views + " avg views)") : "Collecting samples";
          const topTheme = (ins.top_themes && ins.top_themes[0]) ? ins.top_themes[0].theme : "N/A";

          return '<div class="card channel-card ' + esc(cid) + '">' +
            '<div class="ch-head">' +
              '<div><h2>' + esc(ch.name) + '</h2><div class="ch-meta">' + esc(ch.handle) + ' &middot; <span class="mono">' + esc(ch.channel_id) + '</span></div></div>' +
              '<div><span class="pill">Style: ' + esc(ch.locked_style) + '</span> <span class="pill">Kids: ' + esc(String(ch.self_declared_made_for_kids)) + '</span></div>' +
            '</div>' +
            '<div class="ch-meta">' + esc(ch.story_universe) + '</div>' +
            '<div class="ch-meta" style="margin-top:6px;">Videos: <strong>' + esc(u.total_videos) + '</strong> &middot; Views: <strong>' + esc(Number(u.total_views || 0).toLocaleString()) + '</strong> &middot; Verified Public: <strong>' + esc(u.verified_public_count) + '</strong></div>' +
            '<div class="sub-box">' +
              '<h3>5-Episode Series Progress (Series #' + esc(ser.series_number) + ': ' + esc(ser.series_title) + ')</h3>' +
              '<div class="ch-meta">Episode ' + esc(Math.min(curEp, totEp)) + ' / ' + esc(totEp) + ' &middot; Style: ' + esc(ser.series_style) + '</div>' +
              '<div class="bar-track"><div class="bar-fill ok" style="width:' + pct + '%"></div></div>' +
              '<div class="ep-row">' + (epPills || '<span class="ch-meta">No outline loaded</span>') + '</div>' +
            '</div>' +
            '<div class="sub-box">' +
              '<h3>Story Bible &amp; Analytics Insights</h3>' +
              '<div class="ch-meta">' + esc(sb.summary || "No story bible recorded.") + '</div>' +
              '<div class="ch-meta" style="margin-top:4px;">Top Style: <strong>' + esc(topStyle) + '</strong> &middot; Top Theme: <strong>' + esc(topTheme) + '</strong></div>' +
            '</div>' +
            '<div class="sub-box">' +
              '<h3>Topic Queues (Shorts: ' + esc(q.short_count) + ' &middot; Long: ' + esc(q.long_count) + ')</h3>' +
              '<ul class="clean">' + ((q.short_items || []).slice(0, 4).map(t => '<li>' + esc(t) + '</li>').join("") || '<li>Queue empty (auto-refill ready)</li>') + '</ul>' +
            '</div>' +
          '</div>';
        }}).join("") : '<div class="empty">No channels loaded yet. Run scripts/build_dashboard.py or start scheduler_worker.py.</div>';

        renderUploads();

        // Cost & Quota panel
        const budgetPct = Number(costs.budget_pct || 0);
        const quotaPct = Number(costs.quota_pct || 0);
        const svcHtml = Object.entries(costs.by_service || {{}}).map(([s, c]) => '<span class="pill">' + esc(s) + ': $' + Number(c).toFixed(3) + '</span>').join(" ");
        document.getElementById("cost-panel").innerHTML =
          '<div class="ch-meta">Daily LLM/Compute Spend: <strong>$' + Number(costs.today_usd || 0).toFixed(3) + '</strong> / $' + Number(costs.daily_budget_usd || 5).toFixed(2) + ' (' + budgetPct + '%)</div>' +
          '<div class="bar-track"><div class="bar-fill ' + (budgetPct > 85 ? "err" : (budgetPct > 60 ? "warn" : "ok")) + '" style="width:' + budgetPct + '%"></div></div>' +
          '<div class="ch-meta" style="margin-top:12px;">YouTube API Daily Quota: <strong>' + (costs.quota_units_today || 0).toLocaleString() + '</strong> / ' + (costs.daily_quota_limit || 10000).toLocaleString() + ' (' + quotaPct + '%)</div>' +
          '<div class="bar-track"><div class="bar-fill ' + (quotaPct > 85 ? "err" : (quotaPct > 60 ? "warn" : "")) + '" style="width:' + quotaPct + '%"></div></div>' +
          '<div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:6px;">' + (svcHtml || '<span class="ch-meta">No spend entries recorded in cost_ledger.json.</span>') + '</div>';

        // Alerts & Worker Health panel
        const alerts = data.alerts || [];
        const missed = wh.missed_schedules || [];
        let alertsHtml = alerts.length ? alerts.map(a =>
          '<div class="alert-item ' + esc(a.severity) + '">' +
            '<div><strong>[' + esc(a.alert_type) + '] ' + esc(a.channel_id) + (a.video_id ? ' &middot; ' + esc(a.video_id) : '') + '</strong></div>' +
            '<div>' + esc(a.message) + '</div>' +
            '<div class="ch-meta" style="margin-top:3px;">Action: ' + esc(a.recommended_action) + '</div>' +
          '</div>'
        ).join("") : '<div class="pill ok">No open publication or worker alerts.</div>';

        if (missed.length) {{
          alertsHtml += '<div class="sub-box" style="margin-top:10px;"><h3>Detected Missed Schedules (' + missed.length + ')</h3><ul class="clean">' +
            missed.map(m => '<li>' + esc(m.channel_id) + ' ' + esc(m.format) + ' (' + esc(m.target_date) + ') — ' + esc(m.reason) + '</li>').join("") +
            '</ul></div>';
        }}
        document.getElementById("alerts-panel").innerHTML = alertsHtml;

        // Jobs table
        const recentJobs = (data.jobs && data.jobs.recent) || [];
        document.getElementById("jobs-tbody").innerHTML = recentJobs.length ? recentJobs.map(j =>
          '<tr>' +
            '<td class="mono">' + esc(j.job_id) + '</td>' +
            '<td>' + esc(j.channel_id) + ' / ' + esc(j.format) + '</td>' +
            '<td class="mono">' + esc(j.target_date || "-") + '</td>' +
            '<td>' + statusBadge(j.status) + '</td>' +
            '<td>' + esc(j.attempts != null ? j.attempts : ((j.retry_count || 0) + 1)) + '</td>' +
            '<td>' + esc(j.last_error || j.finished_at || j.completed_at || j.updated_at || "-") + '</td>' +
          '</tr>'
        ).join("") : '<tr><td colspan="6" class="empty">No scheduler jobs recorded yet.</td></tr>';

        // Voice Providers & Character Voice Registry
        const vp = data.voice_providers || {{}};
        const vpMap = vp.providers || {{}};
        const vpList = Object.values(vpMap);
        const vpMeta = document.getElementById("voice-catalog-meta");
        if (vpMeta) {{
          vpMeta.textContent = vp.fetched_at
            ? ("Catalog synced: " + vp.fetched_at + " (" + (vp.total_voices || 0) + " voices)")
            : "Offline / cached provider status";
        }}
        document.getElementById("voice-providers-grid").innerHTML = vpList.length ? vpList.map(p =>
          '<div class="slot-card">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;">' +
              '<strong>' + esc(p.label || p.id) + '</strong>' +
              (p.available ? '<span class="pill ok">Available</span>' : '<span class="pill warn">Unavailable</span>') +
            '</div>' +
            '<div class="ch-meta">Voices: <strong>' + esc(p.count || 0) + '</strong>' + (p.source ? ' &middot; ' + esc(p.source) : '') + '</div>' +
            (p.reason ? '<div class="ch-meta">' + esc(p.reason) + '</div>' : '') +
          '</div>'
        ).join("") : '<div class="empty">No voice provider catalog cached yet.</div>';

        const vr = data.voice_registry || {{}};
        const vrChars = vr.characters || [];
        document.getElementById("voice-registry-tbody").innerHTML = vrChars.length ? vrChars.map(c =>
          '<tr>' +
            '<td><strong>' + esc(c.channel_id) + '</strong></td>' +
            '<td><div><strong>' + esc(c.character_name) + '</strong></div><div class="ch-meta">' + esc(c.role || c.character_id) + '</div></td>' +
            '<td><div><span class="pill info">' + esc(c.provider) + '</span></div><div class="mono" style="margin-top:3px;">' + esc(c.provider_voice_id) + '</div></td>' +
            '<td>' + esc(c.gender || "-") + ' / ' + esc(c.accent || "-") + '</td>' +
            '<td><div class="mono">' + esc(c.fallback_voice_id || "-") + '</div>' + (c.kokoro_fallback_voice ? '<div class="ch-meta">Kokoro: <span class="mono">' + esc(c.kokoro_fallback_voice) + '</span></div>' : '') + '</td>' +
            '<td>' + (c.locked ? '<span class="pill ok">Locked</span>' : '<span class="pill">' + esc(c.status || "active") + '</span>') + ' <div class="ch-meta" style="margin-top:3px;">' + esc(c.license_status || "-") + (c.youtube_monetization_ok ? ' (Monetization OK)' : ' (Review)') + '</div></td>' +
          '</tr>'
        ).join("") : '<tr><td colspan="6" class="empty">No character voice assignments locked yet.</td></tr>';

        // Recent Render Performance & Audio Telemetry
        const rt = data.render_telemetry || {{}};
        const rtSum = rt.summary || {{}};
        const rtSummaryEl = document.getElementById("render-telemetry-summary");
        if (rtSummaryEl) {{
          const parts = [];
          if (rtSum.avg_fps != null) parts.push("Avg FPS: " + rtSum.avg_fps);
          if (rtSum.avg_render_duration_s != null) parts.push("Avg Render: " + rtSum.avg_render_duration_s + "s");
          if (rtSum.avg_lufs != null) parts.push("Avg LUFS: " + rtSum.avg_lufs);
          if (rtSum.avg_dialogue_snr_db != null) parts.push("Avg SNR: " + rtSum.avg_dialogue_snr_db + " dB");
          rtSummaryEl.textContent = parts.length ? parts.join(" · ") : "Awaiting render telemetry";
        }}
        const rtRows = rt.recent || [];
        document.getElementById("render-telemetry-tbody").innerHTML = rtRows.length ? rtRows.map(r =>
          '<tr>' +
            '<td><div><strong>' + esc(r.label) + '</strong></div>' + (r.timestamp ? '<div class="mono">' + esc(r.timestamp) + '</div>' : '') + '</td>' +
            '<td>' + esc(r.channel_id) + ' / ' + esc(String(r.format || "-").toUpperCase()) + '</td>' +
            '<td class="mono">' + (r.fps != null ? esc(r.fps) : "-") + '</td>' +
            '<td class="mono">' + (r.render_duration_s != null ? esc(r.render_duration_s) + 's' : "-") + '</td>' +
            '<td class="mono">' + (r.lufs != null ? esc(r.lufs) + ' LUFS' : "-") + (r.true_peak_dbtp != null ? ' / ' + esc(r.true_peak_dbtp) + ' dBTP' : '') + '</td>' +
            '<td class="mono">' + (r.dialogue_snr_db != null ? esc(r.dialogue_snr_db) + ' dB' : "-") + '</td>' +
            '<td class="mono">' + (r.sfx_count != null ? esc(r.sfx_count) : "-") + '</td>' +
          '</tr>'
        ).join("") : '<tr><td colspan="7" class="empty">No render performance or audio telemetry recorded yet.</td></tr>';
      }}

      function renderUploads() {{
        const ups = (currentData && currentData.uploads && currentData.uploads.recent_all) || [];
        const filtered = activeFilter === "all" ? ups : ups.filter(u => u.verification_status === activeFilter);
        document.getElementById("uploads-tbody").innerHTML = filtered.length ? filtered.map(u =>
          '<tr>' +
            '<td><strong>' + esc(u.channel_id) + '</strong></td>' +
            '<td>' + esc(String(u.format || "").toUpperCase()) + '</td>' +
            '<td><div>' + esc(u.title) + '</div><div class="mono"><a href="' + esc(u.url) + '" target="_blank" rel="noopener">' + esc(u.video_id) + '</a> &middot; <a href="' + esc(u.studio_url) + '" target="_blank" rel="noopener">Studio</a></div></td>' +
            '<td class="mono">' + esc(u.publish_at || u.published_at || "-") + '</td>' +
            '<td>' + statusBadge(u.verification_status) + (u.verification_error ? '<div class="ch-meta">' + esc(u.verification_error) + '</div>' : '') + '</td>' +
            '<td>' + esc(Number(u.views || 0).toLocaleString()) + ' views &middot; ' + esc(u.likes || 0) + ' likes</td>' +
          '</tr>'
        ).join("") : '<tr><td colspan="6" class="empty">No uploads matching this filter.</td></tr>';
      }}

      document.getElementById("upload-filters").addEventListener("click", function (ev) {{
        const btn = ev.target.closest("button[data-filter]");
        if (!btn) return;
        activeFilter = btn.getAttribute("data-filter");
        document.querySelectorAll("#upload-filters button").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        renderUploads();
      }});

      async function fetchLatest() {{
        for (const url of ["/api/status", "./status.json"]) {{
          try {{
            const resp = await fetch(url, {{ cache: "no-store" }});
            if (resp.ok) {{
              const fresh = await resp.json();
              if (fresh && typeof fresh === "object" && fresh.channels) {{
                render(fresh);
                return;
              }}
            }}
          }} catch (_) {{}}
        }}
      }}

      document.getElementById("refresh-btn").addEventListener("click", fetchLatest);

      try {{
        const embedded = JSON.parse(document.getElementById("dashboard-data").textContent || "{{}}");
        if (embedded && embedded.channels) render(embedded);
      }} catch (_) {{}}
      fetchLatest();
      setInterval(fetchLatest, 30000);
    }})();
  </script>
</body>
</html>
"""


def build_dashboard(
    *,
    root_dir: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    topics_dir: Optional[Path] = None,
    timezone_name: Optional[str] = None,
    now_utc: Optional[datetime] = None,
    write_status_json: bool = True,
    write_html: bool = True,
) -> Dict[str, Any]:
    """Build dashboard/status.json and self-contained dashboard/index.html."""
    rdir = root_dir or ROOT_DIR
    odir = output_dir or (rdir / "dashboard")
    odir.mkdir(parents=True, exist_ok=True)

    status = collect_dashboard_status(
        root_dir=rdir,
        channels_dir=channels_dir,
        history_dir=history_dir,
        topics_dir=topics_dir,
        timezone_name=timezone_name,
        now_utc=now_utc,
    )

    status_path = odir / "status.json"
    html_path = odir / "index.html"

    if write_status_json:
        status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
    if write_html:
        html_path.write_text(render_dashboard_html(status), encoding="utf-8")

    return {
        "status": status,
        "status_path": str(status_path),
        "html_path": str(html_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build operational YouTube automation dashboard.")
    parser.add_argument("--output-dir", type=str, default=None, help="Output directory (default: dashboard/)")
    parser.add_argument("--timezone", type=str, default=None, help="Display timezone (default: Asia/Kolkata)")
    parser.add_argument("--html-only", action="store_true", help="Render index.html without writing status.json")
    args = parser.parse_args()

    out_dir = Path(args.output_dir) if args.output_dir else None
    res = build_dashboard(
        output_dir=out_dir,
        timezone_name=args.timezone,
        write_status_json=not args.html_only,
        write_html=True,
    )
    print(f"[build_dashboard] Generated {res['html_path']}" + ("" if args.html_only else f" and {res['status_path']}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
