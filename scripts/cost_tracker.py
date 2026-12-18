"""Persistent Production Cost & YouTube Quota Ledger.

Tracks LLM token spend (Gemini 2.5 Pro/Flash/Flash-Lite), TTS synthesis volume
(Edge TTS / Kokoro / Gemini TTS / ElevenLabs / Google Cloud TTS), CI compute minutes,
and YouTube Data API v3 quota units in ``history/cost_ledger.json`` with configurable
daily/monthly spending caps.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_LEDGER_PATH = ROOT_DIR / "history" / "cost_ledger.json"

DEFAULT_DAILY_LIMIT_USD = 10.0
DEFAULT_MONTHLY_LIMIT_USD = 150.0
DEFAULT_YT_DAILY_QUOTA_LIMIT = 10000

# USD per 1M tokens (Gemini 2.5 pricing table)
GEMINI_PRICING_PER_1M: Dict[str, Dict[str, float]] = {
    "gemini-2.5-pro": {"input_usd": 1.25, "output_usd": 10.00},
    "gemini-2.5-flash": {"input_usd": 0.30, "output_usd": 2.50},
    "gemini-2.5-flash-lite": {"input_usd": 0.10, "output_usd": 0.40},
}

# USD per 1M characters synthesized
TTS_PRICING_PER_1M_CHARS: Dict[str, float] = {
    "edge_tts": 0.0,
    "kokoro": 0.0,
    "gemini_tts": 0.40,
    "elevenlabs": 180.0,
    "google_cloud_tts": 16.0,
}

_TTS_PROVIDER_ALIASES: Dict[str, str] = {
    "edge-tts": "edge_tts",
    "edge": "edge_tts",
    "kokoro_onnx": "kokoro",
    "gemini-tts": "gemini_tts",
    "gemini_tts": "gemini_tts",
    "elevenlabs": "elevenlabs",
    "eleven_labs": "elevenlabs",
    "google-cloud-tts": "google_cloud_tts",
    "google_cloud_tts": "google_cloud_tts",
    "gcp_tts": "google_cloud_tts",
}

# USD per runner minute
CI_COMPUTE_USD_PER_MIN = 0.008

# YouTube Data API v3 quota cost table (units per API call)
YOUTUBE_API_QUOTA_UNITS: Dict[str, int] = {
    "videos.insert": 1600,
    "thumbnails.set": 50,
    "playlists.insert": 50,
    "playlistItems.insert": 50,
    "commentThreads.insert": 50,
    "videos.list": 1,
    "channels.list": 1,
    "playlists.list": 1,
    "playlistItems.list": 1,
    "search.list": 100,
}

PRICING_TABLE: Dict[str, Any] = {
    "gemini": GEMINI_PRICING_PER_1M,
    "tts_per_1m_chars": TTS_PRICING_PER_1M_CHARS,
    "ci_compute_usd_per_min": CI_COMPUTE_USD_PER_MIN,
    "youtube_api_units": YOUTUBE_API_QUOTA_UNITS,
}


def _resolve_ledger_path(ledger_path: Optional[Path] = None) -> Path:
    if ledger_path is not None:
        return Path(ledger_path)
    if os.environ.get("COST_LEDGER_PATH"):
        return Path(os.environ["COST_LEDGER_PATH"])
    return DEFAULT_LEDGER_PATH


def _parse_utc_timestamp(ts: Optional[str] = None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_gemini_model(model: str) -> str:
    m = str(model or "").strip().lower()
    if "flash-lite" in m or "flash_lite" in m:
        return "gemini-2.5-flash-lite"
    if "pro" in m:
        return "gemini-2.5-pro"
    return "gemini-2.5-flash"


def estimate_gemini_cost_usd(
    model: str = "gemini-2.5-flash",
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> float:
    """Compute USD cost for Gemini input and output token counts."""
    canonical = _normalize_gemini_model(model)
    rates = GEMINI_PRICING_PER_1M[canonical]
    in_cost = (max(0, int(input_tokens)) / 1_000_000.0) * rates["input_usd"]
    out_cost = (max(0, int(output_tokens)) / 1_000_000.0) * rates["output_usd"]
    return round(in_cost + out_cost, 8)


def _normalize_tts_provider(provider: str) -> str:
    p = str(provider or "").strip().lower()
    return _TTS_PROVIDER_ALIASES.get(p, p)


def estimate_tts_cost_usd(provider: str = "edge_tts", characters: int = 0) -> float:
    """Compute USD cost for TTS character synthesis."""
    norm = _normalize_tts_provider(provider)
    rate = TTS_PRICING_PER_1M_CHARS.get(norm, 0.0)
    return round((max(0, int(characters)) / 1_000_000.0) * rate, 8)


def estimate_youtube_quota(operation: str, count: int = 1) -> int:
    """Return YouTube Data API v3 quota units for an operation."""
    op = str(operation or "").strip()
    if not op:
        return 0
    if op not in YOUTUBE_API_QUOTA_UNITS:
        raise ValueError(
            f"Unknown YouTube API operation '{operation}'. Known operations: {sorted(YOUTUBE_API_QUOTA_UNITS)}"
        )
    return int(YOUTUBE_API_QUOTA_UNITS[op]) * max(1, int(count))


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


def get_configured_limits(
    daily_limit_usd: Optional[float] = None,
    monthly_limit_usd: Optional[float] = None,
    daily_quota_limit: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "daily_limit_usd": (
            float(daily_limit_usd)
            if daily_limit_usd is not None
            else _env_float("COST_DAILY_LIMIT_USD", DEFAULT_DAILY_LIMIT_USD)
        ),
        "monthly_limit_usd": (
            float(monthly_limit_usd)
            if monthly_limit_usd is not None
            else _env_float("COST_MONTHLY_LIMIT_USD", DEFAULT_MONTHLY_LIMIT_USD)
        ),
        "yt_daily_quota_limit": (
            int(daily_quota_limit)
            if daily_quota_limit is not None
            else _env_int("YT_DAILY_QUOTA_LIMIT", DEFAULT_YT_DAILY_QUOTA_LIMIT)
        ),
    }


@contextlib.contextmanager
def _ledger_lock(ledger_path: Path) -> Iterator[None]:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = ledger_path.parent / f".{ledger_path.name}.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def _empty_ledger() -> Dict[str, Any]:
    return {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "entries": [],
    }


def _load_ledger(ledger_path: Path) -> Dict[str, Any]:
    if not ledger_path.exists():
        return _empty_ledger()
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return data
    except Exception:
        pass
    return _empty_ledger()


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    text = json.dumps(payload, indent=2)
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _summarize_entries(
    entries: List[Dict[str, Any]],
    ref_dt: datetime,
    channel_id: Optional[str] = None,
) -> Dict[str, Any]:
    today_key = ref_dt.strftime("%Y-%m-%d")
    month_key = ref_dt.strftime("%Y-%m")

    total_usd = 0.0
    daily_usd = 0.0
    monthly_usd = 0.0
    total_quota = 0
    daily_quota = 0
    monthly_quota = 0

    by_channel: Dict[str, Dict[str, Any]] = {}
    by_provider: Dict[str, Dict[str, Any]] = {}
    by_format: Dict[str, Dict[str, Any]] = {}
    by_series: Dict[str, Dict[str, Any]] = {}

    for entry in entries:
        if channel_id is not None and entry.get("channel_id") != channel_id:
            continue

        usd_val = float(entry.get("usd", 0.0) or 0.0)
        quota_val = int(entry.get("quota_units", 0) or 0)
        ts_str = entry.get("timestamp", "")
        dt = _parse_utc_timestamp(ts_str) if ts_str else ref_dt
        day_str = dt.strftime("%Y-%m-%d")
        mon_str = dt.strftime("%Y-%m")

        total_usd += usd_val
        total_quota += quota_val
        if day_str == today_key:
            daily_usd += usd_val
            daily_quota += quota_val
        if mon_str == month_key:
            monthly_usd += usd_val
            monthly_quota += quota_val

        ch = str(entry.get("channel_id") or "unknown")
        ch_bucket = by_channel.setdefault(
            ch,
            {"total_usd": 0.0, "daily_usd": 0.0, "monthly_usd": 0.0, "daily_quota": 0, "total_quota": 0, "count": 0},
        )
        ch_bucket["total_usd"] += usd_val
        ch_bucket["total_quota"] += quota_val
        ch_bucket["count"] += 1
        if day_str == today_key:
            ch_bucket["daily_usd"] += usd_val
            ch_bucket["daily_quota"] += quota_val
        if mon_str == month_key:
            ch_bucket["monthly_usd"] += usd_val

        prov = str(entry.get("provider") or "unknown")
        p_bucket = by_provider.setdefault(
            prov,
            {"total_usd": 0.0, "total_quota": 0, "input_tokens": 0, "output_tokens": 0, "tts_chars": 0, "count": 0},
        )
        p_bucket["total_usd"] += usd_val
        p_bucket["total_quota"] += quota_val
        p_bucket["input_tokens"] += int(entry.get("input_tokens", 0) or 0)
        p_bucket["output_tokens"] += int(entry.get("output_tokens", 0) or 0)
        p_bucket["tts_chars"] += int(entry.get("tts_chars", 0) or 0)
        p_bucket["count"] += 1

        fmt = str(entry.get("format") or "short")
        f_bucket = by_format.setdefault(fmt, {"total_usd": 0.0, "total_quota": 0, "count": 0})
        f_bucket["total_usd"] += usd_val
        f_bucket["total_quota"] += quota_val
        f_bucket["count"] += 1

        sid = str(entry.get("series_id") or "")
        if sid:
            s_bucket = by_series.setdefault(sid, {"total_usd": 0.0, "total_quota": 0, "episodes": [], "count": 0})
            s_bucket["total_usd"] += usd_val
            s_bucket["total_quota"] += quota_val
            s_bucket["count"] += 1
            ep = int(entry.get("episode", 0) or 0)
            if ep and ep not in s_bucket["episodes"]:
                s_bucket["episodes"].append(ep)

    for bucket in (*by_channel.values(), *by_provider.values(), *by_format.values(), *by_series.values()):
        bucket["total_usd"] = round(bucket["total_usd"], 6)
        if "daily_usd" in bucket:
            bucket["daily_usd"] = round(bucket["daily_usd"], 6)
        if "monthly_usd" in bucket:
            bucket["monthly_usd"] = round(bucket["monthly_usd"], 6)

    return {
        "utc_date": today_key,
        "utc_month": month_key,
        "total_usd": round(total_usd, 6),
        "daily_usd": round(daily_usd, 6),
        "monthly_usd": round(monthly_usd, 6),
        "total_quota": total_quota,
        "daily_quota": daily_quota,
        "monthly_quota": monthly_quota,
        "by_channel": by_channel,
        "by_provider": by_provider,
        "by_format": by_format,
        "by_series": by_series,
    }


def record_cost(
    channel_id: str,
    provider: str,
    fmt: str = "short",
    series_id: str = "",
    episode: int = 0,
    operation: str = "",
    model: str = "",
    input_tokens: int = 0,
    output_tokens: int = 0,
    tts_chars: int = 0,
    compute_minutes: float = 0.0,
    quota_units: Optional[int] = None,
    usd: Optional[float] = None,
    metadata: Optional[Dict[str, Any]] = None,
    timestamp: Optional[str] = None,
    ledger_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Record a production cost or YouTube quota event into the persistent ledger."""
    resolved_path = _resolve_ledger_path(ledger_path)
    prov_norm = str(provider or "").strip().lower()
    fmt_norm = str(fmt or "short").strip().lower()
    ts_dt = _parse_utc_timestamp(timestamp)

    computed_usd = 0.0
    if usd is not None:
        computed_usd = max(0.0, float(usd))
    elif prov_norm == "gemini":
        computed_usd = estimate_gemini_cost_usd(
            model=model or "gemini-2.5-flash",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    elif _normalize_tts_provider(prov_norm) in TTS_PRICING_PER_1M_CHARS:
        prov_norm = _normalize_tts_provider(prov_norm)
        computed_usd = estimate_tts_cost_usd(provider=prov_norm, characters=tts_chars)
    elif prov_norm == "ci_compute":
        computed_usd = round(max(0.0, float(compute_minutes)) * CI_COMPUTE_USD_PER_MIN, 8)

    computed_quota = 0
    if quota_units is not None:
        computed_quota = max(0, int(quota_units))
    elif prov_norm == "youtube_api" and operation:
        computed_quota = estimate_youtube_quota(operation)

    entry: Dict[str, Any] = {
        "entry_id": f"cost_{uuid.uuid4().hex[:12]}",
        "timestamp": ts_dt.isoformat(),
        "channel_id": str(channel_id),
        "series_id": str(series_id or ""),
        "episode": int(episode or 0),
        "format": fmt_norm,
        "provider": prov_norm,
        "operation": str(operation or ""),
        "model": _normalize_gemini_model(model) if (prov_norm == "gemini" and model) else str(model or ""),
        "input_tokens": max(0, int(input_tokens or 0)),
        "output_tokens": max(0, int(output_tokens or 0)),
        "tts_chars": max(0, int(tts_chars or 0)),
        "compute_minutes": max(0.0, float(compute_minutes or 0.0)),
        "quota_units": computed_quota,
        "usd": round(computed_usd, 8),
        "metadata": dict(metadata) if metadata else {},
    }

    with _ledger_lock(resolved_path):
        ledger = _load_ledger(resolved_path)
        ledger["entries"].append(entry)
        ledger["updated_at"] = datetime.now(timezone.utc).isoformat()
        ledger["summary"] = _summarize_entries(ledger["entries"], ts_dt)
        _atomic_write_json(resolved_path, ledger)

    return entry


def check_budget_available(
    channel_id: str,
    estimated_usd: float = 0.0,
    estimated_quota: int = 0,
    daily_limit_usd: Optional[float] = None,
    monthly_limit_usd: Optional[float] = None,
    daily_quota_limit: Optional[int] = None,
    now: Optional[datetime] = None,
    ledger_path: Optional[Path] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """Verify whether projected spend and YouTube quota fit within configured caps.

    Enforces ``COST_DAILY_LIMIT_USD``, ``COST_MONTHLY_LIMIT_USD``, and
    ``YT_DAILY_QUOTA_LIMIT`` across the ledger (shared GCP project quota and spend).
    Returns ``(allowed: bool, details: dict)``.
    """
    resolved_path = _resolve_ledger_path(ledger_path)
    ref_dt = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    limits = get_configured_limits(
        daily_limit_usd=daily_limit_usd,
        monthly_limit_usd=monthly_limit_usd,
        daily_quota_limit=daily_quota_limit,
    )

    est_usd = max(0.0, float(estimated_usd or 0.0))
    est_quota = max(0, int(estimated_quota or 0))

    with _ledger_lock(resolved_path):
        ledger = _load_ledger(resolved_path)
        entries = ledger.get("entries", [])

    summary = _summarize_entries(entries, ref_dt)
    ch_stats = summary["by_channel"].get(
        channel_id,
        {"daily_usd": 0.0, "monthly_usd": 0.0, "daily_quota": 0, "total_usd": 0.0},
    )

    reasons: List[str] = []
    projected_daily_usd = summary["daily_usd"] + est_usd
    projected_monthly_usd = summary["monthly_usd"] + est_usd
    projected_daily_quota = summary["daily_quota"] + est_quota

    if projected_daily_usd > limits["daily_limit_usd"] + 1e-9:
        reasons.append(
            f"Daily USD cap exceeded: projected ${projected_daily_usd:.4f} > limit ${limits['daily_limit_usd']:.2f}"
        )
    if projected_monthly_usd > limits["monthly_limit_usd"] + 1e-9:
        reasons.append(
            f"Monthly USD cap exceeded: projected ${projected_monthly_usd:.4f} > limit ${limits['monthly_limit_usd']:.2f}"
        )
    if projected_daily_quota > limits["yt_daily_quota_limit"]:
        reasons.append(
            f"YouTube daily quota cap exceeded: projected {projected_daily_quota} > limit {limits['yt_daily_quota_limit']} units"
        )

    allowed = len(reasons) == 0
    details = {
        "allowed": allowed,
        "channel_id": channel_id,
        "reasons": reasons,
        "estimated_usd": round(est_usd, 6),
        "estimated_quota": est_quota,
        "daily_usd": summary["daily_usd"],
        "monthly_usd": summary["monthly_usd"],
        "daily_quota": summary["daily_quota"],
        "channel_daily_usd": ch_stats.get("daily_usd", 0.0),
        "channel_monthly_usd": ch_stats.get("monthly_usd", 0.0),
        "channel_daily_quota": ch_stats.get("daily_quota", 0),
        "remaining_daily_usd": round(max(0.0, limits["daily_limit_usd"] - summary["daily_usd"]), 6),
        "remaining_monthly_usd": round(max(0.0, limits["monthly_limit_usd"] - summary["monthly_usd"]), 6),
        "remaining_daily_quota": max(0, limits["yt_daily_quota_limit"] - summary["daily_quota"]),
        "limits": limits,
    }
    return allowed, details


def get_cost_summary(
    channel_id: Optional[str] = None,
    now: Optional[datetime] = None,
    ledger_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Return aggregated cost and quota metrics across channels, formats, and providers."""
    resolved_path = _resolve_ledger_path(ledger_path)
    ref_dt = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    with _ledger_lock(resolved_path):
        ledger = _load_ledger(resolved_path)
        entries = list(ledger.get("entries", []))

    summary = _summarize_entries(entries, ref_dt, channel_id=channel_id)
    summary["entry_count"] = len(
        [e for e in entries if channel_id is None or e.get("channel_id") == channel_id]
    )
    summary["limits"] = get_configured_limits()
    summary["pricing_table"] = PRICING_TABLE
    return summary
