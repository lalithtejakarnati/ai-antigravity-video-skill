# Block Story: Stylized 3D Storytelling Engine (9:16 Shorts & 16:9 Long-Form)

Expressive, stylized R6 blocky 3D character storytelling powered by **Remotion v4 + `@remotion/three` + Three.js** (with `styles/block-story/example` Three.js/Canvas2D fallback).

## 1. Visual Identity & Channel Themes
- **Zero neon / zero cyberpunk**: No `UnrealBloomPass`, no dark neon wireframe grids, no harsh radial face glows.
- **`backpage` (The Back Page)**: Atmospheric warm mystery palette (`#1E2024` charcoal slate, `#2A2E35` slate surface, `#E5A93C` warm amber, `#F4EBD9` cream, `#B83A4B` crimson wax). Daylight-to-twilight environments (`daylight_town`, `twilight_plaza`, `classroom_warm`, `home_living`).
- **`promptlogic` (Practical Tech & Career Lab)**: Bright, crisp, colorful daylight palette (`#EFF6FF` sky tint, `#FFFFFF` studio surfaces, `#2563EB` cobalt blue, `#10B981` emerald green, `#F59E0B` warm amber). Clean daylight scenes (`lab_studio`, `daylight_town`, `park_path`, `bus_interior`).

## 2. Remotion Compositions (`remotion/Root.tsx`)
- `BlockStoryLong`: `1920x1080` (`16:9` widescreen), dynamic duration & fps (`24` default).
- `BlockStoryShort`: `1080x1920` (`9:16` vertical), mobile-safe camera framing + bottom caption safe zone.
- `ThumbnailLong`: `1280x720` clean key-art still with hero expression, environmental props, optional `EP 0X` badge, and optional title hook (no mid-sentence pop captions).
- `ThumbnailShort`: `1080x1920` vertical cover art still.

## 3. Structured `script.json` & `story_bible` Contract
Each item in `script.json.lines` supports `{ "text", "caps", "break" }` plus optional storytelling fields:
- `"emotion"`: `"hook" | "curious" | "happy" | "tense" | "scared" | "sad" | "determined" | "smug" | "twist" | "triumph" | "warm" | "neutral"`
- `"speaker"`: character id from `story_bible` or `"narrator"`
- `"cast"`: array of visible character ids
- `"setting"`: `"daylight_town" | "classroom_warm" | "bus_interior" | "twilight_plaza" | "lab_studio" | "home_living" | "park_path"`
- `"shot"`: `"establishing" | "medium" | "closeup" | "two_shot" | "over_shoulder" | "hero_pose"`
- `"tension"`: float `0.0..1.0`
- `"sfx"`: `null | "whoosh" | "pop" | "tick" | "chime" | "alarm" | "subdrop" | "sparkle" | "bam" | "huss"`

## 4. Acting, Lip-Sync & Captions
- **Word-Window Lip-Sync**: Mouth aperture (`open`, `wide`) is driven deterministically from `data/words.json` active spoken word intervals and closes cleanly during pauses.
- **Emotion-Driven Acting**: Coherent eye shapes, eyebrow angles, head tilts, and body postures map directly from `line.emotion` and `line.tension` without random mood flips.
- **Captions**: Bold high-contrast white text (`#FFFFFF`) with dark charcoal stroke (`#141820`) and soft drop shadow, constrained within `84%` safe width and responsive vertical padding.
