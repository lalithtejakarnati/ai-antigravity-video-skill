"""Persistent 5-Episode Story Bible & Continuity Validation Engine.

Manages per-channel persistent Story Bibles in ``history/story_bible_<cid>.json``
(with explicit ``path`` / ``history_dir`` overrides for isolated tests) covering:
- Coherent 5-episode narrative arcs (no compilation/multi-story stitches)
- Persistent character profiles (appearance, personality, motivation)
- Evolving relationships across episodes
- Emotional arc tracking and structured storytelling metadata validation
- Continuity checking against closed episode events & character traits
- Self-contained Shorts spin-off derivation rooted in the active series universe
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

try:
    from scripts import voice_registry as _vr
except ImportError:  # pragma: no cover - direct scripts/ execution
    try:
        import voice_registry as _vr
    except ImportError:
        _vr = None

ROOT_DIR = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT_DIR / "history"

VALID_EMOTIONS: Tuple[str, ...] = (
    "hook",
    "curious",
    "happy",
    "tense",
    "scared",
    "sad",
    "determined",
    "smug",
    "twist",
    "triumph",
    "warm",
    "neutral",
)

VALID_SETTINGS: Tuple[str, ...] = (
    "daylight_town",
    "classroom_warm",
    "bus_interior",
    "twilight_plaza",
    "lab_studio",
    "home_living",
    "park_path",
)

VALID_SHOTS: Tuple[str, ...] = (
    "establishing",
    "medium",
    "closeup",
    "two_shot",
    "over_shoulder",
    "hero_pose",
)

VALID_SFX: Tuple[Optional[str], ...] = (
    None,
    "whoosh",
    "pop",
    "tick",
    "chime",
    "alarm",
    "subdrop",
    "sparkle",
    "bam",
    "huss",
)

VALID_CONTENT_TIERS: Tuple[str, ...] = ("family_safe", "general")

ARC_ROLES: Dict[int, str] = {
    1: "Episode 1: World & Characters",
    2: "Episode 2: Escalating Complications",
    3: "Episode 3: Revelations & Relationship Shift",
    4: "Episode 4: Climax & Hard Choices",
    5: "Episode 5: Resolution & Aftermath",
}

_TENSION_EMOTIONS = frozenset({"tense", "scared", "sad", "determined", "twist"})
_RELEASE_OR_WARM_EMOTIONS = frozenset({"happy", "triumph", "warm", "twist", "curious"})

_GENERIC_LABEL_PATTERNS = (
    re.compile(r"\bstory\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.IGNORECASE),
    re.compile(r"\b(?:bonus|next)\s+story\s*:", re.IGNORECASE),
    re.compile(r"\bcompilation\b", re.IGNORECASE),
    re.compile(r"\(\s*\d+\s+(?:surreal\s+|town\s+|world\s+|unreal\s+)?stories[^)]*\)", re.IGNORECASE),
)

_GENERIC_TITLE_RE = re.compile(
    r"^(?:story\s+\d+|episode\s+\d+|part\s+\d+)$",
    re.IGNORECASE,
)

_NEGATION_MARKERS = (
    "never",
    "nobody",
    "no one",
    "not ",
    "wasn't",
    "wasnt",
    "didn't",
    "didnt",
    "still locked",
    "still sealed",
    "still unsolved",
    "still unresolved",
    "still active",
    "still hidden",
    "uncracked",
    "unsolved",
    "remains closed",
    "never happened",
    "never opened",
    "never unlocked",
    "never lifted",
    "never solved",
    "never cracked",
    "never broken",
    "never found",
)

_POSITIVE_CLOSURE_OPPOSITES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("unlocked", ("still locked", "never unlocked", "locked forever", "never opened", "remains locked", "remained locked")),
    ("opened", ("never opened", "still closed", "remains sealed", "remained sealed", "sealed shut")),
    ("lifted", ("still enforced", "never lifted", "still active", "never ended", "remained active")),
    ("solved", ("unsolved", "never solved", "still unsolved", "still a mystery")),
    ("cracked", ("uncracked", "never cracked", "remains uncracked", "remained uncracked")),
    ("found", ("never found", "still missing", "lost forever", "remained missing")),
    ("restored", ("still broken", "never restored", "permanently wiped")),
    ("reunited", ("never met", "complete strangers", "still estranged")),
    ("ended", ("still running", "never ended", "still active")),
    ("confessed", ("never confessed", "still secret", "never admitted")),
)


def _norm_cid(channel_id: str) -> str:
    low = str(channel_id or "").strip().lower()
    if "backpage" in low:
        return "backpage"
    if "promptlogic" in low:
        return "promptlogic"
    return low or "backpage"


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")
    return cleaned[:48] or "series"


def _sanitize_creative_title(raw_title: str, fallback: str) -> str:
    title = str(raw_title or "").strip()
    if not title:
        return fallback
    title = re.sub(
        r"\s*\((?:[^)]*(?:stories|compilation|finale compilation)[^)]*)\)\s*$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    title = re.sub(r"^(?:story\s+\d+\s*[:\-–]\s*|episode\s+\d+\s*[:\-–]\s*)", "", title, flags=re.IGNORECASE).strip()
    if not title or _GENERIC_TITLE_RE.match(title) or any(p.search(title) for p in _GENERIC_LABEL_PATTERNS):
        return fallback
    return title


def get_story_bible_path(
    channel_id: str,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Path:
    """Return resolved path for a channel's persistent Story Bible JSON."""
    if path is not None:
        return Path(path)
    cid = _norm_cid(channel_id)
    base_dir = Path(history_dir) if history_dir is not None else HISTORY_DIR
    return base_dir / f"story_bible_{cid}.json"


def load_story_bible(
    channel_id: str,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Load persisted Story Bible JSON if present and valid."""
    target = get_story_bible_path(channel_id, path=path, history_dir=history_dir)
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_story_bible(
    bible: Dict[str, Any],
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Path:
    """Persist Story Bible dictionary to disk safely and return its path."""
    cid = bible.get("channel_id", "backpage")
    target = get_story_bible_path(cid, path=path, history_dir=history_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(bible, indent=2), encoding="utf-8")
    return target


def _channel_blueprint(cid: str, series_num: int) -> Dict[str, Any]:
    """Return cohesive character cast, relationships, world rules, and tone profile."""
    if cid == "backpage":
        world_variants = [
            {
                "series_title": "The Clockmaker's Ledger",
                "tone_profile": {
                    "aesthetic": "warm mystery amber and twilight slate",
                    "palette": ["#1E2024", "#2A2E35", "#E5A93C", "#F4EBD9", "#B83A4B", "#4A90E2"],
                    "pacing": "intimate suspense with dry humor and genuine heart",
                    "emotional_focus": "loyalty tested against unspoken town laws",
                },
                "world_rules": [
                    "Every promise spoken beneath the Amber Plaza Clocktower binds a visible golden thread around the speaker's wrist until fulfilled or forgiven.",
                    "Townspeople rely on warm lantern light, chalk maps, and cedar-wood archivist vaults with natural amber warmth.",
                    "Each rule in Cedar Creek was originally enacted to protect someone, even when later generations forgot why.",
                ],
                "episode_titles": [
                    "The Golden Thread on Cedar Street",
                    "Three Unopened Envelopes in Room Nine",
                    "Why Marta Hid the Brass Key",
                    "Midnight Strike at the Amber Plaza",
                    "Before the Last Lantern Burns Out",
                ],
                "unresolved_plot_points": [
                    "Why the Amber Plaza Clocktower stopped at 11:47 PM twenty years ago",
                    "Who forged Councilman Caleb's signature on the original Cedar Creek charter",
                    "How Maya's missing older brother's compass ended up inside Marta's archive",
                ],
            },
            {
                "series_title": "The Lantern Keepers of Maple Bend",
                "tone_profile": {
                    "aesthetic": "warm mystery amber and twilight slate",
                    "palette": ["#1E2024", "#2A2E35", "#E5A93C", "#F4EBD9", "#B83A4B", "#4A90E2"],
                    "pacing": "mystery escalation balanced by warm neighborhood banter",
                    "emotional_focus": "courage, forgiveness, and shared secrets",
                },
                "world_rules": [
                    "At dusk in Maple Bend, whoever walks home without carrying a lit brass lantern trades one true memory to the mist.",
                    "Chalk thresholds across front porches keep forgotten regrets outside, unless invited in by name.",
                    "Only honest confessions spoken aloud in daylight can return a mist-claimed memory to its rightful owner.",
                ],
                "episode_titles": [
                    "The Boy Who Walked Past Dusk",
                    "Chalk Lines Along Cedar Porch",
                    "The Archive of Borrowed Voices",
                    "When the Fog Swallowed Bus Twelve",
                    "Lanterns Lit at Sunrise",
                ],
                "unresolved_plot_points": [
                    "Why Bus Twelve always arrives three minutes early with one extra empty seat",
                    "What Old Marta wrote on the missing page of the Lantern Keeper register",
                    "Why Owen's vintage stopwatch runs backward whenever Caleb enters the plaza",
                ],
            },
        ]
        variant = world_variants[(max(1, series_num) - 1) % len(world_variants)]
        characters = [
            {
                "id": "leo",
                "name": "Leo Vance",
                "role": "protagonist",
                "gender": "male",
                "age_group": "young",
                "appearance": {
                    "skin": "warm tan",
                    "hair": "messy dark brown",
                    "shirt": "terracotta canvas jacket over cream tee",
                    "pants": "dark slate chinos",
                    "accent": "brass lapel pin",
                    "prop": "cracked brass pocket compass",
                },
                "personality": "Restlessly curious, quick with dry sarcasm under stress, fiercely protective of friends once committed.",
                "motivation": "Uncover why the town's quiet rules punish ordinary mistakes—and clear his family's name in the town ledger.",
            },
            {
                "id": "maya",
                "name": "Maya Chen",
                "role": "co_lead",
                "gender": "female",
                "age_group": "young",
                "appearance": {
                    "skin": "light olive",
                    "hair": "curly chestnut bob",
                    "shirt": "warm amber knit sweater",
                    "pants": "deep navy utility trousers",
                    "accent": "woven crimson wrist cord",
                    "prop": "chalk notebook and storm lantern",
                },
                "personality": "Sharp pattern-finder, skeptical of easy excuses, secretly terrified of losing people she relies on.",
                "motivation": "Trace the missing trail of her older brother using clues hidden in the town's forgotten archives.",
            },
            {
                "id": "owen",
                "name": "Owen Brooks",
                "role": "ally",
                "gender": "male",
                "age_group": "young",
                "appearance": {
                    "skin": "fair freckled",
                    "hair": "sandy tousled hair",
                    "shirt": "sage cotton hoodie",
                    "pants": "charcoal denim jeans",
                    "accent": "canvas satchel strap",
                    "prop": "vintage mechanical stopwatch",
                },
                "personality": "Anxious over-preparer whose timing instincts and unexpected humor save the crew when plans fracture.",
                "motivation": "Prove he can stand his ground under pressure instead of retreating behind rulebooks.",
            },
            {
                "id": "marta",
                "name": "Old Marta Mercer",
                "role": "mentor",
                "gender": "female",
                "age_group": "mature",
                "appearance": {
                    "skin": "weathered ivory",
                    "hair": "silver braided bun",
                    "shirt": "warm plum wool coat over cream blouse",
                    "pants": "charcoal tailored skirt-trousers",
                    "accent": "round brass spectacles",
                    "prop": "ring of stamped archive keys",
                },
                "personality": "Guarded, dryly witty keeper of town history who speaks in half-truths until forced to trust the kids.",
                "motivation": "Keep a twenty-year-old pact from destroying the town while quietly steering Leo and Maya toward the truth.",
            },
            {
                "id": "caleb",
                "name": "Councilman Caleb Thorne",
                "role": "antagonist_complex",
                "gender": "male",
                "age_group": "mature",
                "appearance": {
                    "skin": "medium bronze",
                    "hair": "neat charcoal cropped hair",
                    "shirt": "slate waistcoat over crisp white oxford",
                    "pants": "pressed obsidian slacks",
                    "accent": "amber cufflinks",
                    "prop": "iron-bound town ordinance ledger",
                },
                "personality": "Controlled, persuasive civic leader convinced strict order is the only barrier against chaos.",
                "motivation": "Enforce the town's hidden rules at any cost so the buried mistake in his own youth never surfaces.",
            },
        ]
        relationships = [
            {
                "from": "leo",
                "to": "maya",
                "relation": "trusted partners",
                "dynamic": "Bantering investigators whose unspoken loyalty cracks whenever Maya hides risks to protect Leo.",
            },
            {
                "from": "leo",
                "to": "owen",
                "relation": "childhood friends",
                "dynamic": "Leo pushes Owen into danger; Owen keeps Leo grounded with exact timing and dry reality checks.",
            },
            {
                "from": "maya",
                "to": "marta",
                "relation": "wary apprentice",
                "dynamic": "Maya suspects Marta knows where her brother vanished, shifting from distrust to bittersweet respect.",
            },
            {
                "from": "marta",
                "to": "caleb",
                "relation": "former allies",
                "dynamic": "Bound by an old civic cover-up; Marta protects people while Caleb protects the system.",
            },
        ]
    else:
        world_variants = [
            {
                "series_title": "The Daylight Ledger",
                "tone_profile": {
                    "aesthetic": "bright colorful daylight studio and crisp cobalt-emerald-amber clarity",
                    "palette": ["#EFF6FF", "#FFFFFF", "#2563EB", "#10B981", "#F59E0B", "#8B5CF6"],
                    "pacing": "kinetic problem-solving with witty banter, real stakes, and human warmth",
                    "emotional_focus": "integrity and craftsmanship triumphing over hollow metrics",
                },
                "world_rules": [
                    "Inside Meridian Commons, every public commitment spawns a clear glass ledger card showing real hours invested—never shortcuts.",
                    "Bright sunlit labs, oak workbenches, cobalt whiteboards, and emerald foliage anchor the world with clean daylight clarity.",
                    "Systems built to help teammates grow compound value freely, while automated traps designed to hoard credit eventually jam.",
                ],
                "episode_titles": [
                    "The Zero-Error Morning at Studio Four",
                    "Why Todd Locked the Daylight Server",
                    "Nora's Unlisted Whiteboard Blueprint",
                    "Sixty Seconds Before the Audit Rollback",
                    "Glass Doors Open at Noon",
                ],
                "unresolved_plot_points": [
                    "Who swapped Liam's clean deployment script for a rigged metric multiplier",
                    "Why Nora erased her own name from Meridian Commons' founding architecture",
                    "How the city's central daylight scheduler decides whose hours count double",
                ],
            },
            {
                "series_title": "Gridline Academy",
                "tone_profile": {
                    "aesthetic": "bright colorful daylight studio and crisp cobalt-emerald-amber clarity",
                    "palette": ["#EFF6FF", "#FFFFFF", "#2563EB", "#10B981", "#F59E0B", "#8B5CF6"],
                    "pacing": "smart heist energy meets heartfelt mentorship and humorous setbacks",
                    "emotional_focus": "cooperation vs rigid competition",
                },
                "world_rules": [
                    "At Gridline Academy, every skill you genuinely teach a classmate unlocks a shared brass emblem on both desks.",
                    "Automated classroom gates lock whenever a student claims solo credit for team work.",
                    "Sunlit buses, open courtyards, and physical sketchbooks keep the logic tangible with crisp natural daylight.",
                ],
                "episode_titles": [
                    "The Unshared Equation on Desk Twelve",
                    "Detour Through the Daylight Bus",
                    "When Zoe Caught the Hidden Drift",
                    "The Final Compile Before Sunset",
                    "What Every Builder Left Behind",
                ],
                "unresolved_plot_points": [
                    "Why the Academy's ranking bell skipped an entire semester of transcripts",
                    "What Nora locked inside the cedar vault beneath Studio Four",
                    "Whether Liam will return the stolen prototype notes before finals",
                ],
            },
        ]
        variant = world_variants[(max(1, series_num) - 1) % len(world_variants)]
        characters = [
            {
                "id": "kai",
                "name": "Kai Patel",
                "role": "protagonist",
                "gender": "male",
                "age_group": "young",
                "appearance": {
                    "skin": "warm brown",
                    "hair": "short wavy black",
                    "shirt": "cobalt blue overshirt over crisp white tee",
                    "pants": "slate tapered chinos",
                    "accent": "emerald stitched watchband",
                    "prop": "brass stylus and oak-backed tablet",
                },
                "personality": "Inventive builder who spots clever system loopholes, sometimes overconfident until humbled by human stakes.",
                "motivation": "Prove open, honest engineering beats rigged scoreboards before his team loses their studio charter.",
            },
            {
                "id": "zoe",
                "name": "Zoe Lin",
                "role": "co_lead",
                "gender": "female",
                "age_group": "young",
                "appearance": {
                    "skin": "warm ivory",
                    "hair": "sleek dark ponytail",
                    "shirt": "emerald cardigan over cream collar",
                    "pants": "navy pleated trousers",
                    "accent": "amber enamel collar pin",
                    "prop": "linen-bound grid sketchbook",
                },
                "personality": "Calm systems thinker with razor-sharp wit who notices human motives behind every technical bug.",
                "motivation": "Keep the team honest under pressure and protect younger builders from Todd's burnout traps.",
            },
            {
                "id": "liam",
                "name": "Liam Mercer",
                "role": "ally",
                "gender": "male",
                "age_group": "young",
                "appearance": {
                    "skin": "light peach",
                    "hair": "copper curly hair",
                    "shirt": "warm amber crewneck pullover",
                    "pants": "charcoal cargo pants",
                    "accent": "cobalt lanyard",
                    "prop": "dual-dial mechanical timer",
                },
                "personality": "Warmhearted tinkerer tempted by quick fixes when bills pile up, deeply loyal once confronted.",
                "motivation": "Support his family without sacrificing the friendships that made Studio Four feel like home.",
            },
            {
                "id": "nora",
                "name": "Nora Vance",
                "role": "mentor",
                "gender": "female",
                "age_group": "mature",
                "appearance": {
                    "skin": "rich mahogany",
                    "hair": "silver-streaked locs",
                    "shirt": "cream structured blazer over teal blouse",
                    "pants": "deep slate trousers",
                    "accent": "gold geometric brooch",
                    "prop": "archived brass master badge",
                },
                "personality": "Dry, exacting architect who refuses cheap shortcuts and holds the forgotten key to the platform's rules.",
                "motivation": "Repair the unintended flaw she built into the system years ago before Todd weaponizes it.",
            },
            {
                "id": "todd",
                "name": "Director Todd Sterling",
                "role": "antagonist_complex",
                "gender": "male",
                "age_group": "mature",
                "appearance": {
                    "skin": "fair olive",
                    "hair": "swept-back silver-blond",
                    "shirt": "crisp slate suit jacket over sky shirt",
                    "pants": "charcoal dress slacks",
                    "accent": "gold metric lapel pin",
                    "prop": "polished chrome clicker",
                },
                "personality": "Polished, charmingly ruthless executive who treats friendships as efficiency variables.",
                "motivation": "Lock in an irreversible platform monopoly before the annual board audit reveals his falling retention.",
            },
        ]
        relationships = [
            {
                "from": "kai",
                "to": "zoe",
                "relation": "co-founders",
                "dynamic": "Kai leaps into experiments; Zoe maps the consequences—clashing when Kai hides risks to spare her stress.",
            },
            {
                "from": "kai",
                "to": "liam",
                "relation": "best friends",
                "dynamic": "Tested severely when Liam's quiet compromise threatens the team's shared build.",
            },
            {
                "from": "zoe",
                "to": "nora",
                "relation": "mentor and challenger",
                "dynamic": "Zoe pushes Nora out of isolation, forcing Nora to own her past architectural mistake.",
            },
            {
                "from": "todd",
                "to": "nora",
                "relation": "estranged former co-creators",
                "dynamic": "Todd scaled Nora's prototype for profit while burying her safety guardrails.",
            },
        ]

    return {
        "series_title": variant["series_title"],
        "tone_profile": variant["tone_profile"],
        "world_rules": list(variant["world_rules"]),
        "episode_titles": list(variant["episode_titles"]),
        "unresolved_plot_points": list(variant["unresolved_plot_points"]),
        "characters": characters,
        "relationships": relationships,
    }


def _default_spin_offs(
    cid: str,
    series_title: str,
    characters: List[Dict[str, Any]],
    world_rules: List[str],
    series_id: str,
) -> List[Dict[str, Any]]:
    lead = characters[0] if characters else {"id": "leo", "name": "Leo"}
    ally = characters[1] if len(characters) > 1 else lead
    third = characters[2] if len(characters) > 2 else ally
    setting_default = "twilight_plaza" if cid == "backpage" else "lab_studio"
    rule_snippet = world_rules[0] if world_rules else "An everyday town rule flips upside down at noon."

    if cid == "backpage":
        return [
            {
                "id": f"{series_id}_spinoff_1",
                "title": f"{lead['name'].split()[0]}'s Midnight Locker Detour",
                "topic": f"In this town, dropping a borrowed key after dusk locks your favorite locker until sunrise",
                "hook": "In this town, dropped keys freeze lockers shut.",
                "featured_characters": [lead["id"], ally["id"]],
                "setting": "classroom_warm",
                "standalone_premise": f"Self-contained 50s incident: {lead['name']} drops {ally['name']}'s key in Room Nine and has thirty seconds before the dusk bell seals the corridor.",
                "parent_episode": 1,
                "world_rule": rule_snippet,
                "prompt_hint": f"No prior series lore required; introduce {lead['name']} and {ally['name']} visually in one second and land a sharp twist.",
            },
            {
                "id": f"{series_id}_spinoff_2",
                "title": f"The Backward Stopwatch on Bus Twelve",
                "topic": f"In this town, a ticking stopwatch on the morning bus rewinds every spoken excuse by ten seconds",
                "hook": "In this town, excuses rewind the bus clock.",
                "featured_characters": [third["id"], lead["id"]],
                "setting": "bus_interior",
                "standalone_premise": f"Self-contained 50s mystery: {third['name']} tries talking his way out of homework on Bus Twelve and accidentally rewinds the whole aisle.",
                "parent_episode": 2,
                "world_rule": rule_snippet,
                "prompt_hint": "Keep it playful, visual, and completely self-contained for first-time Shorts viewers.",
            },
            {
                "id": f"{series_id}_spinoff_3",
                "title": f"One Chalk Line Across Twilight Plaza",
                "topic": f"In this town, nobody may cross a yellow chalk line while holding a secret",
                "hook": "In this town, chalk lines trap hidden secrets.",
                "featured_characters": [ally["id"], lead["id"]],
                "setting": setting_default,
                "standalone_premise": f"Self-contained 50s twist: {ally['name']} draws a chalk barrier across the plaza to catch a prankster, only to trap herself with an honest surprise.",
                "parent_episode": 3,
                "world_rule": rule_snippet,
                "prompt_hint": "Amber lantern twilight palette with clean natural shadows and instant emotional payoff.",
            },
        ]
    return [
        {
            "id": f"{series_id}_spinoff_1",
            "title": f"{lead['name'].split()[0]}'s Sixty-Second Whiteboard Glitch",
            "topic": f"In this world, erasing a teammate's credit off a whiteboard locks every studio door",
            "hook": "In this world, stealing credit locks every door.",
            "featured_characters": [lead["id"], ally["id"]],
            "setting": setting_default,
            "standalone_premise": f"Self-contained 50s story: {lead['name']} and {ally['name']} race to restore shared credit on a sunlit studio whiteboard before lunch audit.",
            "parent_episode": 1,
            "world_rule": rule_snippet,
            "prompt_hint": "Bright daylight studio colors (cobalt, emerald, amber) with crisp clean visuals and standalone clarity.",
        },
        {
            "id": f"{series_id}_spinoff_2",
            "title": f"The Honest Timer on the Morning Bus",
            "topic": f"In this world, bragging about fake hours adds real bricks to your backpack",
            "hook": "In this world, fake bragging weighs down bags.",
            "featured_characters": [third["id"], ally["id"]],
            "setting": "bus_interior",
            "standalone_premise": f"Self-contained 50s comedy-twist: {third['name']} exaggerates his side project on the daylight bus until his backpack pins him to the seat.",
            "parent_episode": 2,
            "world_rule": rule_snippet,
            "prompt_hint": "Works immediately for brand-new Shorts viewers with clear visual gag and warm lesson.",
        },
        {
            "id": f"{series_id}_spinoff_3",
            "title": f"Two Badges on the Park Bench",
            "topic": f"In this world, teaching one confused stranger unlocks a locked gate in seconds",
            "hook": "In this world, teaching strangers unlocks golden gates.",
            "featured_characters": [ally["id"], lead["id"]],
            "setting": "park_path",
            "standalone_premise": f"Self-contained 50s uplift twist: {ally['name']} stops rushing to help a lost student at the park bench and unintentionally clears the master lock.",
            "parent_episode": 3,
            "world_rule": rule_snippet,
            "prompt_hint": "Daylight colors, crisp character poses, warm closing question.",
        },
    ]


def _should_allow_voice_network() -> bool:
    if os.environ.get("FACELESS_FORCE_VOICE_NETWORK") == "1":
        return True
    if os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1":
        return False
    if "PYTEST_CURRENT_TEST" in os.environ or ("unittest" in sys.modules and "pytest" in sys.modules):
        return False
    return True


def _build_voice_profile(rec: Mapping[str, Any], char: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    c = char or {}
    return {
        "provider": str(rec.get("provider") or "edge_tts"),
        "provider_voice_id": str(rec.get("provider_voice_id") or rec.get("voice_id") or ""),
        "gender": str(rec.get("gender") or c.get("gender") or "male"),
        "age_group": str(rec.get("age_group") or c.get("age_group") or "adult"),
        "accent": str(rec.get("accent") or "en-US"),
        "fallback_voice_id": str(rec.get("fallback_voice_id") or ""),
        "kokoro_fallback_voice": str(rec.get("kokoro_fallback_voice") or ""),
    }


def _attach_voice_profiles(
    bible: Dict[str, Any],
    channel_config: Mapping[str, Any] | str,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> bool:
    """Assign/sync persistent voice profiles via voice_registry without breaking offline tests."""
    cid = _norm_cid(str(bible.get("channel_id") or "backpage"))
    series_num = int(bible.get("series_number", 1) or 1)
    series_id = str(bible.get("series_id") or f"{cid}_s{series_num}")
    bp_chars = {c["id"]: c for c in _channel_blueprint(cid, series_num)["characters"]}

    changed = False
    for ch in bible.get("characters") or []:
        if not isinstance(ch, dict):
            continue
        ch_id = str(ch.get("id") or "").lower()
        bp_c = bp_chars.get(ch_id, {})
        if not ch.get("gender") and bp_c.get("gender"):
            ch["gender"] = bp_c["gender"]
            changed = True
        if not ch.get("age_group") and bp_c.get("age_group"):
            ch["age_group"] = bp_c["age_group"]
            changed = True

    existing_va = bible.get("voice_assignments")
    existing_va_dict = dict(existing_va) if isinstance(existing_va, Mapping) else {}

    preferred_providers: Optional[List[str]] = None
    if isinstance(channel_config, Mapping) and channel_config.get("tts_provider_priority"):
        preferred_providers = [str(p) for p in channel_config["tts_provider_priority"] if str(p).strip()]

    target = get_story_bible_path(cid, path=path, history_dir=history_dir)
    db_path = target.parent / "voice_registry.db"
    json_path = target.parent / "voice_registry.json"

    assignments: Dict[str, Dict[str, Any]] = {}
    if _vr is not None:
        try:
            assignments = _vr.assign_cast_voices(
                cid,
                series_id,
                bible,
                preferred_providers=preferred_providers,
                db_path=db_path,
                json_path=json_path,
                allow_network=_should_allow_voice_network(),
            )
        except Exception:
            assignments = {}

    # Preserve previously locked voice assignments on the bible if already present
    for k, v in existing_va_dict.items():
        if isinstance(v, Mapping) and v.get("provider_voice_id"):
            assignments[k] = dict(v)

    if assignments:
        if bible.get("voice_assignments") != assignments:
            bible["voice_assignments"] = assignments
            changed = True
        for ch in bible.get("characters") or []:
            if not isinstance(ch, dict) or not ch.get("id"):
                continue
            ch_id = str(ch["id"]).strip().lower()
            rec = assignments.get(ch_id)
            if isinstance(rec, Mapping):
                vp = _build_voice_profile(rec, ch)
                if ch.get("voice_profile") != vp:
                    ch["voice_profile"] = vp
                    changed = True
    return changed


def get_or_create_story_bible(
    channel_config: Mapping[str, Any] | str,
    series_state: Optional[Mapping[str, Any]] = None,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Initialize or load a coherent 5-episode Story Bible for a channel series."""
    if isinstance(channel_config, str):
        cid = _norm_cid(channel_config)
        channel_name = cid
    else:
        cid = _norm_cid(str(channel_config.get("id", "backpage")))
        channel_name = str(channel_config.get("name", cid))

    state = dict(series_state or {})
    series_num = int(state.get("series_number", 1) or 1)
    blueprint = _channel_blueprint(cid, series_num)

    raw_series_title = str(state.get("series_title") or "").strip()
    series_title = _sanitize_creative_title(raw_series_title, blueprint["series_title"])
    if any(p.search(raw_series_title) for p in _GENERIC_LABEL_PATTERNS) or "(6 stories)" in raw_series_title.lower() or "compilation" in raw_series_title.lower():
        series_title = blueprint["series_title"]

    series_id = f"{cid}_s{series_num}_{_slugify(series_title)}"

    existing = load_story_bible(cid, path=path, history_dir=history_dir)
    if existing and int(existing.get("series_number", 0)) == series_num:
        existing_title = str(existing.get("series_title", ""))
        same_title = (not raw_series_title) or (existing_title == series_title)
        if same_title and not any(p.search(existing_title) for p in _GENERIC_LABEL_PATTERNS):
            needs_voice_sync = (
                not existing.get("voice_assignments")
                or any(
                    not (isinstance(c, Mapping) and c.get("voice_profile") and c.get("gender") and c.get("age_group"))
                    for c in (existing.get("characters") or [])
                )
            )
            if needs_voice_sync:
                if _attach_voice_profiles(existing, channel_config, path=path, history_dir=history_dir):
                    save_story_bible(existing, path=path, history_dir=history_dir)
            return existing

    raw_outline = state.get("episode_outline") or []
    episode_summaries: List[Dict[str, Any]] = []
    timeline: List[Dict[str, Any]] = []
    lead_id = blueprint["characters"][0]["id"]
    co_id = blueprint["characters"][1]["id"]
    ally_id = blueprint["characters"][2]["id"]
    mentor_id = blueprint["characters"][3]["id"]
    antag_id = blueprint["characters"][4]["id"]

    act_summaries_default = [
        f"{blueprint['characters'][0]['name']} and {blueprint['characters'][1]['name']} discover the core rule shaping {series_title} and make a risky promise.",
        f"{blueprint['characters'][2]['name']} uncovers a dangerous loophole while {blueprint['characters'][4]['name']} tightens pressure across town.",
        f"A buried secret from {blueprint['characters'][3]['name']} splits trust between allies and forces hidden motives into the open.",
        f"Stakes hit breaking point at the clock's final countdown; {blueprint['characters'][0]['name']} must choose loyalty over safety.",
        f"The truth behind {series_title} flips the opening rule upside down, healing fractured bonds and setting a new normal.",
    ]
    act_emotions_default = [
        ["hook", "curious", "happy", "tense", "determined"],
        ["curious", "tense", "smug", "scared", "determined"],
        ["tense", "sad", "curious", "twist", "determined"],
        ["tense", "scared", "sad", "determined", "twist"],
        ["tense", "twist", "triumph", "warm", "happy"],
    ]

    for ep in range(1, 6):
        outline_item = next((o for o in raw_outline if int(o.get("episode", 0)) == ep), {})
        fallback_ep_title = blueprint["episode_titles"][ep - 1]
        candidate_title = str(outline_item.get("display_title") or outline_item.get("title") or "").strip()
        ep_title = _sanitize_creative_title(candidate_title, fallback_ep_title)
        act_role = str(outline_item.get("act_role") or ARC_ROLES[ep])

        episode_summaries.append({
            "episode": ep,
            "title": ep_title,
            "act_role": act_role,
            "summary": act_summaries_default[ep - 1],
            "key_events": [
                f"{blueprint['characters'][0]['name']} confronts the episode {ep} threshold in {series_title}.",
                str(outline_item.get("cliffhanger") or act_summaries_default[ep - 1]),
            ],
            "closed_events": [],
            "resolved_plot_points": [],
            "dialogue_highlights": [],
            "emotional_arc": {
                "stages": act_emotions_default[ep - 1],
                "opening": act_emotions_default[ep - 1][0],
                "turning_point": act_emotions_default[ep - 1][2],
                "closing": act_emotions_default[ep - 1][-1],
            },
            "characters_featured": [lead_id, co_id, ally_id, mentor_id if ep >= 2 else ally_id, antag_id if ep >= 2 else co_id],
            "status": "planned",
        })
        timeline.append({
            "episode": ep,
            "title": ep_title,
            "act_role": act_role,
            "status": "planned",
            "events": [act_summaries_default[ep - 1]],
            "characters_featured": [lead_id, co_id, ally_id],
        })

    bible: Dict[str, Any] = {
        "channel_id": cid,
        "channel_name": channel_name,
        "series_number": series_num,
        "series_id": series_id,
        "series_title": series_title,
        "tone_profile": blueprint["tone_profile"],
        "audience_rating": {
            "self_declared_made_for_kids": False,
            "content_tier": "family_safe",
        },
        "world_rules": blueprint["world_rules"],
        "characters": blueprint["characters"],
        "relationships": blueprint["relationships"],
        "episode_summaries": episode_summaries,
        "unresolved_plot_points": list(blueprint["unresolved_plot_points"]),
        "resolved_plot_points": [],
        "timeline": timeline,
        "shorts_spin_offs": _default_spin_offs(
            cid, series_title, blueprint["characters"], blueprint["world_rules"], series_id
        ),
    }

    _attach_voice_profiles(bible, channel_config, path=path, history_dir=history_dir)
    save_story_bible(bible, path=path, history_dir=history_dir)
    return bible


def _find_repeated_blocks(texts: List[str], window: int = 3) -> int:
    """Count repeated consecutive multi-line blocks of size ``window``."""
    normed = [re.sub(r"\s+", " ", t.strip().lower()) for t in texts if t.strip()]
    if len(normed) < window * 2:
        return 0
    seen: set[Tuple[str, ...]] = set()
    repeats = 0
    for i in range(len(normed) - window + 1):
        block = tuple(normed[i : i + window])
        if block in seen:
            repeats += 1
        else:
            seen.add(block)
    return repeats


def _extract_line_str(line: Any, key: str) -> str:
    if isinstance(line, Mapping):
        val = line.get(key)
        return str(val).strip() if val is not None else ""
    if key == "text" and isinstance(line, str):
        return line.strip()
    return ""


def _keywords_for_event(text: str) -> List[str]:
    stop = {
        "the", "and", "that", "this", "with", "from", "into", "when", "what",
        "where", "their", "there", "about", "after", "before", "under", "over",
        "while", "still", "every", "inside", "outside", "episode", "series",
        "subscribe", "playlist", "aftermath", "automatically", "channel",
        "plays", "save", "watch", "resolved", "completed",
    }
    words = re.findall(r"[a-z]{4,}", text.lower())
    return [w for w in words if w not in stop]


def _is_cta_or_meta_line(text: str) -> bool:
    low = str(text or "").strip().lower()
    return (
        not low
        or "subscribe to" in low
        or "save the " in low and "playlist" in low
        or "plays automatically" in low
        or low.startswith("coming up in episode")
    )


def _check_closed_event_contradictions(
    bible: Mapping[str, Any],
    script_texts: List[str],
    episode_num: int,
) -> List[str]:
    """Check whether unresolved_plot_points or script lines contradict closed events."""
    errors: List[str] = []
    closed_events: List[str] = list(bible.get("resolved_plot_points") or [])
    for ep_sum in bible.get("episode_summaries") or []:
        try:
            ep_idx = int(ep_sum.get("episode", 0))
        except (TypeError, ValueError):
            ep_idx = 0
        if ep_idx < episode_num or ep_sum.get("status") == "completed":
            closed_events.extend(str(e) for e in (ep_sum.get("closed_events") or []))
            closed_events.extend(str(e) for e in (ep_sum.get("resolved_plot_points") or []))

    # Deduplicate closed events while preserving order
    seen_closed: List[str] = []
    for ev in closed_events:
        cleaned = ev.strip()
        if cleaned and cleaned not in seen_closed:
            seen_closed.append(cleaned)

    if not seen_closed:
        return errors

    # 1. Unresolved plot points must not contradict or duplicate closed events
    for open_pt in bible.get("unresolved_plot_points") or []:
        if _is_cta_or_meta_line(str(open_pt)):
            continue
        open_low = str(open_pt).lower()
        open_kw = set(_keywords_for_event(open_low))
        for closed in seen_closed:
            if _is_cta_or_meta_line(closed):
                continue
            closed_low = closed.lower()
            if open_low == closed_low:
                errors.append(
                    f"Unresolved plot point '{open_pt}' contradicts already-closed event '{closed}'."
                )
                continue
            closed_kw = set(_keywords_for_event(closed_low))
            overlap = open_kw & closed_kw
            has_opposite_polarity = any(
                pos in closed_low and any(np in open_low for np in negs)
                for pos, negs in _POSITIVE_CLOSURE_OPPOSITES
            )
            if has_opposite_polarity and overlap:
                errors.append(
                    f"Unresolved plot point '{open_pt}' contradicts closed event '{closed}'."
                )
            elif len(overlap) >= 3 and any(m in open_low for m in _NEGATION_MARKERS):
                errors.append(
                    f"Unresolved plot point '{open_pt}' contradicts closed event '{closed}'."
                )

    # 2. Script lines must not negate or undo established closed events
    for closed in seen_closed:
        closed_low = closed.lower()
        closed_kw = set(_keywords_for_event(closed_low))
        if not closed_kw:
            continue
        for idx, line_text in enumerate(script_texts, start=1):
            low = line_text.lower()
            line_kw = set(_keywords_for_event(low))
            shared = closed_kw & line_kw
            # Explicit opposite-polarity contradiction on shared subject
            for pos_word, neg_phrases in _POSITIVE_CLOSURE_OPPOSITES:
                if pos_word in closed_low and any(np in low for np in neg_phrases):
                    if len(shared) >= 1:
                        errors.append(
                            f"Line {idx} contradicts closed event '{closed}': '{line_text}'"
                        )
                        break
            else:
                if len(shared) >= 3 and any(m in low for m in _NEGATION_MARKERS):
                    # Ensure negation isn't merely recalling past tension ("before it was solved")
                    if not any(past in low for past in ("used to be", "before it was", "once was", "previously", "back when")):
                        errors.append(
                            f"Line {idx} contradicts closed event '{closed}': '{line_text}'"
                        )
    return errors


def _check_character_traits(
    bible: Mapping[str, Any],
    script_lines: Sequence[Any],
    episode_num: int,
) -> Tuple[List[str], List[str]]:
    """Verify established characters appear and traits/speakers stay consistent."""
    errors: List[str] = []
    warnings: List[str] = []
    characters = list(bible.get("characters") or [])
    char_by_id = {str(c.get("id", "")).lower(): c for c in characters if c.get("id")}
    char_first_names = {
        str(c.get("name", "")).split()[0].lower(): str(c.get("id", "")).lower()
        for c in characters
        if c.get("name") and c.get("id")
    }

    present_ids: set[str] = set()
    all_text = " ".join(_extract_line_str(l, "text") for l in script_lines).lower()

    for cid, cdict in char_by_id.items():
        full_name = str(cdict.get("name", "")).lower()
        first_name = full_name.split()[0] if full_name else cid
        if re.search(rf"\b{re.escape(first_name)}\b", all_text) or (
            full_name and full_name in all_text
        ):
            present_ids.add(cid)

    for idx, line in enumerate(script_lines, start=1):
        if not isinstance(line, Mapping):
            continue
        speaker = line.get("speaker")
        if speaker is not None:
            sp_low = str(speaker).strip().lower()
            if sp_low and sp_low != "narrator":
                if sp_low in char_by_id:
                    present_ids.add(sp_low)
                elif sp_low in char_first_names:
                    present_ids.add(char_first_names[sp_low])
                else:
                    errors.append(
                        f"Line {idx} references unknown speaker '{speaker}' not in Story Bible characters."
                    )
        cast = line.get("cast")
        if cast is not None:
            if not isinstance(cast, list):
                errors.append(f"Line {idx} has non-list 'cast' metadata.")
            else:
                for member in cast:
                    m_low = str(member).strip().lower()
                    if m_low in char_by_id:
                        present_ids.add(m_low)
                    elif m_low in char_first_names:
                        present_ids.add(char_first_names[m_low])
                    else:
                        errors.append(
                            f"Line {idx} cast includes unknown character '{member}' not in Story Bible."
                        )

    if characters:
        if not present_ids:
            errors.append(
                "No established Story Bible characters appear in the episode script."
            )
        elif len(characters) >= 2 and len(present_ids) < 2:
            warnings.append(
                f"Only 1 established character ({next(iter(present_ids))}) appears; multi-character relationships strengthen continuity."
            )

    # Check visual trait consistency & status contradictions near character mentions
    hair_colors = ("blonde", "ginger", "crimson", "silver", "black", "brown", "white", "auburn", "sandy")
    for cid, cdict in char_by_id.items():
        appearance = cdict.get("appearance") or {}
        expected_hair = str(appearance.get("hair", "")).lower()
        first_name = str(cdict.get("name", cid)).split()[0].lower()
        status = str(cdict.get("status", "active")).lower()

        for idx, line in enumerate(script_lines, start=1):
            txt = _extract_line_str(line, "text")
            low = txt.lower()
            if not re.search(rf"\b{re.escape(first_name)}\b", low):
                continue

            if status in ("departed", "missing", "absent") and episode_num > 1:
                if "memory" not in low and "photo" not in low and "missing" not in low and "returned" not in low:
                    errors.append(
                        f"Line {idx} depicts '{cdict.get('name')}' as casually present despite status '{status}'."
                    )

            # Catch explicit hair-color contradiction in the same sentence
            if expected_hair:
                for color in hair_colors:
                    if color not in expected_hair and re.search(
                        rf"\b{re.escape(first_name)}(?:'s)?\b[^.?!]{{0,35}}\b{color}\s+hair\b",
                        low,
                    ):
                        errors.append(
                            f"Line {idx} contradicts {cdict.get('name')}'s hair appearance ('{expected_hair}' vs '{color} hair')."
                        )

            # Catch relationship amnesia in later episodes ("never met" / "complete stranger" between established partners)
            if episode_num > 1:
                for rel in bible.get("relationships") or []:
                    other_id = None
                    if rel.get("from") == cid:
                        other_id = rel.get("to")
                    elif rel.get("to") == cid:
                        other_id = rel.get("from")
                    if other_id and other_id in char_by_id:
                        other_first = str(char_by_id[other_id].get("name", other_id)).split()[0].lower()
                        if re.search(rf"\b{re.escape(other_first)}\b", low) and any(
                            phrase in low
                            for phrase in ("never met", "complete stranger", "for the very first time", "total stranger")
                        ):
                            errors.append(
                                f"Line {idx} contradicts established relationship between {first_name} and {other_first}."
                            )

    return errors, warnings


def validate_continuity(
    bible: Mapping[str, Any],
    script_lines: Sequence[Any],
    episode_num: int,
    episode_title: str,
) -> Dict[str, Any]:
    """Validate script continuity, character traits, plot consistency, and emotional arc.

    Returns ``{"passed": bool, "errors": list[str], "warnings": list[str]}``.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not bible or not isinstance(bible, Mapping):
        return {"passed": False, "errors": ["Story Bible is missing or invalid."], "warnings": []}

    title_str = str(episode_title or "").strip()
    if not title_str:
        errors.append("Episode title is empty.")
    elif _GENERIC_TITLE_RE.match(title_str) or any(p.search(title_str) for p in _GENERIC_LABEL_PATTERNS):
        errors.append(f"Episode title uses a forbidden generic/compilation label: '{title_str}'.")

    lines = list(script_lines) if script_lines else []
    texts = [_extract_line_str(l, "text") for l in lines if _extract_line_str(l, "text")]
    total_words = sum(len(t.split()) for t in texts)
    if not lines or len(texts) < 3 or total_words < 15:
        errors.append("Script is empty or lacks coherent narrative lines.")
        return {"passed": False, "errors": errors, "warnings": warnings}

    # Check generic compilation labels inside script text or caps
    for idx, line in enumerate(lines, start=1):
        blob = f"{_extract_line_str(line, 'text')} {_extract_line_str(line, 'caps')}"
        for pat in _GENERIC_LABEL_PATTERNS:
            m = pat.search(blob)
            if m:
                errors.append(
                    f"Line {idx} contains forbidden generic anthology label '{m.group(0)}'."
                )
                break

    # Check repeated multi-line blocks
    repeated_blocks = _find_repeated_blocks(texts, window=3)
    if repeated_blocks > 0:
        errors.append(
            f"Detected {repeated_blocks} verbatim repeated 3-line block(s); scripts must not loop padding."
        )

    # Check character presence and consistent traits
    char_errs, char_warns = _check_character_traits(bible, lines, episode_num)
    errors.extend(char_errs)
    warnings.extend(char_warns)

    # Check closed-event / unresolved-plot contradictions
    errors.extend(_check_closed_event_contradictions(bible, texts, episode_num))

    # Check emotional variety and tension/relationship/resolution movement
    emotions_seen: List[str] = []
    tensions: List[float] = []
    has_dialogue_or_relational_cast = False
    for idx, line in enumerate(lines, start=1):
        if not isinstance(line, Mapping):
            continue
        em = line.get("emotion")
        if em is not None:
            em_s = str(em).strip().lower()
            if em_s not in VALID_EMOTIONS:
                errors.append(f"Line {idx} has invalid emotion '{em}'.")
            else:
                emotions_seen.append(em_s)
        ten = line.get("tension")
        if ten is not None:
            try:
                t_val = float(ten)
                if not (0.0 <= t_val <= 1.0):
                    errors.append(f"Line {idx} tension {t_val} out of range 0.0..1.0.")
                else:
                    tensions.append(t_val)
            except (TypeError, ValueError):
                errors.append(f"Line {idx} has non-numeric tension '{ten}'.")
        st = line.get("setting")
        if st is not None and str(st).strip() not in VALID_SETTINGS:
            errors.append(f"Line {idx} has invalid setting '{st}'.")
        sh = line.get("shot")
        if sh is not None and str(sh).strip() not in VALID_SHOTS:
            errors.append(f"Line {idx} has invalid shot '{sh}'.")
        sfx = line.get("sfx")
        if sfx is not None and str(sfx).strip() not in [s for s in VALID_SFX if s is not None]:
            errors.append(f"Line {idx} has invalid sfx '{sfx}'.")

        sp = str(line.get("speaker") or "").strip().lower()
        cast = line.get("cast")
        if (sp and sp != "narrator") or (isinstance(cast, list) and len(cast) >= 2):
            has_dialogue_or_relational_cast = True

    if emotions_seen:
        distinct_em = set(emotions_seen)
        non_neutral = distinct_em - {"neutral"}
        if len(non_neutral) < 3 and len(lines) >= 6:
            errors.append(
                f"Emotional flatness: only {sorted(non_neutral)} non-neutral emotion(s) used; require >= 3 distinct emotions."
            )
        elif len(distinct_em) <= 1:
            errors.append("Emotional flatness: every line uses the exact same emotion.")
        if not (distinct_em & _TENSION_EMOTIONS):
            errors.append("Script lacks tension/conflict emotion movement (tense/scared/sad/determined/twist).")
        if not (distinct_em & _RELEASE_OR_WARM_EMOTIONS):
            errors.append("Script lacks warmth/resolution/curiosity payoff movement (warm/happy/triumph/twist/curious).")
    else:
        # Fallback lexical check when raw lines omit structured emotion fields
        joined = " ".join(texts).lower()
        has_tension_cue = any(
            w in joined
            for w in ("alarm", "afraid", "scared", "panic", "whisper", "risk", "threat", "freeze", "crisis", "betray", "trapped", "countdown", "tense")
        )
        has_warm_or_resolution = any(
            w in joined
            for w in ("laugh", "smile", "warm", "forgave", "forgive", "trust", "helped", "saved", "relief", "thank", "friend", "promise", "truth", "sunrise")
        )
        if not has_tension_cue or not has_warm_or_resolution:
            errors.append(
                "Script lacks emotional variety across tension and resolution beats."
            )

    if tensions and len(tensions) >= 4:
        if (max(tensions) - min(tensions)) < 0.2:
            errors.append(
                f"Flat tension curve ({min(tensions):.2f}..{max(tensions):.2f}); tension must escalate and release."
            )

    if not has_dialogue_or_relational_cast:
        joined = " ".join(texts).lower()
        rel_cues = any(
            w in joined
            for w in ("told ", "asked ", "answered", "replied", "promised", "forgave", "trusted", "together", "friend", "brother", "partner", "argued")
        )
        if not rel_cues and len(bible.get("characters") or []) >= 2:
            warnings.append("Script shows minimal direct character interaction or relationship movement.")

    # Verify recurring characters retain consistent voice IDs across episodes & lines
    expected_voices: Dict[str, str] = {}
    voice_assignments = bible.get("voice_assignments") or {}
    if isinstance(voice_assignments, Mapping):
        for ch_id, prof in voice_assignments.items():
            c_low = str(ch_id).strip().lower()
            if c_low == "narrator" or not isinstance(prof, Mapping):
                continue
            vid = str(prof.get("provider_voice_id") or prof.get("voice_id") or "").strip()
            if vid:
                expected_voices[c_low] = vid

    for ch in bible.get("characters") or []:
        if not isinstance(ch, Mapping) or not ch.get("id"):
            continue
        c_low = str(ch["id"]).strip().lower()
        vp = ch.get("voice_profile")
        if isinstance(vp, Mapping):
            vid = str(vp.get("provider_voice_id") or vp.get("voice_id") or "").strip()
            if vid:
                if c_low in expected_voices and expected_voices[c_low] != vid:
                    errors.append(
                        f"Character '{c_low}' voice_profile '{vid}' disagrees with bible voice_assignments '{expected_voices[c_low]}'."
                    )
                else:
                    expected_voices[c_low] = vid

    # Check voice consistency against previously completed episodes
    for ep_sum in bible.get("episode_summaries") or []:
        try:
            ep_idx = int(ep_sum.get("episode", 0))
        except (TypeError, ValueError):
            ep_idx = 0
        if ep_idx >= episode_num or ep_sum.get("status") != "completed":
            continue
        prev_voices = ep_sum.get("character_voices") or {}
        if isinstance(prev_voices, Mapping):
            for c_id, prev_vid in prev_voices.items():
                c_low = str(c_id).strip().lower()
                if c_low == "narrator":
                    continue
                prev_vid_s = str(prev_vid or "").strip()
                if not prev_vid_s:
                    continue
                if c_low in expected_voices and expected_voices[c_low] != prev_vid_s:
                    errors.append(
                        f"Recurring character '{c_low}' voice changed from Episode {ep_idx} ('{prev_vid_s}') to Episode {episode_num} ('{expected_voices[c_low]}')."
                    )
                else:
                    expected_voices[c_low] = prev_vid_s

    # Check unique voice IDs across non-narrator cast (no cast voice collision)
    seen_cast_voice: Dict[str, str] = {}
    for c_low, vid in expected_voices.items():
        if vid in seen_cast_voice and seen_cast_voice[vid] != c_low:
            errors.append(
                f"Voice collision: recurring characters '{seen_cast_voice[vid]}' and '{c_low}' share voice ID '{vid}'."
            )
        else:
            seen_cast_voice[vid] = c_low

    # Check per-line voice_id consistency if lines carry voice_id metadata
    line_voices: Dict[str, str] = {}
    for idx, line in enumerate(lines, start=1):
        if not isinstance(line, Mapping):
            continue
        sp = str(line.get("character_id") or line.get("speaker") or "").strip().lower()
        vid = str(line.get("voice_id") or "").strip()
        if not sp or sp == "narrator" or not vid:
            continue
        if sp in line_voices and line_voices[sp] != vid:
            errors.append(
                f"Line {idx}: character '{sp}' voice switched mid-episode ('{line_voices[sp]}' -> '{vid}')."
            )
        line_voices[sp] = vid
        if sp in expected_voices and expected_voices[sp] != vid:
            errors.append(
                f"Line {idx}: character '{sp}' uses voice '{vid}' instead of locked Story Bible voice '{expected_voices[sp]}'."
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def _select_highlights(script_lines: Sequence[Any], limit: int = 5) -> List[Dict[str, Any]]:
    """Pick vivid dialogue and emotional turning-point highlights."""
    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for idx, line in enumerate(script_lines):
        text = _extract_line_str(line, "text")
        if not text:
            continue
        em = str(line.get("emotion", "neutral")).lower() if isinstance(line, Mapping) else "neutral"
        sp = str(line.get("speaker", "narrator")) if isinstance(line, Mapping) else "narrator"
        ten = 0.4
        if isinstance(line, Mapping) and line.get("tension") is not None:
            try:
                ten = float(line["tension"])
            except (TypeError, ValueError):
                ten = 0.4
        score = ten
        if sp != "narrator":
            score += 0.35
        if em in ("twist", "triumph", "warm", "scared", "hook"):
            score += 0.25
        scored.append((score, idx, {"speaker": sp, "emotion": em, "text": text}))

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:limit], key=lambda item: item[1])
    return [c[2] for c in chosen]


def record_episode_completion(
    bible: Dict[str, Any],
    episode_num: int,
    episode_title: str,
    script_lines: Sequence[Any],
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    save: bool = True,
) -> Dict[str, Any]:
    """Update Story Bible summaries, highlights, plot threads, timeline, and Shorts spin-offs."""
    ep = int(episode_num)
    clean_title = _sanitize_creative_title(
        episode_title,
        f"{bible.get('series_title', 'Series')} Chapter {ep}",
    )
    texts = [_extract_line_str(l, "text") for l in script_lines if _extract_line_str(l, "text")]
    highlights = _select_highlights(script_lines, limit=5)

    emotions_ordered: List[str] = []
    tensions: List[float] = []
    speakers_seen: set[str] = set()
    char_ids = {str(c.get("id", "")).lower() for c in (bible.get("characters") or []) if c.get("id")}
    all_text_low = " ".join(texts).lower()

    for line in script_lines:
        if not isinstance(line, Mapping):
            continue
        em = str(line.get("emotion", "")).strip().lower()
        if em in VALID_EMOTIONS and (not emotions_ordered or emotions_ordered[-1] != em):
            emotions_ordered.append(em)
        if line.get("tension") is not None:
            try:
                tensions.append(float(line["tension"]))
            except (TypeError, ValueError):
                pass
        sp = str(line.get("speaker") or "").strip().lower()
        if sp in char_ids:
            speakers_seen.add(sp)
        for c in (line.get("cast") or []) if isinstance(line.get("cast"), list) else []:
            cl = str(c).strip().lower()
            if cl in char_ids:
                speakers_seen.add(cl)

    for c in bible.get("characters") or []:
        first = str(c.get("name", "")).split()[0].lower()
        if first and re.search(rf"\b{re.escape(first)}\b", all_text_low):
            speakers_seen.add(str(c["id"]).lower())

    story_texts = [t for t in texts if not _is_cta_or_meta_line(t)]
    opening_beat = story_texts[0] if story_texts else (texts[0] if texts else clean_title)
    mid_beat = story_texts[len(story_texts) // 2] if len(story_texts) >= 3 else opening_beat
    closing_beat = story_texts[-1] if story_texts else opening_beat
    summary_text = f"{opening_beat} Amid rising stakes, {mid_beat} Ultimately, {closing_beat}"

    # Pick key events from opening, peak tension, twist/turning point, and resolution
    key_events: List[str] = []
    for candidate in (opening_beat, mid_beat, *(h["text"] for h in highlights[:2]), closing_beat):
        if candidate and candidate not in key_events:
            key_events.append(candidate)

    # Identify resolved/closed events for this episode (strictly excluding CTA lines)
    closed_events: List[str] = [f"Episode {ep} arc '{clean_title}' completed: {closing_beat}"]
    open_pts = [pt for pt in (bible.get("unresolved_plot_points") or []) if not _is_cta_or_meta_line(str(pt))]
    resolved_all = list(bible.get("resolved_plot_points") or [])

    if ep >= 5:
        for pt in open_pts:
            msg = f"Resolved in finale ({clean_title}): {pt}"
            closed_events.append(msg)
            if msg not in resolved_all:
                resolved_all.append(msg)
        remaining_open: List[str] = []
    else:
        # Resolve earliest open plot point if script addresses its keywords with closure
        remaining_open = []
        for idx_pt, pt in enumerate(open_pts):
            pt_kw = set(_keywords_for_event(pt))
            matched_closure = any(
                len(pt_kw & set(_keywords_for_event(t))) >= 2
                and any(w in t.lower() for w in ("unlocked", "solved", "found", "cracked", "lifted", "confessed", "restored", "truth"))
                for t in story_texts[-max(5, len(story_texts) // 4):]
            )
            if matched_closure or (idx_pt == 0 and ep >= 3 and len(open_pts) > 1):
                msg = f"Resolved in Episode {ep} ({clean_title}): {pt}"
                closed_events.append(msg)
                if msg not in resolved_all:
                    resolved_all.append(msg)
            else:
                remaining_open.append(pt)
        if ep < 5 and len(story_texts) >= 2:
            relay_seed = f"Unresolved mystery heading into Episode {ep + 1}: {mid_beat}"
            if (
                not _is_cta_or_meta_line(relay_seed)
                and relay_seed not in remaining_open
                and not any(clean_title in r for r in remaining_open)
            ):
                remaining_open.append(relay_seed)

    ep_voices: Dict[str, str] = {}
    for ch_id, prof in (bible.get("voice_assignments") or {}).items():
        if str(ch_id).lower() != "narrator" and isinstance(prof, Mapping):
            vid = str(prof.get("provider_voice_id") or prof.get("voice_id") or "").strip()
            if vid:
                ep_voices[str(ch_id).lower()] = vid
    for line in script_lines:
        if not isinstance(line, Mapping):
            continue
        sp = str(line.get("character_id") or line.get("speaker") or "").strip().lower()
        vid = str(line.get("voice_id") or "").strip()
        if sp and sp != "narrator" and vid:
            ep_voices[sp] = vid

    ep_entry = {
        "episode": ep,
        "title": clean_title,
        "act_role": ARC_ROLES.get(ep, f"Episode {ep}"),
        "summary": summary_text,
        "key_events": key_events[:5],
        "closed_events": closed_events,
        "resolved_plot_points": list(closed_events),
        "dialogue_highlights": highlights,
        "emotional_arc": {
            "stages": emotions_ordered or ["hook", "tense", "twist", "warm"],
            "opening": emotions_ordered[0] if emotions_ordered else "hook",
            "turning_point": "twist" if "twist" in emotions_ordered else (emotions_ordered[len(emotions_ordered) // 2] if emotions_ordered else "tense"),
            "closing": emotions_ordered[-1] if emotions_ordered else "warm",
            "min_tension": round(min(tensions), 2) if tensions else 0.25,
            "peak_tension": round(max(tensions), 2) if tensions else 0.9,
        },
        "characters_featured": sorted(speakers_seen),
        "character_voices": ep_voices,
        "status": "completed",
    }

    ep_summaries = list(bible.get("episode_summaries") or [])
    replaced = False
    for i, item in enumerate(ep_summaries):
        if int(item.get("episode", 0)) == ep:
            ep_summaries[i] = ep_entry
            replaced = True
            break
    if not replaced:
        ep_summaries.append(ep_entry)
        ep_summaries.sort(key=lambda x: int(x.get("episode", 0)))

    bible["episode_summaries"] = ep_summaries
    bible["unresolved_plot_points"] = remaining_open
    bible["resolved_plot_points"] = resolved_all

    # Update chronological timeline
    timeline = [t for t in (bible.get("timeline") or []) if int(t.get("episode", 0)) != ep]
    timeline.append({
        "episode": ep,
        "title": clean_title,
        "act_role": ep_entry["act_role"],
        "status": "completed",
        "events": key_events[:4],
        "characters_featured": sorted(speakers_seen),
    })
    timeline.sort(key=lambda x: int(x.get("episode", 0)))
    bible["timeline"] = timeline

    # Append a fresh self-contained Shorts spin-off derived from this episode
    chars = bible.get("characters") or []
    featured = [c for c in chars if c.get("id") in speakers_seen] or chars[:2]
    lead_name = featured[0]["name"].split()[0] if featured else "Leo"
    partner_name = featured[1]["name"].split()[0] if len(featured) > 1 else lead_name
    cid = _norm_cid(bible.get("channel_id", "backpage"))
    world_prefix = "In this town" if cid == "backpage" else "In this world"
    spin_id = f"{bible.get('series_id', cid)}_ep{ep}_spinoff"
    existing_spins = [s for s in (bible.get("shorts_spin_offs") or []) if s.get("id") != spin_id]
    setting = "twilight_plaza" if cid == "backpage" else "lab_studio"
    new_spin = {
        "id": spin_id,
        "title": f"{lead_name}'s Detour After {clean_title}"[:49],
        "topic": f"{world_prefix}, one small leftover rule from {clean_title} catches {lead_name} and {partner_name} off guard",
        "hook": f"{world_prefix}, nobody touches that rule twice.",
        "featured_characters": [c["id"] for c in featured[:2]],
        "setting": setting,
        "standalone_premise": (
            f"Standalone 50s episode spin-off: {lead_name} and {partner_name} face an immediate visual rule dilemma "
            f"inspired by '{clean_title}', playable cleanly with zero prior episode context."
        ),
        "parent_episode": ep,
        "world_rule": (bible.get("world_rules") or [world_prefix])[0],
        "prompt_hint": "Start on word 1 with the rule, animate 2 crisp visual beats, and flip the ending cleanly.",
    }
    existing_spins.append(new_spin)
    bible["shorts_spin_offs"] = existing_spins

    if save:
        save_story_bible(bible, path=path, history_dir=history_dir)
    return bible


def derive_short_concept_from_bible(
    channel_config: Mapping[str, Any] | str,
    bible: Optional[Mapping[str, Any]] = None,
    path: Optional[Path] = None,
    history_dir: Optional[Path] = None,
    index: int = 0,
) -> Dict[str, Any]:
    """Derive a self-contained Short concept rooted in the active Story Bible universe."""
    if isinstance(channel_config, str):
        cid = _norm_cid(channel_config)
        cfg: Mapping[str, Any] = {"id": cid, "name": cid}
    else:
        cid = _norm_cid(str(channel_config.get("id", "backpage")))
        cfg = channel_config

    resolved_bible: Mapping[str, Any]
    if bible is not None:
        resolved_bible = bible
    else:
        loaded = load_story_bible(cid, path=path, history_dir=history_dir)
        if loaded is not None:
            resolved_bible = loaded
        else:
            # Build in-memory defaults without mutating repo history during pure lookup
            blueprint = _channel_blueprint(cid, 7)
            series_id = f"{cid}_s7_{_slugify(blueprint['series_title'])}"
            resolved_bible = {
                "channel_id": cid,
                "series_number": 7,
                "series_id": series_id,
                "series_title": blueprint["series_title"],
                "tone_profile": blueprint["tone_profile"],
                "audience_rating": {"self_declared_made_for_kids": False, "content_tier": "family_safe"},
                "world_rules": blueprint["world_rules"],
                "characters": blueprint["characters"],
                "shorts_spin_offs": _default_spin_offs(
                    cid, blueprint["series_title"], blueprint["characters"], blueprint["world_rules"], series_id
                ),
            }

    spin_offs = list(resolved_bible.get("shorts_spin_offs") or [])
    if not spin_offs:
        spin_offs = _default_spin_offs(
            cid,
            str(resolved_bible.get("series_title", "Series")),
            list(resolved_bible.get("characters") or []),
            list(resolved_bible.get("world_rules") or []),
            str(resolved_bible.get("series_id", cid)),
        )

    chosen = dict(spin_offs[index % len(spin_offs)])
    char_map = {c["id"]: c for c in (resolved_bible.get("characters") or []) if isinstance(c, Mapping) and c.get("id")}
    featured_ids = list(chosen.get("featured_characters") or [])[:3]
    featured_profiles = [char_map[fid] for fid in featured_ids if fid in char_map]
    if not featured_profiles:
        featured_profiles = list(char_map.values())[:2]

    char_notes = "; ".join(
        f"{c['name']} ({c.get('appearance', {}).get('shirt', '')}, prop: {c.get('appearance', {}).get('prop', '')})"
        for c in featured_profiles
    )
    tone = resolved_bible.get("tone_profile") or {}
    prompt_context = (
        f"Standalone Short in '{resolved_bible.get('series_title')}' universe. "
        f"Setting: {chosen.get('setting', 'daylight_town')}. "
        f"Visual style: {tone.get('aesthetic', 'clean colorful daylight and warm amber palette') if isinstance(tone, Mapping) else tone}. "
        f"Characters: {char_notes}. "
        f"World rule: {chosen.get('world_rule', '')}. "
        f"Self-contained setup for brand-new viewers: {chosen.get('standalone_premise', '')}"
    )

    return {
        "id": chosen.get("id"),
        "title": chosen.get("title"),
        "topic": chosen.get("topic"),
        "clean_topic_name": chosen.get("title"),
        "hook": chosen.get("hook"),
        "featured_characters": [c["id"] for c in featured_profiles],
        "character_profiles": featured_profiles,
        "setting": chosen.get("setting", "daylight_town"),
        "tone_profile": tone,
        "audience_rating": resolved_bible.get("audience_rating", {"self_declared_made_for_kids": False, "content_tier": "family_safe"}),
        "world_rule": chosen.get("world_rule", ""),
        "standalone_premise": chosen.get("standalone_premise", ""),
        "parent_episode": chosen.get("parent_episode", 1),
        "series_id": resolved_bible.get("series_id"),
        "series_title": resolved_bible.get("series_title"),
        "voice_assignments": resolved_bible.get("voice_assignments", {}),
        "prompt_context": prompt_context,
    }


def format_story_bible_prompt_context(
    bible: Optional[Mapping[str, Any]],
    episode_num: int = 1,
) -> str:
    """Format Story Bible characters, relationships, rules, and prior events for prompts."""
    if not bible:
        return ""

    chars_block = []
    for c in bible.get("characters") or []:
        app = c.get("appearance") or {}
        chars_block.append(
            f"- {c.get('id')} ({c.get('name')}, {c.get('role')}): "
            f"{app.get('shirt', '')}, {app.get('pants', '')}, hair={app.get('hair', '')}, prop={app.get('prop', '')}. "
            f"Personality: {c.get('personality', '')} Motivation: {c.get('motivation', '')}"
        )

    rels_block = [
        f"- {r.get('from')} <-> {r.get('to')} ({r.get('relation')}): {r.get('dynamic')}"
        for r in (bible.get("relationships") or [])
    ]

    prior_block = []
    current_role = ARC_ROLES.get(int(episode_num), f"Episode {episode_num}")
    for ep_sum in bible.get("episode_summaries") or []:
        ep_i = int(ep_sum.get("episode", 0))
        if ep_i == int(episode_num) and ep_sum.get("act_role"):
            current_role = str(ep_sum["act_role"])
        elif ep_i < int(episode_num):
            prior_block.append(
                f"- Ep {ep_i} '{ep_sum.get('title')}': {ep_sum.get('summary')}"
            )

    rules = "\n".join(f"- {r}" for r in (bible.get("world_rules") or []))
    open_pts = "\n".join(f"- {p}" for p in (bible.get("unresolved_plot_points") or []))
    tone = bible.get("tone_profile") or {}
    tone_str = (
        f"{tone.get('aesthetic', '')}; {tone.get('pacing', '')}"
        if isinstance(tone, Mapping)
        else str(tone)
    )

    parts = [
        f"STORY BIBLE — Series '{bible.get('series_title')}' ({bible.get('series_id')}), {current_role}",
        f"Tone & Visual Rule (clean natural palette): {tone_str}",
        "World Rules:\n" + rules if rules else "",
        "Cast (keep appearances & motivations consistent):\n" + "\n".join(chars_block) if chars_block else "",
        "Relationships:\n" + "\n".join(rels_block) if rels_block else "",
        "Prior Episode Events (must NOT contradict):\n" + "\n".join(prior_block) if prior_block else "",
        "Active Unresolved Plot Points:\n" + open_pts if open_pts else "",
    ]
    return "\n\n".join(p for p in parts if p)
