import React, { useMemo } from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import {
  BlockStoryProps,
  resolveChannelTheme,
  resolveEmotion,
} from '../types';
import { ThreeWorldScene } from '../three/ThreeWorldScene';

function pickHeroLineIndex(props: BlockStoryProps): number {
  const lines = props.script?.lines || [];
  if (lines.length === 0) return 0;

  if (typeof props.thumbnailFrame === 'number' && props.thumbnailFrame >= 0) {
    return Math.min(lines.length - 1, Math.floor(props.thumbnailFrame));
  }

  // Prefer high-expression dramatic beats for key art
  const priority = ['twist', 'scared', 'triumph', 'hook', 'determined', 'smug'];
  let bestIdx = 0;
  let bestScore = -1;
  lines.forEach((ln, idx) => {
    const emo = resolveEmotion(ln, idx, lines.length);
    const rank = priority.indexOf(emo);
    const tensionBonus = typeof ln.tension === 'number' ? ln.tension * 2 : 0;
    const score = (rank >= 0 ? priority.length - rank : 0) + tensionBonus;
    if (score > bestScore) {
      bestScore = score;
      bestIdx = idx;
    }
  });
  return bestIdx;
}

export const ThumbnailStill: React.FC<BlockStoryProps> = (props) => {
  const { width, height } = useVideoConfig();
  const isWide = width > height;
  const effectiveChannel = props.channelId || props.script?.channel || 'backpage';
  const theme = useMemo(() => resolveChannelTheme(effectiveChannel), [effectiveChannel]);
  const heroLineIdx = useMemo(() => pickHeroLineIndex(props), [props]);

  const epNum =
    typeof props.seriesEpisode === 'number' && props.seriesEpisode > 0
      ? props.seriesEpisode
      : typeof props.script?.episode === 'number' && props.script.episode > 0
        ? props.script.episode
        : null;

  const epLabel = epNum !== null ? `EP ${epNum < 10 ? `0${epNum}` : epNum}` : null;
  const titleHook = String(props.thumbnailTitle || '').trim();

  const badgeFont = isWide ? 30 : 34;
  const badgePadX = isWide ? 22 : 26;
  const badgePadY = isWide ? 12 : 14;
  const margin = isWide ? 36 : 44;

  const hookFont = isWide ? 54 : 62;

  return (
    <AbsoluteFill>
      <ThreeWorldScene
        {...props}
        aspect={isWide ? '16:9' : '9:16'}
        showCaptions={false}
        overrideLineIndex={heroLineIdx}
        thumbnailHeroFraming={true}
      />

      {/* Subtle Episode Badge (Top-Right) when part of a series */}
      {epLabel ? (
        <div
          style={{
            position: 'absolute',
            top: margin,
            right: margin,
            display: 'flex',
            alignItems: 'center',
            gap: 12,
            backgroundColor: 'rgba(20, 24, 32, 0.92)',
            border: `3px solid ${theme.accent}`,
            borderRadius: 16,
            padding: `${badgePadY}px ${badgePadX}px`,
            boxShadow: '0 8px 20px rgba(0, 0, 0, 0.35)',
          }}
        >
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: theme.accent,
              display: 'inline-block',
            }}
          />
          <span
            style={{
              fontFamily:
                'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
              fontWeight: 900,
              fontSize: badgeFont,
              color: '#FFFFFF',
              letterSpacing: '0.03em',
            }}
          >
            {epLabel}
          </span>
        </div>
      ) : null}

      {/* Crisp Optional Title Hook (high-contrast gradient scrim for mobile + desktop CTR) */}
      {titleHook ? (
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 0,
            paddingTop: isWide ? 72 : 120,
            paddingBottom: isWide ? margin : Math.round(height * 0.11),
            paddingLeft: margin,
            paddingRight: margin,
            background:
              'linear-gradient(180deg, rgba(15, 23, 42, 0) 0%, rgba(15, 23, 42, 0.78) 100%)',
            display: 'flex',
            justifyContent: isWide ? 'flex-start' : 'center',
          }}
        >
          <div
            style={{
              maxWidth: isWide ? '78%' : '94%',
              backgroundColor: 'rgba(18, 22, 30, 0.92)',
              borderLeft: `9px solid ${theme.accent}`,
              borderRadius: 16,
              padding: isWide ? '18px 28px' : '20px 30px',
              boxShadow: '0 14px 34px rgba(0, 0, 0, 0.48)',
            }}
          >
            <span
              style={{
                fontFamily:
                  'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
                fontWeight: 900,
                fontSize: hookFont,
                lineHeight: 1.08,
                color: '#FFFFFF',
                textShadow: '0 3px 10px rgba(0, 0, 0, 0.65)',
                letterSpacing: '-0.02em',
              }}
            >
              {titleHook}
            </span>
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
