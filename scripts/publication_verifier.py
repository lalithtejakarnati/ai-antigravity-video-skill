#!/usr/bin/env python3
"""Live YouTube Publication Verifier & Overdue Private Remediation.

Reads history/{backpage,promptlogic}_published.json, identifies videos whose
publish_at has passed (now_utc >= publish_at) and verified_public != True, or
recent uploads from the last 72 hours, and queries YouTube Data API
videos().list(part="status,processingDetails,contentDetails,snippet").

Never marks a video as verified_public=True unless videos().list actually
observes privacyStatus == "public" and uploadStatus == "processed" with no
failureReason or rejectionReason.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
CHANNELS_DIR = ROOT_DIR / "channels"
DEFAULT_CHANNELS = ("backpage", "promptlogic")
STUCK_GRACE_MINUTES = 10
RECENT_LOOKBACK_HOURS = 72


def parse_iso_utc(raw: Optional[str]) -> Optional[datetime]:
    """Parse ISO-8601 timestamp string into timezone-aware UTC datetime."""
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def upsert_alert(
    alerts_file: Path,
    *,
    alert_type: str,
    severity: str,
    channel_id: str,
    message: str,
    recommended_action: str,
    video_id: Optional[str] = None,
    title: Optional[str] = None,
    now_utc: Optional[datetime] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Insert or update a deduplicated actionable alert in alerts.json."""
    now = now_utc or datetime.now(timezone.utc)
    now_iso = now.isoformat()
    alerts = _load_json_list(alerts_file)
    dedup_key = f"{alert_type}:{channel_id}:{video_id or 'channel'}"

    existing = None
    for item in alerts:
        if item.get("dedup_key") == dedup_key and not item.get("resolved", False):
            existing = item
            break

    if existing is not None:
        existing["severity"] = severity
        existing["message"] = message
        existing["recommended_action"] = recommended_action
        existing["last_seen_at"] = now_iso
        existing["occurrences"] = int(existing.get("occurrences", 1)) + 1
        if metadata:
            existing["metadata"] = metadata
        alert_record = existing
    else:
        alert_record = {
            "id": dedup_key,
            "dedup_key": dedup_key,
            "alert_type": alert_type,
            "severity": severity,
            "channel_id": channel_id,
            "video_id": video_id,
            "title": title,
            "message": message,
            "recommended_action": recommended_action,
            "status": "open",
            "resolved": False,
            "first_seen_at": now_iso,
            "last_seen_at": now_iso,
            "occurrences": 1,
            "metadata": metadata or {},
        }
        alerts.append(alert_record)

    # Keep bounded history of last 200 alerts
    if len(alerts) > 200:
        alerts = alerts[-200:]
    _write_json(alerts_file, alerts)
    return alert_record


def resolve_alerts_for_video(
    alerts_file: Path,
    channel_id: str,
    video_id: str,
    now_utc: Optional[datetime] = None,
) -> int:
    """Mark open publication alerts for a now-verified public video as resolved."""
    if not alerts_file.exists():
        return 0
    now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
    alerts = _load_json_list(alerts_file)
    resolved_count = 0
    for item in alerts:
        if (
            item.get("channel_id") == channel_id
            and item.get("video_id") == video_id
            and not item.get("resolved", False)
            and item.get("alert_type") in ("STUCK_PRIVATE", "PROCESSING_FAILED", "VERIFICATION_ERROR")
        ):
            item["resolved"] = True
            item["status"] = "resolved"
            item["resolved_at"] = now_iso
            resolved_count += 1
    if resolved_count:
        _write_json(alerts_file, alerts)
    return resolved_count


def is_record_due_for_verification(
    record: Dict[str, Any],
    now_utc: datetime,
    lookback_hours: int = RECENT_LOOKBACK_HOURS,
    include_all_unverified: bool = False,
) -> bool:
    """Return True if record needs live YouTube publication verification."""
    vid = record.get("video_id")
    if not vid:
        return False
    if record.get("verified_public") is True:
        return False
    if include_all_unverified:
        return True

    publish_at_dt = parse_iso_utc(record.get("publish_at"))
    if publish_at_dt is not None and now_utc >= publish_at_dt:
        return True

    published_dt = parse_iso_utc(record.get("published_at") or record.get("uploaded_at"))
    if published_dt is not None:
        if (now_utc - published_dt) <= timedelta(hours=lookback_hours):
            return True

    # Unverified immediate-public uploads without timestamp
    if publish_at_dt is None and record.get("privacy") == "public":
        return True

    return False


def _detect_write_scope(
    channel_id: str,
    granted_scopes: Optional[List[str]] = None,
    youtube_service: Any = None,
    custom_fh: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
) -> Tuple[bool, Optional[List[str]]]:
    """Determine whether token scopes permit videos().update remediation."""
    if granted_scopes is not None:
        low = [str(s).lower() for s in granted_scopes]
        ok = any("youtube.force-ssl" in s or s.rstrip("/").endswith("/auth/youtube") for s in low)
        return ok, list(granted_scopes)

    try:
        from scripts.upload_youtube import get_channel_token_file, resolve_channel
    except ImportError:
        from upload_youtube import get_channel_token_file, resolve_channel

    try:
        canonical = resolve_channel(channel_id)
        tok_file = get_channel_token_file(canonical, custom_fh=custom_fh, channels_dir=channels_dir)
        if tok_file.exists():
            data = json.loads(tok_file.read_text(encoding="utf-8"))
            scopes = [str(s) for s in data.get("scopes", [])]
            if scopes:
                low = [s.lower() for s in scopes]
                ok = any("youtube.force-ssl" in s or s.rstrip("/").endswith("/auth/youtube") for s in low)
                return ok, scopes
    except Exception:
        pass

    # If a service mock was injected directly in tests without a token file on disk
    if youtube_service is not None:
        return True, None
    return False, None


def _fetch_videos_map(youtube_service: Any, video_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Batch-fetch video status, processingDetails, contentDetails, and snippet."""
    result: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        resp = youtube_service.videos().list(
            part="status,processingDetails,contentDetails,snippet",
            id=",".join(chunk),
        ).execute()
        for item in resp.get("items", []):
            if item.get("id"):
                result[item["id"]] = item
    return result


def evaluate_video_item(
    record: Dict[str, Any],
    item: Optional[Dict[str, Any]],
    now_utc: datetime,
    grace_minutes: int = STUCK_GRACE_MINUTES,
) -> Tuple[str, bool, Dict[str, Any]]:
    """Classify a single video item into VERIFIED_PUBLIC / SCHEDULED_WAITING / STUCK_PRIVATE / PROCESSING_FAILED."""
    if item is None:
        return (
            "PROCESSING_FAILED",
            False,
            {"reason": "Video not found in YouTube Data API videos.list response"},
        )

    status = item.get("status", {}) or {}
    proc = item.get("processingDetails", {}) or {}
    snippet = item.get("snippet", {}) or {}

    upload_status = str(status.get("uploadStatus") or "").strip()
    privacy_status = str(status.get("privacyStatus") or "").strip()
    failure_reason = status.get("failureReason") or proc.get("processingFailureReason")
    rejection_reason = status.get("rejectionReason")
    proc_status = str(proc.get("processingStatus") or "").strip()

    details = {
        "upload_status": upload_status,
        "privacy_status": privacy_status,
        "processing_status": proc_status,
        "failure_reason": failure_reason,
        "rejection_reason": rejection_reason,
        "api_publish_at": status.get("publishAt") or record.get("publish_at"),
        "api_published_at": snippet.get("publishedAt"),
    }

    if (
        failure_reason
        or rejection_reason
        or upload_status in ("failed", "rejected", "deleted")
        or proc_status == "failed"
    ):
        reason_parts = [p for p in (failure_reason, rejection_reason) if p]
        details["reason"] = "; ".join(reason_parts) if reason_parts else f"uploadStatus={upload_status or proc_status}"
        return "PROCESSING_FAILED", False, details

    # Strict truth condition: MUST observe privacyStatus == "public" AND uploadStatus == "processed"
    if privacy_status == "public" and upload_status == "processed":
        return "VERIFIED_PUBLIC", True, details

    publish_at_dt = parse_iso_utc(record.get("publish_at") or status.get("publishAt"))
    if publish_at_dt is not None:
        if now_utc < publish_at_dt:
            return "SCHEDULED_WAITING", False, details
        if now_utc <= publish_at_dt + timedelta(minutes=grace_minutes):
            return "SCHEDULED_WAITING", False, details
        # Overdue past publish_at + 10 min!
        if privacy_status == "private":
            details["overdue_minutes"] = round((now_utc - publish_at_dt).total_seconds() / 60.0, 1)
            details["reason"] = (
                f"Video remained privacyStatus='private' {details['overdue_minutes']}m past publishAt "
                f"({publish_at_dt.isoformat()})"
            )
            return "STUCK_PRIVATE", False, details
        if upload_status != "processed":
            details["reason"] = f"Video past publishAt still has uploadStatus='{upload_status or 'unknown'}'"
            return "SCHEDULED_WAITING", False, details
        details["reason"] = f"Unexpected privacyStatus='{privacy_status}' after publishAt"
        return "STUCK_PRIVATE", False, details

    # No publish_at set: if originally intended public but currently private, flag STUCK_PRIVATE
    if record.get("privacy") == "public" and privacy_status == "private":
        details["reason"] = "Intended public upload is still privacyStatus='private'"
        return "STUCK_PRIVATE", False, details

    return "SCHEDULED_WAITING", False, details


def verify_channel_publications(
    channel_id: str,
    *,
    youtube_service: Any = None,
    history_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    alerts_file: Optional[Path] = None,
    now_utc: Optional[datetime] = None,
    auto_remediate: bool = True,
    granted_scopes: Optional[List[str]] = None,
    lookback_hours: int = RECENT_LOOKBACK_HOURS,
    include_all_unverified: bool = False,
    custom_fh: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verify due and recent uploads for one channel and update its published history."""
    cid = channel_id.strip().lower()
    hdir = history_dir or HISTORY_DIR
    cdir = channels_dir or CHANNELS_DIR
    afile = alerts_file or (hdir / "alerts.json")
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    hfile = hdir / f"{cid}_published.json"
    history = _load_json_list(hfile)
    if not history:
        return {
            "channel_id": cid,
            "checked": 0,
            "verified_public": 0,
            "scheduled_waiting": 0,
            "stuck_private": 0,
            "processing_failed": 0,
            "remediated": 0,
            "alerts_created": 0,
            "results": [],
        }

    due_indices: List[int] = []
    due_ids: List[str] = []
    for idx, rec in enumerate(history):
        if is_record_due_for_verification(
            rec,
            now_utc=now,
            lookback_hours=lookback_hours,
            include_all_unverified=include_all_unverified,
        ):
            due_indices.append(idx)
            due_ids.append(rec["video_id"])

    if not due_ids:
        return {
            "channel_id": cid,
            "checked": 0,
            "verified_public": 0,
            "scheduled_waiting": 0,
            "stuck_private": 0,
            "processing_failed": 0,
            "remediated": 0,
            "alerts_created": 0,
            "results": [],
        }

    # Initialize YouTube client if not injected
    if youtube_service is None:
        try:
            from scripts.upload_youtube import get_youtube_service, resolve_channel
        except ImportError:
            from upload_youtube import get_youtube_service, resolve_channel
        try:
            canonical = resolve_channel(cid)
            youtube_service = get_youtube_service(canonical, custom_fh=custom_fh, channels_dir=cdir)
        except Exception as exc:
            upsert_alert(
                afile,
                alert_type="VERIFICATION_AUTH_ERROR",
                severity="error",
                channel_id=cid,
                message=f"Could not initialize YouTube client for publication verification: {exc}",
                recommended_action="Refresh channel OAuth token or verify token secret.",
                now_utc=now,
            )
            return {
                "channel_id": cid,
                "checked": 0,
                "error": str(exc),
                "verified_public": 0,
                "scheduled_waiting": 0,
                "stuck_private": 0,
                "processing_failed": 0,
                "remediated": 0,
                "alerts_created": 1,
                "results": [],
            }

    can_remediate, resolved_scopes = _detect_write_scope(
        cid,
        granted_scopes=granted_scopes,
        youtube_service=youtube_service,
        custom_fh=custom_fh,
        channels_dir=cdir,
    )

    try:
        items_map = _fetch_videos_map(youtube_service, list(dict.fromkeys(due_ids)))
    except Exception as exc:
        upsert_alert(
            afile,
            alert_type="VERIFICATION_API_ERROR",
            severity="error",
            channel_id=cid,
            message=f"YouTube videos.list verification query failed: {exc}",
            recommended_action="Check YouTube Data API quota, network access, and channel token validity.",
            now_utc=now,
        )
        return {
            "channel_id": cid,
            "checked": 0,
            "error": str(exc),
            "verified_public": 0,
            "scheduled_waiting": 0,
            "stuck_private": 0,
            "processing_failed": 0,
            "remediated": 0,
            "alerts_created": 1,
            "results": [],
        }

    counts = {
        "VERIFIED_PUBLIC": 0,
        "SCHEDULED_WAITING": 0,
        "STUCK_PRIVATE": 0,
        "PROCESSING_FAILED": 0,
    }
    remediated_count = 0
    alerts_created = 0
    results: List[Dict[str, Any]] = []

    for idx in due_indices:
        rec = history[idx]
        vid = rec["video_id"]
        item = items_map.get(vid)
        v_status, is_public, details = evaluate_video_item(rec, item, now_utc=now)
        remediation_attempted = False
        remediation_error: Optional[str] = None

        # Attempt auto-remediation if overdue >10m and stuck private without processing errors
        if v_status == "STUCK_PRIVATE" and auto_remediate:
            if can_remediate:
                remediation_attempted = True
                try:
                    youtube_service.videos().update(
                        part="status",
                        body={"id": vid, "status": {"privacyStatus": "public"}},
                    ).execute()
                    # CRITICAL: NEVER assume public until videos().list confirms it!
                    refetched = _fetch_videos_map(youtube_service, [vid]).get(vid)
                    v_status, is_public, details = evaluate_video_item(rec, refetched, now_utc=now)
                    if is_public:
                        remediated_count += 1
                    else:
                        remediation_error = (
                            "videos.update succeeded, but videos.list has not confirmed "
                            "privacyStatus='public' and uploadStatus='processed' yet."
                        )
                except Exception as rem_exc:
                    remediation_error = f"Auto-remediation videos.update failed: {rem_exc}"
            else:
                remediation_error = (
                    "Token lacks youtube.force-ssl scope; cannot auto-flip stuck private video to public."
                )

        # Persist state back into history record
        rec["verified_public"] = bool(is_public)
        rec["verified_at"] = now.isoformat()
        rec["verification_status"] = v_status
        if details.get("privacy_status"):
            rec["privacy"] = details["privacy_status"]
        if details.get("upload_status"):
            rec["upload_status"] = details["upload_status"]
        if remediation_attempted:
            rec["remediation_attempted"] = True
        if remediation_error or details.get("reason"):
            rec["verification_error"] = remediation_error or details.get("reason")
        else:
            rec.pop("verification_error", None)

        counts[v_status] = counts.get(v_status, 0) + 1

        if v_status == "VERIFIED_PUBLIC":
            resolve_alerts_for_video(afile, cid, vid, now_utc=now)
        elif v_status in ("STUCK_PRIVATE", "PROCESSING_FAILED"):
            msg = remediation_error or details.get("reason") or f"Video {vid} verification failed ({v_status})."
            action = (
                f"Open YouTube Studio ({rec.get('studio_url') or f'https://studio.youtube.com/video/{vid}/edit'}), "
                f"check processing/copyright status, and set Visibility to Public manually"
                if v_status == "STUCK_PRIVATE"
                else f"Inspect upload failure in YouTube Studio for {vid} and re-render/re-upload if rejected."
            )
            if v_status == "STUCK_PRIVATE" and not can_remediate:
                action += " (Re-auth token with youtube.force-ssl scope to enable automatic remediation.)"

            upsert_alert(
                afile,
                alert_type=v_status,
                severity="critical" if v_status == "PROCESSING_FAILED" else "warning",
                channel_id=cid,
                video_id=vid,
                title=rec.get("title"),
                message=msg,
                recommended_action=action,
                now_utc=now,
                metadata={
                    "publish_at": rec.get("publish_at"),
                    "privacy_status": details.get("privacy_status"),
                    "upload_status": details.get("upload_status"),
                    "remediation_attempted": remediation_attempted,
                    "granted_scopes": resolved_scopes,
                },
            )
            alerts_created += 1

        results.append({
            "video_id": vid,
            "title": rec.get("title"),
            "verification_status": v_status,
            "verified_public": bool(is_public),
            "remediation_attempted": remediation_attempted,
            "error": rec.get("verification_error"),
        })

    _write_json(hfile, history)

    return {
        "channel_id": cid,
        "checked": len(due_indices),
        "verified_public": counts["VERIFIED_PUBLIC"],
        "scheduled_waiting": counts["SCHEDULED_WAITING"],
        "stuck_private": counts["STUCK_PRIVATE"],
        "processing_failed": counts["PROCESSING_FAILED"],
        "remediated": remediated_count,
        "alerts_created": alerts_created,
        "results": results,
    }


def verify_due_publications(
    channels: Optional[List[str]] = None,
    *,
    history_dir: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
    alerts_file: Optional[Path] = None,
    now_utc: Optional[datetime] = None,
    auto_remediate: bool = True,
    lookback_hours: int = RECENT_LOOKBACK_HOURS,
    include_all_unverified: bool = False,
    custom_fh: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verify due and recent uploads across all configured channels."""
    target_channels = channels or list(DEFAULT_CHANNELS)
    now = now_utc or datetime.now(timezone.utc)
    summary: Dict[str, Any] = {
        "verified_at": now.isoformat(),
        "channels": {},
        "totals": {
            "checked": 0,
            "verified_public": 0,
            "scheduled_waiting": 0,
            "stuck_private": 0,
            "processing_failed": 0,
            "remediated": 0,
            "alerts_created": 0,
        },
    }

    for cid in target_channels:
        res = verify_channel_publications(
            cid,
            history_dir=history_dir,
            channels_dir=channels_dir,
            alerts_file=alerts_file,
            now_utc=now,
            auto_remediate=auto_remediate,
            lookback_hours=lookback_hours,
            include_all_unverified=include_all_unverified,
            custom_fh=custom_fh,
        )
        summary["channels"][cid] = res
        for k in summary["totals"]:
            summary["totals"][k] += int(res.get(k, 0))

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify live YouTube publication status after publishAt.")
    parser.add_argument(
        "--channel",
        choices=["backpage", "promptlogic", "both"],
        default="both",
        help="Channel to verify (default: both)",
    )
    parser.add_argument(
        "--verify-due",
        action="store_true",
        default=True,
        help="Verify videos past publishAt or uploaded within last 72h (default)",
    )
    parser.add_argument(
        "--all-unverified",
        action="store_true",
        help="Check all unverified video IDs regardless of age",
    )
    parser.add_argument(
        "--no-remediate",
        action="store_true",
        help="Disable automatic videos.update remediation for stuck private videos",
    )
    parser.add_argument(
        "--lookback-hours",
        type=int,
        default=RECENT_LOOKBACK_HOURS,
        help="Recent upload lookback window in hours (default: 72)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON verification report")
    args = parser.parse_args()

    channels = list(DEFAULT_CHANNELS) if args.channel == "both" else [args.channel]
    summary = verify_due_publications(
        channels=channels,
        auto_remediate=not args.no_remediate,
        lookback_hours=args.lookback_hours,
        include_all_unverified=args.all_unverified,
    )

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        t = summary["totals"]
        print(
            f"[publication_verifier] Checked={t['checked']} | "
            f"VERIFIED_PUBLIC={t['verified_public']} | "
            f"SCHEDULED_WAITING={t['scheduled_waiting']} | "
            f"STUCK_PRIVATE={t['stuck_private']} | "
            f"PROCESSING_FAILED={t['processing_failed']} | "
            f"Remediated={t['remediated']}"
        )
        for cid, ch_res in summary["channels"].items():
            if ch_res.get("error"):
                print(f"  [{cid}] Notice: {ch_res['error']}")
            for item in ch_res.get("results", []):
                print(
                    f"  [{cid}] {item['video_id']} -> {item['verification_status']} "
                    f"(verified_public={item['verified_public']})"
                )

    return 0


if __name__ == "__main__":
    sys.exit(main())
