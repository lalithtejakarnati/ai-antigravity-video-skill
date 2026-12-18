#!/usr/bin/env python3
"""Always-On Cloud Scheduler Worker & Control Center HTTP Server.

Features:
- Computes daily schedules per channel & format (long & short) in WORKER_TIMEZONE (default Asia/Kolkata).
- Detects missed schedules within lookback_hours recovery window.
- Runs live post-publishAt verification via scripts/publication_verifier.py.
- Triggers video production with persistent lease lock & exponential backoff retries.
- Maintains history/jobs_state.json, history/worker_health.json, history/alerts.json.
- Rebuilds dashboard/status.json & dashboard/index.html via scripts/build_dashboard.py.
- Optional ALERT_WEBHOOK_URL POST notifications on critical failures.
- Built-in ThreadingHTTPServer (PORT default 8787) serving:
  /, /api/status, /api/health, /api/jobs, /api/alerts.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.build_dashboard import (
    build_dashboard,
    collect_dashboard_status,
    enrich_status_with_voice_summary,
    render_dashboard_html,
)
from scripts.job_store import create_or_resume_job, mark_job_failed, mark_stage_done
from scripts.publication_verifier import parse_iso_utc, upsert_alert, verify_due_publications

CHANNELS_DIR = ROOT_DIR / "channels"
HISTORY_DIR = ROOT_DIR / "history"
DASHBOARD_DIR = ROOT_DIR / "dashboard"

DEFAULT_PORT = int(os.environ.get("PORT", "8787"))
DEFAULT_TIMEZONE = os.environ.get("WORKER_TIMEZONE", "Asia/Kolkata")
DEFAULT_LOOKBACK_HOURS = int(os.environ.get("WORKER_LOOKBACK_HOURS", "24"))
DEFAULT_POLL_SECONDS = int(os.environ.get("WORKER_POLL_SECONDS", "300"))
DEFAULT_LONG_LEAD_MINUTES = int(os.environ.get("LONG_LEAD_MINUTES", "360"))
DEFAULT_SHORT_LEAD_MINUTES = int(os.environ.get("SHORT_LEAD_MINUTES", "180"))
DEFAULT_MAX_RETRIES = int(os.environ.get("WORKER_MAX_RETRIES", "3"))


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def _load_channels_map(channels_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    cdir = channels_dir or CHANNELS_DIR
    result: Dict[str, Dict[str, Any]] = {}
    if cdir.exists():
        for p in sorted(cdir.glob("*.json")):
            if p.name in ("channels_config.json", "onthebackpage.json"):
                continue
            data = _read_json(p)
            if isinstance(data, dict) and data.get("id"):
                result[str(data["id"]).lower()] = data
    return result


class PersistentLeaseLock:
    """File-backed persistent lease lock with TTL expiration to prevent duplicate runs."""

    def __init__(self, lock_path: Path, ttl_seconds: int = 7200, owner_id: Optional[str] = None):
        self.lock_path = lock_path
        self.ttl_seconds = max(30, int(ttl_seconds))
        self.owner_id = owner_id or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self._acquired = False

    def _is_stale(self, lock_data: Dict[str, Any], now_utc: datetime) -> bool:
        exp = parse_iso_utc(lock_data.get("expires_at"))
        if exp is None or now_utc >= exp:
            return True
        if lock_data.get("hostname") == socket.gethostname():
            pid = lock_data.get("pid")
            if isinstance(pid, int) and pid > 0:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    return True
                except PermissionError:
                    pass
        return False

    def acquire(self, now_utc: Optional[datetime] = None) -> bool:
        now = now_utc or datetime.now(timezone.utc)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)

        for _ in range(2):
            payload = {
                "owner_id": self.owner_id,
                "pid": os.getpid(),
                "hostname": socket.gethostname(),
                "acquired_at": now.isoformat(),
                "expires_at": (now + timedelta(seconds=self.ttl_seconds)).isoformat(),
            }
            try:
                fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        f.write(json.dumps(payload, indent=2))
                except Exception:
                    raise
                self._acquired = True
                return True
            except FileExistsError:
                existing = _read_json(self.lock_path, default={})
                if isinstance(existing, dict) and self._is_stale(existing, now):
                    try:
                        self.lock_path.unlink(missing_ok=True)
                        continue
                    except Exception:
                        return False
                return False
        return False

    def renew(self, now_utc: Optional[datetime] = None) -> bool:
        if not self._acquired or not self.lock_path.exists():
            return False
        existing = _read_json(self.lock_path, default={})
        if not isinstance(existing, dict) or existing.get("owner_id") != self.owner_id:
            return False
        now = now_utc or datetime.now(timezone.utc)
        existing["expires_at"] = (now + timedelta(seconds=self.ttl_seconds)).isoformat()
        existing["renewed_at"] = now.isoformat()
        _write_json(self.lock_path, existing)
        return True

    def release(self) -> None:
        if not self._acquired:
            return
        try:
            existing = _read_json(self.lock_path, default={})
            if isinstance(existing, dict) and existing.get("owner_id") == self.owner_id:
                self.lock_path.unlink(missing_ok=True)
        finally:
            self._acquired = False


def compute_slot_datetimes_for_local_date(
    utc_hhmmss: str,
    local_date: date,
    tz: ZoneInfo,
    lead_minutes: int,
) -> Tuple[datetime, datetime]:
    """Return (trigger_at_utc, publish_slot_utc) for a local calendar date."""
    parts = [int(p) for p in str(utc_hhmmss).strip().split(":")]
    hh, mm = parts[0], parts[1]
    ss = parts[2] if len(parts) > 2 else 0

    publish_dt = datetime(local_date.year, local_date.month, local_date.day, hh, mm, ss, tzinfo=timezone.utc)
    if publish_dt.astimezone(tz).date() > local_date:
        publish_dt -= timedelta(days=1)
    elif publish_dt.astimezone(tz).date() < local_date:
        publish_dt += timedelta(days=1)

    trigger_dt = publish_dt - timedelta(minutes=int(lead_minutes))
    return trigger_dt, publish_dt


def _covered_local_dates(
    published_records: List[Dict[str, Any]],
    fmt: str,
    tz: ZoneInfo,
) -> set[date]:
    covered: set[date] = set()
    for rec in published_records:
        if not isinstance(rec, dict) or not rec.get("video_id"):
            continue
        if str(rec.get("format", "")).lower() != fmt:
            continue
        ts = parse_iso_utc(rec.get("publish_at") or rec.get("published_at") or rec.get("uploaded_at"))
        if ts:
            covered.add(ts.astimezone(tz).date())
    return covered


def _job_already_done_or_running(
    jobs_state: Dict[str, Any],
    channel_id: str,
    fmt: str,
    target_date_str: str,
    now_utc: datetime,
    stale_running_hours: float = 3.0,
) -> bool:
    jobs = jobs_state.get("jobs", []) if isinstance(jobs_state, dict) else []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        if (
            job.get("channel_id") == channel_id
            and job.get("format") == fmt
            and job.get("target_date") == target_date_str
        ):
            st = job.get("status")
            if st in ("succeeded", "completed", "skipped_daily_limit"):
                return True
            if st == "running":
                upd = parse_iso_utc(job.get("updated_at") or job.get("started_at"))
                if upd and (now_utc - upd) < timedelta(hours=stale_running_hours):
                    return True
    return False


def detect_missed_schedules(
    channels: Dict[str, Dict[str, Any]],
    history_by_channel: Dict[str, List[Dict[str, Any]]],
    jobs_state: Optional[Dict[str, Any]] = None,
    *,
    now_utc: Optional[datetime] = None,
    timezone_name: str = DEFAULT_TIMEZONE,
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    long_lead_minutes: int = DEFAULT_LONG_LEAD_MINUTES,
    short_lead_minutes: int = DEFAULT_SHORT_LEAD_MINUTES,
) -> List[Dict[str, Any]]:
    """Compute timezone-aware daily schedules and detect due or missed production slots."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    tz = ZoneInfo(timezone_name)
    now_local = now.astimezone(tz)
    window_start = now - timedelta(hours=max(1, int(lookback_hours)))
    days_back = max(1, math.ceil(lookback_hours / 24.0))
    jstate = jobs_state or {"jobs": []}

    due_slots: List[Dict[str, Any]] = []
    for cid, cfg in channels.items():
        pub_records = history_by_channel.get(cid, [])
        for fmt, utc_key, lead_min in (
            ("long", "longform_publish_utc", long_lead_minutes),
            ("short", "shorts_publish_utc", short_lead_minutes),
        ):
            utc_hhmmss = cfg.get(utc_key)
            if not utc_hhmmss:
                continue
            covered_dates = _covered_local_dates(pub_records, fmt, tz)

            for offset in range(days_back, -1, -1):
                target_date = now_local.date() - timedelta(days=offset)
                target_str = target_date.isoformat()
                trigger_dt, publish_dt = compute_slot_datetimes_for_local_date(
                    utc_hhmmss, target_date, tz, lead_min
                )

                if not (window_start <= trigger_dt <= now):
                    continue
                if target_date in covered_dates:
                    continue
                if _job_already_done_or_running(jstate, cid, fmt, target_str, now):
                    continue

                missed_mins = round((now - trigger_dt).total_seconds() / 60.0, 1)
                due_slots.append({
                    "job_id": f"{cid}-{fmt}-{target_str}",
                    "channel_id": cid,
                    "format": fmt,
                    "target_date": target_str,
                    "timezone": timezone_name,
                    "scheduled_trigger_utc": trigger_dt.isoformat(),
                    "publish_slot_utc": publish_dt.isoformat(),
                    "missed_by_minutes": missed_mins,
                    "reason": "missed_schedule" if missed_mins > 5.0 else "due_now",
                })

    # Prioritize older dates and long-form before shorts so Shorts funnel references today's Long-Form
    due_slots.sort(key=lambda s: (s["target_date"], 0 if s["format"] == "long" else 1, s["publish_slot_utc"]))
    return due_slots


def send_alert_webhook(alert: Dict[str, Any], webhook_url: Optional[str] = None) -> bool:
    """POST non-secret operational alert payload to ALERT_WEBHOOK_URL if configured."""
    url = (webhook_url or os.environ.get("ALERT_WEBHOOK_URL") or "").strip()
    if not url:
        return False
    safe_payload = {
        "alert_type": alert.get("alert_type"),
        "severity": alert.get("severity"),
        "channel_id": alert.get("channel_id"),
        "video_id": alert.get("video_id"),
        "message": alert.get("message"),
        "recommended_action": alert.get("recommended_action"),
        "timestamp": alert.get("last_seen_at") or datetime.now(timezone.utc).isoformat(),
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(safe_payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:
        return False


def _default_pipeline_runner(
    channel_id: str,
    fmt: str,
    *,
    root_dir: Path = ROOT_DIR,
    privacy: str = "private",
    dry_run: bool = False,
) -> Tuple[int, str]:
    """Execute scripts/run_pipeline.py for a scheduled channel & format."""
    py_bin = sys.executable
    cmd = [
        py_bin,
        str(root_dir / "scripts" / "run_pipeline.py"),
        "--channel",
        channel_id,
        "--format",
        fmt,
        "--privacy",
        privacy,
        "--schedule-publish",
    ]
    if fmt == "long":
        cmd.extend(["--series", "--enforce-daily-long-limit"])
    else:
        cmd.append("--enforce-daily-short-limit")
    if dry_run:
        cmd.append("--dry-run")

    env = dict(os.environ)
    env.setdefault("HEADLESS", "1")
    env.setdefault("IN_THIS_TOWN_BLENDER", "0")
    env.setdefault("IN_THIS_TOWN_BLENDER_REPLACE", "0")

    proc = subprocess.run(cmd, cwd=str(root_dir), env=env, capture_output=True, text=True)
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode, combined[-1500:]


def _upsert_job_record(jobs_file: Path, job_record: Dict[str, Any]) -> Dict[str, Any]:
    state = _read_json(jobs_file, default={"jobs": [], "active_job": None})
    if not isinstance(state, dict):
        state = {"jobs": [], "active_job": None}
    jobs = [j for j in state.get("jobs", []) if isinstance(j, dict)]

    idx = next((i for i, j in enumerate(jobs) if j.get("job_id") == job_record["job_id"]), None)
    if idx is not None:
        jobs[idx] = job_record
    else:
        jobs.append(job_record)

    if len(jobs) > 100:
        jobs = jobs[-100:]

    state["jobs"] = jobs
    state["active_job"] = job_record["job_id"] if job_record.get("status") in ("running", "retrying") else None
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    _write_json(jobs_file, state)
    return state


def run_job_with_retries(
    job_spec: Dict[str, Any],
    *,
    jobs_file: Path,
    alerts_file: Path,
    runner_fn: Optional[Callable[[str, str], Tuple[int, str]]] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay_seconds: float = 30.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    lease_lock: Optional[PersistentLeaseLock] = None,
    webhook_url: Optional[str] = None,
    jobs_db_path: Optional[Path] = None,
    store_snapshot_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run a scheduled production job with exponential backoff retries and failure alerting."""
    cid = job_spec["channel_id"]
    fmt = job_spec["format"]
    job_id = job_spec["job_id"]
    exec_fn = runner_fn or (lambda c, f: _default_pipeline_runner(c, f))

    db_path = jobs_db_path or jobs_file.with_suffix(".db")
    snap_path = store_snapshot_path or jobs_file.with_name(f"{jobs_file.stem}_checkpoints.json")
    idempotency_key = str(job_spec.get("idempotency_key") or f"sched:{cid}:{fmt}:{job_spec.get('target_date') or job_id}")
    store_job: Optional[Dict[str, Any]] = None
    try:
        store_job = create_or_resume_job(
            channel_id=cid,
            fmt=fmt,
            idempotency_key=idempotency_key,
            metadata={
                "scheduler_job_id": job_id,
                "target_date": job_spec.get("target_date"),
                "publish_slot_utc": job_spec.get("publish_slot_utc"),
                "reason": job_spec.get("reason"),
            },
            db_path=db_path,
            snapshot_path=snap_path,
        )
    except Exception:
        store_job = None

    started_at = datetime.now(timezone.utc)
    attempt_history: List[Dict[str, Any]] = []
    job_record: Dict[str, Any] = {
        **job_spec,
        "idempotency_key": idempotency_key,
        "store_job_id": store_job.get("job_id") if store_job else None,
        "resumed_from_checkpoint": bool(store_job.get("resumed")) if store_job else False,
        "checkpoint_next_stage": store_job.get("next_stage") if store_job else None,
        "status": "running",
        "attempts": 0,
        "max_retries": max_retries,
        "started_at": started_at.isoformat(),
        "updated_at": started_at.isoformat(),
        "attempt_history": attempt_history,
        "last_error": None,
    }
    _upsert_job_record(jobs_file, job_record)

    for attempt in range(1, max_retries + 1):
        if lease_lock:
            lease_lock.renew()
        t0 = time.monotonic()
        try:
            rc, output_tail = exec_fn(cid, fmt)
            err_msg = None if rc == 0 else (output_tail or f"Process exited with code {rc}")
        except Exception as exc:
            rc = 1
            err_msg = str(exc)

        duration_s = round(time.monotonic() - t0, 2)
        now = datetime.now(timezone.utc)
        attempt_history.append({
            "attempt": attempt,
            "returncode": rc,
            "duration_s": duration_s,
            "finished_at": now.isoformat(),
            "error": err_msg,
        })
        job_record["attempts"] = attempt
        job_record["updated_at"] = now.isoformat()
        job_record["last_error"] = err_msg

        if rc == 0:
            if store_job and store_job.get("job_id"):
                try:
                    if not store_job.get("already_completed"):
                        done_ckpt = mark_stage_done(
                            store_job["job_id"],
                            "verify_public",
                            metadata={"scheduler_job_id": job_id, "attempts": attempt},
                            db_path=db_path,
                            snapshot_path=snap_path,
                        )
                        job_record["checkpoint_status"] = done_ckpt.get("status", "completed")
                        job_record["checkpoint_next_stage"] = done_ckpt.get("next_stage")
                except Exception:
                    pass
            job_record["status"] = "succeeded"
            job_record["finished_at"] = now.isoformat()
            _upsert_job_record(jobs_file, job_record)
            return job_record

        if store_job and store_job.get("job_id"):
            try:
                fail_ckpt = mark_job_failed(
                    store_job["job_id"],
                    stage=str(store_job.get("next_stage") or "render"),
                    error_msg=err_msg or f"Process exited with code {rc}",
                    max_retries=max_retries,
                    base_backoff_seconds=base_delay_seconds,
                    db_path=db_path,
                    snapshot_path=snap_path,
                )
                job_record["checkpoint_status"] = fail_ckpt.get("status")
            except Exception:
                pass

        if attempt < max_retries:
            delay = min(300.0, base_delay_seconds * (2 ** (attempt - 1))) + random.uniform(0.0, 2.0)
            job_record["status"] = "retrying"
            _upsert_job_record(jobs_file, job_record)
            sleep_fn(delay)

    finished_at = datetime.now(timezone.utc)
    job_record["status"] = "failed"
    job_record["finished_at"] = finished_at.isoformat()
    _upsert_job_record(jobs_file, job_record)

    alert = upsert_alert(
        alerts_file,
        alert_type="JOB_FAILED",
        severity="critical",
        channel_id=cid,
        title=f"{cid} {fmt} ({job_spec.get('target_date')})",
        message=f"Scheduled {fmt} job {job_id} failed after {max_retries} attempt(s): {job_record['last_error']}",
        recommended_action="Inspect worker logs / credentials / YouTube quota and re-run manually or wait for next recovery window.",
        now_utc=finished_at,
        metadata={"job_id": job_id, "attempts": max_retries},
    )
    send_alert_webhook(alert, webhook_url=webhook_url)
    return job_record


def run_worker_tick(
    *,
    root_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    dashboard_dir: Optional[Path] = None,
    timezone_name: str = DEFAULT_TIMEZONE,
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    produce_enabled: bool = True,
    verify_enabled: bool = True,
    dry_run: bool = False,
    privacy: str = "private",
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay_seconds: float = 30.0,
    runner_fn: Optional[Callable[[str, str], Tuple[int, str]]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    now_utc: Optional[datetime] = None,
    worker_started_at: Optional[datetime] = None,
    require_lease: bool = True,
    webhook_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute one complete scheduler tick: verify due videos, recover/run missed jobs, update health & dashboard."""
    rdir = root_dir or ROOT_DIR
    cdir = channels_dir or (rdir / "channels")
    hdir = history_dir or (rdir / "history")
    ddir = dashboard_dir or (rdir / "dashboard")
    hdir.mkdir(parents=True, exist_ok=True)

    tick_start = time.monotonic()
    now = now_utc or datetime.now(timezone.utc)
    lease = PersistentLeaseLock(hdir / "worker_lease.lock")
    if require_lease and not lease.acquire(now_utc=now):
        return {"status": "lease_busy", "timestamp": now.isoformat()}

    jobs_file = hdir / "jobs_state.json"
    alerts_file = hdir / "alerts.json"
    health_file = hdir / "worker_health.json"
    errors: List[str] = []
    verification_summary: Dict[str, Any] = {}
    executed_jobs: List[Dict[str, Any]] = []
    missed_schedules: List[Dict[str, Any]] = []

    try:
        # 1. Live publication verification for overdue scheduled & recent uploads
        if verify_enabled:
            try:
                verification_summary = verify_due_publications(
                    history_dir=hdir,
                    channels_dir=cdir,
                    alerts_file=alerts_file,
                    now_utc=now,
                )
            except Exception as exc:
                errors.append(f"publication_verifier error: {exc}")

        # 2. Load channel configs, published histories, and jobs state
        channels = _load_channels_map(cdir)
        history_by_channel = {
            cid: (_read_json(hdir / f"{cid}_published.json", default=[]) or [])
            for cid in channels
        }
        jobs_state = _read_json(jobs_file, default={"jobs": []}) or {"jobs": []}

        # 3. Compute timezone-aware schedule & missed schedule detection
        missed_schedules = detect_missed_schedules(
            channels,
            history_by_channel,
            jobs_state,
            now_utc=now,
            timezone_name=timezone_name,
            lookback_hours=lookback_hours,
        )

        # 4. Run due/missed jobs sequentially under lease with backoff retries
        if produce_enabled and missed_schedules:
            exec_fn = runner_fn or (
                lambda c, f: _default_pipeline_runner(c, f, root_dir=rdir, privacy=privacy, dry_run=dry_run)
            )
            for job_spec in missed_schedules:
                job_res = run_job_with_retries(
                    job_spec,
                    jobs_file=jobs_file,
                    alerts_file=alerts_file,
                    runner_fn=exec_fn,
                    max_retries=max_retries,
                    base_delay_seconds=base_delay_seconds,
                    sleep_fn=sleep_fn,
                    lease_lock=lease,
                    webhook_url=webhook_url,
                )
                executed_jobs.append(job_res)
                if job_res.get("status") == "failed":
                    errors.append(f"Job {job_res['job_id']} failed: {job_res.get('last_error')}")

        # 5. Persist worker_health.json
        tick_end = datetime.now(timezone.utc)
        uptime_s = round((tick_end - (worker_started_at or tick_end)).total_seconds(), 1)
        health_payload = {
            "status": "degraded" if errors else "healthy",
            "last_heartbeat": tick_end.isoformat(),
            "uptime_seconds": uptime_s,
            "pid": os.getpid(),
            "hostname": socket.gethostname(),
            "timezone": timezone_name,
            "lookback_hours": lookback_hours,
            "last_tick_duration_s": round(time.monotonic() - tick_start, 2),
            "verification_totals": verification_summary.get("totals", {}),
            "missed_schedules": missed_schedules,
            "executed_jobs_count": len(executed_jobs),
            "active_job": None,
            "errors": errors,
        }
        _write_json(health_file, health_payload)

        # 6. Rebuild dashboard status.json & index.html
        build_dashboard(
            root_dir=rdir,
            output_dir=ddir,
            channels_dir=cdir,
            history_dir=hdir,
            timezone_name=timezone_name,
            now_utc=tick_end,
        )

        return {
            "status": health_payload["status"],
            "timestamp": tick_end.isoformat(),
            "verification": verification_summary,
            "missed_schedules": missed_schedules,
            "executed_jobs": executed_jobs,
            "errors": errors,
        }
    finally:
        lease.release()


def create_http_server(
    host: str = "0.0.0.0",
    port: int = DEFAULT_PORT,
    *,
    root_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    dashboard_dir: Optional[Path] = None,
    timezone_name: str = DEFAULT_TIMEZONE,
    started_at: Optional[datetime] = None,
) -> ThreadingHTTPServer:
    """Create threaded HTTP control center server serving dashboard & operational JSON APIs."""
    rdir = root_dir or ROOT_DIR
    cdir = channels_dir or (rdir / "channels")
    hdir = history_dir or (rdir / "history")
    ddir = dashboard_dir or (rdir / "dashboard")
    boot_dt = started_at or datetime.now(timezone.utc)

    class ControlCenterHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, code: int, html_text: str) -> None:
            raw = html_text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            req_path = self.path.split("?", 1)[0]
            if req_path in ("/", "/index.html", "/dashboard"):
                index_file = ddir / "index.html"
                if index_file.exists():
                    self._send_html(200, index_file.read_text(encoding="utf-8"))
                else:
                    status = collect_dashboard_status(
                        root_dir=rdir,
                        channels_dir=cdir,
                        history_dir=hdir,
                        timezone_name=timezone_name,
                    )
                    self._send_html(200, render_dashboard_html(status))
                return

            if req_path in ("/api/status", "/status.json"):
                status_file = ddir / "status.json"
                if status_file.exists():
                    data = _read_json(status_file)
                    if isinstance(data, dict):
                        data = enrich_status_with_voice_summary(data, hdir)
                        self._send_json(200, data)
                        return
                status = collect_dashboard_status(
                    root_dir=rdir,
                    channels_dir=cdir,
                    history_dir=hdir,
                    timezone_name=timezone_name,
                )
                self._send_json(200, status)
                return

            if req_path == "/api/health":
                health = _read_json(hdir / "worker_health.json", default=None)
                now = datetime.now(timezone.utc)
                uptime_s = round((now - boot_dt).total_seconds(), 1)
                if not isinstance(health, dict):
                    health = {
                        "status": "starting",
                        "uptime_seconds": uptime_s,
                        "pid": os.getpid(),
                        "timezone": timezone_name,
                    }
                else:
                    health = {**health, "server_uptime_seconds": uptime_s}
                code = 503 if health.get("status") == "unhealthy" else 200
                self._send_json(code, health)
                return

            if req_path == "/api/jobs":
                jobs = _read_json(hdir / "jobs_state.json", default={"jobs": [], "active_job": None})
                self._send_json(200, jobs)
                return

            if req_path == "/api/alerts":
                alerts = _read_json(hdir / "alerts.json", default=[])
                self._send_json(200, {"alerts": alerts})
                return

            self._send_json(404, {"error": f"Unknown endpoint: {req_path}"})

        def log_message(self, fmt, *args):
            pass

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((host, port), ControlCenterHandler)
    server.daemon_threads = True
    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="Autonomous Cloud Scheduler Worker & Dashboard Server.")
    parser.add_argument("--once", action="store_true", help="Run a single scheduler tick and exit")
    parser.add_argument("--serve-only", action="store_true", help="Only run HTTP dashboard/API server without executing jobs")
    parser.add_argument("--verify-only", action="store_true", help="Verify due publications and rebuild dashboard without running production")
    parser.add_argument("--dry-run", action="store_true", help="Pass --dry-run to pipeline jobs")
    parser.add_argument("--host", type=str, default=os.environ.get("HOST", "0.0.0.0"), help="HTTP bind host")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="HTTP bind port (default: 8787)")
    parser.add_argument("--timezone", type=str, default=DEFAULT_TIMEZONE, help="Schedule timezone (default: Asia/Kolkata)")
    parser.add_argument("--lookback-hours", type=int, default=DEFAULT_LOOKBACK_HOURS, help="Missed schedule recovery lookback hours")
    parser.add_argument("--poll-seconds", type=int, default=DEFAULT_POLL_SECONDS, help="Daemon poll interval seconds")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default=os.environ.get("SCHEDULER_PRIVACY", "private"))
    args = parser.parse_args()

    started_at = datetime.now(timezone.utc)
    produce_enabled = not (args.serve_only or args.verify_only)

    if args.once:
        res = run_worker_tick(
            timezone_name=args.timezone,
            lookback_hours=args.lookback_hours,
            produce_enabled=produce_enabled,
            verify_enabled=True,
            dry_run=args.dry_run,
            privacy=args.privacy,
            worker_started_at=started_at,
        )
        print(json.dumps(res, indent=2))
        return 1 if res.get("errors") else 0

    # Initialize health + dashboard before binding HTTP server
    _write_json(
        HISTORY_DIR / "worker_health.json",
        {
            "status": "healthy",
            "last_heartbeat": started_at.isoformat(),
            "uptime_seconds": 0.0,
            "pid": os.getpid(),
            "hostname": socket.gethostname(),
            "timezone": args.timezone,
            "errors": [],
        },
    )
    build_dashboard(timezone_name=args.timezone, now_utc=started_at)

    server = create_http_server(
        host=args.host,
        port=args.port,
        timezone_name=args.timezone,
        started_at=started_at,
    )
    stop_event = threading.Event()

    def _handle_signal(signum, frame):
        stop_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    if not args.serve_only:
        def _scheduler_loop():
            while not stop_event.is_set():
                try:
                    run_worker_tick(
                        timezone_name=args.timezone,
                        lookback_hours=args.lookback_hours,
                        produce_enabled=produce_enabled,
                        verify_enabled=True,
                        dry_run=args.dry_run,
                        privacy=args.privacy,
                        worker_started_at=started_at,
                    )
                except Exception as exc:
                    print(f"[scheduler_worker] Tick error: {exc}", file=sys.stderr)
                stop_event.wait(timeout=max(10, args.poll_seconds))

        threading.Thread(target=_scheduler_loop, daemon=True, name="scheduler-loop").start()

    print(
        f"[scheduler_worker] Listening on http://{args.host}:{args.port} "
        f"(tz={args.timezone}, poll={args.poll_seconds}s, produce={produce_enabled})",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
