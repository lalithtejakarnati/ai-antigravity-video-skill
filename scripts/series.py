"""Series Management & 6-Style Tournament Engine for Long-Form Videos.

Manages 5-episode web series across both channels:
1. Tournament Phase (Series 1-6): Tests one full 5-episode series for each of the 6 visual styles
   ["stick-story", "inside-out", "deep-dive", "paper-atlas", "night-file", "tall-tale"]
2. Winner Phase (Series 7+): Locks onto the highest-performing style based on live YouTube analytics.
3. Series-Aware Scripting, Titling & Thumbnail Stamping (EP 0X corner badge).
4. Automatic YouTube Playlist Creation & Sequencing.
"""

import json
import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"
SERIES_TOURNAMENT_STYLES = [
    "stick-story",
    "inside-out",
    "deep-dive",
    "paper-atlas",
    "night-file",
    "tall-tale",
]


def get_series_state_path(channel_id: str) -> Path:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    return HISTORY_DIR / f"series_state_{channel_id}.json"


def get_series_leaderboard_path(channel_id: str) -> Path:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    return HISTORY_DIR / f"series_leaderboard_{channel_id}.json"


def load_series_state(channel_id: str) -> Optional[Dict[str, Any]]:
    p = get_series_state_path(channel_id)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def save_series_state(channel_id: str, state: Dict[str, Any]) -> None:
    p = get_series_state_path(channel_id)
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")


def sync_series_leaderboard(channel_config: Dict[str, Any]) -> Dict[str, Any]:
    """Sync YouTube analytics for published long-form videos and generate a 6-style leaderboard."""
    cid = channel_config["id"]
    history_file = Path(f"history/{cid}_published.json")
    items = []
    if history_file.exists():
        try:
            items = json.loads(history_file.read_text(encoding="utf-8"))
        except Exception:
            items = []

    long_items = [h for h in items if h.get("format") == "long"]

    stats = {}
    for s in SERIES_TOURNAMENT_STYLES:
        vids = [h for h in long_items if h.get("style") == s]
        count = len(vids)
        tot_views = sum(int(v.get("views", 0)) for v in vids)
        tot_likes = sum(int(v.get("likes", 0)) for v in vids)
        avg_views = tot_views / count if count > 0 else 0.0
        avg_likes = tot_likes / count if count > 0 else 0.0
        # Engagement score = views + likes * 10
        score = tot_views + (tot_likes * 10)
        stats[s] = {
            "style": s,
            "video_count": count,
            "total_views": tot_views,
            "total_likes": tot_likes,
            "avg_views": round(avg_views, 1),
            "avg_likes": round(avg_likes, 1),
            "score": score,
            "tested_in_history": count > 0,
        }

    ranked = sorted(SERIES_TOURNAMENT_STYLES, key=lambda s: stats[s]["score"], reverse=True)

    leaderboard = {
        "channel_id": cid,
        "channel_name": channel_config.get("name", cid),
        "total_long_videos": len(long_items),
        "ranked_styles": ranked,
        "style_stats": stats,
    }

    lb_path = get_series_leaderboard_path(cid)
    lb_path.write_text(json.dumps(leaderboard, indent=2), encoding="utf-8")
    return leaderboard


def get_channel_series_catalog(channel_id: str, series_num: int, style: str) -> Dict[str, Any]:
    """Pre-curated, high-retention 5-episode series outlines for each channel and style."""
    if channel_id == "backpage":
        catalogs = {
            1: {
                "series_title": "The Hidden Psychology of Human Error",
                "category_tag": "Category 4",
                "description": "A 5-part declassified investigation exploring how cognitive fallacies, normalized risks, and organizational blind spots collapse billion-dollar systems.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "The Tetris Effect: How Repetitive Stimuli Rewrite Brain Chemistry",
                        "display_title": "How Video Games Physically Alter Brain Chemistry",
                        "cliffhanger": "In episode two, we uncover how that very same cognitive rewiring causes high-performing engineering teams to normalize deadly design flaws.",
                    },
                    {
                        "episode": 2,
                        "title": "The Normalization of Deviance: Why Smart Teams Ignore Catastrophe Warnings",
                        "display_title": "Why Smart People Ignore Obvious Warning Signs",
                        "cliffhanger": "In episode three, we follow this destructive psychological loop into modern corporate finance, where executives doubled down on a 200-billion-dollar disaster.",
                    },
                    {
                        "episode": 3,
                        "title": "The Sunk Cost Fallacy: The $200 Billion Death Spiral of Industry Giants",
                        "display_title": "The Sunk Cost Trap: How Tech Giants Lost Billions",
                        "cliffhanger": "In episode four, declassified forensic records reveal how secondary audits and deceptive metrics blinded institutional investors to the impending collapse.",
                    },
                    {
                        "episode": 4,
                        "title": "The Illusion of Control: Why Forensic Audits Miss Impending Collapse",
                        "display_title": "Why Forensic Audits Miss Impending Collapse",
                        "cliffhanger": "In our season finale, we assemble every forensic clue to reveal how civilization's greatest systems rot from within—and how to recognize the warning signs.",
                    },
                    {
                        "episode": 5,
                        "title": "The Complacency Paradox: How Civilization's Greatest Systems Fail from Within",
                        "display_title": "The Complacency Paradox: How Great Systems Fall",
                        "cliffhanger": "This concludes our five-part season on The Hidden Psychology of Human Error. Review all five episodes in the official series playlist.",
                    },
                ],
            },
            2: {
                "series_title": "Corporate Titans That Vanished Overnight",
                "category_tag": "Category 2",
                "description": "A 5-part forensic business breakdown investigating how untouchable industry monopolies lost everything to architectural disruption.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "The Symbian Trap: How Nokia Engineered the Touchscreen 3 Years Before Apple",
                        "display_title": "How Nokia Built the iPhone 3 Years Before Apple",
                        "cliffhanger": "In episode two, we explore how photographic film giant Kodak invented digital photography in 1975 only to suppress their own patent.",
                    },
                    {
                        "episode": 2,
                        "title": "The Filmless Dilemma: How Kodak Invented and Buried the Digital Camera",
                        "display_title": "Kodak's Secret Patent That Could Have Saved Them",
                        "cliffhanger": "In episode three, we investigate how Blockbuster famously laughed Netflix out of their Dallas boardroom before losing ten thousand retail stores.",
                    },
                    {
                        "episode": 3,
                        "title": "The Late Fee Illusion: Why Blockbuster Rejected Netflix for $50 Million",
                        "display_title": "Why Blockbuster Rejected Netflix for $50 Million",
                        "cliffhanger": "In episode four, forensic records expose how Xerox PARC invented the graphical desktop and mouse, only to surrender it to Steve Jobs for zero royalties.",
                    },
                    {
                        "episode": 4,
                        "title": "The Xerox Heist: Why the World's Richest Copier Empire Handed Over the GUI",
                        "display_title": "The Xerox Heist: How Steve Jobs Got the Mouse",
                        "cliffhanger": "In our season finale, we examine the structural anatomy of BlackBerry's keyboard addiction and why physical buttons sealed their doom.",
                    },
                    {
                        "episode": 5,
                        "title": "The Physical Keyboard Blindspot: How BlackBerry Lost the Smartphone War",
                        "display_title": "How BlackBerry Lost Everything in 24 Months",
                        "cliffhanger": "This concludes Corporate Titans That Vanished Overnight. Watch all five episodes in chronological order on our playlist.",
                    },
                ],
            },
            3: {
                "series_title": "Declassified Mysteries of Modern History",
                "category_tag": "Category 3",
                "description": "5 declassified historical cold cases, geopolitical operations, and structural enigmas revisited with modern forensic science.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "The Library of Alexandria: What Was Truly Lost in the Fire?",
                        "display_title": "The Library of Alexandria: What Was Truly Lost?",
                        "cliffhanger": "In episode two, satellite radar scans and marine archaeology reopen the mystery of the Bronze Age Collapse of 1177 BC.",
                    },
                    {
                        "episode": 2,
                        "title": "The 1177 BC Turning Point: How Every Mediterranean Empire Collapsed at Once",
                        "display_title": "How Every Bronze Age Empire Collapsed in 50 Years",
                        "cliffhanger": "In episode three, declassified archives reveal the secret cryptographic intelligence war behind Project Venona.",
                    },
                    {
                        "episode": 3,
                        "title": "Project Venona: The Declassified KGB Cable Decryption Operation",
                        "display_title": "The Declassified Cold War Decryption Operation",
                        "cliffhanger": "In episode four, investigative forensics re-examine the aviation mystery of the lost Star Dust airliner in the Argentine Andes.",
                    },
                    {
                        "episode": 4,
                        "title": "The Star Dust Enigma: The Declassified Glacial Recovery 50 Years Later",
                        "display_title": "The Andean Glacial Mystery Solved 50 Years Later",
                        "cliffhanger": "In our season finale, we uncover the subterranean nuclear engineering secrets behind the Cheyenne Mountain Mountain Complex.",
                    },
                    {
                        "episode": 5,
                        "title": "Cheyenne Mountain: The Subterranean Nuclear Bunker Beneath the Granite",
                        "display_title": "Inside the Subterranean Nuclear Command Bunker",
                        "cliffhanger": "This concludes Declassified Mysteries of Modern History. Access the full series on the channel playlist.",
                    },
                ],
            },
        }
    else:  # promptlogic
        catalogs = {
            1: {
                "series_title": "The Autonomous Career & Systems Blueprint",
                "category_tag": "Category 4",
                "description": "A 5-part masterclass demonstrating how technical operators codify workflows, personal wealth, and cognitive learning into autonomous systems.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "High-Speed Cognitive Systems: How Polyglots Master Languages in 90 Days",
                        "display_title": "How Polyglots Master New Skills in 90 Days",
                        "cliffhanger": "In episode two, we take this exact retention architecture and translate it into automated software infrastructure that runs your repetitive work on autopilot.",
                    },
                    {
                        "episode": 2,
                        "title": "The Autonomous Task Engine: Decoupled Webhook Pipelines with Zero Maintenance",
                        "display_title": "Build Autonomous Pipelines on Autopilot",
                        "cliffhanger": "In episode three, we connect these automated pipelines directly into your personal balance sheet to build self-funding wealth architecture.",
                    },
                    {
                        "episode": 3,
                        "title": "The Automated Balance Sheet: Index Fund Routing & Tax-Advantaged Compounding",
                        "display_title": "The Automated Wealth & Index Fund Pipeline",
                        "cliffhanger": "In episode four, we dive into high-throughput spreadsheet architecture, showing how modern data models eliminate manual financial tracking forever.",
                    },
                    {
                        "episode": 4,
                        "title": "Modern Spreadsheet Architecture: Dynamic Vectors, XLOOKUP & Fast Models",
                        "display_title": "Stop Using VLOOKUP: Modern Spreadsheets",
                        "cliffhanger": "In our season finale, we assemble all four technical layers into the ultimate 10x career leverage framework that transforms your professional trajectory.",
                    },
                    {
                        "episode": 5,
                        "title": "The 10x Career Leverage Framework: Codifying Your Stack into Systems",
                        "display_title": "The 10x Career Systems Playbook",
                        "cliffhanger": "This concludes our five-part season on The Autonomous Career & Systems Blueprint. Check out the complete series playlist for all five masterclasses.",
                    },
                ],
            },
            2: {
                "series_title": "Zero-Overhead Systems: 5 Production Automation Architectures",
                "category_tag": "Category 1",
                "description": "5 production-grade automation blueprints that eliminate repetitive operational toil with zero server maintenance.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "The Event-Driven Ingestion Node: Catching Webhooks with Strict Schema Contracts",
                        "display_title": "Build an Event-Driven Webhook Ingestion Pipeline",
                        "cliffhanger": "In episode two, we architect deterministic state validation machines that catch payload corruption before it reaches databases.",
                    },
                    {
                        "episode": 2,
                        "title": "Deterministic State Machines: Catching Payload Corruption Before Storage",
                        "display_title": "Deterministic State Machines for Data Integrity",
                        "cliffhanger": "In episode three, we build automated dead-letter queues and exponential retry policies for high-availability integrations.",
                    },
                    {
                        "episode": 3,
                        "title": "Dead-Letter Queues & Backoff Retries: Designing Resilient API Dispatches",
                        "display_title": "Dead-Letter Queues: Resilient Automated Pipelines",
                        "cliffhanger": "In episode four, we connect centralized telemetry logging and automated Slack/Discord alerting nodes.",
                    },
                    {
                        "episode": 4,
                        "title": "Centralized Telemetry Probes: Real-Time Observability for Headless Workflows",
                        "display_title": "Real-Time Observability for Headless Automations",
                        "cliffhanger": "In our season finale, we deploy zero-downtime canary updates across your entire automated pipeline ecosystem.",
                    },
                    {
                        "episode": 5,
                        "title": "Zero-Downtime Infrastructure: Deploying Modular Pipeline Nodes at Scale",
                        "display_title": "Zero-Downtime Automation Architecture at Scale",
                        "cliffhanger": "This concludes Zero-Overhead Systems. Watch all five production blueprints in the official series playlist.",
                    },
                ],
            },
        }

    # Fallback generator for series beyond pre-curated catalog
    default_cat = catalogs.get(series_num)
    if not default_cat:
        series_title = f"{'Historical Turning Points' if channel_id == 'backpage' else 'Systems Architecture Masterclass'} Volume {series_num}"
        cat_tag = "Category 3" if channel_id == "backpage" else "Category 1"
        outlines = []
        for ep in range(1, 6):
            outlines.append({
                "episode": ep,
                "title": f"{series_title}: Part {ep} Deep Dive",
                "display_title": f"{series_title} - Part {ep}",
                "cliffhanger": f"Coming up in Episode {ep+1}..." if ep < 5 else f"This concludes {series_title}.",
            })
        default_cat = {
            "series_title": series_title,
            "category_tag": cat_tag,
            "description": f"Official 5-part web series: {series_title}.",
            "episode_outline": outlines,
        }
    return default_cat


def format_series_video_title(display_title: str, series_title: str, ep_num: int, total_ep: int = 5) -> str:
    """Format title according to: <Clickable Episode Title> | <Series Title> (Ep. X/5) (<= 100 chars)."""
    tag = f" (Ep. {ep_num}/{total_ep})"
    prefix = f" | {series_title}"
    max_title_len = 100 - len(tag) - len(prefix)
    
    if len(display_title) > max_title_len:
        # Trim at clean word boundary
        truncated = display_title[:max_title_len]
        last_space = truncated.rfind(" ")
        if last_space > 20:
            display_title = truncated[:last_space].rstrip(" :-,|")
        else:
            display_title = truncated.rstrip(" :-,|")
            
    candidate = f"{display_title}{prefix}{tag}"
    return candidate[:100]


def get_or_init_series_state(channel_config: Dict[str, Any], force_new: bool = False) -> Dict[str, Any]:
    """Retrieve existing active series state or initialize the next series in the 6-style tournament."""
    cid = channel_config["id"]
    state = load_series_state(cid)

    # If state exists and series is currently active (episodes 1 to 5), preserve it
    if state and not force_new:
        cur_ep = int(state.get("current_episode", 1))
        tot_ep = int(state.get("total_episodes", 5))
        if 1 <= cur_ep <= tot_ep:
            return state

    # Otherwise, start a new series:
    # 1. Sync live analytics and update leaderboard
    lb = sync_series_leaderboard(channel_config)

    # 2. Determine series number and tested styles
    tested_styles = list(state.get("tested_series_styles", [])) if state else []
    prev_series_num = int(state.get("series_number", 0)) if state else 0
    series_num = prev_series_num + 1

    # 3. Style Tournament Rules:
    # Tournament Phase (Series 1-6): Pick next style from SERIES_TOURNAMENT_STYLES not yet in tested_series_styles
    untested = [s for s in SERIES_TOURNAMENT_STYLES if s not in tested_styles]
    winner_style = None

    if untested:
        chosen_style = untested[0]
        print(f"\n[SERIES-TOURNAMENT] Series {series_num} (Exploration Phase: {len(tested_styles)}/6 completed)")
        print(f"  Selected Next Style: '{chosen_style}' (Untested in a 5-episode series)")
    else:
        # All 6 styles have completed a 5-episode series! Select the #1 winning style
        ranked = lb.get("ranked_styles", SERIES_TOURNAMENT_STYLES)
        winner_style = ranked[0]
        chosen_style = winner_style
        w_score = lb["style_stats"][winner_style]["score"]
        print(f"\n[SERIES-TOURNAMENT] Series {series_num} (Finalized Winner Phase)")
        print(f"  All 6 styles tested! Winner style: '{winner_style}' (Score: {w_score}) locked for all future series.")

    # 4. Fetch curated series outline
    cat = get_channel_series_catalog(cid, series_num, chosen_style)

    new_state = {
        "series_number": series_num,
        "series_title": cat["series_title"],
        "series_playlist_id": None,
        "series_style": chosen_style,
        "current_episode": 1,
        "total_episodes": 5,
        "episode_outline": cat["episode_outline"],
        "tested_series_styles": tested_styles,
        "finalized_winner_style": winner_style,
    }

    save_series_state(cid, new_state)
    return new_state


def advance_series_episode(channel_id: str) -> Dict[str, Any]:
    """Advance current_episode upon successful upload, or mark series completed on Ep 5."""
    state = load_series_state(channel_id)
    if not state:
        return {}

    cur = int(state.get("current_episode", 1))
    tot = int(state.get("total_episodes", 5))
    style = state.get("series_style")

    if cur < tot:
        state["current_episode"] = cur + 1
        print(f"[{channel_id}] Series '{state['series_title']}': advanced to Episode {state['current_episode']}/{tot}")
    else:
        # Series Completed!
        tested = list(state.get("tested_series_styles", []))
        if style and style not in tested:
            tested.append(style)
        state["tested_series_styles"] = tested
        state["current_episode"] = tot + 1
        print(f"[{channel_id}] Series '{state['series_title']}' completed all {tot} episodes! Style '{style}' logged as tested.")

    save_series_state(channel_id, state)
    return state


def stamp_thumbnail_badge(thumb_path: Path, ep_num: int, channel_id: str = "backpage") -> bool:
    """Stamp a clean, high-contrast EP 0X corner badge onto _thumb.jpg using Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        if not thumb_path.exists():
            return False

        im = Image.open(thumb_path).convert("RGBA")
        W, H = im.size

        # Create overlay canvas
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        # Badge dimensions & positioning (Top-Right corner)
        badge_w, badge_h = 190, 76
        x0 = W - badge_w - 48
        y0 = 48
        x1 = x0 + badge_w
        y1 = y0 + badge_h
        radius = 18

        # Palette: Dark sleek container with channel accent border
        accent_color = (229, 169, 60, 255) if channel_id == "backpage" else (88, 166, 255, 255)
        bg_color = (15, 20, 28, 235)  # 92% opaque dark slate
        text_color = (255, 255, 255, 255)

        # Draw rounded badge container
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=bg_color, outline=accent_color, width=3)

        # Draw subtle glowing indicator pip
        pip_r = 7
        draw.ellipse([x0 + 24 - pip_r, y0 + badge_h // 2 - pip_r, x0 + 24 + pip_r, y0 + badge_h // 2 + pip_r], fill=accent_color)

        # Text label: "EP 0X"
        text = f"EP 0{ep_num}"
        # Try loading default font or system sans-serif
        font = None
        for font_candidate in [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/SFPro.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ]:
            if os.path.exists(font_candidate):
                try:
                    font = ImageFont.truetype(font_candidate, 36)
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()

        # Center text horizontally & vertically inside badge
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = x0 + 52 + ((badge_w - 52) - tw) // 2
        ty = y0 + (badge_h - th) // 2 - 2

        draw.text((tx, ty), text, font=font, fill=text_color)

        # Composite and save back
        out = Image.alpha_composite(im, overlay).convert("RGB")
        out.save(thumb_path, "JPEG", quality=95)
        print(f"  ✓ Stamped EP 0{ep_num} badge on thumbnail: {thumb_path.name}")
        return True
    except Exception as e:
        print(f"  [Notice] Stamping thumbnail badge skipped: {e}")
        return False


def create_series_playlist(yt, channel_config: Dict[str, Any], series_title: str) -> Optional[str]:
    """Create a public YouTube playlist on Episode 1, gracefully skipping if scope is missing."""
    try:
        body = {
            "snippet": {
                "title": series_title,
                "description": f"Official 5-part web series: {series_title} on {channel_config['name']}. Watch all episodes in chronological order.",
            },
            "status": {
                "privacyStatus": "public",
            },
        }
        res = yt.playlists().insert(part="snippet,status", body=body).execute()
        pid = res.get("id")
        print(f"  ✓ Created YouTube Series Playlist: '{series_title}' (Playlist ID: {pid})")
        return pid
    except Exception as e:
        print(f"  [Notice] YouTube playlist creation skipped (graceful fallback): {e}")
        return None


def add_video_to_playlist(yt, playlist_id: str, video_id: str) -> bool:
    """Append uploaded video into series playlist in chronological order."""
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
        yt.playlistItems().insert(part="snippet", body=body).execute()
        print(f"  ✓ Appended video {video_id} to YouTube Playlist {playlist_id}")
        return True
    except Exception as e:
        print(f"  [Notice] Appending to YouTube playlist skipped (graceful fallback): {e}")
        return False
