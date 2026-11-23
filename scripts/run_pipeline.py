#!/usr/bin/env python3
"""Self-Optimizing Multi-Channel YouTube Video Production & Publishing Engine.

Manages and automates independent YouTube Brand Channels from one codebase:
  1. The Back Page (@onthebackpage)
     - Categories: 3 (History/Mysteries), 4 (Psychology/Science), 2 (Business Case Studies), 8 (Did You Know Shorts)
     - Voice: en-US-AndrewNeural, Visuals: Dark charcoal-slate & warm amber editorial vector art (zero text)
  2. Practical Tech & Career Lab (@promptlogiclab)
     - Categories: 1 (AI/Automation/Excel), 2 (Personal Finance/Resume), 4 (Exam Prep/Language Learning)
     - Voice: en-US-GuyNeural, Visuals: Dark-mode UI diagrams, workflow cards (zero text)

Usage:
  # Check or run OAuth authentication:
  python scripts/run_pipeline.py --channel backpage --auth-only
  python scripts/run_pipeline.py --channel promptlogic --auth-only

  # Run automated unlisted test builds:
  python scripts/run_pipeline.py --channel backpage --privacy unlisted
  python scripts/run_pipeline.py --channel promptlogic --privacy unlisted

  # Explicit format (short or long):
  python scripts/run_pipeline.py --channel backpage --format short --privacy unlisted
  python scripts/run_pipeline.py --channel promptlogic --format long --privacy unlisted

  # Sequential dual-channel run:
  python scripts/run_pipeline.py --channel both --privacy unlisted
"""

import argparse
import datetime
import http.server
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

# Paths
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
CHANNELS_DIR = ROOT / "channels"
TOKENS_DIR = ROOT / "tokens"
TOPICS_DIR = ROOT / "topics"
HISTORY_DIR = ROOT / "history"
LAUNCHD_DIR = ROOT / "launchd"
FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))
VENV_PYTHON = FH / "venv" / "bin" / "python"
PYTHON_BIN = str(VENV_PYTHON if VENV_PYTHON.exists() else sys.executable)

CLIENT_SECRETS_FILE = ROOT / "client_secrets.json"
if not CLIENT_SECRETS_FILE.exists():
    CLIENT_SECRETS_FILE = FH / "client_secrets.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def load_env_file():
    """Load key-value pairs from .env into os.environ if present."""
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip("\"' ")


load_env_file()


class OAuthRedirectHandler(http.server.BaseHTTPRequestHandler):
    """Local HTTP redirect listener for OAuth2 consent callback."""

    def do_GET(self):
        if "code=" in self.path or "error=" in self.path:
            self.server.authorization_response = f"http://localhost:{self.server.server_port}{self.path}"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            html = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Channel Connected</title>"
                "<style>body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;"
                "text-align: center; padding: 60px 20px; background: #0D1117; color: #E6EDF3; }"
                ".box { max-width: 480px; margin: 0 auto; padding: 32px; border: 1px solid #30363D; border-radius: 12px; background: #161B22; box-shadow: 0 8px 24px rgba(0,0,0,0.4); }"
                "h2 { color: #58A6FF; margin-bottom: 12px; } p { font-size: 15px; color: #8B949E; line-height: 1.5; }</style></head>"
                "<body><div class='box'><h2>Authentication Successful!</h2>"
                "<p>YouTube Brand Channel access has been granted.<br>You can close this tab and return to your terminal.</p>"
                "</div></body></html>"
            )
            self.wfile.write(html.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def run_oauth_flow(client_secrets_file, scopes, timeout_seconds=86400, preferred_port=8080):
    """Run interactive local server OAuth flow with Brand Account selection."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets_file), scopes)
    server = None
    for p in [preferred_port, 8090, 0]:
        try:
            server = http.server.HTTPServer(("127.0.0.1", p), OAuthRedirectHandler)
            break
        except OSError:
            continue
    if server is None:
        server = http.server.HTTPServer(("127.0.0.1", 0), OAuthRedirectHandler)

    server.authorization_response = None
    server.timeout = 2.0
    port = server.server_port

    flow.redirect_uri = f"http://localhost:{port}/"
    auth_url, _ = flow.authorization_url(prompt="select_account consent", access_type="offline")

    print("\n" + "=" * 76)
    print("AUTHORIZATION REQUIRED")
    print("Please open the following URL in Safari and select the corresponding Brand Channel:")
    print(auth_url)
    print("=" * 76 + "\n", flush=True)

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    start_time = time.time()
    while server.authorization_response is None:
        if timeout_seconds and (time.time() - start_time > timeout_seconds):
            server.server_close()
            raise TimeoutError(f"Timed out waiting for authentication after {timeout_seconds}s")
        server.handle_request()

    server.server_close()
    auth_resp = server.authorization_response.replace("http://", "https://")
    flow.fetch_token(authorization_response=auth_resp)
    return flow.credentials


def load_channel_config(channel_id):
    """Load configuration for the specified channel."""
    config_path = CHANNELS_DIR / f"{channel_id}.json"
    if not config_path.exists():
        print(f"Error: Channel config not found at {config_path}", file=sys.stderr)
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_channel_credentials(channel_config, force=False):
    """Load or refresh credentials for the specific channel, or trigger OAuth."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token_rel = channel_config.get("token_path", f"tokens/token_{channel_config['id']}.json")
    token_file = ROOT / token_rel
    token_file.parent.mkdir(parents=True, exist_ok=True)

    if not CLIENT_SECRETS_FILE.exists():
        print(f"Error: client_secrets.json not found at {CLIENT_SECRETS_FILE}", file=sys.stderr)
        sys.exit(1)

    creds = None
    if force:
        if token_file.exists():
            token_file.unlink()
        print(f"[{channel_config['name']}] Force re-auth requested. Removed {token_file.relative_to(ROOT)}")
    elif token_file.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        except Exception as e:
            print(f"Warning: Could not load existing token from {token_file}: {e}", file=sys.stderr)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print(f"[{channel_config['name']}] Refreshing expired OAuth token...")
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Refresh failed ({e}). Re-authenticating...", file=sys.stderr)
                creds = None

        if not creds:
            print(f"[{channel_config['name']}] Launching OAuth flow using {CLIENT_SECRETS_FILE.name}...")
            creds = run_oauth_flow(CLIENT_SECRETS_FILE, SCOPES)

        with open(token_file, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        print(f"Saved OAuth token to {token_file.relative_to(ROOT)}")

    return creds


def get_youtube_service(channel_config, force=False):
    """Construct an authenticated YouTube client for the channel."""
    from googleapiclient.discovery import build

    creds = get_channel_credentials(channel_config, force=force)
    return build("youtube", "v3", credentials=creds)


def verify_channel_auth(channel_config, force_auth=False):
    """Verify that credentials connect to the correct Brand Channel."""
    from googleapiclient.errors import HttpError

    print(f"[{channel_config['name']}] Verifying YouTube authentication...")
    yt = get_youtube_service(channel_config, force=force_auth)
    try:
        res = yt.channels().list(mine=True, part="snippet,statistics").execute()
        items = res.get("items", [])
        if not items:
            print(f"Warning: Authenticated, but no channel found for this token.", file=sys.stderr)
            return None
        info = items[0]
        title = info["snippet"]["title"]
        cid = info["id"]
        custom_url = info["snippet"].get("customUrl", "")
        print(f"  ✓ Connected: {title} (ID: {cid}, Handle: {custom_url})")

        # Validation check: verify channel matches expected handle/name
        expected_handle = channel_config.get("handle", "").lower()
        if expected_handle and custom_url and expected_handle != custom_url.lower():
            print(f"  [Notice] Connected channel '{title}' ({custom_url}) differs from target config ({expected_handle})")

        return {"title": title, "id": cid, "custom_url": custom_url}
    except HttpError as e:
        print(f"YouTube API Error during auth check: {e}", file=sys.stderr)
        return None


def normalize_history_record(rec):
    """Ensure record contains style, format, views, likes, and comments."""
    if not isinstance(rec, dict):
        return rec
    if "format" not in rec or not rec["format"]:
        aspect = rec.get("aspect", "")
        rec["format"] = "long" if aspect == "16:9" else "short"
    else:
        rec["format"] = rec["format"].lower()
    if "style" not in rec or not rec["style"]:
        rec["style"] = "inside-out"
    if "views" not in rec:
        rec["views"] = 0
    else:
        try:
            rec["views"] = int(rec["views"])
        except (ValueError, TypeError):
            rec["views"] = 0
    if "likes" not in rec:
        rec["likes"] = 0
    else:
        try:
            rec["likes"] = int(rec["likes"])
        except (ValueError, TypeError):
            rec["likes"] = 0
    if "comments" not in rec:
        rec["comments"] = 0
    else:
        try:
            rec["comments"] = int(rec["comments"])
        except (ValueError, TypeError):
            rec["comments"] = 0
    return rec


def load_history(channel_config):
    """Load published history list with normalized metrics."""
    history_rel = channel_config.get("history_path", f"history/{channel_config['id']}_published.json")
    history_file = ROOT / history_rel
    if not history_file.exists():
        return []
    try:
        with open(history_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return [normalize_history_record(r) for r in data if isinstance(r, dict)]
    except Exception as e:
        print(f"Warning: Failed to read history from {history_file}: {e}", file=sys.stderr)
        return []


def save_history(channel_config, history_records):
    """Save updated history records."""
    history_rel = channel_config.get("history_path", f"history/{channel_config['id']}_published.json")
    history_file = ROOT / history_rel
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with open(history_file, "w", encoding="utf-8") as f:
        json.dump(history_records, f, indent=2)
    print(f"Updated history: {history_file.relative_to(ROOT)}")


def sync_analytics(channel_config):
    """Query YouTube Data API to update viewCount, likeCount, commentCount for all past videos."""
    history = load_history(channel_config)
    if not history:
        return []

    video_ids = [h.get("video_id") for h in history if h.get("video_id")]
    if not video_ids:
        return []

    print(f"[{channel_config['name']}] Syncing analytics for {len(video_ids)} published videos...")
    try:
        yt = get_youtube_service(channel_config)
        # Batch in chunks of 50 (YouTube API limit)
        stats_map = {}
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i + 50]
            res = yt.videos().list(part="status,statistics", id=",".join(batch)).execute()
            for it in res.get("items", []):
                vid = it["id"]
                s = it.get("statistics", {})
                st = it.get("status", {})
                stats_map[vid] = {
                    "views": int(s.get("viewCount", 0)),
                    "likes": int(s.get("likeCount", 0)),
                    "comments": int(s.get("commentCount", 0)),
                    "privacy": st.get("privacyStatus", "public"),
                }

        updated = False
        for h in history:
            vid = h.get("video_id")
            if vid in stats_map:
                h["views"] = stats_map[vid]["views"]
                h["likes"] = stats_map[vid]["likes"]
                h["comments"] = stats_map[vid]["comments"]
                h["privacy"] = stats_map[vid]["privacy"]
                updated = True

        if updated:
            save_history(channel_config, history)

        # Identify top 3 performing videos
        sorted_history = sorted(history, key=lambda x: x.get("views", 0), reverse=True)
        top_3 = sorted_history[:3]
        print(f"[{channel_config['name']}] Top Performing Content:")
        for rank, item in enumerate(top_3, 1):
            print(f"  #{rank}: {item.get('title')} ({item.get('views', 0):,} views, {item.get('likes', 0):,} likes)")

        return top_3
    except Exception as e:
        print(f"Warning: Failed to sync analytics: {e}")
        return []


ROTATING_STYLES = ["deep-dive", "inside-out", "night-file", "paper-atlas", "stick-story", "tall-tale"]


def get_style_state_file(channel_id):
    """Path to style_state_<channel>.json stored inside history/ for versioning and CI.
    Migrates any existing style_state from ~/.faceless-shorts/ if not present.
    """
    state_file = HISTORY_DIR / f"style_state_{channel_id}.json"
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    if not state_file.exists():
        legacy_file = Path.home() / ".faceless-shorts" / f"style_state_{channel_id}.json"
        if legacy_file.exists():
            try:
                state_file.write_text(legacy_file.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                pass
    return state_file


def load_style_state(channel_id):
    """Load style rotation state: {'shorts_index': 0, 'long_index': 0}."""
    state_file = get_style_state_file(channel_id)
    if state_file.exists():
        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
            return {
                "shorts_index": int(data.get("shorts_index", 0)),
                "long_index": int(data.get("long_index", 0)),
            }
        except Exception:
            pass
    state = {"shorts_index": 0, "long_index": 0}
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def calculate_style_stats(history, format_type):
    """Calculate engagement statistics and composite scores for all 6 styles for a format.

    Scoring Formula:
      score = avg_views * (1 + (avg_likes / max(avg_views, 1)) * 10)
    """
    fmt = format_type.lower()
    stats = {}
    for style in ROTATING_STYLES:
        vids = [
            h for h in history
            if h.get("format", "").lower() == fmt and h.get("style") == style
        ]
        count = len(vids)
        total_views = sum(h.get("views", 0) for h in vids)
        total_likes = sum(h.get("likes", 0) for h in vids)
        avg_views = (total_views / count) if count > 0 else 0.0
        avg_likes = (total_likes / count) if count > 0 else 0.0
        like_rate = (avg_likes / max(avg_views, 1.0)) if count > 0 else 0.0
        score = avg_views * (1.0 + like_rate * 10.0) if count > 0 else 0.0
        stats[style] = {
            "style": style,
            "count": count,
            "total_views": total_views,
            "total_likes": total_likes,
            "avg_views": avg_views,
            "avg_likes": avg_likes,
            "like_rate": like_rate,
            "score": score,
            "untested": count == 0,
        }
    return stats


def get_channel_style(channel_id, requested_style="auto", is_long=False, channel_config=None, random_seed=None):
    """Explore-then-Exploit engine for automatic style selection per channel & format.

    1. If requested_style != 'auto', use the requested style directly.
    2. Exploration Phase: If any of the 6 styles has 0 published videos for channel + format,
       pick the next untested style in order from style_state_<channel>.json so all 6 get tested fairly.
    3. Exploitation Phase: Once all 6 styles have been tested:
       score = avg_views * (1 + (avg_likes / max(avg_views, 1)) * 10)
       - With 85% probability: select #1 highest-scoring style
       - With 15% probability: randomly pick among the other 5 styles to test shifting preferences.
    """
    if channel_config is None:
        channel_config = load_channel_config(channel_id)
    fmt = "long" if is_long else "short"

    history = load_history(channel_config)
    stats = calculate_style_stats(history, fmt)

    if requested_style != "auto" and requested_style in ROTATING_STYLES:
        print(f"[{channel_config['name']}] Manual Style Selected: '{requested_style}' (Format: {fmt.upper()})")
        return requested_style

    untested = [s for s in ROTATING_STYLES if stats[s]["untested"]]
    state = load_style_state(channel_id)
    idx_key = "long_index" if is_long else "shorts_index"
    current_idx = state.get(idx_key, 0)

    # Rank styles for display: tested styles by score desc, then untested styles in order
    ranked_for_display = sorted(
        ROTATING_STYLES,
        key=lambda s: (stats[s]["count"] > 0, stats[s]["score"]),
        reverse=True,
    )

    # Print all 6 style scores
    print(f"\n[STYLE-AUTO] Style Scores ({channel_config['name']} · {fmt.upper()}):")
    for r_idx, s in enumerate(ranked_for_display, 1):
        info = stats[s]
        if info["untested"]:
            status_tag = "[UNTESTED]"
        else:
            status_tag = f"({info['count']} vids)"
        print(
            f"  #{r_idx} {s:<12} | Score: {info['score']:8.1f} | "
            f"Avg Views: {info['avg_views']:7.1f} | Avg Likes: {info['avg_likes']:5.1f} "
            f"({info['like_rate']*100:4.1f}% like rate) {status_tag}"
        )

    if untested:
        # Exploration Phase: Pick the next untested style in order (starting from current_idx)
        selected_style = None
        for i in range(len(ROTATING_STYLES)):
            candidate_idx = (current_idx + i) % len(ROTATING_STYLES)
            candidate = ROTATING_STYLES[candidate_idx]
            if candidate in untested:
                selected_style = candidate
                break
        if not selected_style:
            selected_style = untested[0]

        cand_idx = ROTATING_STYLES.index(selected_style)
        print(
            f"[STYLE-AUTO] Exploration Phase: Untested styles remaining ({len(untested)}/6). "
            f"Selected next untested '{selected_style}' (order index {cand_idx})\n"
        )
        return selected_style
    else:
        # Exploitation Phase (Once All 6 Styles Have Been Tested)
        ranked = sorted(ROTATING_STYLES, key=lambda s: stats[s]["score"], reverse=True)
        winner = ranked[0]
        other_5 = ranked[1:]

        rng = random.Random(random_seed) if random_seed is not None else random
        roll = rng.random()

        if roll < 0.85:
            selected_style = winner
            w_info = stats[winner]
            print(
                f"[STYLE-AUTO] Exploiting #1 winner '{winner}' "
                f"(avg {w_info['avg_views']:,.0f} views, {w_info['like_rate']*100:.1f}% like rate)\n"
            )
        else:
            selected_style = rng.choice(other_5)
            s_info = stats[selected_style]
            w_info = stats[winner]
            print(
                f"[STYLE-AUTO] 15% Exploration roll ({roll:.2f} >= 0.85): selected '{selected_style}' "
                f"(avg {s_info['avg_views']:,.0f} views, {s_info['like_rate']*100:.1f}% like rate) "
                f"among other 5 styles to test shifting preferences (winner was '{winner}')\n"
            )
        return selected_style


def advance_channel_style(channel_id, is_long=False, selected_style=None):
    """Advance style rotation index modulo 6 after successful upload."""
    state_file = get_style_state_file(channel_id)
    state = load_style_state(channel_id)
    idx_key = "long_index" if is_long else "shorts_index"
    old_idx = state.get(idx_key, 0)
    if selected_style and selected_style in ROTATING_STYLES:
        new_idx = (ROTATING_STYLES.index(selected_style) + 1) % len(ROTATING_STYLES)
    else:
        new_idx = (old_idx + 1) % len(ROTATING_STYLES)
    state[idx_key] = new_idx
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"[{channel_id}] Style rotation advanced: {idx_key} {old_idx} -> {new_idx} (next in order: {ROTATING_STYLES[new_idx]})")
    return new_idx


def resolve_channel_style(channel_id, requested_style="auto", is_long=False, channel_config=None):
    """Resolve next style from per-channel state and advance rotation index."""
    selected_style = get_channel_style(channel_id, requested_style=requested_style, is_long=is_long, channel_config=channel_config)
    advance_channel_style(channel_id, is_long=is_long, selected_style=selected_style)
    return selected_style


def print_style_leaderboard(channel_id=None, sync_stats=True):
    """Display ranked style performance leaderboard for channels across Short and Long formats."""
    channels = ["backpage", "promptlogic"] if (channel_id in [None, "both"]) else [channel_id]

    print("\n" + "=" * 94)
    print("                      YOUTUBE BRAND CHANNELS - STYLE PERFORMANCE LEADERBOARD")
    print("                 Data-Driven Explore-then-Exploit Engine (85% Exploit / 15% Explore)")
    print("=" * 94)

    for cid in channels:
        try:
            config = load_channel_config(cid)
        except Exception as e:
            print(f"Error loading channel {cid}: {e}", file=sys.stderr)
            continue

        if sync_stats:
            try:
                sync_analytics(config)
            except Exception as e:
                print(f"[{config['name']}] Analytics sync notice: using cached history ({e})")

        history = load_history(config)

        print(f"\nCHANNEL: {config['name']} ({config['handle']})")
        print(f"Category: {config.get('category_id', 'N/A')} · Voice: {config.get('voice', 'N/A')}")
        print("-" * 94)

        for is_long in [False, True]:
            fmt = "long" if is_long else "short"
            fmt_label = "Long-Form (16:9)" if is_long else "Shorts (9:16)"
            stats = calculate_style_stats(history, fmt)

            untested = [s for s in ROTATING_STYLES if stats[s]["untested"]]
            tested = [s for s in ROTATING_STYLES if not stats[s]["untested"]]

            # Rank: highest score first, then untested
            ranked = sorted(
                ROTATING_STYLES,
                key=lambda s: (stats[s]["count"] > 0, stats[s]["score"]),
                reverse=True,
            )

            if untested:
                phase_desc = f"EXPLORATION PHASE ({len(tested)}/6 tested · {len(untested)} untested: {', '.join(untested)})"
            else:
                winner = ranked[0]
                w_info = stats[winner]
                phase_desc = f"EXPLOITATION PHASE (All 6 tested · Winner: '{winner}' with score {w_info['score']:.1f})"

            print(f"\n  ▶ Format: {fmt_label.upper()}")
            print(f"    Current Status: {phase_desc}")
            print(f"    Scoring Formula: score = avg_views * (1 + (avg_likes / max(avg_views, 1)) * 10)")
            print("  " + "-" * 90)
            print(f"    {'Rank':<5} {'Style':<13} {'Score':>10} {'Avg Views':>12} {'Avg Likes':>11} {'Like Rate':>11} {'Videos':>8} {'Status':<12}")
            print("  " + "-" * 90)

            for rank_num, s in enumerate(ranked, 1):
                inf = stats[s]
                if inf["untested"]:
                    status = "[UNTESTED]"
                    views_str = "-"
                    likes_str = "-"
                    rate_str = "-"
                    score_str = "0.0"
                else:
                    if not untested and rank_num == 1:
                        status = "★ #1 WINNER"
                    else:
                        status = "Tested"
                    views_str = f"{inf['avg_views']:,.1f}"
                    likes_str = f"{inf['avg_likes']:,.1f}"
                    rate_str = f"{inf['like_rate']*100:.1f}%"
                    score_str = f"{inf['score']:,.1f}"

                print(
                    f"    #{rank_num:<4} {s:<13} {score_str:>10} {views_str:>12} {likes_str:>11} {rate_str:>11} {inf['count']:>8} {status:<12}"
                )
            print("  " + "-" * 90)
    print("\n" + "=" * 94 + "\n")


def load_posted_topics(channel_id):
    """Load previously posted topics for a channel to prevent duplicate coverage."""
    pfile = Path.home() / ".faceless-shorts" / f"posted_topics_{channel_id}.txt"
    topics = []
    if pfile.exists():
        topics.extend([l.strip().split("|")[0].strip() for l in pfile.read_text(encoding="utf-8").splitlines() if l.strip()])
    shared = Path.home() / ".faceless-shorts" / "posted_topics.txt"
    if shared.exists():
        topics.extend([l.strip().split("|")[0].strip() for l in shared.read_text(encoding="utf-8").splitlines() if l.strip()])
    return list(dict.fromkeys(topics))


def record_posted_topic(channel_id, topic, style=""):
    """Record successfully published topic and style to posted_topics_<channel>.txt."""
    pfile = Path.home() / ".faceless-shorts" / f"posted_topics_{channel_id}.txt"
    pfile.parent.mkdir(parents=True, exist_ok=True)
    with open(pfile, "a", encoding="utf-8") as f:
        entry = f"{topic.strip()} | {style}\n" if style else f"{topic.strip()}\n"
        f.write(entry)
    print(f"[{channel_id}] Logged topic to {pfile.name}")


def pop_topic_from_queue(channel_config, requested_format="auto"):
    """Pop top unused topic from topics/<channel>_queue.txt, parsing format prefix."""
    queue_rel = channel_config.get("queue_path", f"topics/{channel_config['id']}_queue.txt")
    queue_file = ROOT / queue_rel
    if not queue_file.exists():
        return None

    lines = queue_file.read_text(encoding="utf-8").splitlines()
    non_empty = [l.strip() for l in lines if l.strip()]
    if not non_empty:
        return None

    # Load previously posted / published topics to skip any already covered
    cid = channel_config.get("id", "")
    history = load_history(channel_config)
    posted_topics = [t.lower() for t in load_posted_topics(cid)]
    for h in history:
        if h.get("topic"):
            posted_topics.append(h["topic"].lower())
        if h.get("title"):
            posted_topics.append(h["title"].lower())

    unposted = []
    purged_any = False
    for line in non_empty:
        clean = line
        if line.startswith("[LONG]"):
            clean = line[len("[LONG]"):].strip()
        elif line.startswith("[SHORT]"):
            clean = line[len("[SHORT]"):].strip()
        cat_match = re.match(r"^(Category\s+\d+):?\s*(.*)", clean, re.IGNORECASE)
        title_text = cat_match.group(2).strip() if cat_match else clean
        if any(p in clean.lower() or p in title_text.lower() or title_text.lower() in p for p in posted_topics if len(p) > 5):
            purged_any = True
            continue
        unposted.append(line)

    if purged_any:
        non_empty = unposted
        queue_file.write_text("\n".join(non_empty) + ("\n" if non_empty else ""), encoding="utf-8")

    if not non_empty:
        return None

    # Find matching line based on requested_format
    target_idx = None
    if requested_format == "long":
        for idx, line in enumerate(non_empty):
            if line.startswith("[LONG]"):
                target_idx = idx
                break
    elif requested_format == "short":
        for idx, line in enumerate(non_empty):
            if line.startswith("[SHORT]"):
                target_idx = idx
                break

    if target_idx is None:
        if requested_format in ["long", "short"]:
            # No matching format prefix in queue
            return None
        target_idx = 0

    top_line = non_empty[target_idx]
    remaining = non_empty[:target_idx] + non_empty[target_idx + 1:]
    queue_file.write_text("\n".join(remaining) + ("\n" if remaining else ""), encoding="utf-8")

    # Detect [LONG] or [SHORT] prefix
    fmt = "short"
    clean_topic = top_line
    if top_line.startswith("[LONG]"):
        fmt = "long"
        clean_topic = top_line[len("[LONG]"):].strip()
    elif top_line.startswith("[SHORT]"):
        fmt = "short"
        clean_topic = top_line[len("[SHORT]"):].strip()

    # CLI format override takes precedence if explicitly specified
    if requested_format in ["long", "short"]:
        fmt = requested_format

    # Extract category tag if present (e.g. Category 3: ...)
    cat_match = re.match(r"^(Category\s+\d+):?\s*(.*)", clean_topic, re.IGNORECASE)
    cat_tag = cat_match.group(1).title() if cat_match else "General"
    title_text = cat_match.group(2) if cat_match else clean_topic

    return {
        "raw": top_line,
        "topic": title_text,
        "category_tag": cat_tag,
        "format": fmt,
        "aspect": "16:9" if fmt == "long" else "9:16",
    }


def invent_topic_with_gemini(channel_config, requested_format="auto", top_performers=None):
    """Invent a fresh topic strictly within allowed categories when queue is empty."""
    cid = channel_config["id"]
    history = load_history(channel_config)
    published_topics = [h.get("topic", "") for h in history] + load_posted_topics(cid)

    fmt = "short" if requested_format == "short" else ("long" if requested_format == "long" else "short")
    categories_desc = "\n".join([f"- {k}: {v}" for k, v in channel_config.get("allowed_categories", {}).items()])

    # Seed variations if API is unavailable or offline
    seeds = {
        "backpage": [
            ("Category 3", "The Lost City of Heracleion: Submerged Egyptian Metropolis Rediscovered"),
            ("Category 4", "The Baader-Meinhof Phenomenon: Why New Words Suddenly Appear Everywhere"),
            ("Category 2", "The Rise and Fall of Pan Am: How Luxury Aviation Vanished Overnight"),
            ("Category 8", "Did You Know Honey Found in 3,000-Year-Old Egyptian Tombs is Still Edible?"),
        ],
        "promptlogic": [
            ("Category 1", "3 Obsidian Workflow Hacks That Turn Notes into an Automated Second Brain"),
            ("Category 2", "How High-Yield Savings Accounts Actually Compound: The Daily Accrual Secret"),
            ("Category 4", "The Feynman Technique Accelerated: How to Master Hard Exam Concepts in 1 Hour"),
            ("Category 1", "The Secret ChatGPT Canvas Feature That Cuts Coding Time by Half"),
        ],
    }

    pool = seeds.get(cid, [("Category 1", f"Practical Systems Architecture for {channel_config['name']}")])
    for cat_tag, topic_cand in pool:
        if topic_cand.lower() not in [p.lower() for p in published_topics]:
            return {
                "raw": f"[{fmt.upper()}] {cat_tag}: {topic_cand}",
                "topic": topic_cand,
                "category_tag": cat_tag,
                "format": fmt,
                "aspect": "16:9" if fmt == "long" else "9:16",
            }

    # Dynamic fallback
    epoch = int(time.time()) % 1000
    return {
        "raw": f"[{fmt.upper()}] Category 1: Systems Optimization Deep Dive #{epoch}",
        "topic": f"Systems Optimization Deep Dive #{epoch}",
        "category_tag": "Category 1",
        "format": fmt,
        "aspect": "16:9" if fmt == "long" else "9:16",
    }


def select_topic_entry(channel_config, requested_topic=None, requested_format="auto", top_performers=None):
    """Select next topic from queue first, then fallback to dynamic generator."""
    if requested_topic:
        fmt = "long" if requested_format == "long" else ("short" if requested_format == "short" else "short")
        return {
            "raw": requested_topic,
            "topic": requested_topic,
            "category_tag": "Custom",
            "format": fmt,
            "aspect": "16:9" if fmt == "long" else "9:16",
        }

    # 1. Check topics/<channel>_queue.txt first
    entry = pop_topic_from_queue(channel_config, requested_format=requested_format)
    if entry:
        print(f"[{channel_config['name']}] Popped from queue: {entry['raw']}")
        return entry

    # 2. Queue empty: Invent topic strictly within allowed categories
    print(f"[{channel_config['name']}] Queue empty: Generating new topic within strict allowed categories...")
    entry = invent_topic_with_gemini(channel_config, requested_format=requested_format, top_performers=top_performers)
    print(f"[{channel_config['name']}] Generated: {entry['raw']}")
    return entry


def generate_channel_script(channel_config, topic_entry):
    """Generate script lines conforming strictly to channel voice, format, and zero-text rules."""
    topic = topic_entry["topic"]
    voice = channel_config["voice"]
    cid = channel_config["id"]
    fmt = topic_entry.get("format", "short")
    is_long = fmt == "long"

    if is_long:
        # Enforce long-form script (3 to 6 minutes)
        try:
            from scripts.longform import build_long_form_script
        except ImportError:
            from longform import build_long_form_script
        res = build_long_form_script(channel_config, topic_entry)
        lines = res["lines"]
        desc_blurb = res["desc_blurb"]
    elif cid == "backpage":
        # The Back Page: Dark editorial noir, analytical, curious (Shorts)
        if "salt" in topic.lower() or "roman" in topic.lower():
            lines = [
                {"text": "Did you know that ancient Roman soldiers were actually paid in salt instead of gold?", "caps": "PAID IN *SALT | NOT *GOLD"},
                {"text": "In the ancient Mediterranean, pure crystalline salt was so valuable it was traded like currency.", "caps": "PURE *CRYSTALLINE SALT | VALUABLE AS *CURRENCY"},
                {"text": "Without refrigeration, Roman legions relied on salt to preserve hundreds of pounds of daily rations.", "caps": "PRESERVED *RATIONS | ACROSS *CAMPAIGNS"},
                {"text": "Every single legionary received a special monthly salt allowance called a salarium argentum.", "caps": "MONTHLY *ALLOWANCE | SALARIUM *ARGENTUM"},
                {"text": "Which is the exact Latin linguistic root for our modern English word, salary.", "caps": "ORIGIN OF *SALARY | ANCIENT *ROOT"},
                {"text": "Chemically, salt preserves food by drawing out moisture and destroying harmful bacteria through osmotic pressure.", "caps": "OSMOTIC *PRESSURE | DESTROYING *BACTERIA"},
                {"text": "If a marching legion ran out of salt, their food rotted in three days, collapsing an entire military front.", "caps": "COLLAPSING *CAMPAIGNS | WITHIN *DAYS"},
                {"text": "So when an officer caught a careless soldier slacking off on duty, he declared him not worth his salt.", "caps": "NOT WORTH *HIS SALT | FAMOUS *PROVERB"},
                {"text": "Which means two thousand years later, your modern paycheck still carries the chemical legacy of ancient Rome.", "caps": "YOUR *PAYCHECK | ANCIENT *LEGACY"},
            ]
        else:
            lines = [
                {"text": f"Did you know the incredible hidden truth behind {topic}?", "caps": "THE *HIDDEN *TRUTH"},
                {"text": "For generations, historians and researchers assumed the outcome was dictated by simple coincidence.", "caps": "ASSUMED *SIMPLE *COINCIDENCE"},
                {"text": "Yet when modern investigators uncovered newly declassified archival records,", "caps": "NEWLY *UNCOVERED *RECORDS"},
                {"text": "they discovered a sequence of overlooked variables that changed everything.", "caps": "OVERLOOKED *VARIABLES"},
                {"text": "Small systemic pressures quietly aligned behind closed doors across several decades,", "caps": "PRESSURES *QUIETLY *ALIGNED"},
                {"text": "which eventually triggered an unstoppable structural turning point.", "caps": "STRUCTURAL *TURNING *POINT"},
                {"text": "What seemed like an isolated anomaly was actually a calculated compounding chain reaction.", "caps": "COMPOUNDING *CHAIN *REACTION"},
                {"text": "And the ultimate conclusion reveals something profound about how our modern institutions operate.", "caps": "HOW *INSTITUTIONS *OPERATE"},
                {"text": "Which proves that history's biggest secrets are often hiding in plain sight.", "caps": "HIDING IN *PLAIN *SIGHT."},
            ]
        desc_blurb = f"An analytical exploration into {topic}.\n\nThe Back Page investigates hidden history, cognitive psychology, and structural turning points."
    else:
        # Practical Tech & Career Lab: Clean dark-mode tech, workflow automation, career leverage (Shorts)
        if "obsidian" in topic.lower() or "second brain" in topic.lower() or "note" in topic.lower():
            lines = [
                {"text": "Three Obsidian workflow hacks that will completely transform your second brain in 2026.", "caps": "THREE *OBSIDIAN HACKS | TRANSFORM YOUR *SECOND BRAIN"},
                {"text": "Most users still organize daily notes manually, clicking through folders and losing hours each week.", "caps": "MANUAL *FOLDERS | LOSING *HOURS"},
                {"text": "Instead, by building an automated knowledge system, incoming notes organize themselves.", "caps": "AUTOMATED *SYSTEM | NOTES *ORGANIZE THEMSELVES"},
                {"text": "Hack number one: use metadata triggers to automatically file daily thoughts into project hubs.", "caps": "HACK *ONE | METADATA *TRIGGERS"},
                {"text": "Hack number two: embed dynamic dataview queries that instantly track every open action item.", "caps": "HACK *TWO | DYNAMIC *DATAVIEW QUERIES"},
                {"text": "And hack number three: leverage bidirectional canvas links to connect related ideas visually.", "caps": "HACK *THREE | BIDIRECTIONAL *CANVAS LINKS"},
                {"text": "Workflows that previously took forty-five minutes now execute automatically in milliseconds.", "caps": "FORTY-FIVE *MINUTES | DOWN TO *MILLISECONDS"},
                {"text": "Giving you complete mental clarity and freeing up hours of deep focus every day.", "caps": "MENTAL *CLARITY | DEEP *FOCUS"},
                {"text": "Build automated systems that do the heavy lifting, so you can focus on high-leverage work.", "caps": "AUTOMATED *SYSTEMS | HIGH-LEVERAGE *WORK"},
            ]
        elif "vlookup" in topic.lower() or "xlookup" in topic.lower() or "excel" in topic.lower():
            lines = [
                {"text": "Here is why top engineers stopped using VLOOKUP and upgraded to XLOOKUP in 2026.", "caps": "STOPPED *VLOOKUP | UPGRADE TO *XLOOKUP"},
                {"text": "For over twenty years, VLOOKUP forced you to count static column numbers by hand,", "caps": "STATIC *COLUMNS | BY *HAND"},
                {"text": "which instantly broke your spreadsheets whenever anyone inserted or deleted a column.", "caps": "BROKE *SPREADSHEETS | INSERTING *COLUMNS"},
                {"text": "Instead, XLOOKUP uses dynamic two-way vector arrays that search both left and right.", "caps": "DYNAMIC *VECTORS | SEARCH *ANY DIRECTION"},
                {"text": "It automatically handles missing records with a clean built-in fallback value,", "caps": "BUILT-IN *FALLBACK | ZERO *HASSLE"},
                {"text": "completely eliminating ugly error messages without nesting messy formulas.", "caps": "ELIMINATING *ERRORS | CLEAN *CODE"},
                {"text": "Plus, its modern calculation engine runs up to forty percent faster on big datasets.", "caps": "FORTY *PERCENT FASTER | LARGE *DATASETS"},
                {"text": "Cutting hours of frustrating spreadsheet debugging down to a single clean formula.", "caps": "SINGLE *FORMULA | HOURS *SAVED"},
                {"text": "Upgrade your spreadsheet architecture once, and watch your daily productivity compound.", "caps": "UPGRADE *ARCHITECTURE | PRODUCTIVITY *COMPOUNDS"},
            ]
        elif "50/30/20" in topic.lower() or "budget" in topic.lower() or "savings" in topic.lower() or "finance" in topic.lower():
            lines = [
                {"text": "What actually happens to your wealth when you automate the classic 50 30 20 financial rule?", "caps": "THE *50 30 20 RULE | AUTOMATED *WEALTH"},
                {"text": "Most people let their monthly paycheck sit in a single checking account until it vanishes into impulse spending.", "caps": "CHECKING *ACCOUNTS | DRAINED BY *IMPULSE"},
                {"text": "Instead, the exact second your salary deposits, automated sub-accounts divide every single dollar into three distinct buckets.", "caps": "AUTOMATED *SYSTEMS | THREE *BUCKETS"},
                {"text": "Fifty percent immediately routes to essential survival obligations, covering rent, utilities, groceries, and debt.", "caps": "FIFTY *PERCENT | ESSENTIAL *SURVIVAL"},
                {"text": "Thirty percent is ring-fenced for lifestyle flexibility, allowing guilt-free dining, hobbies, and personal subscriptions.", "caps": "THIRTY *PERCENT | GUILT-FREE *LIFESTYLE"},
                {"text": "And the critical twenty percent is instantly whisked away into automated high-yield savings and low-cost index funds.", "caps": "TWENTY *PERCENT | COMPOUND *INVESTING"},
                {"text": "Because the transfer executes before you even open your banking app, you never feel the emotional pain of saving.", "caps": "ZERO *FRICTION | SEAMLESS *EXECUTION"},
                {"text": "Over a ten-year horizon, compound market returns turn that modest twenty percent allocation into complete financial independence.", "caps": "COMPOUND *RETURNS | FINANCIAL *FREEDOM"},
                {"text": "Meaning true financial freedom is not about extreme sacrifice, it is about building automated money architecture that runs on autopilot.", "caps": "MONEY *ARCHITECTURE | ON *AUTOPILOT"},
            ]
        else:
            clean_topic_name = re.sub(r"^(Category\s+\d+:?\s*|\d+\s+)", "", topic).strip()
            hook_text = f"Why mastering {clean_topic_name.lower()} is a complete game changer in 2026."
            lines = [
                {"text": hook_text, "caps": "COMPLETE *GAME CHANGER | IN *2026"},
                {"text": "Most users still execute this multi-step workflow using slow, fragmented manual methods,", "caps": "SLOW *MANUAL *METHODS"},
                {"text": "which introduces unnecessary friction, context switching, and mental fatigue into your workday.", "caps": "FRICTION *AND *FATIGUE"},
                {"text": "Instead, by structuring the process into clean automated rules and deterministic execution pipelines,", "caps": "CLEAN *AUTOMATED *RULES"},
                {"text": "each incoming data trigger automatically runs validation and routing nodes behind the scenes.", "caps": "AUTOMATED *ROUTING *NODES"},
                {"text": "Tasks that previously required forty-five minutes of repetitive manual work now execute in milliseconds.", "caps": "EXECUTES IN *MILLISECONDS"},
                {"text": "This modular workflow scales effortlessly across your entire system without adding extra overhead.", "caps": "SCALES *EFFORTLESSLY"},
                {"text": "Giving you massive operational leverage and freeing up hours of focused deep work every single week.", "caps": "HOURS OF *DEEP *WORK"},
                {"text": "Which proves that true career leverage isn't about working harder, it's about building smarter automated systems.", "caps": "SMARTER *AUTOMATED *SYSTEMS."},
            ]
        desc_blurb = f"Actionable tutorial & systems breakdown: {topic}.\n\nPractical Tech & Career Lab builds production workflows, automation tutorials, and career leverage."

    series_info = topic_entry.get("series_info")
    if series_info:
        try:
            from scripts.series import format_series_video_title
        except ImportError:
            from series import format_series_video_title
        display_t = series_info.get("display_title", topic)
        series_t = series_info.get("series_title", "Web Series")
        ep_n = series_info.get("episode", 1)
        tot_n = series_info.get("total_episodes", 5)
        title = format_series_video_title(display_t, series_t, ep_n, tot_n)
    else:
        suffix = "" if is_long else " #shorts"
        title = f"{topic}{suffix}"[:95]

    voice_speed = channel_config.get("voice_speed", 0.93 if cid == "promptlogic" else (0.96 if is_long else 1.0))
    gap = channel_config.get("gap", 0.50 if cid == "promptlogic" else (0.48 if is_long else 0.40))
    lead = channel_config.get("lead", 0.45)
    outro = channel_config.get("outro", 1.0 if is_long else 0.85)

    return {
        "title": title,
        "description": f"{desc_blurb}\n\n#productivity #tech #education {suffix}\nSubscribe to {channel_config['name']}: {channel_config['handle']}",
        "script": {
            "title": topic,
            "voice": voice,
            "speed": voice_speed,
            "lead": lead,
            "outro": outro,
            "gap": gap,
            "aspect": "16:9" if is_long else "9:16",
            "lines": lines,
        },
    }


def write_channel_visuals(proj_dir, channel_config, style="inside-out", is_long=False):
    """Write src/shots.js with high-retention animations strictly complying with zero-text rules."""
    try:
        from scripts.visuals import generate_shots_js
    except ImportError:
        from visuals import generate_shots_js

    code = generate_shots_js(channel_config, style=style, is_long=is_long)
    shots_js = proj_dir / "src" / "shots.js"
    shots_js.write_text(code, encoding="utf-8")


def generate_thumbnail(mp4_path, thumb_path):
    """Generate high-contrast 1280x720 thumbnail for long-form videos."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", "00:00:03.000",
        "-i", str(mp4_path),
        "-vframes", "1",
        "-s", "1280x720",
        "-q:v", "2",
        str(thumb_path)
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return thumb_path.exists()
    except Exception:
        return False


def build_and_render_video(channel_config, topic_entry, draft=False, style=None):
    """Create project, generate audio, synchronize words, and render MP4."""
    slug = f"{channel_config['id']}-{re.sub(r'[^a-zA-Z0-9]+', '-', topic_entry['topic'].lower()).strip('-')[:40]}"
    parent_dir = Path.home() / "faceless-shorts"
    proj_dir = parent_dir / slug

    if proj_dir.exists():
        import shutil
        shutil.rmtree(proj_dir)

    if not style:
        style = channel_config.get("default_style", "inside-out")
    is_long = topic_entry.get("format") == "long"
    aspect = "16:9" if is_long else topic_entry.get("aspect", "9:16")

    print(f"[{channel_config['name']}] Initializing project: {slug} (Style: {style}, Aspect: {aspect}, Format: {topic_entry['format']})")
    cmd = [
        "bash", str(ROOT / "scripts" / "new_video.sh"),
        style, slug,
        "--dir", str(parent_dir),
        "--aspect", aspect,
    ]
    subprocess.run(cmd, check=True, cwd=str(ROOT))

    # Generate script and metadata
    script_data = generate_channel_script(channel_config, topic_entry)
    script_path = proj_dir / "script.json"
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(script_data["script"], f, indent=2)

    # Customize visuals to channel palette & zero-text rule
    write_channel_visuals(proj_dir, channel_config, style, is_long=is_long)

    # 1. Synthesize Audio
    print(f"[{channel_config['name']}] Synthesizing narration ({channel_config['voice']})...")
    subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "voice.py"), str(proj_dir)], check=True)

    # 2. Word-Level Whisper Alignment
    print(f"[{channel_config['name']}] Aligning words for captions...")
    subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "words.py"), str(proj_dir)], check=True)

    # Refresh audio cues & sound mix to match exact audio duration
    subprocess.run(["node", "tools/capture.mjs", "cues", f"--aspect={aspect}"], cwd=str(proj_dir), check=True)
    if (proj_dir / "tools" / "mix.py").exists():
        subprocess.run([PYTHON_BIN, "tools/mix.py", "."], cwd=str(proj_dir), check=True)

    # 3. Render MP4
    out_mp4 = proj_dir / "renders" / f"{slug}.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    print(f"[{channel_config['name']}] Rendering video to {out_mp4.name}...")
    render_cmd = ["bash", str(ROOT / "scripts" / "render"), str(proj_dir), str(out_mp4)]
    if draft:
        render_cmd.append("--draft")
    subprocess.run(render_cmd, check=True)

    if not out_mp4.exists():
        raise FileNotFoundError(f"Rendered video output missing: {out_mp4}")

    print(f"  ✓ Rendered successfully: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.1f} MB)")

    # 4. Generate thumbnail if long-form
    thumb_path = None
    if is_long:
        thumb_path = proj_dir / "renders" / f"{slug}_thumb.jpg"
        if generate_thumbnail(out_mp4, thumb_path):
            print(f"  ✓ Generated 1280x720 thumbnail: {thumb_path.name}")
            series_info = topic_entry.get("series_info")
            if series_info:
                try:
                    from scripts.series import stamp_thumbnail_badge
                except ImportError:
                    from series import stamp_thumbnail_badge
                stamp_thumbnail_badge(thumb_path, series_info.get("episode", 1), channel_id=channel_config["id"])

    return {
        "mp4_path": out_mp4,
        "thumb_path": thumb_path,
        "title": script_data["title"],
        "description": script_data["description"],
        "topic": topic_entry["topic"],
        "category_tag": topic_entry.get("category_tag", "General"),
        "format": topic_entry["format"],
        "aspect": aspect,
        "style": style,
        "proj_dir": proj_dir,
    }


def upload_to_youtube(channel_config, build_result, privacy="unlisted", series_info=None):
    """Upload rendered MP4 to YouTube Data API with series playlist sequencing."""
    from googleapiclient.http import MediaFileUpload

    yt = get_youtube_service(channel_config)
    mp4_path = build_result["mp4_path"]
    title = build_result["title"]
    desc = build_result["description"]
    tags = list(channel_config.get("tags", []))
    category_id = str(channel_config.get("category_id", "22"))

    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        str(mp4_path),
        chunksize=1024 * 1024 * 4,
        resumable=True,
        mimetype="video/mp4",
    )

    print(f"[{channel_config['name']}] Uploading to YouTube...")
    print(f"  Title: {title}")
    print(f"  Category ID: {category_id} ({channel_config.get('category_name', '')})")
    print(f"  Privacy: {privacy}")
    print(f"  Format: {build_result['format'].upper()} ({build_result['aspect']})")

    response = None
    try:
        request = yt.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        while response is None:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  Uploading... {pct}%", flush=True)
    except Exception as e:
        print(f"[{channel_config['name']}] Upload failed: {e}", file=sys.stderr)
        return None

    video_id = response.get("id")
    watch_url = f"https://youtu.be/{video_id}"
    studio_url = f"https://studio.youtube.com/video/{video_id}/edit"
    print(f"  ✓ UPLOAD COMPLETE!")
    print(f"  Video ID: {video_id}")
    print(f"  Watch URL: {watch_url}")
    print(f"  Studio URL: {studio_url}")

    # If long-form and thumbnail was generated, set custom thumbnail
    if build_result.get("thumb_path") and build_result["thumb_path"].exists():
        try:
            print(f"[{channel_config['name']}] Setting 1280x720 custom thumbnail...")
            thumb_media = MediaFileUpload(str(build_result["thumb_path"]), mimetype="image/jpeg")
            yt.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print("  ✓ Custom thumbnail attached successfully.")
        except Exception as e:
            print(f"  [Notice] Custom thumbnail skipped (requires phone-verified channel): {e}")

    # Series Playlist Handling
    active_playlist_id = None
    if series_info:
        try:
            from scripts.series import create_series_playlist, add_video_to_playlist, load_series_state, save_series_state
        except ImportError:
            from series import create_series_playlist, add_video_to_playlist, load_series_state, save_series_state

        active_playlist_id = series_info.get("playlist_id")
        ep_num = series_info.get("episode", 1)
        stitle = series_info.get("series_title")

        # Episode 1 creates playlist if not yet created
        if ep_num == 1 and not active_playlist_id and stitle:
            active_playlist_id = create_series_playlist(yt, channel_config, stitle)
            if active_playlist_id:
                series_info["playlist_id"] = active_playlist_id
                state = load_series_state(channel_config["id"])
                if state:
                    state["series_playlist_id"] = active_playlist_id
                    save_series_state(channel_config["id"], state)

        # Episodes 1-5 append video to playlist
        if active_playlist_id:
            add_video_to_playlist(yt, active_playlist_id, video_id)

    return {
        "video_id": video_id,
        "watch_url": watch_url,
        "studio_url": studio_url,
        "playlist_id": active_playlist_id,
    }


def git_commit_history(channel_id):
    """Commit and push updated history and topics to git if remote exists."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("[git] Running in GitHub Actions CI; skipping local git commit.")
        return

    history_file = f"history/{channel_id}_published.json"
    topic_file = f"topics/{channel_id}_queue.txt"
    state_file = f"history/style_state_{channel_id}.json"
    try:
        check_git = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                                   cwd=str(ROOT), capture_output=True, text=True)
        if check_git.returncode != 0:
            return

        subprocess.run(["git", "add", history_file, topic_file, state_file], cwd=str(ROOT), check=True)
        status = subprocess.run(["git", "status", "--porcelain", history_file, topic_file, state_file],
                                cwd=str(ROOT), capture_output=True, text=True)
        if status.stdout.strip():
            msg = f"chore(publish): record {channel_id} published video & update queue [skip ci]"
            subprocess.run(["git", "commit", "-m", msg], cwd=str(ROOT), check=True)
            remotes = subprocess.run(["git", "remote"], cwd=str(ROOT), capture_output=True, text=True)
            if remotes.stdout.strip():
                print(f"Pushing history commit to git remote...")
                subprocess.run(["git", "push"], cwd=str(ROOT), check=True)
    except Exception as e:
        print(f"Note: Git commit/push skipped: {e}")


def run_channel_pipeline(channel_id, privacy="unlisted", topic=None, requested_format="auto",
                         style="auto", auth_only=False, dry_run=False, draft=False, sync_stats=True, force_auth=False,
                         series=False):
    """Execute complete pipeline for a single channel."""
    config = load_channel_config(channel_id)
    print("\n" + "=" * 70)
    print(f"CHANNEL: {config['name']} ({config['handle']})")
    print("=" * 70)

    auth_info = verify_channel_auth(config, force_auth=force_auth)
    if not auth_info:
        print(f"Error: Authentication failed for {config['name']}", file=sys.stderr)
        return None

    if auth_only:
        return {"status": "authenticated", "channel": config["name"], "auth_info": auth_info}

    # Step 4: Sync Analytics & Identify Winning Content
    top_performers = []
    if sync_stats:
        top_performers = sync_analytics(config)

    # Series & Format Resolution
    is_long = (requested_format == "long")
    series_info = None
    series_state = None

    if requested_format == "long" and series:
        try:
            from scripts.series import get_or_init_series_state, format_series_video_title
        except ImportError:
            from series import get_or_init_series_state, format_series_video_title

        series_state = get_or_init_series_state(config)
        cur_ep = int(series_state["current_episode"])
        tot_ep = int(series_state["total_episodes"])
        ep_item = next((e for e in series_state["episode_outline"] if e["episode"] == cur_ep), None)
        if not ep_item:
            ep_item = series_state["episode_outline"][0]

        series_info = {
            "series_number": series_state["series_number"],
            "series_title": series_state["series_title"],
            "episode": cur_ep,
            "total_episodes": tot_ep,
            "cliffhanger": ep_item.get("cliffhanger", ""),
            "display_title": ep_item.get("display_title", ep_item["title"]),
            "playlist_id": series_state.get("series_playlist_id"),
        }

        # Rule: Keep series_style strictly locked across all 5 episodes of the active series!
        if style == "auto":
            selected_style = series_state["series_style"]
            print(f"[{config['name']}] Series {series_state['series_number']}: '{series_state['series_title']}' (Episode {cur_ep}/{tot_ep})")
            print(f"[{config['name']}] Visual Style LOCKED: '{selected_style}' (Strictly enforced across Episodes 1 to 5)")
        else:
            selected_style = style
            print(f"[{config['name']}] Visual Style OVERRIDE: '{selected_style}' (Active series locked style: '{series_state['series_style']}')")

        if not topic:
            topic_entry = {
                "raw": ep_item["title"],
                "topic": ep_item["title"],
                "display_title": ep_item.get("display_title", ep_item["title"]),
                "category_tag": ep_item.get("category_tag", "Category 4"),
                "format": "long",
                "aspect": "16:9",
                "series_info": series_info,
            }
            # In series mode, only pop matching [LONG] from queue when not dry_run
            if not dry_run:
                pop_topic_from_queue(config, requested_format="long")
        else:
            topic_entry = {
                "raw": topic,
                "topic": topic,
                "display_title": topic,
                "category_tag": "Custom",
                "format": "long",
                "aspect": "16:9",
                "series_info": series_info,
            }
        is_long = True
    else:
        # Step 2: Topic Selection (topics/<channel>_queue.txt first, then Gemini)
        topic_entry = select_topic_entry(
            channel_config=config,
            requested_topic=topic,
            requested_format=requested_format,
            top_performers=top_performers,
        )
        is_long = topic_entry.get("format") == "long"
        fmt = "long" if is_long else "short"
        selected_style = get_channel_style(channel_id, requested_style=style, is_long=is_long, channel_config=config)
        print(f"[{config['name']}] Visual Style: {selected_style} (Format: {fmt.upper()})")

    if dry_run:
        if is_long and series_info and series_state:
            print(f"\n[{config['name']}] ======================================================================")
            print(f"[{config['name']}] DRY RUN PREVIEW: SERIES {series_info['series_number']} (5-EPISODE TOURNAMENT)")
            print(f"[{config['name']}] ======================================================================")
            print(f"  Series Title:        {series_info['series_title']}")
            print(f"  Locked Visual Style: {selected_style} (Strictly locked across Episodes 1 to 5)")
            print(f"  Active Episode:      Episode {series_info['episode']} of {series_info['total_episodes']}")
            print(f"  YouTube Playlist:    {series_info.get('playlist_id') or 'Will be created automatically on Episode 1 upload'}")
            print(f"  Tournament Phase:    Series {series_info['series_number']} of 6 ({len(series_state.get('tested_series_styles', []))}/6 styles tested)")
            print(f"\n  5-Episode Web Series Outline:")
            for ep in series_state["episode_outline"]:
                e_title = format_series_video_title(ep["display_title"], series_info["series_title"], ep["episode"], series_info["total_episodes"])
                is_act = (ep["episode"] == series_info["episode"])
                marker = "► [ACTIVE TONIGHT]" if is_act else " "
                print(f"    {marker} Episode {ep['episode']}: {e_title}")
                print(f"        Topic/Hook:   {ep['title']}")
                print(f"        Cliffhanger:  {ep.get('cliffhanger', '')}")
                print(f"        Thumb Badge:  EP 0{ep['episode']} (stamped corner pill)")
            print(f"\n  ✓ Series {series_info['series_number']} primed for scheduled automation (Episode {series_info['episode']} launches at 7:30 PM IST).")
            return {
                "status": "dry_run",
                "channel": config["name"],
                "series_number": series_info["series_number"],
                "series_title": series_info["series_title"],
                "series_style": selected_style,
                "current_episode": series_info["episode"],
                "total_episodes": series_info["total_episodes"],
                "episodes": series_state["episode_outline"],
            }
        else:
            build_res = build_and_render_video(config, topic_entry, draft=draft, style=selected_style)
            print(f"[{config['name']}] Dry run complete. Video ready at {build_res['mp4_path']} (Style: {selected_style})")
            return {"status": "dry_run", "mp4": str(build_res["mp4_path"]), "style": selected_style}

    # Step 3: Build & Render MP4 (Dual-Format)
    build_res = build_and_render_video(config, topic_entry, draft=draft, style=selected_style)

    # Step 5: Upload to YouTube
    upload_res = upload_to_youtube(config, build_res, privacy=privacy, series_info=series_info)

    if not upload_res or not upload_res.get("video_id"):
        print(f"Error: Upload failed for {config['name']}", file=sys.stderr)
        return None

    # Step 6: Advance series episode or rotation index modulo 6 after successful upload
    if series_info:
        try:
            from scripts.series import advance_series_episode
        except ImportError:
            from series import advance_series_episode
        advance_series_episode(channel_id)
    elif style == "auto":
        advance_channel_style(channel_id, is_long=is_long, selected_style=selected_style)
    else:
        print(f"[{channel_id}] Style override '{style}' active (rotation index not shifted).")

    # Step 7: Record successfully posted topic and style to ~/.faceless-shorts/posted_topics_<channel>.txt
    record_posted_topic(channel_id, build_res["topic"], selected_style)

    # Step 8: Disk cleanup - ONLY after the YouTube upload exits with status 0 and confirms upload success,
    # permanently delete the temporary video project directory and rendered MP4 file for that run to free disk space
    # (never touch ~/.faceless-shorts/, ~/.agents/, channels/, tokens/, topics/, or history/)
    proj_dir = build_res.get("proj_dir")
    allowed_parents = [
        (Path.home() / "faceless-shorts").resolve(),
        (Path.home() / ".faceless-shorts").resolve(),
    ]
    if proj_dir and Path(proj_dir).exists():
        p = Path(proj_dir).resolve()
        parent = p.parent.resolve()
        if parent in allowed_parents and p not in allowed_parents:
            import shutil
            shutil.rmtree(p, ignore_errors=True)
            print(f"  ✓ Post-upload cleanup: removed temporary build directory {p.name}")

    # Record in history with exact required schema:
    # { "video_id", "title", "category_tag", "format", "views", "published_at", "url" }
    history = load_history(config)
    record = {
        "video_id": upload_res["video_id"],
        "title": build_res["title"],
        "category_tag": build_res["category_tag"],
        "format": build_res["format"],
        "style": selected_style,
        "views": 0,
        "likes": 0,
        "comments": 0,
        "published_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "privacy": privacy,
        "url": upload_res["watch_url"],
    }
    history.append(record)
    save_history(config, history)

    # Commit and push to git
    git_commit_history(channel_id)

    return {
        "channel": config["name"],
        "handle": config["handle"],
        "video_id": upload_res["video_id"],
        "watch_url": upload_res["watch_url"],
        "title": build_res["title"],
        "category_tag": build_res["category_tag"],
        "format": build_res["format"],
        "style": selected_style,
        "privacy": privacy,
    }


def main():
    parser = argparse.ArgumentParser(description="Multi-Channel YouTube Video Production & Publishing Pipeline")
    parser.add_argument(
        "--channel",
        choices=["backpage", "promptlogic", "both"],
        default="backpage",
        help="Target channel: 'backpage', 'promptlogic', or 'both' sequentially",
    )
    parser.add_argument(
        "--format",
        choices=["auto", "long", "short"],
        default="auto",
        help="Video format: 'auto' (from queue prefix), 'long' (16:9), or 'short' (9:16)",
    )
    parser.add_argument(
        "--style",
        default="auto",
        choices=["auto", "deep-dive", "inside-out", "night-file", "paper-atlas", "stick-story", "tall-tale"],
        help="Visual style or 'auto' for rotating per-channel style",
    )
    parser.add_argument(
        "--privacy",
        choices=["unlisted", "private", "public"],
        default="public",
        help="YouTube upload privacy status (default: public)",
    )
    parser.add_argument("--topic", type=str, default=None, help="Custom topic override")
    parser.add_argument("--auth-only", action="store_true", help="Only verify/execute authentication")
    parser.add_argument("--force-auth", action="store_true", help="Force fresh OAuth authorization flow and overwrite tokens")
    parser.add_argument("--dry-run", action="store_true", help="Build and render without uploading")
    parser.add_argument("--draft", action="store_true", help="Fast draft rendering")
    parser.add_argument("--no-sync", action="store_true", help="Skip analytics sync step")
    parser.add_argument(
        "--report-styles",
        action="store_true",
        help="Display ranked style performance leaderboard for channels and exit",
    )
    parser.add_argument(
        "--series",
        action="store_true",
        help="Run 5-episode web series tournament mode for long-form",
    )

    args = parser.parse_args()

    if args.report_styles:
        cid = args.channel if ("--channel" in sys.argv and args.channel != "both") else "both"
        print_style_leaderboard(channel_id=cid, sync_stats=not args.no_sync)
        return

    channels_to_run = ["backpage", "promptlogic"] if args.channel == "both" else [args.channel]
    results = []

    for cid in channels_to_run:
        res = run_channel_pipeline(
            channel_id=cid,
            privacy=args.privacy,
            topic=args.topic if args.channel != "both" else None,
            requested_format=args.format,
            style=args.style,
            auth_only=args.auth_only,
            dry_run=args.dry_run,
            draft=args.draft,
            sync_stats=not args.no_sync,
            force_auth=args.force_auth,
            series=args.series,
        )
        if res:
            results.append(res)

    print("\n" + "=" * 70)
    print("PIPELINE SUMMARY")
    print("=" * 70)
    for r in results:
        if "video_id" in r:
            print(f"Channel: {r['channel']} ({r['handle']})")
            print(f"  Title:    {r['title']}")
            print(f"  Category: {r.get('category_tag', 'General')}")
            print(f"  Format:   {r.get('format', '').upper()}")
            print(f"  Style:    {r.get('style', 'N/A')}")
            print(f"  Video ID: {r['video_id']}")
            print(f"  Watch:    {r['watch_url']}")
            print(f"  Privacy:  {r['privacy']}")
        elif "status" in r:
            print(f"Channel: {r.get('channel', 'OK')} -> Status: {r['status']}")


if __name__ == "__main__":
    main()
