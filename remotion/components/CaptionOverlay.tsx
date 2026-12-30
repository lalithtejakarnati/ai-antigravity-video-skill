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
    elapsed < 0.07
      ? interpolate(elapsed, [0, 0.07], [0.88, 1.05], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : elapsed < 0.13
        ? interpolate(elapsed, [0.07, 0.13], [1.05, 1.0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        : 1.0;

  // Responsive punchy lower-third typography (clean bold text with heavy ink outline, no boxed pills)
  const maxWidthPx = Math.round(width * 0.86);
  const layoutMaxWidthPx = Math.floor(maxWidthPx / 1.05);
  const baseFontSize = isWide ? 72 : 84;
  const fullText = active.words.map((w) => w.txt).join(' ');
  const longestWordLen = active.words.reduce((mx, w) => Math.max(mx, w.txt.length), 1);
  const estimatedWidth = Math.max(
    1,
    fullText.length * baseFontSize * 0.64,
    longestWordLen * baseFontSize * 0.72
  );
  const fitScale = Math.min(1, layoutMaxWidthPx / estimatedWidth);
  const fontSize = Math.max(34, Math.round(baseFontSize * fitScale));
  const strokePx = Math.max(8, Math.round(fontSize * 0.22));
  const bottomSafePx = isWide ? Math.round(height * 0.09) : Math.round(height * 0.235);

  // Speaker color coding (clean visual speaker distinction without dark floating pills)
  const activeLine = script?.lines?.[active.line];
  const rawSpeakerId = String(activeLine?.character_id || activeLine?.speaker || '').trim();
  const speakerLow = rawSpeakerId.toLowerCase();
  const lineType = String(activeLine?.line_type || '').trim().toLowerCase();
  const isNarrator = !speakerLow || speakerLow === 'narrator' || lineType === 'narration';

  let baseWordColor = '#FFFFFF';
  if (!isNarrator) {
    const resolvedBible = storyBible ?? script?.story_bible ?? null;
    const resolvedChannel = channelId ?? script?.channel;
    const app = resolveCharacterAppearance(rawSpeakerId, resolvedBible, resolvedChannel);
    const roleLow = String(app.role || '').toLowerCase();
    if (
      roleLow.includes('antagonist') ||
      speakerLow === 'caleb' ||
      speakerLow === 'todd' ||
      speakerLow === 'demon' ||
      speakerLow === 'hunter'
    ) {
      baseWordColor = '#F87171';
    } else if (roleLow.includes('mentor') || speakerLow === 'marta' || speakerLow === 'nora') {
      baseWordColor = '#7DD3FC';
    } else if (roleLow.includes('protagonist') || speakerLow === 'leo' || speakerLow === 'kai') {
      baseWordColor = '#FFFFFF';
    } else {
      baseWordColor = '#FACC15';
    }
  }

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
        pointerEvents: 'none',
        paddingLeft: Math.round(width * 0.07),
        paddingRight: Math.round(width * 0.07),
        boxSizing: 'border-box',
      }}
    >
      <div
        style={{
          maxWidth: `${layoutMaxWidthPx}px`,
          width: '100%',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          columnGap: `${Math.round(fontSize * 0.26)}px`,
          rowGap: `${Math.round(fontSize * 0.12)}px`,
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
            : w.hi && baseWordColor === '#FFFFFF'
              ? theme.captionAccent
              : baseWordColor;

          return (
            <span
              key={`${active.line}_${idx}_${w.txt}`}
              style={{
                fontFamily:
                  '"Montserrat", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
                fontWeight: 900,
                fontSize: `${fontSize}px`,
                lineHeight: 1.06,
                color: textColor,
                textAlign: 'center',
                maxWidth: '100%',
                overflowWrap: 'break-word',
                wordBreak: 'break-word',
                WebkitTextStroke: `${strokePx}px #0F172A`,
                paintOrder: 'stroke fill',
                textShadow: '0 6px 14px rgba(10, 12, 18, 0.80)',
                letterSpacing: '-0.015em',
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
