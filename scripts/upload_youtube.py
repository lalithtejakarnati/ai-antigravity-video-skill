#!/usr/bin/env python3
"""YouTube video uploader & channel-verified sequencer using OAuth2 credentials.

Supports:
- Independent dual-channel authentication and token storage:
  - onthebackpage / backpage ("The Back Page", ID: UCnNlqx4Cu7OgNrpLAJ8iJRQ)
  - promptlogic ("Practical Tech & Career Lab", ID: UCeUHOazenFjyyNgOvVq91ng)
- Strict fail-closed channel ID verification against channels/*.json & API.
- Headless fail-fast OAuth checks (never blocks 300s in CI/headless without refresh_token).
- Secure 0o600 permissions on all token and upload history writes.
- Configurable selfDeclaredMadeForKids from parameter or channel config.
- Two-stage duplicate-upload prevention: local SHA-256 hash + recent channel uploads check.
- Jittered exponential backoff + HTTP 401 token refresh recovery.
- Clean surfacing of thumbnail & playlist errors and recommended scope gaps.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import http.server
import json
import os
import random
import re
import socket
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

ROOT_DIR = Path(__file__).resolve().parent.parent
CHANNELS_DIR = ROOT_DIR / "channels"
FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
CLIENT_SECRETS_FILE = FH / "client_secrets.json"
TOKEN_DIR = FH / "tokens"

# Minimum scopes kept for compatibility with existing authorized tokens
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

# Full recommended scopes enabling playlists, pinned comments, auto-remediation, and retention analytics
RECOMMENDED_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

DEFAULT_CHANNEL_CONFIGS: Dict[str, Dict[str, Any]] = {
    "onthebackpage": {
        "channel_id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
        "name": "The Back Page",
        "handle": "@onthebackpage",
        "token_filename": "token_onthebackpage.json",
        "token_path": "tokens/token_backpage.json",
        "default_category": "27",
        "self_declared_made_for_kids": False,
    },
    "promptlogic": {
        "channel_id": "UCeUHOazenFjyyNgOvVq91ng",
        "name": "Practical Tech & Career Lab",
        "handle": "@promptlogiclab",
        "token_filename": "token_promptlogic.json",
        "token_path": "tokens/token_promptlogic.json",
        "default_category": "28",
        "self_declared_made_for_kids": False,
    },
}

CHANNEL_ALIASES: Dict[str, str] = {
    "backpage": "onthebackpage",
    "thebackpage": "onthebackpage",
    "@onthebackpage": "onthebackpage",
    "@promptlogiclab": "promptlogic",
}


def _short_channel_id(canonical_channel: str) -> str:
    return "backpage" if canonical_channel == "onthebackpage" else canonical_channel


def load_channel_configs(channels_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load canonical channel configs merged with channels/*.json on disk."""
    cdir = channels_dir or CHANNELS_DIR
    merged: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in DEFAULT_CHANNEL_CONFIGS.items()}

    mapping = {
        "onthebackpage": ["onthebackpage.json", "backpage.json"],
        "promptlogic": ["promptlogic.json"],
    }
    for canonical, filenames in mapping.items():
        # Prefer backpage.json / promptlogic.json as active runtime config when both exist
        for fn in reversed(filenames):
            p = cdir / fn
            if p.exists():
                try:
                    disk_cfg = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(disk_cfg, dict):
                    merged[canonical]["disk_config_file"] = str(p)
                    if disk_cfg.get("channel_id"):
                        merged[canonical]["channel_id"] = str(disk_cfg["channel_id"])
                    if disk_cfg.get("name"):
                        merged[canonical]["name"] = str(disk_cfg["name"])
                    if disk_cfg.get("handle"):
                        merged[canonical]["handle"] = str(disk_cfg["handle"])
                    if disk_cfg.get("category_id"):
                        merged[canonical]["default_category"] = str(disk_cfg["category_id"])
                    if disk_cfg.get("token_path"):
                        merged[canonical]["token_path"] = str(disk_cfg["token_path"])
                    if "self_declared_made_for_kids" in disk_cfg:
                        merged[canonical]["self_declared_made_for_kids"] = bool(
                            disk_cfg["self_declared_made_for_kids"]
                        )
                    break
    return merged


CHANNEL_CONFIGS: Dict[str, Dict[str, Any]] = load_channel_configs()


def write_secure_file(path: Path, content: str, mode: int = 0o600) -> None:
    """Atomically write file with strict permissions (0o600 by default)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
    finally:
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def is_headless_environment() -> bool:
    """Return True when running in CI, headless mode, or without an interactive TTY."""
    for env_key in ("CI", "GITHUB_ACTIONS", "HEADLESS", "NO_BROWSER"):
        if os.environ.get(env_key, "").strip().lower() in ("1", "true", "yes", "on"):
            return True
    try:
        return not (sys.stdin and sys.stdin.isatty())
    except Exception:
        return True


def check_scope_compatibility(granted_scopes: Optional[List[str]]) -> Dict[str, Any]:
    """Inspect OAuth scopes against required SCOPES and RECOMMENDED_SCOPES."""
    scopes = [str(s).strip() for s in (granted_scopes or []) if str(s).strip()]
    low = [s.lower() for s in scopes]

    missing_required = [
        req for req in SCOPES if not any(req.lower() == g or req.rsplit("/", 1)[-1].lower() in g for g in low)
    ]
    missing_recommended = [
        rec for rec in RECOMMENDED_SCOPES if not any(rec.lower() == g or rec.rsplit("/", 1)[-1].lower() in g for g in low)
    ]

    has_force_ssl = any("youtube.force-ssl" in s or s.rstrip("/").endswith("/auth/youtube") for s in low)
    has_analytics = any("yt-analytics" in s for s in low)

    warnings = []
    if scopes and not has_force_ssl:
        warnings.append(
            "Token lacks youtube.force-ssl scope; playlists, comments, and auto-remediation may be restricted."
        )
    if scopes and not has_analytics:
        warnings.append(
            "Token lacks yt-analytics.readonly scope; retention analytics will be skipped."
        )

    return {
        "granted_scopes": scopes,
        "has_required": len(missing_required) == 0,
        "missing_required": missing_required,
        "missing_recommended": missing_recommended,
        "has_force_ssl": has_force_ssl,
        "has_analytics": has_analytics,
        "warnings": warnings,
    }


def compute_backoff_delay(attempt: int, base: float = 2.0, cap: float = 60.0) -> float:
    """Compute jittered exponential backoff delay in seconds."""
    exp = min(cap, base ** max(1, int(attempt)))
    jitter = random.uniform(0.25, 1.5)
    return min(cap, exp + jitter)


class OAuthRedirectHandler(http.server.BaseHTTPRequestHandler):
    """Robust redirect handler that captures OAuth code and ignores probes."""

    def do_GET(self):
        if "code=" in self.path or "error=" in self.path:
            self.server.authorization_response = f"http://localhost:{self.server.server_port}{self.path}"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            html = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Authentication Successful</title>"
                "<style>body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;"
                "text-align: center; padding: 60px 20px; background: #fdfdfd; color: #222; }"
                ".box { max-width: 480px; margin: 0 auto; padding: 32px; border: 1px solid #e0e0e0; border-radius: 12px; background: #fff; }"
                "h2 { color: #1a73e8; margin-bottom: 12px; } p { font-size: 15px; color: #555; }</style></head>"
                "<body><div class='box'><h2>Authentication Successful!</h2>"
                "<p>YouTube access has been granted. You can close this tab and return to your terminal.</p>"
                "</div></body></html>"
            )
            self.wfile.write(html.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def run_robust_auth_flow(
    client_secrets_file: Path,
    scopes: List[str],
    timeout_seconds: int = 300,
    allow_interactive: bool = False,
) -> Credentials:
    """Launch interactive OAuth flow using loopback server (fails fast in headless mode)."""
    if not allow_interactive and is_headless_environment():
        raise RuntimeError(
            "Headless/CI environment detected: interactive browser OAuth flow cannot run. "
            "Provide a valid token file with refresh_token."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets_file), scopes)
    server = http.server.HTTPServer(("127.0.0.1", 0), OAuthRedirectHandler)
    server.authorization_response = None
    server.timeout = 2.0
    port = server.server_port

    flow.redirect_uri = f"http://localhost:{port}/"
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")

    print("\n" + "=" * 70)
    print("Please visit this URL in your browser to authorize this application:")
    print(auth_url)
    print("=" * 70 + "\n", flush=True)

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    start_time = time.time()
    while server.authorization_response is None:
        if time.time() - start_time > timeout_seconds:
            server.server_close()
            raise TimeoutError(f"Timed out waiting for authentication response after {timeout_seconds}s")
        server.handle_request()

    server.server_close()
    auth_response = server.authorization_response.replace("http://", "https://")
    flow.fetch_token(authorization_response=auth_response)
    return flow.credentials


def resolve_channel(channel_input: Optional[str]) -> str:
    """Resolve and validate channel identifier. Fails closed on unknown channel."""
    if not channel_input:
        raise ValueError(
            "Channel identifier is required. Specify --channel onthebackpage or --channel promptlogic."
        )
    normalized = str(channel_input).strip().lower()
    canonical = CHANNEL_ALIASES.get(normalized, normalized)
    if canonical not in CHANNEL_CONFIGS:
        allowed = ", ".join(CHANNEL_CONFIGS.keys())
        raise ValueError(f"Unknown channel identifier '{channel_input}'. Supported channels: {allowed}")
    return canonical


def validate_channel_config_consistency(
    canonical_channel: str,
    channels_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate expected channel_id against CHANNEL_CONFIGS and channels/*.json. Fails closed."""
    configs = load_channel_configs(channels_dir=channels_dir) if channels_dir else CHANNEL_CONFIGS
    if canonical_channel not in configs:
        raise ValueError(f"Channel '{canonical_channel}' is missing from channel configuration.")

    cfg = dict(configs[canonical_channel])
    expected_id = str(cfg.get("channel_id") or "").strip()
    if not expected_id:
        raise ValueError(f"Channel '{canonical_channel}' is missing required 'channel_id'. Failing closed.")

    cdir = channels_dir or CHANNELS_DIR
    short_cid = _short_channel_id(canonical_channel)
    for fname in (f"{short_cid}.json", f"{canonical_channel}.json"):
        p = cdir / fname
        if p.exists():
            try:
                disk_data = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                raise ValueError(f"Failed to parse channel config {p}: {e}") from e
            disk_cid = str(disk_data.get("channel_id") or "").strip()
            if not disk_cid:
                raise ValueError(f"Channel config {p} is missing 'channel_id'. Failing closed.")
            if disk_cid != expected_id:
                raise ValueError(
                    f"Channel config ID mismatch for '{canonical_channel}': {p} has '{disk_cid}' vs expected '{expected_id}'."
                )

    return cfg


def resolve_made_for_kids(
    canonical_channel: str,
    made_for_kids: Optional[bool] = None,
    channels_dir: Optional[Path] = None,
) -> bool:
    """Resolve selfDeclaredMadeForKids from explicit override or channel config (default False)."""
    if made_for_kids is not None:
        return bool(made_for_kids)
    cfg = validate_channel_config_consistency(canonical_channel, channels_dir=channels_dir)
    return bool(cfg.get("self_declared_made_for_kids", False))


def get_channel_token_file(
    channel: str,
    custom_fh: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
) -> Path:
    """Return path to channel token file, checking credential directories and channel config."""
    fh = custom_fh or FH
    canonical = resolve_channel(channel)
    configs = load_channel_configs(channels_dir=channels_dir) if channels_dir else CHANNEL_CONFIGS
    cfg = configs[canonical]
    token_fn = cfg["token_filename"]
    cfg_token_path = cfg.get("token_path")

    candidates: List[Path] = [
        fh / "tokens" / token_fn,
        fh / token_fn,
    ]
    if cfg_token_path:
        tp = Path(cfg_token_path)
        candidates.append(fh / "tokens" / tp.name)
        candidates.append(fh / tp.name)
        if custom_fh is None:
            candidates.append(tp if tp.is_absolute() else ROOT_DIR / tp)

    if custom_fh is None:
        candidates.append(ROOT_DIR / "tokens" / token_fn)

    if canonical == "onthebackpage":
        candidates.extend([
            fh / "tokens" / "token_backpage.json",
            fh / "token_backpage.json",
        ])
        if custom_fh is None:
            candidates.append(ROOT_DIR / "tokens" / "token_backpage.json")

    for p in candidates:
        if p.exists():
            return p

    return fh / "tokens" / token_fn


def get_client_secrets_file(custom_fh: Optional[Path] = None) -> Path:
    """Locate client_secrets.json in credential directory or workspace."""
    fh = custom_fh or FH
    candidates = [
        fh / "client_secrets.json",
    ]
    if custom_fh is None:
        candidates.extend([
            ROOT_DIR / "client_secrets.json",
            Path("client_secrets.json"),
        ])
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def get_credentials(
    channel: str,
    force_reauth: bool = False,
    custom_fh: Optional[Path] = None,
    allow_interactive: bool = False,
    channels_dir: Optional[Path] = None,
) -> Credentials:
    """Load or refresh credentials for the specified channel.

    Enforces 0o600 permissions when saving tokens and fails fast in headless
    environments when refresh_token is missing or refresh fails.
    """
    token_file = get_channel_token_file(channel, custom_fh=custom_fh, channels_dir=channels_dir)
    client_secrets = get_client_secrets_file(custom_fh=custom_fh)

    creds: Optional[Credentials] = None
    if token_file.exists() and not force_reauth:
        try:
            # Preserve existing token's granted scopes (including force-ssl / yt-analytics)
            creds = Credentials.from_authorized_user_file(str(token_file), scopes=None)
        except Exception as e:
            print(f"[{channel}] Warning: Could not load token from {token_file.name}: {e}", file=sys.stderr)
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print(f"[{channel}] Refreshing expired access token ({token_file.name})...")
            try:
                creds.refresh(Request())
                write_secure_file(token_file, creds.to_json(), mode=0o600)
                print(f"[{channel}] Refreshed credentials saved securely (0600).")
            except Exception as e:
                print(f"[{channel}] Token refresh failed ({e}).", file=sys.stderr)
                creds = None

        if not creds:
            if not allow_interactive and is_headless_environment():
                raise RuntimeError(
                    f"[{channel}] Headless/CI fail-fast: valid credentials or refresh_token missing at {token_file}. "
                    f"Cannot run interactive browser OAuth flow."
                )
            if not client_secrets.exists():
                raise FileNotFoundError(f"Client secrets file not found at {client_secrets}")
            print(f"[{channel}] Launching OAuth flow using {client_secrets.name}...")
            creds = run_robust_auth_flow(
                client_secrets,
                RECOMMENDED_SCOPES,
                allow_interactive=allow_interactive,
            )
            write_secure_file(token_file, creds.to_json(), mode=0o600)
            print(f"[{channel}] Saved OAuth token securely (0600) to {token_file}")

    return creds


def get_youtube_service(
    channel: str,
    force_reauth: bool = False,
    custom_fh: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
):
    """Return authenticated YouTube API client for the specified channel."""
    creds = get_credentials(
        channel,
        force_reauth=force_reauth,
        custom_fh=custom_fh,
        channels_dir=channels_dir,
    )
    return build("youtube", "v3", credentials=creds)


def verify_authenticated_channel(youtube, expected_channel_id: str, channel_name: str) -> Dict[str, Any]:
    """Verify that authenticated credentials match expected YouTube channel ID. Fails closed."""
    if not expected_channel_id:
        raise ValueError(f"Expected channel_id is missing for '{channel_name}'. Failing closed.")

    try:
        res = youtube.channels().list(mine=True, part="id,snippet,contentDetails").execute()
    except TypeError:
        res = youtube.channels().list(mine=True, part="id,snippet").execute()

    items = res.get("items", [])
    if not items:
        raise PermissionError(f"No YouTube channel found for authenticated token ({channel_name}).")

    auth_info = items[0]
    actual_id = auth_info.get("id")
    actual_title = auth_info.get("snippet", {}).get("title", "")
    actual_handle = auth_info.get("snippet", {}).get("customUrl", "")
    uploads_playlist_id = (
        auth_info.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads")
    )

    if actual_id != expected_channel_id:
        raise ValueError(
            f"Channel ID mismatch! Expected channel '{expected_channel_id}' ({channel_name}), "
            f"but authenticated token belongs to '{actual_id}' ('{actual_title}'). "
            f"Failing closed to prevent unauthorized upload."
        )

    return {
        "channel_id": actual_id,
        "channel_name": actual_title,
        "handle": actual_handle,
        "uploads_playlist_id": uploads_playlist_id,
    }


def compute_file_hash(file_path: Path) -> str:
    """Compute SHA-256 hash of a video file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_history_file(channel: str, custom_fh: Optional[Path] = None) -> Path:
    """Return path to channel upload history file."""
    fh = custom_fh or FH
    return fh / "history" / f"upload_history_{channel}.json"


def _normalize_title_for_dedup(title: Optional[str]) -> str:
    return re.sub(r"\s+", " ", str(title or "").strip().lower())


def check_remote_duplicate_upload(
    youtube: Any,
    title: Optional[str] = None,
    uploads_playlist_id: Optional[str] = None,
    publish_at: Optional[str] = None,
    recent_hours: float = 18.0,
) -> Optional[Dict[str, Any]]:
    """Query recent uploads on the channel to prevent duplicate uploads across retries/CI crashes."""
    norm_target = _normalize_title_for_dedup(title)
    if not youtube or not norm_target:
        return None

    try:
        playlist_id = uploads_playlist_id
        if not playlist_id:
            ch_res = youtube.channels().list(mine=True, part="contentDetails").execute()
            ch_items = ch_res.get("items", [])
            if ch_items:
                playlist_id = (
                    ch_items[0]
                    .get("contentDetails", {})
                    .get("relatedPlaylists", {})
                    .get("uploads")
                )

        if not playlist_id:
            return None

        pl_res = youtube.playlistItems().list(
            playlistId=playlist_id,
            part="snippet,contentDetails,status",
            maxResults=25,
        ).execute()
        pl_items = pl_res.get("items", [])
        if not pl_items:
            return None

        vid_ids = []
        snippet_map: Dict[str, Dict[str, Any]] = {}
        for item in pl_items:
            snip = item.get("snippet", {})
            vid = item.get("contentDetails", {}).get("videoId") or snip.get("resourceId", {}).get("videoId")
            if vid:
                vid_ids.append(vid)
                snippet_map[vid] = snip

        # Enrich with videos.list for accurate publishAt & uploadStatus if supported
        video_details: Dict[str, Dict[str, Any]] = {}
        if vid_ids:
            try:
                v_res = youtube.videos().list(
                    part="snippet,status",
                    id=",".join(vid_ids[:25]),
                ).execute()
                for v_item in v_res.get("items", []):
                    video_details[v_item.get("id")] = v_item
            except Exception:
                pass

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        for vid in vid_ids:
            v_item = video_details.get(vid, {})
            v_snip = v_item.get("snippet") or snippet_map.get(vid, {})
            v_status = v_item.get("status", {})
            item_title = v_snip.get("title", "")
            if _normalize_title_for_dedup(item_title) != norm_target:
                continue

            item_publish_at = v_status.get("publishAt")
            if publish_at and item_publish_at:
                if str(publish_at).strip() == str(item_publish_at).strip():
                    return {
                        "video_id": vid,
                        "title": item_title,
                        "publish_at": item_publish_at,
                        "uploaded_at": v_snip.get("publishedAt"),
                        "source": "youtube_api",
                    }
            elif not publish_at:
                pub_raw = v_snip.get("publishedAt")
                if pub_raw:
                    try:
                        pub_dt = datetime.datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                        if (now_utc - pub_dt).total_seconds() <= recent_hours * 3600:
                            return {
                                "video_id": vid,
                                "title": item_title,
                                "publish_at": item_publish_at,
                                "uploaded_at": pub_raw,
                                "source": "youtube_api",
                            }
                    except Exception:
                        pass
                else:
                    return {
                        "video_id": vid,
                        "title": item_title,
                        "publish_at": item_publish_at,
                        "source": "youtube_api",
                    }
    except Exception:
        return None

    return None


def check_duplicate_upload(
    video_path: Path,
    channel: str,
    custom_fh: Optional[Path] = None,
    youtube: Any = None,
    title: Optional[str] = None,
    publish_at: Optional[str] = None,
    uploads_playlist_id: Optional[str] = None,
    root_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Check if this video was already uploaded via SHA-256 hash or recent YouTube uploads."""
    file_hash = compute_file_hash(video_path)
    hist_candidates = [get_history_file(channel, custom_fh=custom_fh)]
    if custom_fh is None or root_dir is not None:
        rdir = root_dir or ROOT_DIR
        short_cid = _short_channel_id(channel)
        hist_candidates.extend([
            rdir / "history" / f"upload_history_{channel}.json",
            rdir / "history" / f"{short_cid}_published.json",
        ])

    norm_title = _normalize_title_for_dedup(title)
    for hist_file in hist_candidates:
        if not hist_file.exists():
            continue
        try:
            history = json.loads(hist_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(history, list):
            continue
        for entry in history:
            if not isinstance(entry, dict) or not entry.get("video_id"):
                continue
            if entry.get("file_hash") and entry.get("file_hash") == file_hash:
                return entry
            if norm_title and publish_at:
                if (
                    _normalize_title_for_dedup(entry.get("title")) == norm_title
                    and str(entry.get("publish_at") or "").strip() == str(publish_at).strip()
                ):
                    return {**entry, "file_hash": entry.get("file_hash") or file_hash}

    if youtube is not None and title:
        remote_dup = check_remote_duplicate_upload(
            youtube,
            title=title,
            uploads_playlist_id=uploads_playlist_id,
            publish_at=publish_at,
        )
        if remote_dup:
            remote_dup.setdefault("file_hash", file_hash)
            return remote_dup

    return None


def record_upload_history(
    record: Dict[str, Any],
    channel: str,
    custom_fh: Optional[Path] = None,
    root_dir: Optional[Path] = None,
) -> None:
    """Persist upload record to channel history file with 0o600 permissions."""
    hist_file = get_history_file(channel, custom_fh=custom_fh)
    history: List[Dict[str, Any]] = []
    if hist_file.exists():
        try:
            history = json.loads(hist_file.read_text(encoding="utf-8"))
        except Exception:
            history = []
    history.append(record)
    write_secure_file(hist_file, json.dumps(history, indent=2), mode=0o600)

    # Mirror into workspace history/ only when running against real workspace (not isolated tmp custom_fh)
    if custom_fh is None or root_dir is not None:
        rdir = root_dir or ROOT_DIR
        ws_hist = rdir / "history" / f"upload_history_{channel}.json"
        if ws_hist.parent.exists():
            try:
                ws_history = []
                if ws_hist.exists():
                    ws_history = json.loads(ws_hist.read_text(encoding="utf-8"))
                ws_history.append(record)
                write_secure_file(ws_hist, json.dumps(ws_history, indent=2), mode=0o600)
            except Exception:
                pass


def retrieve_video_info(youtube, video_id: str) -> Dict[str, Any]:
    """Retrieve uploaded video details using YouTube Data API."""
    res = youtube.videos().list(part="id,snippet,status", id=video_id).execute()
    items = res.get("items", [])
    if not items:
        raise ValueError(f"Uploaded video '{video_id}' could not be retrieved from YouTube Data API.")
    item = items[0]
    return {
        "video_id": item["id"],
        "channel_id": item["snippet"]["channelId"],
        "title": item["snippet"]["title"],
        "privacy": item["status"]["privacyStatus"],
        "upload_status": item["status"].get("uploadStatus"),
    }


def _create_or_get_playlist_with_status(
    youtube,
    series_title: str,
    privacy: str = "private",
    granted_scopes: Optional[List[str]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Create YouTube playlist and surface scope/API errors cleanly."""
    if granted_scopes:
        scope_info = check_scope_compatibility(granted_scopes)
        if not scope_info["has_force_ssl"]:
            msg = "Playlist creation skipped: token lacks youtube.force-ssl scope."
            print(f"  [Notice] {msg}")
            return None, msg
    try:
        body = {
            "snippet": {
                "title": series_title,
                "description": f"Official series: {series_title}.",
            },
            "status": {
                "privacyStatus": privacy,
            },
        }
        res = youtube.playlists().insert(part="snippet,status", body=body).execute()
        pid = res.get("id")
        print(f"  ✓ Created YouTube Series Playlist: '{series_title}' (ID: {pid})")
        return pid, None
    except Exception as e:
        err = f"Playlist creation failed: {e}"
        print(f"  [Notice] {err}")
        return None, err


def create_or_get_playlist(youtube, series_title: str, privacy: str = "private") -> Optional[str]:
    """Create YouTube playlist, gracefully returning None if scope unavailable."""
    pid, _ = _create_or_get_playlist_with_status(youtube, series_title, privacy=privacy)
    return pid


def _add_video_to_playlist_with_status(
    youtube,
    playlist_id: str,
    video_id: str,
    granted_scopes: Optional[List[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """Append video to playlist and return (success, error_message)."""
    if not playlist_id or not video_id:
        return False, "Missing playlist_id or video_id"
    if granted_scopes:
        scope_info = check_scope_compatibility(granted_scopes)
        if not scope_info["has_force_ssl"]:
            msg = "Playlist assignment skipped: token lacks youtube.force-ssl scope."
            print(f"  [Notice] {msg}")
            return False, msg
    try:
        body = {
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {
                    "kind": "youtube#video",
                    "videoId": video_id,
                },
            }
        }
        youtube.playlistItems().insert(part="snippet", body=body).execute()
        print(f"  ✓ Added video {video_id} to Playlist {playlist_id}")
        return True, None
    except Exception as e:
        err = f"Adding video to playlist failed: {e}"
        print(f"  [Notice] {err}")
        return False, err


def add_video_to_playlist(youtube, playlist_id: str, video_id: str) -> bool:
    """Append video to playlist in chronological order."""
    ok, _ = _add_video_to_playlist_with_status(youtube, playlist_id, video_id)
    return ok


def post_video_comment(
    youtube,
    video_id: str,
    comment_text: str,
    granted_scopes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Post a top-level comment when youtube.force-ssl scope is granted; otherwise skip safely."""
    if not comment_text or not video_id:
        return {"posted": False, "pinned": False, "reason": "Empty comment or video_id"}

    scopes = [s.lower() for s in (granted_scopes or [])]
    has_force_ssl = any("youtube.force-ssl" in s or s.rstrip("/").endswith("/auth/youtube") for s in scopes)
    if not has_force_ssl:
        return {
            "posted": False,
            "pinned": False,
            "reason": "OAuth token lacks youtube.force-ssl scope; post & pin manually in YouTube Studio.",
        }

    try:
        resp = youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {
                            "textOriginal": comment_text,
                        }
                    },
                }
            },
        ).execute()
        return {
            "posted": True,
            "pinned": False,
            "comment_id": resp.get("id"),
            "reason": "Comment posted via API; YouTube Data API has no pin endpoint — click Pin in YouTube Studio.",
        }
    except Exception as e:
        return {
            "posted": False,
            "pinned": False,
            "reason": f"Comment insert skipped ({e}); post & pin manually in YouTube Studio.",
        }


def _refresh_service_on_401(
    canonical_channel: str,
    custom_fh: Optional[Path] = None,
    channels_dir: Optional[Path] = None,
) -> Any:
    """Refresh expired/revoked access token after HTTP 401 and rebuild YouTube client."""
    token_file = get_channel_token_file(
        canonical_channel,
        custom_fh=custom_fh,
        channels_dir=channels_dir,
    )
    if not token_file.exists():
        raise RuntimeError(f"[{canonical_channel}] Cannot recover from HTTP 401: token file missing.")

    creds = Credentials.from_authorized_user_file(str(token_file), scopes=None)
    if not creds.refresh_token:
        raise RuntimeError(f"[{canonical_channel}] Cannot recover from HTTP 401: refresh_token missing.")
    creds.refresh(Request())
    write_secure_file(token_file, creds.to_json(), mode=0o600)
    return build("youtube", "v3", credentials=creds)


def upload_video(
    video_path: str,
    title: str,
    channel: str,
    description: str = "",
    tags: Optional[List[str]] = None,
    privacy: str = "private",
    publish_at: Optional[str] = None,
    category_id: Optional[str] = None,
    cleanup: bool = False,
    thumbnail_path: Optional[str] = None,
    series_title: Optional[str] = None,
    series_playlist_id: Optional[str] = None,
    episode: Optional[int] = None,
    total_episodes: int = 5,
    allow_duplicate: bool = False,
    custom_fh: Optional[Path] = None,
    max_retries: int = 5,
    made_for_kids: Optional[bool] = None,
    channels_dir: Optional[Path] = None,
    root_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Upload video to YouTube with channel verification, retry handling, and duplicate protection."""
    canonical_channel = resolve_channel(channel)
    cfg = validate_channel_config_consistency(canonical_channel, channels_dir=channels_dir)
    expected_channel_id = cfg["channel_id"]

    v_path = Path(video_path).resolve()
    if not v_path.is_file():
        raise FileNotFoundError(f"Video file not found at {v_path}")

    if privacy not in ["private", "unlisted", "public"]:
        raise ValueError(f"Invalid privacy status '{privacy}'. Must be private, unlisted, or public.")

    effective_privacy = privacy
    if publish_at:
        try:
            datetime.datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
        except ValueError as e:
            raise ValueError(f"Invalid ISO-8601 publishAt timestamp '{publish_at}': {e}")
        if effective_privacy != "private":
            print(f"  [schedule] Setting privacyStatus='private' alongside publishAt={publish_at} (required by YouTube Data API).")
            effective_privacy = "private"

    resolved_category = category_id or cfg["default_category"]
    resolved_made_for_kids = resolve_made_for_kids(
        canonical_channel,
        made_for_kids=made_for_kids,
        channels_dir=channels_dir,
    )
    safe_title = str(title or v_path.stem).replace("<", "").replace(">", "")
    safe_description = (
        str(description or "")
        .replace("<->", "—")
        .replace("->", "—")
        .replace("<-", "—")
        .replace("<", "(")
        .replace(">", ")")[:5000]
    )

    # 1. Local SHA-256 duplicate-upload protection
    if not allow_duplicate:
        dup = check_duplicate_upload(
            v_path,
            canonical_channel,
            custom_fh=custom_fh,
            title=safe_title,
            publish_at=publish_at,
            root_dir=root_dir,
        )
        if dup:
            raise ValueError(
                f"Duplicate upload detected: video with SHA-256 hash {dup.get('file_hash', '')[:12]} "
                f"was already uploaded as video ID {dup['video_id']} on {dup.get('uploaded_at')}. "
                f"Use --allow-duplicate to force upload."
            )

    # 2. Authenticate with channel credentials
    youtube = get_youtube_service(
        canonical_channel,
        custom_fh=custom_fh,
        channels_dir=channels_dir,
    )

    # Inspect token scopes cleanly without crashing if token_file isn't used in mocked tests
    granted_scopes: List[str] = []
    token_file = get_channel_token_file(canonical_channel, custom_fh=custom_fh, channels_dir=channels_dir)
    if token_file.exists():
        try:
            granted_scopes = json.loads(token_file.read_text(encoding="utf-8")).get("scopes", [])
        except Exception:
            granted_scopes = []
    scope_status = check_scope_compatibility(granted_scopes)

    # 3. Verify channel identity before upload (Fail closed!)
    channel_identity = verify_authenticated_channel(
        youtube,
        expected_channel_id=expected_channel_id,
        channel_name=cfg["name"],
    )
    actual_channel_id = channel_identity["channel_id"]

    # 4. Live YouTube API duplicate check (catches prior upload if local history wasn't committed)
    if not allow_duplicate:
        remote_dup = check_remote_duplicate_upload(
            youtube,
            title=safe_title,
            uploads_playlist_id=channel_identity.get("uploads_playlist_id"),
            publish_at=publish_at,
        )
        if remote_dup:
            raise ValueError(
                f"Duplicate upload detected via YouTube API: video '{safe_title}' "
                f"already exists on channel as ID {remote_dup['video_id']}. "
                f"Use --allow-duplicate to force upload."
            )

    status_body: Dict[str, Any] = {
        "privacyStatus": effective_privacy,
        "selfDeclaredMadeForKids": resolved_made_for_kids,
    }
    if publish_at:
        status_body["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": safe_title,
            "description": safe_description,
            "tags": tags or [],
            "categoryId": str(resolved_category),
        },
        "status": status_body,
    }

    def _build_upload_request(yt_client):
        media = MediaFileUpload(
            str(v_path),
            chunksize=4 * 1024 * 1024,
            resumable=True,
            mimetype="video/mp4",
        )
        return yt_client.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

    print(f"\n[{cfg['name']}] Starting upload for: {v_path.name}")
    print(f"  Channel ID:    {actual_channel_id}")
    print(f"  Title:         {body['snippet']['title']}")
    print(f"  Privacy:       {effective_privacy}")
    print(f"  MadeForKids:   {resolved_made_for_kids}")
    if publish_at:
        print(f"  PublishAt:     {publish_at}")
    print(f"  Category:      {resolved_category}")
    if tags:
        print(f"  Tags:          {', '.join(tags)}")

    request = _build_upload_request(youtube)

    # Resumable upload with jittered exponential backoff + HTTP 401 token refresh recovery
    response = None
    retry_count = 0
    auth_refresh_count = 0
    max_auth_refreshes = 2

    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  Uploading... {pct}%", flush=True)
            retry_count = 0
        except HttpError as e:
            status_code = getattr(getattr(e, "resp", None), "status", None)
            err_str = str(e)
            if "uploadLimitExceeded" in err_str or "quotaExceeded" in err_str:
                raise
            if status_code == 401 and auth_refresh_count < max_auth_refreshes:
                auth_refresh_count += 1
                print(
                    f"  [{canonical_channel}] HTTP 401 unauthorized; refreshing OAuth token (attempt {auth_refresh_count}/{max_auth_refreshes})...",
                    file=sys.stderr,
                )
                try:
                    youtube = _refresh_service_on_401(
                        canonical_channel,
                        custom_fh=custom_fh,
                        channels_dir=channels_dir,
                    )
                    request = _build_upload_request(youtube)
                    continue
                except Exception:
                    raise e
            if status_code in (408, 429, 500, 502, 503, 504) and retry_count < max_retries:
                retry_count += 1
                sleep_sec = compute_backoff_delay(retry_count)
                print(
                    f"  Transient HTTP error ({status_code}). Retrying in {sleep_sec:.1f}s (attempt {retry_count}/{max_retries})...",
                    file=sys.stderr,
                )
                time.sleep(sleep_sec)
            else:
                raise
        except (IOError, ConnectionError, TimeoutError, socket.error) as e:
            if retry_count < max_retries:
                retry_count += 1
                sleep_sec = compute_backoff_delay(retry_count)
                print(
                    f"  Network error ({e}). Retrying in {sleep_sec:.1f}s (attempt {retry_count}/{max_retries})...",
                    file=sys.stderr,
                )
                time.sleep(sleep_sec)
            else:
                raise

    video_id = response.get("id")
    watch_url = f"https://youtu.be/{video_id}"
    studio_url = f"https://studio.youtube.com/video/{video_id}/edit"
    print("\nUpload complete!")
    print(f"  Video ID:   {video_id}")
    print(f"  Watch URL:  {watch_url}")
    print(f"  Studio URL: {studio_url}")

    # Custom thumbnail attachment with explicit status surfacing
    thumbnail_uploaded = False
    thumbnail_error: Optional[str] = None
    if thumbnail_path:
        t_path = Path(thumbnail_path)
        if not t_path.exists():
            thumbnail_error = f"Thumbnail file not found: {t_path}"
            print(f"  [Notice] {thumbnail_error}")
        else:
            try:
                print(f"  Attaching custom thumbnail: {t_path.name}...")
                thumb_media = MediaFileUpload(str(t_path), mimetype="image/jpeg")
                youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
                thumbnail_uploaded = True
                print("  ✓ Custom thumbnail attached successfully.")
            except Exception as e:
                thumbnail_uploaded = False
                thumbnail_error = str(e)
                print(f"  [Notice] Custom thumbnail failed: {e}")

    # Series Playlist Handling with explicit error surfacing
    active_playlist_id = series_playlist_id
    playlist_added = False
    playlist_error: Optional[str] = None
    if episode == 1 and series_title and not active_playlist_id:
        active_playlist_id, create_err = _create_or_get_playlist_with_status(
            youtube,
            series_title,
            privacy=effective_privacy,
            granted_scopes=granted_scopes or None,
        )
        if create_err:
            playlist_error = create_err

    if active_playlist_id:
        playlist_added, add_err = _add_video_to_playlist_with_status(
            youtube,
            active_playlist_id,
            video_id,
            granted_scopes=granted_scopes or None,
        )
        if add_err:
            playlist_error = add_err

    # Persist upload record to history
    file_hash = compute_file_hash(v_path)
    record = {
        "video_id": video_id,
        "channel": canonical_channel,
        "channel_id": actual_channel_id,
        "channel_name": channel_identity["channel_name"],
        "title": body["snippet"]["title"],
        "privacy": effective_privacy,
        "publish_at": publish_at,
        "made_for_kids": resolved_made_for_kids,
        "thumbnail_uploaded": thumbnail_uploaded,
        "thumbnail_error": thumbnail_error,
        "playlist_id": active_playlist_id,
        "playlist_added": playlist_added,
        "playlist_error": playlist_error,
        "file_path": str(v_path),
        "file_hash": file_hash,
        "file_size": v_path.stat().st_size,
        "watch_url": watch_url,
        "studio_url": studio_url,
        "uploaded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    record_upload_history(record, canonical_channel, custom_fh=custom_fh, root_dir=root_dir)

    if cleanup and v_path.exists():
        try:
            v_path.unlink(missing_ok=True)
            print(f"  ✓ Post-upload cleanup: removed {v_path.name}")
        except Exception as e:
            print(f"  [Notice] Post-upload cleanup warning: {e}")

    return {
        "status": "success",
        "video_id": video_id,
        "channel": canonical_channel,
        "channel_id": actual_channel_id,
        "watch_url": watch_url,
        "studio_url": studio_url,
        "privacy": effective_privacy,
        "publish_at": publish_at,
        "made_for_kids": resolved_made_for_kids,
        "thumbnail_uploaded": thumbnail_uploaded,
        "thumbnail_error": thumbnail_error,
        "playlist_id": active_playlist_id,
        "playlist_added": playlist_added,
        "playlist_error": playlist_error,
        "scope_status": scope_status,
        "file_hash": file_hash,
    }


def parse_tags(tags_input) -> List[str]:
    """Parse comma-separated or space-separated tags."""
    if not tags_input:
        return []
    if isinstance(tags_input, list):
        parsed = []
        for item in tags_input:
            parsed.extend([t.strip() for t in item.split(",") if t.strip()])
        return parsed
    return [t.strip() for t in str(tags_input).split(",") if t.strip()]


def main():
    parser = argparse.ArgumentParser(description="Upload MP4 videos and manage YouTube web series.")
    parser.add_argument(
        "--channel",
        type=str,
        required=True,
        help="Target channel identifier: onthebackpage, backpage, promptlogic",
    )
    parser.add_argument("--video", type=str, help="Path to video file (.mp4)")
    parser.add_argument("--title", type=str, default="", help="Title of the video")
    parser.add_argument("--description", type=str, default="", help="Description of the video")
    parser.add_argument("--tags", type=str, nargs="*", help="Tags (comma-separated or list)")
    parser.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="private",
        help="Privacy setting (default: private)",
    )
    parser.add_argument(
        "--publish-at",
        type=str,
        default=None,
        help="Scheduled UTC ISO-8601 publishAt timestamp (e.g. 2026-12-01T13:45:00Z)",
    )
    parser.add_argument("--category", type=str, default=None, help="YouTube category ID")
    parser.add_argument("--thumbnail", type=str, default=None, help="Path to custom thumbnail (.jpg)")
    parser.add_argument("--series-title", type=str, default=None, help="Web series title")
    parser.add_argument("--playlist-id", type=str, default=None, help="Existing YouTube playlist ID")
    parser.add_argument("--episode", type=int, default=None, help="Episode number (1-5)")
    parser.add_argument("--total-episodes", type=int, default=5, help="Total episodes in series (default 5)")
    parser.add_argument(
        "--made-for-kids",
        dest="made_for_kids",
        action="store_true",
        default=None,
        help="Override selfDeclaredMadeForKids=true",
    )
    parser.add_argument(
        "--not-made-for-kids",
        dest="made_for_kids",
        action="store_false",
        default=None,
        help="Override selfDeclaredMadeForKids=false",
    )
    parser.add_argument(
        "--auth-only",
        action="store_true",
        help="Perform auth check and channel identity verification without uploading",
    )
    parser.add_argument(
        "--reauth",
        action="store_true",
        help="Force re-authentication flow for this specific channel",
    )
    parser.add_argument(
        "--allow-duplicate",
        action="store_true",
        help="Bypass duplicate-upload protection",
    )
    parser.add_argument("--cleanup", action="store_true", default=False, help="Clean up local disk after upload")
    parser.add_argument("--no-cleanup", dest="cleanup", action="store_false", help="Keep local files on disk")

    args = parser.parse_args()

    try:
        canonical_channel = resolve_channel(args.channel)
        cfg = validate_channel_config_consistency(canonical_channel)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.auth_only or not args.video:
        print(f"Verifying YouTube authentication for channel '{canonical_channel}' ({cfg['name']})...")
        try:
            youtube = get_youtube_service(canonical_channel, force_reauth=args.reauth)
            token_file = get_channel_token_file(canonical_channel)
            granted_scopes: List[str] = []
            if token_file.exists():
                token_data = json.loads(token_file.read_text(encoding="utf-8"))
                granted_scopes = token_data.get("scopes", [])
            scope_info = check_scope_compatibility(granted_scopes)

            identity = verify_authenticated_channel(
                youtube,
                expected_channel_id=cfg["channel_id"],
                channel_name=cfg["name"],
            )
            print("Authentication check PASSED:")
            print(f"  Channel Identifier: {canonical_channel}")
            print(f"  Channel Name:       {identity['channel_name']}")
            print(f"  Channel ID:         {identity['channel_id']}")
            print(f"  Handle:             {identity['handle']}")
            print(f"  Token File:         {token_file}")
            print(f"  Granted Scopes:     {', '.join(granted_scopes)}")
            if scope_info["missing_recommended"]:
                print(f"  Missing Recommended:{', '.join(scope_info['missing_recommended'])}")
            print(f"  Channel Mismatch Check: PASSED (Matches expected ID: {cfg['channel_id']})")
            if not args.video:
                print("Tip: Provide --video and --title to upload a video.")
            sys.exit(0)
        except Exception as e:
            print(f"Error: Authentication / Channel Verification Failed: {e}", file=sys.stderr)
            sys.exit(1)

    if not args.title:
        args.title = Path(args.video).stem

    tags = parse_tags(args.tags)
    try:
        res = upload_video(
            video_path=args.video,
            title=args.title,
            channel=canonical_channel,
            description=args.description,
            tags=tags,
            privacy=args.privacy,
            publish_at=args.publish_at,
            category_id=args.category,
            cleanup=args.cleanup,
            thumbnail_path=args.thumbnail,
            series_title=args.series_title,
            series_playlist_id=args.playlist_id,
            episode=args.episode,
            total_episodes=args.total_episodes,
            allow_duplicate=args.allow_duplicate,
            made_for_kids=args.made_for_kids,
        )
        print(f"\nSuccessfully uploaded to {cfg['name']}: {res['watch_url']}")
        if res.get("thumbnail_error"):
            print(f"  Thumbnail warning: {res['thumbnail_error']}")
        if res.get("playlist_error"):
            print(f"  Playlist warning:  {res['playlist_error']}")
        sys.exit(0)
    except Exception as e:
        print(f"Upload failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
