export type EmotionType =
  | 'hook'
  | 'curious'
  | 'happy'
  | 'tense'
  | 'scared'
  | 'sad'
  | 'determined'
  | 'smug'
  | 'twist'
  | 'triumph'
  | 'warm'
  | 'neutral';

export type SettingId =
  | 'daylight_town'
  | 'classroom_warm'
  | 'bus_interior'
  | 'twilight_plaza'
  | 'lab_studio'
  | 'home_living'
  | 'park_path';

export type ShotType =
  | 'establishing'
  | 'medium'
  | 'closeup'
  | 'two_shot'
  | 'over_shoulder'
  | 'hero_pose';

export type SfxType =
  | 'whoosh'
  | 'pop'
  | 'tick'
  | 'chime'
  | 'alarm'
  | 'subdrop'
  | 'sparkle'
  | 'bam';

export type HairStyle = 'spiky' | 'bob' | 'bun' | 'cap' | 'part' | 'curly' | 'short';
export type AccessoryType = 'glasses' | 'headphones' | 'cap' | 'tie' | 'scarf' | 'badge' | 'none';
export type PropType =
  | 'phone'
  | 'flashlight'
  | 'money'
  | 'key'
  | 'tool'
  | 'notebook'
  | 'coffee'
  | 'compass'
  | 'lantern'
  | 'whiteboard'
  | 'ledger'
  | '';

export type DialogueLineType = 'dialogue' | 'narration' | 'aside' | 'sfx' | string;

export type DialogueMetadata = {
  character_id?: string;
  line_type?: DialogueLineType;
  voice_provider?: string;
  voice_id?: string;
  delivery_style?: string;
  speaker_name?: string;
  sfx_cue?: string | null;
};

export type ScriptLine = DialogueMetadata & {
  text: string;
  caps?: string;
  break?: boolean | number;
  emotion?: EmotionType | string;
  speaker?: string;
  cast?: string[];
  setting?: SettingId | string;
  shot?: ShotType | string;
  tension?: number;
  sfx?: SfxType | null;
};

export type TimedLine = {
  i: number;
  text: string;
  start: number;
  end: number;
  expr?: string;
};

export type TimedWord = {
  w: string;
  line: number;
  s: number;
  e: number;
};

export type CharacterAppearance = {
  id: string;
  name?: string;
  role?: string;
  skin: string;
  hair: string;
  hairStyle: HairStyle;
  shirt: string;
  jacket?: string;
  hoodie?: boolean;
  pants: string;
  shoes: string;
  trimCol?: string;
  accessory?: AccessoryType;
  prop?: PropType;
  lashes?: boolean;
  chestBadge?: string;
};

export type RawCharacterBible = Partial<Omit<CharacterAppearance, 'prop'>> & {
  id?: string;
  prop?: PropType | string;
  skinColor?: string;
  hairColor?: string;
  shirtColor?: string;
  jacketColor?: string;
  pantsColor?: string;
  shoesColor?: string;
};

export type StoryBible = {
  title?: string;
  setting?: SettingId | string;
  world?: string;
  mood?: string;
  props?: string[];
  characters?: Record<string, RawCharacterBible> | RawCharacterBible[];
};

export type ScriptData = {
  title?: string;
  channel?: string;
  format?: string;
  aspect?: '9:16' | '16:9';
  style?: string;
  fps?: number;
  episode?: number;
  total_episodes?: number;
  series_title?: string;
  story_bible?: StoryBible;
  lines: ScriptLine[];
};

export type CaptionWord = {
  txt: string;
  hi: boolean;
};

export type CaptionEvent = {
  line: number;
  s: number;
  e: number;
  isClimaxLine: boolean;
  words: CaptionWord[];
};

export type ChannelTheme = {
  id: 'backpage' | 'promptlogic' | string;
  isDaylight: boolean;
  bg: string;
  surface: string;
  accent: string;
  secondary: string;
  amber: string;
  cream: string;
  captionAccent: string;
  skyTop: string;
  skyHorizon: string;
  skyBottom: string;
};

export type BlockStoryProps = DialogueMetadata & {
  script: ScriptData;
  timedLines: TimedLine[];
  words: TimedWord[];
  durationSeconds: number;
  fps?: number;
  channelId?: string;
  aspect?: '16:9' | '9:16';
  audioSrc?: string | null;
  storyBible?: StoryBible | null;
  seriesEpisode?: number | null;
  seriesTotal?: number | null;
  thumbnailTitle?: string | null;
  thumbnailFrame?: number | null;
  showCaptions?: boolean;
};

export function hashString(input: string): number {
  let h = 2166136261;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function seededRandom(seed: number): number {
  let t = (Math.floor(seed) + 0x6d2b79f5) | 0;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

export function clamp(v: number, min = 0, max = 1): number {
  return Math.max(min, Math.min(max, v));
}

export function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function easeOutCubic(t: number): number {
  const c = clamp(t, 0, 1);
  return 1 - Math.pow(1 - c, 3);
}

/** Smooth C1 Hermite interpolation for camera damping and rig transitions. */
export function easeInOutHermite(t: number): number {
  const c = clamp(t, 0, 1);
  return c * c * (3 - 2 * c);
}

/** Normalize raw prop descriptions (including story-bible phrases) into canonical PropType. */
export function normalizeProp(raw?: string | null): PropType {
  const t = String(raw || '').trim().toLowerCase();
  if (!t) return '';
  if (/\b(compass|bearing|pocket compass)\b/.test(t)) return 'compass';
  if (/\b(lantern|storm lamp|oil lamp|candle)\b/.test(t)) return 'lantern';
  if (/\b(whiteboard|dry-erase|flowchart|diagram|checklist)\b/.test(t)) return 'whiteboard';
  if (/\b(ledger|ordinance|tome|archive|register)\b/.test(t)) return 'ledger';
  if (/\b(phone|app|screen|message|texted)\b/.test(t)) return 'phone';
  if (/\b(flashlight|torch|dark|power)\b/.test(t)) return 'flashlight';
  if (/\b(money|cash|dollar|hundred|million|price|paid)\b/.test(t)) return 'money';
  if (/\b(key|lock|unlock)\b/.test(t)) return 'key';
  if (/\b(notebook|notes|homework|plan|journal)\b/.test(t)) return 'notebook';
  if (/\b(coffee|mug|cup|tea)\b/.test(t)) return 'coffee';
  if (t === 'tool') return 'tool';
  return '';
}

export function resolveChannelTheme(channelId?: string): ChannelTheme {
  const cid = String(channelId || 'backpage').toLowerCase();
  if (cid.includes('promptlogic')) {
    return {
      id: 'promptlogic',
      isDaylight: true,
      bg: '#EFF6FF',
      surface: '#FFFFFF',
      accent: '#2563EB',
      secondary: '#10B981',
      amber: '#F59E0B',
      cream: '#1E293B',
      captionAccent: '#F59E0B',
      skyTop: '#2563EB',
      skyHorizon: '#93C5FD',
      skyBottom: '#EFF6FF',
    };
  }
  return {
    id: 'backpage',
    isDaylight: false,
    bg: '#1E2024',
    surface: '#2A2E35',
    accent: '#E5A93C',
    secondary: '#B83A4B',
    amber: '#E5A93C',
    cream: '#F4EBD9',
    captionAccent: '#E5A93C',
    skyTop: '#22324A',
    skyHorizon: '#D49A56',
    skyBottom: '#2A2E35',
  };
}

const VALID_SETTINGS: ReadonlySet<SettingId> = new Set([
  'daylight_town',
  'classroom_warm',
  'bus_interior',
  'twilight_plaza',
  'lab_studio',
  'home_living',
  'park_path',
]);

const VALID_EMOTIONS: ReadonlySet<EmotionType> = new Set([
  'hook',
  'curious',
  'happy',
  'tense',
  'scared',
  'sad',
  'determined',
  'smug',
  'twist',
  'triumph',
  'warm',
  'neutral',
]);

const VALID_SHOTS: ReadonlySet<ShotType> = new Set([
  'establishing',
  'medium',
  'closeup',
  'two_shot',
  'over_shoulder',
  'hero_pose',
]);

export function resolveSetting(
  line: ScriptLine | undefined,
  channelId?: string,
  storyBible?: StoryBible | null
): SettingId {
  const raw = String(line?.setting || storyBible?.setting || '').trim().toLowerCase();
  if (VALID_SETTINGS.has(raw as SettingId)) {
    return raw as SettingId;
  }
  const aliasMap: Record<string, SettingId> = {
    town: 'daylight_town',
    street: 'daylight_town',
    suburb: 'daylight_town',
    classroom: 'classroom_warm',
    school: 'classroom_warm',
    bus: 'bus_interior',
    transit: 'bus_interior',
    night_town: 'twilight_plaza',
    plaza: 'twilight_plaza',
    twilight: 'twilight_plaza',
    facility: 'lab_studio',
    studio: 'lab_studio',
    lab: 'lab_studio',
    office: 'lab_studio',
    cyber_city: String(channelId || '').toLowerCase().includes('promptlogic') ? 'lab_studio' : 'twilight_plaza',
    home: 'home_living',
    living: 'home_living',
    living_room: 'home_living',
    kitchen: 'home_living',
    park: 'park_path',
    sky_void: 'park_path',
  };
  if (aliasMap[raw]) {
    return aliasMap[raw];
  }

  const txt = `${line?.text || ''} ${line?.caps || ''}`.toLowerCase();
  const isPL = String(channelId || '').toLowerCase().includes('promptlogic');
  if (/\b(bus|driver|seatbelt|commute|aisle|stop button)\b/.test(txt)) return 'bus_interior';
  if (/\b(classroom|chalkboard|homework|locker|room 9|teacher|desks?|algebra|quiz)\b/.test(txt)) {
    return 'classroom_warm';
  }
  if (/\b(fridge|freezer|living room|sofa|couch|apartment|candle|flashlight|home|bedroom|kitchen)\b/.test(txt)) {
    return 'home_living';
  }
  if (/\b(park|bench|trail|garden|trees?|dog|puppy|bees?|meadow)\b/.test(txt)) {
    return 'park_path';
  }
  if (/\b(studio|lab|whiteboard|workflow|automation|code|script|dashboard|server|laptop|office|ai)\b/.test(txt)) {
    return 'lab_studio';
  }
  if (/\b(twilight|dusk|midnight|streetlamp|plaza|shadow|knock|alarm|siren|past due|curfew)\b/.test(txt)) {
    return isPL ? 'daylight_town' : 'twilight_plaza';
  }
  return isPL ? 'lab_studio' : 'daylight_town';
}

export function resolveEmotion(
  line: ScriptLine | undefined,
  lineIdx: number,
  totalLines: number,
  timedExpr?: string
): EmotionType {
  const raw = String(line?.emotion || '').trim().toLowerCase();
  if (VALID_EMOTIONS.has(raw as EmotionType)) {
    return raw as EmotionType;
  }

  const expr = String(timedExpr || '').trim().toLowerCase();
  if (expr === 'hook') return 'hook';
  if (expr === 'twist') return 'twist';
  if (expr === 'panic') return 'scared';
  if (expr === 'win_hyped') return 'triumph';
  if (expr === 'sarcastic_smug') return 'smug';
  if (expr === 'eerie_deadpan') return 'tense';

  const txt = `${line?.text || ''} ${line?.caps || ''}`.toLowerCase();
  if (lineIdx === 0) return 'hook';
  if (/\b(panic|scared|terrified|scream|alarm|siren|danger|trapped)\b/.test(txt)) return 'scared';
  if (/\b(suddenly|twist|except|realized|all along|turned out|frozen|zero)\b/.test(txt)) return 'twist';
  if (/\b(win|won|celebrate|hero|gold|triumph|jackpot|saved|finally)\b/.test(txt)) return 'triumph';
  if (/\b(happy|smile|grin|laugh|cheer|excited)\b/.test(txt)) return 'happy';
  if (/\b(sad|cry|crying|tears|lonely|sorry)\b/.test(txt)) return 'sad';
  if (/\b(smug|smirk|easy|outsmart|clever|pretend)\b/.test(txt)) return 'smug';
  if (/\b(determined|focus|step one|plan|ready|fix|build|decide)\b/.test(txt)) return 'determined';
  if (/\b(warn|tense|countdown|seconds|midnight|shadow|quiet|watch out)\b/.test(txt)) return 'tense';
  if (/\b(warm|friend|together|home|safe|fine|cozy)\b/.test(txt)) return 'warm';
  if (/\?/.test(txt) || /\b(curious|wonder|why|how|what if)\b/.test(txt)) return 'curious';
  if (totalLines > 1 && lineIdx === totalLines - 1) return 'twist';
  return 'neutral';
}

export function resolveShotType(
  line: ScriptLine | undefined,
  shotIdx: number,
  emotion: EmotionType,
  castCount: number
): ShotType {
  const raw = String(line?.shot || '').trim().toLowerCase();
  if (VALID_SHOTS.has(raw as ShotType)) {
    return raw as ShotType;
  }
  if (shotIdx === 0) return 'establishing';
  if (emotion === 'twist' || emotion === 'scared') return 'closeup';
  if (emotion === 'triumph' || emotion === 'determined') return 'hero_pose';
  if (castCount >= 2) {
    return shotIdx % 2 === 0 ? 'two_shot' : 'over_shoulder';
  }
  const cycle: ShotType[] = ['medium', 'closeup', 'medium', 'hero_pose'];
  return cycle[shotIdx % cycle.length];
}

export const BUILTIN_AVATAR_PRESETS: Record<string, CharacterAppearance> = {
  leo: {
    id: 'leo',
    name: 'Leo',
    skin: '#F4C7A1',
    shirt: '#D94E41',
    pants: '#2B4C7E',
    shoes: '#F8FAFC',
    hair: '#D96B27',
    hairStyle: 'spiky',
    hoodie: true,
    trimCol: '#FDE68A',
  },
  maya: {
    id: 'maya',
    name: 'Maya',
    skin: '#EEB996',
    shirt: '#7C3AED',
    pants: '#1E293B',
    shoes: '#EC4899',
    hair: '#4A2C1D',
    hairStyle: 'bob',
    lashes: true,
    trimCol: '#DDD6FE',
  },
  sam: {
    id: 'sam',
    name: 'Sam',
    skin: '#F2C5A0',
    shirt: '#2563EB',
    pants: '#1F2937',
    shoes: '#F59E0B',
    hair: '#1E1B18',
    hairStyle: 'part',
    accessory: 'glasses',
  },
  owen: {
    id: 'owen',
    name: 'Owen',
    skin: '#DFAC89',
    shirt: '#0284C7',
    pants: '#334155',
    shoes: '#F8FAFC',
    hair: '#654321',
    hairStyle: 'cap',
    accessory: 'cap',
    trimCol: '#BAE6FD',
  },
  grandma: {
    id: 'grandma',
    name: 'Grandma',
    skin: '#F2C6A5',
    shirt: '#4C3B6E',
    pants: '#2B233F',
    shoes: '#18181B',
    hair: '#E2E8F0',
    hairStyle: 'bun',
    lashes: true,
    accessory: 'glasses',
  },
  marta: {
    id: 'marta',
    name: 'Old Marta Mercer',
    skin: '#F2C6A5',
    shirt: '#6B21A8',
    jacket: '#581C87',
    pants: '#334155',
    shoes: '#1E293B',
    hair: '#E2E8F0',
    hairStyle: 'bun',
    lashes: true,
    accessory: 'glasses',
    trimCol: '#E5A93C',
  },
  caleb: {
    id: 'caleb',
    name: 'Councilman Caleb Thorne',
    skin: '#C68B67',
    shirt: '#F8FAFC',
    jacket: '#1E293B',
    pants: '#0F172A',
    shoes: '#0F172A',
    hair: '#334155',
    hairStyle: 'part',
    accessory: 'tie',
    trimCol: '#E5A93C',
  },
  kai_sim: {
    id: 'kai_sim',
    name: 'Kai',
    skin: '#C68B67',
    shirt: '#F8FAFC',
    pants: '#1E293B',
    shoes: '#F59E0B',
    hair: '#1E2028',
    hairStyle: 'spiky',
    jacket: '#2563EB',
    trimCol: '#10B981',
  },
  zoe: {
    id: 'zoe',
    name: 'Zoe',
    skin: '#F4C7A1',
    shirt: '#F8FAFC',
    jacket: '#059669',
    pants: '#1E3A8A',
    shoes: '#F59E0B',
    hair: '#2B1B12',
    hairStyle: 'bob',
    lashes: true,
    trimCol: '#F59E0B',
  },
  liam: {
    id: 'liam',
    name: 'Liam Mercer',
    skin: '#F4C7A1',
    shirt: '#D97706',
    pants: '#334155',
    shoes: '#F8FAFC',
    hair: '#C25924',
    hairStyle: 'curly',
    trimCol: '#2563EB',
  },
  nora: {
    id: 'nora',
    name: 'Nora Vance',
    skin: '#8D583B',
    shirt: '#0D9488',
    jacket: '#F1F5F9',
    pants: '#334155',
    shoes: '#1E293B',
    hair: '#475569',
    hairStyle: 'bun',
    lashes: true,
    trimCol: '#E5A93C',
  },
  todd: {
    id: 'todd',
    name: 'Director Todd Sterling',
    skin: '#DFAC89',
    shirt: '#93C5FD',
    jacket: '#334155',
    pants: '#1E293B',
    shoes: '#0F172A',
    hair: '#CBD5E1',
    hairStyle: 'part',
    accessory: 'tie',
    trimCol: '#F59E0B',
  },
  principal: {
    id: 'principal',
    name: 'Principal',
    skin: '#ECC09B',
    shirt: '#334155',
    pants: '#1E293B',
    shoes: '#0F172A',
    hair: '#64748B',
    hairStyle: 'part',
    accessory: 'tie',
    trimCol: '#B83A4B',
  },
  narrator: {
    id: 'narrator',
    name: 'Narrator',
    skin: '#F4C7A1',
    shirt: '#2563EB',
    pants: '#1E293B',
    shoes: '#F8FAFC',
    hair: '#3B2A20',
    hairStyle: 'part',
    jacket: '#1E293B',
  },
};

const SKIN_SWATCHES = ['#F4C7A1', '#EEB996', '#DFAC89', '#C68B67', '#8D583B', '#F2C6A5'];
const HAIR_SWATCHES = ['#2B1B12', '#4A2C1D', '#8C4A27', '#D97706', '#1E293B', '#94A3B8'];
const SHIRT_SWATCHES = ['#2563EB', '#10B981', '#E5A93C', '#D94E41', '#7C3AED', '#0D9488', '#D97706'];
const PANTS_SWATCHES = ['#1E293B', '#2B4C7E', '#334155', '#3F3F46', '#292524'];
const HAIR_STYLES: HairStyle[] = ['spiky', 'bob', 'bun', 'part', 'curly', 'short', 'cap'];

export function coerceHexColor(
  raw: string | undefined,
  fallback: string,
  role: 'skin' | 'hair' | 'clothing' = 'clothing'
): string {
  const s = String(raw || '').trim();
  if (!s) return fallback;
  if (/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(s)) return s;
  const low = s.toLowerCase();

  if (role === 'skin') {
    if (low.includes('deep') || low.includes('dark brown') || low.includes('ebony')) return '#8D583B';
    if (low.includes('warm brown') || low.includes('tan') || low.includes('bronze') || low.includes('caramel')) return '#C68B67';
    if (low.includes('olive') || low.includes('medium') || low.includes('golden')) return '#DFAC89';
    if (low.includes('peach') || low.includes('fair') || low.includes('light')) return '#F4C7A1';
    if (low.includes('brown')) return '#C68B67';
    return fallback;
  }

  if (role === 'hair') {
    if (low.includes('silver') || low.includes('white') || low.includes('gray') || low.includes('grey')) return '#CBD5E1';
    if (low.includes('blonde') || low.includes('blond') || low.includes('gold') || low.includes('yellow')) return '#D97706';
    if (low.includes('ginger') || low.includes('copper') || low.includes('orange') || low.includes('auburn')) return '#C25924';
    if (low.includes('black') || low.includes('ebony') || low.includes('jet') || low.includes('charcoal')) return '#1E2028';
    if (low.includes('brown') || low.includes('chestnut') || low.includes('brunette') || low.includes('sandy')) return '#4A2C1D';
    return fallback;
  }

  if (low.includes('cobalt') || low.includes('royal blue') || low.includes('blue')) return '#2563EB';
  if (low.includes('navy') || low.includes('denim')) return '#1E3A8A';
  if (low.includes('sky') || low.includes('cyan') || low.includes('teal')) return '#0D9488';
  if (low.includes('sage') || low.includes('emerald') || low.includes('mint') || low.includes('green') || low.includes('forest')) return '#10B981';
  if (low.includes('crimson') || low.includes('burgundy') || low.includes('red') || low.includes('coral')) return '#D94E41';
  if (low.includes('amber') || low.includes('gold') || low.includes('yellow') || low.includes('mustard') || low.includes('ochre')) return '#E5A93C';
  if (low.includes('orange') || low.includes('terracotta') || low.includes('rust')) return '#EA580C';
  if (low.includes('purple') || low.includes('violet') || low.includes('plum') || low.includes('lavender')) return '#6B21A8';
  if (low.includes('pink') || low.includes('rose') || low.includes('magenta')) return '#DB2777';
  if (low.includes('khaki') || low.includes('beige') || low.includes('tan') || low.includes('cream')) return '#D6C4A1';
  if (low.includes('slate') || low.includes('charcoal') || low.includes('obsidian') || low.includes('gray') || low.includes('grey')) return '#334155';
  if (low.includes('white') || low.includes('ivory')) return '#F1F5F9';
  if (low.includes('black')) return '#1E293B';
  if (low.includes('brown') || low.includes('cedar') || low.includes('leather')) return '#78350F';
  return fallback;
}

export function resolveCharacterAppearance(
  charId: string,
  storyBible?: StoryBible | null,
  channelId?: string
): CharacterAppearance {
  const key = String(charId || '').trim().toLowerCase() || (
    String(channelId || '').toLowerCase().includes('promptlogic') ? 'kai_sim' : 'leo'
  );

  let bibleEntry: RawCharacterBible | undefined;
  if (storyBible?.characters) {
    if (Array.isArray(storyBible.characters)) {
      bibleEntry = storyBible.characters.find(
        (c) => String(c.id || c.name || '').trim().toLowerCase() === key
      );
    } else {
      bibleEntry = storyBible.characters[charId] || storyBible.characters[key];
      if (!bibleEntry) {
        const matchKey = Object.keys(storyBible.characters).find((k) => k.toLowerCase() === key);
        if (matchKey) bibleEntry = storyBible.characters[matchKey];
      }
    }
  }

  const preset = BUILTIN_AVATAR_PRESETS[key] || (key === 'kai' ? BUILTIN_AVATAR_PRESETS.kai_sim : undefined);
  const h = hashString(key);
  const fallback: CharacterAppearance = preset || {
    id: key,
    name: charId || key,
    skin: SKIN_SWATCHES[h % SKIN_SWATCHES.length],
    hair: HAIR_SWATCHES[(h >>> 3) % HAIR_SWATCHES.length],
    hairStyle: HAIR_STYLES[(h >>> 6) % HAIR_STYLES.length],
    shirt: SHIRT_SWATCHES[(h >>> 9) % SHIRT_SWATCHES.length],
    pants: PANTS_SWATCHES[(h >>> 12) % PANTS_SWATCHES.length],
    shoes: '#F8FAFC',
    hoodie: (h & 1) === 1,
    trimCol: '#FDE68A',
  };

  if (!bibleEntry) return fallback;

  const nestedApp = (bibleEntry as { appearance?: RawCharacterBible }).appearance;
  const appSpec: RawCharacterBible =
    nestedApp && typeof nestedApp === 'object'
      ? { ...bibleEntry, ...nestedApp }
      : bibleEntry;

  const hairText = String(appSpec.hair || appSpec.hairColor || '');
  const inferredHairStyle: HairStyle =
    (appSpec.hairStyle as HairStyle) ||
    (hairText.toLowerCase().includes('bun')
      ? 'bun'
      : hairText.toLowerCase().includes('bob')
        ? 'bob'
        : hairText.toLowerCase().includes('curly')
          ? 'curly'
          : hairText.toLowerCase().includes('cropped') || hairText.toLowerCase().includes('part')
            ? 'part'
            : fallback.hairStyle);

  const jacketRaw = appSpec.jacket || appSpec.jacketColor || (preset?.jacket);
  const trimRaw = appSpec.trimCol || (appSpec as { accent?: string }).accent;
  const shirtText = String(appSpec.shirt || appSpec.shirtColor || '');
  const inferredHoodie = typeof appSpec.hoodie === 'boolean' ? appSpec.hoodie : shirtText.toLowerCase().includes('hoodie');
  const inferredGlasses =
    appSpec.accessory ||
    (String(trimRaw || '').toLowerCase().includes('spectacle') || String(trimRaw || '').toLowerCase().includes('glasses')
      ? 'glasses'
      : fallback.accessory);

  return {
    ...fallback,
    ...appSpec,
    id: bibleEntry.id || fallback.id,
    skin: coerceHexColor(appSpec.skin || appSpec.skinColor, fallback.skin, 'skin'),
    hair: coerceHexColor(hairText, fallback.hair, 'hair'),
    shirt: coerceHexColor(shirtText, fallback.shirt, 'clothing'),
    jacket: jacketRaw ? coerceHexColor(jacketRaw, fallback.jacket || fallback.shirt, 'clothing') : fallback.jacket,
    pants: coerceHexColor(appSpec.pants || appSpec.pantsColor, fallback.pants, 'clothing'),
    shoes: coerceHexColor(appSpec.shoes || appSpec.shoesColor, fallback.shoes, 'clothing'),
    trimCol: trimRaw ? coerceHexColor(trimRaw, fallback.trimCol || '#FDE68A', 'clothing') : fallback.trimCol,
    hoodie: inferredHoodie,
    accessory: inferredGlasses,
    hairStyle: inferredHairStyle,
    prop: normalizeProp(appSpec.prop || fallback.prop),
  };
}

export function resolveTimelineLines(script: ScriptData, timedLines?: TimedLine[]): TimedLine[] {
  if (timedLines && timedLines.length > 0) {
    return timedLines;
  }
  const lines = script?.lines || [];
  let cursor = 0.2;
  return lines.map((ln, i) => {
    const wc = Math.max(1, String(ln.text || '').trim().split(/\s+/).filter(Boolean).length);
    const dur = Math.max(1.4, Math.min(4.2, wc / 2.5));
    const start = cursor;
    const end = cursor + dur;
    const gap = ln.break ? 0.35 : 0.16;
    cursor = end + gap;
    return { i, text: ln.text, start, end, expr: ln.emotion };
  });
}

export function getMouthOpenAmount(
  words: TimedWord[],
  timeSec: number,
  lineIdx?: number
): { open: number; wide: number; activeWord: string | null } {
  if (!words || words.length === 0) {
    return { open: 0, wide: 0, activeWord: null };
  }

  let active: TimedWord | undefined;
  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    if (lineIdx != null && w.line !== lineIdx) continue;
    if (timeSec >= w.s - 0.012 && timeSec <= w.e + 0.012) {
      active = w;
      break;
    }
  }
  if (!active && lineIdx != null) {
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      if (timeSec >= w.s - 0.012 && timeSec <= w.e + 0.012) {
        active = w;
        break;
      }
    }
  }

  if (!active) {
    return { open: 0, wide: 0, activeWord: null };
  }

  const dur = Math.max(0.05, active.e - active.s);
  const p = clamp((timeSec - active.s) / dur, 0, 1);
  const envelope = Math.sin(p * Math.PI);
  const clean = String(active.w || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  if (!clean) {
    return { open: 0, wide: 0, activeWord: active.w };
  }

  const vowelClusters = clean.match(/[aeiouy]+/g);
  const syllables = Math.max(1, Math.min(4, vowelClusters ? vowelClusters.length : 1));
  const syllableWave = 0.45 + 0.55 * Math.abs(Math.sin(p * syllables * Math.PI));

  const chIdx = Math.min(clean.length - 1, Math.floor(p * clean.length));
  const ch = clean[chIdx];
  let openBias = 0.72;
  let wideBias = 0.55;
  if ('ao'.includes(ch)) {
    openBias = 1.0;
    wideBias = 0.45;
  } else if ('ei'.includes(ch)) {
    openBias = 0.68;
    wideBias = 0.95;
  } else if ('uwq'.includes(ch)) {
    openBias = 0.58;
    wideBias = 0.25;
  } else if ('mbp'.includes(ch)) {
    openBias = 0.14;
    wideBias = 0.35;
  } else if ('fv'.includes(ch)) {
    openBias = 0.28;
    wideBias = 0.65;
  }

  const open = clamp(envelope * syllableWave * openBias, 0, 1);
  const wide = clamp(envelope * wideBias, 0, 1);
  return { open, wide, activeWord: active.w };
}

const SHORT_WORDS = /^(a|an|the|to|of|in|on|at|by|and|but|or|so|is|it|he|she|we|i|my|no|up|for|was)$/i;

function autoWordChunks(text: string): string[] {
  const raw = String(text || '').split(/\s+/).filter(Boolean);
  const out: string[] = [];
  for (let i = 0; i < raw.length; i++) {
    const w = raw[i];
    const n = raw[i + 1];
    const bare = w.replace(/[^A-Za-z']/g, '');
    if (n && SHORT_WORDS.test(bare) && !/[,.!?;:]$/.test(w) && (w + n).length <= 6) {
      out.push(`${w} ${n}`);
      i++;
    } else {
      out.push(w);
    }
  }
  return out;
}

function tightenChunks(rawChunks: string[]): string[] {
  const out: string[] = [];
  rawChunks.forEach((chunk) => {
    const parts = chunk.split(/\s+/).filter(Boolean);
    if (parts.length <= 2) {
      if (parts.length) out.push(parts.join(' '));
      return;
    }
    for (let i = 0; i < parts.length; i += 2) {
      out.push(parts.slice(i, i + 2).join(' '));
    }
  });
  return out;
}

export function buildCaptionsFromTiming(
  script: ScriptData,
  timedLines: TimedLine[],
  words: TimedWord[],
  totalDuration: number
): CaptionEvent[] {
  const caps: CaptionEvent[] = [];
  const norm = (w: string) => String(w).toLowerCase().replace(/[^a-z0-9']+/g, '');
  const lines = script?.lines || [];

  lines.forEach((ln, i) => {
    const textWordsSet = new Set(
      String(ln.text || '')
        .split(/\s+/)
        .map((w) => norm(w))
        .filter(Boolean)
    );
    const useExplicitCaps = (() => {
      if (!ln.caps || /_/.test(ln.caps)) return false;
      const capTokens = ln.caps
        .split(/[\s|]+/)
        .map((w) => norm(w.replace(/\*/g, '')))
        .filter(Boolean);
      if (!capTokens.length) return false;
      const matched = capTokens.filter((w) => textWordsSet.has(w)).length;
      return matched / capTokens.length >= 0.4;
    })();
    const baseChunks = (useExplicitCaps ? ln.caps!.split('|') : autoWordChunks(ln.text))
      .map((s) => s.trim())
      .filter(Boolean);
    const chunks = tightenChunks(baseChunks);
    const ws = words.filter((w) => w.line === i);
    if (!ws.length || !chunks.length) return;

    const isClimaxLine = /\b(zero|0|000,000|hit zero|nine,\s*eight|three,\s*two|one\s+step|step\s+one|seconds\s+left|countdown)\b/i.test(
      ln.text || ''
    );
    const counts = chunks.map((c) => c.split(/\s+/).length);
    const totalCount = counts.reduce((a, b) => a + b, 0) || 1;
    const mapped: Array<{ c: string; idx: number; cnt: number }> = [];
    let acc = 0;
    let from = 0;

    chunks.forEach((c, j) => {
      const first = norm(c.split(/\s+/)[0].replace(/\*/g, ''));
      const remainingAfter = chunks.length - 1 - j;
      const allowLast = remainingAfter === 0 || from >= ws.length - 2;
      let idx =
        j === 0
          ? 0
          : ws.findIndex(
              (w, k) =>
                k > from &&
                (allowLast || k < ws.length - 1) &&
                Boolean(first) &&
                (norm(w.w) === first || (first.length > 2 && norm(w.w).startsWith(first)))
            );
      if (idx < 0) {
        const nextIdx = from < ws.length - 1 ? from + 1 : ws.length - 1;
        idx = Math.min(ws.length - 1, Math.max(nextIdx, Math.round((acc * ws.length) / totalCount)));
      }
      acc += counts[j];
      from = idx;
      mapped.push({ c, idx, cnt: counts[j] || 1 });
    });

    const lineEnd =
      timedLines[i] && typeof timedLines[i].end === 'number'
        ? timedLines[i].end
        : ws[ws.length - 1].e || ws[0].s + 0.5;
    const nextLineStart =
      timedLines[i + 1] && typeof timedLines[i + 1].start === 'number'
        ? timedLines[i + 1].start - 0.04
        : null;

    const makeCap = (chunk: string, s: number): CaptionEvent => ({
      line: i,
      s,
      e: s + 0.2,
      isClimaxLine,
      words: chunk.split(/\s+/).map((w) => ({
        txt: w.replace(/\*/g, ''),
        hi: w.includes('*'),
      })),
    });

    for (let a = 0; a < mapped.length; ) {
      let b = a;
      while (b + 1 < mapped.length && mapped[b + 1].idx === mapped[a].idx) b++;
      const tok = ws[mapped[a].idx] || ws[ws.length - 1];
      const t0 = Math.max(0, tok.s - 0.04);
      if (a === b) {
        caps.push(makeCap(mapped[a].c, t0));
      } else {
        const runLen = b - a + 1;
        const nextTok = b + 1 < mapped.length ? ws[mapped[b + 1].idx] : null;
        let t1: number;
        if (nextTok) {
          t1 = Math.max(t0 + 0.06 * runLen, nextTok.s - 0.04);
        } else {
          const tailEnd = Math.max(ws[ws.length - 1].e || 0, lineEnd, t0 + 0.14 * runLen);
          t1 =
            nextLineStart !== null && nextLineStart > t0 + 0.02 * runLen
              ? Math.min(tailEnd, nextLineStart)
              : tailEnd;
        }
        const totalW = mapped.slice(a, b + 1).reduce((sum, item) => sum + item.cnt, 0) || runLen;
        let usedW = 0;
        for (let m = a; m <= b; m++) {
          const s = t0 + (t1 - t0) * (usedW / totalW);
          usedW += mapped[m].cnt;
          caps.push(makeCap(mapped[m].c, s));
        }
      }
      a = b + 1;
    }
  });

  caps.forEach((c, k) => {
    const next = caps[k + 1];
    const lineEnd = (timedLines[c.line] && timedLines[c.line].end) || totalDuration;
    const rawE = next
      ? next.s - lineEnd > 0.65 && next.line !== c.line
        ? lineEnd + 0.28
        : next.s
      : totalDuration;
    c.e = Math.max(c.s + 0.02, rawE);
  });

  return caps;
}
