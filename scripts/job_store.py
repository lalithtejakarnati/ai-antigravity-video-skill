"""Persistent Job Checkpointing, Crash Recovery & Cross-Process Worker Locking.

Stores authoritative job state in SQLite (WAL mode) at ``history/jobs_state.db``
and mirrors every state transition into an atomic JSON snapshot at
``history/jobs_state.json`` for effortless inspection by dashboards and CI logs.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "history" / "jobs_state.db"
DEFAULT_SNAPSHOT_PATH = ROOT_DIR / "history" / "jobs_state.json"

STAGE_ORDER: Tuple[str, ...] = (
    "research",
    "story_bible",
    "script",
    "continuity",
    "tts",
    "words",
    "mix",
    "render",
    "thumbnail",
    "qa",
    "upload",
    "verify_public",
)
PIPELINE_STAGES: List[str] = list(STAGE_ORDER)
_STAGE_INDEX: Dict[str, int] = {name: idx for idx, name in enumerate(STAGE_ORDER)}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _resolve_paths(
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> Tuple[Path, Path]:
    if db_path is not None:
        resolved_db = Path(db_path)
    elif os.environ.get("JOBS_DB_PATH"):
        resolved_db = Path(os.environ["JOBS_DB_PATH"])
    else:
        resolved_db = DEFAULT_DB_PATH

    if snapshot_path is not None:
        resolved_snap = Path(snapshot_path)
    elif db_path is not None:
        resolved_snap = resolved_db.with_suffix(".json")
    elif os.environ.get("JOBS_JSON_PATH"):
        resolved_snap = Path(os.environ["JOBS_JSON_PATH"])
    else:
        resolved_snap = DEFAULT_SNAPSHOT_PATH

    return resolved_db, resolved_snap


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    content = json.dumps(payload, indent=2, sort_keys=False)
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _compute_progress(completed_stages: List[str], status: str) -> Tuple[Optional[str], List[str]]:
    if status == "completed" or (STAGE_ORDER[-1] in completed_stages):
        return None, []
    if not completed_stages:
        return STAGE_ORDER[0], list(STAGE_ORDER)
    known_indices = [_STAGE_INDEX[s] for s in completed_stages if s in _STAGE_INDEX]
    if not known_indices:
        return STAGE_ORDER[0], list(STAGE_ORDER)
    last_idx = max(known_indices)
    remaining = [s for s in STAGE_ORDER[last_idx + 1:] if s not in completed_stages]
    next_stage = remaining[0] if remaining else None
    return next_stage, remaining


def _row_to_job_dict(row: sqlite3.Row) -> Dict[str, Any]:
    completed = json.loads(row["completed_stages"] or "[]")
    status = row["status"]
    next_stage, remaining = _compute_progress(completed, status)
    return {
        "job_id": row["job_id"],
        "channel_id": row["channel_id"],
        "format": row["format"],
        "series_id": row["series_id"],
        "episode": int(row["episode"]),
        "idempotency_key": row["idempotency_key"],
        "status": status,
        "current_stage": row["current_stage"],
        "next_stage": next_stage,
        "completed_stages": completed,
        "remaining_stages": remaining,
        "artifacts": json.loads(row["artifacts"] or "{}"),
        "stage_artifacts": json.loads(row["stage_artifacts"] or "{}"),
        "stage_timestamps": json.loads(row["stage_timestamps"] or "{}"),
        "metadata": json.loads(row["metadata"] or "{}"),
        "retry_count": int(row["retry_count"]),
        "max_retries": int(row["max_retries"]),
        "last_error": row["last_error"],
        "failed_stage": row["failed_stage"],
        "next_retry_at": row["next_retry_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
    }


def _init_db(db_path: Path, snapshot_path: Optional[Path] = None) -> sqlite3.Connection:
    db_existed = db_path.exists() and db_path.stat().st_size > 0
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000;")
    mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
    if not mode_row or str(mode_row[0]).lower() != "wal":
        conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            channel_id TEXT NOT NULL,
            format TEXT NOT NULL,
            series_id TEXT NOT NULL DEFAULT '',
            episode INTEGER NOT NULL DEFAULT 0,
            idempotency_key TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            current_stage TEXT,
            completed_stages TEXT NOT NULL DEFAULT '[]',
            artifacts TEXT NOT NULL DEFAULT '{}',
            stage_artifacts TEXT NOT NULL DEFAULT '{}',
            stage_timestamps TEXT NOT NULL DEFAULT '{}',
            metadata TEXT NOT NULL DEFAULT '{}',
            retry_count INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 4,
            last_error TEXT,
            failed_stage TEXT,
            next_retry_at TEXT,
            superseded INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_idem
            ON jobs(idempotency_key, superseded, updated_at);
        CREATE INDEX IF NOT EXISTS idx_jobs_channel_status
            ON jobs(channel_id, status, updated_at);

        CREATE TABLE IF NOT EXISTS worker_locks (
            lock_name TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            acquired_at REAL NOT NULL,
            expires_at REAL NOT NULL
        );
        """
    )

    if not db_existed and snapshot_path is not None and snapshot_path.exists():
        _hydrate_from_snapshot(conn, snapshot_path)

    return conn


def _hydrate_from_snapshot(conn: sqlite3.Connection, snapshot_path: Path) -> None:
    try:
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        if not jobs:
            return
        conn.execute("BEGIN IMMEDIATE;")
        try:
            existing_count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            if existing_count == 0:
                for item in jobs:
                    if not isinstance(item, dict) or not item.get("job_id"):
                        continue
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO jobs (
                            job_id, channel_id, format, series_id, episode,
                            idempotency_key, status, current_stage, completed_stages,
                            artifacts, stage_artifacts, stage_timestamps, metadata,
                            retry_count, max_retries, last_error, failed_stage,
                            next_retry_at, superseded, created_at, updated_at, completed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                        """,
                        (
                            item["job_id"],
                            item.get("channel_id", ""),
                            item.get("format", "short"),
                            item.get("series_id", ""),
                            int(item.get("episode", 0)),
                            item.get("idempotency_key", ""),
                            item.get("status", "pending"),
                            item.get("current_stage"),
                            json.dumps(item.get("completed_stages", [])),
                            json.dumps(item.get("artifacts", {})),
                            json.dumps(item.get("stage_artifacts", {})),
                            json.dumps(item.get("stage_timestamps", {})),
                            json.dumps(item.get("metadata", {})),
                            int(item.get("retry_count", 0)),
                            int(item.get("max_retries", 4)),
                            item.get("last_error"),
                            item.get("failed_stage"),
                            item.get("next_retry_at"),
                            item.get("created_at") or _utc_now_iso(),
                            item.get("updated_at") or _utc_now_iso(),
                            item.get("completed_at"),
                        ),
                    )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    except Exception:
        # Corrupt or unreadable snapshot should not prevent clean startup.
        pass


def _export_snapshot(conn: sqlite3.Connection, snapshot_path: Path) -> None:
    rows = conn.execute(
        "SELECT * FROM jobs WHERE superseded = 0 ORDER BY rowid DESC"
    ).fetchall()
    jobs = [_row_to_job_dict(r) for r in rows]
    counts: Dict[str, int] = {
        "pending": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
        "dead_letter": 0,
    }
    for j in jobs:
        st = j.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1

    payload = {
        "updated_at": _utc_now_iso(),
        "stage_order": list(STAGE_ORDER),
        "total_jobs": len(jobs),
        "counts": counts,
        "jobs": jobs,
    }
    _atomic_write_json(snapshot_path, payload)


def create_or_resume_job(
    channel_id: str,
    fmt: str,
    series_id: str = "",
    episode: int = 0,
    idempotency_key: str = "",
    force: bool = False,
    metadata: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Create a new pipeline job or resume an existing idempotent job.

    Never duplicates an active or completed job sharing the same idempotency
    key unless ``force=True``. Unfinished or retryable failed jobs resume from
    their recorded ``completed_stages``.
    """
    resolved_db, resolved_snap = _resolve_paths(db_path, snapshot_path)
    effective_key = str(idempotency_key or "").strip()
    if not effective_key and str(series_id or "").strip():
        effective_key = f"series:{channel_id}:{fmt}:{str(series_id).strip()}:{int(episode)}"

    now_iso = _utc_now_iso()
    conn = _init_db(resolved_db, resolved_snap)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            existing = None
            if effective_key:
                existing = conn.execute(
                    "SELECT * FROM jobs WHERE idempotency_key = ? AND superseded = 0 ORDER BY rowid DESC LIMIT 1",
                    (effective_key,),
                ).fetchone()

            if existing is not None and not force:
                job = _row_to_job_dict(existing)
                st = job["status"]
                if st == "completed":
                    conn.execute("COMMIT;")
                    job["resumed"] = True
                    job["already_completed"] = True
                    return job
                if st == "dead_letter":
                    conn.execute("COMMIT;")
                    job["resumed"] = False
                    job["dead_letter"] = True
                    return job

                merged_meta = dict(job.get("metadata") or {})
                if metadata:
                    merged_meta.update(metadata)
                next_stage, _ = _compute_progress(job["completed_stages"], "running")
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'running',
                        current_stage = ?,
                        metadata = ?,
                        updated_at = ?
                    WHERE job_id = ?
                    """,
                    (next_stage, json.dumps(merged_meta), now_iso, job["job_id"]),
                )
                updated_row = conn.execute(
                    "SELECT * FROM jobs WHERE job_id = ?", (job["job_id"],)
                ).fetchone()
                conn.execute("COMMIT;")
                _export_snapshot(conn, resolved_snap)
                resumed_job = _row_to_job_dict(updated_row)
                resumed_job["resumed"] = True
                resumed_job["already_completed"] = False
                return resumed_job

            if existing is not None and force and effective_key:
                conn.execute(
                    "UPDATE jobs SET superseded = 1, updated_at = ? WHERE idempotency_key = ? AND superseded = 0",
                    (now_iso, effective_key),
                )

            job_id = f"job_{uuid.uuid4().hex[:12]}"
            init_meta = dict(metadata) if metadata else {}
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, channel_id, format, series_id, episode,
                    idempotency_key, status, current_stage, completed_stages,
                    artifacts, stage_artifacts, stage_timestamps, metadata,
                    retry_count, max_retries, last_error, failed_stage,
                    next_retry_at, superseded, created_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'running', ?, '[]', '{}', '{}', '{}', ?, 0, 4, NULL, NULL, NULL, 0, ?, ?, NULL)
                """,
                (
                    job_id,
                    str(channel_id),
                    str(fmt),
                    str(series_id or ""),
                    int(episode),
                    effective_key,
                    STAGE_ORDER[0],
                    json.dumps(init_meta),
                    now_iso,
                    now_iso,
                ),
            )
            new_row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

        _export_snapshot(conn, resolved_snap)
        created = _row_to_job_dict(new_row)
        created["resumed"] = False
        created["already_completed"] = False
        return created
    finally:
        conn.close()


def mark_stage_done(
    job_id: str,
    stage: str,
    artifacts: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Checkpoint a completed stage along with its artifacts and metadata."""
    if stage not in _STAGE_INDEX:
        raise ValueError(f"Unknown pipeline stage '{stage}'. Valid stages: {STAGE_ORDER}")

    resolved_db, resolved_snap = _resolve_paths(db_path, snapshot_path)
    now_iso = _utc_now_iso()
    conn = _init_db(resolved_db, resolved_snap)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(f"Job '{job_id}' not found")

            completed = list(json.loads(row["completed_stages"] or "[]"))
            if stage not in completed:
                completed.append(stage)
            completed.sort(key=lambda s: _STAGE_INDEX.get(s, 999))

            merged_artifacts = dict(json.loads(row["artifacts"] or "{}"))
            stage_artifacts = dict(json.loads(row["stage_artifacts"] or "{}"))
            if artifacts:
                stage_artifacts[stage] = dict(artifacts)
                merged_artifacts.update(artifacts)

            stage_timestamps = dict(json.loads(row["stage_timestamps"] or "{}"))
            stage_timestamps[stage] = now_iso

            merged_meta = dict(json.loads(row["metadata"] or "{}"))
            if metadata:
                merged_meta.update(metadata)

            is_terminal = (stage == STAGE_ORDER[-1]) or all(s in completed for s in STAGE_ORDER)
            status = "completed" if is_terminal else "running"
            next_stage, _ = _compute_progress(completed, status)
            completed_at = now_iso if status == "completed" else row["completed_at"]

            conn.execute(
                """
                UPDATE jobs
                SET status = ?,
                    current_stage = ?,
                    completed_stages = ?,
                    artifacts = ?,
                    stage_artifacts = ?,
                    stage_timestamps = ?,
                    metadata = ?,
                    failed_stage = NULL,
                    last_error = NULL,
                    next_retry_at = NULL,
                    updated_at = ?,
                    completed_at = ?
                WHERE job_id = ?
                """,
                (
                    status,
                    next_stage,
                    json.dumps(completed),
                    json.dumps(merged_artifacts),
                    json.dumps(stage_artifacts),
                    json.dumps(stage_timestamps),
                    json.dumps(merged_meta),
                    now_iso,
                    completed_at,
                    job_id,
                ),
            )
            updated = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

        _export_snapshot(conn, resolved_snap)
        return _row_to_job_dict(updated)
    finally:
        conn.close()


def mark_job_failed(
    job_id: str,
    stage: str,
    error_msg: str,
    max_retries: int = 4,
    base_backoff_seconds: float = 30.0,
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Record a stage failure with exponential backoff or dead-letter transition."""
    if not str(stage or "").strip():
        raise ValueError("Failed stage name must be non-empty.")

    resolved_db, resolved_snap = _resolve_paths(db_path, snapshot_path)
    now = _utc_now()
    now_iso = now.isoformat()
    conn = _init_db(resolved_db, resolved_snap)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(f"Job '{job_id}' not found")

            retry_count = int(row["retry_count"]) + 1
            eff_max = int(max_retries)
            if retry_count > eff_max:
                status = "dead_letter"
                backoff_seconds = 0.0
                next_retry_at = None
            else:
                status = "failed"
                backoff_seconds = min(3600.0, float(base_backoff_seconds) * (2 ** (retry_count - 1)))
                next_retry_at = (now + timedelta(seconds=backoff_seconds)).isoformat()

            conn.execute(
                """
                UPDATE jobs
                SET status = ?,
                    current_stage = ?,
                    retry_count = ?,
                    max_retries = ?,
                    last_error = ?,
                    failed_stage = ?,
                    next_retry_at = ?,
                    updated_at = ?
                WHERE job_id = ?
                """,
                (
                    status,
                    stage,
                    retry_count,
                    eff_max,
                    str(error_msg),
                    stage,
                    next_retry_at,
                    now_iso,
                    job_id,
                ),
            )
            updated = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

        _export_snapshot(conn, resolved_snap)
        job_dict = _row_to_job_dict(updated)
        job_dict["backoff_seconds"] = backoff_seconds
        return job_dict
    finally:
        conn.close()


def get_job(
    job_id: str,
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Fetch a single job record by ``job_id``."""
    resolved_db, resolved_snap = _resolve_paths(db_path, snapshot_path)
    if not resolved_db.exists() and not resolved_snap.exists():
        return None
    conn = _init_db(resolved_db, resolved_snap)
    try:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return _row_to_job_dict(row) if row is not None else None
    finally:
        conn.close()


def list_jobs(
    channel_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    include_superseded: bool = False,
    db_path: Optional[Path] = None,
    snapshot_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """List jobs filtered by optional ``channel_id`` and ``status``."""
    resolved_db, resolved_snap = _resolve_paths(db_path, snapshot_path)
    if not resolved_db.exists() and not resolved_snap.exists():
        return []
    conn = _init_db(resolved_db, resolved_snap)
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if not include_superseded:
            clauses.append("superseded = 0")
        if channel_id is not None:
            clauses.append("channel_id = ?")
            params.append(channel_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(max(1, int(limit)))
        rows = conn.execute(
            f"SELECT * FROM jobs {where_sql} ORDER BY updated_at DESC, rowid DESC LIMIT ?",
            params,
        ).fetchall()
        return [_row_to_job_dict(r) for r in rows]
    finally:
        conn.close()


def acquire_worker_lock(
    lock_name: str,
    ttl_seconds: float = 1800.0,
    owner: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> bool:
    """Acquire an atomic cross-process SQLite lease lock.

    Returns ``True`` if the lock was free or its previous TTL had expired,
    otherwise ``False``.
    """
    resolved_db, _ = _resolve_paths(db_path, None)
    lock_owner = owner or f"pid:{os.getpid()}:{uuid.uuid4().hex[:6]}"
    now = time.time()
    expires_at = now + float(ttl_seconds)

    conn = _init_db(resolved_db, None)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT owner, expires_at FROM worker_locks WHERE lock_name = ?",
                (lock_name,),
            ).fetchone()
            if row is not None and float(row["expires_at"]) > now:
                conn.execute("COMMIT;")
                return False

            conn.execute(
                """
                INSERT OR REPLACE INTO worker_locks (lock_name, owner, acquired_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (lock_name, lock_owner, now, expires_at),
            )
            conn.execute("COMMIT;")
            return True
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    finally:
        conn.close()


def release_worker_lock(
    lock_name: str,
    owner: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> bool:
    """Release a worker lease lock (optionally gated by matching ``owner``)."""
    resolved_db, _ = _resolve_paths(db_path, None)
    if not resolved_db.exists():
        return False
    conn = _init_db(resolved_db, None)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            if owner is not None:
                cur = conn.execute(
                    "DELETE FROM worker_locks WHERE lock_name = ? AND owner = ?",
                    (lock_name, owner),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM worker_locks WHERE lock_name = ?",
                    (lock_name,),
                )
            released = cur.rowcount > 0
            conn.execute("COMMIT;")
            return released
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    finally:
        conn.close()


@contextlib.contextmanager
def worker_lock(
    lock_name: str,
    ttl_seconds: float = 1800.0,
    owner: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Iterator[bool]:
    """Context manager wrapper around ``acquire_worker_lock`` / ``release_worker_lock``."""
    lock_owner = owner or f"ctx:{os.getpid()}:{uuid.uuid4().hex[:6]}"
    acquired = acquire_worker_lock(
        lock_name=lock_name,
        ttl_seconds=ttl_seconds,
        owner=lock_owner,
        db_path=db_path,
    )
    try:
        yield acquired
    finally:
        if acquired:
            release_worker_lock(lock_name=lock_name, owner=lock_owner, db_path=db_path)
