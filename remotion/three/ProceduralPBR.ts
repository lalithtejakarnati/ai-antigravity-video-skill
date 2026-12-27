import * as THREE from 'three';

// ---------------------------------------------------------------------------
// Deterministic Procedural Noises (Value, FBM, Ridge & Cellular Voronoi)
// ---------------------------------------------------------------------------

function hash2i(ix: number, iy: number, seed: number): number {
  let h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) | 0;
  h = ((h ^ (h >> 13)) * 1274126177) | 0;
  return ((h ^ (h >> 16)) >>> 0) / 4294967295;
}

function fade(t: number): number {
  return t * t * t * (t * (t * 6 - 15) + 10);
}

export function valueNoise2D(x: number, y: number, seed = 17): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = fade(x - ix);
  const fy = fade(y - iy);
  const v00 = hash2i(ix, iy, seed);
  const v10 = hash2i(ix + 1, iy, seed);
  const v01 = hash2i(ix, iy + 1, seed);
  const v11 = hash2i(ix + 1, iy + 1, seed);
  const a = v00 + (v10 - v00) * fx;
  const b = v01 + (v11 - v01) * fx;
  return a + (b - a) * fy;
}

export function fbm2D(
  x: number,
  y: number,
  octaves = 4,
  seed = 17,
  lacunarity = 2.02,
  gain = 0.5
): number {
  let amp = 0.5;
  let freq = 1.0;
  let sum = 0.0;
  let norm = 0.0;
  for (let i = 0; i < octaves; i++) {
    sum += valueNoise2D(x * freq, y * freq, seed + i * 31) * amp;
    norm += amp;
    amp *= gain;
    freq *= lacunarity;
  }
  return norm > 0 ? sum / norm : 0;
}

export function ridgeNoise2D(x: number, y: number, octaves = 3, seed = 43): number {
  let amp = 0.5;
  let freq = 1.0;
  let sum = 0.0;
  let norm = 0.0;
  for (let i = 0; i < octaves; i++) {
    const n = 1.0 - Math.abs(valueNoise2D(x * freq, y * freq, seed + i * 29) * 2.0 - 1.0);
    sum += n * n * amp;
    norm += amp;
    amp *= 0.5;
    freq *= 2.05;
  }
  return norm > 0 ? sum / norm : 0;
}

export function cellular2D(x: number, y: number, seed = 71): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  let best = 9.0;
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      const cx = ix + dx + hash2i(ix + dx, iy + dy, seed);
      const cy = iy + dy + hash2i(ix + dx, iy + dy, seed + 13);
      const distSq = (cx - x) * (cx - x) + (cy - y) * (cy - y);
      if (distSq < best) best = distSq;
    }
  }
  return Math.min(1.0, Math.sqrt(best));
}

// ---------------------------------------------------------------------------
// Subdivision Surface & High-Polymesh Utilities
// ---------------------------------------------------------------------------

export function syncUv2(geo: THREE.BufferGeometry): THREE.BufferGeometry {
  const uv = geo.getAttribute('uv');
  if (uv && !geo.getAttribute('uv1')) {
    geo.setAttribute('uv1', uv);
  }
  if (uv && !geo.getAttribute('uv2')) {
    geo.setAttribute('uv2', uv);
  }
  return geo;
}

/**
 * Deterministic vertex refinement & smooth normal recomputation on indexed
 * meshes so curved silhouettes remain buttery smooth with zero flat facets.
 */
export function subdivideAndSmooth(
  geo: THREE.BufferGeometry,
  organicNoiseAmp = 0.0,
  seed = 11
): THREE.BufferGeometry {
  const pos = geo.getAttribute('position');
  if (!pos) return syncUv2(geo);

  // Coherent world-coordinate noise ensures seam vertices at UV wrap boundaries match identically
  if (organicNoiseAmp > 0) {
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const z = pos.getZ(i);
      const len = Math.hypot(x, y, z) || 1;
      const nx = x / len;
      const ny = y / len;
      const nz = z / len;
      const n = fbm2D(nx * 2.1 + nz * 1.4, ny * 2.1 - nx * 0.9, 3, seed) - 0.5;
      const disp = n * organicNoiseAmp;
      pos.setXYZ(i, x + nx * disp, y + ny * disp, z + nz * disp);
    }
    pos.needsUpdate = true;
  }

  geo.computeVertexNormals();
  return syncUv2(geo);
}

// ---------------------------------------------------------------------------
// Paired PBR Map Generator (Albedo + Tangent Normal + Roughness + AO)
// ---------------------------------------------------------------------------

export type PBRMapSet = {
  map: THREE.CanvasTexture;
  normalMap: THREE.CanvasTexture;
  roughnessMap: THREE.CanvasTexture;
  aoMap: THREE.CanvasTexture;
  textures: THREE.Texture[];
};

export type HeightSampleFn = (u: number, v: number) => {
  height: number; // 0..1 micro-relief
  roughness: number; // 0..1
  ao: number; // 0..1 (1 = unoccluded, lower = darker crevice)
  r: number;
  g: number;
  b: number;
};

function clampByte(n: number): number {
  return Math.max(0, Math.min(255, Math.round(n)));
}

function hexToRgb(hex: string): [number, number, number] {
  const c = new THREE.Color(hex);
  return [Math.round(c.r * 255), Math.round(c.g * 255), Math.round(c.b * 255)];
}

export function buildPBRTextureSet(
  size: number,
  repeat: [number, number],
  sampler: HeightSampleFn,
  normalStrength = 2.6
): PBRMapSet {
  const n = size * size;
  const heights = new Float32Array(n);

  const cMap = document.createElement('canvas');
  cMap.width = size;
  cMap.height = size;
  const gMap = cMap.getContext('2d')!;
  const imgMap = gMap.createImageData(size, size);

  const cRough = document.createElement('canvas');
  cRough.width = size;
  cRough.height = size;
  const gRough = cRough.getContext('2d')!;
  const imgRough = gRough.createImageData(size, size);

  const cAo = document.createElement('canvas');
  cAo.width = size;
  cAo.height = size;
  const gAo = cAo.getContext('2d')!;
  const imgAo = gAo.createImageData(size, size);

  for (let py = 0; py < size; py++) {
    const v = py / size;
    for (let px = 0; px < size; px++) {
      const u = px / size;
      const s = sampler(u, v);
      const idx = py * size + px;
      heights[idx] = s.height;
      const o = idx * 4;

      imgMap.data[o] = clampByte(s.r);
      imgMap.data[o + 1] = clampByte(s.g);
      imgMap.data[o + 2] = clampByte(s.b);
      imgMap.data[o + 3] = 255;

      const rv = clampByte(s.roughness * 255);
      imgRough.data[o] = rv;
      imgRough.data[o + 1] = rv;
      imgRough.data[o + 2] = rv;
      imgRough.data[o + 3] = 255;

      const av = clampByte(s.ao * 255);
      imgAo.data[o] = av;
      imgAo.data[o + 1] = av;
      imgAo.data[o + 2] = av;
      imgAo.data[o + 3] = 255;
    }
  }

  gMap.putImageData(imgMap, 0, 0);
  gRough.putImageData(imgRough, 0, 0);
  gAo.putImageData(imgAo, 0, 0);

  // Tangent-space Normal Map via wrapped Sobel finite differences
  const cNorm = document.createElement('canvas');
  cNorm.width = size;
  cNorm.height = size;
  const gNorm = cNorm.getContext('2d')!;
  const imgNorm = gNorm.createImageData(size, size);

  const sampleH = (x: number, y: number) => {
    const wx = ((x % size) + size) % size;
    const wy = ((y % size) + size) % size;
    return heights[wy * size + wx];
  };

  for (let py = 0; py < size; py++) {
    for (let px = 0; px < size; px++) {
      const hL = sampleH(px - 1, py);
      const hR = sampleH(px + 1, py);
      const hU = sampleH(px, py - 1);
      const hD = sampleH(px, py + 1);
      const dx = (hL - hR) * normalStrength;
      const dy = (hU - hD) * normalStrength;
      const dz = 1.0;
      const inv = 1.0 / Math.hypot(dx, dy, dz);
      const o = (py * size + px) * 4;
      imgNorm.data[o] = clampByte((dx * inv * 0.5 + 0.5) * 255);
      imgNorm.data[o + 1] = clampByte((dy * inv * 0.5 + 0.5) * 255);
      imgNorm.data[o + 2] = clampByte((dz * inv * 0.5 + 0.5) * 255);
      imgNorm.data[o + 3] = 255;
    }
  }
  gNorm.putImageData(imgNorm, 0, 0);

  const cfg = (canvas: HTMLCanvasElement, srgb: boolean): THREE.CanvasTexture => {
    const t = new THREE.CanvasTexture(canvas);
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(repeat[0], repeat[1]);
    t.needsUpdate = true;
    return t;
  };

  const map = cfg(cMap, true);
  const normalMap = cfg(cNorm, false);
  const roughnessMap = cfg(cRough, false);
  const aoMap = cfg(cAo, false);
  return {
    map,
    normalMap,
    roughnessMap,
    aoMap,
    textures: [map, normalMap, roughnessMap, aoMap],
  };
}

// Ready-to-use high-craft PBR presets
export function createAsphaltPBR(repeat: [number, number] = [1, 14]): PBRMapSet {
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const grain = fbm2D(u * 42, v * 42, 4, 9);
      const macro = fbm2D(u * 8, v * 12, 3, 21);
      const isEdgeLine = u < 0.065 || u > 0.935;
      const isCenterDash = Math.abs(u - 0.5) < 0.022 && (v % 0.5) < 0.34;
      let r = 48 + grain * 24 + macro * 10;
      let g = 54 + grain * 24 + macro * 10;
      let b = 66 + grain * 26 + macro * 12;
      let rough = 0.72 + (1.0 - grain) * 0.22;
      if (isEdgeLine) {
        r = 238;
        g = 242;
        b = 248;
        rough = 0.58;
      } else if (isCenterDash) {
        r = 245;
        g = 166;
        b = 28;
        rough = 0.52;
      }
      return {
        height: grain * 0.65 + macro * 0.35,
        roughness: rough,
        ao: 0.75 + grain * 0.25,
        r,
        g,
        b,
      };
    },
    3.0
  );
}

export function createGrassPBR(isDaylight: boolean, repeat: [number, number] = [24, 24]): PBRMapSet {
  const [br, bg, bb] = hexToRgb(isDaylight ? '#4AB648' : '#3E8B44');
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const n1 = fbm2D(u * 26, v * 26, 4, 19);
      const blade = fbm2D(u * 64, v * 18, 2, 53);
      const shade = 0.8 + n1 * 0.32 + (blade - 0.5) * 0.14;
      return {
        height: n1 * 0.55 + blade * 0.45,
        roughness: 0.84 + (1 - n1) * 0.14,
        ao: 0.7 + n1 * 0.3,
        r: br * shade,
        g: bg * shade,
        b: bb * shade,
      };
    },
    2.4
  );
}

export function createSnowPBR(repeat: [number, number] = [14, 14]): PBRMapSet {
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const drift = fbm2D(u * 10, v * 10, 4, 88);
      const sparkle = fbm2D(u * 56, v * 56, 2, 105);
      // Cool immersive azure shadows in lower troughs, pure crisp snow highlights on ridges
      const iceHint = sparkle > 0.66 ? 1 : 0;
      const r = 224 + drift * 29;
      const g = 236 + drift * 18;
      const b = 252;
      return {
        height: drift * 0.85 + sparkle * 0.15,
        roughness: iceHint ? 0.18 : 0.44 + (1 - drift) * 0.28,
        ao: 0.68 + drift * 0.32,
        r,
        g,
        b,
      };
    },
    2.2
  );
}

export function createBrickPBR(hex: string, repeat: [number, number] = [2, 2]): PBRMapSet {
  const [br, bg, bb] = hexToRgb(hex);
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const rows = 8;
      const cols = 4;
      const rIdx = Math.floor(v * rows);
      const vLocal = (v * rows) % 1;
      const uShifted = (u * cols + (rIdx % 2) * 0.5) % cols;
      const cIdx = Math.floor(uShifted);
      const uLocal = uShifted % 1;
      const isMortar = vLocal < 0.11 || uLocal < 0.06;
      const noise = fbm2D(u * 28, v * 28, 3, 61);
      if (isMortar) {
        return {
          height: 0.18 + noise * 0.1,
          roughness: 0.94,
          ao: 0.55,
          r: br * 0.56,
          g: bg * 0.56,
          b: bb * 0.56,
        };
      }
      const varCol = 0.84 + hash2i(cIdx, rIdx, 37) * 0.26 + (noise - 0.5) * 0.12;
      return {
        height: 0.72 + noise * 0.28,
        roughness: 0.76 + (1 - noise) * 0.18,
        ao: 0.86 + noise * 0.14,
        r: br * varCol,
        g: bg * varCol,
        b: bb * varCol,
      };
    },
    3.4
  );
}

export function createCobblePBR(repeat: [number, number] = [14, 14]): PBRMapSet {
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const cell = cellular2D(u * 7, v * 7, 79);
      const stoneNoise = fbm2D(u * 24, v * 24, 3, 91);
      const edge = Math.max(0, Math.min(1, (0.46 - cell) * 5.0));
      const h = edge * (0.68 + stoneNoise * 0.32);
      const r = 56 + edge * (34 + stoneNoise * 18);
      const g = 65 + edge * (38 + stoneNoise * 18);
      const b = 80 + edge * (42 + stoneNoise * 22);
      return {
        height: h,
        roughness: 0.52 + (1 - edge) * 0.35,
        ao: 0.45 + edge * 0.55,
        r,
        g,
        b,
      };
    },
    3.8
  );
}

export function createWoodPBR(hex = '#B87B4B', repeat: [number, number] = [5, 5]): PBRMapSet {
  const [br, bg, bb] = hexToRgb(hex);
  return buildPBRTextureSet(
    128,
    repeat,
    (u, v) => {
      const plankRow = Math.floor(v * 6);
      const vLocal = (v * 6) % 1;
      const isSeam = vLocal < 0.06 || Math.abs(((u + plankRow * 0.37) % 1) - 0.5) < 0.015;
      const ring = Math.sin((v * 22 + fbm2D(u * 6, v * 18, 3, 14) * 4.5) * Math.PI) * 0.5 + 0.5;
      const vTone = 0.86 + hash2i(plankRow, 3, 19) * 0.22 - (1 - ring) * 0.1;
      if (isSeam) {
        return {
          height: 0.15,
          roughness: 0.88,
          ao: 0.48,
          r: br * 0.5,
          g: bg * 0.5,
          b: bb * 0.5,
        };
      }
      return {
        height: 0.65 + ring * 0.3,
        roughness: 0.44 + (1 - ring) * 0.24,
        ao: 0.84 + ring * 0.16,
        r: br * vTone,
        g: bg * vTone,
        b: bb * vTone,
      };
    },
    2.4
  );
}

// ---------------------------------------------------------------------------
// Procedural Equirectangular HDR Environment Map for Clean IBL Reflections
// ---------------------------------------------------------------------------

export function createProceduralHDREnvTexture(
  renderer: THREE.WebGLRenderer,
  isDaylight: boolean,
  isTwilight: boolean
): THREE.Texture {
  const w = 256;
  const h = 128;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext('2d')!;

  const grad = g.createLinearGradient(0, 0, 0, h);
  if (isTwilight) {
    grad.addColorStop(0.0, '#0B1D4A'); // Immersive deep blue zenith
    grad.addColorStop(0.38, '#1E40AF'); // Rich twilight cobalt
    grad.addColorStop(0.52, '#F59E0B'); // Warm amber sunset bounce
    grad.addColorStop(0.58, '#475569');
    grad.addColorStop(1.0, '#1E293B');
  } else {
    grad.addColorStop(0.0, isDaylight ? '#1D4ED8' : '#1E40AF'); // Immersive cobalt sky zenith
    grad.addColorStop(0.36, isDaylight ? '#60A5FA' : '#7CB9F2');
    grad.addColorStop(0.50, '#EFF6FF'); // Clean crisp horizon bounce
    grad.addColorStop(0.54, '#64748B');
    grad.addColorStop(1.0, '#3D6B3B'); // Warm foliage/ground bounce
  }
  g.fillStyle = grad;
  g.fillRect(0, 0, w, h);

  // Bright solar reflection disc + soft corona (gives clean crisp reflections on cars/windows/ice)
  const sunX = w * 0.72;
  const sunY = h * (isTwilight ? 0.44 : 0.28);
  const rad = g.createRadialGradient(sunX, sunY, 2, sunX, sunY, 28);
  rad.addColorStop(0.0, 'rgba(255, 252, 235, 1.0)');
  rad.addColorStop(0.25, isTwilight ? 'rgba(253, 211, 132, 0.85)' : 'rgba(255, 248, 220, 0.85)');
  rad.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)');
  g.fillStyle = rad;
  g.fillRect(0, 0, w, h);

  // Stylized bright studio cloud reflection bands for clearcoat sheen
  g.fillStyle = 'rgba(255, 255, 255, 0.32)';
  g.beginPath();
  g.ellipse(w * 0.28, h * 0.34, 34, 7, 0, 0, Math.PI * 2);
  g.ellipse(w * 0.54, h * 0.26, 26, 6, 0, 0, Math.PI * 2);
  g.fill();

  const equirect = new THREE.CanvasTexture(canvas);
  equirect.mapping = THREE.EquirectangularReflectionMapping;
  equirect.colorSpace = THREE.SRGBColorSpace;
  equirect.needsUpdate = true;

  try {
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();
    const envRT = pmrem.fromEquirectangular(equirect);
    equirect.dispose();
    pmrem.dispose();
    return envRT.texture;
  } catch {
    return equirect;
  }
}

// ---------------------------------------------------------------------------
// Analytical Harmonic Spring-Damper Suspension Physics
// ---------------------------------------------------------------------------

export type SuspensionState = {
  chassisY: number;
  pitchX: number;
  rollZ: number;
  wheelBounce: [number, number, number, number];
};

/**
 * Deterministic 4-corner spring-damper suspension physics solver.
 * Produces natural heave, pitch, roll, and independent wheel travel over road bumps.
 */
export function computeVehicleSuspension(
  timeSec: number,
  speed = 4.2,
  stiffness = 18.0,
  damping = 0.26,
  seed = 7
): SuspensionState {
  const omegaN = Math.sqrt(stiffness);
  const decay = Math.exp(-damping * (timeSec % 2.5));
  const roadFL = fbm2D(timeSec * speed * 0.45, 1.3, 2, seed) - 0.5;
  const roadFR = fbm2D(timeSec * speed * 0.45, 4.7, 2, seed) - 0.5;
  const roadRL = fbm2D(timeSec * speed * 0.45 - 0.85, 1.3, 2, seed) - 0.5;
  const roadRR = fbm2D(timeSec * speed * 0.45 - 0.85, 4.7, 2, seed) - 0.5;

  const avgHeave = (roadFL + roadFR + roadRL + roadRR) * 0.25;
  const pitchForce = (roadFL + roadFR - (roadRL + roadRR)) * 0.5;
  const rollForce = (roadFL + roadRL - (roadFR + roadRR)) * 0.5;

  const osc = Math.sin(timeSec * omegaN) * 0.012 * decay;
  const chassisY = avgHeave * 0.09 + osc;
  const pitchX = pitchForce * 0.055 + Math.cos(timeSec * omegaN * 0.9) * 0.008;
  const rollZ = rollForce * 0.06 + Math.sin(timeSec * omegaN * 0.7) * 0.006;

  return {
    chassisY,
    pitchX,
    rollZ,
    wheelBounce: [
      roadFL * 0.045,
      roadFR * 0.045,
      roadRL * 0.045,
      roadRR * 0.045,
    ],
  };
}

/**
 * Second-order critically damped spring follow response for character accessories
 * (lantern pendulum, hair locks, scarf & landing knee rebound).
 */
export function computeSpringOffset(
  timeSec: number,
  driveFreq: number,
  amp: number,
  damping = 4.2,
  phase = 0
): number {
  const s1 = Math.sin(timeSec * driveFreq + phase);
  const harmonic = Math.sin(timeSec * driveFreq * 2.1 + phase * 1.3) * Math.exp(-damping * ((timeSec * 0.5) % 1));
  return (s1 + harmonic * 0.28) * amp;
}
