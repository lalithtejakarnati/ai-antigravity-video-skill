#!/usr/bin/env python3
"""YouTube video uploader & channel-verified sequencer using OAuth2 credentials.

Supports:
- Independent dual-channel authentication and token storage:
  - onthebackpage ("The Back Page", ID: UCnNlqx4Cu7OgNrpLAJ8iJRQ)
  - promptlogic   ("The Prompt & Logic Lab", ID: UCeUHOazenFjyyNgOvVq91ng)
- Channel ID verification before upload (fails closed on mismatch).
- Resumable uploads with exponential-backoff retry handling.
- Duplicate-upload prevention via SHA-256 fingerprinting.
- Video ID persistence in upload history.
- Private, unlisted, and public visibility with 'private' as the default.
- Series playlist creation and sequencing.
"""

import argparse
import datetime
import hashlib
import http.server
import json
import os
import random
import socket
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
CLIENT_SECRETS_FILE = FH / "client_secrets.json"
TOKEN_DIR = FH / "tokens"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

# Canonical channel configuration and expected YouTube channel IDs
CHANNEL_CONFIGS: Dict[str, Dict[str, Any]] = {
    "onthebackpage": {
        "channel_id": "UCnNlqx4Cu7OgNrpLAJ8iJRQ",
        "name": "The Back Page",
        "handle": "@onthebackpage",
        "token_filename": "token_onthebackpage.json",
        "default_category": "27",  # Education
    },
    "promptlogic": {
        "channel_id": "UCeUHOazenFjyyNgOvVq91ng",
        "name": "The Prompt & Logic Lab",
        "handle": "@promptlogiclab",
        "token_filename": "token_promptlogic.json",
        "default_category": "28",  # Science & Technology
    },
}

CHANNEL_ALIASES: Dict[str, str] = {
    "backpage": "onthebackpage",
    "thebackpage": "onthebackpage",
    "@onthebackpage": "onthebackpage",
    "@promptlogiclab": "promptlogic",
}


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


def run_robust_auth_flow(client_secrets_file: Path, scopes: List[str], timeout_seconds: int = 300) -> Credentials:
    """Launch interactive OAuth flow using loopback server."""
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


def get_channel_token_file(channel: str, custom_fh: Optional[Path] = None) -> Path:
    """Return path to channel token file, looking in credential directory first."""
    fh = custom_fh or FH
    cfg = CHANNEL_CONFIGS[channel]
    token_fn = cfg["token_filename"]

    candidates = [
        fh / "tokens" / token_fn,
        fh / token_fn,
        Path("tokens") / token_fn,
    ]
    if channel == "onthebackpage":
        candidates.extend([
            fh / "tokens" / "token_backpage.json",
            fh / "token_backpage.json",
            Path("tokens") / "token_backpage.json",
        ])

    for p in candidates:
        if p.exists():
            return p

    # Default to secure external credential directory
    return fh / "tokens" / token_fn


def get_client_secrets_file(custom_fh: Optional[Path] = None) -> Path:
    """Locate client_secrets.json in credential directory or workspace."""
    fh = custom_fh or FH
    candidates = [
        fh / "client_secrets.json",
        Path("client_secrets.json"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def get_credentials(
    channel: str,
    force_reauth: bool = False,
    custom_fh: Optional[Path] = None,
) -> Credentials:
    """Load or refresh credentials for the specified channel. Fails closed if missing."""
    token_file = get_channel_token_file(channel, custom_fh=custom_fh)
    client_secrets = get_client_secrets_file(custom_fh=custom_fh)

    creds = None
    if token_file.exists() and not force_reauth:
        try:
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        except Exception as e:
            print(f"[{channel}] Warning: Could not load token from {token_file}: {e}", file=sys.stderr)
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print(f"[{channel}] Refreshing expired access token ({token_file.name})...")
            try:
                creds.refresh(Request())
                token_file.parent.mkdir(parents=True, exist_ok=True)
                with open(token_file, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
                token_file.chmod(0o600)
                print(f"[{channel}] Refreshed credentials successfully saved.")
            except Exception as e:
                print(f"[{channel}] Refresh failed ({e}). Re-authenticating...", file=sys.stderr)
                creds = None

        if not creds:
            if not client_secrets.exists():
                raise FileNotFoundError(f"Client secrets file not found at {client_secrets}")
            print(f"[{channel}] Launching OAuth flow using {client_secrets.name}...")
            creds = run_robust_auth_flow(client_secrets, SCOPES)

            token_file.parent.mkdir(parents=True, exist_ok=True)
            with open(token_file, "w", encoding="utf-8") as f:
                f.write(creds.to_json())
            token_file.chmod(0o600)
            print(f"[{channel}] Saved OAuth token to {token_file}")

    return creds


def get_youtube_service(channel: str, force_reauth: bool = False, custom_fh: Optional[Path] = None):
    """Return authenticated YouTube API client for the specified channel."""
    creds = get_credentials(channel, force_reauth=force_reauth, custom_fh=custom_fh)
    return build("youtube", "v3", credentials=creds)


def verify_authenticated_channel(youtube, expected_channel_id: str, channel_name: str) -> Dict[str, Any]:
    """Verify that authenticated credentials match expected YouTube channel ID. Fails closed."""
    res = youtube.channels().list(mine=True, part="id,snippet").execute()
    items = res.get("items", [])
    if not items:
        raise PermissionError(f"No YouTube channel found for authenticated token ({channel_name}).")

    auth_info = items[0]
    actual_id = auth_info.get("id")
    actual_title = auth_info.get("snippet", {}).get("title", "")
    actual_handle = auth_info.get("snippet", {}).get("customUrl", "")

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


def check_duplicate_upload(
    video_path: Path, channel: str, custom_fh: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Check if this file hash was already uploaded to this channel."""
    file_hash = compute_file_hash(video_path)
    hist_file = get_history_file(channel, custom_fh=custom_fh)
    if hist_file.exists():
        try:
            with open(hist_file, "r", encoding="utf-8") as f:
                history = json.load(f)
            for entry in history:
                if entry.get("file_hash") == file_hash:
                    return entry
        except Exception:
            pass
    return None


def record_upload_history(record: Dict[str, Any], channel: str, custom_fh: Optional[Path] = None):
    """Persist upload record to channel history file."""
    hist_file = get_history_file(channel, custom_fh=custom_fh)
    hist_file.parent.mkdir(parents=True, exist_ok=True)
    history = []
    if hist_file.exists():
        try:
            with open(hist_file, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []
    history.append(record)
    with open(hist_file, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)
    hist_file.chmod(0o600)

    # Also mirror into workspace history/ if exists
    ws_hist = Path("history") / f"upload_history_{channel}.json"
    if ws_hist.parent.exists():
        try:
            ws_history = []
            if ws_hist.exists():
                with open(ws_hist, "r", encoding="utf-8") as f:
                    ws_history = json.load(f)
            ws_history.append(record)
            with open(ws_hist, "w", encoding="utf-8") as f:
                json.dump(ws_history, f, indent=2)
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


def create_or_get_playlist(youtube, series_title: str, privacy: str = "private") -> Optional[str]:
    """Create YouTube playlist, gracefully skipping if scope unavailable."""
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
        return pid
    except Exception as e:
        print(f"  [Notice] Playlist creation skipped: {e}")
        return None


def add_video_to_playlist(youtube, playlist_id: str, video_id: str) -> bool:
    """Append video to playlist in chronological order."""
    if not playlist_id or not video_id:
        return False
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
        return True
    except Exception as e:
        print(f"  [Notice] Adding video to playlist skipped: {e}")
        return False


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
    has_force_ssl = any("youtube.force-ssl" in s for s in scopes)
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
) -> Dict[str, Any]:
    """Upload video to YouTube with channel verification, retry handling, and duplicate protection."""
    canonical_channel = resolve_channel(channel)
    cfg = CHANNEL_CONFIGS[canonical_channel]
    expected_channel_id = cfg["channel_id"]

    v_path = Path(video_path).resolve()
    if not v_path.is_file():
        raise FileNotFoundError(f"Video file not found at {v_path}")

    # Validate privacy setting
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

    # Duplicate-upload protection
    if not allow_duplicate:
        dup = check_duplicate_upload(v_path, canonical_channel, custom_fh=custom_fh)
        if dup:
            raise ValueError(
                f"Duplicate upload detected: video with SHA-256 hash {dup['file_hash'][:12]} "
                f"was already uploaded as video ID {dup['video_id']} on {dup.get('uploaded_at')}. "
                f"Use --allow-duplicate to force upload."
            )

    # 1. Authenticate with channel credentials
    youtube = get_youtube_service(canonical_channel, custom_fh=custom_fh)

    # 2. Verify channel identity before upload (Fail closed!)
    channel_identity = verify_authenticated_channel(
        youtube, expected_channel_id=expected_channel_id, channel_name=cfg["name"]
    )
    actual_channel_id = channel_identity["channel_id"]

    resolved_category = category_id or cfg["default_category"]
    safe_title = str(title or v_path.stem).replace("<", "").replace(">", "")
    safe_description = str(description or "").replace("<->", "—").replace("->", "—").replace("<-", "—").replace("<", "(").replace(">", ")")[:5000]
    status_body: Dict[str, Any] = {
        "privacyStatus": effective_privacy,
        "selfDeclaredMadeForKids": False,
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

    media = MediaFileUpload(
        str(v_path),
        chunksize=4 * 1024 * 1024,
        resumable=True,
        mimetype="video/mp4",
    )

    print(f"\n[{cfg['name']}] Starting upload for: {v_path.name}")
    print(f"  Channel ID: {actual_channel_id}")
    print(f"  Title:      {body['snippet']['title']}")
    print(f"  Privacy:    {effective_privacy}")
    if publish_at:
        print(f"  PublishAt:  {publish_at}")
    print(f"  Category:   {resolved_category}")
    if tags:
        print(f"  Tags:       {', '.join(tags)}")

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    # Resumable upload with exponential backoff retry loop
    response = None
    retry_count = 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  Uploading... {pct}%", flush=True)
            retry_count = 0  # reset retry counter on progress
        except HttpError as e:
            status_code = getattr(e.resp, "status", None)
            if status_code in [500, 502, 503, 504, 429] and retry_count < max_retries:
                retry_count += 1
                sleep_sec = min(60, (2 ** retry_count) + random.uniform(0.5, 1.5))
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
                sleep_sec = min(60, (2 ** retry_count) + random.uniform(0.5, 1.5))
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
    print(f"\nUpload complete!")
    print(f"  Video ID:   {video_id}")
    print(f"  Watch URL:  {watch_url}")
    print(f"  Studio URL: {studio_url}")

    # Set custom thumbnail if provided
    if thumbnail_path and Path(thumbnail_path).exists():
        try:
            print(f"  Attaching custom thumbnail: {Path(thumbnail_path).name}...")
            thumb_media = MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print("  ✓ Custom thumbnail attached successfully.")
        except Exception as e:
            print(f"  [Notice] Custom thumbnail skipped: {e}")

    # Series Playlist Handling
    active_playlist_id = series_playlist_id
    if episode == 1 and series_title and not active_playlist_id:
        active_playlist_id = create_or_get_playlist(youtube, series_title, privacy=effective_privacy)

    if active_playlist_id:
        add_video_to_playlist(youtube, active_playlist_id, video_id)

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
        "file_path": str(v_path),
        "file_hash": file_hash,
        "file_size": v_path.stat().st_size,
        "watch_url": watch_url,
        "studio_url": studio_url,
        "playlist_id": active_playlist_id,
        "uploaded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    record_upload_history(record, canonical_channel, custom_fh=custom_fh)

    # Post-upload disk cleanup if requested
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
        "playlist_id": active_playlist_id,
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
        help="Target channel identifier: onthebackpage, promptlogic",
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
    parser.add_argument("--publish-at", type=str, default=None, help="Scheduled UTC ISO-8601 publishAt timestamp (e.g. 2026-12-01T13:45:00Z)")
    parser.add_argument("--category", type=str, default=None, help="YouTube category ID")
    parser.add_argument("--thumbnail", type=str, default=None, help="Path to custom thumbnail (.jpg)")
    parser.add_argument("--series-title", type=str, default=None, help="Web series title")
    parser.add_argument("--playlist-id", type=str, default=None, help="Existing YouTube playlist ID")
    parser.add_argument("--episode", type=int, default=None, help="Episode number (1-5)")
    parser.add_argument("--total-episodes", type=int, default=5, help="Total episodes in series (default 5)")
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

    # 1. Resolve channel identifier
    try:
        canonical_channel = resolve_channel(args.channel)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    cfg = CHANNEL_CONFIGS[canonical_channel]

    # 2. Auth-only verification mode
    if args.auth_only or not args.video:
        print(f"Verifying YouTube authentication for channel '{canonical_channel}' ({cfg['name']})...")
        try:
            youtube = get_youtube_service(canonical_channel, force_reauth=args.reauth)
            token_file = get_channel_token_file(canonical_channel)
            with open(token_file, "r", encoding="utf-8") as f:
                token_data = json.load(f)
            granted_scopes = token_data.get("scopes", [])

            identity = verify_authenticated_channel(
                youtube, expected_channel_id=cfg["channel_id"], channel_name=cfg["name"]
            )
            print("Authentication check PASSED:")
            print(f"  Channel Identifier: {canonical_channel}")
            print(f"  Channel Name:       {identity['channel_name']}")
            print(f"  Channel ID:         {identity['channel_id']}")
            print(f"  Handle:             {identity['handle']}")
            print(f"  Token File:         {token_file}")
            print(f"  Granted Scopes:     {', '.join(granted_scopes)}")
            print(f"  Channel Mismatch Check: PASSED (Matches expected ID: {cfg['channel_id']})")
            if not args.video:
                print("Tip: Provide --video and --title to upload a video.")
            sys.exit(0)
        except Exception as e:
            print(f"Error: Authentication / Channel Verification Failed: {e}", file=sys.stderr)
            sys.exit(1)

    # 3. Video upload execution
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
        )
        print(f"\nSuccessfully uploaded to {cfg['name']}: {res['watch_url']}")
        sys.exit(0)
    except Exception as e:
        print(f"Upload failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
