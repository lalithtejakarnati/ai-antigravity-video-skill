import React, { useEffect, useMemo } from 'react';
import '@react-three/fiber';
import * as THREE from 'three';
import { ChannelTheme, SettingId, seededRandom } from '../types';
import {
  computeVehicleSuspension,
  createAsphaltPBR,
  createBrickPBR,
  createCobblePBR,
  createGrassPBR,
  createSnowPBR,
  createWoodPBR,
  subdivideAndSmooth,
  syncUv2,
} from './ProceduralPBR';
import {
  DeformableSnowField,
  ProceduralTerrain,
  RaytracedWaterDisc,
  SnowDeformTrack,
  VolumetricAtmosphere,
} from './TerrainAndSnow';

export type EnvironmentProps = {
  setting: SettingId;
  theme: ChannelTheme;
  timeSec: number;
  tension?: number;
  castTracks?: SnowDeformTrack[];
};

type ResourceBag = {
  geometries: THREE.BufferGeometry[];
  materials: THREE.Material[];
  textures: THREE.Texture[];
};

function makeBag(): ResourceBag {
  return { geometries: [], materials: [], textures: [] };
}

function trackGeo<T extends THREE.BufferGeometry>(bag: ResourceBag, g: T): T {
  bag.geometries.push(g);
  return g;
}

function trackMat<T extends THREE.Material>(bag: ResourceBag, m: T): T {
  bag.materials.push(m);
  return m;
}

function trackTex<T extends THREE.Texture>(bag: ResourceBag, t: T): T {
  bag.textures.push(t);
  return t;
}

function shadeHex(hex: string, factor: number): string {
  const c = new THREE.Color(hex);
  c.multiplyScalar(factor);
  return `#${c.getHexString()}`;
}

function createCanvasTexture(
  bag: ResourceBag,
  w: number,
  h: number,
  draw: (g: CanvasRenderingContext2D, w: number, h: number) => void,
  repeat: [number, number] = [1, 1]
): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext('2d');
  if (g) draw(g, w, h);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat[0], repeat[1]);
  tex.needsUpdate = true;
  return trackTex(bag, tex);
}

function createSkyShaderMat(bag: ResourceBag, topHex: string, horHex: string, botHex: string): THREE.ShaderMaterial {
  return trackMat(
    bag,
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      toneMapped: false,
      uniforms: {
        top: { value: new THREE.Color(topHex) },
        hor: { value: new THREE.Color(horHex) },
        bot: { value: new THREE.Color(botHex) },
      },
      vertexShader:
        'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader:
        'uniform vec3 top, hor, bot; varying vec3 vP; void main(){ float y = vP.y; vec3 c = y > 0.0 ? mix(hor, top, pow(clamp(y * 1.45, 0.0, 1.0), 0.7)) : mix(hor, bot, clamp(-y * 2.0, 0.0, 1.0)); gl_FragColor = vec4(c, 1.0); }',
    })
  );
}

export const Environments: React.FC<EnvironmentProps> = ({ setting, theme, timeSec, castTracks = [] }) => {
  const isPL = theme.isDaylight;

  const res = useMemo(() => {
    const bag = makeBag();
    const std = (opts: THREE.MeshStandardMaterialParameters) =>
      trackMat(bag, new THREE.MeshStandardMaterial({ roughness: 0.75, metalness: 0.05, ...opts }));
    const phys = (opts: THREE.MeshPhysicalMaterialParameters) =>
      trackMat(bag, new THREE.MeshPhysicalMaterial({ roughness: 0.55, metalness: 0.05, envMapIntensity: 1.15, ...opts }));
    const basic = (opts: THREE.MeshBasicMaterialParameters) =>
      trackMat(bag, new THREE.MeshBasicMaterial({ toneMapped: false, ...opts }));

    // Common reusable subdivided & UV2-synced geometries
    const skySphere = trackGeo(bag, new THREE.SphereGeometry(220, 28, 18));
    const unitBox = trackGeo(bag, syncUv2(new THREE.BoxGeometry(1, 1, 1)));
    const unitCyl = trackGeo(bag, syncUv2(new THREE.CylinderGeometry(1, 1, 1, 18)));
    const unitSphere = trackGeo(bag, subdivideAndSmooth(new THREE.SphereGeometry(1, 24, 18), 0.045, 31));
    const unitCone = trackGeo(bag, new THREE.ConeGeometry(1, 1, 16));
    const unitDisc = trackGeo(bag, new THREE.CircleGeometry(1, 24));
    const groundPlane = trackGeo(bag, syncUv2(new THREE.PlaneGeometry(140, 140)));
    const roadPlane = trackGeo(bag, syncUv2(new THREE.PlaneGeometry(7.2, 120)));
    const interiorFloorPlane = trackGeo(bag, syncUv2(new THREE.PlaneGeometry(26, 28)));
    const sunSphere = trackGeo(bag, new THREE.SphereGeometry(4.6, 22, 16));

    // Pitched Roof Prism for houses
    const roofShape = new THREE.Shape();
    roofShape.moveTo(-2.85, 0);
    roofShape.lineTo(0, 1.9);
    roofShape.lineTo(2.85, 0);
    roofShape.closePath();
    const roofGeo = trackGeo(bag, syncUv2(new THREE.ExtrudeGeometry(roofShape, { depth: 4.85, bevelEnabled: false })));

    // Full PBR Texture Sets (Albedo + Tangent Normal + Roughness + Ambient Occlusion)
    const trackPBR = (pbr: ReturnType<typeof createGrassPBR>) => {
      pbr.textures.forEach((t) => trackTex(bag, t));
      return pbr;
    };
    const grassPBR = trackPBR(createGrassPBR(isPL, [24, 24]));
    const roadPBR = trackPBR(createAsphaltPBR([1, 14]));
    const snowPBR = trackPBR(createSnowPBR([12, 12]));
    const cobblePBR = trackPBR(createCobblePBR([14, 14]));
    const brickSlatePBR = trackPBR(createBrickPBR('#3B4252', [2, 2]));
    const brickWarmPBR = trackPBR(createBrickPBR('#7C4735', [2, 2]));
    const woodPBR = trackPBR(createWoodPBR('#B87B4B', [5, 5]));

    // Procedural PBR Textures
    const grassTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        const base = isPL ? '#4DB346' : '#3E8742';
        g.fillStyle = base;
        g.fillRect(0, 0, w, h);
        for (let i = 0; i < 900; i++) {
          g.fillStyle = shadeHex(base, 0.78 + seededRandom(i + 1) * 0.36);
          const x = seededRandom(i * 3 + 2) * w;
          const y = seededRandom(i * 7 + 5) * h;
          g.fillRect(x, y, 3, 9);
        }
        // Subtle clover/soil variation
        for (let i = 0; i < 90; i++) {
          g.fillStyle = 'rgba(255,255,255,0.06)';
          g.beginPath();
          g.arc(seededRandom(i * 19 + 1) * w, seededRandom(i * 23 + 3) * h, 5, 0, Math.PI * 2);
          g.fill();
        }
      },
      [28, 28]
    );

    const roadTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        g.fillStyle = '#363C4A';
        g.fillRect(0, 0, w, h);
        // Fine asphalt mineral aggregate grain
        for (let i = 0; i < 950; i++) {
          g.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.055)' : 'rgba(0,0,0,0.12)';
          g.fillRect(seededRandom(i * 5 + 1) * w, seededRandom(i * 9 + 3) * h, 2.5, 2.5);
        }
        // Subtle shoulder wear & markings
        g.fillStyle = 'rgba(248,250,252,0.88)';
        g.fillRect(10, 0, 7, h);
        g.fillRect(w - 17, 0, 7, h);
        g.fillStyle = '#F59E0B';
        g.fillRect(w / 2 - 4, 18, 8, 92);
        g.fillRect(w / 2 - 4, 146, 8, 92);
      },
      [1, 14]
    );

    const sidewalkTex = createCanvasTexture(
      bag,
      128,
      256,
      (g, w, h) => {
        g.fillStyle = '#DCE2E8';
        g.fillRect(0, 0, w, h);
        for (let i = 0; i < 240; i++) {
          g.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.06)';
          g.fillRect(seededRandom(i * 7 + 1) * w, seededRandom(i * 11 + 3) * h, 3, 3);
        }
        g.strokeStyle = 'rgba(100,116,139,0.45)';
        g.lineWidth = 3;
        for (let y = 32; y < h; y += 64) {
          g.beginPath();
          g.moveTo(0, y);
          g.lineTo(w, y);
          g.stroke();
        }
      },
      [1, 24]
    );

    const shingleTex = (col: string) =>
      createCanvasTexture(
        bag,
        128,
        128,
        (g, w, h) => {
          g.fillStyle = col;
          g.fillRect(0, 0, w, h);
          for (let r = 0; r < 8; r++) {
            const y = r * 16;
            const off = (r % 2) * 16;
            for (let c = 0; c < 4; c++) {
              g.fillStyle = shadeHex(col, 0.85 + seededRandom(r * 13 + c * 5) * 0.24);
              g.fillRect((c * 32 + off) % w, y, 30, 14);
            }
            g.fillStyle = 'rgba(0,0,0,0.22)';
            g.fillRect(0, y + 14, w, 2);
          }
        },
        [3, 3]
      );

    const brickTex = (col: string) =>
      createCanvasTexture(
        bag,
        128,
        128,
        (g, w, h) => {
          g.fillStyle = shadeHex(col, 0.62);
          g.fillRect(0, 0, w, h);
          for (let r = 0; r < 8; r++) {
            const off = (r % 2) * 16;
            for (let c = 0; c < 4; c++) {
              g.fillStyle = shadeHex(col, 0.84 + seededRandom(r * 17 + c * 11) * 0.28);
              g.fillRect((c * 32 + off) % w, r * 16 + 1, 29, 13);
            }
          }
        },
        [2, 2]
      );

    const glassTex = createCanvasTexture(bag, 128, 128, (g, w, h) => {
      const grad = g.createLinearGradient(0, 0, w, h);
      grad.addColorStop(0, '#E0F2FE');
      grad.addColorStop(0.55, '#93C5FD');
      grad.addColorStop(1, '#60A5FA');
      g.fillStyle = grad;
      g.fillRect(0, 0, w, h);
      // Soft diagonal sky sheen + window muntins
      g.fillStyle = 'rgba(255,255,255,0.34)';
      g.beginPath();
      g.moveTo(16, 0);
      g.lineTo(44, 0);
      g.lineTo(110, h);
      g.lineTo(82, h);
      g.closePath();
      g.fill();
      g.fillStyle = '#F8FAFC';
      g.fillRect(w / 2 - 4, 0, 8, h);
      g.fillRect(0, h / 2 - 4, w, 8);
    });

    const gravelTex = createCanvasTexture(
      bag,
      128,
      128,
      (g, w, h) => {
        g.fillStyle = '#D6CFC2';
        g.fillRect(0, 0, w, h);
        for (let i = 0; i < 420; i++) {
          g.fillStyle = shadeHex('#D6CFC2', 0.8 + seededRandom(i * 9 + 2) * 0.28);
          g.fillRect(seededRandom(i * 5 + 3) * w, seededRandom(i * 11 + 7) * h, 4, 3);
        }
      },
      [2, 18]
    );

    const sidingTex = (col: string) =>
      createCanvasTexture(
        bag,
        128,
        128,
        (g, w, h) => {
          for (let i = 0; i < 8; i++) {
            const y = i * 16;
            g.fillStyle = shadeHex(col, 0.92 + (i % 2) * 0.08);
            g.fillRect(0, y, w, 14);
            g.fillStyle = shadeHex(col, 0.68);
            g.fillRect(0, y + 14, w, 2);
          }
        },
        [2, 2]
      );

    const checkerTex = (c1: string, c2: string, rep: [number, number]) =>
      createCanvasTexture(
        bag,
        128,
        128,
        (g, w, h) => {
          g.fillStyle = c1;
          g.fillRect(0, 0, w, h);
          g.fillStyle = c2;
          g.fillRect(0, 0, w / 2, h / 2);
          g.fillRect(w / 2, h / 2, w / 2, h / 2);
        },
        rep
      );

    const woodFloorTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        g.fillStyle = '#B87B4B';
        g.fillRect(0, 0, w, h);
        for (let row = 0; row < 8; row++) {
          const y = row * 32;
          g.fillStyle = shadeHex('#B87B4B', 0.88 + (row % 3) * 0.08);
          g.fillRect(0, y, w, 30);
          g.fillStyle = '#7C4D2B';
          g.fillRect(0, y + 30, w, 2);
          const seamX = ((row * 73) % 200) + 28;
          g.fillRect(seamX, y, 2, 30);
        }
      },
      [5, 5]
    );

    const cobbleTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        g.fillStyle = '#2B303B';
        g.fillRect(0, 0, w, h);
        for (let r = 0; r < 8; r++) {
          for (let c = 0; c < 8; c++) {
            const ox = (r % 2) * 16;
            const shade = 0.88 + seededRandom(r * 13 + c * 7) * 0.24;
            g.fillStyle = shadeHex('#475569', shade);
            g.beginPath();
            g.roundRect((c * 32 + ox) % w, r * 32 + 2, 28, 26, 5);
            g.fill();
          }
        }
      },
      [14, 14]
    );

    // Non-text graphical studio chart / whiteboard texture for lab_studio
    const whiteboardTex = createCanvasTexture(bag, 512, 256, (g, w, h) => {
      g.fillStyle = '#FFFFFF';
      g.fillRect(0, 0, w, h);
      g.strokeStyle = '#CBD5E1';
      g.lineWidth = 10;
      g.strokeRect(8, 8, w - 16, h - 16);
      // Clean colorful flowchart nodes (zero text!)
      const nodes = [
        { x: 48, y: 92, c: '#2563EB' },
        { x: 204, y: 54, c: '#10B981' },
        { x: 204, y: 138, c: '#F59E0B' },
        { x: 364, y: 92, c: '#2563EB' },
      ];
      g.strokeStyle = '#64748B';
      g.lineWidth = 6;
      g.beginPath();
      g.moveTo(148, 128);
      g.lineTo(204, 88);
      g.moveTo(148, 128);
      g.lineTo(204, 170);
      g.moveTo(304, 88);
      g.lineTo(364, 128);
      g.moveTo(304, 170);
      g.lineTo(364, 128);
      g.stroke();
      nodes.forEach((n) => {
        g.fillStyle = n.c;
        g.beginPath();
        g.roundRect(n.x, n.y, 100, 68, 14);
        g.fill();
        g.fillStyle = 'rgba(255,255,255,0.45)';
        g.fillRect(n.x + 16, n.y + 20, 68, 10);
        g.fillRect(n.x + 16, n.y + 38, 44, 10);
      });
    });

    const skyMat =
      setting === 'twilight_plaza'
        ? createSkyShaderMat(bag, '#1B2840', isPL ? '#F59E0B' : '#D98A4C', '#2A2E35')
        : createSkyShaderMat(
            bag,
            isPL ? '#2563EB' : '#2C5282',
            isPL ? '#93C5FD' : '#B9D6F2',
            isPL ? '#EFF6FF' : '#D6E4F0'
          );

    const mats = {
      skyMat,
      grass: phys({ map: grassPBR.map, normalMap: grassPBR.normalMap, roughnessMap: grassPBR.roughnessMap, aoMap: grassPBR.aoMap, roughness: 0.90, clearcoat: 0.08 }),
      road: phys({ map: roadPBR.map, normalMap: roadPBR.normalMap, roughnessMap: roadPBR.roughnessMap, aoMap: roadPBR.aoMap, aoMapIntensity: 0.85, roughness: 0.78, clearcoat: 0.22, clearcoatRoughness: 0.42 }),
      curb: phys({ map: sidewalkTex, roughness: 0.78, aoMap: cobblePBR.aoMap, aoMapIntensity: 0.35 }),
      cloud: std({ color: '#FFFFFF', roughness: 0.92, metalness: 0.0 }),
      trunk: std({ color: '#6D4C41', roughness: 0.88 }),
      pineA: phys({ color: isPL ? '#16A34A' : '#2E7D32', roughness: 0.82, clearcoat: 0.14, clearcoatRoughness: 0.55 }),
      pineB: phys({ color: isPL ? '#10B981' : '#388E3C', roughness: 0.80, clearcoat: 0.14, clearcoatRoughness: 0.55 }),
      leafC: phys({ color: isPL ? '#22C55E' : '#43A047', roughness: 0.78, clearcoat: 0.16, clearcoatRoughness: 0.5 }),
      houseA: phys({ map: sidingTex(isPL ? '#2563EB' : '#D96B4E'), normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.45, 0.45), roughness: 0.74, aoMap: woodPBR.aoMap, aoMapIntensity: 0.35 }),
      houseB: phys({ map: sidingTex(isPL ? '#10B981' : '#4A6FA5'), normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.45, 0.45), roughness: 0.74, aoMap: woodPBR.aoMap, aoMapIntensity: 0.35 }),
      houseC: phys({ map: sidingTex(isPL ? '#F59E0B' : '#C98A3C'), normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.45, 0.45), roughness: 0.74, aoMap: woodPBR.aoMap, aoMapIntensity: 0.35 }),
      roofSlate: phys({ map: shingleTex('#334155'), normalMap: brickSlatePBR.normalMap, normalScale: new THREE.Vector2(0.6, 0.6), roughness: 0.84 }),
      roofWarm: phys({ map: shingleTex('#7C2D12'), normalMap: brickWarmPBR.normalMap, normalScale: new THREE.Vector2(0.6, 0.6), roughness: 0.84 }),
      winDay: phys({ map: glassTex, roughness: 0.08, metalness: 0.18, clearcoat: 1.0, clearcoatRoughness: 0.04, ior: 1.5, reflectivity: 0.95, envMapIntensity: 1.65 }),
      winAmber: basic({ color: '#FBBF24' }),
      doorWood: phys({ color: '#9A3412', normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.5, 0.5), roughness: 0.55, clearcoat: 0.32, clearcoatRoughness: 0.3 }),
      doorAmber: phys({ color: '#E5A93C', normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.5, 0.5), roughness: 0.50, clearcoat: 0.35, clearcoatRoughness: 0.28 }),
      brass: phys({ color: '#D4A03E', roughness: 0.22, metalness: 0.82, clearcoat: 0.88, clearcoatRoughness: 0.12, envMapIntensity: 1.45 }),
      whiteTrim: phys({ color: '#F8FAFC', roughness: 0.48, clearcoat: 0.25 }),
      classFloor: phys({ map: checkerTex('#E2E8F0', '#4D72A8', [12, 12]), roughness: 0.28, clearcoat: 0.72, clearcoatRoughness: 0.16, envMapIntensity: 1.25 }),
      classWall: std({ color: isPL ? '#EFF6FF' : '#FEF3C7', roughness: 0.82 }),
      chalkboard: std({ color: '#14532D', roughness: 0.8 }),
      deskTop: phys({ color: '#D97706', normalMap: woodPBR.normalMap, roughness: 0.52, clearcoat: 0.45, clearcoatRoughness: 0.25 }),
      deskMetal: phys({ color: '#475569', roughness: 0.35, metalness: 0.55, clearcoat: 0.6 }),
      curtainRed: std({ color: '#B83A4B', roughness: 0.82 }),
      clockFace: basic({ color: '#FFFFFF' }),
      darkInk: phys({ color: '#1E293B', roughness: 0.38, metalness: 0.3, clearcoat: 0.55 }),
      busShell: phys({ color: isPL ? '#F59E0B' : '#D97706', roughness: 0.26, metalness: 0.18, clearcoat: 0.92, clearcoatRoughness: 0.08, envMapIntensity: 1.45 }),
      busInner: std({ color: '#F1F5F9', roughness: 0.75 }),
      busFloor: phys({ color: '#334155', roughness: 0.72, aoMap: roadPBR.aoMap }),
      busSeat: phys({ color: '#2563EB', roughness: 0.62, sheen: 0.3 }),
      busRail: phys({ color: '#CBD5E1', roughness: 0.2, metalness: 0.82, clearcoat: 0.8, envMapIntensity: 1.4 }),
      cobble: phys({ map: cobblePBR.map, normalMap: cobblePBR.normalMap, normalScale: new THREE.Vector2(0.32, 0.32), roughnessMap: cobblePBR.roughnessMap, aoMap: cobblePBR.aoMap, aoMapIntensity: 0.55, roughness: 0.86, clearcoat: 0.08, clearcoatRoughness: 0.55 }),
      brickSlate: phys({ map: brickSlatePBR.map, normalMap: brickSlatePBR.normalMap, normalScale: new THREE.Vector2(1.1, 1.1), roughnessMap: brickSlatePBR.roughnessMap, aoMap: brickSlatePBR.aoMap, aoMapIntensity: 0.82, roughness: 0.78 }),
      brickWarm: phys({ map: brickWarmPBR.map, normalMap: brickWarmPBR.normalMap, normalScale: new THREE.Vector2(1.1, 1.1), roughnessMap: brickWarmPBR.roughnessMap, aoMap: brickWarmPBR.aoMap, aoMapIntensity: 0.82, roughness: 0.78 }),
      moonCream: basic({ color: '#FEF3C7' }),
      waterPool: phys({ color: '#60A5FA', roughness: 0.10, metalness: 0.25, clearcoat: 1.0, clearcoatRoughness: 0.04, envMapIntensity: 1.6 }),
      carRed: phys({ color: '#C84B31', roughness: 0.18, metalness: 0.25, clearcoat: 0.96, clearcoatRoughness: 0.05, envMapIntensity: 1.55 }),
      carBlue: phys({ color: '#2563EB', roughness: 0.18, metalness: 0.25, clearcoat: 0.96, clearcoatRoughness: 0.05, envMapIntensity: 1.55 }),
      studioFloor: phys({ map: checkerTex('#EFF6FF', '#CBD5E1', [12, 12]), roughness: 0.24, clearcoat: 0.78, clearcoatRoughness: 0.12, envMapIntensity: 1.35 }),
      studioWall: std({ color: '#FFFFFF', roughness: 0.78 }),
      cobalt: phys({ color: '#2563EB', roughness: 0.32, clearcoat: 0.7 }),
      emerald: phys({ color: '#10B981', roughness: 0.38, clearcoat: 0.5 }),
      amber: phys({ color: '#F59E0B', roughness: 0.34, clearcoat: 0.65 }),
      whiteboard: basic({ map: whiteboardTex }),
      hardwood: phys({ map: woodPBR.map, normalMap: woodPBR.normalMap, normalScale: new THREE.Vector2(0.85, 0.85), roughnessMap: woodPBR.roughnessMap, aoMap: woodPBR.aoMap, aoMapIntensity: 0.7, roughness: 0.42, clearcoat: 0.58, clearcoatRoughness: 0.22, envMapIntensity: 1.2 }),
      homeWall: std({ color: isPL ? '#F8FAFC' : '#F4EBD9', roughness: 0.8 }),
      rug: std({ color: isPL ? '#2563EB' : '#B83A4B', roughness: 0.92 }),
      sofa: phys({ color: isPL ? '#3B82F6' : '#334155', roughness: 0.82, sheen: 0.45 }),
      gravel: phys({ map: gravelTex, normalMap: cobblePBR.normalMap, normalScale: new THREE.Vector2(0.45, 0.45), roughness: 0.88 }),
      benchWood: phys({ color: '#C2783C', normalMap: woodPBR.normalMap, roughness: 0.58, clearcoat: 0.32 }),
      flowerAmber: std({ color: '#F59E0B', roughness: 0.7 }),
      flowerCoral: std({ color: '#EC4899', roughness: 0.7 }),
      flowerBlue: std({ color: '#3B82F6', roughness: 0.7 }),
      lampGlow: trackMat(bag, new THREE.MeshBasicMaterial({ color: '#FDE68A', transparent: true, opacity: 0.16, depthWrite: false })),
    };

    return {
      bag,
      pbr: { grassPBR, snowPBR },
      geos: {
        skySphere,
        unitBox,
        unitCyl,
        unitSphere,
        unitCone,
        unitDisc,
        groundPlane,
        roadPlane,
        interiorFloorPlane,
        sunSphere,
        roofGeo,
      },
      mats,
    };
  }, [setting, isPL]);

  useEffect(() => {
    return () => {
      res.bag.geometries.forEach((g) => g.dispose());
      res.bag.materials.forEach((m) => m.dispose());
      res.bag.textures.forEach((t) => t.dispose());
    };
  }, [res]);

  const { geos, mats, pbr } = res;

  if (setting === 'classroom_warm') {
    const clockRot = -timeSec * 0.35;
    return (
      <group>
        <color attach="background" args={[isPL ? '#DCEBFA' : '#2C2621']} />
        {/* Floor & Walls */}
        <mesh
          geometry={geos.interiorFloorPlane}
          material={mats.classFloor}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        />
        <mesh geometry={geos.unitBox} material={mats.classWall} position={[0, 4, -7.5]} scale={[24, 8, 0.3]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.classWall} position={[-7.5, 4, 0]} scale={[0.3, 8, 24]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.classWall} position={[7.5, 4, 0]} scale={[0.3, 8, 24]} receiveShadow />

        {/* Chalkboard & Frame */}
        <mesh geometry={geos.unitBox} material={mats.trunk} position={[0, 4.05, -7.32]} scale={[5.4, 2.3, 0.14]} />
        <mesh geometry={geos.unitBox} material={mats.chalkboard} position={[0, 4.05, -7.24]} scale={[5.0, 1.9, 0.08]} />

        {/* Classroom Door */}
        <mesh geometry={geos.unitBox} material={mats.doorWood} position={[-4.6, 1.9, -7.30]} scale={[1.8, 3.8, 0.2]} />

        {/* Sunlit Window Frame + Curtain */}
        <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[7.35, 3.3, -1.5]} scale={[0.14, 3.45, 4.45]} />
        <mesh geometry={geos.unitBox} material={mats.winDay} position={[7.29, 3.3, -1.5]} scale={[0.12, 3.15, 4.15]} />
        <mesh geometry={geos.unitBox} material={mats.curtainRed} position={[7.18, 3.3, -0.3]} scale={[0.25, 3.4, 1.6]} />

        {/* Wall Clock */}
        <mesh
          geometry={geos.unitCyl}
          material={mats.clockFace}
          position={[4.6, 4.8, -7.28]}
          rotation={[Math.PI / 2, 0, 0]}
          scale={[0.62, 0.12, 0.62]}
        />
        <mesh
          geometry={geos.unitBox}
          material={mats.darkInk}
          position={[4.6, 4.92, -7.20]}
          rotation={[0, 0, clockRot]}
          scale={[0.07, 0.44, 0.12]}
        />

        {/* Student Desks */}
        {[-1, 0, 1].map((col) =>
          [0, 1].map((row) => (
            <group key={`desk_${row}_${col}`} position={[col * 2.5, 0, -2.8 + row * 2.6]}>
              <mesh geometry={geos.unitBox} material={mats.deskTop} position={[0, 1.05, 0]} scale={[1.4, 0.12, 0.9]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.deskMetal} position={[0, 0.5, 0]} scale={[1.1, 0.9, 0.7]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.68, 0.85]} scale={[1.0, 0.12, 0.75]} castShadow receiveShadow />
            </group>
          ))
        )}
      </group>
    );
  }

  if (setting === 'bus_interior') {
    const scrollZ = (timeSec * 8) % 24;
    const susp = computeVehicleSuspension(timeSec, 5.2, 16.0, 0.24, 19);
    const strapSway = Math.sin(timeSec * 3.2) * 0.12 + susp.rollZ * 1.4;
    return (
      <group>
        <VolumetricAtmosphere isDaylight={isPL} isTwilight={false} timeSec={timeSec} />
        {/* Moving organic trees visible through bus windows */}
        {[0, 1, 2, 3, 4].map((i) => {
          const z = ((i * 12 + scrollZ) % 60) - 35;
          return (
            <group key={`bus_tree_${i}`}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[-5.5, 1.0, z]} scale={[0.24, 2.2, 0.24]} />
              <mesh geometry={geos.unitSphere} material={mats.pineA} position={[-5.5, 2.7, z]} scale={[1.35, 1.25, 1.35]} />
              <mesh geometry={geos.unitSphere} material={mats.leafC} position={[-5.1, 3.3, z - 0.3]} scale={[0.95, 0.9, 0.95]} />
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[5.5, 1.0, z - 4]} scale={[0.24, 2.2, 0.24]} />
              <mesh geometry={geos.unitSphere} material={mats.pineB} position={[5.5, 2.7, z - 4]} scale={[1.35, 1.25, 1.35]} />
              <mesh geometry={geos.unitSphere} material={mats.pineA} position={[5.1, 3.3, z - 4.3]} scale={[0.9, 0.85, 0.9]} />
            </group>
          );
        })}

        {/* Spring-Damper Bus Cabin Suspension Chassis */}
        <group position={[0, susp.chassisY * 0.65, 0]} rotation={[susp.pitchX * 0.55, 0, susp.rollZ * 0.7]}>
          {/* Bus Floor, Ceiling, Lower Walls & Pillar Frames */}
          <mesh geometry={geos.unitBox} material={mats.busFloor} position={[0, 0, -2]} scale={[3.8, 0.2, 16]} receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.busInner} position={[0, 3.3, -2]} scale={[3.8, 0.22, 16]} />
          <mesh geometry={geos.unitBox} material={mats.busShell} position={[-1.85, 0.65, -2]} scale={[0.18, 1.3, 16]} receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.busShell} position={[1.85, 0.65, -2]} scale={[0.18, 1.3, 16]} receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.busShell} position={[0, 1.65, -9.8]} scale={[3.8, 3.3, 0.3]} />

          {/* Window Pillars */}
          {[-7, -4, -1, 2, 5].map((z) => (
            <group key={`pillar_${z}`}>
              <mesh geometry={geos.unitBox} material={mats.busInner} position={[-1.85, 2.25, z]} scale={[0.18, 2.0, 0.32]} />
              <mesh geometry={geos.unitBox} material={mats.busInner} position={[1.85, 2.25, z]} scale={[0.18, 2.0, 0.32]} />
            </group>
          ))}

          {/* Overhead Handrails & Swaying Straps */}
          <mesh geometry={geos.unitCyl} material={mats.busRail} position={[-0.75, 2.85, -2]} rotation={[Math.PI / 2, 0, 0]} scale={[0.04, 14, 0.04]} />
          <mesh geometry={geos.unitCyl} material={mats.busRail} position={[0.75, 2.85, -2]} rotation={[Math.PI / 2, 0, 0]} scale={[0.04, 14, 0.04]} />
          {[-4, -1.5, 1.0].map((z, idx) => (
            <mesh
              key={`strap_${idx}`}
              geometry={geos.unitBox}
              material={mats.darkInk}
              position={[-0.75, 2.55, z]}
              rotation={[strapSway, 0, strapSway * 0.6]}
              scale={[0.08, 0.45, 0.08]}
            />
          ))}

          {/* Rows of Bus Seats (flanked along windows, clear foreground stage for cast) */}
          {[-6.4, -4.0, -1.6].map((z) => (
            <group key={`seat_row_${z}`}>
              {/* Left Window Seat */}
              <mesh geometry={geos.unitBox} material={mats.busSeat} position={[-1.42, 0.55, z]} scale={[0.74, 0.25, 0.85]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.busSeat} position={[-1.42, 1.05, z - 0.34]} scale={[0.74, 0.95, 0.16]} castShadow />
              {/* Right Window Seat */}
              <mesh geometry={geos.unitBox} material={mats.busSeat} position={[1.42, 0.55, z]} scale={[0.74, 0.25, 0.85]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.busSeat} position={[1.42, 1.05, z - 0.34]} scale={[0.74, 0.95, 0.16]} castShadow />
            </group>
          ))}
        </group>
      </group>
    );
  }

  if (setting === 'twilight_plaza') {
    return (
      <group>
        <fogExp2 attach="fog" args={['#1B2848', 0.015]} />
        <VolumetricAtmosphere isDaylight={isPL} isTwilight={true} timeSec={timeSec} sunDirection={[0.35, 0.42, -0.82]} />

        {/* Cobblestone Plaza Ground with Normal + AO Relief */}
        <mesh geometry={geos.groundPlane} material={mats.cobble} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />

        {/* Soft Snow Drift Pockets along Outer Plaza Borders with Real Deformation */}
        <DeformableSnowField snowPBR={pbr.snowPBR} position={[-5.2, 0.02, -4.5]} width={3.6} depth={14} timeSec={timeSec} tracks={castTracks} />
        <DeformableSnowField snowPBR={pbr.snowPBR} position={[5.2, 0.02, -4.5]} width={3.6} depth={14} timeSec={timeSec} tracks={castTracks} />

        {/* Tiered Stone Fountain with Ray-Traced Fresnel Water Basin */}
        <mesh geometry={geos.unitCyl} material={mats.curb} position={[0, 0.35, -6.2]} scale={[2.55, 0.7, 2.55]} castShadow receiveShadow />
        <RaytracedWaterDisc position={[0, 0.72, -6.2]} radius={2.28} timeSec={timeSec} />
        <mesh geometry={geos.unitCyl} material={mats.curb} position={[0, 1.15, -6.2]} scale={[0.55, 1.3, 0.55]} castShadow />
        <mesh geometry={geos.unitSphere} material={mats.brass} position={[0, 1.95, -6.2]} scale={[0.28, 0.28, 0.28]} castShadow />

        {/* Detailed Brick Storefronts with Awnings, Mullioned Windows & Warm Tungsten Interior Glow */}
        {[-1, 1].map((side) =>
          [0, 1, 2].map((idx) => {
            const x = side * 7.8;
            const z = -idx * 8.5 - 3;
            return (
              <group key={`plaza_b_${side}_${idx}`} position={[x, 0, z]}>
                <mesh
                  geometry={geos.unitBox}
                  material={idx % 2 === 0 ? mats.brickSlate : mats.brickWarm}
                  position={[0, 2.6, 0]}
                  scale={[4.6, 5.2, 5.6]}
                  castShadow
                  receiveShadow
                />
                {/* Cornice Roof Trim */}
                <mesh geometry={geos.unitBox} material={mats.curb} position={[0, 5.3, 0]} scale={[4.9, 0.28, 5.9]} castShadow />
                {/* Recessed Mullioned Warm Windows */}
                <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[side * -2.30, 2.35, -1.25]} scale={[0.14, 1.38, 1.38]} />
                <mesh geometry={geos.unitBox} material={mats.winAmber} position={[side * -2.34, 2.35, -1.25]} scale={[0.08, 1.15, 1.15]} />
                <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[side * -2.30, 2.35, 1.25]} scale={[0.14, 1.38, 1.38]} />
                <mesh geometry={geos.unitBox} material={mats.winAmber} position={[side * -2.34, 2.35, 1.25]} scale={[0.08, 1.15, 1.15]} />
                {/* Storefront Striped Awning & Recessed Entry Door */}
                <mesh geometry={geos.unitBox} material={idx % 2 === 0 ? mats.curtainRed : mats.doorAmber} position={[side * -2.65, 2.05, 0]} rotation={[0, 0, side * 0.25]} scale={[0.95, 0.14, 2.6]} castShadow />
                <mesh geometry={geos.unitBox} material={mats.doorWood} position={[side * -2.32, 0.98, 0]} scale={[0.12, 1.96, 1.05]} />
              </group>
            );
          })
        )}

        {/* Cast-Iron Streetlamps with Lantern Caps & Warm Ground Light Pools */}
        {[-4.2, 4.2].map((x) =>
          [-1, -9].map((z) => (
            <group key={`lamp_${x}_${z}`} position={[x, 0, z]}>
              <mesh geometry={geos.unitCyl} material={mats.darkInk} position={[0, 0.35, 0]} scale={[0.20, 0.7, 0.20]} castShadow />
              <mesh geometry={geos.unitCyl} material={mats.darkInk} position={[0, 2.25, 0]} scale={[0.09, 4.3, 0.09]} castShadow />
              <mesh geometry={geos.unitSphere} material={mats.winAmber} position={[0, 4.45, 0]} scale={[0.26, 0.32, 0.26]} />
              <mesh geometry={geos.unitCone} material={mats.darkInk} position={[0, 4.76, 0]} scale={[0.38, 0.24, 0.38]} />
              <mesh geometry={geos.unitDisc} material={mats.lampGlow} position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[2.6, 2.6, 1]} />
            </group>
          ))
        )}
      </group>
    );
  }

  if (setting === 'lab_studio') {
    return (
      <group>
        <color attach="background" args={['#DBEAFE']} />
        {/* Crisp Daylight Studio Floor & White Walls */}
        <mesh geometry={geos.interiorFloorPlane} material={mats.studioFloor} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.studioWall} position={[0, 4, -7.8]} scale={[26, 8, 0.3]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.studioWall} position={[-8.2, 4, 0]} scale={[0.3, 8, 24]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.studioWall} position={[8.2, 4, 0]} scale={[0.3, 8, 24]} receiveShadow />

        {/* Colorful Daylight Accent Trim Stripes */}
        <mesh geometry={geos.unitBox} material={mats.cobalt} position={[0, 0.25, -7.6]} scale={[24, 0.5, 0.1]} />
        <mesh geometry={geos.unitBox} material={mats.emerald} position={[-8.0, 0.25, 0]} scale={[0.1, 0.5, 22]} />

        {/* Large Daylight Window */}
        <mesh geometry={geos.unitBox} material={mats.winDay} position={[-8.02, 3.6, -2.0]} scale={[0.12, 3.4, 5.2]} />

        {/* Clean Non-Text Flowchart Whiteboard */}
        <mesh geometry={geos.unitBox} material={mats.deskMetal} position={[0, 3.4, -7.6]} scale={[5.6, 2.8, 0.12]} />
        <mesh geometry={geos.unitBox} material={mats.whiteboard} position={[0, 3.4, -7.52]} scale={[5.2, 2.5, 0.08]} />

        {/* Creator Studio Workbench & Dual Monitors */}
        <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.95, -4.4]} scale={[3.8, 0.14, 1.3]} castShadow receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.darkInk} position={[-1.5, 0.45, -4.4]} scale={[0.16, 0.9, 1.0]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.darkInk} position={[1.5, 0.45, -4.4]} scale={[0.16, 0.9, 1.0]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.darkInk} position={[-0.75, 1.55, -4.6]} scale={[1.25, 0.8, 0.08]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.cobalt} position={[-0.75, 1.55, -4.55]} scale={[1.1, 0.66, 0.02]} />
        <mesh geometry={geos.unitBox} material={mats.darkInk} position={[0.75, 1.55, -4.6]} scale={[1.25, 0.8, 0.08]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.emerald} position={[0.75, 1.55, -4.55]} scale={[1.1, 0.66, 0.02]} />

        {/* Potted Studio Ficus Plants (curved pot + layered spherical canopy) */}
        {[-4.5, 4.5].map((x) => (
          <group key={`plant_${x}`} position={[x, 0, -5.8]}>
            <mesh geometry={geos.unitCyl} material={mats.doorWood} position={[0, 0.35, 0]} scale={[0.38, 0.7, 0.38]} castShadow />
            <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 0.78, 0]} scale={[0.08, 0.4, 0.08]} />
            <mesh geometry={geos.unitSphere} material={mats.emerald} position={[0, 1.18, 0]} scale={[0.52, 0.48, 0.52]} castShadow />
            <mesh geometry={geos.unitSphere} material={mats.leafC} position={[0.24, 1.05, 0.18]} scale={[0.34, 0.32, 0.34]} castShadow />
            <mesh geometry={geos.unitSphere} material={mats.pineA} position={[-0.22, 1.08, -0.14]} scale={[0.32, 0.30, 0.32]} castShadow />
          </group>
        ))}
      </group>
    );
  }

  if (setting === 'home_living') {
    return (
      <group>
        <color attach="background" args={[isPL ? '#E0F2FE' : '#2C2621']} />
        <mesh geometry={geos.interiorFloorPlane} material={mats.hardwood} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.homeWall} position={[0, 4, -7.2]} scale={[24, 8, 0.3]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.homeWall} position={[-7.5, 4, 0]} scale={[0.3, 8, 22]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.homeWall} position={[7.5, 4, 0]} scale={[0.3, 8, 22]} receiveShadow />

        {/* Cozy Area Rug */}
        <mesh geometry={geos.unitBox} material={mats.rug} position={[0, 0.02, -1.6]} scale={[5.6, 0.04, 4.0]} receiveShadow />

        {/* Plush Sofa */}
        <mesh geometry={geos.unitBox} material={mats.sofa} position={[0, 0.42, -3.8]} scale={[3.8, 0.72, 1.3]} castShadow receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.sofa} position={[0, 1.05, -4.35]} scale={[3.8, 0.9, 0.32]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.amber} position={[-1.25, 0.92, -3.8]} scale={[0.5, 0.48, 0.32]} castShadow />
        <mesh geometry={geos.unitBox} material={mats.amber} position={[1.25, 0.92, -3.8]} scale={[0.5, 0.48, 0.32]} castShadow />

        {/* Coffee Table */}
        <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.48, -1.8]} scale={[2.0, 0.12, 1.0]} castShadow receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.trunk} position={[-0.8, 0.22, -1.8]} scale={[0.14, 0.44, 0.8]} />
        <mesh geometry={geos.unitBox} material={mats.trunk} position={[0.8, 0.22, -1.8]} scale={[0.14, 0.44, 0.8]} />

        {/* Standing Lamp & Window */}
        <mesh geometry={geos.unitCyl} material={mats.darkInk} position={[3.2, 1.35, -4.2]} scale={[0.07, 2.7, 0.07]} castShadow />
        <mesh geometry={geos.unitCyl} material={mats.winAmber} position={[3.2, 2.75, -4.2]} scale={[0.45, 0.6, 0.45]} />
        <mesh geometry={geos.unitBox} material={mats.winDay} position={[-7.32, 3.3, -2.0]} scale={[0.15, 2.8, 3.6]} />
        <mesh geometry={geos.unitBox} material={mats.doorWood} position={[4.5, 1.9, -7.0]} scale={[1.7, 3.8, 0.2]} />
      </group>
    );
  }

  if (setting === 'park_path') {
    const cloudShift = (timeSec * 0.45) % 48;
    return (
      <group>
        <fogExp2 attach="fog" args={[isPL ? '#93C5FD' : '#7CB9F2', 0.011]} />
        <VolumetricAtmosphere isDaylight={isPL} isTwilight={false} timeSec={timeSec} />

        {/* Drifting Fluffy Subdivided Volumetric Clouds */}
        {[-20, -6, 8, 22].map((x, idx) => {
          const cx = ((x + cloudShift + 28) % 56) - 28;
          const cy = 16 + (idx % 2) * 2.5;
          const cz = -34 - idx * 4;
          return (
            <group key={`pcloud_${idx}`} position={[cx, cy, cz]}>
              <mesh geometry={geos.unitSphere} material={mats.cloud} scale={[2.8, 1.25, 1.6]} />
              <mesh geometry={geos.unitSphere} material={mats.cloud} position={[-1.9, -0.2, 0.2]} scale={[1.8, 0.95, 1.3]} />
              <mesh geometry={geos.unitSphere} material={mats.cloud} position={[2.0, -0.15, -0.1]} scale={[1.9, 1.0, 1.3]} />
            </group>
          );
        })}

        {/* Displaced Procedural FBM Terrain + Gravel Footpath */}
        <ProceduralTerrain grassPBR={pbr.grassPBR} isDaylight={isPL} />
        <mesh geometry={geos.unitBox} material={mats.gravel} position={[0, 0.02, -8]} scale={[3.8, 0.04, 110]} receiveShadow />

        {/* Interactive Deformable Snowdrifts along Park Path Verges */}
        <DeformableSnowField snowPBR={pbr.snowPBR} position={[-2.9, 0.02, -1.5]} width={3.4} depth={14} timeSec={timeSec} tracks={castTracks} />
        <DeformableSnowField snowPBR={pbr.snowPBR} position={[2.9, 0.02, -1.5]} width={3.4} depth={14} timeSec={timeSec} tracks={castTracks} />

        {/* Detailed Slatted Park Bench */}
        <group position={[2.2, 0, -2.4]} rotation={[0, -0.35, 0]}>
          <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.52, 0]} scale={[1.95, 0.1, 0.62]} castShadow receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.96, -0.26]} scale={[1.95, 0.42, 0.08]} castShadow />
          <mesh geometry={geos.unitBox} material={mats.darkInk} position={[-0.86, 0.36, 0]} scale={[0.08, 0.72, 0.58]} />
          <mesh geometry={geos.unitBox} material={mats.darkInk} position={[0.86, 0.36, 0]} scale={[0.08, 0.72, 0.58]} />
        </group>

        {/* Organic Clustered Foliage Trees & Flowerbeds */}
        {[-1, 1].map((side) =>
          [0, 1, 2, 3].map((i) => {
            const x = side * (4.4 + (i % 2) * 1.4);
            const z = -i * 8 - 1.5;
            return (
              <group key={`ptree_${side}_${i}`} position={[x, 0, z]}>
                <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 1.05, 0]} scale={[0.28, 2.1, 0.28]} castShadow />
                <mesh geometry={geos.unitSphere} material={i % 2 === 0 ? mats.pineA : mats.pineB} position={[0, 2.55, 0]} scale={[1.42, 1.28, 1.42]} castShadow />
                <mesh geometry={geos.unitSphere} material={mats.leafC} position={[0.55, 2.25, 0.45]} scale={[0.95, 0.88, 0.95]} castShadow />
                <mesh geometry={geos.unitSphere} material={mats.pineB} position={[-0.5, 2.95, -0.35]} scale={[0.9, 0.85, 0.9]} castShadow />
                {/* Leafy Flower Bush + Colored Blossoms */}
                <mesh geometry={geos.unitSphere} material={mats.pineA} position={[side * -1.4, 0.22, 1.2]} scale={[0.45, 0.3, 0.45]} castShadow />
                <mesh
                  geometry={geos.unitSphere}
                  material={i % 3 === 0 ? mats.flowerAmber : i % 3 === 1 ? mats.flowerCoral : mats.flowerBlue}
                  position={[side * -1.4, 0.40, 1.2]}
                  scale={[0.22, 0.16, 0.22]}
                />
              </group>
            );
          })
        )}
      </group>
    );
  }

  // Default: 'daylight_town' — rich stylized neighborhood with FBM terrain, snow drifts, clearcoat cars w/ suspension
  const cloudDrift = (timeSec * 0.4) % 48;
  const car1Susp = computeVehicleSuspension(timeSec, 1.4, 15.0, 0.3, 5);
  const car2Susp = computeVehicleSuspension(timeSec + 0.7, 1.4, 14.5, 0.3, 13);
  return (
    <group>
      <fogExp2 attach="fog" args={[isPL ? '#93C5FD' : '#8CC2F0', 0.011]} />
      <VolumetricAtmosphere isDaylight={isPL} isTwilight={false} timeSec={timeSec} />

      {/* Drifting Fluffy Volumetric Clouds */}
      {[-22, -9, 4, 17].map((x, idx) => {
        const cx = ((x + cloudDrift + 28) % 56) - 28;
        const cy = 16 + (idx % 2) * 2.5;
        const cz = -34 - idx * 5;
        return (
          <group key={`cloud_${idx}`} position={[cx, cy, cz]}>
            <mesh geometry={geos.unitSphere} material={mats.cloud} scale={[2.7, 1.2, 1.5]} />
            <mesh geometry={geos.unitSphere} material={mats.cloud} position={[-1.8, -0.2, 0.15]} scale={[1.7, 0.9, 1.2]} />
            <mesh geometry={geos.unitSphere} material={mats.cloud} position={[1.9, -0.15, -0.1]} scale={[1.8, 0.95, 1.25]} />
          </group>
        );
      })}

      {/* Procedural FBM Rolling Hills + Normal-Mapped Asphalt Road + Textured Sidewalks */}
      <ProceduralTerrain grassPBR={pbr.grassPBR} isDaylight={isPL} />
      <mesh geometry={geos.roadPlane} material={mats.road} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, -10]} receiveShadow />
      <mesh geometry={geos.unitBox} material={mats.curb} position={[-4.05, 0.06, -10]} scale={[1.1, 0.12, 120]} receiveShadow />
      <mesh geometry={geos.unitBox} material={mats.curb} position={[4.05, 0.06, -10]} scale={[1.1, 0.12, 120]} receiveShadow />

      {/* Soft Deformable Yard Snow Banks along Lawn Margins */}
      <DeformableSnowField snowPBR={pbr.snowPBR} position={[-5.1, 0.02, -2.5]} width={2.8} depth={16} timeSec={timeSec} tracks={castTracks} />
      <DeformableSnowField snowPBR={pbr.snowPBR} position={[5.1, 0.02, -2.5]} width={2.8} depth={16} timeSec={timeSec} tracks={castTracks} />

      {/* Clearcoat Neighborhood Sedans with Spring-Damper Suspension Physics */}
      <group position={[-2.45, 0, -5.8]}>
        <group position={[0, car1Susp.chassisY, 0]} rotation={[car1Susp.pitchX, 0, car1Susp.rollZ]}>
          <mesh geometry={geos.unitBox} material={mats.carRed} position={[0, 0.42, 0]} scale={[1.45, 0.56, 2.95]} castShadow receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.carRed} position={[0, 0.90, -0.12]} scale={[1.22, 0.48, 1.55]} castShadow />
          <mesh geometry={geos.unitBox} material={mats.winDay} position={[0, 0.90, -0.12]} scale={[1.24, 0.36, 1.32]} />
        </group>
        {[
          [-0.72, -0.95, 0],
          [0.72, -0.95, 1],
          [-0.72, 0.95, 2],
          [0.72, 0.95, 3],
        ].map(([wx, wz, wi]) => (
          <mesh key={`w1_${wx}_${wz}`} geometry={geos.unitCyl} material={mats.darkInk} position={[wx, 0.24 + car1Susp.wheelBounce[wi], wz]} rotation={[0, 0, Math.PI / 2]} scale={[0.24, 0.16, 0.24]} castShadow />
        ))}
      </group>
      <group position={[2.45, 0, -14.2]} rotation={[0, Math.PI, 0]}>
        <group position={[0, car2Susp.chassisY, 0]} rotation={[car2Susp.pitchX, 0, car2Susp.rollZ]}>
          <mesh geometry={geos.unitBox} material={mats.carBlue} position={[0, 0.42, 0]} scale={[1.45, 0.56, 2.95]} castShadow receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.carBlue} position={[0, 0.90, -0.12]} scale={[1.22, 0.48, 1.55]} castShadow />
          <mesh geometry={geos.unitBox} material={mats.winDay} position={[0, 0.90, -0.12]} scale={[1.24, 0.36, 1.32]} />
        </group>
        {[
          [-0.72, -0.95, 0],
          [0.72, -0.95, 1],
          [-0.72, 0.95, 2],
          [0.72, 0.95, 3],
        ].map(([wx, wz, wi]) => (
          <mesh key={`w2_${wx}_${wz}`} geometry={geos.unitCyl} material={mats.darkInk} position={[wx, 0.24 + car2Susp.wheelBounce[wi], wz]} rotation={[0, 0, Math.PI / 2]} scale={[0.24, 0.16, 0.24]} castShadow />
        ))}
      </group>

      {/* Suburban Houses (Gabled Shingled Roofs, Chimneys, Mullioned Windows, Porch Steps) & Organic Trees */}
      {[0, 1, 2, 3].map((i) => {
        const wallL = i % 3 === 0 ? mats.houseA : i % 3 === 1 ? mats.houseB : mats.houseC;
        const wallR = (i + 1) % 3 === 0 ? mats.houseA : (i + 1) % 3 === 1 ? mats.houseB : mats.houseC;
        const roofM = i % 2 === 0 ? mats.roofSlate : mats.roofWarm;
        const doorM = i % 2 === 0 ? mats.doorAmber : mats.doorWood;
        return (
          <group key={`block_${i}`}>
            {/* Left Detailed House */}
            <group position={[-7.8, 0, -i * 9 - 2]} rotation={[0, Math.PI / 2, 0]}>
              <mesh geometry={geos.unitBox} material={mats.brickSlate} position={[0, 0.18, 0]} scale={[5.0, 0.36, 4.6]} receiveShadow />
              <mesh geometry={geos.unitBox} material={wallL} position={[0, 1.78, 0]} scale={[4.8, 3.05, 4.4]} castShadow receiveShadow />
              <mesh geometry={geos.roofGeo} material={roofM} position={[0, 3.25, -2.42]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.brickWarm} position={[1.4, 4.35, -0.8]} scale={[0.55, 1.2, 0.55]} castShadow />
              {/* Porch & Paneled Door */}
              <mesh geometry={geos.unitBox} material={mats.curb} position={[0, 0.12, 2.45]} scale={[1.5, 0.24, 0.7]} receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[0, 1.15, 2.21]} scale={[1.15, 2.05, 0.10]} />
              <mesh geometry={geos.unitBox} material={doorM} position={[0, 1.12, 2.24]} scale={[0.96, 1.92, 0.12]} />
              <mesh geometry={geos.unitSphere} material={mats.brass} position={[0.32, 1.05, 2.32]} scale={[0.06, 0.06, 0.06]} />
              {/* Mullioned Reflective Windows + Flower Sills */}
              {[-1.45, 1.45].map((wx) => (
                <group key={`lwin_${wx}`}>
                  <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[wx, 1.95, 2.21]} scale={[0.96, 0.96, 0.10]} />
                  <mesh geometry={geos.unitBox} material={mats.winDay} position={[wx, 1.95, 2.24]} scale={[0.80, 0.80, 0.12]} />
                  <mesh geometry={geos.unitBox} material={mats.trunk} position={[wx, 1.42, 2.32]} scale={[0.94, 0.16, 0.24]} />
                </group>
              ))}
            </group>

            {/* Right Detailed House */}
            <group position={[7.8, 0, -i * 9 - 5]} rotation={[0, -Math.PI / 2, 0]}>
              <mesh geometry={geos.unitBox} material={mats.brickSlate} position={[0, 0.18, 0]} scale={[5.0, 0.36, 4.6]} receiveShadow />
              <mesh geometry={geos.unitBox} material={wallR} position={[0, 1.78, 0]} scale={[4.8, 3.05, 4.4]} castShadow receiveShadow />
              <mesh geometry={geos.roofGeo} material={roofM} position={[0, 3.25, -2.42]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.brickWarm} position={[-1.4, 4.35, -0.8]} scale={[0.55, 1.2, 0.55]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.curb} position={[0, 0.12, 2.45]} scale={[1.5, 0.24, 0.7]} receiveShadow />
              <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[0, 1.15, 2.21]} scale={[1.15, 2.05, 0.10]} />
              <mesh geometry={geos.unitBox} material={doorM} position={[0, 1.12, 2.24]} scale={[0.96, 1.92, 0.12]} />
              <mesh geometry={geos.unitSphere} material={mats.brass} position={[0.32, 1.05, 2.32]} scale={[0.06, 0.06, 0.06]} />
              {[-1.45, 1.45].map((wx) => (
                <group key={`rwin_${wx}`}>
                  <mesh geometry={geos.unitBox} material={mats.whiteTrim} position={[wx, 1.95, 2.21]} scale={[0.96, 0.96, 0.10]} />
                  <mesh geometry={geos.unitBox} material={mats.winDay} position={[wx, 1.95, 2.24]} scale={[0.80, 0.80, 0.12]} />
                  <mesh geometry={geos.unitBox} material={mats.trunk} position={[wx, 1.42, 2.32]} scale={[0.94, 0.16, 0.24]} />
                </group>
              ))}
            </group>

            {/* Layered Organic Neighborhood Trees */}
            <group position={[-5.1, 0, -i * 9 + 2]}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 0.95, 0]} scale={[0.26, 1.9, 0.26]} castShadow />
              {i % 2 === 0 ? (
                <>
                  <mesh geometry={geos.unitCone} material={mats.pineA} position={[0, 2.15, 0]} scale={[1.45, 1.65, 1.45]} castShadow />
                  <mesh geometry={geos.unitCone} material={mats.pineB} position={[0, 3.05, 0]} scale={[1.05, 1.35, 1.05]} castShadow />
                </>
              ) : (
                <>
                  <mesh geometry={geos.unitSphere} material={mats.pineA} position={[0, 2.45, 0]} scale={[1.35, 1.22, 1.35]} castShadow />
                  <mesh geometry={geos.unitSphere} material={mats.leafC} position={[0.45, 2.2, 0.3]} scale={[0.85, 0.8, 0.85]} castShadow />
                </>
              )}
            </group>
            <group position={[5.1, 0, -i * 9 - 1]}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 0.95, 0]} scale={[0.24, 1.8, 0.24]} castShadow />
              {i % 2 === 1 ? (
                <>
                  <mesh geometry={geos.unitCone} material={mats.pineB} position={[0, 2.05, 0]} scale={[1.35, 1.55, 1.35]} castShadow />
                  <mesh geometry={geos.unitCone} material={mats.pineA} position={[0, 2.9, 0]} scale={[0.98, 1.25, 0.98]} castShadow />
                </>
              ) : (
                <>
                  <mesh geometry={geos.unitSphere} material={mats.pineB} position={[0, 2.35, 0]} scale={[1.25, 1.15, 1.25]} castShadow />
                  <mesh geometry={geos.unitSphere} material={mats.leafC} position={[-0.4, 2.1, 0.25]} scale={[0.8, 0.76, 0.8]} castShadow />
                </>
              )}
            </group>
          </group>
        );
      })}
    </group>
  );
};
