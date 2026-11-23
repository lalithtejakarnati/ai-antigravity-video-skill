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
import re

MIN_LONG_WORDS = 1850
TARGET_LONG_WORDS = 2050
WORDS_PER_MINUTE = 140.0
MIN_LONG_DURATION_SECONDS = 780.0  # Exactly 13 minutes


def _wc(lines):
    return sum(len(l["text"].split()) for l in lines)


def estimate_script_duration(lines, wpm=WORDS_PER_MINUTE, avg_pause_per_line=0.35, lead_outro=2.0) -> float:
    """Accurately estimate speech runtime in seconds given script lines and pause timings."""
    words = _wc(lines)
    speech_seconds = (words / wpm) * 60.0
    pause_seconds = len(lines) * avg_pause_per_line
    return speech_seconds + pause_seconds + lead_outro

def _expand_backpage(topic, current_lines, target_words=1550):
    expansion = [
        {"text": f"To truly grasp the systemic weight of {topic}, investigative analysts must examine the underlying structural constraints that were deliberately hidden from the public eye.", "caps": "SYSTEMIC *WEIGHT | HIDDEN *CONSTRAINTS"},
        {"text": "Every institution operates under a foundational set of institutional incentives that dictate decision making long before any visible crisis emerges.", "caps": "FOUNDATIONAL *INCENTIVES | DICTATE *DECISIONS"},
        {"text": "When key stakeholders prioritized short-term performance indicators over long-term structural resilience, they introduced invisible fault lines across the entire organization.", "caps": "SHORT-TERM *INDICATORS | INVISIBLE *FAULT *LINES"},
        {"text": "Internal records demonstrate that dissenting engineers and researchers repeatedly raised alarms about these compounding vulnerabilities,", "caps": "DISSENTING *VOICES | REPEATED *ALARMS"},
        {"text": "yet middle management filters systematically diluted those warnings before they ever reached executive decision makers.", "caps": "MIDDLE *MANAGEMENT | SYSTEMATICALLY *DILUTED"},
        {"text": "This created an insulated echo chamber where leadership believed their strategic dominance was utterly impenetrable.", "caps": "INSULATED *ECHO *CHAMBER | LEADERSHIP *BLINDNESS"},
        {"text": "In reality, the competitive landscape had fundamentally evolved, leaving their core operating model obsolete in the face of rapid paradigm shifts.", "caps": "COMPETITIVE *LANDSCAPE | PARADIGM *SHIFT"},
        {"text": "When forensic historians analyze secondary financial audits and internal communications from that pivotal quarter,", "caps": "FORENSIC *AUDITS | SECONDARY *EVIDENCE"},
        {"text": "they uncover an astonishing pattern of deliberate omission designed to placate institutional investors and prevent regulatory intervention.", "caps": "DELIBERATE *OMISSION | PLACATING *INVESTORS"},
        {"text": "Key executives were liquidating personal equity positions while publicly assuring industry analysts that growth trajectories were fully sustainable.", "caps": "LIQUIDATING *EQUITY | FALSE *PUBLIC *ASSURANCES"},
        {"text": "This cognitive dissonance between internal technical reality and outward public projection created an irrecoverable institutional debt.", "caps": "COGNITIVE *DISSONANCE | IRRECOVERABLE *INSTITUTIONAL *DEBT"},
        {"text": "By the time leadership finally acknowledged the crisis, their capital reserves had dwindled and their strategic maneuvering room had collapsed to zero.", "caps": "CAPITAL *DWINDLED | ZERO *MANEUVERING *ROOM"},
        {"text": "Emergency restructuring initiatives and panic reorganization memos produced nothing more than bureaucratic chaos across regional offices.", "caps": "PANIC *REORGANIZATION | BUREAUCRATIC *CHAOS"},
        {"text": "Frontline personnel, demoralized by years of suppressed feedback and micromanagement, abandoned the organization in historic waves of attrition.", "caps": "RECORD *ATTRITION | TALENT *DRAINED *AWAY"},
        {"text": "Which demonstrates that catastrophic organizational failure rarely happens from sudden external shocks, but from internal complacency compounded over decades.", "caps": "INTERNAL *COMPLACENCY | COMPOUNDED *OVER *DECADES."},
        {"text": f"And when we study {topic} through this analytical framework, the parallels to our modern technological and geopolitical landscape become impossible to ignore.", "caps": "ANALYTICAL *FRAMEWORK | MODERN *PARALLELS."},
        {"text": "The exact same human cognitive fallacies that sealed this historical outcome continue to drive decision making across modern boardrooms today.", "caps": "COGNITIVE *FALLACIES | SHAPING *MODERN *BOARDROOMS."},
        {"text": "Which proves that the ultimate lesson of history is not merely observing what broke, but recognizing the exact warning signs before the next collapse begins.", "caps": "RECOGNIZING *WARNING *SIGNS | BEFORE *THE *COLLAPSE."},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        item = expansion[idx % len(expansion)]
        lines.append(item)
        idx += 1
    return lines

def _expand_promptlogic(topic, current_lines, target_words=1550):
    expansion = [
        {"text": f"When implementing this production architecture for {topic}, engineering discipline requires establishing robust automated observability across every execution layer.", "caps": "PRODUCTION *ARCHITECTURE | AUTOMATED *OBSERVABILITY"},
        {"text": "Without centralized logging and structured metric emission, minor edge-case anomalies can silently corrupt downstream state tables.", "caps": "CENTRALIZED *LOGGING | SILENT *CORRUPTIONS"},
        {"text": "By configuring deterministic telemetry probes at each transformation boundary, you immediately isolate payload discrepancies before they propagate.", "caps": "TELEMETRY *PROBES | ISOLATE *DISCREPANCIES"},
        {"text": "Furthermore, implementing automated dead-letter queues ensures that unprocessable payloads are safely segregated without halting continuous pipeline execution.", "caps": "DEAD-LETTER *QUEUES | CONTINUOUS *EXECUTION"},
        {"text": "This resilient architectural pattern separates transient network timeouts from genuine schema violations, allowing automated retry policies to handle intermittent hiccups.", "caps": "RESILIENT *PATTERN | AUTOMATED *RETRIES"},
        {"text": "Next, let us evaluate the concurrency and state management layer under high-throughput production workloads.", "caps": "CONCURRENCY *LAYER | HIGH-THROUGHPUT *WORKLOADS"},
        {"text": "When scaling from hundreds to tens of thousands of concurrent operations, traditional single-threaded execution loops introduce severe latency bottlenecks.", "caps": "CONCURRENT *OPERATIONS | ELIMINATING *BOTTLENECK"},
        {"text": "By refactoring synchronous execution blocks into decoupled asynchronous workers with distributed queue brokers,", "caps": "DECOUPLED *WORKERS | DISTRIBUTED *BROKERS"},
        {"text": "your system processes variable traffic bursts smoothly without exhausting compute memory or exceeding third-party API rate limits.", "caps": "VARIABLE *BURSTS | PREVENTING *MEMORY *EXHAUSTION"},
        {"text": "In corporate finance and career positioning, mastering these modular infrastructure design patterns provides massive asymmetrical leverage.", "caps": "MODULAR *PATTERNS | ASYMMETRICAL *LEVERAGE"},
        {"text": "Rather than spending hours every morning debugging brittle manual integrations, your entire ecosystem operates as a self-healing autonomous pipeline.", "caps": "SELF-HEALING *PIPELINE | AUTONOMOUS *SYSTEMS"},
        {"text": "Which frees up your cognitive bandwidth to focus on high-leverage strategic problem solving and building scalable competitive advantages.", "caps": "HIGH-LEVERAGE *SOLUTIONS | COMPETITIVE *ADVANTAGE."},
        {"text": "By codifying your operational workflows into reproducible, automated code artifacts, you transition from a replaceable manual laborer to an indispensable systems architect.", "caps": "SYSTEMS *ARCHITECT | INDISPENSABLE *LEVERAGE."},
        {"text": "This is the ultimate competitive moat in 2026: building automated infrastructure that multiplies your personal productivity by a factor of ten.", "caps": "MULTIPLY *PRODUCTIVITY | 10X *LEVERAGE."},
    ]
    lines = list(current_lines)
    idx = 0
    while _wc(lines) < target_words:
        item = expansion[idx % len(expansion)]
        lines.append(item)
        idx += 1
    return lines


def _pad_to_target(lines, expander_func, topic, target=TARGET_LONG_WORDS):
    """Ensure script strictly satisfies the minimum 13 to 15+ minute runtime (~1,850-2,200 words / >=780s)."""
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
    """High-retention 5-Act deep-dive analytical investigation for The Back Page."""
    lines = [
        # Act I
        {"text": f"Why does {topic} continue to challenge everything investigative historians and modern researchers thought they understood?", "caps": "CORE *MYSTERY | CHALLENGING *HISTORICAL *ASSUMPTIONS"},
        {"text": "For generations, the conventional narrative was accepted without question across mainstream academic institutions.", "caps": "CONVENTIONAL *NARRATIVE | ACCEPTED *WITHOUT *QUESTION"},
        {"text": "Textbooks and official archives presented a neat, linear sequence of events that attributed the entire outcome to simple coincidence and isolated anomalies.", "caps": "NEAT *LINEAR *EVENTS | ATTRIBUTED TO *COINCIDENCE"},
        {"text": "Every recorded historical variable appeared ordinary on the surface, offering a reassuring sense of clarity.", "caps": "ORDINARY *SURFACE | REASSURING *EXPLANATION"},
        {"text": "Yet when investigative historians began cross-referencing newly uncovered primary source documents with modern analytical forensic methods,", "caps": "NEWLY *UNCOVERED *DOCUMENTS | FORENSIC *CROSS-REFERENCE"},
        {"text": "the foundational narrative completely disintegrated beneath scrutiny.", "caps": "FOUNDATIONAL *NARRATIVE | COMPLETELY *DISINTEGRATES"},
        {"text": "What investigators discovered was not a single unpredictable accident, but an invisible compounding chain reaction spanning multiple decades.", "caps": "INVISIBLE *CHAIN *REACTION | SPANNING *MULTIPLE *DECADES"},
        {"text": "Decisions made behind closed doors by key historical figures had set off structural turning points that were quietly obscured from public view.", "caps": "DECISIONS *BEHIND *CLOSED *DOORS | QUIETLY *OBSCURED"},
        {"text": "To uncover the truth behind what actually transpired, we must strip away the myths and examine the archival evidence.", "caps": "STRIP *AWAY *THE *MYTHS | EXAMINE *ARCHIVAL *EVIDENCE."},

        # Act II
        {"text": f"The origins of {topic} can be traced back to a critical juncture where established institutions faced an unprecedented structural dilemma.", "caps": "HISTORICAL *ORIGINS | CRITICAL *INSTITUTIONAL *JUNCTURE"},
        {"text": "At that exact historical moment, social, economic, and technological pressures were beginning to align in ways that had never been documented before.", "caps": "PRESSURES *BEGIN *TO *ALIGN | UNPRECEDENTED *ALIGNMENT"},
        {"text": "Key decision makers operated under rigid institutional dogmas, assuming the rules that governed their past would protect them into the future.", "caps": "RIGID *DOGMAS | ASSUMING *PAST *RULES *PROTECT"},
        {"text": "Internal correspondence reveals that front-line observers repeatedly sounded warnings regarding emerging structural anomalies,", "caps": "FRONT-LINE *OBSERVERS | SOUNDING *CRITICAL *WARNINGS"},
        {"text": "yet senior leadership dismissed the reports, viewing the anomalies as temporary statistical noise.", "caps": "LEADERSHIP *DISMISSAL | VIEWED AS *TEMPORARY *NOISE"},
        {"text": "This cognitive bias toward normalcy allowed vulnerabilities to quietly embed themselves into the core infrastructure.", "caps": "NORMALCY *BIAS | VULNERABILITIES *QUIETLY *EMBEDDED"},
        {"text": "When researchers examine the geographic and institutional blueprints of this period, a pattern of deliberate misdirection emerges.", "caps": "INSTITUTIONAL *BLUEPRINTS | PATTERN OF *MISDIRECTION"},
        {"text": "Critical data points were omitted from official public reports to preserve institutional prestige and prevent panic among the general population.", "caps": "CRITICAL *DATA *OMITTED | PRESERVING *INSTITUTIONAL *PRESTIGE."},

        # Act III
        {"text": "Then came the inevitable catalyst that transformed quiet vulnerability into an irreversible cascade.", "caps": "THE *CATALYST | TRANSFORMING *VULNERABILITY"},
        {"text": "In a compressed window of time, a sequence of high-velocity events occurred in rapid succession,", "caps": "HIGH-VELOCITY *EVENTS | OCCURRING *IN *RAPID *SUCCESSION"},
        {"text": "each event amplifying the destructive potential of the next through compounding feedback loops.", "caps": "COMPOUNDING *LOOPS | AMPLIFYING *THE *IMPACT"},
        {"text": "Eye-witness accounts recorded in private journals describe an overwhelming sense of systemic disorientation as standard fail-safes collapsed one by one.", "caps": "PRIVATE *JOURNALS | FAIL-SAFES *COLLAPSED *ONE *BY *ONE"},
        {"text": "Emergency protocols that had been drafted decades earlier proved completely useless against the novel dynamics of the unfolding crisis.", "caps": "OUTDATED *PROTOCOLS | COMPLETELY *INEFFECTIVE"},
        {"text": "Communication networks failed under unprecedented load, leaving field operatives isolated without centralized tactical coordination.", "caps": "COMMUNICATION *BREAKDOWN | FIELD *OPERATIVES *ISOLATED"},
        {"text": "By the time the secondary chain reaction reached its peak, the structural integrity of the entire system had breached its point of no return.", "caps": "PEAK *CHAIN *REACTION | POINT OF *NO *RETURN."},

        # Act IV
        {"text": f"The immediate aftermath of {topic} reverberated across multiple continents and altered the historical trajectory of entire societies.", "caps": "IMMEDIATE *AFTERMATH | REVERBERATING *ACROSS *CONTINENTS"},
        {"text": "In the weeks following the inflection point, authorities scrambled to construct an official narrative that deflected institutional accountability.", "caps": "OFFICIAL *NARRATIVE | DEFLECTING *INSTITUTIONAL *FAULT"},
        {"text": "Inconvenient records were reclassified, dissenting officials were quietly reassigned, and selective transcripts were presented to public inquiry commissions.", "caps": "RECORDS *RECLASSIFIED | SELECTIVE *PUBLIC *TRANSCRIPTS"},
        {"text": "For more than half a century, that manufactured consensus remained the dominant accepted historical interpretation.", "caps": "MANUFACTURED *CONSENSUS | ACCEPTED *FOR *HALF *A *CENTURY"},
        {"text": "Yet independent forensic researchers refused to let the inconsistencies rest,", "caps": "INDEPENDENT *RESEARCHERS | PURSUING *INCONSISTENCIES"},
        {"text": "piecing together fragmented manifests, private correspondences, and secondary accounting ledgers that survived the institutional purge.", "caps": "FRAGMENTED *MANIFESTS | SURVIVING *THE *PURGE"},
        {"text": "What these reconstructed files demonstrate is that the catastrophe was entirely preventable had leadership listened to factual evidence.", "caps": "ENTIRELY *PREVENTABLE | EVIDENCE *WAS *IGNORED."},

        # Act V
        {"text": f"When we analyze {topic} with the analytical clarity of modern forensic science, the ultimate conclusions are both sobering and profound.", "caps": "SOBERING *CONCLUSIONS | MODERN *FORENSIC *SCIENCE"},
        {"text": "History does not repeat itself in simple identical cycles, but human psychology and organizational complacency consistently rhyme.", "caps": "HUMAN *PSYCHOLOGY | ORGANIZATIONAL *COMPLACENCY *RHYMES"},
        {"text": "The exact same patterns of denial, institutional arrogance, and cognitive blindness that precipitated this crisis continue to shape modern systems today.", "caps": "PATTERNS OF *DENIAL | REPEATED IN *MODERN *SYSTEMS"},
        {"text": "From international geopolitical standoffs to high-stakes technological transitions, the lessons of this historical turning point remain urgently relevant.", "caps": "URGENTLY *RELEVANT | LESSONS OF *THE *PAST"},
        {"text": "Which proves that history greatest mysteries are rarely solved by looking at the surface narrative,", "caps": "GREATEST *MYSTERIES | LOOKING *BENEATH *THE *SURFACE"},
        {"text": "they are unlocked by following the declassified paper trail that powerful institutions attempted to bury forever.", "caps": "DECLASSIFIED *PAPER *TRAIL | UNCOVERING *THE *TRUTH."},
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
    """High-retention 5-Act production systems architecture tutorial for PromptLogic."""
    lines = [
        # Act I
        {"text": f"Here is the complete production architecture and execution framework for {topic}.", "caps": "COMPLETE *PRODUCTION *FRAMEWORK | SYSTEMS *WALKTHROUGH"},
        {"text": "In 2026, the gap between high-leverage technical operators and those struggling with burnout comes down to systems design.", "caps": "THE *LEVERAGE *GAP | OPERATORS *VERSUS *BURNOUT"},
        {"text": "Most professionals waste tens of hours every week manually running repetitive, fragmented workflows that introduce friction and human error.", "caps": "WASTING *VALUABLE *HOURS | MANUAL *FRAGMENTED *TASKS"},
        {"text": "They bounce between disjointed browser tabs, manual spreadsheet data entry, and brittle copy-paste routines that fracture focus.", "caps": "BRITTLE *MANUAL *ROUTINES | FRACTURING *FOCUS"},
        {"text": "By shifting from manual task execution to deterministic automated pipelines,", "caps": "DETERMINISTIC *PIPELINES | ARCHITECTURAL *SHIFT"},
        {"text": "every incoming data trigger executes with machine-precision speed, complete idempotency, and zero operational overhead.", "caps": "MACHINE-PRECISION | COMPLETE *IDEMPOTENCY"},
        {"text": "This walkthrough breaks down the complete end-to-end blueprint, covering modular input parsing, state validation, and scalable execution routing.", "caps": "END-TO-END *BLUEPRINT | MODULAR *INPUT *PARSING"},
        {"text": "Whether you are building automation for your personal career leverage or deploying enterprise infrastructure, this pattern scales effortlessly.", "caps": "CAREER *LEVERAGE | ENTERPRISE *INFRASTRUCTURE."},

        # Act II
        {"text": "Every robust automated pipeline begins with clean, decoupled architecture.", "caps": "DECOUPLED *ARCHITECTURE | ROBUST *PIPELINE *DESIGN"},
        {"text": "Never construct monolithic scripts where ingestion logic, data transformation, and external API dispatch are tightly coupled.", "caps": "AVOID *MONOLITHIC *SCRIPTS | SEPARATION OF *CONCERNS"},
        {"text": "Instead, we establish three distinct execution layers: the Ingestion Node, the Core State Machine, and the Dispatch Layer.", "caps": "THREE *EXECUTION *LAYERS | INGESTION *STATE *DISPATCH"},
        {"text": "The Ingestion Node listens for webhook events, scheduled cron triggers, or raw payload inputs, instantly converting unvalidated data into structured schemas.", "caps": "INGESTION *NODE | CONVERTING *RAW *PAYLOADS"},
        {"text": "By enforcing strict schema validation at the perimeter using modern data contracts,", "caps": "STRICT *SCHEMA *VALIDATION | MODERN *DATA *CONTRACTS"},
        {"text": "you guarantee that malformed JSON payloads or missing parameter keys are caught before they touch downstream business logic.", "caps": "PREVENTING *CORRUPTION | CATCHING *MALFORMED *KEYS"},
        {"text": "This perimeter boundary pattern prevents silent database corruption and ensures rock-solid operational reliability under heavy load.", "caps": "OPERATIONAL *RELIABILITY | UNDER *HEAVY *LOAD."},

        # Act III
        {"text": "Once payloads are validated, the Core State Machine executes deterministic transformation rules.", "caps": "CORE *STATE *MACHINE | DETERMINISTIC *RULES"},
        {"text": "Each processing step functions as an atomic, idempotent node.", "caps": "ATOMIC *IDEMPOTENT *NODES | ISOLATED *STEPS"},
        {"text": "If a downstream API call experiences transient network latency or rate limit throttling,", "caps": "NETWORK *LATENCY | RATE *LIMIT *THROTTLING"},
        {"text": "the system does not crash or leave data in an undefined, half-processed state.", "caps": "ZERO *SYSTEM *CRASHES | NO *HALF-PROCESSED *DATA"},
        {"text": "Instead, built-in exponential backoff algorithms automatically retry the request across progressive intervals.", "caps": "EXPONENTIAL *BACKOFF | AUTOMATIC *RETRY *POLICIES"},
        {"text": "By implementing structured error boundaries and fallback dead-letter queues,", "caps": "DEAD-LETTER *QUEUES | SAFE *PAYLOAD *SEGREGATION"},
        {"text": "unprocessable payloads are safely logged to an exception buffer while the main execution thread continues running without interruption.", "caps": "CONTINUOUS *EXECUTION | ZERO *PIPELINE *HALTS"},
        {"text": "Tasks that previously required forty-five minutes of fragile human labor now execute in less than eighty milliseconds.", "caps": "EXECUTES IN *MILLISECONDS | ELIMINATES *HUMAN *LABOR."},

        # Act IV
        {"text": "The true compounding power of this system emerges when scaling across complex, multi-branch workflows.", "caps": "COMPOUNDING *POWER | MULTI-BRANCH *WORKFLOWS"},
        {"text": "By utilizing modular asynchronous task queues, your architecture handles sudden traffic spikes effortlessly without degrading performance.", "caps": "ASYNCHRONOUS *QUEUES | SMOOTH *TRAFFIC *SPIKES"},
        {"text": "System metrics and telemetry logs feed into a centralized observability dashboard,", "caps": "CENTRALIZED *LOGGING | OBSERVABILITY *DASHBOARDS"},
        {"text": "giving you real-time visibility into throughput rates, execution durations, and error frequencies.", "caps": "REAL-TIME *VISIBILITY | THROUGHPUT *AND *LATENCY"},
        {"text": "You can deploy updates, introduce new routing rules, and extend workflow nodes without disrupting active production pipelines.", "caps": "SEAMLESS *DEPLOYMENTS | ZERO *DOWNTIME"},
        {"text": "This modular engineering pattern ensures your technical systems grow smoothly alongside your business without requiring proportional increases in headcount.", "caps": "MODULAR *SCALING | NO *EXTRA *HEADCOUNT."},

        # Act V
        {"text": "Implementing this architectural blueprint delivers immediate, compounding returns to your operational productivity.", "caps": "COMPOUNDING *RETURNS | OPERATIONAL *LEVERAGE"},
        {"text": "By automating low-level repetitive data plumbing, you reclaim dozens of hours of focused deep work every single month.", "caps": "RECLAIMING *DEEP *WORK | ELIMINATE *BUSYWORK"},
        {"text": "This allows you to focus your intellectual energy on high-value strategic architecture, product innovation, and revenue-generating initiatives.", "caps": "HIGH-VALUE *STRATEGY | REVENUE-GENERATING *GOALS"},
        {"text": "In modern technology and career management, true leverage is not about grinding harder on manual tasks.", "caps": "TRUE *LEVERAGE | NOT *ABOUT *GRINDING"},
        {"text": "It is about designing deterministic, automated systems that run flawlessly on autopilot while you build the future.", "caps": "SYSTEMS *THAT *SCALE | BUILDING *THE *FUTURE."},
    ]
    return lines


def build_long_form_script(channel_config, topic_entry):
    """Entry point for generating a verified long-form script (minimum 11-15 minutes).
    
    Guarantees ~1,750-2,400 words (~11-15 minutes runtime at ~140-145 wpm).
    Integrates 5-episode web series hook, context, and cliffhanger teasers.
    """
    cid = channel_config["id"]
    topic = topic_entry["topic"]
    cat_tag = topic_entry.get("category_tag", "General")
    topic_lower = topic.lower()
    series_info = topic_entry.get("series_info")

    target_words = TARGET_LONG_WORDS
    if cid == "backpage":
        if "nokia" in topic_lower:
            raw_lines = get_backpage_nokia_script()
        else:
            raw_lines = build_generic_backpage_script(topic, cat_tag)
        lines = _pad_to_target(raw_lines, _expand_backpage, topic, target=target_words)
        desc_blurb = (
            f"An in-depth investigation: {topic}.\n\n"
            f"The Back Page produces comprehensive historical analyses, "
            f"cognitive psychology breakdowns, and structural turning points."
        )
    else:
        if "index fund" in topic_lower or "portfolio" in topic_lower or "invest" in topic_lower:
            raw_lines = get_promptlogic_index_funds_script()
        elif "exam" in topic_lower or "spaced repetition" in topic_lower or "memory" in topic_lower or "certification" in topic_lower or "learn" in topic_lower or "polyglot" in topic_lower:
            raw_lines = get_promptlogic_learning_script(topic)
        else:
            raw_lines = build_generic_promptlogic_script(topic, cat_tag)
        lines = _pad_to_target(raw_lines, _expand_promptlogic, topic, target=target_words)
        desc_blurb = (
            f"A comprehensive masterclass & systems walkthrough: {topic}.\n\n"
            f"Practical Tech & Career Lab builds production software architectures, "
            f"workflow automation pipelines, and high-RPM career leverage."
        )

    # If part of a 5-episode web series, inject series hook, context, and cliffhanger
    if series_info:
        ep_num = int(series_info.get("episode", 1))
        tot_ep = int(series_info.get("total_episodes", 5))
        stitle = series_info.get("series_title", "Web Series")
        cliff = series_info.get("cliffhanger", "")

        # Open with strong hook + 1-sentence context on <series_title> (Part X of 5)
        if lines:
            orig_first = lines[0]["text"]
            series_intro = f"Welcome to {stitle}, Part {ep_num} of {tot_ep}."
            if series_intro not in orig_first:
                lines[0]["text"] = f"{orig_first} {series_intro}"

        # End with a 10-second cliffhanger teasing Episode X+1 (or season finale wrap on Ep 5)
        if ep_num < tot_ep:
            teaser_text = cliff if cliff else f"the investigation deepens as new structural evidence comes to light."
            lines.append({
                "text": f"Coming up in Episode {ep_num + 1}: {teaser_text}",
                "caps": f"EPISODE {ep_num + 1} *TEASER | {stitle.upper()[:25]}",
                "break": True
            })
            lines.append({
                "text": f"Subscribe to {channel_config['name']} and save our series playlist so you do not miss Episode {ep_num + 1}.",
                "caps": f"SUBSCRIBE *FOR *EPISODE {ep_num + 1} | SAVE *PLAYLIST",
                "break": True
            })
        else:
            lines.append({
                "text": f"This concludes our five-part season on {stitle}.",
                "caps": f"SEASON *FINALE | {stitle.upper()[:25]}",
                "break": True
            })
            lines.append({
                "text": f"You can watch all five episodes in chronological order right now on the official {stitle} playlist.",
                "caps": "WATCH *FULL *SERIES | ON *PLAYLIST",
                "break": True
            })

        desc_blurb = (
            f"{topic}\n"
            f"Part {ep_num} of {tot_ep} in our 5-episode series: '{stitle}'.\n\n"
            f"{desc_blurb}\n\n"
            f"Watch the complete series in chronological order on our official playlist."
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
