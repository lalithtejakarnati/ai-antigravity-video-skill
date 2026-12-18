import React from 'react';
import { CalculateMetadataFunction, Composition, Still } from 'remotion';
import { BlockStoryProps } from './types';
import { ThreeWorldScene } from './three/ThreeWorldScene';
import { ThumbnailStill } from './components/ThumbnailStill';

export const DEFAULT_FPS = 24;

export const DEFAULT_BLOCK_STORY_PROPS: BlockStoryProps = {
  channelId: 'backpage',
  aspect: '9:16',
  fps: DEFAULT_FPS,
  durationSeconds: 10,
  showCaptions: true,
  audioSrc: null,
  seriesEpisode: null,
  seriesTotal: null,
  thumbnailTitle: null,
  thumbnailFrame: null,
  storyBible: {
    title: 'In This Town',
    setting: 'daylight_town',
    characters: {
      leo: { id: 'leo', name: 'Leo', shirt: '#D94E41', pants: '#2B4C7E', hoodie: true },
      maya: { id: 'maya', name: 'Maya', shirt: '#7C3AED', pants: '#1E293B', lashes: true },
    },
  },
  script: {
    title: 'In This Town',
    channel: 'backpage',
    style: 'block-story',
    lines: [
      {
        text: 'In this town, nobody runs.',
        caps: 'Nobody *RUNS',
        emotion: 'hook',
        speaker: 'leo',
        cast: ['leo'],
        setting: 'daylight_town',
        shot: 'establishing',
        tension: 0.35,
      },
      {
        text: 'Maya checks the quiet street twice.',
        caps: 'QUIET *STREET',
        emotion: 'curious',
        speaker: 'maya',
        cast: ['maya', 'leo'],
        setting: 'daylight_town',
        shot: 'two_shot',
        tension: 0.45,
      },
      {
        text: 'Wait, the streetlights flicker before dusk.',
        caps: 'WAIT *FLICKER',
        emotion: 'twist',
        speaker: 'leo',
        cast: ['leo'],
        setting: 'twilight_plaza',
        shot: 'closeup',
        tension: 0.85,
      },
      {
        text: 'Because Leo holds the town key.',
        caps: 'TOWN *KEY',
        emotion: 'triumph',
        speaker: 'leo',
        cast: ['leo', 'maya'],
        setting: 'park_path',
        shot: 'hero_pose',
        tension: 0.25,
      },
    ],
  },
  timedLines: [
    { i: 0, text: 'In this town, nobody runs.', start: 0.2, end: 2.3 },
    { i: 1, text: 'Maya checks the quiet street twice.', start: 2.5, end: 4.8 },
    { i: 2, text: 'Wait, the streetlights flicker before dusk.', start: 5.0, end: 7.5 },
    { i: 3, text: 'Because Leo holds the town key.', start: 7.7, end: 9.8 },
  ],
  words: [
    { w: 'In', line: 0, s: 0.22, e: 0.40 },
    { w: 'this', line: 0, s: 0.42, e: 0.68 },
    { w: 'town,', line: 0, s: 0.70, e: 1.05 },
    { w: 'nobody', line: 0, s: 1.15, e: 1.65 },
    { w: 'runs.', line: 0, s: 1.70, e: 2.25 },
    { w: 'Maya', line: 1, s: 2.55, e: 2.95 },
    { w: 'checks', line: 1, s: 3.0, e: 3.35 },
    { w: 'the', line: 1, s: 3.38, e: 3.55 },
    { w: 'quiet', line: 1, s: 3.58, e: 3.98 },
    { w: 'street', line: 1, s: 4.02, e: 4.38 },
    { w: 'twice.', line: 1, s: 4.42, e: 4.78 },
    { w: 'Wait,', line: 2, s: 5.05, e: 5.42 },
    { w: 'the', line: 2, s: 5.48, e: 5.65 },
    { w: 'streetlights', line: 2, s: 5.68, e: 6.28 },
    { w: 'flicker', line: 2, s: 6.32, e: 6.75 },
    { w: 'before', line: 2, s: 6.78, e: 7.12 },
    { w: 'dusk.', line: 2, s: 7.15, e: 7.48 },
    { w: 'Because', line: 3, s: 7.75, e: 8.15 },
    { w: 'Leo', line: 3, s: 8.18, e: 8.50 },
    { w: 'holds', line: 3, s: 8.54, e: 8.88 },
    { w: 'the', line: 3, s: 8.90, e: 9.05 },
    { w: 'town', line: 3, s: 9.08, e: 9.40 },
    { w: 'key.', line: 3, s: 9.42, e: 9.78 },
  ],
};

function makeMetadataCalculator(
  width: number,
  height: number,
  aspect: '16:9' | '9:16'
): CalculateMetadataFunction<BlockStoryProps> {
  return ({ props }) => {
    const fps = Math.max(12, Math.min(60, Math.round(Number(props.fps) || DEFAULT_FPS)));
    const lastLineEnd =
      props.timedLines && props.timedLines.length > 0
        ? props.timedLines[props.timedLines.length - 1].end
        : 0;
    const durationSeconds = Math.max(0.5, Number(props.durationSeconds) || lastLineEnd || 10);
    return {
      width,
      height,
      fps,
      durationInFrames: Math.max(1, Math.round(durationSeconds * fps)),
      props: {
        ...props,
        aspect,
        fps,
        durationSeconds,
      },
    };
  };
}

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="BlockStoryLong"
        component={ThreeWorldScene}
        width={1920}
        height={1080}
        fps={DEFAULT_FPS}
        durationInFrames={DEFAULT_FPS * 10}
        defaultProps={{ ...DEFAULT_BLOCK_STORY_PROPS, aspect: '16:9' }}
        calculateMetadata={makeMetadataCalculator(1920, 1080, '16:9')}
      />
      <Composition
        id="BlockStoryShort"
        component={ThreeWorldScene}
        width={1080}
        height={1920}
        fps={DEFAULT_FPS}
        durationInFrames={DEFAULT_FPS * 10}
        defaultProps={{ ...DEFAULT_BLOCK_STORY_PROPS, aspect: '9:16' }}
        calculateMetadata={makeMetadataCalculator(1080, 1920, '9:16')}
      />
      <Still
        id="ThumbnailLong"
        component={ThumbnailStill}
        width={1280}
        height={720}
        defaultProps={{ ...DEFAULT_BLOCK_STORY_PROPS, aspect: '16:9', showCaptions: false }}
      />
      <Still
        id="ThumbnailShort"
        component={ThumbnailStill}
        width={1080}
        height={1920}
        defaultProps={{ ...DEFAULT_BLOCK_STORY_PROPS, aspect: '9:16', showCaptions: false }}
      />
    </>
  );
};
