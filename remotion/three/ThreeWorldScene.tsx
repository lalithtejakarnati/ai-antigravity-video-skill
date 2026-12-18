import React, { useLayoutEffect, useMemo } from 'react';
import '@react-three/fiber';
import { useFrame, useThree } from '@react-three/fiber';
import { ThreeCanvas } from '@remotion/three';
import { AbsoluteFill, Audio, useCurrentFrame, useVideoConfig } from 'remotion';
import * as THREE from 'three';
import {
  BlockStoryProps,
  EmotionType,
  PropType,
  SettingId,
  ShotType,
  clamp,
  easeOutCubic,
  getMouthOpenAmount,
  lerp,
  resolveChannelTheme,
  resolveCharacterAppearance,
  resolveEmotion,
  resolveSetting,
  resolveShotType,
  resolveTimelineLines,
} from '../types';
import { CaptionOverlay } from '../components/CaptionOverlay';
import { CastRig, PoseHint } from './CastRig';
import { Environments } from './Environments';

export type ThreeWorldSceneProps = BlockStoryProps & {
  overrideLineIndex?: number;
  thumbnailHeroFraming?: boolean;
};

type CameraRigProps = {
  position: [number, number, number];
  lookAt: [number, number, number];
  fov: number;
  tiltZ: number;
};

const CameraRig: React.FC<CameraRigProps> = ({ position, lookAt, fov, tiltZ }) => {
  const camera = useThree((s) => s.camera);

  const applyCamera = () => {
    if (camera instanceof THREE.PerspectiveCamera) {
      if (Math.abs(camera.fov - fov) > 0.01) {
        camera.fov = fov;
        camera.updateProjectionMatrix();
      }
    }
    camera.position.set(position[0], position[1], position[2]);
    camera.lookAt(lookAt[0], lookAt[1], lookAt[2]);
    if (tiltZ !== 0) {
      camera.rotateZ(tiltZ);
    }
  };

  useLayoutEffect(() => {
    applyCamera();
  });

  useFrame(() => {
    applyCamera();
  });

  return null;
};

function inferPoseHint(text: string, emotion: EmotionType, setting: SettingId): PoseHint {
  const t = text.toLowerCase();
  if (setting === 'bus_interior') return 'sit';
  if (setting === 'classroom_warm' && /\b(desk|sit|sitting|seated|class|quiz)\b/.test(t)) return 'sit';
  if (/\b(run|running|sprint|chase|flee|escape|race)\b/.test(t)) return 'run';
  if (/\b(walk|walking|step|stroll|arrives?|enters?)\b/.test(t)) return 'walk';
  if (emotion === 'triumph' || /\b(win|won|celebrate|cheer|jackpot|saved)\b/.test(t)) return 'celebrate';
  if (emotion === 'scared' || /\b(panic|alarm|siren|shock)\b/.test(t)) return 'panic';
  return 'idle';
}

function inferProp(text: string, fallbackProp?: PropType): PropType {
  const t = text.toLowerCase();
  if (/\b(phone|app|screen|message|texted)\b/.test(t)) return 'phone';
  if (/\b(flashlight|torch|dark|power)\b/.test(t)) return 'flashlight';
  if (/\b(money|cash|dollar|hundred|million|price|paid)\b/.test(t)) return 'money';
  if (/\b(key|lock|unlock)\b/.test(t)) return 'key';
  if (/\b(notebook|notes|homework|plan|journal)\b/.test(t)) return 'notebook';
  if (/\b(coffee|mug|cup|tea)\b/.test(t)) return 'coffee';
  return fallbackProp || '';
}

function getLightProfile(setting: SettingId, isDaylight: boolean) {
  if (setting === 'twilight_plaza') {
    return {
      keyColor: '#FDE2B8',
      keyIntensity: 2.15,
      keyPos: [7, 13, 8] as [number, number, number],
      skyColor: '#64748B',
      groundColor: '#1E293B',
      hemiIntensity: 1.0,
      rimColor: '#E5A93C',
      rimIntensity: 0.78,
      exposure: 1.06,
    };
  }
  if (setting === 'lab_studio') {
    return {
      keyColor: '#FFFFFF',
      keyIntensity: 2.65,
      keyPos: [6, 12, 9] as [number, number, number],
      skyColor: '#EFF6FF',
      groundColor: '#94A3B8',
      hemiIntensity: 1.25,
      rimColor: '#93C5FD',
      rimIntensity: 0.65,
      exposure: 1.08,
    };
  }
  if (setting === 'classroom_warm' || setting === 'home_living') {
    return {
      keyColor: '#FFF4DE',
      keyIntensity: 2.45,
      keyPos: [-5, 10, 7] as [number, number, number],
      skyColor: isDaylight ? '#E0F2FE' : '#FEF3C7',
      groundColor: '#78350F',
      hemiIntensity: 1.15,
      rimColor: '#BAE6FD',
      rimIntensity: 0.62,
      exposure: 1.06,
    };
  }
  return {
    keyColor: '#FFF7E0',
    keyIntensity: 2.8,
    keyPos: [9, 15, 10] as [number, number, number],
    skyColor: '#CFE9FF',
    groundColor: '#5B6B4F',
    hemiIntensity: 1.18,
    rimColor: '#BAE6FD',
    rimIntensity: 0.72,
    exposure: 1.08,
  };
}

export const ThreeWorldScene: React.FC<ThreeWorldSceneProps> = (props) => {
  const {
    script,
    timedLines: rawTimedLines,
    words = [],
    durationSeconds,
    channelId,
    aspect,
    audioSrc,
    storyBible: propBible,
    showCaptions = true,
    overrideLineIndex,
    thumbnailHeroFraming = false,
  } = props;

  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isWide = aspect ? aspect === '16:9' : width > height;
  const timeSec = frame / Math.max(1, fps);

  const effectiveChannel = channelId || script?.channel || 'backpage';
  const theme = useMemo(() => resolveChannelTheme(effectiveChannel), [effectiveChannel]);
  const storyBible = propBible ?? script?.story_bible ?? null;

  const timedLines = useMemo(
    () => resolveTimelineLines(script, rawTimedLines),
    [script, rawTimedLines]
  );

  const lines = script?.lines || [];
  let activeIdx = 0;
  if (typeof overrideLineIndex === 'number' && lines.length > 0) {
    activeIdx = clamp(Math.floor(overrideLineIndex), 0, lines.length - 1);
  } else {
    for (let i = 0; i < timedLines.length; i++) {
      if (timeSec >= timedLines[i].start - 0.05) {
        activeIdx = i;
      } else {
        break;
      }
    }
  }

  const activeLine = lines[activeIdx] || { text: '' };
  const activeTimed = timedLines[activeIdx] || {
    i: activeIdx,
    text: activeLine.text || '',
    start: 0,
    end: Math.max(1, durationSeconds),
  };
  const shotElapsed = thumbnailHeroFraming ? 0.45 : Math.max(0, timeSec - activeTimed.start);
  const shotDur = Math.max(0.5, activeTimed.end - activeTimed.start);
  const shotP = clamp(shotElapsed / shotDur, 0, 1);

  const setting: SettingId = resolveSetting(activeLine, effectiveChannel, storyBible);
  const emotion: EmotionType = resolveEmotion(
    activeLine,
    activeIdx,
    lines.length,
    activeTimed.expr
  );
  const tension =
    typeof activeLine.tension === 'number'
      ? clamp(activeLine.tension, 0, 1)
      : emotion === 'scared' || emotion === 'twist'
        ? 0.85
        : emotion === 'tense'
          ? 0.6
          : 0.25;

  // Resolve visible cast members deterministically
  const defaultLead = theme.isDaylight ? 'kai_sim' : 'leo';
  const rawSpeaker = activeLine.speaker ? String(activeLine.speaker).trim() : '';
  const speakerIsNarrator = rawSpeaker.toLowerCase() === 'narrator';
  const rawCast =
    activeLine.cast && activeLine.cast.length > 0
      ? activeLine.cast
      : rawSpeaker && !speakerIsNarrator
        ? [rawSpeaker]
        : [defaultLead];

  const visibleIds = rawCast.slice(0, 3);
  const castAppearances = visibleIds.map((id) =>
    resolveCharacterAppearance(id, storyBible, effectiveChannel)
  );

  const shotType: ShotType = thumbnailHeroFraming
    ? 'hero_pose'
    : resolveShotType(activeLine, activeIdx, emotion, castAppearances.length);

  // Real phoneme / word-window lip-sync (0 during pauses!)
  const mouth = getMouthOpenAmount(words, timeSec, activeIdx);
  const activeSpeakerId = rawSpeaker
    ? speakerIsNarrator
      ? ''
      : rawSpeaker.toLowerCase()
    : (castAppearances[0]?.id || '').toLowerCase();

  const poseHint = inferPoseHint(activeLine.text || '', emotion, setting);
  const heldProp = inferProp(activeLine.text || '', castAppearances[0]?.prop);

  // Stage positions for cast members
  const stagedCast = castAppearances.map((app, idx) => {
    const isPrimary = idx === 0;
    const isSpeaker =
      !thumbnailHeroFraming && activeSpeakerId !== '' && app.id.toLowerCase() === activeSpeakerId;

    let pos: [number, number, number] = [0, 0, 0.4];
    let rotY = 0;

    if (setting === 'bus_interior') {
      pos = [idx === 0 ? -0.95 : 0.95, 0.1, -1.35 - Math.floor(idx / 2) * 2.4];
      rotY = idx === 0 ? 0.35 : -0.35;
    } else if (setting === 'classroom_warm' && poseHint === 'sit') {
      pos = [idx === 0 ? 0 : idx === 1 ? -2.4 : 2.4, 0.32, -1.9];
      rotY = 0.18;
    } else if (shotType === 'over_shoulder' && castAppearances.length >= 2) {
      if (idx === 0) {
        pos = [isWide ? 0.65 : 0.42, 0, -0.35];
        rotY = -0.32;
      } else {
        pos = [isWide ? -0.95 : -0.68, 0, 1.35];
        rotY = Math.PI - 0.35;
      }
    } else if (castAppearances.length === 1) {
      const walkZ = poseHint === 'run' || poseHint === 'walk' ? lerp(1.6, -1.8, shotP) : 0.4;
      pos = [0, 0, walkZ];
      rotY = isPrimary ? Math.sin(timeSec * 0.7) * 0.12 : 0;
    } else {
      const spread = isWide ? 1.45 : 1.02;
      const offset = idx === 0 ? -spread * 0.52 : idx === 1 ? spread * 0.52 : 0;
      pos = [offset, 0, idx === 2 ? -0.9 : 0.4];
      rotY = idx === 0 ? 0.28 : idx === 1 ? -0.28 : 0;
    }

    const listenerEmotion: EmotionType =
      emotion === 'scared' || emotion === 'twist'
        ? 'scared'
        : emotion === 'triumph' || emotion === 'happy'
          ? 'happy'
          : 'curious';

    return {
      app,
      pos,
      rotY,
      isSpeaker,
      charEmotion: isPrimary || isSpeaker ? emotion : listenerEmotion,
      charPose: isPrimary ? poseHint : setting === 'bus_interior' ? ('sit' as PoseHint) : ('idle' as PoseHint),
      charProp: isPrimary ? heldProp : ('' as PropType),
    };
  });

  // Cinematography adapted cleanly for 16:9 widescreen vs 9:16 vertical safe framing
  const heroPos = stagedCast[0]?.pos || [0, 0, 0.4];
  const baseFov = isWide ? 42 : 50;
  let camPos: [number, number, number] = [0, 1.65, isWide ? 5.8 : 6.8];
  let camLook: [number, number, number] = [0, isWide ? 1.18 : 1.02, heroPos[2]];
  let fov = baseFov;
  let tiltZ = 0;

  if (thumbnailHeroFraming) {
    camPos = [heroPos[0] + (isWide ? 0.55 : 0.22), 1.38, heroPos[2] + (isWide ? 3.85 : 4.45)];
    camLook = [heroPos[0] + (isWide ? 0.25 : 0), 1.16, heroPos[2]];
    fov = isWide ? 40 : 48;
    tiltZ = 0.04;
  } else if (shotType === 'establishing') {
    const panX = lerp(isWide ? -1.1 : -0.55, isWide ? 0.55 : 0.35, easeOutCubic(shotP));
    camPos = [heroPos[0] + panX, lerp(2.25, 1.62, easeOutCubic(shotP)), heroPos[2] + (isWide ? 6.6 : 7.6)];
    camLook = [0, isWide ? 1.2 : 1.05, heroPos[2] - 0.5];
  } else if (shotType === 'closeup') {
    const jitter = tension > 0.7 ? Math.sin(timeSec * 24) * 0.03 * tension : 0;
    camPos = [heroPos[0] + (isWide ? 0.25 : 0.14) + jitter, heroPos[1] + 1.62, heroPos[2] + (isWide ? 3.1 : 3.85)];
    camLook = [heroPos[0], heroPos[1] + 1.42, heroPos[2]];
    fov = isWide ? 38 : 46;
  } else if (shotType === 'two_shot') {
    camPos = [0, 1.62, isWide ? 5.6 : 6.65];
    camLook = [0, isWide ? 1.18 : 1.0, 0.35];
  } else if (shotType === 'over_shoulder') {
    camPos = [isWide ? -1.45 : -1.05, 1.72, isWide ? 3.45 : 3.85];
    camLook = [heroPos[0] * 0.5, 1.28, heroPos[2] - 0.2];
  } else if (shotType === 'hero_pose') {
    camPos = [heroPos[0] + (isWide ? 0.65 : 0.42), 0.95, heroPos[2] + (isWide ? 4.3 : 5.15)];
    camLook = [heroPos[0], 1.38, heroPos[2]];
    fov = isWide ? 40 : 48;
  } else {
    // medium
    const orbit = Math.sin(shotP * 0.8 - 0.4) * (isWide ? 0.6 : 0.35);
    camPos = [heroPos[0] + orbit, 1.62, heroPos[2] + (isWide ? 4.9 : 5.95)];
    camLook = [heroPos[0], isWide ? 1.18 : 1.02, heroPos[2]];
  }

  // Subtle Dutch tilt on tense / twist / scared climaxes
  if (!thumbnailHeroFraming && (emotion === 'twist' || emotion === 'scared' || tension >= 0.72)) {
    const dirSign = activeIdx % 2 === 0 ? 1 : -1;
    tiltZ = lerp(0, dirSign * 0.11 * tension, easeOutCubic(clamp(shotElapsed / 0.18, 0, 1)));
  }

  const lights = getLightProfile(setting, theme.isDaylight);

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg }}>
      {audioSrc && !thumbnailHeroFraming ? <Audio src={audioSrc} /> : null}

      <ThreeCanvas
        width={width}
        height={height}
        dpr={1}
        shadows="soft"
        gl={{
          antialias: true,
          preserveDrawingBuffer: true,
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: lights.exposure,
          powerPreference: 'high-performance',
        }}
        camera={{
          fov,
          near: 0.1,
          far: 320,
          position: camPos,
        }}
      >
        <CameraRig position={camPos} lookAt={camLook} fov={fov} tiltZ={tiltZ} />

        {/* Natural Key + Sky Hemisphere + Subtle Rim Lighting (Zero Neon) */}
        <directionalLight
          color={lights.keyColor}
          intensity={lights.keyIntensity}
          position={lights.keyPos}
          castShadow
          shadow-mapSize={[1024, 1024]}
          shadow-bias={-0.0004}
          shadow-normalBias={0.02}
          shadow-camera-left={-12}
          shadow-camera-right={12}
          shadow-camera-top={12}
          shadow-camera-bottom={-12}
          shadow-camera-near={0.5}
          shadow-camera-far={45}
        />
        <hemisphereLight
          args={[lights.skyColor, lights.groundColor, lights.hemiIntensity]}
        />
        <directionalLight
          color={lights.rimColor}
          intensity={lights.rimIntensity}
          position={[-8, 6, -9]}
        />

        <Environments
          setting={setting}
          theme={theme}
          timeSec={timeSec}
          tension={tension}
        />

        {stagedCast.map((item) => (
          <CastRig
            key={item.app.id}
            appearance={item.app}
            emotion={item.charEmotion}
            tension={tension}
            mouthOpen={item.isSpeaker ? mouth.open : 0}
            mouthWide={item.isSpeaker ? mouth.wide : 0}
            timeSec={timeSec}
            shotElapsed={shotElapsed}
            position={item.pos}
            rotationY={item.rotY}
            poseHint={item.charPose}
            heldProp={item.charProp}
          />
        ))}
      </ThreeCanvas>

      {showCaptions ? (
        <CaptionOverlay
          script={script}
          timedLines={timedLines}
          words={words}
          durationSeconds={durationSeconds}
          theme={theme}
        />
      ) : null}
    </AbsoluteFill>
  );
};
