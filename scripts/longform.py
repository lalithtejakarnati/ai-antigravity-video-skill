"""Long-Form Video Script Generator (16:9, Minimum 13 to 15+ Minutes).

Strictly enforces:
- Minimum duration: 13 minutes (780 seconds). Target: 15 to 18 minutes.
- Minimum word count: 1,850 to 2,100 words across 130-180 distinct narrative cuts.
- Structural Acts:
  Act I:   The Hook, The Public Deception & The Core Paradox (~2.5 min / ~350 words)
  Act II:  Foundations, Architectural Blueprint & Hidden History (~3 min / ~420 words)
  Act III: Deep Breakdown & Step-by-Step System Mechanics (~3.5 min / ~490 words)
  Act IV:  Compounding Vulnerabilities, Turning Points & Stress Tests (~3.5 min / ~490 words)
  Act V:   The Strategic Playbook, Modern Paradigm Shift & Takeaways (~2.5 min / ~350 words)
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

MIN_LONG_WORDS = 2620
TARGET_LONG_WORDS = 2760
WORDS_PER_MINUTE = 190.0
MIN_LONG_DURATION_SECONDS = 780.0  # Exactly 13 minutes
ROOT_DIR = Path(__file__).resolve().parent.parent

try:
    from scripts.in_this_town import build_long_prompt
except ImportError:  # pragma: no cover - direct scripts/ execution
    try:
        from in_this_town import build_long_prompt
    except ImportError:
        build_long_prompt = None


def _load_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip("\"' ")
    return ""


def _generate_gemini_longform_script(cid: str, topic: str, series_info=None):
    """Generate a factual, theme-aligned 5-Act long-form script via Gemini REST API when available."""
    # Offline under tests only (see run_pipeline): "unittest" alone is a
    # false positive from production import chains.
    if (
        os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1"
        or "PYTEST_CURRENT_TEST" in os.environ
        or ("unittest" in sys.modules and "pytest" in sys.modules)
    ):
        return None
    api_key = _load_gemini_api_key()
    if not api_key:
        return None

    theme_guide = (
        "Channel 'The Back Page' — Style: Viral '@therealkai37 / @Gneef' Surreal Storytelling Compilation. "
        "Tell 6 to 7 back-to-back unforgettable, unrealistic, bizarre-world stories ('In this town...', 'In this world...', 'Never break Rule #...'). "
        "Each story needs an instant 1-line hook, concrete surreal rules, relatable blocky-character names (Leo, Maya, Sam, Owen, Grandma), escalating chaos, and a shocking plot twist ending."
        if cid == "backpage"
        else "Channel 'Practical Tech & Career Lab' — Style: Viral '@therealkai37 / @Miko' Unreal Sci-Fi & Money Simulation Compilation. "
        "Tell 6 to 7 back-to-back surreal futuristic stories ('In this world you earn $100 every blink...', 'Every lie costs $1,000...', 'Floating prices over heads...'). "
        "Each story needs an instant rule hook, wild loopholes, smart underdogs outsmarting billionaire/AI traps, and a jaw-dropping twist."
    )
    series_ctx = ""
    if series_info:
        ep = series_info.get("episode", 1)
        tot = series_info.get("total_episodes", 5)
        stitle = series_info.get("series_title", "")
        cliff = series_info.get("cliffhanger", "")
        series_ctx = (
            f"This is Episode {ep} of {tot} in the continuing anthology '{stitle}'. "
            f"Open immediately on Story One's hook (no greeting on line 1), label transitions as 'Story Two:', 'Story Three:', etc., "
            f"ask viewers once near the end to like & comment which story shocked them most, and close on a teaser leading into: {cliff}"
        )

    prompt = (
        f"Write a narrated YouTube multi-story surreal compilation on the theme: '{topic}'.\n"
        f"{theme_guide}\n{series_ctx}\n"
        "Requirements:\n"
        "- Target 2,300 to 2,500 total spoken words across 115 to 145 punchy narrative lines.\n"
        "- Write numbers cleanly the way they are spoken ('one million', 'three AM', 'one hundred dollars').\n"
        "- Fast, visual storytelling sentences with clear action ('Leo sprints', 'alarms flash', 'the door locks shut', 'a floating counter ticks zero').\n"
        "- Return ONLY a JSON array of objects, each with keys 'text' (narration sentence) and 'caps' "
        "(short punchy visual cue formatted as 'FIRST *PART | SECOND *PART', 3-5 words max, 1-2 starred emphasis words).\n"
    )
    if build_long_prompt:
        prompt += "\n\nAdditional measured 'In This Town' rules:\n" + build_long_prompt(
            topic, cid, series_info=series_info
        )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.7,
        },
    }).encode("utf-8")

    for model_name in ("gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest", "gemini-3.1-flash-lite"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            raw_text = next((p["text"] for p in parts if isinstance(p, dict) and p.get("text")), "")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, list) or len(parsed) < 50:
                continue
            clean = []
            for item in parsed:
                if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                    caps = str(item.get("caps") or "KEY *INSIGHT | DEEP *BREAKDOWN").strip()
                    clean.append({"text": item["text"].strip(), "caps": caps})
            if _wc(clean) >= 1350:
                print(f"[{cid}] Generated dynamic Gemini script via {model_name} ({_wc(clean)} words, {len(clean)} lines)")
                return clean
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
            print(f"[{cid}] Gemini ({model_name}) skipped ({exc}); trying fallback.")
    return None


def _wc(lines):
    return sum(len(l["text"].split()) for l in lines)


def estimate_script_duration(lines, wpm=WORDS_PER_MINUTE, avg_pause_per_line=0.35, lead_outro=2.0) -> float:
    """Accurately estimate speech runtime in seconds given script lines and pause timings."""
    words = _wc(lines)
    speech_seconds = (words / wpm) * 60.0
    pause_seconds = len(lines) * avg_pause_per_line
    return speech_seconds + pause_seconds + lead_outro


def _expand_backpage(topic, current_lines, target_words=TARGET_LONG_WORDS):
    bonus_stories = [
        {"text": f"Bonus Story: In another quiet street of {topic}, hallway mirrors never reflect what stands in front of them right now.", "caps": "BONUS *STORY | TIME *MIRRORS"},
        {"text": "Every glass pane shows twenty-four hours into tomorrow afternoon—including every clumsy mistake you have not made yet.", "caps": "TOMORROW *REFLECTION | HIDDEN *MISTAKES"},
        {"text": "Wait—trying to dodge tomorrow inside the glass only forces the mirror reflection to frown and tap backwards on the frame.", "caps": "GLASS *TAPS | REFLECTION *FROWNS"},
        {"text": "Leo learns the only safe move at sunset is covering every mirror in thick wool blankets before midnight strikes.", "caps": "COVER *MIRRORS | BEFORE *MIDNIGHT"},
        {"text": "Next Story: In this bizarre floating town, nobody ever walks outside without tying their shoes straight onto oak trees.", "caps": "TIED *SHOES | ZERO *GRAVITY"},
        {"text": "Every odd Friday, town gravity gently reverses between nine and ten AM, sending lazy skateboarders bobbing right past clouds.", "caps": "GRAVITY *FLIPS | FLOATING *CLOUDS"},
        {"text": "Maya forgets to clip her ankle rope before homeroom bell—rising straight up into clear sunlight while classmates rescue her with jump ropes.", "caps": "RESCUE *ROPE | CLEAR *SKY"},
        {"text": "Next Story: In this noisy neighborhood, every spoken compliment turns into a real heavy floating gold coin.", "caps": "COMPLIMENTS | BECOME *GOLD *COINS"},
        {"text": "Greedy bankers try shouting fake loud cheers into brass megaphones—only to watch insincere praise crumble into cold gray pebbles.", "caps": "FAKE *PRAISE | TURNS *TO *ROCKS"},
        {"text": "Meanwhile a shy baker who genuinely cheers up sad kids wakes up finding his wooden porch buried underneath gleaming gold.", "caps": "TRUE *KINDNESS | SHINING *GOLD"},
        {"text": "Next Story: In this chilly mountain village, shadows freeze solid whenever old brass bells chime thirteen times at dawn.", "caps": "THIRTEEN *BELLS | FROZEN *SHADOWS"},
        {"text": "Forget which backyard fence your dark shadow stands near, and your sneakers stay glued to frosty grass until high noon arrives.", "caps": "GLUED *SHOES | UNTIL *NOON"},
        {"text": "Wait—when Toby leans over a warm bakery vent, his icy shadow melts right off the bricks and runs ahead to save him a donut.", "caps": "FROZEN *SHADOW | SAVES *A *DONUT"},
        {"text": "Next Story: Never open a bright yellow envelope stamped Return To Sender resting quietly inside an empty metal locker.", "caps": "YELLOW *LETTER | LOCKED *INSIDE"},
        {"text": "Breaking the wax seal swaps your speaking voice cleanly with the principal's loud stadium announcement microphone all Tuesday.", "caps": "VOICE *SWAPPED | STADIUM *SPEAKER"},
        {"text": "Every sleepy whisper during history lecture booms across three city blocks until you find the original sender before sunset.", "caps": "THREE *BLOCKS | FIND *THE *SENDER"},
        {"text": "Next Story: In this coastal harbor town, raindrops fall straight upward whenever anybody breaks a serious secret promise.", "caps": "UPWARD *RAIN | BROKEN *PROMISE"},
        {"text": "Everyone instantly spots who spilled a secret at lunch because silver puddles drift straight toward purple storm clouds above their umbrella.", "caps": "SILVER *PUDDLES | FLOAT *UPWARD"},
        {"text": "Next Story: Every public park bench here remembers exact conversations spoken there for the past one hundred years.", "caps": "MEMORY *BENCHES | HEAR *THE *PAST"},
        {"text": "Sit down eating ice cream at noon and soft echoes whisper forgotten treasure clues hidden beneath the fountain bricks since nineteen twenty.", "caps": "TREASURE *CLUE | BENEATH *BRICKS"},
        {"text": "Wait—Eli digs beneath the loose third cobblestone and pulls up a rusted tin lunchbox filled with sparkling sapphire marbles.", "caps": "RUSTED *BOX | SAPPHIRE *MARBLES"},
        {"text": "Next Story: In this sleepy valley town, every wristwatch runs backward strictly while you feel jealous of your neighbor.", "caps": "BACKWARD *WATCH | ENVY *CLOCK"},
        {"text": "Bitter gossips accidentally rewind themselves back to third-grade pop quizzes until they start genuinely cheering for other people.", "caps": "BACK *TO *SCHOOL | CHEER *INSTEAD"},
        {"text": "Next Story: Nobody here owns an alarm clock—instead, a tiny glowing paper crane knocks on your windowpane precisely when destiny calls.", "caps": "PAPER *CRANE | DESTINY *KNOCKS"},
        {"text": "Chase the folded white bird down misty alleys and you always arrive thirty seconds before someone drops an armored suitcase or adopts a stray puppy.", "caps": "THIRTY *SECONDS | RIGHT *ON *TIME"},
        {"text": "Wait—one brave kid tapes a tiny thank-you note to the crane's wing, and next morning forty golden origami cranes guard his front porch.", "caps": "FORTY *CRANES | GOLDEN *REWARD"},
        {"text": "Next Story: On Maple Lane, forgetting to say please freezes every soup spoon in midair until polite manners return.", "caps": "FROZEN *SPOONS | POLITE *MAGIC"},
        {"text": "One loud spoiled cousin visits for Thanksgiving dinner and ends up chewing cold celery sticks while every fork hovers four feet above his plate.", "caps": "HOVERING *FORKS | LEARN *MANNERS"},
        {"text": "Next Story: At midnight in the old town library, book characters quietly step down off pages whenever nobody signs the visitor sheet.", "caps": "MIDNIGHT *BOOKS | CHARACTERS *WALK"},
        {"text": "Stay hiding behind oak shelves past closing chimes and you might share warm cocoa with detectives, pirates, and three annoyed space wizards.", "caps": "SPACE *WIZARDS | MIDNIGHT *COCOA"},
        {"text": "Story Finale Note: Which rule inside this strange town collection would you actually survive for thirty whole days?", "caps": "WOULD *YOU *SURVIVE | THIRTY *DAYS?"},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        lines.append(bonus_stories[idx % len(bonus_stories)])
        idx += 1
    return lines


def _expand_promptlogic(topic, current_lines, target_words=TARGET_LONG_WORDS):
    bonus_stories = [
        {"text": f"Bonus Simulation Story: Inside {topic}, a glowing pixel timer above every school desk pays extra life minutes for solving smart logic riddles.", "caps": "BONUS *STORY | RIDDLE *TIMER"},
        {"text": "Guess blindly three times in a row and heavy neon bars slam downward over your keyboard until backup hints unlock.", "caps": "BLIND *GUESSING | BARS *LOCK"},
        {"text": "Kira learns one simple rule—testing tiny experiments offline before pressing Deploy earns four hundred extra bonus minutes overnight.", "caps": "TINY *TESTS | BONUS *MINUTES"},
        {"text": "Next Story: In this city simulation, every careless unread notification doubles its physical weight inside your virtual backpack.", "caps": "UNREAD *WEIGHT | HEAVY *BACKPACK"},
        {"text": "Hustlers ignoring five thousand ping alerts get pinned face-first to glowing crosswalk tiles while calm minimalists jog past weightlessly.", "caps": "PINNED *BY *PINGS | LIGHT *FOOT"},
        {"text": "Todd writes an emergency mute-filter script during lunch break—instantly floating fifty feet upward as zero-inbox peace takes hold.", "caps": "FILTER *SCRIPT | ZERO *INBOX"},
        {"text": "Next Story: What if every sleeping citizen dreamed inside the exact same neon strategy server until alarm clocks rang?", "caps": "SHARED *DREAMS | STRATEGY *SERVER"},
        {"text": "While scared kids waste eight nocturnal hours dodging giant maze drones, smart teammates build automatic bridges nobody destroys at sunrise.", "caps": "AUTO *BRIDGES | TEAM *WINS"},
        {"text": "Wait—when morning hits at seven sharp, whoever reached the crystal server spire wakes up knowing five fluent languages instantly.", "caps": "FIVE *LANGUAGES | CRYSTAL *SPIRE"},
        {"text": "Next Story: In this future market, hoarding stale unused skills triggers a bright purple rust meter hovering over your badge.", "caps": "SKILL *RUST | PURPLE *METER"},
        {"text": "Sharing just one helpful shortcut openly with classmates doubles both students' neon XP multiplier simultaneously.", "caps": "SHARING *SKILLS | DOUBLE *BONUS"},
        {"text": "Next Story: Never press Undo Twice inside a holographic city grid after midnight without checking your local state snapshot.", "caps": "UNDO *TWICE | GLITCH *RISK"},
        {"text": "Sam accidentally rewinds Monday coffee right back into dry roasted beans while office gravity flashes pale magenta.", "caps": "REWINDS *MONDAY | FLASHES *MAGENTA"},
        {"text": "Next Story: In sector seven, every time you postpone a five-minute chore, a bright holographic twin spawns on your couch playing video games.", "caps": "LAZY *CLONE | COUCH *PENALTY"},
        {"text": "Skip washing breakfast dishes for four straight mornings and twelve noisy clones eat your entire fridge while arguing over controllers.", "caps": "TWELVE *CLONES | EMPTY *FRIDGE"},
        {"text": "Wait—Nora schedules five tiny two-minute sprints on Saturday morning, watching every loud clone dissolve into harmless green bonus tokens.", "caps": "CLONES *VANISH | GREEN *TOKENS"},
        {"text": "Next Story: Every digital password inside this simulation turns into a real steel padlock weighing down your winter jacket.", "caps": "PASSWORD *LOCKS | HEAVY *JACKET"},
        {"text": "People reusing one-two-three-four get pockets ripped clean open by neon pickpocket drones while cautious builders breeze past featherlight.", "caps": "WEAK *LOCKS | DRONE *RAID"},
        {"text": "Next Story: Imagine if every honest compliment sent on social feeds restored one percent battery life to whoever read it.", "caps": "KIND *COMMENTS | BATTERY *BOOST"},
        {"text": "Cynical trolls sitting at two percent charge suddenly scramble to write helpful tutorials before their whole visor powers black at dusk.", "caps": "HELPFUL *POSTS | POWER *SAVED"},
        {"text": "Next Story: Inside Academy Nine, textbooks are completely blank until you genuinely explain an idea aloud to a confused friend.", "caps": "BLANK *PAGES | TEACH *TO *UNLOCK"},
        {"text": "Silent loners stare at glowing white paper for six hours straight—while study partners watch glowing diagrams spring alive in three dimensions.", "caps": "TEACH *OTHERS | 3D *DIAGRAMS"},
        {"text": "Wait—even explaining basic algebra to a sleepy golden retriever unlocks secret bonus formulas hidden in the margins.", "caps": "PUPPY *STUDENT | SECRET *MARGINS"},
        {"text": "Next Story: What if every unfinished browser tab turned into an actual open door following behind you down Main Street?", "caps": "OPEN *TABS | FLOATING *DOORS"},
        {"text": "Tab hoarders drag ninety-seven creaking oak hallways behind their sneakers until closing all stale windows blasts rocket speed into their heels.", "caps": "CLOSE *THE *TABS | ROCKET *SPEED"},
        {"text": "Next Story: On Pixel Island, stepping onto red tiles pauses real-world aging while stepping onto blue tiles runs twice as fast.", "caps": "RED *TILES | FROZEN *TIME"},
        {"text": "Billionaires buy entire red warehouses sitting idle forever—until they realize zero curiosity leaves green experience meters stuck at level one.", "caps": "LEVEL *ONE | NO *CURIOSITY"},
        {"text": "Smart inventors dance cheerfully across glowing tiles anyway, building flying skateboards instead of hiding inside dull crimson vaults.", "caps": "INVENTORS *FLY | BEYOND *VAULTS"},
        {"text": "Next Story: In Cloud District Zero, every honest apology deletes one heavy traffic cone orbiting inside your daily commute lane.", "caps": "CLEAN *LANES | DROP *THE *EGO"},
        {"text": "Stubborn drivers who refuse admitting small mistakes wind up weaving through four hundred screaming orange barriers all Tuesday morning.", "caps": "FOUR *HUNDRED *CONES | STUBBORN *TAX"},
        {"text": "Wait—one pizza delivery teen apologizes cheerfully for cold garlic knots and clears an express teleport highway straight to every front porch.", "caps": "EXPRESS *LANE | CLEAR *HIGHWAY"},
        {"text": "Next Story: What if every unread textbook chapter hovered silently over your shoulders as an actual floating stone brick?", "caps": "FLOATING *BRICKS | SKIPPED *STUDY"},
        {"text": "Crammers trying to sprint upstairs before finals wobble beneath tall shaky brick towers—until fifteen focused minutes daily turns every block into weightless paper airplanes.", "caps": "DAILY *HABIT | PAPER *PLANES"},
        {"text": "Next Story: Inside Vault Twelve, money never pays for food—instead, vendors scan the total hours you actually spent making strangers smile.", "caps": "SMILE *CURRENCY | VAULT *TWELVE"},
        {"text": "Arrogant tycoons frantically holding doors open and praising bakery pretzels learn generosity turns out far sweeter than shiny metal bars.", "caps": "GENEROSITY *WINS | SWEET *CURRENCY"},
        {"text": "Next Story: Every midnight reboot across Sector Nine shuffles all smartphone icons cleanly into random neon puzzle tiles.", "caps": "SHUFFLED *APPS | FOCUS *TEST"},
        {"text": "Compulsive scrollers waste sunrise hunting lost social feeds while disciplined builders walk directly into sunny parks untouched by blue glass.", "caps": "SUNNY *PARKS | BREAK *THE *SCROLL"},
        {"text": "Next Story: Imagine a city where forgotten childhood promises hatch out of brass streetlamps like glowing mechanical hummingbirds.", "caps": "BRASS *BIRDS | OLD *PROMISES"},
        {"text": "Finish building that rusty backyard treehouse you sketched at age nine and the tiny chrome bird perches cheerfully on your shoulder forever.", "caps": "CHROME *BIRD | PROMISE *KEPT"},
        {"text": "Next Story: Every coffee mug inside Future Labs displays a glowing countdown of how many kind words your teammates still remember hearing from you.", "caps": "TEAM *MEMORY | KIND *WORDS"},
        {"text": "Quiet engineers leaving simple thank-you notes beside late-night code commits unlock golden turbo-charging coffee stations all winter.", "caps": "THANK *YOU *NOTES | GOLDEN *ESPRESSO"},
        {"text": "Comment your favorite bizarre simulation rule below and subscribe so next episode's unreal server glitch plays automatically.", "caps": "COMMENT *FAVORITE | SUBSCRIBE *NOW."},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        lines.append(bonus_stories[idx % len(bonus_stories)])
        idx += 1
    return lines


def _pad_to_target(lines, expander_func, topic, target=MIN_LONG_WORDS):
    """Ensure script satisfies the minimum 13-minute runtime (>=1,850 words and >=780s)."""
    if _wc(lines) < target:
        lines = expander_func(topic, lines, target_words=target)

    # Double-check estimated duration meets minimum 780s (13 minutes)
    est = estimate_script_duration(lines)
    while est < MIN_LONG_DURATION_SECONDS:
        lines = expander_func(topic, lines, target_words=_wc(lines) + 120)
        est = estimate_script_duration(lines)

    return lines


def get_backpage_nokia_script():
    lines = [
        # ACT I: The Summit & The Invisible Rot (lines 1-20)
        {"text": "In the autumn of 2007, the Finnish telecommunications giant Nokia stood at the undisputed summit of the global technology industry.", "caps": "AUTUMN *2007 | THE *UNDISPUTED *SUMMIT"},
        {"text": "Controlling over fifty percent of the worldwide mobile phone market, Nokia was manufacturing hundreds of millions of premium handsets every single year.", "caps": "OVER *50 PERCENT | GLOBAL *MARKET *SHARE"},
        {"text": "Their hardware engineering was globally revered for practically indestructible durability, multi-day battery life, and precision industrial design.", "caps": "LEGENDARY *HARDWARE | UNMATCHED *DURABILITY"},
        {"text": "Forbes magazine famously published a historic front-page cover story featuring Nokia CEO Olli-Pekka Kallasvuo, asking: Can anyone catch the king of the cell phone?", "caps": "FORBES *COVER *STORY | CAN *ANYONE *CATCH *THEM?"},
        {"text": "Yet inside Nokia executive headquarters in Espoo, Finland, an invisible structural rot had already begun quietly metastasizing.", "caps": "HEADQUARTERS *ESPOO | INVISIBLE *STRUCTURAL *ROT"},
        {"text": "Beneath record-setting quarterly revenues and unprecedented shareholder valuations, the technological bedrock was shifting violently beneath their feet.", "caps": "RECORD *REVENUES | GROUND *SHIFTING *VIOLENTLY"},
        {"text": "Within six short years of that triumphant peak, Nokia mobile division would be completely wiped out of existence,", "caps": "SIX *SHORT *YEARS | COMPLETELY *WIPED *OUT"},
        {"text": "losing over two hundred billion dollars in market capitalization and ultimately selling to Microsoft for a humiliating fraction of its former net worth.", "caps": "TWO *HUNDRED *BILLION | TOTAL *VALUE *COLLAPSED"},
        {"text": "Most popular accounts assume Nokia simply failed to recognize that modern touchscreen smartphones were the future of consumer tech.", "caps": "CASUAL *OBSERVERS | ASSUME *BLIND *IGNORANCE"},
        {"text": "They assume conservative Finnish executives laughed off the original iPhone as a fragile, overpriced fashion accessory without a physical keyboard.", "caps": "CONSERVATIVE *EXECUTIVES | DISMISSED *THE *IPHONE"},
        {"text": "But newly declassified internal memos, confidential technical audits, and exhaustive sociological post-mortems reveal a far more terrifying reality.", "caps": "DECLASSIFIED *MEMOS | A *TERRIFYING *REALITY"},
        {"text": "Nokia research laboratories had actually engineered a fully functional capacitive touchscreen smartphone with an integrated online app store three full years before Apple.", "caps": "FUNCTIONAL *PROTOTYPE | THREE *YEARS *BEFORE *APPLE"},
        {"text": "They owned the patents, the global manufacturing supply chains, twenty thousand elite software developers, and tens of billions in cash reserves.", "caps": "ELITE *ENGINEERS | UNRIVALED *GLOBAL *SUPPLY"},
        {"text": "So why did the most dominant hardware empire on planet Earth utterly fail to commercialize their own breakthrough invention?", "caps": "WHY *DID *THEY *FAIL | TO *SHIP *THE *FUTURE?"},
        {"text": "The answer is not found in microprocessors, screen glass, or battery chemistry.", "caps": "NOT *ABOUT *HARDWARE | OR *PROCESSOR *SPEEDS"},
        {"text": "It is found inside the fatal corporate psychology of internal fear, crippling architectural debt, and organizational paralysis.", "caps": "ORGANIZATIONAL *FEAR | SOFTWARE *ARCHITECTURAL *DEBT"},
        {"text": "This is the complete, declassified autopsy of how Nokia lost everything.", "caps": "COMPLETE *AUTOPSY | HOW *NOKIA *LOST *EVERYTHING."},

        # ACT II: The Symbian Trap & Software Architectural Debt (lines 21-42)
        {"text": "To understand Nokia collapse, you must examine the foundational operating system upon which their entire empire was constructed: Symbian OS.", "caps": "THE *CORE *VULNERABILITY | SYMBIAN *OPERATING *SYSTEM"},
        {"text": "Symbian was originally architected in the late nineteen-nineties for lightweight, memory-constrained mobile phones with monochrome screens and numeric keypads.", "caps": "NINETEEN *NINETIES *CODE | MEMORY-CONSTRAINED *PHONES"},
        {"text": "It was brilliant at conserving micro-watts of electrical power and managing voice call radio frequencies,", "caps": "BRILLIANT AT *HARDWARE | MANAGING *RADIO *FREQUENCIES"},
        {"text": "but it was fundamentally hostile to modern graphical application ecosystems, capacitive multi-touch gestures, and dynamic desktop-class multitasking.", "caps": "FUNDAMENTALLY *HOSTILE | TO *TOUCHSCREEN *COMPUTING"},
        {"text": "As Nokia expanded its product catalog to satisfy hundreds of global cellular carriers, Symbian fractured into dozens of incompatible software branches.", "caps": "SOFTWARE *FRACTURED | DOZENS OF *BRANCHES"},
        {"text": "By 2008, there were over fifty-seven divergent builds of Symbian deployed across Nokia consumer hardware line.", "caps": "FIFTY-SEVEN *BUILDS | RUNNING *SIMULTaneously"},
        {"text": "If a software development team wanted to change the visual styling of a single UI button or adjust a font rendering engine,", "caps": "CHANGING A *SINGLE *BUTTON | ADJUSTING *FONT *ENGINES"},
        {"text": "they had to manually rewrite and test code across dozens of legacy handset variants.", "caps": "REWRITING *LEGACY *CODE | MONTHS OF *MANUAL *TESTING"},
        {"text": "Internal Nokia software audits later revealed that writing basic camera applications on Symbian required ten times more lines of code than on Apple iOS.", "caps": "TEN *TIMES *MORE *CODE | THAN *APPLE *IOS"},
        {"text": "Worse still, Nokia internal matrix management structure pitted different engineering divisions into bitter corporate civil wars.", "caps": "MATRIX *MANAGEMENT | INTERNAL *CIVIL *WARS"},
        {"text": "Hardware engineering teams held ultimate power, treating software not as the soul of the product, but as a secondary utility to be squeezed onto microchips.", "caps": "HARDWARE *DOMINANCE | SOFTWARE *TREATED *AS *UTILITY"},
        {"text": "When Steve Jobs walked onto the Macworld stage in January 2007 and unveiled the iPhone, Nokia executives initially examined the device with engineering disdain.", "caps": "MACWORLD *JANUARY *2007 | STEVE *JOBS *UNVEILS *IPHONE"},
        {"text": "They noted that the iPhone dropped cellular calls, lacked 3G data speeds, had a battery that could not survive a full workday, and lacked a physical keyboard.", "caps": "DROPPED *VOICE *CALLS | TERRIBLE *BATTERY *LIFE"},
        {"text": "From a traditional telecommunications hardware perspective, the original iPhone was an objectively flawed radio device.", "caps": "FLAWED *RADIO *DEVICE | TRADITIONAL *SPECS"},
        {"text": "What Nokia leadership failed to comprehend was that consumer telecommunications had ceased to be about voice calls and battery endurance.", "caps": "PARADIGM *SHIFT | NOT *ABOUT *VOICE *CALLS"},
        {"text": "The mobile phone had evolved into an internet-connected, handheld pocket computer whose value was dictated by developer software ecosystems.", "caps": "HANDHELD *COMPUTER | DEVELOPER *SOFTWARE *ECOSYSTEMS."},

        # ACT III: The Culture of Fear & Middle Management Paralysis (lines 43-65)
        {"text": "As Apple iOS and Google Android began rapidly capturing developer mindshare, Nokia executive suite demanded an immediate strategic counter-offensive.", "caps": "DEVELOPER *MINDSHARE | DEMANDING A *COUNTER-OFFENSIVE"},
        {"text": "They launched MeeGo, an ambitious Linux-based operating system designed from the ground up to replace the aging Symbian core.", "caps": "PROJECT *MEEGO | REPLACING *SYMBIAN *CORE"},
        {"text": "Simultaneously, they commanded software teams to modernize Symbian with touch-friendly interfaces to defend current quarterly revenues.", "caps": "MODERNIZING *SYMBIAN | DEFENDING *CURRENT *PROFITS"},
        {"text": "This split Nokia engineering resources into two incompatible, underfunded development camps fighting for executive survival.", "caps": "SPLIT *RESOURCES | TWO *COMPETING *CAMPS"},
        {"text": "A landmark sociological study published by INSEAD professors Timo Vuori and Quy Huy interviewed hundreds of former Nokia managers and engineers.", "caps": "INSEAD *STUDY | INVESTIGATING *MANAGEMENT *CULTURE"},
        {"text": "Their findings uncovered an insidious culture of psychological fear that permeated every single corridor of Nokia organization.", "caps": "CULTURE OF *FEAR | PERMEATING *EVERY *CORRIDOR"},
        {"text": "Top executives were notoriously aggressive, routinely berating subordinates who delivered missed deadlines or pessimistic progress reports.", "caps": "AGGRESSIVE *EXECUTIVES | BERATING *BAD *NEWS"},
        {"text": "Middle managers quickly realized that presenting honest assessments regarding software development delays was a career death sentence.", "caps": "HONEST *ASSESSMENTS | CAREER *DEATH *SENTENCE"},
        {"text": "When software engineers warned that modernizing Symbian was technically impossible without a total architectural rewrite from scratch,", "caps": "TECHNICAL *WARNINGS | IMPOSSIBLE *UNDERTAKINGS"},
        {"text": "middle managers watered down the reports, promising senior vice presidents that delivery schedules were on track.", "caps": "WATERED DOWN *REPORTS | FALSE *REASSURANCES"},
        {"text": "Senior executives were presented with polished PowerPoint presentations that concealed catastrophic bugs, performance bottlenecks, and architectural failures.", "caps": "POWERPOINT *ILLUSIONS | CONCEALED *CATASTROPHIC *BUGS"},
        {"text": "Because executive compensation and corporate bonuses were tied to maintaining quarterly volume shipments of Symbian devices,", "caps": "EXECUTIVE *BONUSES | TIED TO *VOLUME *SHIPMENTS"},
        {"text": "nobody inside the organization possessed the courage to halt the conveyor belt and acknowledge that their core product was already dead on arrival.", "caps": "NOBODY *HALTED *THE *BELT | DEAD *ON *ARRIVAL."},

        # ACT IV: The Burning Platform & The Microsoft Blunder (lines 66-88)
        {"text": "By the year 2010, the illusion could no longer be sustained.", "caps": "YEAR *2010 | THE *ILLUSION *CRUMBLES"},
        {"text": "Google was distributing Android open-source to Samsung, HTC, and Motorola, sparking an explosion of affordable touchscreen smartphones across every global market.", "caps": "ANDROID *EXPLOSION | COMPETING *MANUFACTURERS"},
        {"text": "Apple was dominating the premium, high-margin consumer tier, taking home over seventy percent of the total profit pool in the entire mobile industry.", "caps": "APPLE *DOMINANCE | 70 PERCENT *PROFIT *SHARE"},
        {"text": "In a desperate bid to reset corporate trajectory, Nokia board of directors replaced CEO Olli-Pekka Kallasvuo with Stephen Elop, a former Microsoft executive.", "caps": "STEPHEN *ELOP | FORMER *MICROSOFT *EXECUTIVE"},
        {"text": "In February 2011, Elop issued one of the most infamous internal memos in corporate business history: The Burning Platform memo.", "caps": "FEBRUARY *2011 | BURNING *PLATFORM *MEMO"},
        {"text": "In vivid, apocalyptic language, Elop declared that Nokia was standing on a burning offshore oil rig, surrounded by an ocean of raging fire.", "caps": "BURNING *OIL *RIG | OCEAN OF *RAGING *FIRE"},
        {"text": "He openly stated that Symbian was uncompetitive, MeeGo was years away from commercial viability, and Nokia was falling decades behind Apple and Google.", "caps": "SYMBIAN *UNCOMPETITIVE | FALLING *DECADES *BEHIND"},
        {"text": "While the diagnostic assessment was remarkably accurate, the public leaking of the memo caused immediate, catastrophic economic suicide.", "caps": "LEAKED *MEMO | IMMEDIATE *ECONOMIC *SUICIDE"},
        {"text": "By publicly declaring Symbian dead before having a replacement ready on retail store shelves,", "caps": "DECLARED *SYMBIAN *DEAD | BEFORE *HAVING *A *REPLACEMENT"},
        {"text": "Nokia triggered the classic Osborne Effect: consumer and enterprise orders for existing Nokia phones collapsed off a cliff overnight.", "caps": "THE *OSBORNE *EFFECT | SALES *COLLAPSED *OVERNIGHT"},
        {"text": "Then came the fatal strategic decision that sealed Nokia fate forever.", "caps": "FATAL *STRATEGIC *DECISION | SEALED *NOKIA *FATE"},
        {"text": "Instead of adopting Google Android as a safety hedge alongside Samsung,", "caps": "REJECTING *ANDROID | A *FATAL *STRATEGIC *BLUNDER"},
        {"text": "Stephen Elop signed an exclusive partnership with Microsoft to power all future Nokia smartphones with Windows Phone OS.", "caps": "EXCLUSIVE *PARTNERSHIP | WITH *MICROSOFT *WINDOWS *PHONE"},
        {"text": "Microsoft Windows Phone possessed zero developer momentum, lacked critical consumer applications like Instagram and YouTube, and had negligible carrier support.", "caps": "ZERO *DEVELOPER *MOMENTUM | MISSING *ESSENTIAL *APPS"},
        {"text": "Nokia had voluntarily abandoned their existing fifty-percent market share to become the sole passenger on a sinking Microsoft lifeboat.", "caps": "ABANDONED *MARKET *SHARE | SINKING *MICROSOFT *LIFEBOAT."},

        # ACT V: The Modern Autopsy & Strategic Lessons (lines 89-108)
        {"text": "The downstream consequences were brutal, rapid, and mathematically irreversible.", "caps": "BRUTAL *CONSEQUENCES | MATHEMATICALLY *IRREVERSIBLE"},
        {"text": "Between 2011 and 2013, Nokia smartphone market share plummeted from over thirty-five percent to under three percent.", "caps": "MARKET *SHARE *PLUMMETED | FROM *35% *TO *UNDER *3%"},
        {"text": "The company bled billions of euros in operating cash every quarter, shutting down historic factories and laying off tens of thousands of loyal workers.", "caps": "BLEEDING *BILLIONS | TENS OF *THOUSANDS *LAID *OFF"},
        {"text": "In September 2013, the inevitable surrender arrived: Microsoft acquired Nokia entire mobile handset business for 7.2 billion dollars.", "caps": "SEPTEMBER *2013 | SOLD *FOR *7.2 *BILLION"},
        {"text": "Less than two years later, Microsoft wrote down the entire acquisition as a total financial loss, exiting the mobile handset business completely.", "caps": "TOTAL *FINANCIAL *LOSS | WRITTEN *OFF *COMPLETELY"},
        {"text": "The tragedy of Nokia is not that they were out-innovated by Silicon Valley startups.", "caps": "NOT *OUT-INNOVATED | BY *SILICON *VALLEY"},
        {"text": "Nokia held the patents, conceived the technology, engineered the prototypes, and commanded the global supply chain.", "caps": "HELD *THE *PATENTS | COMMANDED *THE *SUPPLY"},
        {"text": "Their downfall was caused by cognitive lock-in: the inability of successful leaders to cannibalize the very cash cow that made them rich.", "caps": "COGNITIVE *LOCK-IN | UNWILLING *TO *CANNIBALIZE"},
        {"text": "It was caused by organizational fear, where corporate incentives rewarded middle managers for hiding technical reality from senior executives.", "caps": "ORGANIZATIONAL *FEAR | HIDING *TECHNICAL *REALITY"},
        {"text": "And it was caused by software architectural debt, treating software as a secondary commodity rather than the foundational substrate of user experience.", "caps": "ARCHITECTURAL *DEBT | SOFTWARE *IS *THE *FOUNDATION"},
        {"text": "Today, Nokia survives as an industrial telecommunications network provider, building 5G cellular towers and fiber optic infrastructure.", "caps": "SURVIVES AS *NETWORK *PROVIDER | 5G *INFRASTRUCTURE"},
        {"text": "Yet their collapse remains the premier case study taught in elite business schools across the globe.", "caps": "PREMIER *CASE *STUDY | IN *BUSINESS *SCHOOLS"},
        {"text": "It proves that no matter how vast your market share, how deep your cash reserves, or how brilliant your hardware engineering,", "caps": "NO *MATTER *YOUR *SIZE | OR *BILLIONS *IN *CASH"},
        {"text": "the moment an organization stops telling itself the truth about technological reality, the clock begins ticking toward total extinction.", "caps": "FACING *TECHNICAL *TRUTH | OR *FACE *EXTINCTION."},
    ]
    return lines


def get_promptlogic_index_funds_script():
    lines = [
        # ACT I: The High-RPM Wealth Architecture & The Fee Drag Trap (lines 1-20)
        {"text": "Here is the complete, high-fidelity architectural walkthrough for building a battle-tested, tax-advantaged index fund portfolio in exactly fifteen minutes.", "caps": "COMPLETE *ARCHITECTURE | TAX-ADVANTAGED *PORTFOLIO"},
        {"text": "Most professionals work forty to sixty hours every week trading their finite cognitive energy for a monthly salary,", "caps": "TRADING *FINITE *ENERGY | FOR *A *MONTHLY *SALARY"},
        {"text": "only to let their accumulated capital sit completely idle in low-yield checking accounts losing real purchasing power to compound inflation.", "caps": "IDLE *CHECKING *ACCOUNTS | EATEN *BY *INFLATION"},
        {"text": "Those who do attempt investing frequently fall into the classic retail trap of active stock picking, chasing speculative crypto hype, or paying exorbitant management fees to mutual fund managers.", "caps": "RETAIL *TRAP | EXPENSIVE *MUTUAL *FUND *FEES"},
        {"text": "According to the official S&P Indices Versus Active scorecard, over ninety percent of professional actively managed equity funds fail to beat a simple low-cost index over a fifteen-year horizon.", "caps": "90 PERCENT *FAIL | OVER *15-YEAR *HORIZON"},
        {"text": "When an active financial advisor charges a seemingly modest one percent annual expense ratio alongside management wrap fees,", "caps": "ONE *PERCENT *FEE | SEEMINGLY *MODEST"},
        {"text": "that single percentage fee silently siphons away nearly thirty percent of your portfolio total compounding wealth over a thirty-year investment timeline.", "caps": "DRAINS *30 PERCENT | OF *LIFETIME *WEALTH"},
        {"text": "Mathematical reality dictates that in finance, costs compound exponentially in reverse: every basis point saved in fees is pure compounding equity directly into your net worth.", "caps": "MATHEMATICAL *REALITY | EVERY *BASIS *POINT *COMPOUNDS"},
        {"text": "By shifting from emotional, discretionary speculation to deterministic, automated market exposure,", "caps": "DETERMINISTIC *SYSTEMS | ELIMINATING *SPECULATION"},
        {"text": "you capture the collective productivity, innovation, and earnings growth of thousands of global corporations with near-zero friction.", "caps": "GLOBAL *CORPORATE *EARNINGS | NEAR-ZERO *FRICTION"},
        {"text": "This walkthrough breaks down the exact three-fund core architecture, the tax-location hierarchy, and the automated rebalancing algorithm that runs on complete autopilot.", "caps": "THREE-FUND *CORE | AUTOMATED *TAX-LOCATION"},
        {"text": "Whether you are starting with five hundred dollars or optimizing half a million in accumulated earnings, this is the foundational financial operating system.", "caps": "FOUNDATIONAL *SYSTEM | ZERO *EMOTIONAL *FRICTION."},

        # ACT II: The Three-Fund Core Blueprint (lines 21-42)
        {"text": "At the architectural core of modern portfolio theory sits the Three-Fund Model, popularized by Vanguard founder Jack Bogle.", "caps": "THREE-FUND *MODEL | JACK *BOGLE *FOUNDATION"},
        {"text": "The entire system is constructed using three liquid, ultra-low-cost exchange-traded funds or broad index funds.", "caps": "THREE *LIQUID *ETFS | BROAD *MARKET *EXPOSURE"},
        {"text": "Component number one is the Total US Stock Market Index, commonly tracked via low-cost ticker symbols like VTI, ITOT, or Vanguard VTSAX.", "caps": "COMPONENT *ONE | TOTAL *US *STOCK *MARKET"},
        {"text": "With a micro expense ratio of just three basis points, a single purchase gives you instantaneous ownership across nearly four thousand publicly traded American companies,", "caps": "FOUR *THOUSAND *COMPANIES | THREE *BASIS *POINTS"},
        {"text": "spanning large-cap tech titans, mid-sized industrial leaders, and emerging small-cap innovators.", "caps": "LARGE-CAP *TITANS | SMALL-CAP *INNOVATORS"},
        {"text": "Component number two is the Total International Stock Market Index, represented by broad funds like VXUS or IXUS.", "caps": "COMPONENT *TWO | TOTAL *INTERNATIONAL *INDEX"},
        {"text": "While American equities have experienced historic outperformance over the past decade, economic history proves that global market leadership rotates in secular cycles.", "caps": "GLOBAL *DIVERSIFICATION | SECULAR *ROTATION *CYCLES"},
        {"text": "By allocating to international developed and emerging economies across Europe, Asia, and Latin America,", "caps": "DEVELOPED *AND *EMERGING | EXPANDING *OPPORTUNITY"},
        {"text": "you eliminate single-country geopolitical vulnerability and capture international corporate dividends at highly attractive price-to-earnings valuations.", "caps": "ELIMINATING *RISK | ATTRACTIVE *VALUATIONS"},
        {"text": "Component number three is the Total Bond Market Index, anchored by Treasury-backed funds like BND or AGG.", "caps": "COMPONENT *THREE | TOTAL *BOND *MARKET"},
        {"text": "Fixed income does not exist to generate explosive capital appreciation; it serves as a mathematical volatility damper and liquidity stabilizer.", "caps": "VOLATILITY *DAMPER | LIQUIDITY *STABILIZER"},
        {"text": "During acute equity market drawdowns and liquidity shocks, high-quality government bonds preserve principal and provide dry powder for automated rebalancing.", "caps": "PRESERVING *PRINCIPAL | REBALANCING *DRY *POWDER."},

        # ACT III: Asset Location & Tax Efficiency Hierarchy (lines 43-65)
        {"text": "Owning the right index assets is only half the battle; where you physically house those assets dictates your effective post-tax yield.", "caps": "ASSET *LOCATION | OPTIMIZING *POST-TAX *YIELD"},
        {"text": "Tax drag is one of the single greatest silent killers of investment compounding.", "caps": "TAX *DRAG | SILENT *COMPOUNDING *KILLER"},
        {"text": "We implement a strict three-tier tax optimization hierarchy across your account structure.", "caps": "THREE-TIER *HIERARCHY | ACCOUNT *OPTIMIZATION"},
        {"text": "Tier One is the Triple Tax-Advantaged Health Savings Account, or HSA, paired with a high-deductible health plan.", "caps": "TIER *ONE | TRIPLE *TAX-ADVANTAGED *HSA"},
        {"text": "Contributions are tax-deductible going in, investments grow completely tax-free inside the account, and withdrawals for qualified medical expenses are permanently tax-free.", "caps": "TAX-FREE *GOING IN | TAX-FREE *FOREVER"},
        {"text": "By paying current healthcare expenses out of pocket and saving receipts, your HSA acts as an untouchable stealth retirement engine with zero tax liability.", "caps": "STEALTH *RETIREMENT | ZERO *TAX *LIABILITY"},
        {"text": "Tier Two represents Tax-Free Growth Accounts: the Roth IRA and Roth 401k.", "caps": "TIER *TWO | ROTH *IRA *TAX-FREE *GROWTH"},
        {"text": "Funded with post-tax income, every single dollar of compounding growth inside a Roth account can be withdrawn completely tax-free in retirement.", "caps": "POST-TAX *INCOME | WITHDRAWN *TAX-FREE"},
        {"text": "Place your highest expected-growth assets, specifically your Total US Equities and aggressive international equities, inside your Roth accounts to maximize tax-free wealth generation.", "caps": "MAXIMIZE *GROWTH | HIGHEST *EXPECTED *RETURNS"},
        {"text": "Tier Three is Tax-Deferred Infrastructure: traditional pre-tax 401k and Traditional IRA accounts.", "caps": "TIER *THREE | TAX-DEFERRED *401K"},
        {"text": "Contributions immediately reduce your current top marginal income tax bracket, compounding pre-tax dollars for decades before paying ordinary income tax upon distribution.", "caps": "LOWER *CURRENT *TAX | COMPOUND *PRE-TAX *DOLLARS"},
        {"text": "And Tier Four is your Standard Taxable Brokerage Account.", "caps": "TIER *FOUR | STANDARD *TAXABLE *BROKERAGE"},
        {"text": "Here, prioritize broad market equity ETFs like VTI because they distribute minimal taxable capital gains, benefiting from preferential long-term capital gains tax rates.", "caps": "LONG-TERM *CAPITAL *GAINS | MINIMAL *TAXABLE *DISTRIBUTIONS."},

        # ACT IV: Automated Execution & Rebalancing Algorithms (lines 66-88)
        {"text": "The greatest vulnerability in any investment strategy is the human operator.", "caps": "HUMAN *VULNERABILITY | EMOTIONAL *DECISION *MAKING"},
        {"text": "When markets crash thirty percent during macroeconomic panics, human intuition screams at you to sell and preserve cash.", "caps": "MACROECONOMIC *PANIC | THE *URGE *TO *SELL"},
        {"text": "When markets reach euphoric all-time highs, retail psychology compels you to pour in extra savings right at the peak.", "caps": "EUPHORIC *HIGHS | BUYING *AT *THE *PEAK"},
        {"text": "To achieve deterministic financial freedom, you must remove yourself from the execution loop entirely.", "caps": "REMOVE *YOURSELF | FROM *THE *EXECUTION *LOOP"},
        {"text": "Configure automated payroll splits so that the exact morning your salary deposits, predetermined capital automatically routes to your accounts.", "caps": "AUTOMATED *PAYROLL *SPLITS | ZERO-TOUCH *ROUTING"},
        {"text": "Automate recurring dollar-cost averaging buys every single Monday or twice monthly without looking at daily candlestick price action.", "caps": "DOLLAR-COST *AVERAGING | EVERY *SINGLE *WEEK"},
        {"text": "Next, implement an automated rebalancing rule based on rebalancing tolerance bands rather than calendar dates.", "caps": "REBALANCING *BANDS | MATHEMATICAL *RULES"},
        {"text": "Suppose your target strategic asset allocation is seventy percent US Stocks, twenty percent International, and ten percent Bonds.", "caps": "TARGET *ALLOCATION | 70 / 20 / 10 *SPLIT"},
        {"text": "Establish a five percent relative drift band trigger.", "caps": "FIVE *PERCENT *DRIFT | TRIGGER *POINT"},
        {"text": "When equities rally aggressively and US Stocks drift to seventy-six percent of your portfolio,", "caps": "EQUITIES *RALLY | ALLOCATION *DRIFTS *UP"},
        {"text": "you do not trigger taxable sales in brokerage accounts.", "caps": "AVOID *TAXABLE *SALES | NO *UNNECESSARY *TAX"},
        {"text": "Instead, route all new incoming bi-weekly deposits exclusively into your underweight assets—bonds and international—until equilibrium is restored.", "caps": "INCOMING *DEPOSITS | RESTORE *EQUILIBRIUM"},
        {"text": "This algorithmic process systematically forces you to buy undervalued assets when they are cheap and avoid overpaying for overextended sectors on autopilot.", "caps": "SYSTEMATICALLY *BUY *CHEAP | MATHEMATICAL *DISCIPLINE."},

        # ACT V: Compounding Leverage & The 30-Year Wealth Trajectory (lines 89-108)
        {"text": "Let us examine the empirical mathematical trajectory of this automated system over a multi-decade horizon.", "caps": "EMPIRICAL *TRAJECTORY | OVER *THIRTY *YEARS"},
        {"text": "Historical market data across the past century demonstrates that a broad total stock market index has delivered an average annualized return of roughly ten percent before inflation.", "caps": "10 PERCENT *ANNUAL *RETURN | HISTORICAL *AVERAGE"},
        {"text": "Even after factoring in historical inflation of three percent, real wealth compounds at approximately seven percent annually.", "caps": "SEVEN *PERCENT *REAL *GROWTH | AFTER *INFLATION"},
        {"text": "Under the mathematical Rule of 72, seven percent real compound growth doubles your purchasing power every single decade.", "caps": "RULE *OF *72 | PURCHASING *POWER *DOUBLES"},
        {"text": "If a professional automates an investment of one thousand dollars per month into this low-cost index architecture,", "caps": "ONE *THOUSAND *A *MONTH | AUTOMATED *DISCIPLINE"},
        {"text": "their total out-of-pocket capital invested over thirty years equals three hundred and sixty thousand dollars.", "caps": "360,000 *INVESTED | OUT-OF-POCKET *CAPITAL"},
        {"text": "Yet due to the unstoppable exponential curve of compound interest with zero fee drag,", "caps": "EXPONENTIAL *CURVE | COMPOUND *INTEREST"},
        {"text": "their ending portfolio balance exceeds 1.2 million dollars in real, inflation-adjusted purchasing power, generating over fifty thousand dollars in passive annual cashflow.", "caps": "OVER *1.2 *MILLION | PASSIVE *ANNUAL *CASHFLOW"},
        {"text": "More importantly, because this entire financial infrastructure operates on deterministic rules, it requires zero hours of daily portfolio monitoring.", "caps": "ZERO *HOURS *MONITORING | RUNS *ON *RULES"},
        {"text": "You never waste mental bandwidth checking daily financial news, worrying about Federal Reserve interest rate meetings, or stressing over quarterly earnings reports.", "caps": "ZERO *MENTAL *BANDWIDTH | ELIMINATE *FINANCIAL *ANXIETY"},
        {"text": "Your money works for you with greater mechanical efficiency than any hedge fund manager charging exorbitant fees.", "caps": "MECHANICAL *EFFICIENCY | COMPOUNDING *FOR *YOU"},
        {"text": "True wealth in 2026 is not about working harder or taking reckless financial gambles.", "caps": "TRUE *WEALTH | NOT *ABOUT *GAMBLING"},
        {"text": "It is about building automated, low-cost financial architecture that quietly compounds in the background while you focus on doing your best creative and engineering work.", "caps": "AUTOMATED *ARCHITECTURE | COMPOUNDING *ON *AUTOPILOT."},
    ]
    return lines


def build_generic_backpage_script(topic, category_tag):
    """Viral @therealkai37 / @Gneef multi-story surreal anthology compilation fallback."""
    lines = [
        {"text": f"Story One: {topic.rstrip('.?!')}.", "caps": "STORY *ONE | FORBIDDEN *WORLD"},
        {"text": "Right above Main Street, glowing warning signs enforce a rule that nobody in town ever dares question out loud.", "caps": "GLOWING *SIGNS | STRANGE *TOWN *RULE"},
        {"text": "Kids invent wild shortcuts on pogo sticks and wagons while suspicious neighbors watch from behind bright living room curtains.", "caps": "WILD *SHORTCUTS | WATCHING *NEIGHBORS"},
        {"text": "Only Leo decides to test what actually triggers at sunset when the golden courtyard clock ticks zero.", "caps": "LEO *TESTS | SUNSET *TIMER"},
        {"text": "Alarm bells clang across every rooftop as heavy vault doors swing open down the empty street.", "caps": "ROOFTOP *ALARMS | VAULT *DOORS *OPEN"},
        {"text": "Running at full sprint past barking dogs and spinning streetlamps, Leo spots one glowing loophole nobody noticed before.", "caps": "HIDDEN *LOOPHOLE | FULL *SPRINT"},
        {"text": "The moment he taps the hidden switch, the entire cursed rule flips upside down—turning the whole town into chaos.", "caps": "RULE *FLIPS | TOTAL *CHAOS"},
        {"text": "Story Two: In this town, every time someone breaks a promise after midnight, another bedroom door locks permanently shut.", "caps": "STORY *TWO | LOCKED *DOORS"},
        {"text": "Maya counts three red padlocks hovering over her closet while heavy slow footsteps climb straight up the wooden staircase.", "caps": "THREE *PADLOCKS | HEAVY *STEPS"},
        {"text": "Wait—instead of hiding under her desk, Maya opens the bedroom window and throws a ringing alarm clock onto the lawn.", "caps": "CLEVER *TRICK | WINDOW *ESCAPE"},
        {"text": "Every shadow in the hallway chases the noise outside while Maya slips free into crisp golden morning light.", "caps": "CHASES *NOISE | SAVED *AT *DAWN."},
        {"text": "Story Three: In this bizarre school, anyone who whispers an honest secret grows three inches taller right in the classroom.", "caps": "STORY *THREE | GROWING *TRUTH"},
        {"text": "Short kids spill silly pranks during algebra until Sam accidentally whispers a six-foot-tall confession straight into the principal's mic.", "caps": "CONFESSION *ON *MIC | RISES *TO *CEILING"},
        {"text": "His messy hair pokes clean through the auditorium ceiling tiles before the cheering crowd erupts into nonstop laughter.", "caps": "THROUGH *THE *ROOF | CROWD *LAUGHS."},
    ]
    return lines


def get_promptlogic_learning_script(topic):
    """High-retention masterclass on Spaced Repetition, Cognitive Science & First-Attempt Exam Mastery."""
    lines = [
        # Act I: The Forgetting Curve Paradox & Why Cramming Fails (~100 words)
        {"text": f"Here is the exact cognitive architecture behind {topic}.", "caps": "COGNITIVE *ARCHITECTURE | FIRST-ATTEMPT *MASTERY"},
        {"text": "Every year, millions of high-performing candidates fail high-stakes professional certifications not because they lack intelligence, but because they study using broken cognitive models.", "caps": "BROKEN *STUDY *MODELS | HIGH-STAKES *EXAMS"},
        {"text": "Most students rely on passive re-reading, endless highlighter marathons, and desperate last-minute cramming sessions that flood short-term working memory.", "caps": "PASSIVE *RE-READING | WORKING *MEMORY *OVERLOAD"},
        {"text": "According to the foundational Ebbinghaus Forgetting Curve, the human brain discards up to seventy percent of newly acquired information within just twenty-four hours,", "caps": "FORGETTING *CURVE | SEVENTY *PERCENT *LOST"},
        {"text": "unless that memory trace is systematically reinforced at mathematically calibrated intervals.", "caps": "CALIBRATED *INTERVALS | SYSTEMATIC *REINFORCEMENT"},
        {"text": "When you understand how long-term memory encoding actually functions in the brain,", "caps": "LONG-TERM *ENCODING | HOW *NEURONS *CONSOLIDATE"},
        {"text": "you can transform exam preparation from stressful guesswork into a deterministic retention pipeline.", "caps": "DETERMINISTIC *PIPELINE | ZERO *GUESSWORK."},

        # Act II: The Mathematical Memory Matrix & Algorithm Intervals (~120 words)
        {"text": "At the heart of high-speed learning is the Spaced Repetition Memory Matrix, powered by the proven SuperMemo SM-Two algorithmic framework.", "caps": "SPACED *REPETITION | ALGORITHMIC *FRAMEWORK"},
        {"text": "Instead of reviewing study material linearly from page one to five hundred,", "caps": "ABANDON *LINEAR *STUDY | TARGETED *INTERVALS"},
        {"text": "the matrix divides concepts into five progressive retention boxes using the classic Leitner methodology.", "caps": "FIVE *RETENTION *BOXES | LEITNER *METHODOLOGY"},
        {"text": "Every new concept enters Box One, requiring immediate testing within twenty-four hours.", "caps": "BOX *ONE | TWENTY-FOUR *HOUR *CYCLE"},
        {"text": "When you successfully recall a concept without looking at the answer, it graduates to Box Two, extending the review window to three days.", "caps": "BOX *TWO | THREE-DAY *INTERVAL"},
        {"text": "Consecutive correct retrievals advance the card to Box Three for seven days, Box Four for two weeks, and Box Five for thirty days.", "caps": "PROGRESSIVE *EXPANSION | UP TO *THIRTY *DAYS"},
        {"text": "Crucially, the exact second you fail to recall an item, it instantly drops back to Box One for immediate recalibration.", "caps": "INSTANT *RECALIBRATION | DROPS TO *BOX *ONE."},

        # Act III: Atomization & The Active Recall Engine (~110 words)
        {"text": "To make this learning matrix function with maximum efficiency, you must master the fundamental rule of flashcard atomization.", "caps": "FLASHCARD *ATOMIZATION | SINGLE-CONCEPT *UNITS"},
        {"text": "Never create dense, paragraph-length flashcards with multiple confusing bullet points.", "caps": "AVOID *DENSE *CARDS | ELIMINATE *CONFUSION"},
        {"text": "Each card must test exactly one atomic concept, formula, or architectural decision point.", "caps": "ONE *ATOMIC *CONCEPT | SHARP *RETRIEVAL"},
        {"text": "Combine this with rigorous active recall: force your brain to generate the explanation out loud before flipping the card.", "caps": "ACTIVE *RECALL | EFFORTFUL *RETRIEVAL"},
        {"text": "Neurological research demonstrates that it is the difficult, effortful act of memory retrieval that physically strengthens synaptic pathways.", "caps": "STRENGTHENING *SYNAPSES | EFFORTFUL *RECOVERY"},
        {"text": "Passive recognition feels easy and comfortable, but effortful active retrieval is what builds permanent neurological storage.", "caps": "PERMANENT *STORAGE | NOT *PASSIVE *ILLUSIONS."},

        # Act IV: Interleaving, Error Logs & Stress Testing (~120 words)
        {"text": "Next, high-scoring candidates implement interleaved practice rather than blocked repetition.", "caps": "INTERLEAVED *PRACTICE | SHUFFLE *PROBLEM *TYPES"},
        {"text": "If you study database architecture for four consecutive hours, your brain develops a false sense of cognitive fluency.", "caps": "COGNITIVE *FLUENCY | AVOID *BLOCKED *STUDY"},
        {"text": "Instead, shuffle questions across networking, security, algorithms, and system design in random succession.", "caps": "RANDOM *SUCCESSION | SIMULATING *EXAM *CONDITIONS"},
        {"text": "This forces your prefrontal cortex to continually classify the problem domain, perfectly mirroring the pressure of the live examination environment.", "caps": "PREFRONTAL *CORTEX | CLASSIFYING *DOMAINS"},
        {"text": "Simultaneously, maintain a dedicated Error Diagnosis Ledger for every missed mock question.", "caps": "ERROR *LEDGER | ROOT-CAUSE *ANALYSIS"},
        {"text": "Document the precise root cause: was it a conceptual gap, a misread keyword, or an edge-case calculation error?", "caps": "CONCEPTUAL *GAP | OR *EDGE-CASE *ERROR?"},
        {"text": "By treating every mistake as an actionable debugging telemetry signal, you eliminate your blind spots systematically before test day.", "caps": "DEBUGGING *TELEMETRY | ELIMINATING *BLIND *SPOTS."},

        # Act V: The First-Attempt Blueprint & Exam-Day Execution (~110 words)
        {"text": "In the final fourteen days before your certification appointment, your study strategy shifts from broad ingestion to targeted high-yield review.", "caps": "FINAL *FOURTEEN *DAYS | HIGH-YIELD *CONVERGENCE"},
        {"text": "Filter your spaced repetition matrix to surface only cards with historical recall difficulty scores above sixty percent.", "caps": "HIGH-DIFFICULTY *CARDS | TARGETED *DRILLING"},
        {"text": "Taper your workload during the final forty-eight hours to clear mental fatigue and maximize neurological consolidation during sleep.", "caps": "TAPER *WORKLOAD | CLEAR *MENTAL *FATIGUE"},
        {"text": "When you sit down at the testing terminal, you are not hoping for good luck or praying for easy questions.", "caps": "NO *RELIANCE *ON *LUCK | CALM *CONFIDENCE"},
        {"text": "You are executing a scientifically validated retrieval algorithm that has systematically mastered every single domain on the syllabus.", "caps": "VALIDATED *ALGORITHM | SYSTEMATIC *MASTERY"},
        {"text": "This is how top technical professionals conquer demanding certification exams on their very first attempt,", "caps": "PASS ON *FIRST *ATTEMPT | MAXIMUM *CAREER *LEVERAGE"},
        {"text": "and build durable lifelong knowledge that delivers massive career leverage for years to come.", "caps": "LIFELONG *KNOWLEDGE | EXPONENTIAL *CAREER *GROWTH."},
    ]
    return lines


def build_generic_promptlogic_script(topic, category_tag):
    """Viral @therealkai37 / @Miko sci-fi simulation multi-story compilation fallback."""
    lines = [
        {"text": f"Story One: {topic.rstrip('.?!')}.", "caps": "STORY *ONE | UNREAL *SIMULATION"},
        {"text": "Every citizen in this glowing cyber metropolis wakes up wearing a holographic HUD floating smoothly above their hair.", "caps": "FLOATING *HUD | CYBER *CITY"},
        {"text": "While flashy millionaires panic over dropping neon numbers, a quiet coder named Kai spots an absurd mathematical glitch in the code.", "caps": "KAI *SPOTS | SYSTEM *GLITCH"},
        {"text": "Red alarm drones swarm down empty grid boulevards as Kai races inside a towering glass vault before midnight hits.", "caps": "ALARM *DRONES | SERVER *VAULT"},
        {"text": "With three seconds left on the glowing counter, Kai reverses the rule cleanly—turning everyone's zero into an overnight jackpot.", "caps": "REVERSES *RULE | MASSIVE *JACKPOT."},
        {"text": "Story Two: In this simulated neighborhood, every tiny decision displays its exact dollar value in bright neon sky letters.", "caps": "STORY *TWO | FUTURE *VALUES"},
        {"text": "Choosing lazy scrolling sparks instant red minus signs across your wrist while smart automated systems shower golden coins down from clouds.", "caps": "RED *DRAINS | GOLD *SYSTEMS"},
        {"text": "Maya builds one clever overnight script that frees every teenager on her block to chase wild creative inventions.", "caps": "ONE *SCRIPT | FREES *THE *BLOCK."},
        {"text": "Story Three: What if time worked like prepaid mobile data, draining faster every single time you complained out loud?", "caps": "STORY *THREE | COMPLAINTS *COST *TIME"},
        {"text": "Grumpy bosses accidentally burn away decades in traffic jams while optimistic tinkerers earn extra sunlit weekends forever.", "caps": "GRUMPY *LOSS | OPTIMISTS *WIN."},
    ]
    return lines


def build_long_form_script(channel_config, topic_entry):
    """Entry point for generating a verified long-form script (minimum 13 minutes / 1,850+ words).

    Resolves curated series scripts first, then dynamic Gemini generation, then
    theme-aligned analytical fallbacks, weaving cold-open hooks and causal teasers.
    """
    cid = channel_config["id"]
    topic = topic_entry["topic"]
    cat_tag = topic_entry.get("category_tag", "General")
    topic_lower = topic.lower()
    series_info = topic_entry.get("series_info")

    curated_lines = None
    try:
        from scripts.series_scripts import get_curated_episode_script
        curated_lines = get_curated_episode_script(cid, topic)
    except ImportError:
        try:
            from series_scripts import get_curated_episode_script
            curated_lines = get_curated_episode_script(cid, topic)
        except ImportError:
            curated_lines = None

    used_curated = False
    if curated_lines:
        raw_lines = [dict(x) for x in curated_lines]
        used_curated = True
    elif cid == "backpage":
        if "nokia" in topic_lower:
            raw_lines = get_backpage_nokia_script()
        else:
            raw_lines = _generate_gemini_longform_script(cid, topic, series_info) or build_generic_backpage_script(topic, cat_tag)
    else:
        if "index fund" in topic_lower or "portfolio" in topic_lower or "invest" in topic_lower:
            raw_lines = get_promptlogic_index_funds_script()
        elif "exam" in topic_lower or "spaced repetition" in topic_lower or "memory" in topic_lower or "certification" in topic_lower or "learn" in topic_lower or "polyglot" in topic_lower:
            raw_lines = get_promptlogic_learning_script(topic)
        else:
            raw_lines = _generate_gemini_longform_script(cid, topic, series_info) or build_generic_promptlogic_script(topic, cat_tag)

    if cid == "backpage":
        lines = _pad_to_target(raw_lines, _expand_backpage, topic, target=MIN_LONG_WORDS if used_curated else TARGET_LONG_WORDS)
        desc_blurb = (
            f"IN THIS TOWN / IN THIS WORLD STORIES COMPILATION — {topic}.\n\n"
            f"Sit back and enjoy surreal, bizarre, and dramatic 3D stories packed with unexpected plot twists!\n"
            f"Comment which story (#1-#7) shocked or surprised you most!"
        )
    else:
        lines = _pad_to_target(raw_lines, _expand_promptlogic, topic, target=MIN_LONG_WORDS if used_curated else TARGET_LONG_WORDS)
        desc_blurb = (
            f"UNREAL SIMULATION & SCI-FI STORIES COMPILATION — {topic}.\n\n"
            f"Watch surreal futuristic world rules, crazy money hacks, and mind-bending AI plot twists come to life!\n"
            f"Like & subscribe for more weird-world story compilations!"
        )

    # If part of a 5-episode web series, preserve the cold-open hook first,
    # anchor the series smoothly after line 3, and close on a causal relay baton.
    if series_info:
        ep_num = int(series_info.get("episode", 1))
        tot_ep = int(series_info.get("total_episodes", 5))
        stitle = series_info.get("series_title", "Web Series")
        cliff = series_info.get("cliffhanger", "")

        series_intro = (
            f"Welcome to {stitle}, Part {ep_num} of {tot_ep}."
            if ep_num == 1
            else f"Welcome back to {stitle}, Part {ep_num} of {tot_ep}."
        )
        already_anchored = any(stitle.lower() in l["text"].lower() for l in lines[:6])
        if lines and not already_anchored:
            insert_idx = min(3, len(lines))
            lines.insert(insert_idx, {
                "text": series_intro,
                "caps": f"{stitle.upper()[:24]} | PART *{ep_num} *OF *{tot_ep}",
            })

        tail_text = " ".join(l["text"].lower() for l in lines[-3:])
        if ep_num < tot_ep:
            if f"episode {ep_num + 1}" not in tail_text and "episode two" not in tail_text and "episode three" not in tail_text:
                teaser_text = cliff if cliff else "the next hidden breaking point picks up straight from here."
                lines.append({
                    "text": f"Coming up in Episode {ep_num + 1}: {teaser_text}",
                    "caps": f"EPISODE {ep_num + 1} *NEXT | {stitle.upper()[:22]}",
                    "break": True,
                })
            lines.append({
                "text": f"Subscribe to {channel_config['name']} and save the {stitle} playlist so Episode {ep_num + 1} plays automatically next.",
                "caps": f"WATCH *EPISODE {ep_num + 1} | SAVE *PLAYLIST",
                "break": True,
            })
        else:
            if "concludes" not in tail_text and "playlist" not in tail_text:
                lines.append({
                    "text": f"This completes all five chapters of {stitle}.",
                    "caps": f"SERIES *COMPLETE | {stitle.upper()[:24]}",
                    "break": True,
                })
            lines.append({
                "text": f"You can binge all five episodes in chronological order right now on the official {stitle} playlist.",
                "caps": "WATCH *FULL *SERIES | ON *PLAYLIST",
                "break": True,
            })

        desc_blurb = (
            f"{topic}\n"
            f"Part {ep_num} of {tot_ep} in '{stitle}'.\n\n"
            f"{desc_blurb}\n\n"
            f"Watch all five chapters in order on our official series playlist."
        )

    total_words = _wc(lines)
    est_duration_secs = estimate_script_duration(lines)
    est_duration_mins = est_duration_secs / 60.0

    print(f"[{channel_config['name']}] Long-Form Script Verified:")
    print(f"  Total Words: {total_words} words (13 to 15+ minutes runtime target)")
    print(f"  Total Cuts:  {len(lines)} synchronized lines")
    print(f"  Est Runtime: {est_duration_mins:.1f} minutes ({est_duration_secs:.1f} seconds)")

    if est_duration_secs < MIN_LONG_DURATION_SECONDS:
        raise ValueError(
            f"Script duration estimation failure: {est_duration_secs:.1f}s is below the required 780.0s (13 minutes) minimum!"
        )

    return {
        "lines": lines,
        "desc_blurb": desc_blurb,
        "total_words": total_words,
        "est_duration_secs": est_duration_secs,
        "est_duration_mins": est_duration_mins,
    }
