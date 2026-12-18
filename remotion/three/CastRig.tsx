import React, { useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import '@react-three/fiber';
import * as THREE from 'three';
import {
  CharacterAppearance,
  EmotionType,
  PropType,
  clamp,
  easeOutCubic,
  hashString,
  seededRandom,
} from '../types';

export type PoseHint = 'idle' | 'walk' | 'run' | 'sit' | 'celebrate' | 'panic' | 'point';

export type CastRigProps = {
  appearance: CharacterAppearance;
  emotion: EmotionType;
  tension?: number;
  mouthOpen?: number;
  mouthWide?: number;
  timeSec: number;
  shotElapsed: number;
  position?: [number, number, number];
  rotationY?: number;
  poseHint?: PoseHint;
  heldProp?: PropType;
  isSpeaking?: boolean;
  speakerPosition?: [number, number, number] | null;
  speakerMouthOpen?: number;
};

function shadeHex(hex: string, factor: number): string {
  const c = new THREE.Color(hex);
  c.multiplyScalar(factor);
  return `#${c.getHexString()}`;
}

function drawFabricShirtCanvas(appearance: CharacterAppearance): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const g = canvas.getContext('2d');
  if (!g) return canvas;

  const baseColor = appearance.jacket || appearance.shirt;
  g.fillStyle = baseColor;
  g.fillRect(0, 0, 256, 256);

  // Subtle deterministic cotton crease lines
  g.lineCap = 'round';
  for (let i = 0; i < 12; i++) {
    const y0 = 28 + seededRandom(i * 11 + 3) * 200;
    const x0 = 18 + seededRandom(i * 17 + 7) * 150;
    const dx = 40 + seededRandom(i * 23 + 13) * 56;
    const dy = (seededRandom(i * 29 + 19) - 0.5) * 24;
    g.strokeStyle = i % 2 === 0 ? 'rgba(0,0,0,0.12)' : 'rgba(255,255,255,0.10)';
    g.lineWidth = 3 + (i % 3);
    g.beginPath();
    g.moveTo(x0, y0);
    g.quadraticCurveTo(x0 + dx * 0.5, y0 + dy * 1.3, x0 + dx, y0 + dy);
    g.stroke();
  }

  // Crew collar & bottom hem rib
  g.fillStyle = 'rgba(0,0,0,0.16)';
  g.fillRect(0, 238, 256, 18);
  g.fillStyle = shadeHex(baseColor, 0.78);
  g.beginPath();
  g.ellipse(128, 8, 44, 20, 0, 0, Math.PI);
  g.fill();

  if (appearance.jacket) {
    // Inner shirt V-opening & tailored jacket seam
    g.fillStyle = appearance.shirt;
    g.beginPath();
    g.moveTo(96, 0);
    g.lineTo(160, 0);
    g.lineTo(136, 170);
    g.lineTo(120, 170);
    g.closePath();
    g.fill();

    g.strokeStyle = shadeHex(baseColor, 0.7);
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(96, 4);
    g.lineTo(118, 170);
    g.lineTo(118, 240);
    g.moveTo(160, 4);
    g.lineTo(138, 170);
    g.lineTo(138, 240);
    g.stroke();
  } else if (appearance.accessory === 'tie') {
    g.fillStyle = '#F8FAFC';
    g.beginPath();
    g.moveTo(92, 0);
    g.lineTo(164, 0);
    g.lineTo(128, 48);
    g.closePath();
    g.fill();
    g.fillStyle = appearance.trimCol || '#B83A4B';
    g.beginPath();
    g.moveTo(116, 14);
    g.lineTo(140, 14);
    g.lineTo(146, 175);
    g.lineTo(128, 202);
    g.lineTo(110, 175);
    g.closePath();
    g.fill();
  } else if (appearance.hoodie) {
    g.fillStyle = shadeHex(baseColor, 0.8);
    g.beginPath();
    g.roundRect(56, 158, 144, 64, 14);
    g.fill();
    g.strokeStyle = 'rgba(255,255,255,0.16)';
    g.lineWidth = 3;
    g.stroke();
    g.fillStyle = appearance.trimCol || 'rgba(255,255,255,0.65)';
    g.fillRect(112, 12, 4, 48);
    g.fillRect(140, 12, 4, 48);
  } else {
    // Clean pocket seam detail
    g.strokeStyle = shadeHex(baseColor, 0.72);
    g.lineWidth = 3;
    g.strokeRect(150, 62, 34, 38);
  }

  return canvas;
}

function drawSleeveCanvas(appearance: CharacterAppearance): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const g = canvas.getContext('2d');
  if (!g) return canvas;

  const baseColor = appearance.jacket || appearance.shirt;
  g.fillStyle = baseColor;
  g.fillRect(0, 0, 128, 128);

  g.lineCap = 'round';
  for (let i = 0; i < 6; i++) {
    const y0 = 18 + seededRandom(i * 13 + 5) * 86;
    g.strokeStyle = i % 2 === 0 ? 'rgba(0,0,0,0.11)' : 'rgba(255,255,255,0.09)';
    g.lineWidth = 2.5;
    g.beginPath();
    g.moveTo(14, y0);
    g.quadraticCurveTo(64, y0 + (i % 2 ? 6 : -6), 114, y0);
    g.stroke();
  }
  // Sleeve cuff band
  g.fillStyle = shadeHex(baseColor, 0.82);
  g.fillRect(0, 110, 128, 18);
  return canvas;
}

function drawPantsCanvas(appearance: CharacterAppearance): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const g = canvas.getContext('2d');
  if (!g) return canvas;

  g.fillStyle = appearance.pants;
  g.fillRect(0, 0, 128, 128);

  for (let i = 0; i < 6; i++) {
    g.strokeStyle = i % 2 === 0 ? 'rgba(0,0,0,0.16)' : 'rgba(255,255,255,0.07)';
    g.lineWidth = 3;
    g.beginPath();
    g.moveTo(14, 34 + i * 14);
    g.quadraticCurveTo(64, 38 + i * 14 + (i % 2 ? 4 : -4), 114, 34 + i * 14);
    g.stroke();
  }

  const stripeCol = appearance.trimCol || 'rgba(248,250,252,0.72)';
  g.fillStyle = stripeCol;
  g.fillRect(10, 0, 6, 128);
  g.fillRect(112, 0, 6, 128);
  g.fillStyle = 'rgba(0,0,0,0.22)';
  g.fillRect(0, 116, 128, 12);
  return canvas;
}

function computeSpringDampedBlink(timeSec: number, charId: string): number {
  const blinkOffset = (hashString(charId) % 23) * 0.13;
  const cycle = (timeSec + blinkOffset) % 3.2;
  const closeDur = 0.055;
  const holdDur = 0.02;
  const openDur = 0.145;
  if (cycle < closeDur) {
    return easeOutCubic(cycle / closeDur);
  }
  if (cycle < closeDur + holdDur) {
    return 1;
  }
  if (cycle < closeDur + holdDur + openDur) {
    const u = (cycle - closeDur - holdDur) / openDur;
    // Critically damped spring-style reopen envelope settling smoothly to 0
    return clamp(Math.exp(-5.2 * u) * (1 + 5.2 * u) * (1 - u), 0, 1);
  }
  return 0;
}

function paintFaceCanvas(
  canvas: HTMLCanvasElement,
  emotion: EmotionType,
  blinkAmount: number,
  mouthOpenQ: number,
  mouthWideQ: number,
  appearance: CharacterAppearance
): void {
  const g = canvas.getContext('2d');
  if (!g) return;

  g.clearRect(0, 0, 512, 512);
  g.save();
  g.scale(2, 2); // 256x256 logical space

  const ink = '#111827';
  const exL = 82;
  const exR = 174;
  const ey = 104;

  // Soft warm rosy cheeks on expressive friendly emotions
  if (emotion === 'happy' || emotion === 'triumph' || emotion === 'warm' || emotion === 'smug') {
    g.fillStyle =
      emotion === 'happy' || emotion === 'triumph'
        ? 'rgba(244, 114, 182, 0.50)'
        : 'rgba(244, 114, 182, 0.28)';
    g.beginPath();
    g.ellipse(46, 146, 20, 11, 0, 0, Math.PI * 2);
    g.fill();
    g.beginPath();
    g.ellipse(210, 146, 20, 11, 0, 0, Math.PI * 2);
    g.fill();
  }

  // Subtle sweat drop cue on scared/tense
  if (emotion === 'scared' || emotion === 'twist') {
    g.fillStyle = '#60A5FA';
    g.strokeStyle = ink;
    g.lineWidth = 4.5;
    g.beginPath();
    g.moveTo(222, 42);
    g.quadraticCurveTo(236, 70, 222, 84);
    g.quadraticCurveTo(208, 70, 222, 42);
    g.closePath();
    g.fill();
    g.stroke();
    g.fillStyle = '#EFF6FF';
    g.beginPath();
    g.arc(219, 68, 3.5, 0, Math.PI * 2);
    g.fill();
  }

  // Subtle tear sheen on sad
  if (emotion === 'sad') {
    g.fillStyle = '#60A5FA';
    g.beginPath();
    g.ellipse(exL - 10, ey + 34, 8, 12, 0, 0, Math.PI * 2);
    g.ellipse(exR + 10, ey + 34, 8, 12, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#EFF6FF';
    g.beginPath();
    g.arc(exL - 12, ey + 30, 3, 0, Math.PI * 2);
    g.arc(exR + 8, ey + 30, 3, 0, Math.PI * 2);
    g.fill();
  }

  const drawLashes = (ex: number, isRight: boolean) => {
    if (!appearance.lashes) return;
    g.strokeStyle = ink;
    g.lineWidth = 6.5;
    g.lineCap = 'round';
    const dir = isRight ? 1 : -1;
    g.beginPath();
    g.moveTo(ex + dir * 18, ey - 16);
    g.lineTo(ex + dir * 29, ey - 25);
    g.moveTo(ex + dir * 20, ey - 4);
    g.lineTo(ex + dir * 32, ey - 10);
    g.stroke();
  };

  const isIntense = emotion === 'scared' || emotion === 'twist';
  const isFullBlink = blinkAmount >= 0.85;
  const partialBlink = !isIntense && !isFullBlink ? clamp(blinkAmount, 0, 0.85) : 0;

  // Eyes
  if (isFullBlink && !isIntense) {
    g.strokeStyle = ink;
    g.lineWidth = 9.5;
    g.lineCap = 'round';
    [exL, exR].forEach((ex) => {
      g.beginPath();
      g.moveTo(ex - 22, ey + 2);
      g.quadraticCurveTo(ex, ey - 6, ex + 22, ey + 2);
      g.stroke();
    });
  } else if (emotion === 'happy' || emotion === 'triumph') {
    g.strokeStyle = ink;
    g.lineWidth = 11;
    g.lineCap = 'round';
    g.lineJoin = 'round';
    [exL, exR].forEach((ex, idx) => {
      g.beginPath();
      g.moveTo(ex - 24, ey + 10);
      g.quadraticCurveTo(ex, ey - 22, ex + 24, ey + 10);
      g.stroke();
      drawLashes(ex, idx === 1);
    });
  } else if (emotion === 'scared' || emotion === 'twist') {
    [exL, exR].forEach((ex, idx) => {
      g.fillStyle = '#FFFFFF';
      g.strokeStyle = ink;
      g.lineWidth = 8;
      g.beginPath();
      g.ellipse(ex, ey, 27, 34, 0, 0, Math.PI * 2);
      g.fill();
      g.stroke();
      g.fillStyle = ink;
      g.beginPath();
      g.arc(ex, ey + 1, emotion === 'twist' ? 8.5 : 10, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#FFFFFF';
      g.beginPath();
      g.arc(ex - 4, ey - 6, 4.2, 0, Math.PI * 2);
      g.fill();
      drawLashes(ex, idx === 1);
    });
  } else if (emotion === 'tense' || emotion === 'determined') {
    [exL, exR].forEach((ex, idx) => {
      g.fillStyle = '#FFFFFF';
      g.strokeStyle = ink;
      g.lineWidth = 7.5;
      g.beginPath();
      g.ellipse(ex, ey + 4, 23, 18, 0, 0, Math.PI * 2);
      g.fill();
      g.stroke();
      g.fillStyle = ink;
      g.beginPath();
      g.arc(ex, ey + 4, 10, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#FFFFFF';
      g.beginPath();
      g.arc(ex - 4, ey, 3.8, 0, Math.PI * 2);
      g.fill();
      // Upper lid crisp line for intense focus + smooth blink drop
      const lidDrop = partialBlink * 22;
      g.fillStyle = appearance.skin;
      g.fillRect(ex - 26, ey - 20, 52, 16 + lidDrop);
      g.strokeStyle = ink;
      g.lineWidth = 8.5;
      g.beginPath();
      g.moveTo(ex - 24, ey - 4 + lidDrop);
      g.lineTo(ex + 24, ey - 4 + lidDrop);
      g.stroke();
      drawLashes(ex, idx === 1);
    });
  } else if (emotion === 'smug') {
    [exL, exR].forEach((ex, idx) => {
      g.fillStyle = '#FFFFFF';
      g.strokeStyle = ink;
      g.lineWidth = 7.5;
      g.beginPath();
      g.ellipse(ex, ey + 5, 22, 16, 0, 0, Math.PI * 2);
      g.fill();
      g.stroke();
      g.fillStyle = ink;
      g.beginPath();
      g.arc(ex + 4, ey + 6, 8.5, 0, Math.PI * 2);
      g.fill();
      const lidDrop = partialBlink * 20;
      g.fillStyle = appearance.skin;
      g.fillRect(ex - 26, ey - 18, 52, 18 + lidDrop);
      g.strokeStyle = ink;
      g.lineWidth = 8.5;
      g.beginPath();
      g.moveTo(ex - 24, ey + lidDrop);
      g.lineTo(ex + 24, ey + (idx === 1 ? 3 : -2) + lidDrop);
      g.stroke();
      drawLashes(ex, idx === 1);
    });
  } else {
    // hook, curious, sad, warm, neutral
    [exL, exR].forEach((ex, idx) => {
      const rx = emotion === 'curious' && idx === 1 ? 19 : 20;
      const ry = emotion === 'curious' && idx === 1 ? 20 : 27;
      const blinkScaleY = 1 - partialBlink * 0.84;
      const effRy = Math.max(4, ry * blinkScaleY);
      const eyAdj = ey + (emotion === 'sad' ? 4 : 0) + partialBlink * 6;
      g.fillStyle = ink;
      g.beginPath();
      g.ellipse(ex, eyAdj, rx, effRy, 0, 0, Math.PI * 2);
      g.fill();
      if (partialBlink < 0.55) {
        g.fillStyle = '#FFFFFF';
        g.beginPath();
        g.arc(ex - 5, eyAdj - 8 * blinkScaleY, 7.5, 0, Math.PI * 2);
        g.fill();
        g.beginPath();
        g.arc(ex + 5, eyAdj + 8 * blinkScaleY, 3.8, 0, Math.PI * 2);
        g.fill();
      }
      drawLashes(ex, idx === 1);
    });
  }

  // Coherent Eyebrows
  g.strokeStyle = ink;
  g.lineWidth = 10;
  g.lineCap = 'round';
  if (emotion === 'determined' || emotion === 'tense') {
    g.lineWidth = 11.5;
    g.beginPath();
    g.moveTo(exL - 26, ey - 36);
    g.lineTo(exL + 24, ey - 16);
    g.moveTo(exR + 26, ey - 36);
    g.lineTo(exR - 24, ey - 16);
    g.stroke();
  } else if (emotion === 'scared' || emotion === 'twist') {
    g.beginPath();
    g.moveTo(exL - 24, ey - 44);
    g.quadraticCurveTo(exL, ey - 58, exL + 22, ey - 46);
    g.moveTo(exR + 24, ey - 44);
    g.quadraticCurveTo(exR, ey - 58, exR - 22, ey - 46);
    g.stroke();
  } else if (emotion === 'sad') {
    g.lineWidth = 9;
    g.beginPath();
    g.moveTo(exL - 24, ey - 28);
    g.lineTo(exL + 22, ey - 40);
    g.moveTo(exR + 24, ey - 28);
    g.lineTo(exR - 22, ey - 40);
    g.stroke();
  } else if (emotion === 'curious' || emotion === 'hook' || emotion === 'smug') {
    g.beginPath();
    g.moveTo(exL - 22, ey - 38);
    g.quadraticCurveTo(exL, ey - 50, exL + 20, ey - 36);
    g.moveTo(exR - 20, ey - 24);
    g.lineTo(exR + 22, ey - 28);
    g.stroke();
  } else {
    g.lineWidth = 8.5;
    g.beginPath();
    g.moveTo(exL - 20, ey - 35);
    g.quadraticCurveTo(exL, ey - 45, exL + 20, ey - 35);
    g.moveTo(exR - 20, ey - 35);
    g.quadraticCurveTo(exR, ey - 45, exR + 20, ey - 35);
    g.stroke();
  }

  // Real Phoneme / Word-Window Lip-Sync Mouth (closes cleanly during pauses!)
  const my = 172;
  g.strokeStyle = ink;
  g.lineWidth = 9;
  g.lineJoin = 'round';
  g.lineCap = 'round';

  if (mouthOpenQ > 0.05) {
    // Active spoken phoneme window
    const rx = 18 + mouthWideQ * 18; // 18..36
    const ry = 8 + mouthOpenQ * 22;  // 8..30
    g.fillStyle = '#7F1D1D';
    g.beginPath();
    g.ellipse(128, my + 4, rx, ry, 0, 0, Math.PI * 2);
    g.fill();
    // Upper teeth row
    if (ry > 12) {
      g.fillStyle = '#FFFFFF';
      g.beginPath();
      g.ellipse(128, my + 4 - ry * 0.55, rx * 0.72, Math.min(8, ry * 0.28), 0, 0, Math.PI);
      g.fill();
    }
    // Soft tongue
    g.fillStyle = '#FB7185';
    g.beginPath();
    g.ellipse(128, my + 4 + ry * 0.42, rx * 0.58, ry * 0.36, 0, 0, Math.PI * 2);
    g.fill();
    // Crisp dark ink outline
    g.beginPath();
    g.ellipse(128, my + 4, rx, ry, 0, 0, Math.PI * 2);
    g.stroke();
  } else {
    // Closed / resting emotional mouth shape during pauses & non-speaking beats
    if (emotion === 'twist') {
      g.fillStyle = '#991B1B';
      g.beginPath();
      g.ellipse(128, my + 6, 18, 22, 0, 0, Math.PI * 2);
      g.fill();
      g.stroke();
    } else if (emotion === 'scared') {
      g.fillStyle = '#FFFFFF';
      g.beginPath();
      g.roundRect(96, my - 4, 64, 24, 10);
      g.fill();
      g.stroke();
      g.beginPath();
      g.moveTo(98, my + 8);
      g.lineTo(158, my + 8);
      g.stroke();
    } else if (emotion === 'happy' || emotion === 'triumph') {
      g.fillStyle = '#991B1B';
      g.beginPath();
      g.arc(128, my - 6, 36, 0, Math.PI);
      g.closePath();
      g.fill();
      g.fillStyle = '#FFFFFF';
      g.fillRect(96, my - 6, 64, 10);
      g.beginPath();
      g.arc(128, my - 6, 36, 0, Math.PI);
      g.closePath();
      g.stroke();
    } else if (emotion === 'sad') {
      g.beginPath();
      g.moveTo(100, my + 14);
      g.quadraticCurveTo(128, my - 4, 156, my + 14);
      g.stroke();
    } else if (emotion === 'tense' || emotion === 'determined') {
      g.beginPath();
      g.moveTo(98, my + 6);
      g.lineTo(158, my + 6);
      g.stroke();
    } else if (emotion === 'smug' || emotion === 'hook') {
      g.beginPath();
      g.moveTo(100, my + 8);
      g.quadraticCurveTo(132, my + 16, 156, my - 4);
      g.stroke();
    } else if (emotion === 'curious') {
      g.beginPath();
      g.arc(132, my + 6, 9, 0, Math.PI * 2);
      g.stroke();
    } else {
      // warm / neutral relaxed closed smile
      g.beginPath();
      g.moveTo(102, my + 3);
      g.quadraticCurveTo(128, my + 18, 154, my + 3);
      g.stroke();
    }
  }

  g.restore();
}

export const CastRig: React.FC<CastRigProps> = ({
  appearance,
  emotion,
  tension = 0.25,
  mouthOpen = 0,
  mouthWide = 0,
  timeSec,
  shotElapsed,
  position = [0, 0, 0],
  rotationY = 0,
  poseHint = 'idle',
  heldProp = '',
  isSpeaking = false,
  speakerPosition = null,
  speakerMouthOpen = 0,
}) => {
  const rootRef = useRef<THREE.Group>(null);
  const hipsRef = useRef<THREE.Group>(null);
  const torsoRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const armLRef = useRef<THREE.Group>(null);
  const armRRef = useRef<THREE.Group>(null);
  const legLRef = useRef<THREE.Group>(null);
  const legRRef = useRef<THREE.Group>(null);
  const propGroupRef = useRef<THREE.Group>(null);
  const faceKeyRef = useRef<string>('');
  const lastMatsRef = useRef<unknown>(null);

  // Shared Geometries (allocated once per mount, disposed cleanly on unmount)
  const geos = useMemo(() => {
    return {
      torso: new THREE.BoxGeometry(0.84, 0.84, 0.42),
      neck: new THREE.CylinderGeometry(0.14, 0.16, 0.14, 16),
      head: new THREE.CylinderGeometry(0.29, 0.29, 0.56, 24),
      headCap: new THREE.CylinderGeometry(0.23, 0.29, 0.06, 24),
      facePlane: new THREE.PlaneGeometry(0.46, 0.46),
      armShirt: new THREE.BoxGeometry(0.36, 0.62, 0.38),
      armHand: new THREE.BoxGeometry(0.34, 0.20, 0.36),
      legPants: new THREE.BoxGeometry(0.38, 0.60, 0.40),
      shoe: new THREE.BoxGeometry(0.39, 0.12, 0.46),
      sole: new THREE.BoxGeometry(0.40, 0.055, 0.48),
      hairTop: new THREE.BoxGeometry(0.64, 0.18, 0.62),
      hairBack: new THREE.BoxGeometry(0.60, 0.30, 0.20),
      hairSpike: new THREE.BoxGeometry(0.24, 0.16, 0.24),
      hairSide: new THREE.BoxGeometry(0.14, 0.50, 0.54),
      hairBun: new THREE.BoxGeometry(0.26, 0.24, 0.24),
      capBrim: new THREE.BoxGeometry(0.58, 0.06, 0.34),
      glassLens: new THREE.BoxGeometry(0.18, 0.13, 0.04),
      glassBridge: new THREE.BoxGeometry(0.12, 0.04, 0.04),
      headphoneBand: new THREE.BoxGeometry(0.66, 0.07, 0.10),
      headphoneCup: new THREE.CylinderGeometry(0.13, 0.13, 0.08, 12),
      propPhone: new THREE.BoxGeometry(0.18, 0.30, 0.03),
      propScreen: new THREE.BoxGeometry(0.14, 0.24, 0.034),
      propNotebook: new THREE.BoxGeometry(0.30, 0.38, 0.04),
      propMug: new THREE.CylinderGeometry(0.10, 0.09, 0.22, 12),
      propFlashlight: new THREE.CylinderGeometry(0.06, 0.06, 0.36, 10),
      propMoney: new THREE.BoxGeometry(0.28, 0.14, 0.18),
      propKey: new THREE.BoxGeometry(0.08, 0.08, 0.36),
      propCompassBody: new THREE.CylinderGeometry(0.13, 0.13, 0.05, 16),
      propCompassDial: new THREE.CylinderGeometry(0.105, 0.105, 0.054, 16),
      propCompassNeedle: new THREE.BoxGeometry(0.024, 0.058, 0.14),
      propLanternHandle: new THREE.TorusGeometry(0.10, 0.016, 8, 16, Math.PI),
      propLanternCap: new THREE.CylinderGeometry(0.08, 0.13, 0.08, 12),
      propLanternGlass: new THREE.CylinderGeometry(0.10, 0.10, 0.20, 12),
      propLanternBase: new THREE.CylinderGeometry(0.12, 0.13, 0.06, 12),
      propWhiteboardFrame: new THREE.BoxGeometry(0.42, 0.32, 0.03),
      propWhiteboardFace: new THREE.BoxGeometry(0.36, 0.26, 0.034),
      propWhiteboardBar: new THREE.BoxGeometry(0.14, 0.035, 0.038),
      propLedgerCover: new THREE.BoxGeometry(0.30, 0.38, 0.075),
      propLedgerPages: new THREE.BoxGeometry(0.27, 0.35, 0.06),
      propLedgerClasp: new THREE.BoxGeometry(0.05, 0.08, 0.082),
    };
  }, []);

  useEffect(() => {
    return () => {
      Object.values(geos).forEach((g) => g.dispose());
    };
  }, [geos]);

  // Character Materials & Procedural CanvasTextures (disposed on change/unmount)
  const mats = useMemo(() => {
    const shirtCanvas = drawFabricShirtCanvas(appearance);
    const shirtTex = new THREE.CanvasTexture(shirtCanvas);
    shirtTex.colorSpace = THREE.SRGBColorSpace;
    shirtTex.needsUpdate = true;

    const sleeveCanvas = drawSleeveCanvas(appearance);
    const sleeveTex = new THREE.CanvasTexture(sleeveCanvas);
    sleeveTex.colorSpace = THREE.SRGBColorSpace;
    sleeveTex.needsUpdate = true;

    const pantsCanvas = drawPantsCanvas(appearance);
    const pantsTex = new THREE.CanvasTexture(pantsCanvas);
    pantsTex.colorSpace = THREE.SRGBColorSpace;
    pantsTex.needsUpdate = true;

    const faceCanvas = document.createElement('canvas');
    faceCanvas.width = 512;
    faceCanvas.height = 512;
    const faceTex = new THREE.CanvasTexture(faceCanvas);
    faceTex.colorSpace = THREE.SRGBColorSpace;

    const skinMat = new THREE.MeshStandardMaterial({ color: appearance.skin, roughness: 0.62, metalness: 0.04 });
    const shirtMat = new THREE.MeshStandardMaterial({ map: shirtTex, roughness: 0.74, metalness: 0.04 });
    const sleeveMat = new THREE.MeshStandardMaterial({ map: sleeveTex, roughness: 0.74, metalness: 0.04 });
    const pantsMat = new THREE.MeshStandardMaterial({ map: pantsTex, roughness: 0.76, metalness: 0.04 });
    const shoeMat = new THREE.MeshStandardMaterial({ color: appearance.shoes, roughness: 0.52, metalness: 0.06 });
    const soleMat = new THREE.MeshStandardMaterial({ color: '#F8FAFC', roughness: 0.65, metalness: 0.02 });
    const hairMat = new THREE.MeshStandardMaterial({ color: appearance.hair, roughness: 0.80, metalness: 0.03 });
    const trimMat = new THREE.MeshStandardMaterial({ color: appearance.trimCol || '#1E293B', roughness: 0.55, metalness: 0.15 });
    const darkMat = new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.45, metalness: 0.25 });
    const faceMat = new THREE.MeshBasicMaterial({ map: faceTex, transparent: true, toneMapped: false });
    const phoneScreenMat = new THREE.MeshStandardMaterial({ color: '#93C5FD', roughness: 0.25, metalness: 0.1 });
    const notebookMat = new THREE.MeshStandardMaterial({ color: '#F59E0B', roughness: 0.65 });
    const mugMat = new THREE.MeshStandardMaterial({ color: '#F8FAFC', roughness: 0.4 });
    const moneyMat = new THREE.MeshStandardMaterial({ color: '#10B981', roughness: 0.6 });
    const goldMat = new THREE.MeshStandardMaterial({ color: '#E5A93C', roughness: 0.3, metalness: 0.65 });

    const flashlightLensMat = new THREE.MeshStandardMaterial({ color: '#FEF08A', roughness: 0.25, metalness: 0.1 });
    const compassDialMat = new THREE.MeshStandardMaterial({ color: '#F8FAFC', roughness: 0.35 });
    const compassNeedleMat = new THREE.MeshStandardMaterial({ color: '#D94E41', roughness: 0.4 });
    const lanternGlowMat = new THREE.MeshStandardMaterial({
      color: '#FDE68A',
      emissive: '#D97706',
      emissiveIntensity: 0.32,
      roughness: 0.28,
    });
    const whiteboardFaceMat = new THREE.MeshStandardMaterial({ color: '#FFFFFF', roughness: 0.45 });
    const whiteboardAccentMat = new THREE.MeshStandardMaterial({ color: '#2563EB', roughness: 0.5 });
    const ledgerCoverMat = new THREE.MeshStandardMaterial({ color: '#78350F', roughness: 0.72, metalness: 0.08 });
    const ledgerPagesMat = new THREE.MeshStandardMaterial({ color: '#FEF3C7', roughness: 0.85 });

    return {
      shirtTex,
      sleeveTex,
      pantsTex,
      faceCanvas,
      faceTex,
      skinMat,
      shirtMat,
      sleeveMat,
      pantsMat,
      shoeMat,
      soleMat,
      hairMat,
      trimMat,
      darkMat,
      faceMat,
      phoneScreenMat,
      notebookMat,
      mugMat,
      moneyMat,
      goldMat,
      flashlightLensMat,
      compassDialMat,
      compassNeedleMat,
      lanternGlowMat,
      whiteboardFaceMat,
      whiteboardAccentMat,
      ledgerCoverMat,
      ledgerPagesMat,
    };
  }, [
    appearance.id,
    appearance.skin,
    appearance.shirt,
    appearance.jacket,
    appearance.hoodie,
    appearance.pants,
    appearance.shoes,
    appearance.hair,
    appearance.trimCol,
    appearance.accessory,
    appearance.lashes,
  ]);

  useEffect(() => {
    return () => {
      mats.shirtTex.dispose();
      mats.sleeveTex.dispose();
      mats.pantsTex.dispose();
      mats.faceTex.dispose();
      mats.skinMat.dispose();
      mats.shirtMat.dispose();
      mats.sleeveMat.dispose();
      mats.pantsMat.dispose();
      mats.shoeMat.dispose();
      mats.soleMat.dispose();
      mats.hairMat.dispose();
      mats.trimMat.dispose();
      mats.darkMat.dispose();
      mats.faceMat.dispose();
      mats.phoneScreenMat.dispose();
      mats.notebookMat.dispose();
      mats.mugMat.dispose();
      mats.moneyMat.dispose();
      mats.goldMat.dispose();
      mats.flashlightLensMat.dispose();
      mats.compassDialMat.dispose();
      mats.compassNeedleMat.dispose();
      mats.lanternGlowMat.dispose();
      mats.whiteboardFaceMat.dispose();
      mats.whiteboardAccentMat.dispose();
      mats.ledgerCoverMat.dispose();
      mats.ledgerPagesMat.dispose();
    };
  }, [mats]);

  // Smooth spring-damped blinking curve quantized cleanly to minimize canvas repaints
  const blinkRaw = computeSpringDampedBlink(timeSec, appearance.id);
  const blinkQ = blinkRaw <= 0.06 ? 0 : Math.round(clamp(blinkRaw) * 4) / 4;

  // Quantize mouth to avoid redundant 512x512 canvas repaints
  const mouthOpenQ = mouthOpen <= 0.06 ? 0 : Math.round(clamp(mouthOpen) * 4) / 4;
  const mouthWideQ = mouthOpen <= 0.06 ? 0 : Math.round(clamp(mouthWide) * 2) / 2;

  useLayoutEffect(() => {
    if (lastMatsRef.current !== mats) {
      lastMatsRef.current = mats;
      faceKeyRef.current = '';
    }
    const key = `${appearance.id}|${appearance.lashes ? 1 : 0}|${emotion}|${blinkQ}|${mouthOpenQ}|${mouthWideQ}`;
    if (key !== faceKeyRef.current) {
      faceKeyRef.current = key;
      paintFaceCanvas(mats.faceCanvas, emotion, blinkQ, mouthOpenQ, mouthWideQ, appearance);
      mats.faceTex.needsUpdate = true;
    }
  }, [mats, appearance, emotion, blinkQ, mouthOpenQ, mouthWideQ]);

  // Deterministic Emotion & Acting Kinematics + Attentive Listener Reactions
  useLayoutEffect(() => {
    const root = rootRef.current;
    const hips = hipsRef.current;
    const torso = torsoRef.current;
    const head = headRef.current;
    const armL = armLRef.current;
    const armR = armRRef.current;
    const legL = legLRef.current;
    const legR = legRRef.current;
    if (!root || !hips || !torso || !head || !armL || !armR || !legL || !legR) return;

    const charPhase = (hashString(appearance.id) % 31) * 0.21;

    // Snappy entrance squash-stretch over first 0.14s of shot
    const popEnv = shotElapsed < 0.14 ? Math.sin((shotElapsed / 0.14) * Math.PI) * 0.07 : 0;
    root.scale.set(1 - popEnv * 0.4, 1 + popEnv, 1 - popEnv * 0.4);

    // Reset pivots cleanly
    hips.position.set(0, 0.72, 0);
    hips.rotation.set(0, 0, 0);
    torso.rotation.set(0, 0, 0);
    head.rotation.set(0, 0, 0);
    armL.rotation.set(0, 0, 0);
    armR.rotation.set(0, 0, 0);
    legL.rotation.set(0, 0, 0);
    legR.rotation.set(0, 0, 0);

    // Head attitude from emotion + smooth speech nod + attentive listener reactions
    const speechNod = mouthOpen > 0.08 ? Math.sin(timeSec * 10.5) * 0.036 * clamp(mouthOpen) : 0;
    const listenBlend = easeOutCubic(clamp(shotElapsed / 0.34, 0, 1));
    const isListeningToOther = !isSpeaking && speakerPosition != null;
    let listenerYaw = 0;
    let listenerNod = 0;
    let listenerTilt = 0;

    if (isListeningToOther && speakerPosition) {
      const dx = speakerPosition[0] - position[0];
      const dz = speakerPosition[2] - position[2];
      if (dx * dx + dz * dz > 0.04) {
        const worldYaw = Math.atan2(dx, dz);
        let relYaw = worldYaw - rotationY;
        while (relYaw > Math.PI) relYaw -= Math.PI * 2;
        while (relYaw < -Math.PI) relYaw += Math.PI * 2;
        listenerYaw = clamp(relYaw, -0.45, 0.45) * listenBlend;
      }
      const cadence = clamp(speakerMouthOpen);
      listenerNod =
        (Math.sin(timeSec * 2.2 + charPhase) * 0.042 +
          Math.sin(timeSec * 4.4 + charPhase) * 0.028 * cadence) *
        listenBlend;
      listenerTilt = Math.sin(timeSec * 1.45 + charPhase) * 0.032 * listenBlend;
    }

    if (emotion === 'curious' || emotion === 'hook') {
      head.rotation.z = 0.10 + listenerTilt;
      head.rotation.y = listenerYaw;
      head.rotation.x = -0.04 + speechNod + listenerNod;
    } else if (emotion === 'smug') {
      head.rotation.z = -0.10 + listenerTilt;
      head.rotation.y = isListeningToOther ? listenerYaw : 0.12;
      head.rotation.x = speechNod + listenerNod;
    } else if (emotion === 'sad') {
      head.rotation.x = 0.18 + speechNod + listenerNod * 0.5;
      head.rotation.y = listenerYaw * 0.7;
      head.rotation.z = 0.05 + listenerTilt;
    } else if (emotion === 'scared' || emotion === 'twist') {
      const shiver = (0.3 + tension * 0.7) * 0.035;
      head.rotation.z = Math.sin(timeSec * 10.5) * shiver;
      head.rotation.y = listenerYaw * 0.8;
      head.rotation.x = -0.08 + speechNod;
    } else if (emotion === 'triumph' || emotion === 'determined') {
      head.rotation.x = -0.08 + speechNod + listenerNod;
      head.rotation.y = listenerYaw;
      head.rotation.z = listenerTilt;
    } else {
      head.rotation.y = isListeningToOther ? listenerYaw : Math.sin(timeSec * 1.4 + charPhase) * 0.08;
      head.rotation.x = speechNod + listenerNod;
      head.rotation.z = listenerTilt;
    }

    if (isListeningToOther) {
      torso.rotation.y = listenerYaw * 0.28;
    }

    // Body choreography by poseHint + emotion
    if (poseHint === 'sit') {
      hips.position.y = 0.56;
      legL.rotation.x = -1.38;
      legR.rotation.x = -1.38;
      armL.rotation.x = -0.45;
      armR.rotation.x = heldProp ? -0.85 : -0.45;
    } else if (poseHint === 'run' || poseHint === 'walk') {
      const freq = poseHint === 'run' ? 12.5 : 6.2;
      const amp = poseHint === 'run' ? 0.90 : 0.48;
      const s = Math.sin(timeSec * freq);
      hips.position.y = 0.72 + Math.abs(Math.cos(timeSec * freq)) * (poseHint === 'run' ? 0.12 : 0.04);
      torso.rotation.x = poseHint === 'run' ? 0.20 : 0.06;
      legL.rotation.x = s * amp;
      legR.rotation.x = -s * amp;
      armL.rotation.x = -s * amp * 0.85;
      armR.rotation.x = heldProp ? -0.85 : s * amp * 0.85;
    } else if (poseHint === 'celebrate' || emotion === 'triumph') {
      const bounce = Math.abs(Math.sin(timeSec * 7.5)) * 0.26;
      hips.position.y = 0.72 + bounce;
      armL.rotation.x = -2.35 + Math.sin(timeSec * 9) * 0.18;
      armR.rotation.x = -2.35 - Math.sin(timeSec * 9) * 0.18;
      armL.rotation.z = -0.34;
      armR.rotation.z = 0.34;
    } else if (poseHint === 'panic' || emotion === 'scared') {
      const w = Math.sin(timeSec * 10.5) * (0.4 + tension * 0.6);
      hips.position.y = 0.72 + Math.abs(Math.sin(timeSec * 8)) * 0.06;
      torso.rotation.z = w * 0.09;
      torso.rotation.x = -0.06;
      armL.rotation.x = -1.65 + Math.sin(timeSec * 9.5) * 0.20;
      armR.rotation.x = -1.65 - Math.sin(timeSec * 9.5) * 0.20;
      armL.rotation.z = -0.32;
      armR.rotation.z = 0.32;
    } else if (emotion === 'twist') {
      torso.rotation.x = -0.14;
      armL.rotation.x = -1.35;
      armR.rotation.x = -1.35;
      armL.rotation.z = -0.25;
      armR.rotation.z = 0.25;
    } else if (emotion === 'determined') {
      torso.rotation.x = 0.08;
      armL.rotation.x = -0.35;
      armR.rotation.x = -0.95 + Math.sin(timeSec * 3.5) * 0.08;
      armR.rotation.z = 0.12;
    } else if (emotion === 'curious' || emotion === 'hook') {
      torso.rotation.z = 0.04;
      armL.rotation.z = -0.12;
      armR.rotation.x = -1.15;
      armR.rotation.z = -0.18;
    } else if (emotion === 'sad') {
      hips.position.y = 0.69 + Math.sin(timeSec * 2.0) * 0.015;
      torso.rotation.x = 0.12;
      armL.rotation.z = -0.06;
      armR.rotation.z = 0.06;
    } else if (emotion === 'tense') {
      torso.rotation.x = 0.05;
      armL.rotation.x = -0.30;
      armR.rotation.x = -0.45 + Math.sin(timeSec * 4) * 0.05;
      armL.rotation.z = -0.16;
      armR.rotation.z = 0.16;
    } else {
      // warm / happy / smug / neutral natural breathing + expressive speaking gesture
      const speakGest = mouthOpen > 0.08 ? Math.sin(timeSec * 6.5) * 0.14 * mouthOpen : 0;
      hips.position.y = 0.72 + Math.sin(timeSec * 2.8) * 0.02;
      armL.rotation.z = -0.10 - Math.sin(timeSec * 2.0) * 0.03;
      armR.rotation.z = 0.10 + Math.sin(timeSec * 2.0) * 0.03;
      armR.rotation.x = (heldProp ? -0.92 : -0.22) - Math.abs(speakGest);
      armL.rotation.x = -0.12 - speakGest * 0.5;
    }

    // Gentle breathing/hover polish on handheld story props
    const propGroup = propGroupRef.current;
    if (propGroup) {
      const isStoryProp =
        heldProp === 'compass' ||
        heldProp === 'lantern' ||
        heldProp === 'whiteboard' ||
        heldProp === 'ledger';
      const hoverAmp = isStoryProp ? 0.022 : 0.008;
      const hoverFreq = heldProp === 'lantern' ? 2.4 : 2.1;
      const swayAmp = heldProp === 'lantern' ? 0.08 : isStoryProp ? 0.045 : 0.015;
      propGroup.position.set(
        0,
        -0.74 + Math.sin(timeSec * hoverFreq + charPhase) * hoverAmp,
        0.18
      );
      propGroup.rotation.set(
        Math.cos(timeSec * 1.7 + charPhase) * (swayAmp * 0.5),
        isStoryProp ? Math.sin(timeSec * 1.3 + charPhase) * swayAmp : 0,
        Math.sin(timeSec * 1.9 + charPhase) * swayAmp
      );
    }
  }, [
    appearance.id,
    emotion,
    tension,
    mouthOpen,
    timeSec,
    shotElapsed,
    poseHint,
    heldProp,
    isSpeaking,
    speakerPosition,
    speakerMouthOpen,
    position,
    rotationY,
  ]);

  return (
    <group ref={rootRef} position={position} rotation={[0, rotationY, 0]}>
      <group ref={hipsRef} position={[0, 0.72, 0]}>
        {/* Torso */}
        <group ref={torsoRef} position={[0, 0.40, 0]}>
          <mesh geometry={geos.torso} material={mats.shirtMat} castShadow />

          {/* Head */}
          <group ref={headRef} position={[0, 0.69, 0]}>
            <mesh geometry={geos.neck} material={mats.skinMat} position={[0, -0.30, 0]} />
            <mesh geometry={geos.head} material={mats.skinMat} castShadow />
            <mesh geometry={geos.headCap} material={mats.skinMat} position={[0, 0.30, 0]} />
            <mesh geometry={geos.facePlane} material={mats.faceMat} position={[0, 0.01, 0.293]} />

            {/* 3D Hair / Cap */}
            {appearance.hairStyle === 'spiky' && (
              <>
                <mesh geometry={geos.hairTop} material={mats.hairMat} position={[0, 0.25, -0.02]} />
                <mesh geometry={geos.hairBack} material={mats.hairMat} position={[0, 0.15, -0.22]} />
                <mesh
                  geometry={geos.hairSpike}
                  material={mats.hairMat}
                  position={[-0.14, 0.34, 0.08]}
                  rotation={[0, 0, 0.35]}
                />
                <mesh
                  geometry={geos.hairSpike}
                  material={mats.hairMat}
                  position={[0.12, 0.35, 0.06]}
                  rotation={[0, 0, -0.30]}
                />
              </>
            )}
            {appearance.hairStyle === 'bob' && (
              <>
                <mesh geometry={geos.hairTop} material={mats.hairMat} position={[0, 0.25, -0.02]} />
                <mesh geometry={geos.hairSide} material={mats.hairMat} position={[-0.31, -0.02, -0.04]} />
                <mesh geometry={geos.hairSide} material={mats.hairMat} position={[0.31, -0.02, -0.04]} />
                <mesh geometry={geos.hairBack} material={mats.hairMat} position={[0, 0.04, -0.26]} />
              </>
            )}
            {appearance.hairStyle === 'bun' && (
              <>
                <mesh geometry={geos.hairTop} material={mats.hairMat} position={[0, 0.25, -0.02]} />
                <mesh geometry={geos.hairBun} material={mats.hairMat} position={[0, 0.35, -0.26]} />
              </>
            )}
            {(appearance.hairStyle === 'cap' || appearance.accessory === 'cap') && (
              <>
                <mesh geometry={geos.hairTop} material={mats.trimMat} position={[0, 0.25, 0]} />
                <mesh geometry={geos.capBrim} material={mats.trimMat} position={[0, 0.17, 0.32]} />
              </>
            )}
            {(appearance.hairStyle === 'part' ||
              appearance.hairStyle === 'curly' ||
              appearance.hairStyle === 'short') && (
              <>
                <mesh geometry={geos.hairTop} material={mats.hairMat} position={[0, 0.25, -0.02]} />
                <mesh geometry={geos.hairBack} material={mats.hairMat} position={[0, 0.08, -0.23]} />
              </>
            )}

            {/* Glasses Accessory */}
            {appearance.accessory === 'glasses' && (
              <group position={[0, 0.04, 0.31]}>
                <mesh geometry={geos.glassLens} material={mats.darkMat} position={[-0.10, 0, 0]} />
                <mesh geometry={geos.glassLens} material={mats.darkMat} position={[0.10, 0, 0]} />
                <mesh geometry={geos.glassBridge} material={mats.darkMat} position={[0, 0.02, 0]} />
              </group>
            )}

            {/* Headphones Accessory */}
            {appearance.accessory === 'headphones' && (
              <group>
                <mesh geometry={geos.headphoneBand} material={mats.darkMat} position={[0, 0.34, 0]} />
                <mesh
                  geometry={geos.headphoneCup}
                  material={mats.trimMat}
                  position={[-0.33, 0.02, 0]}
                  rotation={[0, 0, Math.PI / 2]}
                />
                <mesh
                  geometry={geos.headphoneCup}
                  material={mats.trimMat}
                  position={[0.33, 0.02, 0]}
                  rotation={[0, 0, Math.PI / 2]}
                />
              </group>
            )}
          </group>

          {/* Left Arm */}
          <group ref={armLRef} position={[-0.62, 0.36, 0]}>
            <mesh geometry={geos.armShirt} material={mats.sleeveMat} position={[0, -0.26, 0]} castShadow />
            <mesh geometry={geos.armHand} material={mats.skinMat} position={[0, -0.66, 0]} castShadow />
          </group>

          {/* Right Arm + Held Prop */}
          <group ref={armRRef} position={[0.62, 0.36, 0]}>
            <mesh geometry={geos.armShirt} material={mats.sleeveMat} position={[0, -0.26, 0]} castShadow />
            <mesh geometry={geos.armHand} material={mats.skinMat} position={[0, -0.66, 0]} castShadow />

            <group ref={propGroupRef} position={[0, -0.74, 0.18]}>
              {heldProp === 'phone' && (
                <group>
                  <mesh geometry={geos.propPhone} material={mats.darkMat} position={[0, 0.05, 0.08]} castShadow />
                  <mesh geometry={geos.propScreen} material={mats.phoneScreenMat} position={[0, 0.05, 0.085]} />
                </group>
              )}
              {heldProp === 'notebook' && (
                <mesh geometry={geos.propNotebook} material={mats.notebookMat} position={[0, 0.04, 0.10]} castShadow />
              )}
              {heldProp === 'coffee' && (
                <mesh geometry={geos.propMug} material={mats.mugMat} position={[0, 0.02, 0.10]} castShadow />
              )}
              {heldProp === 'flashlight' && (
                <group>
                  <mesh
                    geometry={geos.propFlashlight}
                    material={mats.darkMat}
                    position={[0, 0, 0.14]}
                    rotation={[Math.PI / 2, 0, 0]}
                    castShadow
                  />
                  <mesh
                    geometry={geos.propFlashlight}
                    material={mats.flashlightLensMat}
                    position={[0, 0, 0.32]}
                    rotation={[Math.PI / 2, 0, 0]}
                    scale={[1.25, 0.25, 1.25]}
                  />
                </group>
              )}
              {heldProp === 'money' && (
                <mesh geometry={geos.propMoney} material={mats.moneyMat} position={[0, 0.02, 0.10]} castShadow />
              )}
              {heldProp === 'key' && (
                <mesh geometry={geos.propKey} material={mats.goldMat} position={[0, 0.02, 0.18]} castShadow />
              )}
              {heldProp === 'compass' && (
                <group position={[0, 0.03, 0.12]} rotation={[0.45, 0, 0]}>
                  <mesh geometry={geos.propCompassBody} material={mats.goldMat} castShadow />
                  <mesh geometry={geos.propCompassDial} material={mats.compassDialMat} position={[0, 0.004, 0]} />
                  <mesh
                    geometry={geos.propCompassNeedle}
                    material={mats.compassNeedleMat}
                    position={[0, 0.008, 0]}
                    rotation={[0, Math.sin(timeSec * 1.6) * 0.22, 0]}
                  />
                </group>
              )}
              {heldProp === 'lantern' && (
                <group position={[0, -0.04, 0.14]}>
                  <mesh geometry={geos.propLanternHandle} material={mats.goldMat} position={[0, 0.16, 0]} />
                  <mesh geometry={geos.propLanternCap} material={mats.darkMat} position={[0, 0.13, 0]} castShadow />
                  <mesh geometry={geos.propLanternGlass} material={mats.lanternGlowMat} position={[0, 0, 0]} />
                  <mesh geometry={geos.propLanternBase} material={mats.darkMat} position={[0, -0.12, 0]} castShadow />
                </group>
              )}
              {heldProp === 'whiteboard' && (
                <group position={[0, 0.06, 0.12]}>
                  <mesh geometry={geos.propWhiteboardFrame} material={mats.darkMat} castShadow />
                  <mesh geometry={geos.propWhiteboardFace} material={mats.whiteboardFaceMat} position={[0, 0, 0.002]} />
                  <mesh geometry={geos.propWhiteboardBar} material={mats.whiteboardAccentMat} position={[-0.07, 0.05, 0.004]} />
                  <mesh geometry={geos.propWhiteboardBar} material={mats.notebookMat} position={[0.07, -0.04, 0.004]} />
                </group>
              )}
              {heldProp === 'ledger' && (
                <group position={[0, 0.04, 0.11]}>
                  <mesh geometry={geos.propLedgerCover} material={mats.ledgerCoverMat} castShadow />
                  <mesh geometry={geos.propLedgerPages} material={mats.ledgerPagesMat} position={[0.015, 0, 0]} />
                  <mesh geometry={geos.propLedgerClasp} material={mats.goldMat} position={[0.135, 0, 0]} />
                </group>
              )}
            </group>
          </group>
        </group>

        {/* Left Leg */}
        <group ref={legLRef} position={[-0.22, -0.02, 0]}>
          <mesh geometry={geos.legPants} material={mats.pantsMat} position={[0, -0.31, 0]} castShadow receiveShadow />
          <mesh geometry={geos.shoe} material={mats.shoeMat} position={[0, -0.61, 0.03]} castShadow receiveShadow />
          <mesh geometry={geos.sole} material={mats.soleMat} position={[0, -0.68, 0.03]} castShadow receiveShadow />
        </group>

        {/* Right Leg */}
        <group ref={legRRef} position={[0.22, -0.02, 0]}>
          <mesh geometry={geos.legPants} material={mats.pantsMat} position={[0, -0.31, 0]} castShadow receiveShadow />
          <mesh geometry={geos.shoe} material={mats.shoeMat} position={[0, -0.61, 0.03]} castShadow receiveShadow />
          <mesh geometry={geos.sole} material={mats.soleMat} position={[0, -0.68, 0.03]} castShadow receiveShadow />
        </group>
      </group>
    </group>
  );
};
