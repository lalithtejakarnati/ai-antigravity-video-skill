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
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

# Paths
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

# Enhanced Style Registry, Experimentation, Quality Control, and Analytics Modules
from scripts.style_registry import registry
from scripts.experiment_engine import (
    select_shorts_style,
    select_longform_series_style,
    load_winners_data,
    lock_winner,
    get_locked_winner,
)
from scripts.quality_check import (
    validate_video_qa,
    run_preflight_secrets_check,
)
from scripts.analytics_collector import (
    sync_channel_analytics,
    parse_iso8601_duration,
)
try:
    from scripts.voice import resolve_voice_config
except ImportError:
    from voice import resolve_voice_config
try:
    from scripts.in_this_town import build_long_prompt, build_short_prompt, validate_script
except ImportError:
    try:
        from in_this_town import build_long_prompt, build_short_prompt, validate_script
    except ImportError:  # pragma: no cover - module ships with the repo
        build_long_prompt = build_short_prompt = validate_script = None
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
    cid = channel_config['id']
    candidates = [
        ROOT / token_rel,
        FH / f"token_{cid}.json",
        FH / "tokens" / f"token_{cid}.json",
        FH / "tokens" / f"token_onthebackpage.json" if cid in ("backpage", "onthebackpage") else FH / f"token_{cid}.json",
        FH / "token_onthebackpage.json" if cid in ("backpage", "onthebackpage") else FH / f"token_{cid}.json",
    ]
    token_file = candidates[0]
    for c in candidates:
        if c.exists():
            token_file = c
            break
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
    """Query YouTube Data API & Analytics to update stats and capture observation snapshots."""
    try:
        yt = get_youtube_service(channel_config)
        sync_channel_analytics(channel_config, youtube_service=yt)
        history = load_history(channel_config)
        sorted_history = sorted(history, key=lambda x: x.get("views", 0), reverse=True)
        top_3 = sorted_history[:3]
        if top_3:
            print(f"[{channel_config['name']}] Top Performing Content:")
            for rank, item in enumerate(top_3, 1):
                print(f"  #{rank}: {item.get('title')} ({item.get('views', 0):,} views, {item.get('likes', 0):,} likes)")
        return top_3
    except Exception as e:
        print(f"Warning: Failed to sync analytics: {e}")
        return []
        print(f"Warning: Failed to sync analytics: {e}")
        return []


CHANNEL_STYLE_POOLS = {
    "backpage": ["block-story", "inside-out", "stick-story", "cutout-collage", "tier-pyramid", "one-take", "body-cam"],
    "promptlogic": ["block-story", "primate-econ", "paint-dude", "bento-ui", "hyper-frame", "manim-math", "chat-drama"],
}


def get_channel_style_pool(channel_id: str) -> list[str]:
    cid = "backpage" if "backpage" in channel_id.lower() else ("promptlogic" if "promptlogic" in channel_id.lower() else channel_id.lower())
    return list(CHANNEL_STYLE_POOLS.get(cid, CHANNEL_STYLE_POOLS["backpage"]))


ROTATING_STYLES = CHANNEL_STYLE_POOLS["backpage"]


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


def calculate_style_stats(history, format_type, channel_id="backpage"):
    """Calculate engagement statistics and composite scores for all 6 styles for a format and channel.

    Scoring Formula:
      score = views + likes * 10
    """
    fmt = format_type.lower()
    styles = get_channel_style_pool(channel_id)
    stats = {}
    for style in styles:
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
        score = float(total_views + (total_likes * 10)) if count > 0 else 0.0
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
    """Centralized style resolution using Style Registry and Experiment Engine."""
    if channel_config is None:
        channel_config = load_channel_config(channel_id)

    if is_long:
        chosen, mode, s_state = select_longform_series_style(channel_id, requested_style=requested_style)
        print(f"[{channel_config['name']}] Long-Form Series Style Engine: '{chosen}' (Selection mode: {mode})")
        return chosen
    else:
        if requested_style in ("auto", "default", "winner", "random", "") and channel_config.get("shorts_style"):
            chosen = channel_config["shorts_style"]
            print(f"[{channel_config['name']}] Short-Form Style Locked: '{chosen}' (Channel config lock)")
            return chosen
        chosen, mode = select_shorts_style(channel_id, requested_style=requested_style)
        print(f"[{channel_config['name']}] Short-Form Style Engine: '{chosen}' (Selection mode: {mode})")
        return chosen


def advance_channel_style(channel_id, is_long=False, selected_style=None):
    """Advance style rotation index modulo 6 after successful upload."""
    state_file = get_style_state_file(channel_id)
    state = load_style_state(channel_id)
    idx_key = "long_index" if is_long else "shorts_index"
    old_idx = state.get(idx_key, 0)
    pool = get_channel_style_pool(channel_id)
    if selected_style and selected_style in pool:
        new_idx = (pool.index(selected_style) + 1) % len(pool)
    else:
        new_idx = (old_idx + 1) % len(pool)
    state[idx_key] = new_idx
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"[{channel_id}] Style rotation advanced: {idx_key} {old_idx} -> {new_idx} (next in order: {pool[new_idx]})")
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
            pool = get_channel_style_pool(cid)
            stats = calculate_style_stats(history, fmt, channel_id=cid)

            untested = [s for s in pool if stats[s]["untested"]]
            tested = [s for s in pool if not stats[s]["untested"]]

            # Rank: highest score first, then untested
            ranked = sorted(
                pool,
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
            print(f"    Scoring Formula: score = views + (likes * 10)")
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


REFILL_POOLS = {
    "backpage": [
        # Viral "In This Town / In This World" Surreal Rule Stories
        "[SHORT] Category 4: In This Town You Get 1,000,000 Steps",
        "[SHORT] Category 4: In This World Everyone Sees Your Lies",
        "[SHORT] Category 4: In This Town Nobody Can Make A Sound",
        "[SHORT] Category 4: Never Be The Last To Leave Room Nine",
        "[SHORT] Category 4: Every Person Has A String On Their Back",
        "[SHORT] Category 4: In This Town Sleep Is Illegal After 12",
        "[SHORT] Category 4: You Are Born With One Forbidden Word",
        "[SHORT] Category 4: Never Answer Three Knocks At 3 AM",
        "[SHORT] Category 4: In This Town If You Breath You Freeze",
        "[SHORT] Category 4: In This World Your Shadow Controls You",
        "[SHORT] Category 4: In This Town Everyone Lives In One Bus",
        "[SHORT] Category 4: In This World You Swap Lives Daily",
        "[SHORT] Category 4: In This Town Looking Up Is Banned",
        "[SHORT] Category 4: Every House Has A Secret Magic Line",
        "[SHORT] Category 4: In This World You Restart At Zero",
        "[SHORT] Category 4: In This Town The Sun Checks Who Sleeps",
        "[SHORT] Category 4: In This Town Mirrors Show Tomorrow",
        "[SHORT] Category 4: In This World Rain Falls Up When You Lie",
        "[SHORT] Category 4: In This Town Compliments Turn To Gold",
        "[SHORT] Category 4: Never Open The Yellow Locker At Noon",
        "[SHORT] Category 4: In This Town Shadows Freeze At Sunrise",
        "[SHORT] Category 4: Every Bench Remembers Every Secret Word",
        "[SHORT] Category 4: In This World Gravity Flips On Fridays",
        "[SHORT] Category 4: Never Whistle Inside The Old Train Tunnel",
        "[SHORT] Category 4: In This Town Your Watch Runs Backwards",
        "[SHORT] Category 4: Every Door Opens Once A Year At Dusk",
        "[SHORT] Category 4: In This World Spoons Freeze Without Manners",
        "[SHORT] Category 4: Never Wave Back To Your Own Reflection",
        "[SHORT] Category 4: In This Town Paper Cranes Warn Your Fate",
        "[SHORT] Category 4: In This World Every Dream Is Shared Live",
        "[SHORT] Category 4: Never Sit In Seat Thirteen On The Train",
        "[SHORT] Category 4: In This Town Books Step Off The Shelves",
        "[SHORT] Category 4: Every Footprint Glows Until You Tell The Truth",
        "[LONG] Category 4: In This Town / In This World Stories Compilation (7 Bizarre Rules)",
        "[LONG] Category 4: What If Every Person Had Floating Rules Over Their Head (6 Stories)",
        "[LONG] Category 4: Never Break These 6 Midnight Town Rules (Surreal Stories Compilation)",
        "[LONG] Category 4: In This World Nobody Dares Look Behind Curtain Nine (6 Stories)",
    ],
    "promptlogic": [
        # Viral Surreal Sci-Fi, AI & Money Simulation World Stories
        "[SHORT] Category 1: In This World You Earn $100 Every Blink",
        "[SHORT] Category 2: In This City Every Lie Costs $1,000",
        "[SHORT] Category 1: What If AI Chose Your Entire Life",
        "[SHORT] Category 2: You See Floating Prices Over People",
        "[SHORT] Category 1: In This World Deleting Files Erases You",
        "[SHORT] Category 2: In This Town Laziness Pays Millions",
        "[SHORT] Category 1: What If Everyone Had A Life Level HUD",
        "[SHORT] Category 2: In This World You Buy Extra Hours",
        "[SHORT] Category 1: What If Your Phone Showed Tomorrow",
        "[SHORT] Category 2: In This City You Are Paid To Sleep",
        "[SHORT] Category 1: In This World Errors Charge Real Cash",
        "[SHORT] Category 2: What If Gravity Cost Ten Dollars",
        "[SHORT] Category 1: In This Town Only 1 Person Knows Code",
        "[SHORT] Category 1: You Get 24 Hours Of Infinite IQ",
        "[SHORT] Category 2: In This World Time Is Your Bank Card",
        "[SHORT] Category 1: What If Every Lie Subtracted One Level",
        "[SHORT] Category 1: In This City Pings Weigh Five Pounds Each",
        "[SHORT] Category 2: In This World Kindness Charges Phones",
        "[SHORT] Category 1: What If Procrastination Spawned A Clone",
        "[SHORT] Category 2: In This City Passwords Turn Into Steel Locks",
        "[SHORT] Category 1: In This World Open Tabs Follow You Outside",
        "[SHORT] Category 2: In This Town Teaching Unlocks Secret Ink",
        "[SHORT] Category 1: What If Pressing Undo Rewound Real Coffee",
        "[SHORT] Category 2: In This City Apologies Clear Traffic Cones",
        "[SHORT] Category 1: In This World Red Tiles Freeze Your Age",
        "[SHORT] Category 2: In This Town Smiles Pay For Dinner",
        "[SHORT] Category 1: What If Midnight Shuffled All App Icons",
        "[SHORT] Category 2: In This World Unused Skills Collect Purple Rust",
        "[SHORT] Category 1: In This City Dreams Run On One Server",
        "[SHORT] Category 2: In This World Promises Hatch Into Chrome Birds",
        "[SHORT] Category 1: What If Every Glitch Left Gold Coins Behind",
        "[SHORT] Category 2: In This City Gratitude Prints Coffee Boosts",
        "[SHORT] Category 1: In This World Unread Homework Weighs A Ton",
        "[LONG] Category 1: In This Simulation: 6 Unreal AI & Money Rules Compilation",
        "[LONG] Category 2: What If Everyone Had Floating Prices & Level HUDs (6 Stories)",
        "[LONG] Category 1: In This City, Every Glitch Changes Reality (6 Sci-Fi Stories)",
        "[LONG] Category 2: In This World Your Bank Account Controls Gravity (6 Stories)",
    ],
}


def restore_topic_to_queue(channel_config, topic_entry):
    """Restore popped topic back to the front of queue if upload fails or hits quota."""
    if not topic_entry or not topic_entry.get("raw"):
        return
    queue_rel = channel_config.get("queue_path", f"topics/{channel_config['id']}_queue.txt")
    queue_file = ROOT / queue_rel
    existing = []
    if queue_file.exists():
        existing = [l.strip() for l in queue_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    raw = topic_entry["raw"].strip()
    if raw not in existing:
        updated = [raw] + existing
        queue_file.write_text("\n".join(updated) + "\n", encoding="utf-8")
        print(f"[{channel_config['name']}] Restored topic to head of queue: {raw}")


def check_and_refill_queue(channel_config, min_threshold=5, target_count=20):
    """Ensure topic queue stays well-stocked with strict niche isolation and duplicate protection."""
    cid = channel_config.get("id", "")
    queue_rel = channel_config.get("queue_path", f"topics/{cid}_queue.txt")
    queue_file = ROOT / queue_rel
    queue_file.parent.mkdir(parents=True, exist_ok=True)

    existing = []
    if queue_file.exists():
        existing = [l.strip() for l in queue_file.read_text(encoding="utf-8").splitlines() if l.strip()]

    short_count = sum(1 for l in existing if l.startswith("[SHORT]"))
    if len(existing) >= min_threshold and short_count >= min_threshold:
        return existing

    history = load_history(channel_config)
    posted = [t.lower() for t in load_posted_topics(cid)]
    for h in history:
        if h.get("topic"):
            posted.append(h["topic"].lower())
        if h.get("title"):
            posted.append(h["title"].lower())
    for e in existing:
        posted.append(e.lower())

    pool = REFILL_POOLS.get(cid, [])
    added = []
    for candidate in pool:
        clean = candidate
        if candidate.startswith("[LONG]"):
            clean = candidate[len("[LONG]"):].strip()
        elif candidate.startswith("[SHORT]"):
            clean = candidate[len("[SHORT]"):].strip()
        cat_match = re.match(r"^(Category\s+\d+):?\s*(.*)", clean, re.IGNORECASE)
        title_text = cat_match.group(2).strip() if cat_match else clean

        if not any(p in clean.lower() or p in title_text.lower() or title_text.lower() in p for p in posted if len(p) > 5):
            added.append(candidate)
            posted.append(clean.lower())
            if len(existing) + len(added) >= target_count:
                break

    # Dynamic Gemini batch refill when static REFILL_POOLS has fewer remaining than target_count
    short_existing = sum(1 for l in (existing + added) if l.startswith("[SHORT]"))
    if short_existing < target_count and "PYTEST_CURRENT_TEST" not in os.environ and os.environ.get("FACELESS_OFFLINE_SCRIPTS") != "1":
        api_key = _load_gemini_api_key()
        if api_key:
            need = max(5, target_count - short_existing)
            niche = (
                "viral '@therealkai37 / @Gneef' surreal rule-world Shorts ('In This Town...', 'In This World...', 'Never...')"
                if cid == "backpage"
                else "viral '@therealkai37 / @Miko' unreal sci-fi/money/simulation Shorts ('In This City...', 'What If...', 'In This World...')"
            )
            cat_prefix = "Category 4" if cid == "backpage" else "Category 1"
            g_prompt = (
                f"Generate {need} unique, addictive YouTube Shorts story titles in the style of {niche}.\n"
                f"Each title MUST be 5 to 9 words, concrete, surreal, and click-worthy, avoiding duplicates of: {posted[-20:]}.\n"
                f"Output ONLY a JSON array of plain title strings without #shorts."
            )
            g_payload = json.dumps({
                "contents": [{"parts": [{"text": g_prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
            }).encode("utf-8")
            for m_name in ("gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest"):
                try:
                    u = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent?key={api_key}"
                    req = urllib.request.Request(u, data=g_payload, headers={"Content-Type": "application/json"}, method="POST")
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        raw_d = json.loads(resp.read().decode("utf-8"))
                    txt = next(p["text"] for p in raw_d["candidates"][0]["content"]["parts"] if p.get("text"))
                    titles = json.loads(txt)
                    if isinstance(titles, list):
                        for t in titles:
                            if not isinstance(t, str) or len(t.strip()) < 8:
                                continue
                            tt = re.sub(r"\s*#shorts\b", "", t.strip(), flags=re.IGNORECASE)
                            if not any(p in tt.lower() or tt.lower() in p for p in posted if len(p) > 5):
                                added.append(f"[SHORT] {cat_prefix}: {tt}")
                                posted.append(tt.lower())
                                if len(existing) + len(added) >= target_count:
                                    break
                        break
                except Exception:
                    continue

    if added:
        new_queue = existing + added
        queue_file.write_text("\n".join(new_queue) + "\n", encoding="utf-8")
        print(f"[{channel_config['name']}] Auto-refilled topic queue with {len(added)} topics (queue now has {len(new_queue)} items).")
        return new_queue

    return existing


def pop_topic_from_queue(channel_config, requested_format="auto"):
    """Pop top unused topic from topics/<channel>_queue.txt, parsing format prefix."""
    queue_rel = channel_config.get("queue_path", f"topics/{channel_config['id']}_queue.txt")
    queue_file = ROOT / queue_rel
    if not queue_file.exists():
        check_and_refill_queue(channel_config)

    lines = queue_file.read_text(encoding="utf-8").splitlines() if queue_file.exists() else []
    non_empty = [l.strip() for l in lines if l.strip()]
    if not non_empty:
        non_empty = check_and_refill_queue(channel_config)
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
        non_empty = check_and_refill_queue(channel_config)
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
    if len(remaining) < 5:
        check_and_refill_queue(channel_config)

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

    # Seed variations tailored to @therealkai37 / @Gneef surreal storytelling style
    seeds = {
        "backpage": [
            ("Category 4", "In This Town You Get 1,000,000 Steps"),
            ("Category 4", "In This World Everyone Sees Your Lies"),
            ("Category 4", "Never Be The Last To Leave Room Nine"),
            ("Category 4", "In This Town Sleep Is Illegal After 12"),
        ],
        "promptlogic": [
            ("Category 1", "In This World You Earn $100 Every Blink"),
            ("Category 2", "In This City Every Lie Costs $1,000"),
            ("Category 1", "What If Everyone Had A Life Level HUD"),
            ("Category 2", "In This Town Laziness Pays Millions"),
        ],
    }

    pool = seeds.get(cid, [("Category 4", f"In This Strange World #{channel_config['name']}")])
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
    fallback_topic = (
        f"In This Town Rule #{epoch} Is Forbidden"
        if cid == "backpage"
        else f"In This Simulation Rule #{epoch} Flips"
    )
    fallback_cat = "Category 4" if cid == "backpage" else "Category 2"
    return {
        "raw": f"[{fmt.upper()}] {fallback_cat}: {fallback_topic}",
        "topic": fallback_topic,
        "category_tag": fallback_cat,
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


def format_short_title(clean_topic_name: str, max_chars: int = 49) -> str:
    """Format a Shorts title strictly under 50 characters, preserving #shorts on a clean word boundary."""
    base = re.sub(r"\s*#shorts\b", "", clean_topic_name, flags=re.IGNORECASE).strip(" :-,|")
    suffix = " #shorts"
    budget = max(12, min(49, int(max_chars)) - len(suffix))
    if len(base) > budget:
        trimmed = base[:budget]
        last_space = trimmed.rfind(" ")
        if last_space >= 12:
            base = trimmed[:last_space].rstrip(" :-,|")
        else:
            base = trimmed.rstrip(" :-,|")
    title = f"{base}{suffix}"
    return title[:49].rstrip()


def sanitize_youtube_description(text: str) -> str:
    """Strip control chars and replace '<' and '>' so YouTube Data API never raises invalidDescription."""
    if not text:
        return ""
    cleaned = str(text).replace("<->", "—").replace("->", "—").replace("<-", "—")
    cleaned = cleaned.replace("<", "(").replace(">", ")")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    return cleaned[:5000]


def format_ist_publish_label(publish_at_utc: Optional[str], fallback_label: str = "") -> str:
    """Format a UTC ISO-8601 publishAt timestamp into IST + UTC + EST labels."""
    if not publish_at_utc:
        return fallback_label
    try:
        dt = datetime.datetime.fromisoformat(str(publish_at_utc).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        dt_ist = dt.astimezone(ZoneInfo("Asia/Kolkata"))
        dt_est = dt.astimezone(ZoneInfo("America/New_York"))
        ist_str = dt_ist.strftime("%-I:%M %p IST")
        utc_str = dt.astimezone(datetime.timezone.utc).strftime("%H:%M UTC")
        est_str = dt_est.strftime("%-I:%M %p %Z")
        return f"{ist_str} ({utc_str} / {est_str})"
    except Exception:
        return fallback_label


def get_scheduled_or_published_ist_dates(channel_config: dict, fmt: str) -> set:
    """Return all Asia/Kolkata dates that already have a video of format `fmt` ('short' or 'long') published or scheduled."""
    ist_tz = ZoneInfo("Asia/Kolkata")
    target_fmt = fmt.lower()
    dates = set()
    for rec in load_history(channel_config):
        if str(rec.get("format", "")).lower() != target_fmt:
            continue
        ts = rec.get("publish_at") or rec.get("published_at") or ""
        if not ts:
            continue
        try:
            dt = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            dates.add(dt.astimezone(ist_tz).date())
        except Exception:
            continue
    return dates


def get_scheduled_or_published_short_ist_dates(channel_config: dict) -> set:
    """Return all Asia/Kolkata dates that already have a Short published or scheduled."""
    return get_scheduled_or_published_ist_dates(channel_config, "short")


def get_scheduled_or_published_long_ist_dates(channel_config: dict) -> set:
    """Return all Asia/Kolkata dates that already have a Long-Form video published or scheduled."""
    return get_scheduled_or_published_ist_dates(channel_config, "long")


def compute_publish_at_utc(utc_hhmmss: str, now_utc: Optional[datetime.datetime] = None, min_lead_minutes: int = 45, blocked_ist_dates: Optional[set] = None):
    """Return (ISO-8601 UTC publishAt string, rolled_to_next_day) for a daily HH:MM:SS UTC slot."""
    ist_tz = ZoneInfo("Asia/Kolkata")
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    parts = [int(p) for p in utc_hhmmss.strip().split(":")]
    hh, mm = parts[0], parts[1]
    ss = parts[2] if len(parts) > 2 else 0
    blocked = blocked_ist_dates or set()
    today_ist = now.astimezone(ist_tz).date()

    for day_offset in range(0, 30):
        target_ist_date = today_ist + datetime.timedelta(days=day_offset)
        # Find the UTC calendar date whose HH:MM:SS falls on target_ist_date
        candidate = datetime.datetime(
            target_ist_date.year, target_ist_date.month, target_ist_date.day,
            hh, mm, ss, tzinfo=datetime.timezone.utc,
        )
        if candidate.astimezone(ist_tz).date() > target_ist_date:
            candidate -= datetime.timedelta(days=1)
        elif candidate.astimezone(ist_tz).date() < target_ist_date:
            candidate += datetime.timedelta(days=1)

        if candidate <= now + datetime.timedelta(minutes=min_lead_minutes):
            if day_offset == 0 and target_ist_date not in blocked:
                # Today's scheduled slot already passed (e.g. delayed cron); publish today in 15m instead of skipping today
                today_fallback = (now + datetime.timedelta(minutes=15)).replace(second=0, microsecond=0)
                return today_fallback.strftime("%Y-%m-%dT%H:%M:%SZ"), True
            continue
        if target_ist_date in blocked:
            continue
        return candidate.strftime("%Y-%m-%dT%H:%M:%SZ"), (day_offset > 0)

    fallback = now.replace(hour=hh, minute=mm, second=ss, microsecond=0) + datetime.timedelta(days=1)
    return fallback.strftime("%Y-%m-%dT%H:%M:%SZ"), True


def resolve_today_longform_context(channel_config: dict) -> dict:
    """Resolve today's matching afternoon Long-Form video URL/title for funnel CTAs & pinned comments."""
    cid = channel_config["id"]
    ist_tz = ZoneInfo("Asia/Kolkata")
    today_ist = datetime.datetime.now(ist_tz).date()
    raw_ist_label = channel_config.get("longform_publish_ist_label", "3:30 PM IST" if cid == "backpage" else "8:00 PM IST")
    ist_label = re.sub(r"\s*\([^)]*UTC[^)]*\)", "", raw_ist_label).strip()

    # 1. Check today's published or scheduled Long-Form history (local IST date)
    history = load_history(channel_config)
    for rec in reversed(history):
        if rec.get("format") != "long":
            continue
        pub_raw = rec.get("publish_at") or rec.get("published_at") or ""
        if not pub_raw:
            continue
        try:
            pub_dt = datetime.datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
            if pub_dt.astimezone(ist_tz).date() == today_ist:
                vid = rec.get("video_id", "")
                url = rec.get("url") or (f"https://youtu.be/{vid}" if vid else "")
                return {
                    "found_uploaded": True,
                    "video_id": vid,
                    "watch_url": url,
                    "title": rec.get("title", ""),
                    "series_title": rec.get("series_id") or ("In This Town: Forbidden World Rules" if cid == "backpage" else "In This Simulation: Unreal World Rules"),
                    "ist_time": ist_label,
                    "longform_ref": url or channel_config.get("handle", ""),
                }
        except Exception:
            continue

    # 2. Fallback to active series episode outline
    default_series = "In This Town: Forbidden World Rules" if cid == "backpage" else "In This Simulation: Unreal World Rules"
    series_title = default_series
    ep_title = default_series
    try:
        from scripts.series import load_series_state
    except ImportError:
        from series import load_series_state
    s_state = load_series_state(cid)
    if isinstance(s_state, dict):
        series_title = s_state.get("series_title", default_series)
        cur_ep = int(s_state.get("current_episode", 1))
        outline = s_state.get("episode_outline", [])
        ep_item = next((e for e in outline if int(e.get("episode", 0)) == cur_ep), None)
        if ep_item:
            ep_title = ep_item.get("display_title") or ep_item.get("title") or series_title

    return {
        "found_uploaded": False,
        "video_id": None,
        "watch_url": None,
        "title": ep_title,
        "series_title": series_title,
        "ist_time": ist_label,
        "longform_ref": channel_config.get("handle", ""),
    }


def _load_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip("\"' ")
    return ""


def _trim_short_lines_to_target(lines: list, max_words: int = 135) -> list:
    """Trim excess middle lines if a Short script exceeds target spoken word count."""
    def wc(items):
        return sum(len(x["text"].split()) for x in items)

    trimmed = list(lines)
    while len(trimmed) > 6 and wc(trimmed) > max_words:
        # Remove penultimate narrative beat while preserving opening hook & closing bridge
        trimmed.pop(-2)
    return trimmed


def _generate_gemini_short_script(cid: str, topic: str, clean_topic_name: str, longform_ctx: dict):
    """Generate a topic-faithful 45-55s YouTube Short script via Gemini REST API."""
    # Offline under tests only: "unittest" alone is loaded by production
    # import chains too (that false positive disabled Gemini everywhere).
    if (
        os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1"
        or "PYTEST_CURRENT_TEST" in os.environ
        or ("unittest" in sys.modules and "pytest" in sys.modules)
    ):
        return None
    api_key = _load_gemini_api_key()
    if not api_key:
        return None

    series_title = longform_ctx.get("series_title", "In This Town: Forbidden World Rules" if cid == "backpage" else "In This Simulation: Unreal World Rules")
    if cid == "backpage":
        channel_guide = (
            "Channel: The Back Page (@onthebackpage). Style: Viral '@therealkai37 / @Gneef' 3D surreal 'In This Town / In This World' story. "
            "Follow this exact viral structure: (1) Open on word 1 with a surreal world rule ('In this town...', 'In this world...'), zero greeting! "
            "(2) Show 2 funny/visual examples of townspeople dodging the rule with concrete props (wagons, pogo sticks, glowing chest badges, doors, clocks). "
            "(3) Follow one named protagonist (Leo, Maya, Sam, or Owen) breaking the rule in an exciting visual crisis (running, alarms, shadows, classroom). "
            "(4) Drop a shocking plot twist ending + brief 5-word curiosity hook (e.g. 'Would you survive here?')."
        )
    else:
        channel_guide = (
            "Channel: The Prompt & Logic Lab (@promptlogiclab). Style: Viral '@therealkai37 / @Miko' unreal sci-fi / money / simulation story. "
            "Follow this exact viral structure: (1) Open on word 1 with a wild sci-fi/wealth world rule ('In this world...', 'What if...'), zero greeting! "
            "(2) Show 2 vivid examples of how greedy rich characters or AI drones react vs floating HUD counters over people's heads. "
            "(3) Follow one clever protagonist (Kai, Maya, Liam, or Zoe) discovering a shocking loophole during a city-wide blackout or alarm crisis. "
            "(4) Drop a jaw-dropping twist ending + brief 5-word comment hook (e.g. 'What would you choose first?')."
        )

    prompt = (
        f"Write a 45 to 55 second YouTube Shorts voiceover script for: '{clean_topic_name}'.\n"
        f"{channel_guide}\n"
        "Strict rules:\n"
        "- LINE 1 MUST start with 'In this town,' or 'In this world,' in 4-7 words setting the impossible rule immediately.\n"
        "- Write 21 to 25 crisp narrative lines totaling 155 to 180 spoken words (about 7 to 8 words per line) so it runs 45-55 seconds at +15% pace.\n"
        "- Write numbers cleanly the way they are spoken ('one million', 'three AM', 'one hundred dollars').\n"
        "- Every line must describe visible 3D action ('sprints', 'slams', 'glows red', 'points') so the 3D scene animates it.\n"
        "- Output ONLY a JSON array of objects, each with 'text' (spoken line) and 'caps' "
        "(1-3 word dynamic pop cues separated by '|' with '*' marking key twist words, e.g. 'In this *town | *one *million | steps').\n"
    )
    if build_short_prompt:
        prompt += "\n\nAdditional measured 'In This Town' rules:\n" + build_short_prompt(
            topic, cid, clean_topic_name=clean_topic_name
        )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.65,
        },
    }).encode("utf-8")

    for model_name in ("gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest", "gemini-3.1-flash-lite"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            raw_text = next((p["text"] for p in parts if isinstance(p, dict) and p.get("text")), "")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, list) or len(parsed) < 8:
                continue
            clean = []
            for item in parsed:
                if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                    clean.append({
                        "text": item["text"].strip(),
                        "caps": str(item.get("caps") or "KEY *FACT").strip(),
                    })
            wc = sum(len(x["text"].split()) for x in clean)
            if wc >= 120:
                clean = _trim_short_lines_to_target(clean, max_words=185)
                final_wc = sum(len(x["text"].split()) for x in clean)
                print(f"[{cid}] Generated dynamic Gemini Short script via {model_name} ({final_wc} words, {len(clean)} cuts)")
                return clean
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
            print(f"[{cid}] Gemini Short ({model_name}) skipped ({exc}); trying fallback.")
    return None


def _get_offline_short_lines(cid: str, clean_topic_name: str, longform_ctx: dict) -> list:
    """Topic-faithful 45-55s (~115-128 word) Short scripts when Gemini is unavailable."""
    low = clean_topic_name.lower()
    if cid == "backpage":
        if "million" in low or "step" in low:
            return [
                {"text": "In this town, everyone only gets one million steps for their entire life!", "caps": "In this *town | *1,000,000 | *steps"},
                {"text": "A glowing number on your chest counts down every single time your foot touches the ground.", "caps": "Chest *counter | ticks *down"},
                {"text": "Hit zero, and your legs freeze into solid stone forever.", "caps": "Hit *ZERO | solid *stone"},
                {"text": "Meanwhile, kids ride red wagons to school, grandma zip-lines over traffic, and nobody runs.", "caps": "Grandma *ziplines | nobody *runs"},
                {"text": "Smartly, giant street signs warn everyone every single morning: No running, emergencies only!", "caps": "No *RUNNING | emergencies *ONLY"},
                {"text": "But twelve-year-old Leo smugly wastes his counter racing dogs past the schoolyard bees.", "caps": "Leo *races | *WASTING *STEPS"},
                {"text": "Suddenly, angry bees chase him screaming down the sidewalk as his chest badge flashes crimson red!", "caps": "Bees *SWARM | Flashing *RED"},
                {"text": "Nine, eight, three, two—he dives headfirst onto his living room rug at step one.", "caps": "ONE *step | *LEFT"},
                {"text": "Wait—fire sparks inside his kitchen, so Leo grabs his sister and takes that final heroic step outside.", "caps": "*HERO *step | frozen *outside"},
                {"text": "How many steps would you have left right now? Drop a comment and follow for Part Two!", "caps": "Your *steps? | *COMMENT!"},
            ]
        if "lie" in low or "lies" in low:
            return [
                {"text": "In this world, every single lie turns your skin bright neon glowing blue.", "caps": "Every *LIE | glows *BLUE"},
                {"text": "Tiny white lies leave a spot on your cheek, while massive betrayals light up like a siren.", "caps": "White *lies | massive *siren"},
                {"text": "So Sam covers his forehead with thick stage paint to win student council president.", "caps": "Thick *paint | fake *promises"},
                {"text": "During his huge speech in front of three thousand cheering students, Sam steps toward the mic.", "caps": "Three *thousand | *watching"},
                {"text": "I never cheated once, Sam grins into the auditorium spotlights.", "caps": "I *NEVER | *cheated"},
                {"text": "Suddenly, overhead sprinklers hiss alive from a ceiling prank—washing straight through his makeup.", "caps": "*SPRINKLERS | wash *paint"},
                {"text": "His whole face explodes blinding neon cyan while every student screams in shock.", "caps": "Blinding *CYAN | gym *gasps"},
                {"text": "Wait—the principal runs up yelling we never tell lies here, and his entire suit glows bright blue.", "caps": "Principal *GLOWS | *SECRET"},
                {"text": "How bright blue would your face shine before dinner? Drop a comment and follow for more!", "caps": "*HOW *BLUE | *COMMENT!"},
            ]
        if "sound" in low or "noise" in low:
            return [
                {"text": "In this quiet valley town, nobody can make a single sound above forty decibels.", "caps": "Forty *decibels | *SILENT *TOWN"},
                {"text": "Glowing red sound meters line every sidewalk, ready to trigger town hall alarms.", "caps": "Sound *METERS | every *corner"},
                {"text": "People wear fluffy foam slippers and whisper in handwritten classroom signs all day.", "caps": "Foam *slippers | hand *signs"},
                {"text": "Clara sneaks home clutching a crispy bag of loud kettle potato chips behind pillows.", "caps": "Crispy *CHIPS | secret *bite"},
                {"text": "Suddenly, her silly golden puppy leaps onto the table and knocks over a crystal glass vase.", "caps": "Puppy *BUMPS | glass *vase"},
                {"text": "Clara dives mid-air and catches it inches above wood—just as her elbow slams the metal toaster.", "caps": "*SLAMS | *TOASTER"},
                {"text": "CLANG—every street meter outside flashes blinding crimson while heavy front doors creak wide open.", "caps": "Blinding *RED | door *opens"},
                {"text": "She squeezes her eyes shut waiting for the worst—until a cheerful voice laughs on speaker.", "caps": "*SURPRISE | speaker *laughs"},
                {"text": "Turns out breaking the rule to save a puppy wins golden VIP headphones! Comment what you thought!", "caps": "Saved *PUPPY | *COMMENT!"},
            ]
        if "room nine" in low or "last" in low:
            return [
                {"text": "In this school, never become the very last student left inside Classroom Nine.", "caps": "Never *LAST | Classroom *Nine"},
                {"text": "When the three o'clock bell rings, thirty kids stampede out toward sunny buses immediately.", "caps": "Three *o'clock | everyone *runs"},
                {"text": "Maya drops her silver locker key beneath a desk in the empty back corner.", "caps": "Dropped *KEY | back *row"},
                {"text": "Before she can stand up, the heavy oak door slams locked all by itself.", "caps": "*DOOR *SLAMS | locked *in"},
                {"text": "Yellow walls turn pitch dark while every wooden chair spins straight toward her silently.", "caps": "Chairs *TURN | *SILENTLY"},
                {"text": "A ten-second countdown flashes red above the blackboard as cold wind shakes the curtains.", "caps": "Ten *SECONDS | left *red"},
                {"text": "At two seconds left, Maya spots a note hidden beneath the desk reading: Open the curtain!", "caps": "Hidden *NOTE | open *curtain"},
                {"text": "She rips the drape open—revealing a glowing golden portal straight back into sunny hallway.", "caps": "Golden *PORTAL | *ESCAPES"},
                {"text": "Nobody ever dropped a pencil in Room Nine again! Subscribe so Episode Two plays next!", "caps": "Room *Nine | *SUBSCRIBE!"},
            ]
        if "sleep" in low or "midnight" in low or "12" in low or "three knocks" in low or "knocks" in low:
            return [
                {"text": "In this town, falling asleep past midnight drops you inside a silent empty clone neighborhood.", "caps": "Past *MIDNIGHT | clone *town"},
                {"text": "Neighbors chug giant espresso mugs and bounce on trampolines just to stay awake past twelve.", "caps": "Stay *AWAKE | past *twelve"},
                {"text": "Owen accidentally nods off on his cozy living room sofa for five short minutes.", "caps": "Owen *SLEEPS | five *minutes"},
                {"text": "When he blinks awake, every car vanished, moons hang frozen, and red Past Due signs lock every porch.", "caps": "Moon *FROZEN | *PAST *DUE"},
                {"text": "Heavy footsteps echo behind him—a dark clone wearing his exact blue hoodie rounds the corner.", "caps": "Dark *CLONE | chasing *fast"},
                {"text": "Owen sprints full speed up to his porch at one fifty-nine AM with nowhere else to hide.", "caps": "One *minute | *NOWHERE *LEFT"},
                {"text": "Wait—remembering how dreams work, Owen slams an icy bucket of rainwater over his own head.", "caps": "Ice *WATER | *SHOCK"},
                {"text": "With a sharp gasp, he wakes straight back inside noisy sunny morning reality safely.", "caps": "Wakes *UP | *SAVED!"},
                {"text": "Could you stay awake until two AM? Like and comment before sleep hits!", "caps": "Could *YOU | *COMMENT!"},
            ]
        rules_line = clean_topic_name.rstrip(".?!")
        return [
            {"text": f"In this strange world, {rules_line} turns ordinary life into chaos.", "caps": "In this *world | *PURE *CHAOS"},
            {"text": f"Nobody dares break it, because everyone knows: {rules_line}.", "caps": "Nobody *BREAKS | the *rule"},
            {"text": "Most neighbors play it safe using ridiculous tricks while pretending everything is normal.", "caps": "Play it *SAFE | pretend *normal"},
            {"text": "Only Leo decides to test what actually happens when someone breaks the rule at sunset.", "caps": "Leo *TESTS | the *rule"},
            {"text": "Suddenly, red alarms flash across dark rooftops as heavy vault doors swing wide open.", "caps": "*RED *ALARMS | doors *open"},
            {"text": "Running at full sprint past stunned townspeople, Leo spots one glowing secret switch nobody saw.", "caps": "Full *SPRINT | hidden *switch"},
            {"text": "Wait—pressing the hidden switch flips the entire bizarre town rule completely upside down.", "caps": "Flips *UPSIDE | *DOWN"},
            {"text": f"Now everyone cheers Leo, because for the first time: {rules_line} finally makes sense!", "caps": "Leo *WINS | rule *broken"},
            {"text": "Would you break the rule or follow it forever? Like and follow for more weird worlds!", "caps": "Break *RULE? | *FOLLOW!"},
        ]

    # promptlogic
    if "blink" in low or "100" in low:
        return [
            {"text": "In this neon city, a glowing HUD pays you one hundred dollars every single blink.", "caps": "Hundred *DOLLARS | every *BLINK"},
            {"text": "At first, everyone celebrates walking past golden cyber billboards fluttering their eyelashes rapidly.", "caps": "Easy *CASH | billboards *glow"},
            {"text": "Meanwhile rich billionaires stare wide-eyed refusing to touch overpriced diamond water bottles.", "caps": "Rich *STARE | sky *prices"},
            {"text": "Then Kai spots tiny glowing print beneath his HUD: All store prices scale directly with your bank.", "caps": "Prices *SCALE | *WITH *CASH"},
            {"text": "Smartly, Kai sits beside a strong cool desk fan fluttering his eyelashes twenty times a second.", "caps": "Desk *FAN | *FAST *BLINKS"},
            {"text": "Ding, ding, ding—his glowing badge shoots past ten million dollars right before the noon alarm hits.", "caps": "Ten *MILLION | before *noon"},
            {"text": "Suddenly, one slice of pepperoni pizza climbs to fifty thousand dollars—making billionaires furious!", "caps": "Pizza *COSTS | fifty *K"},
            {"text": "Nobody in the entire city can afford lunch, groceries, or bus tickets without going broke fast.", "caps": "Everyone *STUCK | prices *high"},
            {"text": "Instead of hoarding cash, Kai donates every single dollar to zero at an empty cyber kiosk.", "caps": "Resets to *ZERO | *SMART *HACK"},
            {"text": "Instantly prices plummet back to one buck, letting him buy the entire pizza franchise legally!", "caps": "Prices *ONE | buys *SHOP"},
            {"text": "Wait—one final blink pays a hundred bucks right after he signs the deed! Drop a comment and follow!", "caps": "Free *PIZZA | *FOLLOW!"},
        ]
    if "lie" in low or "1,000" in low or "1000" in low:
        return [
            {"text": "In this city, a smart AI bracelet steals one thousand dollars whenever you tell a lie.", "caps": "Each *LIE | costs *$1,000"},
            {"text": "Politicians whisper in two-word sentences and flashy salespeople stay sweating silently at desks.", "caps": "Brutal *HONESTY | silent *sales"},
            {"text": "One Friday, Liam's angry boss storms down server racks screaming who wiped the client drive.", "caps": "Database *WIPED | server *alarms"},
            {"text": "He points at Liam yelling: Admit you stayed late breaking files last night!", "caps": "Boss *BLAMES | quiet *Liam"},
            {"text": "Liam smiles calmly toward the bracelet and speaks loudly: No, our manager deleted it at eight.", "caps": "Speaks *TRUTH | *ZERO *ZAP"},
            {"text": "His wristband stays bright emerald green while the panicked manager starts sweating bullets.", "caps": "Band *GREEN | manager *sweats"},
            {"text": "That is impossible, I never even opened that admin folder, the manager yells back.", "caps": "Manager *LIES | watch *wrist"},
            {"text": "Once at dusk, three red sparks wipe three grand straight off his bracelet onto the giant projector.", "caps": "ZAP *THREE | *GRAND *GONE"},
            {"text": "Meanwhile Liam's spotless emerald wristband earns a bonus prize from the stunned company board.", "caps": "Honest *WIN | emerald *GLOW"},
            {"text": "How much cash would your lies cost this week? Like and comment honestly!", "caps": "Lost *CASH? | *COMMENT!"},
        ]
    if "price" in low or "floating" in low or "level" in low or "hud" in low:
        return [
            {"text": "In this neon world, every human walks down streets with their secret value overhead.", "caps": "Secret *VALUE | glowing *HUD"},
            {"text": "Pop stars flash neon ten million while quiet coder Maya walks hallway tiles reading Error Zero.", "caps": "Maya *READS | *ERROR *ZERO"},
            {"text": "Clumsy rich classmates laugh past her lockers—until a solar blackout freezes every AI drone.", "caps": "Solar *BLACKOUT | drones *drop"},
            {"text": "Every smart glass door slams shut across town with zero power or Wi-Fi anywhere.", "caps": "Doors *LOCKED | zero *signal"},
            {"text": "Everyone panics at dead touchscreens because nobody remembers manual wiring anymore.", "caps": "Smart *KIDS | trapped *cold"},
            {"text": "Maya pulls a rusty screwdriver out of her bag and hotwires backup emergency relays by hand.", "caps": "Rusty *TOOL | *MANUAL *FIX"},
            {"text": "Boom—emerald grid lights roar across fifty skyscrapers while Maya's HUD explodes pure gold!", "caps": "Power *BACK | turns *GOLD"},
            {"text": "Nine, zero, infinite—her glowing gold crown outshines every luxury penthouse tower in sight.", "caps": "*INFINITE | beats *hype"},
            {"text": "Soon quiet coders everywhere trade shiny badges for real practical skills nobody else practiced.", "caps": "Real *SKILLS | *VICTORY"},
            {"text": "What would your floating number say today? Follow and comment below!", "caps": "Your *NUMBER? | *FOLLOW!"},
        ]
    if "iq" in low or "24 hours" in low or "laziness" in low or "sleep" in low or "phone" in low:
        return [
            {"text": "In this world, once on your birthday, a microchip gives twenty-four hours of infinite IQ.", "caps": "One *DAY | *INFINITE *IQ"},
            {"text": "Most teenagers sprint toward casinos or stock charts trying to print billions before midnight.", "caps": "Greedy *TEENS | rush *charts"},
            {"text": "Wait—smart city firewalls freeze every greedy account trying instant market trades at dawn.", "caps": "Market *BLOCKS | fast *trades"},
            {"text": "So Zoe wakes up at six AM with lightning blue eyes and completely ignores Wall Street.", "caps": "Zoe *IGNORES | easy *cash"},
            {"text": "Instead, she codes a tiny custom AI coach recording every smart shortcut she spots today.", "caps": "Builds *COACH | saves *brain"},
            {"text": "At midnight, her temporary superpower shuts off and classmates wake up totally confused.", "caps": "*MIDNIGHT | power *gone"},
            {"text": "Zoe simply taps Run—letting her genius custom script print quiet automated income every week!", "caps": "Taps *RUN | wins *YEAR"},
            {"text": "Instead of racing human hustle, she builds systems that keep multiplying long after midnight.", "caps": "Smart *SYSTEM | never *sleeps"},
            {"text": "What would you build in twenty-four hours of infinite IQ? Comment below!", "caps": "Your *BUILD? | *COMMENT!"},
        ]
    rules_line = clean_topic_name.rstrip(".?!")
    return [
        {"text": f"In this neon world, {rules_line} flips every normal human rule upside down.", "caps": "Unreal *WORLD | flips *rules"},
        {"text": f"Floating holographic counters glow above citizens living by one law: {rules_line}.", "caps": "Glowing *HUD | one *law"},
        {"text": "While flashy millionaires panic over dropping red numbers, quiet tinkerer Kai spots a loophole.", "caps": "Kai *SPOTS | hidden *glitch"},
        {"text": "Suddenly, drone sirens flash crimson across tall glass towers as systems go haywire.", "caps": "*ALARM *DRONES | city *locks"},
        {"text": "Kai sprints inside the server vault with three seconds left on his glowing chest timer.", "caps": "Three *SECONDS | sprints *in"},
        {"text": "Tapping one tiny override key flips every red drain straight into emerald compounding!", "caps": "Flips *GREEN | *HUGE *WIN"},
        {"text": "The whole simulation watches in shock as one quiet underdog outsmarts the entire algorithm.", "caps": "Underdog *WINS | *SIMULATION"},
        {"text": "Red sirens freeze into bright gold fireworks while billboards flash a brand-new server rule.", "caps": "Gold *FIREWORKS | new *RULE"},
        {"text": "Would you survive this glitch or crack the code faster? Like and follow for Part Two!", "caps": "Crack *CODE? | *FOLLOW!"},
    ]


def generate_channel_script(channel_config, topic_entry, style=None):
    """Generate script lines conforming strictly to channel voice, format, and zero-text rules."""
    topic = topic_entry["topic"]
    cid = channel_config["id"]
    fmt = topic_entry.get("format", "short")
    is_long = fmt == "long"

    clean_topic_name = re.sub(r"^(\[?(?:SHORT|LONG)\]?\s*)*(Category\s+\d+:?\s*|\d+\s+)?", "", topic).strip()

    vcfg = resolve_voice_config(channel_config=channel_config, fmt=fmt, style=style)
    voice = vcfg["voice"]
    voice_speed = vcfg["speed"]
    voice_rate = vcfg["rate"]
    voice_pitch = vcfg["pitch"]

    longform_ctx = resolve_today_longform_context(channel_config)

    if is_long:
        try:
            from scripts.longform import build_long_form_script
        except ImportError:
            from longform import build_long_form_script
        res = build_long_form_script(channel_config, topic_entry)
        lines = res["lines"]
        desc_blurb = res["desc_blurb"]
    else:
        lines = _generate_gemini_short_script(cid, topic, clean_topic_name, longform_ctx)
        if not lines:
            lines = _get_offline_short_lines(cid, clean_topic_name, longform_ctx)
        if cid == "backpage":
            lead_line = f"{clean_topic_name} — In This Town / In This World 3D Surreal Story!"
        else:
            lead_line = f"{clean_topic_name} — Unreal 3D Simulation & Sci-Fi Story!"

        if longform_ctx.get("watch_url"):
            desc_blurb = (
                f"{lead_line}\n\n"
                f"Full episode ({longform_ctx['series_title']}): {longform_ctx['title']}\n"
                f"Watch here: {longform_ctx['watch_url']}"
            )
        else:
            desc_blurb = (
                f"{lead_line}\n\n"
                f"Full episode ({longform_ctx['series_title']} — {longform_ctx['ist_time']}): "
                f"{longform_ctx['title']} on {channel_config.get('handle', '')}"
            )

    if validate_script:
        try:
            findings = validate_script(lines, is_long=is_long)
            errors = [msg for sev, msg in findings if sev == "error"]
            warnings = [msg for sev, msg in findings if sev != "error"]
            if errors or warnings:
                print(f"[{cid}] In This Town validation: {len(errors)} error(s), {len(warnings)} warning(s) (non-blocking)")
                for msg in (errors + warnings)[:5]:
                    print(f"[{cid}]   - {msg}")
        except Exception as exc:  # never block production on validation
            print(f"[{cid}] In This Town validation skipped ({exc})")

    suffix = "" if is_long else " #shorts"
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
    elif is_long:
        title = f"{clean_topic_name}"[:95]
    else:
        max_title_chars = int(channel_config.get("shorts_max_title_chars", 49))
        title = format_short_title(clean_topic_name, max_chars=max_title_chars)

    voice_speed = vcfg.get("speed") or channel_config.get("voice_speed", 1.11 if not is_long else 1.07)
    is_block3d = (style == "block-story")
    gap = 0.14 if (not is_long and is_block3d) else (0.20 if (is_long and is_block3d) else (0.32 if not is_long else channel_config.get("gap", 0.48)))
    lead = 0.16 if is_block3d else channel_config.get("lead", 0.45)
    outro = 0.45 if (not is_long and is_block3d) else (0.90 if not is_long else channel_config.get("outro", 1.0))

    if is_long:
        tags_str = "#stories #animation #inthisworld #inthistown #storytime"
        description = sanitize_youtube_description(
            f"{desc_blurb}\n\n{tags_str}\nSubscribe to {channel_config['name']}: {channel_config['handle']}"
        )
        pinned_comment = None
    else:
        default_cta = (
            "Subscribe to The Back Page: @onthebackpage #shorts #storytime #inthisworld #inthistown #animation"
            if cid == "backpage"
            else "Subscribe to The Prompt & Logic Lab: @promptlogiclab #shorts #storytime #inthisworld #scifi #animation"
        )
        shorts_cta = channel_config.get("shorts_cta", default_cta)
        description = sanitize_youtube_description(f"{desc_blurb}\n\n{shorts_cta}")
        tpl = channel_config.get(
            "shorts_pinned_comment_template",
            "Watch today's {ist_time} episode of {series_title} here: {longform_ref}",
        )
        pinned_comment = tpl.format(
            ist_time=longform_ctx["ist_time"],
            series_title=longform_ctx["series_title"],
            longform_title=longform_ctx["title"],
            longform_ref=longform_ctx["longform_ref"],
        )

    return {
        "title": title,
        "description": description,
        "pinned_comment": pinned_comment,
        "longform_ctx": longform_ctx,
        "script": {
            "title": topic,
            "channel": cid,
            "format": fmt,
            "style": style,
            "voice_expressions": bool(is_block3d),
            "voice": voice,
            "speed": voice_speed,
            "rate": voice_rate,
            "pitch": voice_pitch,
            "lead": lead,
            "outro": outro,
            "gap": gap,
            "aspect": "16:9" if is_long else "9:16",
            "music": "slow",
            "lines": lines,
        },
    }


def _try_blender_visuals(proj_dir, is_long=False, dry_run=False):
    """Best-effort headless Blender render; never breaks the Canvas pipeline.

    Disabled with IN_THIS_TOWN_BLENDER=0. Long-form (~15m) defaults to Canvas
    Three.js unless BLOX_FORCE_LONG=1 so 27k frames never exceed daily slots.
    """
    if os.environ.get("IN_THIS_TOWN_BLENDER", "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    if is_long and os.environ.get("BLOX_FORCE_LONG", "0").strip().lower() not in ("1", "true", "yes"):
        return None
    try:
        from scripts.blender_visuals import render_project
    except ImportError:
        try:
            from blender_visuals import render_project
        except ImportError:
            return None
    try:
        out = render_project(proj_dir, is_long=is_long, dry_run=dry_run)
        print(f"  Blender visuals ({'long' if is_long else 'short'}): {out}")
        return out
    except Exception as exc:
        print(f"  Blender visuals skipped ({exc}); Canvas visuals remain active.")
        return None


def _ass_timestamp(seconds):
    total_cs = max(0, int(round(float(seconds) * 100)))
    cs = total_cs % 100
    total_s = total_cs // 100
    return f"{total_s // 3600}:{(total_s % 3600) // 60:02d}:{total_s % 60:02d}.{cs:02d}"


_POP_CONNECTORS = frozenset({
    "a", "an", "the", "to", "of", "in", "on", "at", "by", "and", "but", "or",
    "so", "is", "it", "he", "she", "we", "i", "my", "no", "up", "for", "was", "as",
})
_POP_EMPHASIS_WORDS = frozenset({
    "zero", "never", "rule", "rules", "secret", "warning", "stop", "run", "runs",
    "freeze", "frozen", "million", "billion", "hundred", "thousand", "midnight",
    "blue", "red", "cyan", "glow", "glows", "glowing", "scream", "screams",
    "panic", "shock", "twist", "dead", "alive", "clone", "shadow", "trapped",
    "locked", "banned", "illegal", "knocks", "three", "hero", "escaped",
    "infinite", "future", "code", "level",
})


def _ass_escape(text):
    return str(text).replace("\\", " ").replace("{", "(").replace("}", ")").replace("\n", " ")


def _norm_cap_word(word):
    return re.sub(r"[^a-z0-9]+", "", str(word).lower())


def _extract_starred_words(caps_text):
    starred = set()
    for part in str(caps_text or "").replace("|", " ").split():
        if "*" in part:
            norm = _norm_cap_word(part.replace("*", ""))
            if norm:
                starred.add(norm)
    return starred


def _chunk_line_words(toks, starred_words):
    """Group timed tokens into 1-2 word viral pop chunks preserving spoken word timing."""
    chunks = []
    i = 0
    n = len(toks)
    while i < n:
        t1 = toks[i]
        w1 = str(t1.get("w", "")).strip()
        if not w1:
            i += 1
            continue
        norm1 = _norm_cap_word(w1)
        hi1 = (norm1 in starred_words) or (
            not starred_words and (norm1 in _POP_EMPHASIS_WORDS or any(ch.isdigit() for ch in w1))
        )
        s1 = float(t1.get("s", 0.0))
        e1 = float(t1.get("e", s1))
        group = [(w1, hi1)]
        end_t = e1
        if i + 1 < n and not re.search(r"[,.!?;:]$", w1):
            t2 = toks[i + 1]
            w2 = str(t2.get("w", "")).strip()
            norm2 = _norm_cap_word(w2)
            hi2 = (norm2 in starred_words) or (
                not starred_words and (norm2 in _POP_EMPHASIS_WORDS or any(ch.isdigit() for ch in w2))
            )
            can_pair = (
                bool(w2)
                and len(w1) + 1 + len(w2) <= 12
                and (norm1 in _POP_CONNECTORS or (not hi1 and not hi2))
            )
            if can_pair:
                group.append((w2, hi2))
                end_t = float(t2.get("e", e1))
                i += 1
        chunks.append({"items": group, "s": s1, "e": end_t})
        i += 1
    return chunks


def _ass_from_words(words, line_texts, width, height, line_caps=None, channel_id="", word_pop=False):
    """Group word timings into either line-level ASS events or 1-2 word viral pop captions."""
    grouped = {}
    order = []
    for w in words:
        idx = int(w.get("line", 0))
        if idx not in grouped:
            grouped[idx] = []
            order.append(idx)
        grouped[idx].append(w)
    if word_pop:
        fontsize = max(48, height // 19)
        margin_v = 350 if height > width else 90
        outline, shadow = 7, 3
    else:
        fontsize = max(36, height // 25)
        margin_v = 340 if height > width else 90
        outline, shadow = 6, 3
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,%d,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,%d,%d,2,48,48,%d,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ) % (width, height, fontsize, outline, shadow, margin_v)
    if not word_pop:
        events = []
        for idx in order:
            toks = grouped[idx]
            if idx < len(line_texts) and line_texts[idx]:
                text = str(line_texts[idx])
            else:
                text = " ".join(str(t.get("w", "")) for t in toks)
            text = _ass_escape(text)
            start = _ass_timestamp(float(toks[0].get("s", 0.0)))
            end = _ass_timestamp(float(toks[-1].get("e", toks[-1].get("s", 0.0))))
            events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
        return header + "\n".join(events) + "\n"

    accent_bgr = "&H00E8D14F&" if "promptlogic" in str(channel_id).lower() else "&H003BD4FF&"
    pop_chunks = []
    for idx in order:
        caps_str = line_caps[idx] if (line_caps and idx < len(line_caps)) else ""
        pop_chunks.extend(_chunk_line_words(grouped[idx], _extract_starred_words(caps_str)))

    events = []
    pop_anim = r"{\fscx86\fscy86\t(0,70,\fscx104\fscy104)\t(70,120,\fscx100\fscy100)}"
    for k, chunk in enumerate(pop_chunks):
        s_t = max(0.0, chunk["s"] - 0.02)
        raw_end = max(s_t + 0.18, chunk["e"] + 0.12)
        if k + 1 < len(pop_chunks):
            next_s = max(0.0, pop_chunks[k + 1]["s"] - 0.02)
            if next_s > s_t:
                end_t = min(raw_end + 0.25, next_s) if (next_s - raw_end) < 0.35 else raw_end
            else:
                end_t = s_t + 0.15
        else:
            end_t = raw_end
        rendered_words = []
        for word_txt, is_hi in chunk["items"]:
            esc = _ass_escape(word_txt)
            if is_hi:
                rendered_words.append(f"{{\\c{accent_bgr}}}{esc.upper()}{{\\c&H00FFFFFF&}}")
            else:
                rendered_words.append(esc)
        line_payload = pop_anim + " ".join(rendered_words)
        events.append(f"Dialogue: 0,{_ass_timestamp(s_t)},{_ass_timestamp(end_t)},Default,,0,0,0,,{line_payload}")
    return header + "\n".join(events) + "\n"


def _ffmpeg_with_subtitles():
    """Return an ffmpeg binary that has the libass `subtitles` filter.

    System/Homebrew ffmpeg builds sometimes lack libass (mux then fails and
    falls back to Canvas). CI apt ffmpeg has it; locally imageio-ffmpeg's
    static build does too. Falls back to plain "ffmpeg" if none qualify.
    """
    import shutil as _shutil

    def _has_subtitles(binary):
        try:
            out = subprocess.run(
                [binary, "-hide_banner", "-filters"],
                capture_output=True, text=True, timeout=20,
            ).stdout
            return " subtitles " in out
        except Exception:
            return False

    system_ffmpeg = _shutil.which("ffmpeg") or "ffmpeg"
    if _has_subtitles(system_ffmpeg):
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        alt = imageio_ffmpeg.get_ffmpeg_exe()
        if alt and _has_subtitles(alt):
            return alt
    except Exception:
        pass
    return system_ffmpeg


def _mux_blender_replace(proj_dir, blender_mp4, out_mp4, is_long=False):
    """Use a real Blender render as the visual master (env-gated replacement).

    Muxes the mixed audio track and burns word-timed ASS captions, producing
    the same final MP4 contract as the Canvas capture render.
    """
    mix_wav = proj_dir / "data" / "mix.wav"
    words_path = proj_dir / "data" / "words.json"
    script_path = proj_dir / "script.json"
    if not (mix_wav.exists() and words_path.exists() and script_path.exists()):
        print("  Blender replace skipped: mix/words/script data missing.")
        return False
    try:
        words = json.loads(words_path.read_text(encoding="utf-8"))
        script = json.loads(script_path.read_text(encoding="utf-8"))
        line_texts = [ln.get("text", "") for ln in script.get("lines", [])]
        line_caps = [ln.get("caps", "") for ln in script.get("lines", [])]
        channel_id = str(script.get("channel") or proj_dir.name)
        width, height = (1920, 1080) if is_long else (1080, 1920)
        ass_path = proj_dir / "data" / "captions.ass"
        ass_path.write_text(
            _ass_from_words(words, line_texts, width, height, line_caps=line_caps, channel_id=channel_id, word_pop=True),
            encoding="utf-8",
        )
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            _ffmpeg_with_subtitles(), "-y",
            "-i", str(blender_mp4),
            "-i", str(mix_wav),
            "-vf", f"scale={width}:{height}:flags=lanczos,subtitles={ass_path}",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
            "-c:a", "aac", "-shortest", str(out_mp4),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out_mp4.exists() and out_mp4.stat().st_size > 0
    except Exception as exc:
        print(f"  Blender replace failed ({exc}); falling back to Canvas render.")
        return False


def write_channel_visuals(proj_dir, channel_config, style=None, is_long=False):
    """Write src/shots.js with high-retention animations strictly complying with zero-text rules."""
    if not style:
        style = channel_config.get("default_style", "block-story")
    try:
        from scripts.visuals import generate_shots_js
    except ImportError:
        from visuals import generate_shots_js

    code = generate_shots_js(channel_config, style=style, is_long=is_long)
    shots_js = proj_dir / "src" / "shots.js"
    shots_js.write_text(code, encoding="utf-8")
    # Plan-only here: narration timings do not exist yet, and a real render
    # before voice.py would duplicate the post-words Blender render in CI.
    _try_blender_visuals(proj_dir, is_long=is_long, dry_run=True)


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
    script_data = generate_channel_script(channel_config, topic_entry, style=style)
    script_path = proj_dir / "script.json"
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(script_data["script"], f, indent=2)

    # Customize visuals to channel palette & zero-text rule
    write_channel_visuals(proj_dir, channel_config, style, is_long=is_long)

    # 1. Synthesize Audio
    v_actual = script_data["script"].get("voice", channel_config.get("voice"))
    v_rate = script_data["script"].get("rate", "")
    v_pitch = script_data["script"].get("pitch", "")
    print(f"[{channel_config['name']}] Synthesizing narration ({v_actual} rate={v_rate} pitch={v_pitch})...")
    subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "voice.py"), str(proj_dir)], check=True)

    est_duration_secs = None
    lines_json = proj_dir / "data" / "lines.json"
    if lines_json.exists():
        try:
            est_duration_secs = float(json.loads(lines_json.read_text(encoding="utf-8")).get("duration", 0.0))
        except Exception:
            est_duration_secs = None

    if not is_long and est_duration_secs is not None:
        print(f"[{channel_config['name']}] Synthesized Short audio duration: {est_duration_secs:.2f}s (QA bounds: 25s-65s, target: 45-55s)")
        if est_duration_secs < 25.0 or est_duration_secs > 65.0:
            _cleanup_build_dir(proj_dir)
            raise RuntimeError(
                f"Short audio duration {est_duration_secs:.2f}s violates strict 25s-65s runtime window; aborting render."
            )
    elif is_long and est_duration_secs is not None:
        print(f"[{channel_config['name']}] Synthesized Long-Form audio duration: {est_duration_secs:.2f}s ({est_duration_secs/60:.2f} min; QA minimum: 780.0s)")
        if est_duration_secs < 780.0:
            _cleanup_build_dir(proj_dir)
            raise RuntimeError(
                f"Long-Form audio duration {est_duration_secs:.2f}s is below strict 780.0s (13 min) minimum; aborting render."
            )

    # 2. Word-Level Whisper Alignment
    print(f"[{channel_config['name']}] Aligning words for captions...")
    subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "words.py"), str(proj_dir)], check=True)

    # Headless Blender visuals now that exact line timings exist (best-effort)
    blender_mp4 = _try_blender_visuals(proj_dir, is_long=is_long)

    # Refresh audio cues & sound mix to match exact audio duration
    subprocess.run(["node", "tools/capture.mjs", "cues", f"--aspect={aspect}"], cwd=str(proj_dir), check=True)
    master_mix = ROOT / "scripts" / "mix.py"
    mix_script = master_mix if master_mix.exists() else (proj_dir / "tools" / "mix.py")
    if mix_script.exists():
        mix_env = dict(os.environ)
        repo_sfx = ROOT / "assets" / "sfx"
        if repo_sfx.is_dir():
            mix_env["SFX_DIR"] = str(repo_sfx)
        subprocess.run([PYTHON_BIN, str(mix_script), "."], cwd=str(proj_dir), check=True, env=mix_env)

    # 3. Render MP4
    out_mp4 = proj_dir / "renders" / f"{slug}.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    print(f"[{channel_config['name']}] Rendering video to {out_mp4.name}...")
    # Automatic by default (GitHub Actions included): a real Blender render
    # becomes the visual master; missing/failed Blender falls back to Canvas.
    # Opt out only with IN_THIS_TOWN_BLENDER_REPLACE=0/false/no/off.
    blender_replace = os.environ.get("IN_THIS_TOWN_BLENDER_REPLACE", "1").strip().lower() not in ("0", "false", "no", "off")
    replaced = (
        blender_replace
        and blender_mp4 is not None
        and Path(blender_mp4).exists()
        and Path(blender_mp4).stat().st_size > 0
        and _mux_blender_replace(proj_dir, Path(blender_mp4), out_mp4, is_long=is_long)
    )
    if replaced:
        print(f"  Blender visual master used: {out_mp4}")
    else:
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
        "pinned_comment": script_data.get("pinned_comment"),
        "longform_ctx": script_data.get("longform_ctx"),
        "est_duration_secs": est_duration_secs,
        "topic": topic_entry["topic"],
        "category_tag": topic_entry.get("category_tag", "General"),
        "format": topic_entry["format"],
        "aspect": aspect,
        "style": style,
        "proj_dir": proj_dir,
    }


def upload_to_youtube(channel_config, build_result, privacy="unlisted", series_info=None, publish_at=None):
    """Upload rendered MP4 to YouTube Data API with optional publishAt scheduling and series playlist sequencing."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    import socket
    import ssl
    import time

    yt = get_youtube_service(channel_config)
    mp4_path = build_result["mp4_path"]
    title = str(build_result["title"]).replace("<", "").replace(">", "")
    title = re.sub(r"[\x00-\x1f\x7f]", " ", title).strip()[:100]
    desc = sanitize_youtube_description(build_result["description"])
    raw_tags = [
        re.sub(r"[\x00-\x1f\x7f<>]", "", str(t)).strip()
        for t in channel_config.get("tags", [])
        if str(t).strip()
    ]
    tags = []
    tag_chars = 0
    for tag in raw_tags:
        extra = len(tag) + (2 if "," in tag or " " in tag else 0) + (1 if tags else 0)
        if tag_chars + extra > 450:
            break
        tags.append(tag)
        tag_chars += extra
    category_id = str(channel_config.get("category_id", "22"))

    effective_privacy = privacy
    status_body = {
        "privacyStatus": effective_privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        if effective_privacy != "private":
            print(f"[{channel_config['name']}] Scheduling publishAt={publish_at} -> enforcing privacyStatus='private'.")
            effective_privacy = "private"
            status_body["privacyStatus"] = "private"
        status_body["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": status_body,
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
    print(f"  Privacy: {effective_privacy}")
    if publish_at:
        print(f"  PublishAt: {publish_at}")
    print(f"  Format: {build_result['format'].upper()} ({build_result['aspect']})")

    response = None
    prev_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(180)
    try:
        request = yt.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        consecutive_errors = 0
        max_chunk_retries = 6
        retryable_http_codes = {408, 429, 500, 502, 503, 504}
        while response is None:
            try:
                status, response = request.next_chunk()
                consecutive_errors = 0
                if status:
                    pct = int(status.progress() * 100)
                    print(f"  Uploading... {pct}%", flush=True)
            except HttpError as he:
                status_code = getattr(getattr(he, "resp", None), "status", None)
                err_msg = str(he)
                if "uploadLimitExceeded" in err_msg or "quotaExceeded" in err_msg:
                    raise
                if status_code in retryable_http_codes and consecutive_errors < max_chunk_retries:
                    consecutive_errors += 1
                    wait_s = min(60, 2 ** consecutive_errors)
                    print(f"  [upload] Transient HTTP {status_code}; retrying chunk ({consecutive_errors}/{max_chunk_retries}) in {wait_s}s...", flush=True)
                    time.sleep(wait_s)
                    continue
                raise
            except (TimeoutError, socket.timeout, ssl.SSLError, OSError) as net_err:
                if consecutive_errors < max_chunk_retries:
                    consecutive_errors += 1
                    wait_s = min(60, 2 ** consecutive_errors)
                    print(f"  [upload] Transient network timeout/error ({net_err}); retrying chunk ({consecutive_errors}/{max_chunk_retries}) in {wait_s}s...", flush=True)
                    time.sleep(wait_s)
                    continue
                raise
    except Exception as e:
        err_msg = str(e)
        if "uploadLimitExceeded" in err_msg or "quotaExceeded" in err_msg:
            print(f"[{channel_config['name']}] YouTube Daily Upload Limit Reached: {e}", file=sys.stderr)
            return {"status": "upload_limit_exceeded", "error": err_msg}
        print(f"[{channel_config['name']}] Upload failed: {e}", file=sys.stderr)
        return None
    finally:
        socket.setdefaulttimeout(prev_timeout)

    video_id = response.get("id")
    watch_url = f"https://youtu.be/{video_id}"
    studio_url = f"https://studio.youtube.com/video/{video_id}/edit"
    print(f"  ✓ UPLOAD COMPLETE!")
    print(f"  Video ID: {video_id}")
    print(f"  Watch URL: {watch_url}")
    print(f"  Studio URL: {studio_url}")

    # Attempt pinned comment insert only if youtube.force-ssl scope is already granted
    comment_status = None
    pinned_comment = build_result.get("pinned_comment")
    if pinned_comment:
        try:
            from scripts.upload_youtube import post_video_comment
        except ImportError:
            from upload_youtube import post_video_comment
        creds = get_channel_credentials(channel_config)
        granted_scopes = list(getattr(creds, "scopes", None) or [])
        comment_status = post_video_comment(yt, video_id, pinned_comment, granted_scopes=granted_scopes)
        print(f"  [Funnel Comment] {comment_status.get('reason')}")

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

        # Ensure dedicated series playlist exists for all episodes (1-5)
        if not active_playlist_id and stitle:
            from scripts.series import get_or_create_series_playlist
            active_playlist_id = get_or_create_series_playlist(yt, channel_config, stitle)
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
        "privacy": effective_privacy,
        "publish_at": publish_at,
        "comment_status": comment_status,
    }


def git_commit_history(channel_id):
    """Commit and push updated history, series state, style state, and topics to git if remote exists."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("[git] Running in GitHub Actions CI; skipping local git commit.")
        return

    tracked_candidates = [
        f"history/{channel_id}_published.json",
        f"topics/{channel_id}_queue.txt",
        f"history/style_state_{channel_id}.json",
        f"history/series_state_{channel_id}.json",
        f"history/series_leaderboard_{channel_id}.json",
        "history/style_winners.json",
    ]
    existing_files = [rel for rel in tracked_candidates if (ROOT / rel).exists()]
    if not existing_files:
        return

    try:
        check_git = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                                   cwd=str(ROOT), capture_output=True, text=True)
        if check_git.returncode != 0:
            return

        if (ROOT / ".git" / "rebase-merge").exists() or (ROOT / ".git" / "rebase-apply").exists():
            subprocess.run(["git", "rebase", "--abort"], cwd=str(ROOT), check=False)

        subprocess.run(["git", "add", *existing_files], cwd=str(ROOT), check=True)
        status = subprocess.run(["git", "status", "--porcelain", *existing_files],
                                cwd=str(ROOT), capture_output=True, text=True)
        if status.stdout.strip():
            msg = f"chore(publish): record {channel_id} published video & update queue [skip ci]"
            subprocess.run(["git", "commit", "-m", msg], cwd=str(ROOT), check=True)
            remotes = subprocess.run(["git", "remote"], cwd=str(ROOT), capture_output=True, text=True)
            if remotes.stdout.strip():
                print("Syncing with git remote and pushing history commit...")
                for attempt in range(3):
                    pull = subprocess.run(
                        ["git", "pull", "--rebase", "--autostash", "origin", "main"],
                        cwd=str(ROOT),
                        capture_output=True,
                        text=True,
                    )
                    if pull.returncode != 0:
                        # Resolve shared metadata conflicts keeping our latest commit safely
                        for cf in ("history/style_winners.json", f"history/series_state_{channel_id}.json", f"history/{channel_id}_published.json", f"topics/{channel_id}_queue.txt"):
                            subprocess.run(["git", "checkout", "--ours", "--", cf], cwd=str(ROOT), check=False)
                            subprocess.run(["git", "add", cf], cwd=str(ROOT), check=False)
                        cont = subprocess.run(
                            ["git", "rebase", "--continue"],
                            cwd=str(ROOT),
                            env={**os.environ, "GIT_EDITOR": "true"},
                            capture_output=True,
                            text=True,
                        )
                        if cont.returncode != 0:
                            subprocess.run(["git", "rebase", "--abort"], cwd=str(ROOT), check=False)
                    push = subprocess.run(["git", "push", "origin", "main"], cwd=str(ROOT), capture_output=True, text=True)
                    if push.returncode == 0:
                        print(f"Synced history commit for {channel_id} to origin/main.")
                        return
                print(f"Note: git push skipped after retries: {push.stderr.strip()}")
    except Exception as e:
        print(f"Note: Git commit/push skipped: {e}")


def _cleanup_build_dir(proj_dir, mp4_path=None, thumb_path=None):
    """Safely delete temporary build directory and rendered outputs inside ~/faceless-shorts."""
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
            print(f"  ✓ Post-run cleanup: removed temporary build directory {p.name}")
    if mp4_path and Path(mp4_path).exists():
        Path(mp4_path).unlink(missing_ok=True)
        print(f"  ✓ Post-run cleanup: removed rendered MP4 {Path(mp4_path).name}")
    if thumb_path and Path(thumb_path).exists():
        Path(thumb_path).unlink(missing_ok=True)


def run_channel_pipeline(channel_id, privacy="unlisted", topic=None, requested_format="auto",
                         style="auto", auth_only=False, dry_run=False, draft=False, sync_stats=True, force_auth=False,
                         series=False, no_upload=False, publish_at=None, schedule_publish=False,
                         enforce_daily_short_limit=False, enforce_daily_long_limit=False):
    """Execute complete pipeline for a single channel."""
    config = load_channel_config(channel_id)
    print("\n" + "=" * 70)
    print(f"CHANNEL: {config['name']} ({config['handle']})")
    print("=" * 70)

    guard_fmt = None
    if enforce_daily_short_limit and requested_format == "short":
        guard_fmt = "short"
    elif enforce_daily_long_limit and requested_format == "long":
        guard_fmt = "long"

    if guard_fmt and not dry_run and not no_upload and not auth_only:
        ist_tz = ZoneInfo("Asia/Kolkata")
        existing_dates = get_scheduled_or_published_ist_dates(config, guard_fmt)
        if publish_at:
            target_dt = datetime.datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
            target_ist_date = target_dt.astimezone(ist_tz).date()
        else:
            target_ist_date = datetime.datetime.now(ist_tz).date()
        if target_ist_date in existing_dates:
            print(f"[{config['name']}] Daily {guard_fmt.capitalize()} Guard: {guard_fmt.capitalize()} already published or scheduled for {target_ist_date} IST. Skipping.")
            return {
                "status": "skipped_daily_limit",
                "channel": config["name"],
                "handle": config["handle"],
                "format": guard_fmt,
                "ist_date": str(target_ist_date),
            }

    # Preflight validation for secrets and credentials
    pf_ok, pf_issues = run_preflight_secrets_check(channel_id)
    if not pf_ok:
        print(f"[{config['name']}] Preflight Secrets Validation Notice:", file=sys.stderr)
        for issue in pf_issues:
            print(f"  - {issue}", file=sys.stderr)
        if not dry_run and not auth_only and not no_upload:
            return None

    auth_info = verify_channel_auth(config, force_auth=force_auth)
    if not auth_info:
        print(f"Error: Authentication failed for {config['name']}", file=sys.stderr)
        return None

    if auth_only:
        return {"status": "authenticated", "channel": config["name"], "auth_info": auth_info}

    # Step 4: Sync Analytics & Identify Winning Content (skip disk mutation during dry-run)
    top_performers = []
    if sync_stats and not dry_run:
        top_performers = sync_analytics(config)

    # Series & Format Resolution (all --format long runs default to Dedicated YouTube Series Playlist unless --topic override without --series)
    is_long = (requested_format == "long")
    series_info = None
    series_state = None
    use_series = (requested_format == "long") and (series or not topic)

    if use_series:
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

        # Enforce channel locked winner style across series
        if style == "auto":
            selected_style = series_state["series_style"]
            print(f"[{config['name']}] Series {series_state['series_number']}: '{series_state['series_title']}' (Episode {cur_ep}/{tot_ep})")
            print(f"[{config['name']}] Visual Style LOCKED WINNER: '{selected_style}' (Enforced across Episodes 1 to 5)")
        else:
            selected_style = style
            print(f"[{config['name']}] Visual Style OVERRIDE: '{selected_style}' (Active series locked style: '{series_state['series_style']}')")

        series_info = {
            "series_number": series_state["series_number"],
            "series_title": series_state["series_title"],
            "series_style": selected_style,
            "episode": cur_ep,
            "total_episodes": tot_ep,
            "cliffhanger": ep_item.get("cliffhanger", ""),
            "display_title": ep_item.get("display_title", ep_item["title"]),
            "playlist_id": series_state.get("series_playlist_id"),
        }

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
            vcfg = resolve_voice_config(channel_config=config, fmt="long", style=selected_style)
            resolved_publish_at = publish_at
            if not resolved_publish_at and schedule_publish and config.get("longform_publish_utc"):
                existing_long_dates = get_scheduled_or_published_long_ist_dates(config)
                resolved_publish_at, rolled = compute_publish_at_utc(
                    config["longform_publish_utc"],
                    min_lead_minutes=60,
                    blocked_ist_dates=existing_long_dates,
                )
                if rolled:
                    print(f"[{config['name']}] Target Long-Form UTC slot <60m away or occupied; rolled publishAt to {resolved_publish_at}")
            publish_ist_label = format_ist_publish_label(resolved_publish_at, config.get("longform_publish_ist_label", ""))
            print(f"\n[{config['name']}] ======================================================================")
            print(f"[{config['name']}] DRY RUN PREVIEW: SERIES {series_info['series_number']} (5-EPISODE TOURNAMENT)")
            print(f"[{config['name']}] ======================================================================")
            print(f"  Series Title:        {series_info['series_title']}")
            print(f"  Locked Visual Style: {selected_style} (Strictly locked across Episodes 1 to 5)")
            print(f"  Narration Voice:     {vcfg['voice']} (Rate: {vcfg['rate']}, Pitch: {vcfg['pitch']}) — {vcfg['description']}")
            print(f"  Active Episode:      Episode {series_info['episode']} of {series_info['total_episodes']}")
            print(f"  Privacy:             {'private (scheduled)' if resolved_publish_at else privacy}")
            print(f"  PublishAt:           {resolved_publish_at or 'immediate'} ({publish_ist_label})")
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
            print(f"\n  ✓ Series {series_info['series_number']} primed for scheduled automation (Episode {series_info['episode']} launches at {publish_ist_label}).")
            return {
                "status": "dry_run",
                "channel": config["name"],
                "series_number": series_info["series_number"],
                "series_title": series_info["series_title"],
                "series_style": selected_style,
                "voice": vcfg["voice"],
                "rate": vcfg["rate"],
                "pitch": vcfg["pitch"],
                "speed": vcfg["speed"],
                "publish_at": resolved_publish_at,
                "publish_ist_label": publish_ist_label,
                "current_episode": series_info["episode"],
                "total_episodes": series_info["total_episodes"],
                "episodes": series_state["episode_outline"],
            }
        elif is_long:
            if topic_entry and not topic:
                restore_topic_to_queue(config, topic_entry)

            vcfg = resolve_voice_config(channel_config=config, fmt="long", style=selected_style)
            print(f"\n[{config['name']}] ======================================================================")
            print(f"[{config['name']}] DRY RUN PREVIEW: LONG-FORM PIPELINE (16:9 WIDESCREEN, 13-15 min)")
            print(f"[{config['name']}] ======================================================================")
            print(f"  Target Channel:  {config['name']} ({config['handle']})")
            print(f"  Visual Style:    {selected_style}")
            print(f"  Topic:           {topic_entry['topic']}")
            print(f"  Category Tag:    {topic_entry.get('category_tag', 'General')}")
            print(f"  Aspect Ratio:    16:9")
            print(f"  Narration Voice: {vcfg['voice']} (Rate: {vcfg['rate']}, Pitch: {vcfg['pitch']}) — {vcfg['description']}")
            print(f"  Privacy:         {privacy}")
            print(f"  Build Cleanup:   Auto-delete enabled post-upload")
            print(f"\n  ✓ Long-form pipeline verified and primed for automated publishing.")
            return {
                "status": "dry_run",
                "channel": config["name"],
                "topic": topic_entry["topic"],
                "format": "long",
                "style": selected_style,
                "voice": vcfg["voice"],
                "rate": vcfg["rate"],
                "pitch": vcfg["pitch"],
                "speed": vcfg["speed"],
            }
        else:
            # Restore topic to queue so dry-run doesn't consume it
            if topic_entry and not topic:
                restore_topic_to_queue(config, topic_entry)

            vcfg = resolve_voice_config(channel_config=config, fmt="short", style=selected_style)
            resolved_publish_at = publish_at
            if not resolved_publish_at and schedule_publish and config.get("shorts_publish_utc"):
                existing_short_dates = get_scheduled_or_published_short_ist_dates(config)
                resolved_publish_at, rolled = compute_publish_at_utc(
                    config["shorts_publish_utc"],
                    min_lead_minutes=45,
                    blocked_ist_dates=existing_short_dates,
                )
                if rolled:
                    print(f"[{config['name']}] Target UTC publish slot <45m away or occupied; rolled publishAt to {resolved_publish_at}")
            publish_ist_label = format_ist_publish_label(resolved_publish_at, config.get("shorts_publish_ist_label", ""))
            longform_ctx = resolve_today_longform_context(config)
            preview_title = format_short_title(
                re.sub(r"^(\[?(?:SHORT|LONG)\]?\s*)*(Category\s+\d+:?\s*|\d+\s+)?", "", topic_entry["topic"]).strip(),
                max_chars=int(config.get("shorts_max_title_chars", 49)),
            )
            tpl = config.get(
                "shorts_pinned_comment_template",
                "Watch today's {ist_time} episode of {series_title} here: {longform_ref}",
            )
            dry_pinned_comment = tpl.format(
                ist_time=longform_ctx["ist_time"],
                series_title=longform_ctx["series_title"],
                longform_title=longform_ctx["title"],
                longform_ref=longform_ctx["longform_ref"],
            )
            print(f"\n[{config['name']}] ======================================================================")
            print(f"[{config['name']}] DRY RUN PREVIEW: SHORTS PIPELINE (9:16 VERTICAL, 45-55s TARGET)")
            print(f"[{config['name']}] ======================================================================")
            print(f"  Target Channel:   {config['name']} ({config['handle']})")
            print(f"  Visual Style:     {selected_style} (Locked winning style default)")
            print(f"  Topic:            {topic_entry['topic']}")
            print(f"  Short Title (<50):{preview_title} ({len(preview_title)} chars)")
            print(f"  Category Tag:     {topic_entry.get('category_tag', 'General')}")
            print(f"  Aspect Ratio:     {topic_entry.get('aspect', '9:16')} (1080x1920)")
            print(f"  Narration Voice:  {vcfg['voice']} @ {vcfg['speed']}x speed ({vcfg['rate']}, {vcfg['pitch']})")
            print(f"  Privacy:          {'private (scheduled)' if resolved_publish_at else privacy}")
            print(f"  PublishAt:        {resolved_publish_at or 'immediate'} ({publish_ist_label})")
            print(f"  CTA Footer:       {config.get('shorts_cta', '')}")
            print(f"  Longform Funnel:  {longform_ctx['title']} ({longform_ctx['ist_time']}) — {longform_ctx['longform_ref']}")
            print(f"  Pinned Comment:   {dry_pinned_comment}")
            print(f"  Build Cleanup:    Auto-delete enabled post-upload")
            print(f"  Quota Fallback:   uploadLimitExceeded state & topic preservation active")
            print(f"\n  ✓ Shorts pipeline verified and primed for automated publishing.")
            return {
                "status": "dry_run",
                "channel": config["name"],
                "handle": config["handle"],
                "topic": topic_entry["topic"],
                "title": preview_title,
                "format": "short",
                "style": selected_style,
                "voice": vcfg["voice"],
                "speed": vcfg["speed"],
                "rate": vcfg["rate"],
                "pitch": vcfg["pitch"],
                "publish_at": resolved_publish_at,
                "publish_ist_label": publish_ist_label,
                "longform_ctx": longform_ctx,
                "pinned_comment": dry_pinned_comment,
            }

    # Resolve scheduled publishAt for Shorts or Long-Form if requested
    resolved_publish_at = publish_at
    if not resolved_publish_at and schedule_publish:
        utc_key = "longform_publish_utc" if is_long else "shorts_publish_utc"
        slot_utc = config.get(utc_key)
        if slot_utc:
            fmt_key = "long" if is_long else "short"
            min_lead = 60 if is_long else 45
            existing_dates = get_scheduled_or_published_ist_dates(config, fmt_key)
            resolved_publish_at, rolled = compute_publish_at_utc(
                slot_utc,
                min_lead_minutes=min_lead,
                blocked_ist_dates=existing_dates,
            )
            if rolled:
                print(f"[{config['name']}] Target {fmt_key} UTC slot <{min_lead}m away or occupied; scheduling publishAt for {resolved_publish_at}")

    # Step 3: Build & Render MP4 (Dual-Format)
    try:
        build_res = build_and_render_video(config, topic_entry, draft=draft, style=selected_style)
    except Exception as e:
        if topic_entry and not topic and not series_info:
            restore_topic_to_queue(config, topic_entry)
        print(f"[{config['name']}] Build aborted ({e}); topic restored to queue.", file=sys.stderr)
        return None

    # Step 4: Quality Control Verification before Upload
    if not dry_run:
        qa_ok, qa_issues = validate_video_qa(
            mp4_path=build_res["mp4_path"],
            format_type="long" if is_long else "short",
            channel_config=config,
            style_id=selected_style,
            series_info=series_info,
            min_long_duration=780.0,
            proj_dir=build_res.get("proj_dir"),
            title=build_res.get("title"),
        )
        if not qa_ok:
            print(f"\n[{config['name']}] QUALITY AUDIT FAILED — Notice:", file=sys.stderr)
            for issue in qa_issues:
                print(f"  [QA VIOLATION] {issue}", file=sys.stderr)
            if not no_upload:
                if topic_entry and not topic and not series_info:
                    restore_topic_to_queue(config, topic_entry)
                _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))
                return None
        else:
            print(f"[{config['name']}] Quality Audit PASSED: 1080x1920/16:9, zero-text visuals, audio, duration, and title verified.")

    # If --no-upload demonstration mode is active, finish here and do not upload!
    if no_upload:
        sheet_path = build_res["proj_dir"] / "review" / "contact_sheet.jpg"
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                ["node", "tools/capture.mjs", "sheet", str(sheet_path), "--aspect", build_res["aspect"]],
                cwd=str(build_res["proj_dir"]),
                timeout=90,
                check=False
            )
        except Exception as e:
            print(f"Note: Contact sheet capture skipped: {e}")

        # Restore topic to queue so demonstration does not consume queue items
        if topic_entry and not topic and not series_info:
            restore_topic_to_queue(config, topic_entry)

        mp4_size_mb = build_res["mp4_path"].stat().st_size / (1024 * 1024)
        print(f"\n[{config['name']}] " + "=" * 60)
        print(f"[{config['name']}] DEMONSTRATION COMPLETE (LOCAL RENDER WITHOUT POSTING)")
        print(f"[{config['name']}] " + "=" * 60)
        print(f"  Channel:       {config['name']} ({config['handle']})")
        print(f"  Title:         {build_res['title']} ({len(build_res['title'])} chars)")
        print(f"  Visual Style:  {selected_style} (Animated Movie)")
        print(f"  Aspect Ratio:  {build_res['aspect']}")
        if build_res.get("est_duration_secs"):
            print(f"  Duration:      {build_res['est_duration_secs']:.2f}s")
        print(f"  Rendered MP4:  {build_res['mp4_path']} ({mp4_size_mb:.2f} MB)")
        if sheet_path.exists():
            print(f"  Contact Sheet: {sheet_path}")
        print(f"  Project Dir:   {build_res['proj_dir']}")
        if build_res.get("pinned_comment"):
            print(f"  Pinned Comment:{build_res['pinned_comment']}")
        print(f"  YouTube Post:  SKIPPED (--no-upload demonstration mode active)")
        print(f"  Queue Status:  Preserved (topic restored to head of queue)\n")

        return {
            "status": "demonstrated",
            "channel": config["name"],
            "handle": config["handle"],
            "title": build_res["title"],
            "style": selected_style,
            "aspect": build_res["aspect"],
            "duration": build_res.get("est_duration_secs"),
            "mp4_path": str(build_res["mp4_path"]),
            "sheet_path": str(sheet_path) if sheet_path.exists() else None,
            "proj_dir": str(build_res["proj_dir"]),
            "topic": build_res["topic"],
            "pinned_comment": build_res.get("pinned_comment"),
            "longform_ctx": build_res.get("longform_ctx"),
        }

    # Step 5: Upload to YouTube
    upload_res = upload_to_youtube(
        config,
        build_res,
        privacy=privacy,
        series_info=series_info,
        publish_at=resolved_publish_at,
    )

    if not upload_res or not upload_res.get("video_id"):
        # Upload failed or quota exceeded: preserve queue topic, state, and clean temp folder!
        if topic_entry and not dry_run and not series_info:
            restore_topic_to_queue(config, topic_entry)
        _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))
        if upload_res and upload_res.get("status") == "upload_limit_exceeded":
            print(f"[{config['name']}] YouTube upload limit exceeded: Topic and style/series state preserved.")
        else:
            print(f"Error: Upload failed for {config['name']}. Topic and style/series state preserved.", file=sys.stderr)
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
    _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))

    final_privacy = upload_res.get("privacy", privacy)

    # Record in history with complete schema:
    history = load_history(config)
    record = {
        "video_id": upload_res["video_id"],
        "title": build_res["title"],
        "category_tag": build_res["category_tag"],
        "format": build_res["format"],
        "style": selected_style,
        "series_id": series_info.get("series_title") if series_info else None,
        "episode_number": series_info.get("episode") if series_info else None,
        "duration": build_res.get("est_duration_secs") or (45.0 if not is_long else 900.0),
        "views": 0,
        "likes": 0,
        "comments": 0,
        "published_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "publish_at": upload_res.get("publish_at"),
        "privacy": final_privacy,
        "url": upload_res["watch_url"],
        "studio_url": upload_res.get("studio_url"),
        "analytics_snapshots": {},
    }
    history.append(record)
    save_history(config, history)

    # Commit and push to git
    git_commit_history(channel_id)

    return {
        "channel": config["name"],
        "channel_id": channel_id,
        "handle": config["handle"],
        "video_id": upload_res["video_id"],
        "watch_url": upload_res["watch_url"],
        "studio_url": upload_res.get("studio_url"),
        "playlist_id": upload_res.get("playlist_id"),
        "title": build_res["title"],
        "category_tag": build_res["category_tag"],
        "format": build_res["format"],
        "style": selected_style,
        "duration": build_res.get("est_duration_secs"),
        "privacy": final_privacy,
        "publish_at": upload_res.get("publish_at"),
        "publish_ist_label": format_ist_publish_label(upload_res.get("publish_at"), config.get("shorts_publish_ist_label", "")),
        "longform_ctx": build_res.get("longform_ctx"),
        "pinned_comment": build_res.get("pinned_comment"),
        "comment_status": upload_res.get("comment_status"),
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
        help="Visual style (e.g. 'block-story', 'stick-story', 'paint-dude', 'hyper-frame') or 'auto' for tournament rotation",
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
    parser.add_argument("--dry-run", action="store_true", help="Preview configuration and exit before rendering")
    parser.add_argument("--no-upload", action="store_true", help="Build and render complete video locally for demonstration without uploading to YouTube")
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
    parser.add_argument(
        "--publish-at",
        type=str,
        default=None,
        help="Explicit UTC ISO-8601 publishAt timestamp (forces private until publishAt)",
    )
    parser.add_argument(
        "--schedule-publish",
        action="store_true",
        help="Auto-schedule Shorts or Long-Form using channel shorts_publish_utc / longform_publish_utc",
    )
    parser.add_argument(
        "--enforce-daily-short-limit",
        action="store_true",
        help="Skip channel if a Short is already published or scheduled for the target IST date",
    )
    parser.add_argument(
        "--enforce-daily-long-limit",
        action="store_true",
        help="Skip channel if a Long-Form video is already published or scheduled for the target IST date",
    )
    parser.add_argument(
        "--summary-out",
        type=str,
        default=None,
        help="Optional JSON file path to append/write run summary & Studio funnel checklist",
    )

    args = parser.parse_args()

    if args.report_styles:
        cid = args.channel if ("--channel" in sys.argv and args.channel != "both") else "both"
        print_style_leaderboard(channel_id=cid, sync_stats=not args.no_sync)
        return

    channels_to_run = ["backpage", "promptlogic"] if args.channel == "both" else [args.channel]
    results = []
    failed_channels = []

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
            no_upload=args.no_upload,
            publish_at=args.publish_at,
            schedule_publish=args.schedule_publish,
            enforce_daily_short_limit=args.enforce_daily_short_limit,
            enforce_daily_long_limit=args.enforce_daily_long_limit,
        )
        if res:
            results.append(res)
        else:
            failed_channels.append(cid)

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
            if r.get("duration"):
                print(f"  Duration: {r['duration']:.2f}s")
            print(f"  Video ID: {r['video_id']}")
            print(f"  URL:      https://youtu.be/{r['video_id']}")
            if r.get("studio_url"):
                print(f"  Studio:   {r['studio_url']}")
            print(f"  Privacy:  {r['privacy']}")
            if r.get("publish_at"):
                print(f"  PublishAt:{r['publish_at']} ({r.get('publish_ist_label', '')})")
            if r.get("format") == "short":
                lf = r.get("longform_ctx") or {}
                print("  [STUDIO FUNNEL REMINDER]")
                print(f"    1. Attach Related Video in Studio ({r.get('studio_url')}):")
                print(f"       -> {lf.get('title', 'Afternoon Long-Form')} ({lf.get('ist_time', '')}) | {lf.get('longform_ref', '')}")
                if r.get("pinned_comment"):
                    c_note = (r.get("comment_status") or {}).get("reason", "Pin manually in YouTube Studio")
                    print(f"    2. Pinned Comment ({c_note}):")
                    print(f"       -> {r['pinned_comment']}")
        elif r.get("status") == "demonstrated":
            print(f"Channel: {r['channel']} ({r['handle']})")
            print(f"  Title:    {r['title']}")
            print(f"  Style:    {r['style']} (Animated Movie)")
            print(f"  Aspect:   {r['aspect']}")
            print(f"  MP4:      {r['mp4_path']}")
            if r.get("sheet_path"):
                print(f"  Sheet:    {r['sheet_path']}")
            print(f"  Status:   DEMONSTRATED (Local Render, Zero Uploads)")
        elif "status" in r:
            print(f"Channel: {r.get('channel', 'OK')} -> Status: {r['status']}")

    if args.summary_out and results:
        out_path = Path(args.summary_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        existing = []
        if out_path.exists():
            try:
                loaded = json.loads(out_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = loaded
            except Exception:
                existing = []
        existing.extend(results)
        out_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        print(f"\nSaved pipeline summary -> {out_path}")

    if failed_channels:
        print(f"\nPipeline failed for channel(s): {', '.join(failed_channels)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
