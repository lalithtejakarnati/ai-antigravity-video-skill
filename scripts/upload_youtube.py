#!/usr/bin/env python3
"""YouTube video uploader & playlist sequencer using OAuth2 credentials.

Supports:
- Single video uploads (Shorts and Long-Form).
- 5-Episode Series sequencing with automatic playlist creation on Episode 1.
- Episode appending to YouTube Playlist in chronological order.
- Immediate post-upload disk cleanup on status 0.
"""

import argparse
import http.server
import json
import os
import sys
import time
import webbrowser
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
CLIENT_SECRETS_FILE = FH / "client_secrets.json"
TOKEN_FILE = FH / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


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


def run_robust_auth_flow(client_secrets_file, scopes, timeout_seconds=300):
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


def get_channel_token_file(channel_id=None):
    if channel_id:
        tok = Path(f"tokens/token_{channel_id}.json")
        if tok.exists():
            return tok
        tok_fh = FH / f"token_{channel_id}.json"
        if tok_fh.exists():
            return tok_fh
    return TOKEN_FILE


def get_credentials(channel_id=None):
    if not CLIENT_SECRETS_FILE.exists():
        print(f"Error: Client secrets file not found at {CLIENT_SECRETS_FILE}", file=sys.stderr)
        sys.exit(1)

    tok_file = get_channel_token_file(channel_id)
    creds = None
    if tok_file.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(tok_file), SCOPES)
        except Exception as e:
            print(f"Warning: Could not load token from {tok_file}: {e}", file=sys.stderr)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print(f"Refreshing expired credentials ({tok_file.name})...")
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Refresh failed ({e}). Re-authenticating...", file=sys.stderr)
                creds = None

        if not creds:
            print("Launching OAuth flow...")
            creds = run_robust_auth_flow(CLIENT_SECRETS_FILE, SCOPES)

        with open(tok_file, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        print(f"Saved OAuth token to {tok_file}")

    return creds


def get_youtube_service(channel_id=None):
    creds = get_credentials(channel_id=channel_id)
    return build("youtube", "v3", credentials=creds)


def create_or_get_playlist(youtube, series_title, privacy="public"):
    """Create public YouTube playlist, gracefully skipping if scope unavailable."""
    try:
        body = {
            "snippet": {
                "title": series_title,
                "description": f"Official 5-part web series: {series_title}. Watch all episodes in chronological order.",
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
        print(f"  [Notice] Playlist creation skipped (insufficient scope or permission): {e}")
        return None


def add_video_to_playlist(youtube, playlist_id, video_id):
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


def upload_video(
    video_path,
    title,
    description,
    tags,
    privacy="public",
    category_id="22",
    cleanup=True,
    channel_id=None,
    thumbnail_path=None,
    series_title=None,
    series_playlist_id=None,
    episode=None,
    total_episodes=5,
):
    """Upload video, set thumbnail, handle series playlist, and clean up disk upon success."""
    path = Path(video_path).resolve()
    if not path.is_file():
        print(f"Error: Video file not found: {path}", file=sys.stderr)
        sys.exit(1)

    youtube = get_youtube_service(channel_id=channel_id)

    body = {
        "snippet": {
            "title": title or path.stem,
            "description": description or "",
            "tags": tags or [],
            "categoryId": str(category_id),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        str(path),
        chunksize=1024 * 1024 * 4,
        resumable=True,
        mimetype="video/mp4",
    )

    print(f"Starting upload for: {path.name}")
    print(f"  Title: {body['snippet']['title']}")
    print(f"  Privacy: {privacy}")
    print(f"  Tags: {body['snippet']['tags']}")

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = int(status.progress() * 100)
            print(f"Uploading... {pct}%", flush=True)

    video_id = response.get("id")
    print(f"Upload complete!")
    print(f"Video ID: {video_id}")
    print(f"Watch URL: https://youtu.be/{video_id}")
    print(f"Studio URL: https://studio.youtube.com/video/{video_id}/edit")

    # Set custom thumbnail if provided
    if thumbnail_path and Path(thumbnail_path).exists():
        try:
            print(f"Attaching custom thumbnail: {Path(thumbnail_path).name}...")
            thumb_media = MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print("  ✓ Custom thumbnail attached successfully.")
        except Exception as e:
            print(f"  [Notice] Custom thumbnail skipped: {e}")

    # Series Playlist Handling
    active_playlist_id = series_playlist_id
    if episode == 1 and series_title and not active_playlist_id:
        active_playlist_id = create_or_get_playlist(youtube, series_title, privacy=privacy)

    if active_playlist_id:
        add_video_to_playlist(youtube, active_playlist_id, video_id)

    # Post-upload disk cleanup
    if cleanup and path:
        try:
            faceless_dir = (Path.home() / "faceless-shorts").resolve()
            if faceless_dir in path.parents:
                curr = path
                while curr.parent != faceless_dir and curr.parent != curr:
                    curr = curr.parent
                if curr != faceless_dir and curr.exists() and curr.is_dir():
                    import shutil
                    shutil.rmtree(curr, ignore_errors=True)
                    print(f"  ✓ Post-upload cleanup: removed temporary project directory {curr.name} from local disk")
                elif path.exists():
                    path.unlink(missing_ok=True)
                    print(f"  ✓ Post-upload cleanup: removed {path.name} from local disk")
            elif path.exists():
                path.unlink(missing_ok=True)
                print(f"  ✓ Post-upload cleanup: removed {path.name} from local disk")
        except Exception as e:
            print(f"  [Notice] Post-upload cleanup warning: {e}")

    return {
        "video_id": video_id,
        "playlist_id": active_playlist_id,
        "watch_url": f"https://youtu.be/{video_id}",
    }


def parse_tags(tags_input):
    if not tags_input:
        return []
    if isinstance(tags_input, list):
        parsed = []
        for item in tags_input:
            parsed.extend([t.strip() for t in item.split(",") if t.strip()])
        return parsed
    return [t.strip() for t in tags_input.split(",") if t.strip()]


def main():
    parser = argparse.ArgumentParser(description="Upload videos and manage YouTube web series.")
    parser.add_argument("--video", type=str, help="Path to video file (.mp4)")
    parser.add_argument("--title", type=str, default="", help="Title of the video")
    parser.add_argument("--description", type=str, default="", help="Description of the video")
    parser.add_argument("--tags", type=str, nargs="*", help="Tags (comma-separated or list)")
    parser.add_argument("--privacy", choices=["public", "private", "unlisted"], default="public")
    parser.add_argument("--channel", type=str, default=None, help="Channel identifier (backpage, promptlogic)")
    parser.add_argument("--thumbnail", type=str, default=None, help="Path to custom thumbnail (.jpg)")
    parser.add_argument("--series-title", type=str, default=None, help="Web series title")
    parser.add_argument("--playlist-id", type=str, default=None, help="Existing YouTube playlist ID")
    parser.add_argument("--episode", type=int, default=None, help="Episode number (1-5)")
    parser.add_argument("--total-episodes", type=int, default=5, help="Total episodes in series (default 5)")
    parser.add_argument("--auth-only", action="store_true", help="Perform auth check without uploading")
    parser.add_argument("--cleanup", action="store_true", default=True, help="Clean up local disk after upload")
    parser.add_argument("--no-cleanup", dest="cleanup", action="store_false", help="Keep local files on disk")

    args = parser.parse_args()

    if args.auth_only or not args.video:
        svc = get_youtube_service(channel_id=args.channel)
        res = svc.channels().list(mine=True, part="snippet").execute()
        item = res.get("items", [{}])[0]
        print(f"Authenticated as: {item.get('snippet', {}).get('title', 'Unknown')}")
        sys.exit(0)

    tags = parse_tags(args.tags)
    upload_video(
        video_path=args.video,
        title=args.title,
        description=args.description,
        tags=tags,
        privacy=args.privacy,
        channel_id=args.channel,
        thumbnail_path=args.thumbnail,
        series_title=args.series_title,
        series_playlist_id=args.playlist_id,
        episode=args.episode,
        total_episodes=args.total_episodes,
        cleanup=args.cleanup,
    )


if __name__ == "__main__":
    main()
