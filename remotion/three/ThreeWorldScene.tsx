import React, { useEffect, useLayoutEffect, useMemo } from 'react';
import '@react-three/fiber';
import { useFrame, useThree } from '@react-three/fiber';
import { ThreeCanvas } from '@remotion/three';
import { AbsoluteFill, Audio, useCurrentFrame, useVideoConfig } from 'remotion';
import * as THREE from 'three';
import {
  BlockStoryProps,
  EmotionType,
  PropType,
  ScriptLine,
  SettingId,
  ShotType,
  StoryBible,
  clamp,
  easeInOutHermite,
  easeOutCubic,
  getMouthOpenAmount,
  lerp,
  normalizeProp,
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
import { createProceduralHDREnvTexture } from './ProceduralPBR';

const EnvironmentMapRig: React.FC<{ isDaylight: boolean; isTwilight: boolean }> = ({
  isDaylight,
  isTwilight,
}) => {
  const { gl, scene } = useThree();
  const envTex = useMemo(
    () => createProceduralHDREnvTexture(gl, isDaylight, isTwilight),
    [gl, isDaylight, isTwilight]
  );

  useEffect(() => {
    scene.environment = envTex;
    return () => {
      if (scene.environment === envTex) {
        scene.environment = null;
      }
      envTex.dispose();
    };
  }, [scene, envTex]);

  return null;
};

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

function inferProp(text: string, fallbackProp?: PropType | string): PropType {
  return normalizeProp(text) || normalizeProp(fallbackProp);
}

function getLightProfile(setting: SettingId, isDaylight: boolean) {
  if (setting === 'twilight_plaza') {
    return {
      keyColor: '#FDE2B8',
      keyIntensity: 2.25,
      keyPos: [7, 13, 8] as [number, number, number],
      fillColor: '#60A5FA', // Immersive twilight blue fill contrast against warm tungsten lights
      fillIntensity: 0.48,
      skyColor: '#1E3A8A',
      groundColor: '#1E293B',
      hemiIntensity: 1.05,
      rimColor: '#93C5FD',
      rimIntensity: 0.85,
      exposure: 1.08,
    };
  }
  if (setting === 'lab_studio') {
    return {
      keyColor: '#FFFFFF',
      keyIntensity: 2.65,
      keyPos: [6, 12, 9] as [number, number, number],
      fillColor: '#DBEAFE',
      fillIntensity: 0.42,
      skyColor: '#93C5FD',
      groundColor: '#64748B',
      hemiIntensity: 1.25,
      rimColor: '#60A5FA',
      rimIntensity: 0.72,
      exposure: 1.08,
    };
  }
  if (setting === 'classroom_warm' || setting === 'home_living') {
    return {
      keyColor: '#FFF4DE',
      keyIntensity: 2.5,
      keyPos: [-5, 10, 7] as [number, number, number],
      fillColor: '#DBEAFE',
      fillIntensity: 0.44,
      skyColor: isDaylight ? '#93C5FD' : '#60A5FA',
      groundColor: '#78350F',
      hemiIntensity: 1.15,
      rimColor: '#93C5FD',
      rimIntensity: 0.68,
      exposure: 1.06,
    };
  }
  return {
    keyColor: '#FFF7E0',
    keyIntensity: 2.85,
    keyPos: [9, 15, 10] as [number, number, number],
    fillColor: '#93C5FD', // Immersive sky blue cool shadow fill contrasting warm sunlight
    fillIntensity: 0.44,
    skyColor: '#3B82F6',
    groundColor: '#4B6B4F',
    hemiIntensity: 1.22,
    rimColor: '#93C5FD',
    rimIntensity: 0.78,
    exposure: 1.09,
  };
}

type ShotCameraState = {
  camPos: [number, number, number];
  camLook: [number, number, number];
  fov: number;
  tiltZ: number;
};

function computeRawShotState(
  line: ScriptLine,
  lineIdx: number,
  totalLines: number,
  timedExpr: string | undefined,
  shotElapsed: number,
  shotDur: number,
  timeSec: number,
  isWide: boolean,
  isDaylight: boolean,
  effectiveChannel: string,
  storyBible: StoryBible | null,
  thumbnailHeroFraming: boolean
) {
  const shotP = clamp(shotElapsed / Math.max(0.5, shotDur), 0, 1);
  const setting: SettingId = resolveSetting(line, effectiveChannel, storyBible);
  const emotion: EmotionType = resolveEmotion(line, lineIdx, totalLines, timedExpr);
  const tension =
    typeof line.tension === 'number'
      ? clamp(line.tension, 0, 1)
      : emotion === 'scared' || emotion === 'twist'
        ? 0.85
        : emotion === 'tense'
          ? 0.6
          : 0.25;

  const defaultLead = isDaylight ? 'kai_sim' : 'leo';
  const rawSpeaker = String(line.character_id || line.speaker || '').trim();
  const speakerIsNarrator =
    rawSpeaker.toLowerCase() === 'narrator' ||
    String(line.line_type || '').trim().toLowerCase() === 'narration';
  const rawCast =
    line.cast && line.cast.length > 0
      ? line.cast
      : rawSpeaker && !speakerIsNarrator
        ? [rawSpeaker]
        : [defaultLead];

  const visibleIds = rawCast.slice(0, 3);
  const castAppearances = visibleIds.map((id) =>
    resolveCharacterAppearance(id, storyBible, effectiveChannel)
  );

  const shotType: ShotType = thumbnailHeroFraming
    ? 'hero_pose'
    : resolveShotType(line, lineIdx, emotion, castAppearances.length);

  const activeSpeakerId = rawSpeaker
    ? speakerIsNarrator
      ? ''
      : rawSpeaker.toLowerCase()
    : (castAppearances[0]?.id || '').toLowerCase();

  const poseHint = inferPoseHint(line.text || '', emotion, setting);
  const heldProp = inferProp(line.text || '', castAppearances[0]?.prop);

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
      const walkZ =
        poseHint === 'run' || poseHint === 'walk'
          ? lerp(1.6, -1.8, easeInOutHermite(shotP))
          : 0.4;
      pos = [0, 0, walkZ];
      rotY = isPrimary ? Math.sin(timeSec * 0.7) * 0.12 : 0;
    } else if (castAppearances.length >= 3) {
      const spread = isWide ? 1.52 : 1.05;
      const offset = idx === 0 ? -spread * 0.95 : idx === 1 ? 0 : spread * 0.95;
      pos = [offset, 0, idx === 1 ? -0.35 : 0.35];
      rotY = idx === 0 ? 0.32 : idx === 2 ? -0.32 : 0;
    } else {
      const spread = isWide ? 1.48 : 1.04;
      const offset = idx === 0 ? -spread * 0.54 : spread * 0.54;
      pos = [offset, 0, 0.35];
      rotY = idx === 0 ? 0.28 : -0.28;
    }

    const listenerEmotion: EmotionType =
      emotion === 'scared' || emotion === 'twist'
        ? 'scared'
        : emotion === 'triumph' || emotion === 'happy'
          ? 'happy'
          : 'curious';

    const charProp = isSpeaker
      ? inferProp(line.text || '', app.prop)
      : isPrimary
        ? heldProp
        : ('' as PropType);

    return {
      app,
      pos,
      rotY,
      isSpeaker,
      charEmotion: isPrimary || isSpeaker ? emotion : listenerEmotion,
      charPose: isPrimary ? poseHint : setting === 'bus_interior' ? ('sit' as PoseHint) : ('idle' as PoseHint),
      charProp,
    };
  });

  const heroPos = stagedCast[0]?.pos || [0, 0, 0.4];
  const baseFov = isWide ? 42 : 50;
  let camPos: [number, number, number] = [0, 1.65, isWide ? 5.8 : 6.8];
  let camLook: [number, number, number] = [0, isWide ? 1.18 : 1.02, heroPos[2]];
  let fov = baseFov;
  let tiltZ = 0;

  const smoothP = easeInOutHermite(shotP);
  const cubicP = easeOutCubic(shotP);

  if (thumbnailHeroFraming) {
    camPos = [heroPos[0] + (isWide ? 0.42 : 0.18), 1.42, heroPos[2] + (isWide ? 3.55 : 4.15)];
    camLook = [heroPos[0] + (isWide ? 0.18 : 0), 1.24, heroPos[2]];
    fov = isWide ? 38 : 46;
    tiltZ = 0.045;
  } else if (shotType === 'establishing') {
    // Dynamic 0-2.5s scroll-stopping crane-in on lineIdx === 0; smooth pan on mid-story transitions
    const isOpeningHook = lineIdx === 0;
    const panX = isOpeningHook
      ? lerp(isWide ? -0.95 : -0.45, isWide ? 0.22 : 0.12, cubicP)
      : lerp(isWide ? -1.1 : -0.55, isWide ? 0.55 : 0.35, cubicP);
    const craneY = isOpeningHook ? lerp(2.05, 1.48, cubicP) : lerp(2.25, 1.62, cubicP);
    const craneZ = isOpeningHook
      ? heroPos[2] + lerp(isWide ? 6.2 : 7.0, isWide ? 4.4 : 5.1, cubicP)
      : heroPos[2] + (isWide ? 6.6 : 7.6);
    camPos = [heroPos[0] + panX, craneY, craneZ];
    camLook = [0, isWide ? 1.22 : 1.12, heroPos[2] - 0.35];
    if (isOpeningHook) {
      fov = lerp(baseFov + 4, baseFov - 2, cubicP);
    }
  } else if (shotType === 'closeup') {
    const sway =
      tension > 0.6
        ? Math.sin(timeSec * 3.4) * 0.016 * tension + Math.cos(timeSec * 2.1) * 0.011 * tension
        : 0;
    const pushZ = lerp(0.16, -0.14, cubicP);
    const sideSign = lineIdx % 2 === 0 ? 1 : -1;
    camPos = [
      heroPos[0] + sideSign * (isWide ? 0.22 : 0.12) + sway,
      heroPos[1] + 1.56,
      heroPos[2] + (isWide ? 2.25 : 2.55) + pushZ,
    ];
    camLook = [heroPos[0], heroPos[1] + 1.46, heroPos[2]];
    fov = isWide ? 34 : 40;
  } else if (shotType === 'two_shot') {
    const driftX = Math.sin((smoothP - 0.5) * 1.1) * (isWide ? 0.42 : 0.24);
    camPos = [driftX, 1.56, (isWide ? 4.8 : 5.5) - cubicP * 0.24];
    camLook = [0, isWide ? 1.24 : 1.12, 0.35];
  } else if (shotType === 'over_shoulder') {
    const driftX = lerp(0, isWide ? 0.22 : 0.15, smoothP);
    const side = lineIdx % 2 === 0 ? -1 : 1;
    camPos = [side * (isWide ? 1.32 : 0.96) + driftX, 1.66, (isWide ? 2.95 : 3.25) - cubicP * 0.18];
    camLook = [heroPos[0] * 0.45, 1.34, heroPos[2] - 0.2];
  } else if (shotType === 'hero_pose') {
    const arcX = lerp(isWide ? 0.65 : 0.42, isWide ? 0.42 : 0.26, smoothP);
    camPos = [heroPos[0] + arcX, lerp(0.84, 0.96, cubicP), heroPos[2] + (isWide ? 3.55 : 4.15) - cubicP * 0.28];
    camLook = [heroPos[0], 1.42, heroPos[2]];
    fov = isWide ? 38 : 44;
  } else {
    // medium
    const orbit = Math.sin(smoothP * 0.8 - 0.4) * (isWide ? 0.6 : 0.35);
    camPos = [heroPos[0] + orbit, 1.62, heroPos[2] + (isWide ? 4.9 : 5.95) - cubicP * 0.15];
    camLook = [heroPos[0], isWide ? 1.18 : 1.02, heroPos[2]];
  }

  // Smooth directional push-in on tension & subtle handheld breathing for realism
  if (!thumbnailHeroFraming && (emotion === 'twist' || emotion === 'scared' || tension >= 0.72)) {
    const dirSign = lineIdx % 2 === 0 ? 1 : -1;
    tiltZ = lerp(0, dirSign * 0.085 * tension, easeInOutHermite(clamp(shotElapsed / 0.28, 0, 1)));
  } else if (!thumbnailHeroFraming) {
    camPos[1] += Math.sin(timeSec * 1.45) * 0.015;
  }

  const camera: ShotCameraState = { camPos, camLook, fov, tiltZ };
  return { setting, emotion, tension, stagedCast, camera };
}

function blendCameraStates(a: ShotCameraState, b: ShotCameraState, t: number): ShotCameraState {
  const k = easeInOutHermite(t);
  return {
    camPos: [
      lerp(a.camPos[0], b.camPos[0], k),
      lerp(a.camPos[1], b.camPos[1], k),
      lerp(a.camPos[2], b.camPos[2], k),
    ],
    camLook: [
      lerp(a.camLook[0], b.camLook[0], k),
      lerp(a.camLook[1], b.camLook[1], k),
      lerp(a.camLook[2], b.camLook[2], k),
    ],
    fov: lerp(a.fov, b.fov, k),
    tiltZ: lerp(a.tiltZ, b.tiltZ, k),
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

  const currState = computeRawShotState(
    activeLine,
    activeIdx,
    lines.length,
    activeTimed.expr,
    shotElapsed,
    shotDur,
    timeSec,
    isWide,
    theme.isDaylight,
    effectiveChannel,
    storyBible,
    thumbnailHeroFraming
  );

  const { setting, tension, stagedCast } = currState;
  let finalCamera = currState.camera;

  // Smooth Hermite/cubic-out damping across shot transitions to eliminate snap discontinuities
  const transitionDur = Math.min(0.45, shotDur * 0.35);
  if (!thumbnailHeroFraming && activeIdx > 0 && shotElapsed < transitionDur) {
    const prevLine = lines[activeIdx - 1] || { text: '' };
    const prevTimed = timedLines[activeIdx - 1] || {
      i: activeIdx - 1,
      text: prevLine.text || '',
      start: 0,
      end: activeTimed.start,
    };
    const prevShotDur = Math.max(0.5, prevTimed.end - prevTimed.start);
    const prevShotElapsed = Math.max(0, timeSec - prevTimed.start);
    const prevState = computeRawShotState(
      prevLine,
      activeIdx - 1,
      lines.length,
      prevTimed.expr,
      prevShotElapsed,
      prevShotDur,
      timeSec,
      isWide,
      theme.isDaylight,
      effectiveChannel,
      storyBible,
      false
    );

    if (prevState.setting === setting) {
      const blendT = easeOutCubic(clamp(shotElapsed / transitionDur, 0, 1));
      finalCamera = blendCameraStates(prevState.camera, currState.camera, blendT);
    } else {
      // Setting cut: subtle cubic-out push-in settle so location changes feel crisp yet cushioned
      const cutDur = Math.min(0.24, shotDur * 0.25);
      if (shotElapsed < cutDur) {
        const cutT = easeOutCubic(clamp(shotElapsed / cutDur, 0, 1));
        const easedEntry: ShotCameraState = {
          camPos: [
            currState.camera.camPos[0],
            currState.camera.camPos[1] + 0.08,
            currState.camera.camPos[2] + 0.35,
          ],
          camLook: currState.camera.camLook,
          fov: currState.camera.fov + 1.6,
          tiltZ: currState.camera.tiltZ * 0.4,
        };
        finalCamera = blendCameraStates(easedEntry, currState.camera, cutT);
      }
    }
  }

  const { camPos, camLook, fov, tiltZ } = finalCamera;
  const mouth = getMouthOpenAmount(words, timeSec, activeIdx);
  const activeSpeakerItem = stagedCast.find((s) => s.isSpeaker);
  const lights = getLightProfile(setting, theme.isDaylight);

  // Analytical Camera/Subject Velocity Motion Blur + Climax B&W Impact Beat & Light Flicker
  const isTransitionBlur = !thumbnailHeroFraming && activeIdx > 0 && shotElapsed < 0.14;
  const hasRunner = stagedCast.some((s) => s.charPose === 'run');
  const motionBlurPx = isTransitionBlur
    ? Number((1.8 * (1 - shotElapsed / 0.14)).toFixed(2))
    : hasRunner && !thumbnailHeroFraming
      ? 0.45
      : 0;

  const isClimaxImpactWindow =
    !thumbnailHeroFraming &&
    (currState.emotion === 'twist' || tension >= 0.88) &&
    activeIdx >= Math.max(2, lines.length - 3) &&
    shotElapsed < 0.34;
  const isLightFlicker =
    !thumbnailHeroFraming &&
    currState.emotion === 'tense' &&
    tension >= 0.72 &&
    ((shotElapsed >= 0.06 && shotElapsed <= 0.14) || (shotElapsed >= 0.22 && shotElapsed <= 0.29));

  const filterParts: string[] = [];
  if (motionBlurPx > 0) filterParts.push(`blur(${motionBlurPx}px)`);
  if (isClimaxImpactWindow) filterParts.push('grayscale(100%) contrast(155%) brightness(1.12)');
  else if (isLightFlicker) filterParts.push('brightness(0.68) contrast(115%)');
  const canvasFilter = filterParts.length > 0 ? filterParts.join(' ') : undefined;

  const castTracks = useMemo(
    () =>
      stagedCast.map((item) => ({
        x: item.pos[0],
        z: item.pos[2],
        isMoving: item.charPose === 'walk' || item.charPose === 'run',
      })),
    [stagedCast]
  );

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg }}>
      {audioSrc && !thumbnailHeroFraming ? <Audio src={audioSrc} /> : null}

      <div
        style={{
          width: '100%',
          height: '100%',
          filter: canvasFilter,
          transform: isClimaxImpactWindow
            ? 'scale(1.035)'
            : motionBlurPx > 0.6
              ? 'scale(1.012)'
              : undefined,
        }}
      >
        <ThreeCanvas
          width={width}
          height={height}
          dpr={isWide && durationSeconds > 120 && !thumbnailHeroFraming ? 0.75 : 1}
          shadows
          gl={{
            antialias: !(isWide && durationSeconds > 120 && !thumbnailHeroFraming),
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
          <EnvironmentMapRig isDaylight={theme.isDaylight} isTwilight={setting === 'twilight_plaza'} />
          <CameraRig position={camPos} lookAt={camLook} fov={fov} tiltZ={tiltZ} />

          {/* HDR Key + Immersive Blue Sky Fill + Soft PCF Shadows + Rim Separation */}
          <directionalLight
            color={lights.keyColor}
            intensity={lights.keyIntensity}
            position={lights.keyPos}
            castShadow
            shadow-mapSize={[512, 512]}
            shadow-bias={-0.0005}
            shadow-normalBias={0.025}
            shadow-radius={2.2}
            shadow-camera-left={-12}
            shadow-camera-right={12}
            shadow-camera-top={12}
            shadow-camera-bottom={-12}
            shadow-camera-near={0.5}
            shadow-camera-far={45}
          />
          <directionalLight
            color={lights.fillColor}
            intensity={lights.fillIntensity}
            position={[-6, 4.2, 8]}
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
            castTracks={castTracks}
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
              isSpeaking={item.isSpeaker}
              speakerPosition={activeSpeakerItem ? activeSpeakerItem.pos : null}
              speakerMouthOpen={activeSpeakerItem ? mouth.open : 0}
            />
          ))}
        </ThreeCanvas>
      </div>

      {showCaptions ? (
        <CaptionOverlay
          script={script}
          timedLines={timedLines}
          words={words}
          durationSeconds={durationSeconds}
          theme={theme}
          storyBible={storyBible}
          channelId={effectiveChannel}
        />
      ) : null}
    </AbsoluteFill>
  );
};
