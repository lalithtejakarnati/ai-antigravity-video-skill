import React, { useMemo } from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import {
  ChannelTheme,
  ScriptData,
  TimedLine,
  TimedWord,
  buildCaptionsFromTiming,
} from '../types';

export type CaptionOverlayProps = {
  script: ScriptData;
  timedLines: TimedLine[];
  words: TimedWord[];
  durationSeconds: number;
  theme: ChannelTheme;
};

const CRITICAL_ZERO_RE = /^(0|000000|zero)$/i;

export const CaptionOverlay: React.FC<CaptionOverlayProps> = ({
  script,
  timedLines,
  words,
  durationSeconds,
  theme,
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

  // Responsive typography + safe width calculation (max 84% frame width)
  const maxWidthPx = Math.round(width * 0.84);
  const baseFontSize = isWide ? 68 : 78;
  const fullText = active.words.map((w) => w.txt).join(' ');
  const estimatedWidth = Math.max(1, fullText.length) * baseFontSize * 0.62;
  const fitScale = Math.min(1, maxWidthPx / estimatedWidth);
  const fontSize = Math.max(34, Math.round(baseFontSize * fitScale));
  const strokePx = Math.max(8, Math.round(fontSize * 0.20));
  const bottomSafePx = isWide ? Math.round(height * 0.085) : Math.round(height * 0.165);

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: bottomSafePx,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        pointerEvents: 'none',
        paddingLeft: Math.round(width * 0.08),
        paddingRight: Math.round(width * 0.08),
      }}
    >
      <div
        style={{
          maxWidth: `${maxWidthPx}px`,
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'center',
          columnGap: `${Math.round(fontSize * 0.28)}px`,
          rowGap: `${Math.round(fontSize * 0.14)}px`,
          transform: `scale(${popScale.toFixed(4)})`,
          transformOrigin: 'center center',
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
                overflowWrap: 'break-word',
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
