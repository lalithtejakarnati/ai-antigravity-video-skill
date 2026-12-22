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
FH = Path(os.environ.get("FACELESS_HOME", Path.home() / ".faceless-shorts"))

CHANNEL_SERIES_STYLES = {
    "backpage": ["block-story", "inside-out", "stick-story", "cutout-collage", "tier-pyramid", "one-take", "body-cam"],
    "promptlogic": ["block-story", "primate-econ", "paint-dude", "bento-ui", "hyper-frame", "manim-math", "chat-drama"],
}


def get_channel_tournament_styles(channel_id: str) -> List[str]:
    cid = "backpage" if "backpage" in channel_id.lower() else ("promptlogic" if "promptlogic" in channel_id.lower() else channel_id.lower())
    return list(CHANNEL_SERIES_STYLES.get(cid, CHANNEL_SERIES_STYLES["backpage"]))


SERIES_TOURNAMENT_STYLES = CHANNEL_SERIES_STYLES["backpage"]


def get_series_state_path(channel_id: str) -> Path:
    FH.mkdir(parents=True, exist_ok=True)
    return FH / f"series_state_{channel_id}.json"


def get_series_leaderboard_path(channel_id: str) -> Path:
    FH.mkdir(parents=True, exist_ok=True)
    return FH / f"series_leaderboard_{channel_id}.json"


def load_series_state(channel_id: str) -> Optional[Dict[str, Any]]:
    p = get_series_state_path(channel_id)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Fallback to history/ if exists
    fallback = HISTORY_DIR / f"series_state_{channel_id}.json"
    if fallback.exists():
        try:
            return json.loads(fallback.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def save_series_state(channel_id: str, state: Dict[str, Any]) -> None:
    p = get_series_state_path(channel_id)
    content = json.dumps(state, indent=2)
    p.write_text(content, encoding="utf-8")
    # Also mirror into workspace history/ for tracking
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    (HISTORY_DIR / f"series_state_{channel_id}.json").write_text(content, encoding="utf-8")


def sync_series_leaderboard(channel_config: Dict[str, Any]) -> Dict[str, Any]:
    """Sync YouTube analytics for published long-form videos and generate a 6-style leaderboard."""
    cid = channel_config["id"]
    t_styles = get_channel_tournament_styles(cid)
    history_file = HISTORY_DIR / f"{cid}_published.json"
    items = []
    if history_file.exists():
        try:
            items = json.loads(history_file.read_text(encoding="utf-8"))
        except Exception:
            items = []

    long_items = [h for h in items if h.get("format") == "long"]

    stats = {}
    for s in t_styles:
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

    ranked = sorted(t_styles, key=lambda s: stats[s]["score"], reverse=True)

    leaderboard = {
        "channel_id": cid,
        "channel_name": channel_config.get("name", cid),
        "total_long_videos": len(long_items),
        "ranked_styles": ranked,
        "style_stats": stats,
    }

    lb_path = get_series_leaderboard_path(cid)
    lb_content = json.dumps(leaderboard, indent=2)
    lb_path.write_text(lb_content, encoding="utf-8")
    # Also mirror into workspace history/
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    (HISTORY_DIR / f"series_leaderboard_{cid}.json").write_text(lb_content, encoding="utf-8")
    return leaderboard


def get_channel_series_catalog(channel_id: str, series_num: int, style: str) -> Dict[str, Any]:
    """Pre-curated, high-retention 5-episode series outlines for each channel and style."""
    cid = "backpage" if "backpage" in channel_id.lower() else "promptlogic"
    if cid == "backpage":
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
                "series_title": "Inside the Breaking Point",
                "category_tag": "Category 4",
                "description": "What actually happens inside the human body and brain the moment you cross survival thresholds—tracked hour by hour across five connected limits.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "72 Hours Without Sleep: What Actually Happens Inside Your Brain",
                        "display_title": "What Happens to Your Body After 72 Hours Without Sleep",
                        "cliffhanger": "At hour seventy-two, the brain forces tiny micro-sleeps while your eyes stay open—so what happens if someone forces themselves awake for eleven straight days?",
                    },
                    {
                        "episode": 2,
                        "title": "11 Days Awake: The 1964 Sleep Deprivation Experiment Autopsy",
                        "display_title": "What Happens If You Stay Awake for 11 Straight Days",
                        "cliffhanger": "Total sleep loss makes a healthy brain hallucinate in broad daylight—but cutting every outside sense to zero rewires reality even faster in thirty days of darkness.",
                    },
                    {
                        "episode": 3,
                        "title": "30 Days in Total Darkness: How Sensory Deprivation Rewires Reality",
                        "display_title": "What Happens to Your Brain in 30 Days of Darkness",
                        "cliffhanger": "Once external light and sound vanish, the brain invents its own signals—next, we go inside your organs when water runs out in just seventy-two hours.",
                    },
                    {
                        "episode": 4,
                        "title": "3 Days Without Water vs 3 Weeks Without Food: The Organ Triage Cascade",
                        "display_title": "Why 3 Days Without Water Breaks the Body Faster Than Food",
                        "cliffhanger": "Every survival clock seems hard-wired to fail within days—except for one medical case where a human heart stopped for eighteen minutes and came back.",
                    },
                    {
                        "episode": 5,
                        "title": "18 Minutes Clinically Dead: How Extreme Cold Hacks the Human Brain",
                        "display_title": "How One Human Survived 18 Minutes Clinically Dead",
                        "cliffhanger": "Every system inside the human body has a hidden breaking point. Watch all five chapters of Inside the Breaking Point in order on our playlist.",
                    },
                ],
            },
            4: {
                "series_title": "Brain Glitches Exposed",
                "category_tag": "Category 4",
                "description": "Five connected deep dives into the hidden cognitive bugs that hijack human perception, memory, fear, and decision-making.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "The Counterfactual Trap: Why Second Place Feels Worse Than Third",
                        "display_title": "Why Your Brain Makes Second Place Feel Like Failure",
                        "cliffhanger": "If an invisible mental comparison can rewrite happiness in milliseconds, what happens when a simple screen pattern rewires your dreams?",
                    },
                    {
                        "episode": 2,
                        "title": "Sensory Afterimages: How Repetitive Loops Hijack Visual Memory",
                        "display_title": "How Repetitive Habits Hijack Your Visual Cortex",
                        "cliffhanger": "Once you see how easily vision absorbs phantom loops, episode three reveals how effortlessly your brain invents entire memories that never happened.",
                    },
                    {
                        "episode": 3,
                        "title": "The False Memory Glitch: How Eyewitness Brains Rewrite the Past",
                        "display_title": "How Your Brain Silently Rewrites Memories Every Night",
                        "cliffhanger": "If memory itself edits reality after the fact, episode four exposes why whole crowds freeze in real-time emergencies.",
                    },
                    {
                        "episode": 4,
                        "title": "The Crowd Freeze Glitch: Why Bystander Brains Lock Up Under Pressure",
                        "display_title": "Why Crowds Freeze When Someone Needs Help Most",
                        "cliffhanger": "In our finale, we trace all four mental bugs to the master illusion—why human confidence peaks right before catastrophic failure.",
                    },
                    {
                        "episode": 5,
                        "title": "The Confidence Illusion: Why Smart Brains Walk Straight Into Traps",
                        "display_title": "Why Smart Brains Walk Straight Into Obvious Traps",
                        "cliffhanger": "That completes Brain Glitches Exposed. Watch all five investigations in chronological order on the channel playlist.",
                    },
                ],
            },
            5: {
                "series_title": "In This Town: Midnight Reality Rules",
                "category_tag": "Category 4",
                "description": "Multi-story 3D surreal 'In This Town / In This World' midnight rule compilations packed with eerie mysteries, absurd humor, and shocking plot twists.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "Never Answer Three Knocks At 3 AM (7 Surreal Town Stories)",
                        "display_title": "Never Answer Three Knocks At 3 AM (Compilation)",
                        "cliffhanger": "Those seven midnight town rules were only night one—in Episode Two, looking up at the sky becomes illegal.",
                    },
                    {
                        "episode": 2,
                        "title": "In This Town, Looking Up Is Strictly Banned (6 World Stories)",
                        "display_title": "Looking Up Is Banned In This Town (Compilation)",
                        "cliffhanger": "In Episode Three, everyone in town is born with one forbidden word tattooed behind their ear.",
                    },
                    {
                        "episode": 3,
                        "title": "You Are Born With One Forbidden Word (6 Bizarre Stories)",
                        "display_title": "Born With One Forbidden Word (6 Town Stories)",
                        "cliffhanger": "In Episode Four, every house has a chalk line no neighbor may cross before sunrise.",
                    },
                    {
                        "episode": 4,
                        "title": "Every House Has A Secret Magic Line (6 Strange World Stories)",
                        "display_title": "Every House Has A Secret Magic Line (Compilation)",
                        "cliffhanger": "In our finale, everyone in the entire town is forced to swap lives every single morning at eight sharp.",
                    },
                    {
                        "episode": 5,
                        "title": "In This World, You Swap Lives Daily (7 Finale Town Stories)",
                        "display_title": "You Swap Lives Daily In This World (Finale)",
                        "cliffhanger": "This concludes In This Town: Midnight Reality Rules. Binge all five chapters on our official playlist.",
                    },
                ],
            },
            6: {
                "series_title": "In This World: Unbroken Secret Rules",
                "category_tag": "Category 4",
                "description": "Multi-story 3D surreal 'In This Town / In This World' anthologies filled with uncanny neighborhood laws, clever loopholes, and twist endings.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "In This Town, Nobody Can Breathe Outdoors After Noon (6 Stories)",
                        "display_title": "Hold Your Breath Past Noon (6 Town Stories)",
                        "cliffhanger": "Survival rules tighten even more in Episode Two, where the entire town wakes up trapped inside one endless yellow school bus.",
                    },
                    {
                        "episode": 2,
                        "title": "In This Town, Everyone Lives Inside One Moving Bus (6 Stories)",
                        "display_title": "Everyone Lives Inside One Bus (Compilation)",
                        "cliffhanger": "In Episode Three, speaking a single kind lie turns every clock in the neighborhood backward by ten years.",
                    },
                    {
                        "episode": 3,
                        "title": "In This World, The Sun Only Rises If Someone Laughs (6 Stories)",
                        "display_title": "The Sun Only Rises When Someone Laughs (6 Stories)",
                        "cliffhanger": "Next in Episode Four, every broken promise leaves an unbreakable floating padlock over your head.",
                    },
                    {
                        "episode": 4,
                        "title": "Every Broken Promise Spawns A Floating Padlock (6 Town Stories)",
                        "display_title": "Floating Padlocks Over Everyone's Head (6 Stories)",
                        "cliffhanger": "In our finale, whoever turns eighteen wakes up inside a quiet room where memories can be traded like baseball cards.",
                    },
                    {
                        "episode": 5,
                        "title": "In This World, Memories Trade Like Cards (7 Finale Town Stories)",
                        "display_title": "Memories Trade Like Cards (Finale Compilation)",
                        "cliffhanger": "This concludes In This World: Unbroken Secret Rules. Watch all five chapters in order on our playlist.",
                    },
                ],
            },
        }

        catalogs[7] = {
            "series_title": "The Clockmaker's Ledger",
            "category_tag": "Category 4",
            "description": "A connected 5-episode mystery in Cedar Creek where every spoken promise binds a golden thread—and uncovering the truth threatens everyone Leo and Maya trust.",
            "episode_outline": [
                {
                    "episode": 1,
                    "act_role": "Episode 1: World & Characters",
                    "title": "The Golden Thread on Cedar Street",
                    "display_title": "Every Promise Binds Your Wrist in Gold",
                    "focus_characters": ["leo", "maya", "owen", "marta"],
                    "setting": "daylight_town",
                    "cliffhanger": "Leo's wrist thread snaps toward Old Marta's locked archive—leading straight into three unopened envelopes waiting inside Room Nine.",
                },
                {
                    "episode": 2,
                    "act_role": "Episode 2: Escalating Complications",
                    "title": "Three Unopened Envelopes in Room Nine",
                    "display_title": "Three Locked Envelopes in Room Nine",
                    "focus_characters": ["leo", "maya", "owen", "caleb"],
                    "setting": "classroom_warm",
                    "cliffhanger": "Councilman Caleb seals the hallway before Owen finishes copying the dates—leaving Maya clutching a key stamped with Marta's initials.",
                },
                {
                    "episode": 3,
                    "act_role": "Episode 3: Revelations & Relationship Shift",
                    "title": "Why Marta Hid the Brass Key",
                    "display_title": "The Secret Marta Hid Under Room Nine",
                    "focus_characters": ["maya", "marta", "leo", "caleb"],
                    "setting": "twilight_plaza",
                    "cliffhanger": "Marta confesses why the Amber Plaza clock stopped twenty years ago, fracturing Maya's trust right as the evening bell begins counting down.",
                },
                {
                    "episode": 4,
                    "act_role": "Episode 4: Climax & Hard Choices",
                    "title": "Midnight Strike at the Amber Plaza",
                    "display_title": "Twelve Seconds Before the Plaza Freezes",
                    "focus_characters": ["leo", "maya", "owen", "caleb", "marta"],
                    "setting": "twilight_plaza",
                    "cliffhanger": "With Caleb blocking the tower stairs, Leo must decide whether to trade his own family ledger to free Maya and Owen before midnight.",
                },
                {
                    "episode": 5,
                    "act_role": "Episode 5: Resolution & Aftermath",
                    "title": "Before the Last Lantern Burns Out",
                    "display_title": "How Cedar Creek Broke the Golden Thread",
                    "focus_characters": ["leo", "maya", "owen", "marta", "caleb"],
                    "setting": "daylight_town",
                    "cliffhanger": "This concludes The Clockmaker's Ledger. Watch all five connected chapters in order on our official series playlist.",
                },
            ],
        }
        catalogs[8] = {
            "series_title": "The Lantern Keepers of Maple Bend",
            "category_tag": "Category 4",
            "description": "A 5-part mystery following Leo, Maya, and Owen through foggy Maple Bend, where unlit dusk lanterns trade true memories until daylight honesty sets them free.",
            "episode_outline": [
                {
                    "episode": 1,
                    "act_role": "Episode 1: World & Characters",
                    "title": "The Boy Who Walked Past Dusk",
                    "display_title": "Never Walk Home Without a Lit Lantern",
                    "focus_characters": ["leo", "maya", "owen"],
                    "setting": "daylight_town",
                    "cliffhanger": "Owen notices an empty third seat on Bus Twelve carrying a brass lantern nobody remembers packing.",
                },
                {
                    "episode": 2,
                    "act_role": "Episode 2: Escalating Complications",
                    "title": "Chalk Lines Along Cedar Porch",
                    "display_title": "Chalk Lines That Keep Secrets Outside",
                    "focus_characters": ["maya", "owen", "marta", "leo"],
                    "setting": "home_living",
                    "cliffhanger": "Someone erases the chalk barrier outside Marta's porch overnight, pulling Leo's oldest memory into the mist.",
                },
                {
                    "episode": 3,
                    "act_role": "Episode 3: Revelations & Relationship Shift",
                    "title": "The Archive of Borrowed Voices",
                    "display_title": "The Hidden Vault of Borrowed Voices",
                    "focus_characters": ["marta", "maya", "leo", "caleb"],
                    "setting": "twilight_plaza",
                    "cliffhanger": "Inside the cedar vault, Maya hears her missing brother's voice—proving Caleb altered the town ordinance ledger.",
                },
                {
                    "episode": 4,
                    "act_role": "Episode 4: Climax & Hard Choices",
                    "title": "When the Fog Swallowed Bus Twelve",
                    "display_title": "Trapped Inside Bus Twelve at Midnight",
                    "focus_characters": ["leo", "maya", "owen", "caleb"],
                    "setting": "bus_interior",
                    "cliffhanger": "Only one lantern still burns aboard Bus Twelve, forcing Leo and Maya to speak the truth they kept hidden from each other.",
                },
                {
                    "episode": 5,
                    "act_role": "Episode 5: Resolution & Aftermath",
                    "title": "Lanterns Lit at Sunrise",
                    "display_title": "Every Memory Returned at Sunrise",
                    "focus_characters": ["leo", "maya", "owen", "marta", "caleb"],
                    "setting": "park_path",
                    "cliffhanger": "This concludes The Lantern Keepers of Maple Bend. Watch all five chapters in order on our series playlist.",
                },
            ],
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
            3: {
                "series_title": "The Autopilot Machine",
                "category_tag": "Category 2",
                "description": "Two $80K earners compared from Year 1 to Year 30—showing how automated money routing and AI leverage compound into early freedom.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "Year 1 Paycheck Architecture: Why Two $80K Earners End Up Millions Apart",
                        "display_title": "Why Two $80K Earners End Up Millions Apart (Year 1)",
                        "cliffhanger": "Fixing paycheck leaks in year one saves thousands—but by year five, hidden advisory fees and tax brackets silently devour thirty percent of every raise.",
                    },
                    {
                        "episode": 2,
                        "title": "Year 5 Tax & Fee Arbitrage: Stopping the 30% Silent Wealth Drain",
                        "display_title": "The Hidden Tax Trap Eating 30% of Your Raises (Year 5)",
                        "cliffhanger": "Both earners enter year ten with starkly different portfolios—right before a brutal forty-percent market crash hits in episode three.",
                    },
                    {
                        "episode": 3,
                        "title": "Year 10 Crash Stress Test: Surviving a 40% Drop Without Selling",
                        "display_title": "What Happens to Your Portfolio in a 40% Crash (Year 10)",
                        "cliffhanger": "Surviving the year-ten crash unlocks the strangest mathematical flip in finance—the exact year your money earns more than your job.",
                    },
                    {
                        "episode": 4,
                        "title": "Year 20 Crossover Point: When Compounding Out-Earns Your Salary",
                        "display_title": "The Exact Year Your Money Out-Earns Your Job (Year 20)",
                        "cliffhanger": "Once compounding crosses living expenses, year thirty reveals the final scoreboard—and the exact math to retire fifteen years early.",
                    },
                    {
                        "episode": 5,
                        "title": "Year 30 Final Scoreboard: The Exact Math to Retire 15 Years Early",
                        "display_title": "Year 30 Scoreboard: Retiring 15 Years Early on $80K",
                        "cliffhanger": "That completes the 30-year simulation of The Autopilot Machine. Watch all five chapters in order on our playlist.",
                    },
                ],
            },
            4: {
                "series_title": "Zero to AI Income Engine",
                "category_tag": "Category 1",
                "description": "A 5-part connected build turning free AI tools into a one-person automated research, delivery, and billing machine from Day 1 to Day 30.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "Day 1 AI Research Agent: Automating Daily Market Briefs for Free",
                        "display_title": "Day 1: Building a Free AI Agent That Works Overnight",
                        "cliffhanger": "Our Day 1 agent pulls great research until a single rate-limit timeout wipes its run—in episode two, we fix silent workflow crashes forever.",
                    },
                    {
                        "episode": 2,
                        "title": "Day 7 Bulletproof Flows: Stopping Silent Crashes & Lost Data",
                        "display_title": "Day 7: Stopping Silent Crashes in AI Automations",
                        "cliffhanger": "Now the workflow never drops a run, but it still forgets yesterday's client facts—next, we add free local memory without bloated API bills.",
                    },
                    {
                        "episode": 3,
                        "title": "Day 14 Free Local Memory: Giving Your AI Agent Zero-Cost Context",
                        "display_title": "Day 14: Giving AI Perfect Memory Without API Bills",
                        "cliffhanger": "With reliable memory wired in, episode four connects automated invoicing, PDF reports, and payout alerts so the machine earns while you sleep.",
                    },
                    {
                        "episode": 4,
                        "title": "Day 21 Automated Cashflow: Connecting Invoices, Sheets & Alerts",
                        "display_title": "Day 21: Automating Client Reports & Payout Alerts",
                        "cliffhanger": "In our finale, we push ten thousand live tasks through the entire Day 1 to Day 21 engine to see what survives.",
                    },
                    {
                        "episode": 5,
                        "title": "Day 30 Load Test: The Complete One-Person AI Machine at Scale",
                        "display_title": "Day 30: Stress-Testing a 1-Person AI Income Machine",
                        "cliffhanger": "This concludes Zero to AI Income Engine. Watch the complete 30-day build sequence on our official playlist.",
                    },
                ],
            },
            5: {
                "series_title": "In This Simulation: Glitch World Rules",
                "category_tag": "Category 1",
                "description": "Multi-story 3D surreal sci-fi & simulation compilations exploring strange digital world rules, weird money loopholes, and shocking twists.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "In This World, Deleting Files Erases Real Memories (6 Stories)",
                        "display_title": "Deleting Files Erases Real Memories (Compilation)",
                        "cliffhanger": "Six surreal server rules down—next in Episode Two, every extra hour of sleep pays real cash into your bank account.",
                    },
                    {
                        "episode": 2,
                        "title": "In This City, You Are Paid $500 An Hour To Sleep (6 Stories)",
                        "display_title": "Paid $500 An Hour To Sleep (6 Unreal Stories)",
                        "cliffhanger": "In Episode Three, floating price tags hover over every object—and even friendships have an expiration countdown.",
                    },
                    {
                        "episode": 3,
                        "title": "What If AI Chose Your Entire Life At Age Eighteen? (6 Stories)",
                        "display_title": "AI Chooses Your Entire Life (6 Surreal Stories)",
                        "cliffhanger": "Next in Episode Four, coding typos take real cash directly out of your digital wallet.",
                    },
                    {
                        "episode": 4,
                        "title": "In This World, Coding Errors Charge Real Cash (6 Simulation Stories)",
                        "display_title": "Coding Errors Charge Real Cash (Compilation)",
                        "cliffhanger": "In our finale, everyone in the city is granted twenty-four hours of infinite IQ—and nobody uses it the same way.",
                    },
                    {
                        "episode": 5,
                        "title": "24 Hours Of Infinite IQ Inside Simulation Zero (Finale Compilation)",
                        "display_title": "24 Hours Of Infinite IQ (Finale Compilation)",
                        "cliffhanger": "This concludes In This Simulation: Glitch World Rules. Watch all five episodes in order on our playlist.",
                    },
                ],
            },
            6: {
                "series_title": "In This World: Hidden Simulation Laws",
                "category_tag": "Category 2",
                "description": "Multi-story 3D surreal simulation anthology compilations where bizarre sci-fi laws govern money, time, gravity, and human choices.",
                "episode_outline": [
                    {
                        "episode": 1,
                        "title": "In This World, You Can Buy Extra Hours From The Future (6 Stories)",
                        "display_title": "Buy Extra Hours From The Future (6 Stories)",
                        "cliffhanger": "Next in Episode Two, every jump inside this city costs ten digital dollars due to gravity tax.",
                    },
                    {
                        "episode": 2,
                        "title": "What If Gravity Cost Ten Dollars Per Minute? (6 Unreal Stories)",
                        "display_title": "Gravity Costs Ten Dollars Per Minute (Compilation)",
                        "cliffhanger": "In Episode Three, only one kid inside an entire metropolis remembers how to write code after an update wipes the cloud.",
                    },
                    {
                        "episode": 3,
                        "title": "In This Town, Only One Kid Still Knows Code (6 Surreal Stories)",
                        "display_title": "Only One Kid Still Knows Code (6 Stories)",
                        "cliffhanger": "In Episode Four, your bank balance literally serves as your battery charge for staying awake.",
                    },
                    {
                        "episode": 4,
                        "title": "In This World, Time Runs Directly On Your Bank Card (6 Stories)",
                        "display_title": "Time Runs On Your Bank Card (6 Unreal Stories)",
                        "cliffhanger": "In our finale, every spoken lie subtracts one experience level from your glowing HUD overhead.",
                    },
                    {
                        "episode": 5,
                        "title": "What If Every Lie Subtracted One Level Overhead? (Finale Stories)",
                        "display_title": "Every Lie Subtracts One Level (Finale Compilation)",
                        "cliffhanger": "This concludes In This World: Hidden Simulation Laws. Binge all five chapters on our official playlist.",
                    },
                ],
            },
        }
        catalogs[4] = {
            "series_title": "In This Simulation: Unreal World Rules",
            "category_tag": "Category 1",
            "description": "Multi-story 3D surreal sci-fi & simulation anthology compilations featuring bizarre world rules, hidden consequences, and shocking plot twists.",
            "episode_outline": [
                {
                    "episode": 1,
                    "title": "In This World, You Earn $100 Every Blink (6 Unreal Stories Compilation)",
                    "display_title": "In This World You Earn $100 Per Blink (Compilation)",
                    "cliffhanger": "Six surreal rules down—next in Episode Two, every lie costs $1,000 straight out of your bank account.",
                },
                {
                    "episode": 2,
                    "title": "In This City, Every Lie Costs $1,000 (6 Surreal Stories Compilation)",
                    "display_title": "In This City Every Lie Costs $1,000 (Compilation)",
                    "cliffhanger": "In Episode Three, everyone wakes up with a glowing Life Level HUD hovering above their head.",
                },
                {
                    "episode": 3,
                    "title": "What If Everyone Had A Life Level HUD? (6 Strange World Stories)",
                    "display_title": "Everyone Has A Life Level HUD (6 Stories)",
                    "cliffhanger": "In Episode Four, phones start showing tomorrow's mistakes twenty-four hours early.",
                },
                {
                    "episode": 4,
                    "title": "What If Your Phone Showed Tomorrow? (6 AI & Glitch Stories)",
                    "display_title": "Your Phone Shows Tomorrow (6 Surreal Stories)",
                    "cliffhanger": "In our finale, every citizen is born with 1,000 Luck Points—and running out changes reality forever.",
                },
                {
                    "episode": 5,
                    "title": "In This World, Everyone Starts With 1000 Luck (Season Finale Stories)",
                    "display_title": "Everyone Starts With 1000 Luck (Finale Compilation)",
                    "cliffhanger": "This concludes In This Simulation: Unreal World Rules. Binge all five chapters on our official playlist.",
                },
            ],
        }
        catalogs[7] = {
            "series_title": "The Daylight Ledger",
            "category_tag": "Category 1",
            "description": "A 5-part connected sci-fi systems drama following builders Kai, Zoe, and Liam as honest craftsmanship collides with Director Todd's rigged daylight scoreboard.",
            "episode_outline": [
                {
                    "episode": 1,
                    "act_role": "Episode 1: World & Characters",
                    "title": "The Zero-Error Morning at Studio Four",
                    "display_title": "When Every Honest Hour Shows Overhead",
                    "focus_characters": ["kai", "zoe", "liam"],
                    "setting": "lab_studio",
                    "cliffhanger": "Kai catches Liam's ledger badge ticking upward while nobody is at his desk—pointing straight toward Todd's locked server room.",
                },
                {
                    "episode": 2,
                    "act_role": "Episode 2: Escalating Complications",
                    "title": "Why Todd Locked the Daylight Server",
                    "display_title": "Todd Locked the Daylight Server at Noon",
                    "focus_characters": ["kai", "zoe", "todd", "liam"],
                    "setting": "lab_studio",
                    "cliffhanger": "Todd freezes Studio Four's deployment permissions until tomorrow's audit, while Zoe spots Nora's erased signature in the source logs.",
                },
                {
                    "episode": 3,
                    "act_role": "Episode 3: Revelations & Relationship Shift",
                    "title": "Nora's Unlisted Whiteboard Blueprint",
                    "display_title": "The Blueprint Nora Hid From Director Todd",
                    "focus_characters": ["zoe", "nora", "kai", "liam"],
                    "setting": "classroom_warm",
                    "cliffhanger": "Liam confesses why he accepted Todd's shortcut—splitting the team hours before the city-wide rollback triggers.",
                },
                {
                    "episode": 4,
                    "act_role": "Episode 4: Climax & Hard Choices",
                    "title": "Sixty Seconds Before the Audit Rollback",
                    "display_title": "Sixty Seconds Before Studio Four Wipes",
                    "focus_characters": ["kai", "zoe", "liam", "nora", "todd"],
                    "setting": "lab_studio",
                    "cliffhanger": "With the board audit live, Kai must decide between exposing Liam's badge or sacrificing his own studio charter to protect the team.",
                },
                {
                    "episode": 5,
                    "act_role": "Episode 5: Resolution & Aftermath",
                    "title": "Glass Doors Open at Noon",
                    "display_title": "How Studio Four Rebuilt the Daylight Ledger",
                    "focus_characters": ["kai", "zoe", "liam", "nora", "todd"],
                    "setting": "daylight_town",
                    "cliffhanger": "This concludes The Daylight Ledger. Watch all five connected episodes in order on our official playlist.",
                },
            ],
        }
        catalogs[8] = {
            "series_title": "Gridline Academy",
            "category_tag": "Category 1",
            "description": "At sunlit Gridline Academy, teaching a classmate unlocks shared brass badges while selfish shortcuts lock the doors—testing Kai, Zoe, and Liam across five linked episodes.",
            "episode_outline": [
                {
                    "episode": 1,
                    "act_role": "Episode 1: World & Characters",
                    "title": "The Unshared Equation on Desk Twelve",
                    "display_title": "Teaching Someone Unlocks Every Locked Door",
                    "focus_characters": ["kai", "zoe", "liam"],
                    "setting": "classroom_warm",
                    "cliffhanger": "Desk Twelve displays a formula nobody in class recognizes—signed with Nora's old mentor emblem.",
                },
                {
                    "episode": 2,
                    "act_role": "Episode 2: Escalating Complications",
                    "title": "Detour Through the Daylight Bus",
                    "display_title": "Locked Out on the Morning Commute",
                    "focus_characters": ["kai", "liam", "zoe", "todd"],
                    "setting": "bus_interior",
                    "cliffhanger": "Todd's new solo-ranking update traps honest teammates behind locked courtyard gates on the ride to Studio Four.",
                },
                {
                    "episode": 3,
                    "act_role": "Episode 3: Revelations & Relationship Shift",
                    "title": "When Zoe Caught the Hidden Drift",
                    "display_title": "Zoe Uncovers the Hidden Ranking Bug",
                    "focus_characters": ["zoe", "nora", "kai", "liam"],
                    "setting": "park_path",
                    "cliffhanger": "Zoe discovers Nora engineered the Academy gates to fail whenever fear replaces collaboration—right as Liam disappears with the prototype.",
                },
                {
                    "episode": 4,
                    "act_role": "Episode 4: Climax & Hard Choices",
                    "title": "The Final Compile Before Sunset",
                    "display_title": "One Shared Fix Before the Bell Rings",
                    "focus_characters": ["kai", "zoe", "liam", "nora", "todd"],
                    "setting": "lab_studio",
                    "cliffhanger": "Kai and Liam reunite under pressure, forced to teach the entire hall in sixty seconds before the gates seal for good.",
                },
                {
                    "episode": 5,
                    "act_role": "Episode 5: Resolution & Aftermath",
                    "title": "What Every Builder Left Behind",
                    "display_title": "Why Gridline Academy Unlocked Forever",
                    "focus_characters": ["kai", "zoe", "liam", "nora", "todd"],
                    "setting": "daylight_town",
                    "cliffhanger": "This concludes Gridline Academy. Watch all five chapters in order on our series playlist.",
                },
            ],
        }
    if cid == "backpage":
        catalogs[4] = {
            "series_title": "In This Town: Forbidden World Rules",
            "category_tag": "Category 4",
            "description": "Multi-story 3D surreal 'In This Town / In This World' story compilations packed with bizarre rules, unexpected humor, and jaw-dropping plot twists.",
            "episode_outline": [
                {
                    "episode": 1,
                    "title": "In This Town, You Get 1,000,000 Steps (7 Forbidden World Stories)",
                    "display_title": "In This Town You Get 1,000,000 Steps (Compilation)",
                    "cliffhanger": "Those seven bizarre town rules were only the warmup—in Episode Two, lying turns your skin neon blue.",
                },
                {
                    "episode": 2,
                    "title": "In This World, Everyone Sees Your Lies (6 Bizarre Town Stories)",
                    "display_title": "Everyone Sees Your Lies (6 Town Stories)",
                    "cliffhanger": "In Episode Three, a whole classroom learns why nobody may ever be the last to leave Room Nine.",
                },
                {
                    "episode": 3,
                    "title": "Never Be The Last To Leave Room Nine (6 Surreal Town Stories)",
                    "display_title": "Never Leave Room Nine Last (6 Stories Compilation)",
                    "cliffhanger": "In Episode Four, every resident wakes up after midnight—where falling asleep triggers a silent countdown.",
                },
                {
                    "episode": 4,
                    "title": "In This Town, Sleep Is Illegal At Midnight (6 Strange Rules)",
                    "display_title": "Sleep Is Illegal At Midnight (6 Stories)",
                    "cliffhanger": "In our season finale, shadows detach at noon and start making decisions for their humans.",
                },
                {
                    "episode": 5,
                    "title": "In This World, Your Shadow Controls You (7 Finale Town Stories)",
                    "display_title": "Your Shadow Controls You (Finale Compilation)",
                    "cliffhanger": "This concludes In This Town: Forbidden World Rules. Binge all five episodes on our official playlist.",
                },
            ],
        }

    # Endless coherent 5-act arc generator for Series 9+ beyond pre-curated catalog
    default_cat = catalogs.get(series_num)
    if not default_cat:
        arc_roles = [
            "Episode 1: World & Characters",
            "Episode 2: Escalating Complications",
            "Episode 3: Revelations & Relationship Shift",
            "Episode 4: Climax & Hard Choices",
            "Episode 5: Resolution & Aftermath",
        ]
        if cid == "backpage":
            coherent_arcs = [
                {
                    "title": "The Chalk Map of Willow Crossing",
                    "desc": "A 5-part mystery where Leo, Maya, and Owen trace shifting chalk streets across Willow Crossing to stop Old Marta's forgotten pact from erasing the town.",
                    "episodes": [
                        ("The Street That Moves Before Dawn", "The Street That Moves Every Morning", "Leo and Maya mark a vanishing alley on Cedar Street—discovering Owen's stopwatch freezes whenever the street shifts."),
                        ("Seven Chalk Marks on Oak Hall", "Why Nobody Crosses Oak Hall at Dusk", "Councilman Caleb orders every chalk map washed clean before inspection, trapping Maya's clues inside the town hall."),
                        ("What Old Marta Left Inside Lockbox Four", "Marta's Hidden Lockbox Changes Everything", "Maya confronts Marta over an old photograph, shaking the crew's trust right as the evening bell tolls early."),
                        ("When the Crossing Roads Locked Shut", "Trapped Between Shifting Roads at Midnight", "With all three exits sealed, Leo chooses to hand over his family compass so Owen and Maya can cross safely."),
                        ("Where Every Chalk Road Leads Home", "How Willow Crossing Opened Its Roads", "At sunrise, the town's divided streets lock into one sunlit path as Marta and Caleb face the truth together."),
                    ],
                },
                {
                    "title": "The Quiet Charter of Pinewood",
                    "desc": "A connected 5-episode drama following Leo, Maya, and Owen as whispered promises turn into solid brass keys across Pinewood.",
                    "episodes": [
                        ("The Key Forged From One Promise", "Every Honest Promise Forges a Brass Key", "Leo breaks a minor curfew and watches an unlabelled key appear on his desk—leading straight to Maya's locker."),
                        ("Why Pinewood Froze Every Clock at Eight", "Why Every Clock Stopped at Eight", "Caleb confiscates spare keys across town while Owen realizes the stopped clocks are counting toward a hidden assembly."),
                        ("The Truth Behind Caleb's First Charter", "The Secret Inside Caleb's Original Charter", "Marta reveals Caleb signed the curfew to hide a childhood mistake—forcing Maya and Leo to choose sides."),
                        ("The Locked Bell Tower at Twilight", "Sixty Seconds Inside the Locked Bell Tower", "Alarms echo across Twilight Plaza as Owen races the countdown while Leo protects the last key."),
                        ("The Morning Every Door Stayed Unlocked", "Why Pinewood Unlocked Every Door", "A selfless confession opens the bell tower cleanly, healing old scars and ending the silent curfew."),
                    ],
                },
            ]
            cat_tag = "Category 4"
            settings = ["daylight_town", "classroom_warm", "twilight_plaza", "bus_interior", "park_path"]
            cast_list = ["leo", "maya", "owen", "marta", "caleb"]
        else:
            coherent_arcs = [
                {
                    "title": "The Shared Compiler",
                    "desc": "A 5-part daylight sci-fi story where Kai, Zoe, and Liam debug a city-wide work ledger that rewards honest mentorship and locks out selfish shortcuts.",
                    "episodes": [
                        ("The First Shared Build in Studio Four", "Why Shared Code Doubles Everyone's Progress", "Kai and Zoe wire a transparent study compiler that boosts Liam's speed—catching Director Todd's watchful eye."),
                        ("When Todd Froze the Morning Bus Pass", "Todd Blocks the Team's Studio Access", "Todd deploys a solo-credit patch that locks collaborators out of the morning shuttle and Studio Four."),
                        ("Nora's Comment Inside Line Forty-Two", "The Secret Message Hidden in Line Forty-Two", "Zoe uncovers Nora's original design note just as Liam admits he tested Todd's shortcut under pressure."),
                        ("Ninety Seconds Before the System Merge", "Ninety Seconds Before the Ledger Locks", "Every studio screen dims toward lockout while Kai risks his own prototype to restore Liam's clean branch."),
                        ("Open Source at Sunrise", "How Studio Four Won Without Shortcuts", "With the full team reunited, honest mentorship unlocks the city ledger cleanly for every builder."),
                    ],
                },
                {
                    "title": "The Time-Bank Accord",
                    "desc": "A 5-episode daylight adventure following Kai, Zoe, and Liam as saved hours trade like currency—until Todd's hidden fee threatens everyone's weekend.",
                    "episodes": [
                        ("The Minute Jar on Zoe's Workbench", "How Saved Minutes Became Real Currency", "Zoe and Kai discover their shared focus timer mints real daylight hours—and Liam accidentally spends an hour too far."),
                        ("The Missing Hour on the Afternoon Bus", "Where Everyone's Missing Hour Went", "Commuters wake up short sixty minutes while Todd launches an express pass that drains junior builders dry."),
                        ("Why Nora Walked Out of Vault Twelve", "Why Nora Abandoned the Time Bank", "Nora confronts Todd's metric obsession, forcing Kai to reconcile with Liam before the ledger tips."),
                        ("Zero Minutes Left Before the Bell", "Racing the Clock at Zero Minutes Left", "Liam steps up under intense pressure, holding the manual bypass open while Kai rewrites the unfair fee rule."),
                        ("Hours Returned to Every Bench", "How Every Saved Hour Returned at Noon", "The rigged fee dissolves in bright daylight, leaving Studio Four stronger and honest with one another."),
                    ],
                },
            ]
            cat_tag = "Category 1"
            settings = ["lab_studio", "bus_interior", "classroom_warm", "twilight_plaza", "daylight_town"]
            cast_list = ["kai", "zoe", "liam", "nora", "todd"]

        arc = coherent_arcs[(series_num - 9) % len(coherent_arcs)]
        cycle_idx = (series_num - 9) // len(coherent_arcs)
        series_title = arc["title"] if cycle_idx == 0 else f"{arc['title']}: Chapter {cycle_idx + 1}"
        outlines = []
        for ep in range(1, 6):
            raw_t, disp_t, cliff = arc["episodes"][ep - 1]
            outlines.append({
                "episode": ep,
                "act_role": arc_roles[ep - 1],
                "title": raw_t,
                "display_title": disp_t,
                "focus_characters": cast_list[:4] if ep < 4 else cast_list,
                "setting": settings[ep - 1],
                "cliffhanger": (
                    cliff
                    if ep < 5
                    else f"{cliff} This concludes {series_title}. Watch all five connected episodes in chronological order on our playlist."
                ),
            })
        default_cat = {
            "series_title": series_title,
            "category_tag": cat_tag,
            "description": arc["desc"],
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


def _get_locked_winner_style(channel_id: str) -> Optional[str]:
    """Return locked winning style ID from history/style_winners.json or channel default."""
    try:
        from scripts.experiment_engine import get_locked_winner, CHANNEL_DEFAULT_WINNERS, _norm_cid
        cid = _norm_cid(channel_id)
        locked = get_locked_winner(cid, "longform")
        if locked and locked.get("winning_style_id"):
            return locked["winning_style_id"]
        return CHANNEL_DEFAULT_WINNERS.get(cid)
    except Exception:
        return "inside-out" if "backpage" in channel_id.lower() else ("primate-econ" if "promptlogic" in channel_id.lower() else None)


def _clean_episode_title(raw_title: str, fallback: str = "") -> str:
    """Strip legacy anthology/compilation tags from episode titles while preserving creative wording."""
    text = str(raw_title or "").strip()
    text = re.sub(
        r"\s*\((?:[^)]*(?:stories|compilation|finale)[^)]*)\)\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    text = re.sub(r"\b(?:finale\s+)?compilation\b", "", text, flags=re.IGNORECASE).strip(" :-,|")
    return text or fallback or "Untitled Chapter"


def _sanitize_episode_outline(outline: Any, series_title: str = "") -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    if not isinstance(outline, list):
        return cleaned
    for idx, item in enumerate(outline, start=1):
        if not isinstance(item, dict):
            continue
        copy_item = dict(item)
        ep_num = int(copy_item.get("episode", idx) or idx)
        fallback = f"{series_title or 'Series'} Chapter {ep_num}"
        copy_item["title"] = _clean_episode_title(copy_item.get("title", ""), fallback)
        copy_item["display_title"] = _clean_episode_title(copy_item.get("display_title", ""), copy_item["title"])
        cleaned.append(copy_item)
    return cleaned


def _story_bible_module():
    try:
        from scripts import story_bible
        return story_bible
    except ImportError:  # pragma: no cover - direct scripts/ execution
        import story_bible
        return story_bible


def get_series_story_bible(
    channel_config: Dict[str, Any] | str,
    series_state: Optional[Dict[str, Any]] = None,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Load or initialize the Story Bible linked to the active series."""
    sb = _story_bible_module()
    cid = channel_config if isinstance(channel_config, str) else channel_config.get("id", "backpage")
    state = series_state if series_state is not None else load_series_state(cid)
    cfg = {"id": cid, "name": cid} if isinstance(channel_config, str) else channel_config
    return sb.get_or_create_story_bible(
        cfg,
        state,
        path=path,
        history_dir=history_dir if history_dir is not None else HISTORY_DIR,
    )


def get_episode_story_context(
    channel_config: Dict[str, Any] | str,
    series_state: Optional[Dict[str, Any]] = None,
    episode_num: Optional[int] = None,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Return integrated series + Story Bible context for script generation."""
    cid = channel_config if isinstance(channel_config, str) else channel_config.get("id", "backpage")
    state = series_state if series_state is not None else (load_series_state(cid) or {})
    ep = int(episode_num or state.get("current_episode", 1) or 1)
    bible = get_series_story_bible(channel_config, series_state=state, path=path, history_dir=history_dir)
    outline = _sanitize_episode_outline(state.get("episode_outline") or [], str(bible.get("series_title") or state.get("series_title") or ""))
    ep_item = next((e for e in outline if int(e.get("episode", 0)) == ep), {})
    ep_sum = next((s for s in bible.get("episode_summaries", []) if int(s.get("episode", 0)) == ep), {})
    return {
        "series_number": int(state.get("series_number", bible.get("series_number", 1))),
        "series_id": bible.get("series_id"),
        "series_title": bible.get("series_title") or state.get("series_title"),
        "episode": ep,
        "total_episodes": int(state.get("total_episodes", 5)),
        "act_role": ep_item.get("act_role") or ep_sum.get("act_role") or "",
        "episode_title": _clean_episode_title(ep_item.get("title") or ep_sum.get("title") or "", f"Chapter {ep}"),
        "display_title": _clean_episode_title(ep_item.get("display_title") or ep_item.get("title") or ep_sum.get("title") or "", f"Chapter {ep}"),
        "cliffhanger": ep_item.get("cliffhanger", ""),
        "characters": bible.get("characters", []),
        "relationships": bible.get("relationships", []),
        "world_rules": bible.get("world_rules", []),
        "unresolved_plot_points": bible.get("unresolved_plot_points", []),
        "tone_profile": bible.get("tone_profile", {}),
        "bible": bible,
    }


def get_or_init_series_state(channel_config: Dict[str, Any], force_new: bool = False) -> Dict[str, Any]:
    """Retrieve existing active series state or initialize next series locked to channel winner."""
    cid = channel_config["id"]
    state = load_series_state(cid)
    locked_winner = _get_locked_winner_style(cid)

    # If state exists and series is currently active (episodes 1 to 5), preserve it and enforce locked winner
    if state and not force_new:
        cur_ep = int(state.get("current_episode", 1))
        tot_ep = int(state.get("total_episodes", 5))
        if 1 <= cur_ep <= tot_ep:
            changed = False
            san_outline = _sanitize_episode_outline(
                state.get("episode_outline") or [],
                str(state.get("series_title") or ""),
            )
            if san_outline != (state.get("episode_outline") or []):
                state["episode_outline"] = san_outline
                changed = True
            if locked_winner and (state.get("series_style") != locked_winner or state.get("finalized_winner_style") != locked_winner):
                state["series_style"] = locked_winner
                state["finalized_winner_style"] = locked_winner
                changed = True
            # Sync Story Bible automatically for Series 7+ without altering legacy Series 1-6 state files
            if int(state.get("series_number", 1)) >= 7 and not state.get("story_bible_id"):
                bible = get_series_story_bible(channel_config, series_state=state, history_dir=HISTORY_DIR)
                state["story_bible_id"] = bible.get("series_id")
                changed = True
            if changed:
                save_series_state(cid, state)
            return state

    # Otherwise, start a new series:
    # 1. Sync live analytics and update leaderboard
    lb = sync_series_leaderboard(channel_config)

    # 2. Determine series number and tested styles
    tested_styles = list(state.get("tested_series_styles", [])) if state else []
    prev_series_num = int(state.get("series_number", 0)) if state else 0
    series_num = prev_series_num + 1

    # 3. Enforce verified views winner if locked, else fall back to tournament
    t_styles = get_channel_tournament_styles(cid)
    winner_style = locked_winner
    if winner_style:
        chosen_style = winner_style
        print(f"\n[SERIES-WINNER] Series {series_num} locked to verified channel winner: '{winner_style}'")
    else:
        untested = [s for s in t_styles if s not in tested_styles]
        if untested:
            chosen_style = untested[0]
            print(f"\n[SERIES-TOURNAMENT] Series {series_num} (Exploration Phase: {len(tested_styles)}/{len(t_styles)} completed)")
            print(f"  Selected Next Style: '{chosen_style}' (Untested in a 5-episode series)")
        else:
            ranked = lb.get("ranked_styles", t_styles)
            winner_style = ranked[0]
            chosen_style = winner_style
            w_score = lb["style_stats"][winner_style]["score"]
            print(f"\n[SERIES-TOURNAMENT] Series {series_num} (Finalized Winner Phase)")
            print(f"  All styles tested! Winner style: '{winner_style}' (Score: {w_score}) locked for all future series.")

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

    # Initialize Story Bible for the new series
    bible = get_series_story_bible(channel_config, series_state=new_state, history_dir=HISTORY_DIR)
    new_state["story_bible_id"] = bible.get("series_id")

    save_series_state(cid, new_state)
    return new_state


def advance_series_episode(
    channel_id: str,
    script_lines: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Advance current_episode upon successful upload, or mark series completed on Ep 5."""
    state = load_series_state(channel_id)
    if not state:
        return {}

    cur = int(state.get("current_episode", 1))
    tot = int(state.get("total_episodes", 5))
    style = state.get("series_style")
    series_num = int(state.get("series_number", 1))

    # Update persistent Story Bible when present or on Series 7+
    sb = _story_bible_module()
    existing_bible = sb.load_story_bible(channel_id, history_dir=HISTORY_DIR)
    if existing_bible is not None or series_num >= 7:
        bible = existing_bible or sb.get_or_create_story_bible(
            {"id": channel_id, "name": channel_id},
            state,
            history_dir=HISTORY_DIR,
        )
        ep_item = next(
            (e for e in state.get("episode_outline", []) if int(e.get("episode", 0)) == cur),
            {},
        )
        ep_title = str(ep_item.get("display_title") or ep_item.get("title") or f"{state.get('series_title', 'Series')} Chapter {cur}")
        if script_lines:
            lines_to_record = script_lines
        else:
            cliff = str(ep_item.get("cliffhanger") or f"Completed chapter {cur} of {state.get('series_title')}.")
            lines_to_record = [
                {"text": f"In {state.get('series_title')}, {ep_title} unfolds with high stakes.", "emotion": "hook", "tension": 0.4},
                {"text": cliff, "emotion": "twist" if cur < tot else "warm", "tension": 0.75},
            ]
        sb.record_episode_completion(
            bible,
            cur,
            ep_title,
            lines_to_record,
            history_dir=HISTORY_DIR,
        )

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

        # Text label: "EP 01" .. "EP 09", "EP 10", etc.
        text = f"EP {ep_num:02d}"
        if len(text) > 5:
            badge_w = max(badge_w, 220)
            x0 = W - badge_w - 48
            x1 = x0 + badge_w
        # Try loading default font or system sans-serif
        font = None
        for font_candidate in [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/SFPro.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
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
        print(f"  ✓ Stamped {text} badge on thumbnail: {thumb_path.name}")
        return True
    except Exception as e:
        print(f"  [Notice] Stamping thumbnail badge skipped: {e}")
        return False


def get_or_create_series_playlist(yt, channel_config: Dict[str, Any], series_title: str) -> Optional[str]:
    """Find existing dedicated series playlist or create a new public one for the 5-episode series."""
    if not yt or not series_title:
        return None
    
    # 1. Search existing user playlists first
    try:
        req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
        res = req.execute()
        for item in res.get("items", []):
            p_title = item.get("snippet", {}).get("title", "")
            if series_title.lower() in p_title.lower() or p_title.lower() in series_title.lower():
                pid = item["id"]
                print(f"  ✓ Found Existing Dedicated YouTube Series Playlist: '{p_title}' (ID: {pid})")
                return pid
    except Exception as e:
        print(f"  [Notice] YouTube playlist search notice: {e}")

    # 2. Create dedicated public playlist
    playlist_name = f"{series_title} [Full Series]"
    try:
        body = {
            "snippet": {
                "title": playlist_name,
                "description": f"Official 5-part web series: {series_title} on {channel_config['name']}. Watch all episodes in chronological order.",
            },
            "status": {
                "privacyStatus": "public",
            },
        }
        res = yt.playlists().insert(part="snippet,status", body=body).execute()
        pid = res.get("id")
        print(f"  ✓ Created Dedicated YouTube Series Playlist: '{playlist_name}' (Playlist ID: {pid})")
        return pid
    except Exception as e:
        print(f"  [Notice] Dedicated YouTube series playlist creation skipped: {e}")
        return None


def create_series_playlist(yt, channel_config: Dict[str, Any], series_title: str) -> Optional[str]:
    """Legacy wrapper for get_or_create_series_playlist."""
    return get_or_create_series_playlist(yt, channel_config, series_title)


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
