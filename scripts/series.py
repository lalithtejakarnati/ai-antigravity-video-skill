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
    history_file = Path(f"history/{cid}_published.json")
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

    # Endless procedural generator for series beyond pre-curated catalog
    default_cat = catalogs.get(series_num)
    if not default_cat:
        if cid == "backpage":
            themes = [
                "In This Town: Secret Midnight Laws",
                "In This World: Unwritten Survival Rules",
                "In This Town: Bizarre Curses & Loopholes",
                "In This World: Impossible Daily Choices",
            ]
            ep_hooks = [
                ("In This Town, Nobody Ages Past Eighteen Unless They Whisper", "Whispering Ages Everyone"),
                ("Never Open The Red Mailbox Hanging Behind Old Streetlamp Nine", "Never Open Mailbox Nine"),
                ("In This World, Rain Falls Upward Whenever Anyone Hides A Secret", "Rain Falls Upward For Secrets"),
                ("In This Town, Your Pet Chooses Your Entire Future Career", "Pets Choose Your Career"),
                ("In This World, Mirrors Show Who You Become Ten Years Later", "Mirrors Show Ten Years Ahead"),
            ]
            cat_tag = "Category 4"
        else:
            themes = [
                "In This Simulation: Reality Patch Notes",
                "In This World: Infinite Loophole Rules",
                "In This City: Unreal AI Economy Rules",
                "In This Simulation: Glitch Season Chronicles",
            ]
            ep_hooks = [
                ("In This World, Every Step Charges Digital Electricity Overhead", "Steps Charge Electricity HUD"),
                ("What If Every Honest Compliment Printed Ten Cash Dollars?", "Honest Compliments Print Cash"),
                ("In This City, Notifications Weigh Five Pounds Inside Backpacks", "Notifications Weigh Five Pounds"),
                ("In This World, Unfinished Projects Follow Behind As Neon Clones", "Unfinished Projects Spawn Clones"),
                ("In This Simulation, Kindness Doubles Your Glowing Server Level", "Kindness Doubles Server Level"),
            ]
            cat_tag = "Category 1"
        base_theme = themes[(series_num - 1) % len(themes)]
        series_title = f"{base_theme} S{series_num}"
        outlines = []
        for ep in range(1, 6):
            raw_t, disp_t = ep_hooks[(ep + series_num) % len(ep_hooks)]
            outlines.append({
                "episode": ep,
                "title": f"{raw_t} (6 Surreal Stories Compilation)",
                "display_title": f"{disp_t} (6 Stories)",
                "cliffhanger": (
                    f"Those six bizarre rules only scratched the surface—episode {ep + 1} flips the world upside down again."
                    if ep < 5
                    else f"This concludes {series_title}. Watch all five chapters in chronological order on our playlist."
                ),
            })
        default_cat = {
            "series_title": series_title,
            "category_tag": cat_tag,
            "description": f"Multi-story 3D surreal compilation series: {series_title}.",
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
            if locked_winner and (state.get("series_style") != locked_winner or state.get("finalized_winner_style") != locked_winner):
                state["series_style"] = locked_winner
                state["finalized_winner_style"] = locked_winner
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
        print(f"  ✓ Stamped EP 0{ep_num} badge on thumbnail: {thumb_path.name}")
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
