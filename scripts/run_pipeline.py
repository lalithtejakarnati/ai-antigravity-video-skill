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

# Enhanced Style Registry, Experimentation, Quality Control, Storytelling, Cost, Job & Publishing Modules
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
    from scripts.story_bible import (
        get_or_create_story_bible,
        validate_continuity,
        record_episode_completion,
        derive_short_concept_from_bible,
    )
    from scripts.job_store import (
        create_or_resume_job,
        mark_stage_done,
        mark_job_failed,
    )
    from scripts.cost_tracker import (
        record_cost,
        check_budget_available,
        estimate_tts_cost_usd,
        estimate_youtube_quota,
    )
    from scripts.upload_youtube import (
        post_video_comment,
        check_duplicate_upload,
        record_upload_history,
        resolve_channel as uy_resolve_channel,
        resolve_made_for_kids,
        write_secure_file,
        is_headless_environment,
    )
    from scripts.publication_verifier import verify_due_publications
    from scripts.build_dashboard import build_dashboard
except ImportError:  # pragma: no cover - direct scripts/ execution
    from story_bible import (
        get_or_create_story_bible,
        validate_continuity,
        record_episode_completion,
        derive_short_concept_from_bible,
    )
    from job_store import (
        create_or_resume_job,
        mark_stage_done,
        mark_job_failed,
    )
    from cost_tracker import (
        record_cost,
        check_budget_available,
        estimate_tts_cost_usd,
        estimate_youtube_quota,
    )
    from upload_youtube import (
        post_video_comment,
        check_duplicate_upload,
        record_upload_history,
        resolve_channel as uy_resolve_channel,
        resolve_made_for_kids,
        write_secure_file,
        is_headless_environment,
    )
    from publication_verifier import verify_due_publications
    from build_dashboard import build_dashboard
try:
    from scripts import dialogue_engine, voice_registry
except ImportError:
    try:
        import dialogue_engine
        import voice_registry
    except ImportError:  # pragma: no cover
        dialogue_engine = None
        voice_registry = None
try:
    from scripts.voice import resolve_voice_config
except ImportError:
    from voice import resolve_voice_config
try:
    from scripts.in_this_town import (
        build_long_prompt,
        build_short_prompt,
        validate_script,
        validate_story_continuity_and_emotion,
    )
except ImportError:
    try:
        from in_this_town import (
            build_long_prompt,
            build_short_prompt,
            validate_script,
            validate_story_continuity_and_emotion,
        )
    except ImportError:  # pragma: no cover - module ships with the repo
        build_long_prompt = build_short_prompt = validate_script = validate_story_continuity_and_emotion = None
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
        raise FileNotFoundError(f"client_secrets.json not found at {CLIENT_SECRETS_FILE}")

    def _safe_rel(p: Path) -> str:
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            return str(p)

    creds = None
    if force:
        if token_file.exists():
            token_file.unlink()
        print(f"[{channel_config['name']}] Force re-auth requested. Removed {_safe_rel(token_file)}")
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
                print(f"Refresh failed ({e}).", file=sys.stderr)
                creds = None

        if not creds:
            if is_headless_environment():
                raise RuntimeError(
                    f"Headless environment cannot launch interactive OAuth for {channel_config['name']}; "
                    f"provision a valid refresh_token at {token_file}."
                )
            print(f"[{channel_config['name']}] Launching OAuth flow using {CLIENT_SECRETS_FILE.name}...")
            creds = run_oauth_flow(CLIENT_SECRETS_FILE, SCOPES)

        write_secure_file(token_file, creds.to_json(), mode=0o600)
        print(f"Saved OAuth token cleanly (0600) to {_safe_rel(token_file)}")

    return creds


def get_youtube_service(channel_config, force=False):
    """Construct an authenticated YouTube client for the channel."""
    from googleapiclient.discovery import build

    creds = get_channel_credentials(channel_config, force=force)
    return build("youtube", "v3", credentials=creds)


def verify_channel_auth(channel_config, force_auth=False):
    """Verify fail-closed that credentials connect to the exact configured Brand Channel."""
    from googleapiclient.errors import HttpError

    print(f"[{channel_config['name']}] Verifying YouTube authentication...")
    try:
        yt = get_youtube_service(channel_config, force=force_auth)
        res = yt.channels().list(mine=True, part="snippet,statistics").execute()
        items = res.get("items", [])
        if not items:
            print("Warning: Authenticated, but no channel found for this token.", file=sys.stderr)
            return None
        info = items[0]
        title = info["snippet"]["title"]
        cid = info["id"]
        custom_url = info["snippet"].get("customUrl", "")
        print(f"  ✓ Connected: {title} (ID: {cid}, Handle: {custom_url})")

        expected_cid = str(channel_config.get("channel_id") or "").strip()
        if expected_cid and cid != expected_cid:
            print(
                f"ERROR: Authenticated channel ID '{cid}' ({title}) does NOT match "
                f"configured channel_id '{expected_cid}' for {channel_config['name']}. Aborting fail-closed.",
                file=sys.stderr,
            )
            return None

        expected_handle = channel_config.get("handle", "").lower()
        if expected_handle and custom_url and expected_handle != custom_url.lower():
            print(f"  [Notice] Connected handle {custom_url} differs from configured handle ({expected_handle})")

        return {"title": title, "id": cid, "custom_url": custom_url}
    except (HttpError, Exception) as e:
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
        "[LONG] Category 4: In This Town, Every Promise Leaves A Visible Scar",
        "[LONG] Category 4: Floating Rules Hover Over Every Citizen At Noon",
        "[LONG] Category 4: Never Break The Cedar Creek Midnight Curfew",
        "[LONG] Category 4: What Lies Behind Locked Curtain Nine At Amber Plaza",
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
        "[LONG] Category 1: In This Simulation, Every Shortcut Breaks Tomorrow",
        "[LONG] Category 2: When Floating Price Tags Hover Over Every Choice",
        "[LONG] Category 1: The Night One Glitch Rewrote Every Civic Law",
        "[LONG] Category 2: Why Every Bank Balance Controls Physical Gravity",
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
            for m_name in ("gemini-3.1-flash-lite-preview", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash", "gemini-flash-lite-latest"):
                u = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent"
                req = urllib.request.Request(
                    u,
                    data=g_payload,
                    headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                    method="POST",
                )
                for attempt in range(2):
                    try:
                        with urllib.request.urlopen(req, timeout=45) as resp:
                            raw_d = json.loads(resp.read().decode("utf-8"))
                        usage = raw_d.get("usageMetadata") or {}
                        if usage:
                            try:
                                record_cost(
                                    channel_id=cid,
                                    provider="gemini",
                                    fmt="short",
                                    operation="topic_refill",
                                    model=m_name,
                                    input_tokens=int(usage.get("promptTokenCount", 0) or 0),
                                    output_tokens=int(usage.get("candidatesTokenCount", 0) or 0),
                                )
                            except Exception:
                                pass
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
                    except urllib.error.HTTPError as he:
                        if he.code in (429, 503) and attempt == 0:
                            time.sleep(2.0)
                            continue
                        break
                    except Exception:
                        break
                if added:
                    break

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

    # Pull top-performing analytics keywords to prioritize winning audience hooks
    top_hints = []
    for item in (top_performers or [])[:3]:
        if isinstance(item, dict) and item.get("title"):
            top_hints.append(str(item["title"]))
    insights_file = HISTORY_DIR / f"analytics_insights_{cid}.json"
    if insights_file.exists():
        try:
            ins = json.loads(insights_file.read_text(encoding="utf-8"))
            for row in (ins.get("top_videos") or [])[:2]:
                if isinstance(row, dict) and row.get("title"):
                    top_hints.append(str(row["title"]))
        except Exception:
            pass

    fmt = "short" if requested_format == "short" else ("long" if requested_format == "long" else "short")

    # Prefer Story Bible derived universe Short concept when available
    if fmt == "short":
        try:
            spin_off = derive_short_concept_from_bible(channel_config)
            spin_topic = str(spin_off.get("topic") or "").strip()
            if spin_topic and spin_topic.lower() not in [p.lower() for p in published_topics]:
                cat_tag = "Category 4" if cid == "backpage" else "Category 2"
                return {
                    "raw": f"[SHORT] {cat_tag}: {spin_topic}",
                    "topic": spin_topic,
                    "category_tag": cat_tag,
                    "format": "short",
                    "aspect": "9:16",
                    "bible_spin_off": spin_off,
                }
        except Exception:
            pass

    # Seed variations tailored to surreal storytelling universes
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


def _generate_gemini_short_script(
    cid: str,
    topic: str,
    clean_topic_name: str,
    longform_ctx: dict,
    bible: Optional[dict] = None,
):
    """Generate a topic-faithful 45-55s emotional YouTube Short script via Gemini REST API."""
    if (
        os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1"
        or "PYTEST_CURRENT_TEST" in os.environ
        or ("unittest" in sys.modules and "pytest" in sys.modules)
    ):
        return None
    api_key = _load_gemini_api_key()
    if not api_key:
        return None

    series_title = (bible or {}).get("series_title") or longform_ctx.get(
        "series_title",
        "In This Town: Forbidden World Rules" if cid == "backpage" else "In This Simulation: Unreal World Rules",
    )
    cast_names = [c.get("name", "") for c in (bible or {}).get("characters", []) if c.get("name")]
    cast_hint = f"Recurring series cast available: {', '.join(cast_names[:4])}. " if cast_names else ""
    rules_hint = ""
    if bible and bible.get("world_rules"):
        rules_hint = "World rule context (for universe continuity while remaining self-contained): " + "; ".join(
            str(r) for r in bible["world_rules"][:2]
        ) + ". "

    if cid == "backpage":
        channel_guide = (
            "Channel: The Back Page (@onthebackpage). Style: Surreal, emotionally gripping 'In This Town / In This World' 3D story. "
            f"{cast_hint}{rules_hint}"
            "Narrative requirements: (1) Open on word 1 with a surreal world rule ('In this town...', 'In this world...'), zero greeting! "
            "(2) Relatable character motivation and emotional stakes (curiosity, tension, warmth/humor, genuine conflict). "
            "(3) Natural action & dialogue moments anchored in a clean daylight/twilight setting. "
            "(4) Deliver a logical, memorable twist ending + brief comment hook."
        )
    else:
        channel_guide = (
            "Channel: The Prompt & Logic Lab (@promptlogiclab). Style: Colorful daylight sci-fi / money / simulation 3D story. "
            f"{cast_hint}{rules_hint}"
            "Narrative requirements: (1) Open on word 1 with an impossible system/simulation law ('In this world...', 'What if...'), zero greeting! "
            "(2) Show how people & clever underdogs react with genuine stakes, humor, and loyalty. "
            "(3) Visual problem-solving inside a bright lab/town world (no dark neon clichés). "
            "(4) Deliver a logical, emotionally satisfying twist ending + brief comment hook."
        )

    allowed_settings = "daylight_town, classroom_warm, bus_interior, twilight_plaza, lab_studio, home_living, park_path"
    allowed_emotions = "hook, curious, happy, tense, scared, sad, determined, smug, twist, triumph, warm, neutral"
    prompt = (
        f"Write a self-contained 45 to 55 second YouTube Shorts multi-character script for: '{clean_topic_name}' (Universe: '{series_title}').\n"
        f"{channel_guide}\n"
        "Strict rules:\n"
        "- Make it 100% understandable to someone who has never seen the long-form series.\n"
        "- LINE 1 MUST start with 'In this town,' or 'In this world,' in 4-7 words setting the rule immediately.\n"
        "- MULTI-CHARACTER DIALOGUE (>=70%): characters speak directly to each other using explicit 'speaker' character IDs (2-8 word punchy replies like 'Use your words.' / 'Breathe, kid.' / 'We've got you.'). Reserve 'narrator' strictly for line 1 hook and crisp 4-7 word transitions.\n"
        "- NO REPORTING TAGS: write ONLY spoken dialogue in 'text' (never 'Maya warns' or 'Owen whispers').\n"
        "- RAPID VISUAL CUTS (1.2-2.2s per beat): alternate 'shot' dynamically across 'establishing', 'closeup', 'over_shoulder', 'two_shot', and 'hero_pose' every line with vivid emotion transitions.\n"
        "- CONTEXTUAL ACTION CUES: weave physical actions (footsteps, door, notebook, clock, bell, chalk, keyboard, coins) for foley SFX.\n"
        "- Write 22 to 28 crisp fast-paced lines totaling 140 to 175 spoken words.\n"
        "- Write numbers cleanly the way they are spoken ('one million', 'three AM', 'one hundred dollars').\n"
        "- Avoid generic labels like 'Story 1' or 'Story 2' and avoid neon/cyberpunk aesthetics.\n"
        "- Return ONLY a JSON array of objects with keys:\n"
        "  'text': spoken line,\n"
        "  'caps': spoken subtitle pop chunks derived ONLY from words in 'text' (NEVER stage/setting tags like BUS_INTERIOR or character cues), formatted 'WORD | *WORD',\n"
        f"  'emotion': one of [{allowed_emotions}],\n"
        "  'speaker': character lowercase id (or 'narrator' strictly for hook/transition),\n"
        "  'line_type': 'dialogue'|'transition',\n"
        "  'cast': array of visible character ids,\n"
        f"  'setting': one of [{allowed_settings}],\n"
        "  'shot': 'establishing'|'medium'|'closeup'|'two_shot'|'hero_pose',\n"
        "  'tension': number 0.0 to 1.0,\n"
        "  'sfx': null|'whoosh'|'pop'|'tick'|'chime'|'alarm'|'subdrop'|'sparkle'|'bam',\n"
        "  'action_cue': optional SFX hint (footsteps/door/notebook/clock/bell/chalk/keyboard/coins).\n"
    )
    if build_short_prompt:
        prompt += "\n\nAdditional pacing guidance (keep 'caps' strictly spoken words from 'text', never scene/stage labels):\n" + build_short_prompt(
            topic, cid, clean_topic_name=clean_topic_name
        )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.65,
        },
    }).encode("utf-8")

    try:
        from scripts.longform import _enrich_script_lines
    except ImportError:
        from longform import _enrich_script_lines

    for model_name in ("gemini-3.1-flash-lite-preview", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash", "gemini-flash-lite-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=50) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                usage = data.get("usageMetadata") or {}
                if usage:
                    try:
                        record_cost(
                            channel_id=cid,
                            provider="gemini",
                            fmt="short",
                            series_id=series_title,
                            operation="short_script",
                            model=model_name,
                            input_tokens=int(usage.get("promptTokenCount", 0) or 0),
                            output_tokens=int(usage.get("candidatesTokenCount", 0) or 0),
                        )
                    except Exception:
                        pass
                parts = data["candidates"][0]["content"]["parts"]
                raw_text = next((p["text"] for p in parts if isinstance(p, dict) and p.get("text")), "")
                parsed = json.loads(raw_text)
                if not isinstance(parsed, list) or len(parsed) < 8:
                    break
                clean = []
                for item in parsed:
                    if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                        row = dict(item)
                        txt_s = item["text"].strip()
                        row["text"] = txt_s
                        raw_caps = str(item.get("caps") or "").strip()
                        txt_tokens = {re.sub(r"[^a-z0-9']+", "", w.lower()) for w in txt_s.split() if w.strip()}
                        cap_tokens = [re.sub(r"[^a-z0-9']+", "", w.lower().replace("*", "")) for w in re.split(r"[\s|]+", raw_caps) if w.strip()]
                        overlap = (sum(1 for t in cap_tokens if t in txt_tokens) / max(1, len(cap_tokens))) if cap_tokens else 0.0
                        if not raw_caps or "_" in raw_caps or overlap < 0.4:
                            words_sp = txt_s.split()
                            chunks_sp = []
                            for idx_w in range(0, len(words_sp), 2):
                                seg_w = words_sp[idx_w:idx_w + 2]
                                if idx_w == len(words_sp) - 1 or (idx_w == 2 and len(words_sp) > 3):
                                    seg_w = [w if w.startswith("*") else f"*{w}" for w in seg_w]
                                chunks_sp.append(" ".join(seg_w))
                            raw_caps = " | ".join(chunks_sp)
                        row["caps"] = raw_caps
                        clean.append(row)
                wc = sum(len(x["text"].split()) for x in clean)
                if wc >= 100:
                    clean = _trim_short_lines_to_target(clean, max_words=185)
                    if dialogue_engine is not None:
                        clean = dialogue_engine.promote_narrator_lines_to_dialogue(
                            clean, bible, target_min_dialogue_ratio=0.70
                        )
                    clean = _enrich_script_lines(clean, cid, bible=bible)
                    final_wc = sum(len(x["text"].split()) for x in clean)
                    print(f"[{cid}] Generated dynamic Gemini Short script via {model_name} ({final_wc} words, {len(clean)} cuts)")
                    return clean
                print(f"[{cid}] Gemini Short ({model_name}) returned only {wc} words (<100); trying next model.")
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 503) and attempt == 0:
                    time.sleep(2.0)
                    continue
                print(f"[{cid}] Gemini Short ({model_name}) HTTP {exc.code}; trying fallback.")
                break
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
                print(f"[{cid}] Gemini Short ({model_name}) skipped ({exc}); trying fallback.")
                break
    return None


def _get_offline_short_lines(cid: str, clean_topic_name: str, longform_ctx: dict) -> list:
    """Topic-faithful 45-55s (~120-145 word) multi-character interactive Short scripts."""
    low = clean_topic_name.lower()
    if cid == "backpage":
        if "million" in low or "step" in low:
            return [
                {"text": "In this town, you only get one million steps for life.", "caps": "One *MILLION | *STEPS", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "establishing", "tension": 0.45, "sfx": "whoosh"},
                {"text": "Look at my chest counter, Maya—every footstep drops another digit!", "caps": "CHEST *COUNTER | DROPS *DIGIT", "emotion": "curious", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.40, "sfx": "tick", "action_cue": "footsteps_stone"},
                {"text": "Then stop pacing on the sidewalk! Hit zero and your legs freeze solid.", "caps": "STOP *PACING | FREEZE *SOLID", "emotion": "tense", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "daylight_town", "shot": "closeup", "tension": 0.62, "sfx": None},
                {"text": "Wait—even Grandma zip-lines to the bakery while I ride this wagon.", "caps": "GRANDMA *ZIPLINES | RIDE *WAGON", "emotion": "happy", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "leo", "maya"], "setting": "park_path", "shot": "medium", "tension": 0.30, "sfx": "pop"},
                {"text": "Relax, Owen! Watch me race past the schoolyard bees before the bell rings.", "caps": "RACE *BEES | BEFORE *BELL", "emotion": "smug", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "owen"], "setting": "park_path", "shot": "medium", "tension": 0.50, "sfx": None, "action_cue": "bell_school"},
                {"text": "Leo, watch out—your chest badge is flashing crimson! You are down to nine!", "caps": "BADGE *CRIMSON | DOWN *NINE", "emotion": "scared", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "park_path", "shot": "closeup", "tension": 0.85, "sfx": "alarm"},
                {"text": "Eight, four, two—I dove through our front door at step one!", "caps": "ONE *STEP | *LEFT", "emotion": "scared", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "home_living", "shot": "closeup", "tension": 0.90, "sfx": "bam", "action_cue": "door_open_creak"},
                {"text": "Wait—smoke in the kitchen! Grab my hand, Leo, don't spend your last step!", "caps": "SMOKE *KITCHEN | LAST *STEP", "emotion": "tense", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "home_living", "shot": "two_shot", "tension": 0.94, "sfx": None},
                {"text": "I carried you safely outside on step zero—turns out saving family unlocks infinite steps!", "caps": "STEP *ZERO | *UNLOCKS", "emotion": "twist", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "hero_pose", "tension": 0.55, "sfx": "sparkle"},
                {"text": "How many steps would you save today? Tell us in the comments!", "caps": "HOW *MANY | *COMMENT", "emotion": "warm", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.25, "sfx": None},
            ]
        if "lie" in low or "lies" in low:
            return [
                {"text": "In this town, every lie turns your skin bright blue.", "caps": "EVERY *LIE | BRIGHT *BLUE", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["leo", "maya"], "setting": "classroom_warm", "shot": "establishing", "tension": 0.48, "sfx": "whoosh"},
                {"text": "Tiny white lies leave cheek spots, Maya—big ones flash like sirens!", "caps": "CHEEK *SPOTS | BIG *SIRENS", "emotion": "curious", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "classroom_warm", "shot": "two_shot", "tension": 0.45, "sfx": "pop"},
                {"text": "Then why is Councilman Caleb wearing thick stage paint before the town assembly?", "caps": "THICK *PAINT | TOWN *ASSEMBLY", "emotion": "tense", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "classroom_warm", "shot": "over_shoulder", "tension": 0.62, "sfx": None},
                {"text": "Citizens, I never altered a single coin in the public ledger!", "caps": "NEVER *ALTERED | SINGLE *COIN", "emotion": "smug", "speaker": "caleb", "line_type": "dialogue", "cast": ["caleb", "leo", "maya"], "setting": "twilight_plaza", "shot": "hero_pose", "tension": 0.70, "sfx": None, "action_cue": "coins_clink"},
                {"text": "Check the clocktower timer, Leo—the rain sprinklers trigger in three, two, one!", "caps": "CHECK *TIMER | *SPRINKLERS", "emotion": "determined", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.84, "sfx": "tick", "action_cue": "clock_tick_soft"},
                {"text": "Whoa—the water washed his makeup clean off! His whole face is glowing blue!", "caps": "WASHED *CLEAN | GLOWING *BLUE", "emotion": "twist", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "caleb", "maya"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.92, "sfx": "bam"},
                {"text": "Impossible! I tell the truth here—wait, why are my hands turning blue too?!", "caps": "TURNING *BLUE | *IMPOSSIBLE", "emotion": "scared", "speaker": "caleb", "line_type": "dialogue", "cast": ["caleb", "marta"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.88, "sfx": "alarm"},
                {"text": "Because chalk ledgers never lie, Councilman—actually, the truth bell just cleared everyone else.", "caps": "TRUTH *BELL | *CLEARED", "emotion": "triumph", "speaker": "marta", "line_type": "dialogue", "cast": ["marta", "maya", "leo"], "setting": "twilight_plaza", "shot": "two_shot", "tension": 0.40, "sfx": "chime", "action_cue": "bell_school"},
                {"text": "How blue would you glow this week? Comment below and follow!", "caps": "HOW *BLUE | *COMMENT", "emotion": "happy", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.25, "sfx": None},
            ]
        if "sound" in low or "noise" in low:
            return [
                {"text": "In this town, nobody may speak above forty decibels.", "caps": "FORTY *DECIBELS | SILENT *TOWN", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["maya", "owen"], "setting": "daylight_town", "shot": "establishing", "tension": 0.45, "sfx": "whoosh"},
                {"text": "Whisper gently, Owen—sound meters line every porch ready to trip the town alarm.", "caps": "WHISPER *GENTLY | SOUND *METERS", "emotion": "tense", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "owen"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.56, "sfx": None},
                {"text": "Check out my foam slippers and chalk slate! Zero noise all morning.", "caps": "FOAM *SLIPPERS | ZERO *NOISE", "emotion": "smug", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "maya"], "setting": "home_living", "shot": "medium", "tension": 0.34, "sfx": None, "action_cue": "chalk_write"},
                {"text": "Hold on—why did you bring crispy kettle chips inside the wooden kitchen?!", "caps": "CRISPY *CHIPS | WOODEN *KITCHEN", "emotion": "curious", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "owen", "maya"], "setting": "home_living", "shot": "two_shot", "tension": 0.52, "sfx": None, "action_cue": "paper_rustle"},
                {"text": "Watch out—the puppy just bumped the glass vase off the counter!", "caps": "PUPPY *BUMPS | GLASS *VASE", "emotion": "scared", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "home_living", "shot": "closeup", "tension": 0.86, "sfx": "alarm"},
                {"text": "Caught the vase—oh no, my elbow slammed the metal toaster!", "caps": "ELBOW *SLAMMED | *TOASTER", "emotion": "scared", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya", "owen"], "setting": "home_living", "shot": "closeup", "tension": 0.94, "sfx": "bam"},
                {"text": "Footsteps outside! Old Marta just opened our front door!", "caps": "MARTA *OPENED | FRONT *DOOR", "emotion": "tense", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "marta", "maya"], "setting": "home_living", "shot": "establishing", "tension": 0.80, "sfx": None, "action_cue": "door_open_creak"},
                {"text": "Actually, breaking silence to save a helpless puppy wins golden quiet passes!", "caps": "SAVED *PUPPY | GOLDEN *PASSES", "emotion": "twist", "speaker": "marta", "line_type": "dialogue", "cast": ["marta", "maya", "leo"], "setting": "home_living", "shot": "two_shot", "tension": 0.35, "sfx": "sparkle"},
                {"text": "Would you risk the alarm to save the puppy? Comment below!", "caps": "RISK *ALARM | *COMMENT", "emotion": "warm", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "home_living", "shot": "two_shot", "tension": 0.24, "sfx": None},
            ]
        if "room nine" in low or "last" in low:
            return [
                {"text": "In this school, never stay last inside Classroom Nine.", "caps": "NEVER *LAST | CLASSROOM *NINE", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["maya", "leo"], "setting": "classroom_warm", "shot": "establishing", "tension": 0.50, "sfx": "whoosh"},
                {"text": "The three o'clock bell just rang—grab your notebook and sprint, Maya!", "caps": "THREE *BELL | *SPRINT", "emotion": "tense", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "classroom_warm", "shot": "two_shot", "tension": 0.65, "sfx": None, "action_cue": "bell_school"},
                {"text": "Wait—I dropped my silver locker key beneath the back row desk!", "caps": "DROPPED *KEY | BACK *ROW", "emotion": "scared", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "classroom_warm", "shot": "closeup", "tension": 0.78, "sfx": "pop", "action_cue": "paper_rustle"},
                {"text": "Maya, watch out—the heavy oak door just slammed shut by itself!", "caps": "DOOR *SLAMS | LOCKED *IN", "emotion": "scared", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "classroom_warm", "shot": "closeup", "tension": 0.88, "sfx": "bam", "action_cue": "door_open_creak"},
                {"text": "Look at the blackboard—every chair turned toward me and a ten-second clock is ticking!", "caps": "CHAIRS *TURN | *TEN *SECONDS", "emotion": "scared", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "owen"], "setting": "classroom_warm", "shot": "closeup", "tension": 0.94, "sfx": "tick", "action_cue": "clock_tick_soft"},
                {"text": "Check under the chalk ledge, Maya—did Old Marta leave a note?", "caps": "CHALK *LEDGE | MARTA *NOTE", "emotion": "determined", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "maya"], "setting": "classroom_warm", "shot": "over_shoulder", "tension": 0.82, "sfx": None, "action_cue": "chalk_write"},
                {"text": "Got it! It says open the golden curtain—wait, it's a sunlit doorway straight into the hall!", "caps": "SUNLIT *DOORWAY | *ESCAPES", "emotion": "twist", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo", "owen"], "setting": "classroom_warm", "shot": "hero_pose", "tension": 0.48, "sfx": "sparkle"},
                {"text": "Good thing you caught that latch with two seconds left on my stopwatch!", "caps": "TWO *SECONDS | *STOPWATCH", "emotion": "warm", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.30, "sfx": "chime"},
                {"text": "Subscribe so Episode Two inside Room Nine plays next!", "caps": "ROOM *NINE | *SUBSCRIBE", "emotion": "happy", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.24, "sfx": None},
            ]
        if "sleep" in low or "midnight" in low or "12" in low or "three knocks" in low or "knocks" in low:
            return [
                {"text": "In this town, sleeping past midnight locks you inside empty streets.", "caps": "PAST *MIDNIGHT | EMPTY *STREETS", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["owen", "leo"], "setting": "twilight_plaza", "shot": "establishing", "tension": 0.50, "sfx": "whoosh"},
                {"text": "Stay awake, Owen! Drink another cocoa and keep your stopwatch ticking past twelve.", "caps": "STAY *AWAKE | PAST *TWELVE", "emotion": "tense", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "owen"], "setting": "home_living", "shot": "two_shot", "tension": 0.56, "sfx": "tick", "action_cue": "clock_tick_soft"},
                {"text": "I only closed my eyes for five minutes on the sofa—why did every car vanish?!", "caps": "EVERY *CAR | *VANISHED", "emotion": "scared", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "maya"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.78, "sfx": "subdrop"},
                {"text": "Wait—heavy footsteps behind you! Look out, a shadow in your exact hoodie is sprinting!", "caps": "HEAVY *FOOTSTEPS | *SPRINTING", "emotion": "scared", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "owen"], "setting": "twilight_plaza", "shot": "medium", "tension": 0.90, "sfx": "alarm", "action_cue": "footsteps_stone"},
                {"text": "I reached my porch door at one fifty-nine, Maya—and the latch is frozen solid!", "caps": "PORCH *DOOR | *FROZEN", "emotion": "scared", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "maya"], "setting": "home_living", "shot": "closeup", "tension": 0.94, "sfx": "bam", "action_cue": "door_open_creak"},
                {"text": "Remember how waking up works, Owen—splash that icy rainwater bucket right now!", "caps": "ICE *WATER | *RIGHT *NOW", "emotion": "determined", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "owen"], "setting": "home_living", "shot": "two_shot", "tension": 0.86, "sfx": "pop"},
                {"text": "Whoa—it worked! Actually, sunlight is pouring through the window and my notebook is back!", "caps": "SUNLIGHT *BACK | *SAVED", "emotion": "twist", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "leo", "maya"], "setting": "home_living", "shot": "hero_pose", "tension": 0.36, "sfx": "chime", "action_cue": "paper_rustle"},
                {"text": "Could you stay awake until two AM? Comment below and follow!", "caps": "STAY *AWAKE | *COMMENT", "emotion": "warm", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "owen"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.24, "sfx": None},
            ]
        rules_line = clean_topic_name.rstrip(".?!")
        return [
            {"text": f"In this town, {rules_line} changes everything you own.", "caps": "ONE *RULE | *CHANGES *ALL", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "hero_pose", "tension": 0.56, "sfx": "whoosh"},
            {"text": f"Maya, look at Cedar Street—nobody dares break {rules_line} before sunset!", "caps": "CEDAR *STREET | BEFORE *SUNSET", "emotion": "curious", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.52, "sfx": "tick", "action_cue": "paper_rustle"},
            {"text": "Wait—why is Councilman Caleb smiling behind that chalkboard? Check your compass!", "caps": "CALEB *SMILING | CHECK *COMPASS", "emotion": "tense", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "owen", "leo"], "setting": "daylight_town", "shot": "over_shoulder", "tension": 0.62, "sfx": None, "action_cue": "clock_tick_soft"},
            {"text": "Every shortcut in Owen's stopwatch ledger leads straight under the Amber Plaza Clocktower.", "caps": "STOPWATCH *LEDGER | *CLOCKTOWER", "emotion": "curious", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "leo", "maya"], "setting": "park_path", "shot": "medium", "tension": 0.60, "sfx": None, "action_cue": "footsteps_stone"},
            {"text": "Hold on—I am stepping across the chalk boundary right now while the bell rings!", "caps": "CHALK *BOUNDARY | *RIGHT *NOW", "emotion": "determined", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya"], "setting": "twilight_plaza", "shot": "hero_pose", "tension": 0.74, "sfx": "pop", "action_cue": "chalk_write"},
            {"text": "Wait—heavy vault doors just unlocked behind the fountain! Who is standing by the gate?", "caps": "VAULT *DOORS | *UNLOCKED", "emotion": "scared", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "leo", "maya"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.88, "sfx": "alarm", "action_cue": "door_open_creak"},
            {"text": "Nobody moves unless I sign the evening pass first, Leo!", "caps": "EVENING *PASS | *NOBODY *MOVES", "emotion": "smug", "speaker": "caleb", "line_type": "dialogue", "cast": ["caleb", "leo", "maya"], "setting": "twilight_plaza", "shot": "closeup", "tension": 0.90, "sfx": "bam"},
            {"text": "Look at the missing page Marta saved in my lantern case—this law was forged!", "caps": "MISSING *PAGE | *FORGED", "emotion": "determined", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "caleb", "leo"], "setting": "twilight_plaza", "shot": "two_shot", "tension": 0.86, "sfx": "chime", "action_cue": "paper_rustle"},
            {"text": "Wait—pulling that brass switch beside the chime reversed every penalty on the spot!", "caps": "BRASS *SWITCH | *REVERSED", "emotion": "twist", "speaker": "leo", "line_type": "dialogue", "cast": ["leo", "maya", "owen"], "setting": "daylight_town", "shot": "hero_pose", "tension": 0.50, "sfx": "sparkle", "action_cue": "bell_school"},
            {"text": "Every porch lantern just lit up warm gold across the whole neighborhood!", "caps": "WHOLE *NEIGHBORHOOD | *LIT *GOLD", "emotion": "triumph", "speaker": "owen", "line_type": "dialogue", "cast": ["owen", "leo", "maya"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.34, "sfx": "chime"},
            {"text": "Sometimes the bravest move in town is questioning an unfair rule together.", "caps": "QUESTION *UNFAIR | *TOGETHER", "emotion": "warm", "speaker": "marta", "line_type": "dialogue", "cast": ["marta", "leo", "maya"], "setting": "daylight_town", "shot": "medium", "tension": 0.28, "sfx": None},
            {"text": "Would you cross that chalk line or stay inside? Comment below!", "caps": "CROSS *LINE | *COMMENT", "emotion": "happy", "speaker": "maya", "line_type": "dialogue", "cast": ["maya", "leo"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.24, "sfx": None},
        ]

    # promptlogic (bright colorful daylight simulation — strictly zero neon)
    if "blink" in low or "100" in low:
        return [
            {"text": "In this world, every single blink pays one hundred dollars.", "caps": "HUNDRED *DOLLARS | EVERY *BLINK", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "establishing", "tension": 0.45, "sfx": "whoosh"},
            {"text": "Look at my coin balance climbing on the studio console, Zoe!", "caps": "COIN *BALANCE | *CLIMBING", "emotion": "happy", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.35, "sfx": "pop", "action_cue": "coins_clink"},
            {"text": "Hold on, Kai—read the fine print on your tablet: store prices scale with your bank!", "caps": "READ *PRINT | PRICES *SCALE", "emotion": "tense", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.60, "sfx": None, "action_cue": "keyboard_typing"},
            {"text": "Oops—I sat beside the desk fan blinking twenty times a second past ten million!", "caps": "DESK *FAN | TEN *MILLION", "emotion": "smug", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "kai", "zoe"], "setting": "lab_studio", "shot": "closeup", "tension": 0.72, "sfx": "tick"},
            {"text": "Great, Liam—now one slice of pizza costs fifty thousand dollars at lunch!", "caps": "PIZZA *COSTS | FIFTY *K", "emotion": "scared", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "liam"], "setting": "daylight_town", "shot": "closeup", "tension": 0.85, "sfx": "alarm"},
            {"text": "Watch this smart fix—I'm donating every single coin down to zero on the kiosk!", "caps": "DONATING *ALL | DOWN *ZERO", "emotion": "determined", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "daylight_town", "shot": "hero_pose", "tension": 0.76, "sfx": "chime", "action_cue": "coins_clink"},
            {"text": "Wait—prices instantly dropped back to one dollar, and one final blink just bought lunch!", "caps": "ONE *DOLLAR | BOUGHT *LUNCH", "emotion": "twist", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai", "liam"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.35, "sfx": "sparkle"},
            {"text": "What would you buy first before blinking? Comment below!", "caps": "BUY *FIRST | *COMMENT", "emotion": "warm", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.24, "sfx": None},
        ]
    if "lie" in low or "1,000" in low or "1000" in low:
        return [
            {"text": "In this world, a smart wristband charges one thousand dollars per lie.", "caps": "EACH *LIE | ONE *THOUSAND", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["liam", "zoe"], "setting": "lab_studio", "shot": "establishing", "tension": 0.48, "sfx": "whoosh"},
            {"text": "Nobody speaks above a whisper around Director Todd's office today, Liam.", "caps": "WHISPER *AROUND | TODD *OFFICE", "emotion": "tense", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "liam"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.54, "sfx": None},
            {"text": "Liam! Someone wiped the client keyboard log last night—admit you broke the server!", "caps": "WIPED *LOG | ADMIT *NOW", "emotion": "tense", "speaker": "todd", "line_type": "dialogue", "cast": ["todd", "liam", "zoe"], "setting": "lab_studio", "shot": "closeup", "tension": 0.80, "sfx": "bam", "action_cue": "keyboard_typing"},
            {"text": "No, sir—I locked the studio door at six, and our manager ran that script at eight.", "caps": "LOCKED *DOOR | MANAGER *SCRIPT", "emotion": "determined", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "todd"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.72, "sfx": None, "action_cue": "door_open_creak"},
            {"text": "Look, Liam's wristband stayed emerald green! Your turn, Director Todd.", "caps": "WRISTBAND *GREEN | YOUR *TURN", "emotion": "smug", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "todd", "liam"], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.84, "sfx": "pop"},
            {"text": "That is impossible—I never touched that admin folder once last night!", "caps": "NEVER *TOUCHED | ADMIN *FOLDER", "emotion": "scared", "speaker": "todd", "line_type": "dialogue", "cast": ["todd", "zoe"], "setting": "lab_studio", "shot": "closeup", "tension": 0.92, "sfx": "alarm"},
            {"text": "Whoa—three red sparks just drained three thousand coins straight into Liam's bonus ledger!", "caps": "THREE *SPARKS | BONUS *LEDGER", "emotion": "twist", "speaker": "nora", "line_type": "dialogue", "cast": ["nora", "liam", "zoe"], "setting": "lab_studio", "shot": "hero_pose", "tension": 0.42, "sfx": "sparkle", "action_cue": "coins_clink"},
            {"text": "How much would your lies cost this week? Comment honestly!", "caps": "COST *WEEK | *COMMENT", "emotion": "happy", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "zoe"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.24, "sfx": None},
        ]
    if "price" in low or "floating" in low or "level" in low or "hud" in low:
        return [
            {"text": "In this world, everyone carries their live skill score overhead.", "caps": "SKILL *SCORE | *OVERHEAD", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["kai", "zoe"], "setting": "classroom_warm", "shot": "establishing", "tension": 0.46, "sfx": "whoosh"},
            {"text": "Look at Todd's badge flashing ten thousand while mine just reads Error Zero!", "caps": "BADGE *FLASHING | ERROR *ZERO", "emotion": "sad", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "classroom_warm", "shot": "two_shot", "tension": 0.56, "sfx": "pop"},
            {"text": "Ignore his bragging, Zoe—wait, why did every daylight door lock and the school bell freeze?", "caps": "DOORS *LOCKED | BELL *FROZE", "emotion": "scared", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe", "todd"], "setting": "classroom_warm", "shot": "closeup", "tension": 0.84, "sfx": "alarm", "action_cue": "door_open_creak"},
            {"text": "Solar blackout! None of the automated touchscreens work without Wi-Fi!", "caps": "SOLAR *BLACKOUT | NO *TOUCHSCREENS", "emotion": "scared", "speaker": "todd", "line_type": "dialogue", "cast": ["todd", "zoe", "kai"], "setting": "lab_studio", "shot": "medium", "tension": 0.88, "sfx": None},
            {"text": "Step aside—I kept Nora's copper wiring notebook and a manual brass screwdriver right here.", "caps": "WIRING *NOTEBOOK | MANUAL *FIX", "emotion": "determined", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.78, "sfx": "tick", "action_cue": "paper_rustle"},
            {"text": "Listen to the keyboard relays click alive—actually, Error Zero meant unbreakable offline power!", "caps": "RELAYS *CLICK | *UNBREAKABLE", "emotion": "twist", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "hero_pose", "tension": 0.44, "sfx": "sparkle", "action_cue": "keyboard_typing"},
            {"text": "Real craft always beats hollow scoreboards when the lights go out, Zoe.", "caps": "REAL *CRAFT | BEATS *SCOREBOARDS", "emotion": "warm", "speaker": "nora", "line_type": "dialogue", "cast": ["nora", "zoe", "kai"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.28, "sfx": "chime"},
            {"text": "What skill would your badge show today? Comment below!", "caps": "YOUR *BADGE | *COMMENT", "emotion": "happy", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.22, "sfx": None},
        ]
    if "iq" in low or "24 hours" in low or "laziness" in low or "sleep" in low or "phone" in low:
        return [
            {"text": "In this world, your birthday unlocks twenty-four hours of genius IQ.", "caps": "TWENTY-FOUR *HOURS | GENIUS *IQ", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["zoe", "kai"], "setting": "lab_studio", "shot": "establishing", "tension": 0.45, "sfx": "whoosh"},
            {"text": "Zoe, everyone else sprinted toward stock tickers—why are you sitting at a quiet chalk desk?", "caps": "STOCK *TICKERS | CHALK *DESK", "emotion": "curious", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "classroom_warm", "shot": "two_shot", "tension": 0.50, "sfx": None, "action_cue": "chalk_write"},
            {"text": "Because city firewalls freeze greedy instant trades by noon, Kai! Check the clock.", "caps": "FIREWALLS *FREEZE | BY *NOON", "emotion": "smug", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "classroom_warm", "shot": "closeup", "tension": 0.65, "sfx": "tick", "action_cue": "clock_tick_soft"},
            {"text": "Wait—my account just got locked! Zoe, what are you typing on that studio keyboard?", "caps": "ACCOUNT *LOCKED | STUDIO *KEYBOARD", "emotion": "scared", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "zoe", "kai"], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.80, "sfx": "alarm", "action_cue": "keyboard_typing"},
            {"text": "I built an open coaching notebook so every smart shortcut stays saved after midnight.", "caps": "COACHING *NOTEBOOK | AFTER *MIDNIGHT", "emotion": "determined", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "liam", "kai"], "setting": "lab_studio", "shot": "hero_pose", "tension": 0.68, "sfx": "pop", "action_cue": "paper_rustle"},
            {"text": "Midnight bell just chimed—wait, your temporary IQ ended, yet our coin ledger keeps growing!", "caps": "MIDNIGHT *BELL | *GROWING", "emotion": "twist", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.38, "sfx": "sparkle", "action_cue": "bell_school"},
            {"text": "What would you build in twenty-four genius hours? Comment below!", "caps": "YOUR *BUILD | *COMMENT", "emotion": "warm", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.24, "sfx": None},
        ]
    rules_line = clean_topic_name.rstrip(".?!")
    return [
        {"text": f"In this world, {rules_line} controls everything.", "caps": "ONE *SYSTEM | *CONTROLS *ALL", "emotion": "hook", "speaker": "narrator", "line_type": "transition", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "hero_pose", "tension": 0.56, "sfx": "whoosh"},
        {"text": f"Zoe, check the studio ledger—everyone obeys {rules_line} without reading the rules!", "caps": "STUDIO *LEDGER | *READ *RULES", "emotion": "curious", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "lab_studio", "shot": "two_shot", "tension": 0.52, "sfx": "tick", "action_cue": "paper_rustle"},
        {"text": "Hold on, Kai—zoom into column four on your tablet! Director Todd hid a tiny loophole.", "caps": "TINY *LOOPHOLE | COLUMN *FOUR", "emotion": "tense", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai", "todd"], "setting": "lab_studio", "shot": "over_shoulder", "tension": 0.68, "sfx": None, "action_cue": "keyboard_typing"},
        {"text": "No intern touches the production server before my timer hits zero, understood?", "caps": "PRODUCTION *SERVER | *ZERO", "emotion": "smug", "speaker": "todd", "line_type": "dialogue", "cast": ["todd", "kai", "zoe"], "setting": "lab_studio", "shot": "closeup", "tension": 0.78, "sfx": "pop"},
        {"text": "Wait—ten seconds left on the hall clock, Kai! Tap the emerald override right now!", "caps": "TEN *SECONDS | EMERALD *OVERRIDE", "emotion": "scared", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "kai", "zoe"], "setting": "lab_studio", "shot": "closeup", "tension": 0.90, "sfx": "alarm", "action_cue": "clock_tick_soft"},
        {"text": "Look out—both studio doors just slammed shut and the lights flickered!", "caps": "DOORS *SLAMMED | *FLICKERED", "emotion": "scared", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai", "liam"], "setting": "lab_studio", "shot": "medium", "tension": 0.92, "sfx": "bam", "action_cue": "door_open_creak"},
        {"text": "Don't panic! Nora backed up every credit key inside this paper sketchbook yesterday.", "caps": "PAPER *SKETCHBOOK | *CREDIT *KEY", "emotion": "determined", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "classroom_warm", "shot": "hero_pose", "tension": 0.80, "sfx": None, "action_cue": "chalk_write"},
        {"text": "Entering the offline cipher—listen to the coin counters flipping green across campus!", "caps": "OFFLINE *CIPHER | *FLIPPING *GREEN", "emotion": "triumph", "speaker": "zoe", "line_type": "dialogue", "cast": ["zoe", "kai", "liam"], "setting": "daylight_town", "shot": "hero_pose", "tension": 0.54, "sfx": "chime", "action_cue": "coins_clink"},
        {"text": "Actually, Nora wrote that emergency key specifically for teammates who share the win!", "caps": "BUILT *FOR | *TEAMMATES", "emotion": "twist", "speaker": "nora", "line_type": "dialogue", "cast": ["nora", "kai", "zoe"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.36, "sfx": "sparkle"},
        {"text": "Even Director Todd had to clap when every balance turned fair before lunch.", "caps": "EVERY *BALANCE | TURNED *FAIR", "emotion": "happy", "speaker": "liam", "line_type": "dialogue", "cast": ["liam", "todd", "kai"], "setting": "park_path", "shot": "two_shot", "tension": 0.28, "sfx": None},
        {"text": "What loophole would YOU test first in this simulation? Comment below!", "caps": "YOUR *LOOPHOLE | *COMMENT", "emotion": "warm", "speaker": "kai", "line_type": "dialogue", "cast": ["kai", "zoe"], "setting": "daylight_town", "shot": "two_shot", "tension": 0.24, "sfx": None},
    ]


def generate_channel_script(channel_config, topic_entry, style=None, dry_run=False):
    """Generate script lines conforming strictly to channel voice, Story Bible continuity, and visual rules."""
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
    series_info = topic_entry.get("series_info")
    bible = topic_entry.get("story_bible")
    if bible is None:
        try:
            bible = get_or_create_story_bible(
                channel_config,
                series_info,
                history_dir=topic_entry.get("story_bible_dir"),
            )
        except Exception:
            bible = None

    series_id = str((bible or {}).get("series_id") or (series_info or {}).get("series_title") or f"{cid}_series")
    voice_map: dict = {}
    if voice_registry is not None:
        try:
            reg_dir = Path(topic_entry["story_bible_dir"]) if topic_entry.get("story_bible_dir") else HISTORY_DIR
            voice_map = voice_registry.assign_cast_voices(
                cid,
                series_id,
                bible,
                preferred_providers=channel_config.get("tts_provider_priority"),
                db_path=reg_dir / "voice_registry.db",
                json_path=reg_dir / "voice_registry.json",
                allow_network=(not dry_run),
            )
        except Exception:
            voice_map = {}

    if isinstance(bible, dict):
        existing_va = bible.get("voice_assignments") or {}
        if isinstance(existing_va, dict) and existing_va:
            for k, v in existing_va.items():
                if isinstance(v, dict) and v.get("provider_voice_id"):
                    voice_map[k] = dict(v)
        if voice_map:
            bible["voice_assignments"] = voice_map
            for ch in bible.get("characters") or []:
                if isinstance(ch, dict) and ch.get("id"):
                    ch_id = str(ch["id"]).strip().lower()
                    rec = voice_map.get(ch_id)
                    if isinstance(rec, dict) and not ch.get("voice_profile"):
                        ch["voice_profile"] = {
                            "provider": rec.get("provider", "edge_tts"),
                            "provider_voice_id": rec.get("provider_voice_id", ""),
                            "gender": rec.get("gender", ch.get("gender", "male")),
                            "age_group": rec.get("age_group", ch.get("age_group", "adult")),
                            "accent": rec.get("accent", "en-US"),
                            "fallback_voice_id": rec.get("fallback_voice_id", ""),
                            "kokoro_fallback_voice": rec.get("kokoro_fallback_voice", ""),
                        }

    token_usage = {}
    continuity_result = None
    is_analytical = False

    if is_long:
        try:
            from scripts.longform import build_long_form_script
        except ImportError:
            from longform import build_long_form_script
        res = build_long_form_script(channel_config, topic_entry)
        lines = res["lines"]
        desc_blurb = res["desc_blurb"]
        token_usage = res.get("token_usage") or {}
        is_analytical = bool(res.get("is_analytical", False))
        if res.get("story_bible"):
            bible = res["story_bible"]
        continuity_result = res.get("continuity")
        if token_usage and (
            token_usage.get("prompt_tokens")
            or token_usage.get("candidates_tokens")
            or token_usage.get("input_tokens")
            or token_usage.get("output_tokens")
        ):
            try:
                models_used = token_usage.get("models") or []
                model_label = str(
                    token_usage.get("model")
                    or (models_used[0] if models_used else "gemini-3.1-flash-lite-preview")
                )
                record_cost(
                    channel_id=cid,
                    provider="gemini",
                    fmt="long",
                    series_id=str((series_info or {}).get("series_title") or ""),
                    episode=int((series_info or {}).get("episode") or 0),
                    operation="longform_script",
                    model=model_label,
                    input_tokens=int(token_usage.get("prompt_tokens") or token_usage.get("input_tokens") or 0),
                    output_tokens=int(token_usage.get("candidates_tokens") or token_usage.get("output_tokens") or 0),
                )
            except Exception:
                pass
    else:
        lines = _generate_gemini_short_script(cid, topic, clean_topic_name, longform_ctx, bible=bible)
        if not lines:
            lines = _get_offline_short_lines(cid, clean_topic_name, longform_ctx)
        try:
            from scripts.longform import _enrich_script_lines
        except ImportError:
            from longform import _enrich_script_lines
        lines = _enrich_script_lines(lines, cid, bible=bible)
        if cid == "backpage":
            lead_line = f"{clean_topic_name} — In This Town 3D Surreal Story!"
        else:
            lead_line = f"{clean_topic_name} — Unreal 3D Simulation Story!"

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

    if dialogue_engine is not None and lines:
        if not is_analytical:
            lines = dialogue_engine.promote_narrator_lines_to_dialogue(
                lines, bible, target_min_dialogue_ratio=0.70
            )
        structured_lines, _scenes = dialogue_engine.structure_script_dialogue(
            lines,
            bible,
            voice_assignments=voice_map,
            default_setting="daylight_town" if cid == "backpage" else "lab_studio",
        )
        lines = [
            {
                **orig,
                **dl.to_script_dict(),
                "sfx": orig.get("sfx") if "sfx" in orig else dl.sfx_cue,
            }
            for orig, dl in zip(lines, structured_lines)
        ]

    if validate_script:
        try:
            findings = validate_script(lines, is_long=is_long)
            errors = [msg for sev, msg in findings if sev == "error"]
            warnings = [msg for sev, msg in findings if sev != "error"]
            if errors or warnings:
                print(f"[{cid}] Script validation: {len(errors)} error(s), {len(warnings)} warning(s)")
                for msg in (errors + warnings)[:5]:
                    print(f"[{cid}]   - {msg}")
        except Exception as exc:
            print(f"[{cid}] Script validation skipped ({exc})")

    if series_info:
        try:
            from scripts.series import format_series_video_title, _clean_episode_title
        except ImportError:
            from series import format_series_video_title, _clean_episode_title
        series_t = series_info.get("series_title", "Web Series")
        display_t = _clean_episode_title(series_info.get("display_title", topic), series_t)
        ep_n = series_info.get("episode", 1)
        tot_n = series_info.get("total_episodes", 5)
        title = format_series_video_title(display_t, series_t, ep_n, tot_n)
    elif is_long:
        title = f"{clean_topic_name}"[:95]
    else:
        max_title_chars = int(channel_config.get("shorts_max_title_chars", 49))
        title = format_short_title(clean_topic_name, max_chars=max_title_chars)

    if bible and not continuity_result:
        try:
            ep_for_check = int((series_info or {}).get("episode") or 1)
            continuity_result = validate_continuity(bible, lines, ep_for_check, title)
        except Exception:
            continuity_result = None

    if validate_story_continuity_and_emotion:
        try:
            ce_findings = validate_story_continuity_and_emotion(lines, series_bible=bible, is_long=is_long)
            ce_errs = [msg for sev, msg in ce_findings if sev == "error"]
            if ce_errs and continuity_result is not None:
                continuity_result.setdefault("warnings", []).extend(ce_errs)
        except Exception:
            pass

    voice_speed = vcfg.get("speed") or channel_config.get("voice_speed", 1.06 if not is_long else 1.03)
    is_block3d = (style == "block-story")
    gap = 0.08 if (not is_long and is_block3d) else (0.12 if (is_long and is_block3d) else (0.20 if not is_long else channel_config.get("gap", 0.25)))
    lead = 0.10 if is_block3d else channel_config.get("lead", 0.20)
    outro = 0.35 if (not is_long and is_block3d) else (0.55 if not is_long else channel_config.get("outro", 0.65))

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

    default_fps = 15 if (is_long and os.environ.get("GITHUB_ACTIONS") == "true") else 24
    render_fps = int(os.environ.get("FPS") or default_fps)

    script_payload = {
        "title": topic,
        "display_title": title,
        "channel": cid,
        "format": fmt,
        "style": style,
        "fps": render_fps,
        "voice_expressions": bool(is_block3d),
        "voice_mode": channel_config.get("voice_mode", "multi_character"),
        "tts_provider_priority": list(
            channel_config.get("tts_provider_priority")
            or ["gemini_tts", "edge_tts", "elevenlabs", "google_cloud_tts", "kokoro"]
        ),
        "narrator_policy": channel_config.get("narrator_policy", "transition_only"),
        "character_voices": voice_map,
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
    }
    if series_info:
        script_payload["episode"] = int(series_info.get("episode", 1))
        script_payload["total_episodes"] = int(series_info.get("total_episodes", 5))
        script_payload["series_title"] = series_info.get("series_title")
        script_payload["series_number"] = series_info.get("series_number")
    if bible:
        def _char_payload(c: dict) -> dict:
            ch_id = str(c.get("id") or "hero").strip().lower()
            vp = c.get("voice_profile")
            if not vp and isinstance(voice_map.get(ch_id), dict):
                rec = voice_map[ch_id]
                vp = {
                    "provider": rec.get("provider", "edge_tts"),
                    "provider_voice_id": rec.get("provider_voice_id", ""),
                    "gender": rec.get("gender", c.get("gender", "male")),
                    "age_group": rec.get("age_group", c.get("age_group", "adult")),
                    "accent": rec.get("accent", "en-US"),
                    "fallback_voice_id": rec.get("fallback_voice_id", ""),
                    "kokoro_fallback_voice": rec.get("kokoro_fallback_voice", ""),
                }
            entry = {
                "id": c.get("id", "hero"),
                "name": c.get("name", "Hero"),
                **(c.get("appearance") or {}),
            }
            if c.get("gender"):
                entry["gender"] = c["gender"]
            if c.get("age_group"):
                entry["age_group"] = c["age_group"]
            if vp:
                entry["voice_profile"] = vp
            return entry

        script_payload["story_bible"] = {
            "title": bible.get("series_title"),
            "setting": (bible.get("world_rules") or ["daylight_town"])[0],
            "world_rules": bible.get("world_rules", []),
            "characters": {
                c.get("id", "hero"): _char_payload(c)
                for c in (bible.get("characters") or [])
                if isinstance(c, dict)
            },
        }

    return {
        "title": title,
        "description": description,
        "pinned_comment": pinned_comment,
        "longform_ctx": longform_ctx,
        "story_bible": bible,
        "continuity_result": continuity_result,
        "token_usage": token_usage,
        "lines": lines,
        "script": script_payload,
    }


def _try_blender_visuals(proj_dir, is_long=False, dry_run=False):
    """Best-effort headless Blender render; never breaks the Canvas pipeline.

    Three.js block-story is the unified primary renderer (default IN_THIS_TOWN_BLENDER=0);
    enable legacy Blender path explicitly with IN_THIS_TOWN_BLENDER=1.
    """
    if os.environ.get("IN_THIS_TOWN_BLENDER", "0").strip().lower() in ("0", "false", "no", "off"):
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


def generate_thumbnail(
    mp4_path,
    thumb_path,
    *,
    proj_dir=None,
    aspect="16:9",
    episode=None,
    thumb_title=None,
    style="block-story",
):
    """Render dedicated Remotion key-art thumbnail still (fallback to FFmpeg keyframe for legacy styles)."""
    thumb_path = Path(thumb_path)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    if proj_dir and style == "block-story" and (ROOT / "remotion" / "render.mjs").exists():
        cmd = [
            "bash",
            str(ROOT / "scripts" / "render"),
            str(proj_dir),
            "--thumb",
            str(thumb_path),
            f"--aspect={aspect}",
        ]
        if episode:
            cmd.append(f"--ep={int(episode)}")
        if thumb_title:
            cmd.extend(["--thumb-title", str(thumb_title)[:60]])
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            if thumb_path.exists() and thumb_path.stat().st_size > 1000:
                return True
        except Exception as exc:
            print(f"  [thumb] Remotion still failed ({exc}); falling back to FFmpeg extract.")

    scale = "1280x720" if aspect == "16:9" else "1080x1920"
    cmd = [
        "ffmpeg", "-y",
        "-ss", "00:00:02.000",
        "-i", str(mp4_path),
        "-vframes", "1",
        "-s", scale,
        "-q:v", "2",
        str(thumb_path),
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return thumb_path.exists()
    except Exception:
        return False


def build_and_render_video(channel_config, topic_entry, draft=False, style=None, job_id=None, resume_job=None):
    """Create project, generate audio, synchronize words, render MP4/thumbnail with stage checkpoints."""
    slug = f"{channel_config['id']}-{re.sub(r'[^a-zA-Z0-9]+', '-', topic_entry['topic'].lower()).strip('-')[:40]}"
    parent_dir = Path.home() / "faceless-shorts"
    proj_dir = parent_dir / slug

    completed = set((resume_job or {}).get("completed_stages") or [])
    can_resume_dir = bool(resume_job and proj_dir.exists() and completed)

    if proj_dir.exists() and not can_resume_dir:
        import shutil
        shutil.rmtree(proj_dir)

    if not style:
        style = channel_config.get("default_style", "block-story")
    is_long = topic_entry.get("format") == "long"
    fmt = "long" if is_long else "short"
    aspect = "16:9" if is_long else topic_entry.get("aspect", "9:16")

    def _ckpt(stage, artifacts=None, metadata=None, meta=None):
        if job_id:
            try:
                mark_stage_done(job_id, stage, artifacts=artifacts, metadata=metadata if metadata is not None else meta)
            except Exception:
                pass

    if not proj_dir.exists():
        print(f"[{channel_config['name']}] Initializing project: {slug} (Style: {style}, Aspect: {aspect}, Format: {topic_entry['format']})")
        cmd = [
            "bash", str(ROOT / "scripts" / "new_video.sh"),
            style, slug,
            "--dir", str(parent_dir),
            "--aspect", aspect,
        ]
        subprocess.run(cmd, check=True, cwd=str(ROOT))
    else:
        print(f"[{channel_config['name']}] Resuming existing project from checkpoint: {proj_dir} (completed={sorted(completed)})")

    script_path = proj_dir / "script.json"
    meta_cache_path = proj_dir / "data" / "pipeline_meta.json"
    meta_cache_path.parent.mkdir(parents=True, exist_ok=True)

    # Check Stage: script & continuity
    if "script" in completed and "continuity" in completed and script_path.exists() and meta_cache_path.exists():
        loaded_script = json.loads(script_path.read_text(encoding="utf-8"))
        script_data = json.loads(meta_cache_path.read_text(encoding="utf-8"))
        script_data["script"] = loaded_script
        print(f"[{channel_config['name']}] [checkpoint] Reusing generated script & continuity verification.")
    else:
        script_data = generate_channel_script(channel_config, topic_entry, style=style)
        script_path.write_text(json.dumps(script_data["script"], indent=2), encoding="utf-8")
        if script_data.get("story_bible"):
            (proj_dir / "story_bible.json").write_text(
                json.dumps(script_data["story_bible"], indent=2), encoding="utf-8"
            )
        write_channel_visuals(proj_dir, channel_config, style, is_long=is_long)
        meta_to_save = {k: v for k, v in script_data.items() if k != "script"}
        meta_cache_path.write_text(json.dumps(meta_to_save, indent=2, default=str), encoding="utf-8")
        _ckpt("story_bible")
        _ckpt("script", {"script_path": str(script_path)})
        _ckpt("continuity", metadata={"continuity": script_data.get("continuity_result")})

    # 1. Synthesize Audio
    narration_wav = proj_dir / "data" / "narration.wav"
    lines_json = proj_dir / "data" / "lines.json"
    if "tts" in completed and narration_wav.exists() and lines_json.exists():
        print(f"[{channel_config['name']}] [checkpoint] Reusing synthesized narration.wav.")
    else:
        v_actual = script_data["script"].get("voice", channel_config.get("voice"))
        v_rate = script_data["script"].get("rate", "")
        v_pitch = script_data["script"].get("pitch", "")
        print(f"[{channel_config['name']}] Synthesizing narration ({v_actual} rate={v_rate} pitch={v_pitch})...")
        subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "voice.py"), str(proj_dir)], check=True)
        # Log real TTS provider & multi-voice breakdown telemetry if emitted
        tts_tel_path = proj_dir / "data" / "tts_telemetry.json"
        if tts_tel_path.exists():
            try:
                tel = json.loads(tts_tel_path.read_text(encoding="utf-8"))
                raw_prov = str(tel.get("provider") or tel.get("engine") or "edge_tts").strip().lower()
                norm_prov = {
                    "edge-tts": "edge_tts",
                    "edge_tts": "edge_tts",
                    "gemini-tts": "gemini_tts",
                    "gemini_tts": "gemini_tts",
                    "google-cloud-tts": "google_cloud_tts",
                    "google_cloud_tts": "google_cloud_tts",
                    "elevenlabs": "elevenlabs",
                    "kokoro": "kokoro",
                }.get(raw_prov, raw_prov.replace("-", "_"))

                series_title_str = str((topic_entry.get("series_info") or {}).get("series_title") or "")
                ep_int = int((topic_entry.get("series_info") or {}).get("episode") or 0)

                provider_breakdown = tel.get("provider_breakdown") or tel.get("by_provider") or tel.get("providers_used")
                voice_breakdown = tel.get("voice_breakdown") or tel.get("by_voice") or tel.get("speaker_voices") or tel.get("voices_used")
                common_meta = {
                    "tts_segments": int(tel.get("tts_segments") or 0),
                    "cache_hits": int(tel.get("cache_hits") or 0),
                    "cache_misses": int(tel.get("cache_misses") or 0),
                    "cached_chars": int(tel.get("cached_chars") or 0),
                    "uncached_chars": int(tel.get("uncached_chars") or 0),
                    "duration_s": tel.get("duration_s"),
                    "voice_breakdown": voice_breakdown or {},
                    "provider_breakdown": provider_breakdown or {},
                }

                if isinstance(provider_breakdown, dict) and provider_breakdown:
                    for p_key, p_stats in provider_breakdown.items():
                        p_name = str(p_key).strip().lower().replace("-", "_")
                        if isinstance(p_stats, dict):
                            p_chars = int(p_stats.get("tts_chars") or p_stats.get("chars") or 0)
                            p_usd = p_stats.get("usd") if p_stats.get("usd") is not None else p_stats.get("estimated_tts_usd")
                            p_voices = p_stats.get("voices") or p_stats.get("voice") or tel.get("voice") or v_actual or p_name
                            if isinstance(p_voices, list):
                                p_model = ",".join(str(x) for x in p_voices[:6])
                            else:
                                p_model = str(p_voices)
                        else:
                            p_chars = int(p_stats or 0)
                            p_usd = None
                            p_model = str(tel.get("voice") or v_actual or p_name)
                        record_cost(
                            channel_id=channel_config["id"],
                            provider=p_name,
                            fmt=fmt,
                            series_id=series_title_str,
                            episode=ep_int,
                            operation="tts_synthesis",
                            model=p_model,
                            tts_chars=p_chars,
                            usd=float(p_usd) if p_usd is not None else None,
                            metadata={**common_meta, "provider_stats": p_stats},
                        )
                else:
                    est_usd = tel.get("estimated_tts_usd")
                    voices_label = tel.get("voice") or v_actual or norm_prov
                    if isinstance(voice_breakdown, dict) and voice_breakdown:
                        voices_label = ",".join(sorted(str(k) for k in voice_breakdown.keys())[:6]) or voices_label
                    elif isinstance(voice_breakdown, list) and voice_breakdown:
                        voices_label = ",".join(str(x) for x in voice_breakdown[:6])
                    record_cost(
                        channel_id=channel_config["id"],
                        provider=norm_prov,
                        fmt=fmt,
                        series_id=series_title_str,
                        episode=ep_int,
                        operation="tts_synthesis",
                        model=str(voices_label),
                        tts_chars=int(tel.get("tts_chars") or 0),
                        usd=float(est_usd) if (est_usd is not None and norm_prov not in ("edge_tts", "kokoro")) else None,
                        metadata=common_meta,
                    )
            except Exception:
                pass
        _ckpt("tts", {"narration_path": str(narration_wav)})

    est_duration_secs = None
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
    words_json = proj_dir / "data" / "words.json"
    if "words" in completed and words_json.exists():
        print(f"[{channel_config['name']}] [checkpoint] Reusing word alignment.")
    else:
        print(f"[{channel_config['name']}] Aligning words for captions...")
        subprocess.run([PYTHON_BIN, str(ROOT / "scripts" / "words.py"), str(proj_dir)], check=True)
        _ckpt("words", {"words_path": str(words_json)})

    # Audio cues & sound mix
    cues_json = proj_dir / "data" / "cues.json"
    mix_wav = proj_dir / "data" / "mix.wav"
    if "mix" in completed and cues_json.exists() and mix_wav.exists():
        print(f"[{channel_config['name']}] [checkpoint] Reusing mixed audio.")
    else:
        blender_mp4 = _try_blender_visuals(proj_dir, is_long=is_long)
        subprocess.run(["node", "tools/capture.mjs", "cues", f"--aspect={aspect}"], cwd=str(proj_dir), check=True)
        master_mix = ROOT / "scripts" / "mix.py"
        mix_script = master_mix if master_mix.exists() else (proj_dir / "tools" / "mix.py")
        if mix_script.exists():
            mix_env = dict(os.environ)
            repo_sfx = ROOT / "assets" / "sfx"
            if repo_sfx.is_dir():
                mix_env["SFX_DIR"] = str(repo_sfx)
            subprocess.run([PYTHON_BIN, str(mix_script), "."], cwd=str(proj_dir), check=True, env=mix_env)
        _ckpt("mix", {"mix_path": str(mix_wav)})

    # 3. Render MP4
    out_mp4 = proj_dir / "renders" / f"{slug}.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if "render" in completed and out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"[{channel_config['name']}] [checkpoint] Reusing rendered MP4: {out_mp4.name}")
    else:
        print(f"[{channel_config['name']}] Rendering video to {out_mp4.name}...")
        blender_replace = os.environ.get("IN_THIS_TOWN_BLENDER_REPLACE", "0").strip().lower() not in ("0", "false", "no", "off")
        blender_mp4_path = proj_dir / "data" / "blender_project" / "out.mp4"
        replaced = (
            blender_replace
            and blender_mp4_path.exists()
            and blender_mp4_path.stat().st_size > 0
            and _mux_blender_replace(proj_dir, blender_mp4_path, out_mp4, is_long=is_long)
        )
        if not replaced:
            render_cmd = ["bash", str(ROOT / "scripts" / "render"), str(proj_dir), str(out_mp4)]
            if draft:
                render_cmd.append("--draft")
            if topic_entry.get("series_info"):
                render_cmd.extend(["--ep", str(int(topic_entry["series_info"].get("episode", 1)))])
            subprocess.run(render_cmd, check=True)
        _ckpt("render", {"video_path": str(out_mp4)})

    if not out_mp4.exists():
        raise FileNotFoundError(f"Rendered video output missing: {out_mp4}")

    print(f"  ✓ Rendered successfully: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.1f} MB)")

    # 4. Render dedicated thumbnail for BOTH Long-Form (1280x720) and Shorts (1080x1920)
    series_info = topic_entry.get("series_info")
    thumb_path = proj_dir / "renders" / f"{slug}_thumb.jpg"
    if "thumbnail" in completed and thumb_path.exists() and thumb_path.stat().st_size > 1000:
        print(f"[{channel_config['name']}] [checkpoint] Reusing thumbnail: {thumb_path.name}")
    else:
        ep_num = series_info.get("episode") if series_info else None
        clean_thumb_title = (series_info.get("display_title") if series_info else None) or script_data["title"].replace(" #shorts", "")
        if generate_thumbnail(
            out_mp4,
            thumb_path,
            proj_dir=proj_dir,
            aspect=aspect,
            episode=ep_num,
            thumb_title=clean_thumb_title,
            style=style,
        ):
            print(f"  ✓ Generated {aspect} key-art thumbnail: {thumb_path.name}")
            if is_long and series_info and (ROOT / "remotion" / "render.mjs").exists() is False:
                try:
                    from scripts.series import stamp_thumbnail_badge
                except ImportError:
                    from series import stamp_thumbnail_badge
                stamp_thumbnail_badge(thumb_path, ep_num or 1, channel_id=channel_config["id"])
        _ckpt("thumbnail", {"thumb_path": str(thumb_path)})

    return {
        "mp4_path": out_mp4,
        "thumb_path": thumb_path if thumb_path.exists() else None,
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
        "lines": script_data.get("lines") or script_data["script"].get("lines"),
        "story_bible": script_data.get("story_bible"),
        "continuity_result": script_data.get("continuity_result"),
    }


def upload_to_youtube(channel_config, build_result, privacy="unlisted", series_info=None, publish_at=None):
    """Upload rendered MP4 to YouTube Data API with optional publishAt scheduling and series playlist sequencing."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    import socket
    import ssl
    import time

    yt = get_youtube_service(channel_config)
    mp4_path = Path(build_result["mp4_path"])
    title = str(build_result["title"]).replace("<", "").replace(">", "")
    title = re.sub(r"[\x00-\x1f\x7f]", " ", title).strip()[:100]

    # Strict pre-upload duplicate guard (file SHA-256 + recent channel titles)
    try:
        uy_chan = uy_resolve_channel(channel_config["id"])
        dup = check_duplicate_upload(
            mp4_path,
            uy_chan,
            youtube=yt,
            title=title,
            publish_at=publish_at,
            root_dir=ROOT,
        )
        if dup:
            print(f"[{channel_config['name']}] DUPLICATE BLOCKED: {dup.get('reason')} (existing video_id={dup.get('video_id')})", file=sys.stderr)
            return {"status": "duplicate_blocked", "duplicate": dup}
    except Exception as exc:
        print(f"  [dedup] Notice: duplicate check skipped ({exc})")

    desc = sanitize_youtube_description(build_result["description"])
    stop_tag_words = {
        "the", "and", "for", "that", "with", "this", "from", "into", "when",
        "what", "every", "your", "have", "were", "they", "them", "only",
        "shorts", "town", "world", "city", "episode", "series",
    }
    topic_words = [
        w.lower()
        for w in re.findall(r"[A-Za-z0-9]{3,}", str(build_result.get("topic") or title))
        if w.lower() not in stop_tag_words
    ]
    fmt_tags = (
        ["shorts", "youtubeshorts", "animatedshorts", "3danimation", "storytime"]
        if build_result.get("format") == "short"
        else ["animatedseries", "3danimation", "storytime", "fullstory"]
    )
    raw_candidates = (
        list(dict.fromkeys(topic_words[:6]))
        + fmt_tags
        + [
            re.sub(r"[\x00-\x1f\x7f<>]", "", str(t)).strip()
            for t in channel_config.get("tags", [])
            if str(t).strip()
        ]
    )
    tags = []
    seen_tags = set()
    tag_chars = 0
    for tag in raw_candidates:
        tl = tag.lower()
        if not tl or tl in seen_tags:
            continue
        extra = len(tag) + (2 if "," in tag or " " in tag else 0) + (1 if tags else 0)
        if tag_chars + extra > 450:
            break
        seen_tags.add(tl)
        tags.append(tag)
        tag_chars += extra
    category_id = str(channel_config.get("category_id", "22"))

    made_for_kids = resolve_made_for_kids(
        channel_config["id"],
        channel_config.get("self_declared_made_for_kids"),
    )
    effective_privacy = privacy
    status_body = {
        "privacyStatus": effective_privacy,
        "selfDeclaredMadeForKids": bool(made_for_kids),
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
        creds = get_channel_credentials(channel_config)
        granted_scopes = list(getattr(creds, "scopes", None) or [])
        comment_status = post_video_comment(yt, video_id, pinned_comment, granted_scopes=granted_scopes)
        print(f"  [Funnel Comment] {comment_status.get('reason')}")

    # Attach custom thumbnail (for BOTH long-form and Shorts when rendered)
    thumbnail_uploaded = False
    thumbnail_error = None
    thumb_path = build_result.get("thumb_path")
    if thumb_path and Path(thumb_path).exists():
        try:
            print(f"[{channel_config['name']}] Uploading custom thumbnail ({Path(thumb_path).name})...")
            mime = "image/png" if str(thumb_path).lower().endswith(".png") else "image/jpeg"
            thumb_media = MediaFileUpload(str(thumb_path), mimetype=mime)
            yt.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            thumbnail_uploaded = True
            print("  ✓ Custom thumbnail attached successfully.")
        except Exception as e:
            thumbnail_error = str(e)
            print(f"  [Notice] Custom thumbnail upload failed ({e})")

    # Series Playlist Handling
    active_playlist_id = None
    playlist_error = None
    if series_info:
        try:
            from scripts.series import load_series_state, save_series_state, get_or_create_series_playlist, add_video_to_playlist
        except ImportError:
            from series import load_series_state, save_series_state, get_or_create_series_playlist, add_video_to_playlist

        active_playlist_id = series_info.get("playlist_id")
        stitle = series_info.get("series_title")

        # Ensure dedicated series playlist exists for all episodes (1-5)
        if not active_playlist_id and stitle:
            active_playlist_id = get_or_create_series_playlist(yt, channel_config, stitle)
            if active_playlist_id:
                series_info["playlist_id"] = active_playlist_id
                state = load_series_state(channel_config["id"])
                if state:
                    state["series_playlist_id"] = active_playlist_id
                    save_series_state(channel_config["id"], state)
            else:
                playlist_error = "Playlist creation/lookup failed or lacks youtube.force-ssl scope."

        if active_playlist_id:
            if not add_video_to_playlist(yt, active_playlist_id, video_id):
                playlist_error = "Playlist item insert failed or lacks youtube.force-ssl scope."

    # Record SHA-256 fingerprint + YouTube quota spend
    try:
        uy_chan = uy_resolve_channel(channel_config["id"])
        from scripts.upload_youtube import compute_file_hash
        file_sha = compute_file_hash(mp4_path)
        record_upload_history(
            {
                "video_id": video_id,
                "title": title,
                "file_hash": file_sha,
                "privacy": effective_privacy,
                "publish_at": publish_at,
                "uploaded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            },
            uy_chan,
            root_dir=ROOT,
        )
    except Exception:
        pass

    try:
        quota_units = estimate_youtube_quota("videos.insert")
        if thumbnail_uploaded:
            quota_units += estimate_youtube_quota("thumbnails.set")
        if active_playlist_id:
            quota_units += estimate_youtube_quota("playlistItems.insert")
        record_cost(
            channel_id=channel_config["id"],
            provider="youtube_api",
            fmt=build_result.get("format", "short"),
            series_id=str((series_info or {}).get("series_title") or ""),
            episode=int((series_info or {}).get("episode") or 0),
            operation="youtube_upload",
            quota_units=quota_units,
        )
    except Exception:
        pass

    return {
        "video_id": video_id,
        "watch_url": watch_url,
        "studio_url": studio_url,
        "playlist_id": active_playlist_id,
        "playlist_error": playlist_error,
        "thumbnail_uploaded": thumbnail_uploaded,
        "thumbnail_error": thumbnail_error,
        "privacy": effective_privacy,
        "publish_at": publish_at,
        "comment_status": comment_status,
    }


def git_commit_history(channel_id):
    """Commit and push updated history, story bible, jobs, cost ledger, and dashboard to git."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("[git] Running in GitHub Actions CI; skipping local git commit.")
        return

    tracked_candidates = [
        f"history/{channel_id}_published.json",
        f"topics/{channel_id}_queue.txt",
        f"history/style_state_{channel_id}.json",
        f"history/series_state_{channel_id}.json",
        f"history/series_leaderboard_{channel_id}.json",
        f"history/story_bible_{channel_id}.json",
        f"history/analytics_insights_{channel_id}.json",
        "history/style_winners.json",
        "history/cost_ledger.json",
        "history/jobs_state.json",
        "history/alerts.json",
        "history/worker_health.json",
        "dashboard/index.html",
        "dashboard/status.json",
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
                        # Under git rebase, --theirs is our local commit being replayed onto origin/main
                        for cf in (
                            "history/style_winners.json",
                            "history/cost_ledger.json",
                            "history/jobs_state.json",
                            "history/alerts.json",
                            f"history/series_state_{channel_id}.json",
                            f"history/story_bible_{channel_id}.json",
                            f"history/{channel_id}_published.json",
                            f"topics/{channel_id}_queue.txt",
                        ):
                            subprocess.run(["git", "checkout", "--theirs", "--", cf], cwd=str(ROOT), check=False)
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

        popped_long_entry = None
        if not topic:
            topic_entry = {
                "raw": ep_item["title"],
                "topic": ep_item["title"],
                "display_title": ep_item.get("display_title", ep_item["title"]),
                "category_tag": ep_item.get("category_tag", "Category 4" if channel_id == "backpage" else "Category 2"),
                "format": "long",
                "aspect": "16:9",
                "series_info": series_info,
            }
            # In series mode, track popped [LONG] topic so failures always restore it
            if not dry_run:
                popped_long_entry = pop_topic_from_queue(config, requested_format="long")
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
        popped_long_entry = None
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

    # Budget & Quota check + Persistent Job Checkpoint initialization
    fmt_key = "long" if is_long else "short"
    if not no_upload:
        try:
            budget_ok, budget_info = check_budget_available(
                channel_id, estimated_usd=0.05, estimated_quota=1750
            )
            if not budget_ok:
                if popped_long_entry:
                    restore_topic_to_queue(config, popped_long_entry)
                elif topic_entry and not topic and not series_info:
                    restore_topic_to_queue(config, topic_entry)
                print(f"[{config['name']}] Budget/Quota guard triggered: {budget_info}", file=sys.stderr)
                return None
        except Exception:
            pass

    # Resolve scheduled publishAt for Shorts or Long-Form if requested
    resolved_publish_at = publish_at
    if not resolved_publish_at and schedule_publish:
        utc_key = "longform_publish_utc" if is_long else "shorts_publish_utc"
        slot_utc = config.get(utc_key)
        if slot_utc:
            min_lead = 60 if is_long else 45
            existing_dates = get_scheduled_or_published_ist_dates(config, fmt_key)
            resolved_publish_at, rolled = compute_publish_at_utc(
                slot_utc,
                min_lead_minutes=min_lead,
                blocked_ist_dates=existing_dates,
            )
            if rolled:
                print(f"[{config['name']}] Target {fmt_key} UTC slot <{min_lead}m away or occupied; scheduling publishAt for {resolved_publish_at}")

    # Re-check daily guard against resolved publishAt's IST date (catches midnight rollovers)
    if guard_fmt and resolved_publish_at and not no_upload:
        ist_tz = ZoneInfo("Asia/Kolkata")
        existing_dates = get_scheduled_or_published_ist_dates(config, guard_fmt)
        resolved_ist_date = datetime.datetime.fromisoformat(
            resolved_publish_at.replace("Z", "+00:00")
        ).astimezone(ist_tz).date()
        if resolved_ist_date in existing_dates:
            if popped_long_entry:
                restore_topic_to_queue(config, popped_long_entry)
            elif topic_entry and not topic and not series_info:
                restore_topic_to_queue(config, topic_entry)
            print(f"[{config['name']}] Daily {guard_fmt.capitalize()} Guard: Target IST date {resolved_ist_date} already scheduled. Skipping.")
            return {
                "status": "skipped_daily_limit",
                "channel": config["name"],
                "handle": config["handle"],
                "format": guard_fmt,
                "ist_date": str(resolved_ist_date),
            }

    ist_today = str(datetime.datetime.now(ZoneInfo("Asia/Kolkata")).date())
    ep_num = int((series_info or {}).get("episode") or 0)
    s_title = str((series_info or {}).get("series_title") or "")
    idem_key = f"{channel_id}:{fmt_key}:{ist_today}:{s_title or topic_entry['topic'][:40]}"
    active_job = create_or_resume_job(
        channel_id=channel_id,
        fmt=fmt_key,
        series_id=s_title,
        episode=ep_num,
        idempotency_key=idem_key,
        metadata={"topic": topic_entry["topic"], "style": selected_style},
    )
    job_id = active_job.get("job_id")

    def _restore_on_failure():
        if popped_long_entry:
            restore_topic_to_queue(config, popped_long_entry)
        elif topic_entry and not topic and not series_info:
            restore_topic_to_queue(config, topic_entry)

    # Step 3: Build & Render MP4 (Dual-Format, Resumable via Job Checkpoints)
    try:
        mark_stage_done(job_id, "research", metadata={"topic": topic_entry["topic"]})
        build_res = build_and_render_video(
            config,
            topic_entry,
            draft=draft,
            style=selected_style,
            job_id=job_id,
            resume_job=active_job,
        )
    except Exception as e:
        mark_job_failed(job_id, "render", str(e))
        _restore_on_failure()
        print(f"[{config['name']}] Build aborted ({e}); topic restored to queue.", file=sys.stderr)
        return None

    # Step 4: Quality Control Verification before Upload (with bounded thumbnail remediation)
    cues_or_words = None
    proj_path = Path(build_res["proj_dir"]) if build_res.get("proj_dir") else None
    if proj_path and (proj_path / "data" / "cues.json").exists():
        try:
            cues_or_words = json.loads((proj_path / "data" / "cues.json").read_text(encoding="utf-8"))
        except Exception:
            cues_or_words = None

    qa_ok, qa_issues = validate_video_qa(
        mp4_path=build_res["mp4_path"],
        format_type=fmt_key,
        channel_config=config,
        style_id=selected_style,
        series_info=series_info,
        min_long_duration=780.0,
        proj_dir=build_res.get("proj_dir"),
        title=build_res.get("title"),
        thumb_path=build_res.get("thumb_path"),
        expected_audio_duration=build_res.get("est_duration_secs"),
        script_lines=build_res.get("lines"),
        cues_or_words=cues_or_words,
        continuity_result=build_res.get("continuity_result"),
        run_ffmpeg_checks=True,
    )
    if not qa_ok and len(qa_issues) == 1 and "thumbnail" in qa_issues[0].lower() and build_res.get("proj_dir"):
        print(f"[{config['name']}] Remediating thumbnail after QA flag...")
        remed_thumb = Path(build_res["proj_dir"]) / "renders" / f"{Path(build_res['mp4_path']).stem}_thumb.jpg"
        if generate_thumbnail(
            build_res["mp4_path"],
            remed_thumb,
            proj_dir=build_res.get("proj_dir"),
            aspect=build_res.get("aspect", "16:9" if is_long else "9:16"),
            episode=(series_info or {}).get("episode"),
            thumb_title=build_res.get("title", "").replace(" #shorts", ""),
            style=selected_style,
        ):
            build_res["thumb_path"] = remed_thumb
            qa_ok, qa_issues = validate_video_qa(
                mp4_path=build_res["mp4_path"],
                format_type=fmt_key,
                channel_config=config,
                style_id=selected_style,
                series_info=series_info,
                min_long_duration=780.0,
                proj_dir=build_res.get("proj_dir"),
                title=build_res.get("title"),
                thumb_path=build_res.get("thumb_path"),
                expected_audio_duration=build_res.get("est_duration_secs"),
                script_lines=build_res.get("lines"),
                cues_or_words=cues_or_words,
                continuity_result=build_res.get("continuity_result"),
                run_ffmpeg_checks=True,
            )

    if not qa_ok:
        print(f"\n[{config['name']}] QUALITY AUDIT FAILED — Upload Blocked:", file=sys.stderr)
        for issue in qa_issues:
            print(f"  [QA VIOLATION] {issue}", file=sys.stderr)
        mark_job_failed(job_id, "qa", "; ".join(qa_issues[:3]))
        if not no_upload:
            _restore_on_failure()
            _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))
            return None
    else:
        mark_stage_done(job_id, "qa", metadata={"qa_passed": True})
        print(f"[{config['name']}] Quality Audit PASSED: resolution, aspect, black frames, audio/silence, captions, continuity, thumbnail & title verified.")

    # If --no-upload demonstration mode is active, finish here and do not upload!
    if no_upload:
        sheet_path = build_res["proj_dir"] / "review" / "contact_sheet.jpg"
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            mp4_src = Path(build_res["mp4_path"])
            dur_s = float(build_res.get("est_duration_secs") or 45.0)
            step_s = max(1.0, round(dur_s / 20.0, 2))
            vf_arg = f"fps=1/{step_s},scale=360:-1,tile=5x4"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(mp4_src), "-vf", vf_arg, str(sheet_path)],
                timeout=90,
                check=True,
            )
        except Exception as e:
            print(f"Note: Contact sheet extraction skipped: {e}")

        # Restore topic to queue and close demo job cleanly
        _restore_on_failure()
        try:
            mark_stage_done(job_id, "verify_public", metadata={"demo_no_upload": True})
        except Exception:
            pass

        mp4_size_mb = build_res["mp4_path"].stat().st_size / (1024 * 1024)
        print(f"\n[{config['name']}] " + "=" * 60)
        print(f"[{config['name']}] DEMONSTRATION COMPLETE (LOCAL RENDER WITHOUT POSTING)")
        print(f"[{config['name']}] " + "=" * 60)
        print(f"  Channel:       {config['name']} ({config['handle']})")
        print(f"  Title:         {build_res['title']} ({len(build_res['title'])} chars)")
        print(f"  Visual Style:  {selected_style} (Remotion Three.js)")
        print(f"  Aspect Ratio:  {build_res['aspect']}")
        if build_res.get("est_duration_secs"):
            print(f"  Duration:      {build_res['est_duration_secs']:.2f}s")
        print(f"  Rendered MP4:  {build_res['mp4_path']} ({mp4_size_mb:.2f} MB)")
        if build_res.get("thumb_path"):
            print(f"  Thumbnail:     {build_res['thumb_path']}")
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
            "thumb_path": str(build_res["thumb_path"]) if build_res.get("thumb_path") else None,
            "sheet_path": str(sheet_path) if sheet_path.exists() else None,
            "proj_dir": str(build_res["proj_dir"]),
            "topic": build_res["topic"],
            "pinned_comment": build_res.get("pinned_comment"),
            "longform_ctx": build_res.get("longform_ctx"),
        }

    # Ensure resolved publishAt didn't slip into the past during a long render
    if resolved_publish_at:
        try:
            pub_dt = datetime.datetime.fromisoformat(resolved_publish_at.replace("Z", "+00:00"))
            min_future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)
            if pub_dt < min_future:
                resolved_publish_at = (min_future + datetime.timedelta(minutes=10)).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
                print(f"[{config['name']}] Adjusted publishAt post-render to remain future-scheduled: {resolved_publish_at}")
        except Exception:
            pass

    # Step 5: Upload to YouTube
    upload_res = upload_to_youtube(
        config,
        build_res,
        privacy=privacy,
        series_info=series_info,
        publish_at=resolved_publish_at,
    )

    if not upload_res or not upload_res.get("video_id"):
        is_dup = bool(upload_res and upload_res.get("status") == "duplicate_blocked")
        if not is_dup:
            _restore_on_failure()
        else:
            # Consume already-published duplicate from the queue while preserving series_info cleanly
            _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))
            mark_job_failed(job_id, "upload", "duplicate_blocked")
            print(f"[{config['name']}] Duplicate upload blocked before transfer (consumed stale duplicate topic).")
            return None
        _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))
        err_note = (upload_res or {}).get("status") or "upload_failed"
        mark_job_failed(job_id, "upload", str(err_note))
        if upload_res and upload_res.get("status") == "upload_limit_exceeded":
            print(f"[{config['name']}] YouTube upload limit exceeded: Topic and style/series state preserved.")
        else:
            print(f"Error: Upload failed for {config['name']}. Topic and style/series state preserved.", file=sys.stderr)
        return None

    mark_stage_done(job_id, "upload", metadata={"video_id": upload_res["video_id"]})

    # Step 6: Advance series episode + update persistent Story Bible after successful upload
    if series_info:
        try:
            from scripts.series import advance_series_episode
        except ImportError:
            from series import advance_series_episode
        if build_res.get("story_bible"):
            try:
                record_episode_completion(
                    build_res["story_bible"],
                    int(series_info.get("episode", 1)),
                    build_res["title"],
                    build_res.get("lines") or [],
                )
            except Exception as exc:
                print(f"[{channel_id}] Story Bible update warning: {exc}")
        advance_series_episode(channel_id, script_lines=build_res.get("lines"))
    elif style == "auto":
        advance_channel_style(channel_id, is_long=is_long, selected_style=selected_style)
    else:
        print(f"[{channel_id}] Style override '{style}' active (rotation index not shifted).")

    # Step 7: Record successfully posted topic and style
    record_posted_topic(channel_id, build_res["topic"], selected_style)

    # Step 8: Disk cleanup after upload & verification
    _cleanup_build_dir(build_res.get("proj_dir"), build_res.get("mp4_path"), build_res.get("thumb_path"))

    final_privacy = upload_res.get("privacy", privacy)

    # Record in history with complete verification schema:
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
        "verified_public": final_privacy == "public",
        "verification_status": "VERIFIED_PUBLIC" if final_privacy == "public" else "SCHEDULED_WAITING",
        "thumbnail_uploaded": upload_res.get("thumbnail_uploaded", False),
        "playlist_id": upload_res.get("playlist_id"),
        "url": upload_res["watch_url"],
        "studio_url": upload_res.get("studio_url"),
        "analytics_snapshots": {},
    }
    history.append(record)
    save_history(config, history)

    # Step 9: Live YouTube publication check & Control Center dashboard refresh
    try:
        v_res = verify_due_publications(channels=[channel_id])
        if final_privacy == "public" or (v_res.get("verified_public", 0) > 0):
            mark_stage_done(job_id, "verify_public", metadata={"video_id": upload_res["video_id"]})
    except Exception as exc:
        print(f"[{channel_id}] Publication verifier notice: {exc}")

    try:
        build_dashboard()
    except Exception as exc:
        print(f"[{channel_id}] Dashboard refresh notice: {exc}")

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
        "thumbnail_uploaded": upload_res.get("thumbnail_uploaded"),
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
