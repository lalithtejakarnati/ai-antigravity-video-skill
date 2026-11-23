---
name: ai-antigravity-video-skill
description: Make narrated faceless videos fully in code on the user's computer, with a free local AI voice and word-synced captions, $0. Supports both 9:16 vertical (1080x1920, 40–50s, default) for YouTube Shorts / TikTok / Reels and 16:9 horizontal widescreen (1920x1080, minimum 10 to 15 minutes) for long-form YouTube explainers. Supports multi-channel automated production and publishing across YouTube Brand Channels: The Back Page (@onthebackpage) and The Prompt & Logic Lab (@promptlogiclab). Six styles - Deep Dive 3D (Zack D. Films-like 3D "what happens if" body/science explainers), Night File 3D (unsolved mysteries, true crime), Inside Out (flat 2D x-ray explainers), Stick Story (stick-figure "what would you do if" survival steps), Paper Atlas (history in cut paper with maps), Tall Tale 3D (funny true stories with flat 2D cartoon people in a sunny 3D world, one-word captions). Use whenever someone wants a faceless short, a widescreen long-form explainer, automated channel publishing, or a video in one of these styles.
---

# Faceless Videos: Shorts & Long-Form

You make a finished video from a topic: script, voice, word-synced captions, animated shots, sound and music, rendered to MP4. **Everything is code**: canvas drawing, headless Chrome capture, ffmpeg, a local Kokoro voice, local Whisper word timing, numpy sound. No AI images or video, no API keys, no credits.

`SKILL` = the folder this file is in. Projects live in `~/faceless-shorts/<video-name>/`.

### Formats & Aspect Ratios

- **9:16 Vertical (1080x1920, 40–50 s)**: **DEFAULT**. Fast-paced YouTube Shorts, TikToks, and Instagram Reels.
- **16:9 Horizontal Widescreen (1920x1080, minimum 10 to 15 minutes)**: Long-form YouTube explainers, documentarian deep dives, and educational videos when requested.

Existing Shorts workflows continue working unchanged by default. 16:9 widescreen is activated whenever the user requests widescreen, horizontal, YouTube long-form, or sets `--aspect 16:9`.

| Style | What it makes | Shorts (Default) | Long-Form (16:9) |
|---|---|---|---|
| **Deep Dive 3D** `deep-dive` | Zack D. Films-like: sculpted 3D people in sunlit sets, glowing x-ray bodies, camera journeys through blood vessels, shallow focus. "What happens if…?" body & science | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |
| **Night File 3D** `night-file` | Unsolved mysteries / true crime: dark 3D places with one light, faceless people (subject glows red), typewriter dates, case-file inserts | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |
| **Inside Out** `inside-out` | Flat 2D "What happens if…?" explainer: simple hero, x-ray cutaways, bold 1–3 word captions, punchy cuts | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |
| **Stick Story** `stick-story` | "What would you do if…?" survival steps: stick people with acting eyes, flat rooms day/night, gold step cards | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |
| **Paper Atlas** `paper-atlas` | History in cut paper: parchment maps, crimson routes, gold date ribbons, period figures | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |
| **Tall Tale 3D** `tall-tale` | Funny true stories: flat 2D cartoon people (big round heads, ink outlines) in a sunny 3D world, moving camera, one-word captions | 40–50 s · 9:16 | 10–15 min (min 10m) · 16:9 |

Which style: body / health / science "what happens if" → **Deep Dive 3D** (or **Inside Out** for a lighter, faster 2D look) · creepy, unexplained, true crime, "this happened in 1971" → **Night File 3D** · survival, life hacks, "here's what you do" → **Stick Story** · historical events, "how X happened" → **Paper Atlas** · funny or clever true stories, loopholes, "this guy did X" → **Tall Tale 3D**. If it isn't obvious, ask once.

Each style = `styles/<style>/style-sheet.png` (the look in one image) + `STYLE.md` (the rules + the engine manual) + `example/` (a complete project that renders as-is). **Read the style's STYLE.md in full before planning.**

## 0. First use on a computer
`bash SKILL/scripts/setup.sh` until it prints **All set** (checks Node 22+, ffmpeg, Chrome; builds `~/.faceless-shorts/venv`; downloads the Kokoro voice ~340 MB and Whisper small.en ~0.5 GB). Install anything missing the free, official way, and ask before anything that needs a password. Then `bash SKILL/scripts/selftest.sh` must print **SELFTEST PASSED**.

## 1. Intake (ONE message, defaults filled in)
Ask only what's unknown, all at once:
- **Topic** (or "you pick 3 ideas")
- **Format**: **Shorts 9:16 vertical (1080x1920, 40–50s)** [DEFAULT] · **Long-form 16:9 widescreen (1920x1080, minimum 10 to 15 minutes)** when requested
- **Length**: ~45 s for Shorts (default), 10–15 min for long-form (minimum 10 minutes, ~1,500–2,100 words across 100+ cuts)
- **Voice**: `SKILL/scripts/py SKILL/scripts/voice.py --list` (default `am_michael`)
- **Voiceover mode**: **AI voice** (default) · **their own recording** (`words.py --audio`) · **captions-only** (`estimate.py`)
- **Music**: built-in procedural bed (default) · none · their own royalty-free track
- **End line / handle**

"Just go" = the defaults (9:16 vertical Short, ~45 s, AI voice `am_michael`).

## 2. The plan (ONE screen, then wait)
Show: title · format (9:16 Shorts or 16:9 Widescreen) · full narration line by line with caption chunks (`WHAT IF *YOU | SWALLOW *GUM?`) · shot list (what we see, camera move, cue word) · new kit components if any · facts & sources. Ask **"Build it?"** and wait.

### Script Rules
Write the way a person actually talks to a friend: full, flowing sentences with connecting words ("Well,", "where", "but", "so", "which means"), never a dry list of caption bullet points.

- **For Shorts (9:16 vertical, 40–50 s)**:
  - Length: ~110–140 words total (~150 words per minute).
  - Pace: A line is a CUT, not a sentence. Split each sentence into 1–3 lines at natural pauses (commas, "and", "where") so the picture changes every 1.5–3.5 s while the voice flows.
  - Structure: Hook question in first 2 s → rapid escalation → myth or surprise → twist ("but if you…") → punchy looping last line.

- **For Long-Form Videos (16:9 horizontal, minimum 10 to 15 minutes)**:
  - Length: Minimum 10 to 15 minutes of narration (1,500 to 2,200 words, 100+ cuts at ~140–150 words per minute).
  - Pacing: Visual transitions or cuts occur every 3.5 to 7 seconds with broader staging, multi-angle camera movements, and dedicated visual acts.
  - Structure: Structured into 5 detailed acts/chapters:
    1. **Act 1: The Hook, Deception & Premise (~2 min / ~280–320 words)**: High-stakes hook question or mystery, establish context, challenge common assumptions.
    2. **Act 2: The Core Mechanisms & Hidden Architecture (~2.5–3 min / ~380–440 words)**: Foundational systems, architectural blueprints, or historical setup.
    3. **Act 3: Step-by-Step Deep Dive & Systematic Breakdown (~3–3.5 min / ~420–500 words)**: The full pipeline, mathematical/technical mechanics, or escalating chain reaction.
    4. **Act 4: Turning Points, Compounding Failures & Stress Tests (~3 min / ~400–460 words)**: Extreme scenarios, inflection points, failure modes, and what-ifs.
    5. **Act 5: Resolution, The Strategic Playbook & Legacy (~2 min / ~280–340 words)**: Final synthesis, answer to the core question, lasting takeaways, and a thought-provoking conclusion.
  - Safe zone: Place widescreen captions at lower third (y ≈ 880–900, max width 1600px). Avoid crowding the edges.

Write numbers as they're said ("seven"). Read it out loud in your head: if it sounds like captions, rewrite it. Original writing only: never copy another creator's script or shots. Every fact must be verifiable (list sources in `script.json` "sources"). Health topics: accurate, no gore, no scary misinformation.

## 3. Build
1. **Initialize Project**:
   - For Shorts (9:16): `bash SKILL/scripts/new_video.sh <style> <name>`
   - For Long-Form (16:9): `bash SKILL/scripts/new_video.sh <style> <name> --aspect 16:9`
2. **Write `script.json`**:
   - Include `"lines"`, `"caps"`, `"gap"`, and `"aspect": "16:9"` (if widescreen).
3. **Generate Audio & Timing**:
   - `SKILL/scripts/py SKILL/scripts/voice.py <proj>`
   - `SKILL/scripts/py SKILL/scripts/words.py <proj>`
   - (For own recording: `words.py <proj> --audio their.m4a`; captions-only: `estimate.py <proj>`)
4. **Author Visuals in `src/shots.js`**:
   - One shot per cut line, synchronized to narration using `cut(i)` and key events placed on words with `Wd('word', line)`.
   - In 16:9, take advantage of the wider stage: place characters and objects side-by-side, use horizontal camera pans, and avoid tall vertical-only clusterings.
5. **Inspect & Render**:
   - Run QA check: `node tools/capture.mjs check` (must say `CHECK OK`).
   - Extract audio cues: `node tools/capture.mjs cues`
   - Generate sound mix: `SKILL/scripts/py tools/mix.py .`
   - Render video:
     - Using `capture.mjs`: `node tools/capture.mjs video renders/<name>.mp4`
     - Or using unified `render` script: `bash SKILL/scripts/render renders/<name>.mp4` (or `./tools/render renders/<name>.mp4`)
     - Draft preview: add `--draft` for rapid turnaround.
   - Iterating on a specific shot: `node tools/capture.mjs frames review/f "4.2,4.6"` and review images.

## 4. QA: Never show a frame you haven't looked at
Generate the contact sheet:
- Shorts: `node tools/capture.mjs sheet review/all.jpg 0.5 9` (a frame every 0.5 s, 9 columns)
- Long-form (minimum 10 to 15 min): `node tools/capture.mjs sheet review/all.jpg 5 8` (a frame every 5 s, 8 columns) or step 10 for quick overviews

For every key frame ask:
- **Does it make sense?** One visual mode per shot: if body is x-ray, all of it is x-ray. Props move with hands. Nothing appears before its cause.
- **Does it match the narration?** Picture changes just before the line; visual reveals land on their word.
- **Framing & Safe Zones**:
  - **9:16 Shorts**: Elements and moving items never cross label areas, pills, or the caption zone (y 1250–1550).
  - **16:9 Widescreen**: Characters and diagrams have comfortable horizontal margins. Captions sit in the lower third (y ≈ 880–900).
- **Captions**: Readable, correctly spelled, highlighted word matches spoken audio.
- **Sound**: Voice clearly audible over music; sound effects soft, warm, and rounded (no harsh clicks/beeps).

Fix any issue, re-render sheet, re-check, and tell the user what was caught and corrected.

## 5. Deliver
Open the MP4 for the user (`tools.browser.preview({ path: "renders/<name>.mp4" })`). Also provide:
- Share-ready copy if > 35 MB: `ffmpeg -i in.mp4 -c:v libx264 -crf 21 -preset slow -c:a aac -b:a 160k -movflags +faststart share.mp4`
- Best cover frame: `capture.mjs frames review/cover "time"`
- Title, description, and 5–8 tags
- Offer one round of precise refinements and re-render only what changed.

## 5b. Publish to YouTube via Zapier (when user asks to upload)
- Vertical videos (9:16) with duration <= 60 s upload automatically as YouTube Shorts.
- Horizontal videos (16:9, minimum 10 to 15 min) upload as standard YouTube videos.
- Follow the Zapier CLI workflow in section 5b of the skill instructions to host the MP4 on a verified temp host (litterbox/uguu), confirm title/privacy/category with the user, and execute `youtube_upload_video`.

## 5c. Multi-Channel Brand Automation (`run_pipeline.py`)

Automates end-to-end video creation, rendering, and publishing for independent YouTube Brand Channels from one codebase:

1. **The Back Page** (`@onthebackpage`):
   - Config: `channels/backpage.json` | Token: `tokens/token_backpage.json` | History: `history/backpage_published.json`
   - Category: 27 (Education) | Voice: `en-US-AndrewNeural`
   - Niche: High-retention animated explainers on psychology, hidden history, internet mysteries, space, 'what if' science, and business case studies.
   - Visual Style: Dark charcoal-slate (`#1E2024`) and warm amber (`#E5A93C`) editorial vector art with zero text.
2. **The Prompt & Logic Lab** (`@promptlogiclab`):
   - Config: `channels/promptlogic.json` | Token: `tokens/token_promptlogic.json` | History: `history/promptlogic_published.json`
   - Category: 28 (Science & Technology) | Voice: `en-US-GuyNeural`
   - Niche: Practical step-by-step tutorials on AI tools, workflow automation, Excel/Google Sheets, coding tips, personal finance, and career/resume optimization.
   - Visual Style: Clean dark-mode UI diagrams (`#0D1117`, `#161B22`, `#58A6FF`, `#3FB950`) and workflow architecture cards with zero text.

### CLI Pipeline Commands:
```bash
# Check or execute OAuth authentication for a channel:
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --auth-only
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel promptlogic --auth-only

# Build, render, and upload an unlisted test video (default privacy: unlisted):
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --privacy unlisted
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel promptlogic --privacy unlisted

# Inspect Channel Style Leaderboard & Performance Metrics:
SKILL/scripts/py SKILL/scripts/run_pipeline.py --report-styles
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --report-styles
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel promptlogic --report-styles

# Visual Style selection & Explore-then-Exploit auto mode:
# Uses Explore-then-Exploit engine (85% exploit #1 winner, 15% explore) based on live views & likes
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --style auto
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel promptlogic --style stick-story

# Video format selection (Shorts vs Long-form):
# Pops format-matching [SHORT] or [LONG] lines from topics/<channel>_queue.txt
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --format short
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel promptlogic --format long

# Run a custom topic on a specific channel:
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel backpage --topic "The Tetris Effect" --privacy unlisted

# Sequential Dual-Channel Run:
# Produces and publishes to The Back Page first, then The Prompt & Logic Lab sequentially:
SKILL/scripts/py SKILL/scripts/run_pipeline.py --channel both --privacy unlisted
```

### Style Optimization & Topic Queue Management:
- **Explore-then-Exploit Style Engine (`--style auto`)**:
  - Automatically scores all 6 styles (`["deep-dive", "inside-out", "night-file", "paper-atlas", "stick-story", "tall-tale"]`) per channel & format (`short` vs `long`) using live metrics:
    `score = avg_views * (1 + (avg_likes / max(avg_views, 1)) * 10)`
  - **Exploration Phase**: If any style has 0 published videos for that format, cycles through untested styles in order (`style_state_<channel>.json`) so all 6 styles receive fair baseline testing.
  - **Exploitation Phase**: Once all 6 styles are tested:
    - **85% probability**: Selects the **#1 highest-scoring winner**.
    - **15% probability**: Selects randomly among the other 5 styles to continuously test shifting viewer preferences.
  - **Live Leaderboard**: Inspect at any time via `SKILL/scripts/py SKILL/scripts/run_pipeline.py --report-styles`.
- **Live Metric Synchronization**: Every pipeline run calls `videos().list(part="statistics")` to sync latest views and likes into `history/<channel>_published.json` before selecting styles.
- **Format-Aware Queue Popping**:
  - `--format short` only pops `[SHORT]` lines from `topics/<channel>_queue.txt`.
  - `--format long` only pops `[LONG]` lines.
  - If no matching format line exists in the queue, falls back to Gemini topic generation strictly within allowed channel categories.
- **Deduplication & History**:
  - Successfully published topics are appended to `~/.faceless-shorts/posted_topics_<channel>.txt` and recorded in `history/<channel>_published.json`.
- **Post-Upload Disk Cleanup**:
  - **Only after** the YouTube upload exits with code 0 and confirms success, the temporary project directory (`~/.faceless-shorts/<slug>` or `~/faceless-shorts/<slug>`) is permanently removed to free disk space. Root directories, tokens, channels, topics, and history are never deleted.
- **Git Tracking**: After every successful upload, the updated `history/<channel>_published.json` and `topics/<channel>_queue.txt` are automatically staged and committed (`git commit -m "chore(publish): record <channel> published video & update queue [skip ci]"`), and pushed to GitHub when a git remote is configured.

## Technical Reference: Capture & Render Tools

Both `tools/capture.mjs` and the `render` script accept flags and detect project settings automatically:

```bash
# Flags:
--aspect 16:9 | --16:9 | --widescreen   # 1920x1080 horizontal widescreen
--aspect 9:16 | --9:16 | --vertical     # 1080x1920 vertical (default)
--draft                                 # Ultra-fast draft render (CRF 28)
--check                                 # Pre-flight check
--sheet [out.jpg]                       # Contact sheet generation

# Commands:
node tools/capture.mjs check [--aspect 16:9]
node tools/capture.mjs cues [--aspect 16:9]
node tools/capture.mjs sheet [out.jpg] [step] [cols] [--aspect 16:9]
node tools/capture.mjs video [out.mp4] [start] [end] [--draft] [--aspect 16:9]
node tools/capture.mjs render [out.mp4] [args...]    # Alias for video

# Unified render CLI:
bash SKILL/scripts/render [out.mp4] [--aspect 16:9] [--draft] [--check]
```

Aspect ratio is detected in priority order:
1. CLI flag (`--aspect 16:9` or `--16:9` vs `--aspect 9:16` or `--9:16`)
2. Environment variables (`ASPECT=16:9`, `WIDTH`, `HEIGHT`)
3. `script.json` (`"aspect": "16:9"`)
4. Default: `9:16` (1080x1920)

## 3D Styles (Deep Dive, Night File, Tall Tale)
They render real 3D with three.js in headless Chrome. Without a dedicated GPU, render with `SOFTWARE_GL=1 QS='&res=0.6&aa=0&shadow=1024' FPS=24` in front of `capture.mjs` or `render`. The 3D camera aspect ratio adapts dynamically to `W / H` (`1080/1920` for 9:16, `1920/1080` for 16:9).

## Never
Generate images or video with AI; spend the user's money or credits; upload to YouTube or any host without confirmation; copy another creator's script or shots; overwrite a user's project without asking; ship a frame you haven't looked at.
