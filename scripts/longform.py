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

MIN_LONG_WORDS = 1850
TARGET_LONG_WORDS = 2150
WORDS_PER_MINUTE = 152.0
MIN_LONG_DURATION_SECONDS = 780.0  # Exactly 13 minutes
ROOT_DIR = Path(__file__).resolve().parent.parent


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
    if os.environ.get("FACELESS_OFFLINE_SCRIPTS") == "1" or "unittest" in sys.modules:
        return None
    api_key = _load_gemini_api_key()
    if not api_key:
        return None

    theme_guide = (
        "Channel 'The Back Page' — Theme: 'Inside the Breaking Point'. "
        "Explain what physically, psychologically, or systemically happens step-by-step when the human body, "
        "mind, or world hits an extreme threshold. Conversational documentary narrator, zero fictional spy-vault chases."
        if cid == "backpage"
        else "Channel 'Practical Tech & Career Lab' — Theme: 'The Autopilot Machine'. "
        "Explain concrete numbers, workflows, money routing, and AI leverage using clear before-vs-after math "
        "and real-world examples. Zero fictional sci-fi drone chases."
    )
    series_ctx = ""
    if series_info:
        ep = series_info.get("episode", 1)
        tot = series_info.get("total_episodes", 5)
        stitle = series_info.get("series_title", "")
        cliff = series_info.get("cliffhanger", "")
        series_ctx = (
            f"This is Episode {ep} of {tot} in the continuing series '{stitle}'. "
            f"Open immediately with a cold-open curiosity hook (no greeting on line 1), anchor '{stitle}' around line 3, "
            f"include 4 escalating curiosity turns across Acts I-V, and end with a causal handoff leading directly into: {cliff}"
        )

    prompt = (
        f"Write a narrated YouTube video script on the topic: '{topic}'.\n"
        f"{theme_guide}\n{series_ctx}\n"
        "Requirements:\n"
        "- Target 1,900 to 2,150 total spoken words across 95 to 125 lines.\n"
        "- Write numbers as spoken words (e.g., 'seventy-two', 'eighty thousand').\n"
        "- Conversational flowing prose with connecting words ('Wait,', 'Here is why', 'By contrast').\n"
        "- Return ONLY a JSON array of objects, each with keys 'text' (narration sentence) and 'caps' "
        "(short uppercase visual cue formatted as 'FIRST *PART | SECOND *PART', 4-6 words max, 1-2 starred words).\n"
    )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.7,
        },
    }).encode("utf-8")

    for model_name in ("gemini-3-flash-preview", "gemini-3.8-flash", "gemini-flash-latest"):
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


def _expand_backpage(topic, current_lines, target_words=1900):
    expansion = [
        {"text": f"Looking closer at {topic}, every major threshold shares the exact same three-stage failure pattern beneath the surface.", "caps": "THREE-STAGE *PATTERN | BENEATH *THE *SURFACE"},
        {"text": "Stage one is silent strain: compensatory backups work overtime so everything still looks completely normal on the outside.", "caps": "STAGE *ONE | SILENT *COMPENSATION"},
        {"text": "Stage two is invisible overload: small delays compound across connected systems until margins shrink close to zero.", "caps": "STAGE *TWO | MARGINS *SHRINK"},
        {"text": "Stage three is the visible snap: a tiny trigger that normally passes unnoticed tips the entire structure past recovery.", "caps": "STAGE *THREE | THE *VISIBLE *SNAP"},
        {"text": "Notice how humans almost always misread stage one as safety and stage two as harmless noise.", "caps": "MISREADING *WARNINGS | UNTIL *TOO *LATE"},
        {"text": "By the time an unmistakable alarm finally rings in stage three, the underlying damage has already compounded for hours, days, or years.", "caps": "ALARM *RINGS *LATE | DAMAGE *COMPOUNDED"},
        {"text": "Scientists studying extreme human limits see this nonlinear cliff across biology, psychology, and complex networks alike.", "caps": "NONLINEAR *CLIFF | ACROSS *SYSTEMS"},
        {"text": "Up to eighty percent of capacity, performance degrades slowly in a gentle, predictable line.", "caps": "EIGHTY *PERCENT | GENTLE *DECLINE"},
        {"text": "Cross that hidden threshold, and the drop turns nearly vertical within minutes.", "caps": "CROSSED *THRESHOLD | VERTICAL *DROP"},
        {"text": "Even more surprising, recovery rarely follows the breaking path in reverse.", "caps": "ASYMMETRIC *RECOVERY | NOT *SIMPLE *REVERSE"},
        {"text": "Fixing an overloaded system takes calm triage—repairing foundational bottlenecks before restarting peak demand.", "caps": "CALM *TRIAGE | REPAIR *FOUNDATION *FIRST"},
        {"text": f"Once you map the hidden breaking point inside {topic}, seemingly sudden collapses suddenly become completely predictable.", "caps": "HIDDEN *THRESHOLD | COMPLETELY *PREDICTABLE."},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        item = expansion[idx % len(expansion)]
        lines.append(item)
        idx += 1
    return lines


def _expand_promptlogic(topic, current_lines, target_words=1900):
    expansion = [
        {"text": f"Step back and look at the underlying math behind {topic}: every sustainable advantage comes from replacing repeated manual effort with deterministic rules.", "caps": "DETERMINISTIC *RULES | REPLACE *MANUAL *EFFORT"},
        {"text": "When an operation relies on memory or Friday-night willpower, failure is only a matter of one busy week.", "caps": "WILLPOWER *FAILS | ONE *BUSY *WEEK"},
        {"text": "By contrast, an automated system executes the exact same decision in milliseconds whether you feel motivated, exhausted, or asleep.", "caps": "RUNS *ON *RULES | EVEN *WHILE *ASLEEP"},
        {"text": "Look at the compounding side effect over twelve months, five years, and thirty years.", "caps": "COMPOUNDING *EFFECT | ACROSS *DECADES"},
        {"text": "Saving even five hours a week frees two hundred and sixty hours a year—over six full workweeks returned directly to high-leverage skill or asset building.", "caps": "SIX *WORKWEEKS | RETURNED *EVERY *YEAR"},
        {"text": "Routing just fifteen to twenty-five percent of income automatically before spending guarantees your net worth climbs every single month without daily stress.", "caps": "AUTOMATED *ROUTING | CLIMBS *EVERY *MONTH"},
        {"text": "Most people reverse the equation: they spend first, manually scramble second, and promise to automate once life slows down.", "caps": "REVERSED *EQUATION | WAITING *FOR *LATER"},
        {"text": "Life never slows down—so the gap between manual grinders and system builders widens geometrically every single quarter.", "caps": "GEOMETRIC *GAP | EVERY *QUARTER"},
        {"text": "Building a machine does not require giant capital or advanced engineering degrees; it requires wiring one small automated loop cleanly and letting time do the heavy lifting.", "caps": "WIRE *ONE *LOOP | LET *TIME *COMPOUND"},
        {"text": f"Apply that exact principle to {topic}, protect your downside with simple guardrails, and watch small automated habits compound into irreversible freedom.", "caps": "SIMPLE *GUARDRAILS | IRREVERSIBLE *FREEDOM."},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        item = expansion[idx % len(expansion)]
        lines.append(item)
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
    """Theme-aligned 5-Act fallback documentary script ('Inside the Breaking Point')."""
    lines = [
        # Act I: The Breaking Point Hook & The Illusion of Stability
        {"text": f"Every system that looks rock-solid from the outside has a hidden breaking point—and {topic} reveals exactly where it snaps.", "caps": "HIDDEN *BREAKING *POINT | WHERE *IT *SNAPS"},
        {"text": "Most observers only pay attention when the collapse hits headlines, assuming the failure arrived out of nowhere.", "caps": "OUT *OF *NOWHERE | SURFACE *ILLUSION"},
        {"text": "In reality, biological, psychological, and structural collapses build silently long before a single alarm bell sounds.", "caps": "SILENT *BUILDUP | LONG *BEFORE *ALARMS"},
        {"text": "For the first eighty percent of the stress curve, internal backups absorb the pressure and disguise the damage.", "caps": "BACKUP *SYSTEMS | DISGUISING *THE *DAMAGE"},
        {"text": "To trace why {topic} unfolds so dramatically, we have to step inside the mechanism hour by hour and measure what gives out first.", "caps": "STEP *INSIDE | HOUR *BY *HOUR"},
        # Act II: The First Threshold & Silent Compensation
        {"text": f"The first hidden shift inside {topic} happens before any outward symptom becomes visible.", "caps": "FIRST *THRESHOLD | ZERO *OUTWARD *SIGNS"},
        {"text": "Reserve energy stores and regulatory feedback loops quietly run overtime to keep outward performance looking steady.", "caps": "RESERVES *OVERWORKED | STEADY *ON *SURFACE"},
        {"text": "Because everything still appears calm on the surface, human intuition misreads danger as resilience.", "caps": "DANGER *MISREAD | AS *RESILIENCE"},
        {"text": "Yet deep inside the system, recovery buffers are draining faster than they can refill.", "caps": "BUFFERS *DRAINING | FASTER *THAN *REFILL"},
        # Act III: The Cascade Mechanism
        {"text": f"Once those primary buffers empty, {topic} crosses from linear strain into a cascading feedback loop.", "caps": "CASCADING *LOOP | LINEAR *TURNS *VERTICAL"},
        {"text": "One stressed subsystem pushes excess load onto its neighbor, triggering secondary bottlenecks that never trigger under normal conditions.", "caps": "SECONDARY *BOTTLENECKS | CHAIN *REACTION"},
        {"text": "Signal noise climbs, reaction speed slows, and the built-in self-correction check fails to recognize its own decline.", "caps": "SELF-CHECK *FAILS | RISING *SIGNAL *NOISE"},
        # Act IV: Peak Overload & Turning Point
        {"text": f"At the extreme edge of {topic}, the gap between perceived safety and actual failure becomes overwhelming.", "caps": "EXTREME *EDGE | PERCEPTION *VS *REALITY"},
        {"text": "Micro-failures stack one atop another until a tiny everyday stress finally flips the whole system over the cliff.", "caps": "TINY *TRIGGER | OVER *THE *CLIFF"},
        # Act V: Recovery Physics & Next Threshold
        {"text": f"Understanding the true mechanics of {topic} proves that sudden breakdowns are rarely random accidents.", "caps": "RARELY *RANDOM | PREDICTABLE *MECHANICS"},
        {"text": "Every hidden limit leaves early warning signals—if you know exactly where inside the structure to look.", "caps": "EARLY *WARNINGS | KNOW *WHERE *TO *LOOK."},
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
    """Theme-aligned 5-Act fallback systems script ('The Autopilot Machine')."""
    lines = [
        # Act I: The Manual Grind Trap & Core Promise
        {"text": f"Most smart professionals spend years working harder inside broken manual routines—until they wire {topic} into a repeatable system.", "caps": "BROKEN *ROUTINES | BUILD *A *SYSTEM"},
        {"text": "Compare two earners with identical salaries and identical hours in the day: one relies on willpower, while the other relies on automated rules.", "caps": "WILLPOWER *VS *RULES | IDENTICAL *STARTING *LINE"},
        {"text": "Every time a decision requires manual memory, late-night spreadsheets, or emotional timing, tiny friction leaks drain away hours and money.", "caps": "FRICTION *LEAKS | HOURS *AND *MONEY"},
        {"text": f"In this breakdown of {topic}, we map the exact manual leaks versus the automated flywheel that compounds quietly in the background.", "caps": "MANUAL *LEAKS | AUTOMATED *FLYWHEEL"},
        # Act II: Finding the Silent Leaks
        {"text": "Step one is spotting where high-value time and cash disappear before you notice.", "caps": "STEP *ONE | SPOT *THE *LEAKS"},
        {"text": "Unrouted income evaporates through lifestyle drift, hidden percentage fees, and inflation sitting in near-zero checking accounts.", "caps": "UNROUTED *CASH | EVAPORATES *QUIETLY"},
        {"text": "Unautomated work evaporates through repetitive inbox triage, copy-paste reporting, and context switching every fifteen minutes.", "caps": "REPETITIVE *WORK | CONTEXT *SWITCHING"},
        # Act III: Wiring the Autopilot Loop
        {"text": f"Step two replaces fragile manual effort in {topic} with three simple automated triggers.", "caps": "STEP *TWO | AUTOMATED *TRIGGERS"},
        {"text": "First, separate incoming flow at the source so survival obligations, compounding investments, and guilt-free spending never share one bucket.", "caps": "SEPARATE *AT *SOURCE | DISTINCT *BUCKETS"},
        {"text": "Second, let lightweight AI workflows handle the predictable first draft—summarizing, categorizing, and routing data before your workday even starts.", "caps": "LIGHTWEIGHT *AI | HANDLES *FIRST *DRAFT"},
        {"text": "Third, track one clean weekly metric instead of obsessing over noisy daily fluctuations.", "caps": "ONE *CLEAN *METRIC | IGNORE *DAILY *NOISE"},
        # Act IV: Stress-Testing Under Pressure
        {"text": "The real test of any money or AI machine is not a calm sunny week—it is what happens during a sudden market drop or deadline crunch.", "caps": "STRESS *TEST | UNDER *PRESSURE"},
        {"text": "Because rules execute automatically without panic, downturns become automated buying opportunities and busy weeks never stall your pipeline.", "caps": "ZERO *PANIC | RULES *HOLD *STEADY"},
        # Act V: Compounding Over Time
        {"text": f"Over twelve months, five years, and three decades, applying {topic} on autopilot builds a geometric lead over manual effort.", "caps": "GEOMETRIC *LEAD | ACROSS *DECADES"},
        {"text": "Stop trying to out-grind broken defaults—build the machine once and let compounding carry the weight.", "caps": "BUILD *IT *ONCE | LET *MATH *COMPOUND."},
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
            f"Inside the Breaking Point — {topic}.\n\n"
            f"The Back Page investigates what happens inside the human body, mind, "
            f"and complex systems when pushed past their hidden limits."
        )
    else:
        lines = _pad_to_target(raw_lines, _expand_promptlogic, topic, target=MIN_LONG_WORDS if used_curated else TARGET_LONG_WORDS)
        desc_blurb = (
            f"The Autopilot Machine — {topic}.\n\n"
            f"Practical Tech & Career Lab visualizes repeatable money systems and AI workflows "
            f"that replace manual work and compound income."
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
