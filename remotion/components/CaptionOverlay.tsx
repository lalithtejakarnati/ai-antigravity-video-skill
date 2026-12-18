import React, { useMemo } from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import {
  ChannelTheme,
  ScriptData,
  StoryBible,
  TimedLine,
  TimedWord,
  buildCaptionsFromTiming,
  resolveCharacterAppearance,
} from '../types';

export type CaptionOverlayProps = {
  script: ScriptData;
  timedLines: TimedLine[];
  words: TimedWord[];
  durationSeconds: number;
  theme: ChannelTheme;
  storyBible?: StoryBible | null;
  channelId?: string;
};

const CRITICAL_ZERO_RE = /^(0|000000|zero)$/i;

export const CaptionOverlay: React.FC<CaptionOverlayProps> = ({
  script,
  timedLines,
  words,
  durationSeconds,
  theme,
  storyBible,
  channelId,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const timeSec = frame / Math.max(1, fps);

  const captions = useMemo(
    () => buildCaptionsFromTiming(script, timedLines, words, durationSeconds),
    [script, timedLines, words, durationSeconds]
  );

  const active = captions.find((c) => timeSec >= c.s && timeSec < c.e);
  if (!active || active.words.length === 0) {
    return null;
  }

  const isWide = width > height;
  const elapsed = Math.max(0, timeSec - active.s);
  const popScale =
    elapsed < 0.08
      ? interpolate(elapsed, [0, 0.08], [0.84, 1.04], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : elapsed < 0.14
        ? interpolate(elapsed, [0.08, 0.14], [1.04, 1.0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        : 1.0;

  // Responsive typography + strict safe width clamping (max 84% frame width for 16:9 & 9:16)
  const maxWidthPx = Math.round(width * 0.84);
  const layoutMaxWidthPx = Math.floor(maxWidthPx / 1.04);
  const baseFontSize = isWide ? 68 : 78;
  const fullText = active.words.map((w) => w.txt).join(' ');
  const longestWordLen = active.words.reduce((mx, w) => Math.max(mx, w.txt.length), 1);
  const estimatedWidth = Math.max(
    1,
    fullText.length * baseFontSize * 0.66,
    longestWordLen * baseFontSize * 0.72
  );
  const fitScale = Math.min(1, layoutMaxWidthPx / estimatedWidth);
  const fontSize = Math.max(32, Math.round(baseFontSize * fitScale));
  const strokePx = Math.max(7, Math.round(fontSize * 0.20));
  const bottomSafePx = isWide ? Math.round(height * 0.085) : Math.round(height * 0.165);

  // Subtle speaker badge chip for non-narrator dialogue lines
  const activeLine = script?.lines?.[active.line];
  const rawSpeakerId = String(activeLine?.character_id || activeLine?.speaker || '').trim();
  const lineType = String(activeLine?.line_type || '').trim().toLowerCase();
  const isNarrator =
    !rawSpeakerId || rawSpeakerId.toLowerCase() === 'narrator' || lineType === 'narration';

  let speakerFirstName = '';
  let speakerAccentColor = theme.accent;
  if (!isNarrator) {
    const resolvedBible = storyBible ?? script?.story_bible ?? null;
    const resolvedChannel = channelId ?? script?.channel;
    const app = resolveCharacterAppearance(rawSpeakerId, resolvedBible, resolvedChannel);
    const rawDisplay = String(activeLine?.speaker_name || app.name || rawSpeakerId).trim();
    const tokens = rawDisplay.split(/\s+/).filter(Boolean);
    const TITLES = new Set(['old', 'councilman', 'director', 'dr.', 'dr', 'prof.', 'prof', 'elder', 'mr.', 'ms.', 'mrs.']);
    const picked =
      tokens.length > 1 && TITLES.has(tokens[0].toLowerCase()) ? tokens[1] : (tokens[0] || '');
    if (picked && picked.toLowerCase() !== 'narrator') {
      speakerFirstName = picked;
      speakerAccentColor = app.jacket || app.shirt || theme.accent;
    }
  }

  const badgeFontSize = Math.max(16, Math.round((isWide ? 24 : 26) * Math.max(0.82, fitScale)));
  const badgeDotSize = Math.max(8, Math.round(badgeFontSize * 0.44));
  const badgePadY = Math.max(4, Math.round(badgeFontSize * 0.26));
  const badgePadX = Math.max(10, Math.round(badgeFontSize * 0.62));

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: bottomSafePx,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-end',
        alignItems: 'center',
        gap: `${Math.round(fontSize * 0.16)}px`,
        pointerEvents: 'none',
        paddingLeft: Math.round(width * 0.08),
        paddingRight: Math.round(width * 0.08),
        boxSizing: 'border-box',
      }}
    >
      {speakerFirstName ? (
        <div
          style={{
            maxWidth: `${maxWidthPx}px`,
            display: 'inline-flex',
            alignItems: 'center',
            gap: `${Math.round(badgeFontSize * 0.4)}px`,
            backgroundColor: 'rgba(18, 22, 30, 0.78)',
            border: `1.5px solid ${speakerAccentColor}`,
            borderRadius: '999px',
            padding: `${badgePadY}px ${badgePadX}px`,
            boxShadow: '0 4px 12px rgba(10, 12, 18, 0.42)',
            boxSizing: 'border-box',
            overflow: 'hidden',
          }}
        >
          <span
            style={{
              width: `${badgeDotSize}px`,
              height: `${badgeDotSize}px`,
              borderRadius: '50%',
              backgroundColor: speakerAccentColor,
              flexShrink: 0,
            }}
          />
          <span
            style={{
              fontFamily:
                'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
              fontWeight: 800,
              fontSize: `${badgeFontSize}px`,
              lineHeight: 1.1,
              color: '#F8FAFC',
              letterSpacing: '0.04em',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {speakerFirstName}
          </span>
        </div>
      ) : null}

      <div
        style={{
          maxWidth: `${layoutMaxWidthPx}px`,
          width: '100%',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          columnGap: `${Math.round(fontSize * 0.28)}px`,
          rowGap: `${Math.round(fontSize * 0.14)}px`,
          transform: `scale(${popScale.toFixed(4)})`,
          transformOrigin: 'center center',
          boxSizing: 'border-box',
        }}
      >
        {active.words.map((w, idx) => {
          const bare = w.txt.replace(/[^A-Za-z0-9]/g, '');
          const isZero = w.hi && CRITICAL_ZERO_RE.test(bare);
          const textColor = isZero
            ? '#EF4444'
            : w.hi
              ? theme.captionAccent
              : '#FFFFFF';

          return (
            <span
              key={`${active.line}_${idx}_${w.txt}`}
              style={{
                fontFamily:
                  'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
                fontWeight: 900,
                fontSize: `${fontSize}px`,
                lineHeight: 1.08,
                color: textColor,
                textAlign: 'center',
                maxWidth: '100%',
                overflowWrap: 'break-word',
                wordBreak: 'break-word',
                WebkitTextStroke: `${strokePx}px #141820`,
                paintOrder: 'stroke fill',
                textShadow: '0 6px 14px rgba(10, 12, 18, 0.72)',
                letterSpacing: '-0.01em',
                textTransform: w.hi ? 'uppercase' : 'none',
              }}
            >
              {w.txt}
            </span>
          );
        })}
      </div>
    </div>
  );
};
