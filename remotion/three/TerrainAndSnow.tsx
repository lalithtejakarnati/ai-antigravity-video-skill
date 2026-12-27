import React, { useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import '@react-three/fiber';
import * as THREE from 'three';
import { fbm2D, ridgeNoise2D, syncUv2, PBRMapSet } from './ProceduralPBR';

// ---------------------------------------------------------------------------
// 1. Procedural High-Polymesh Terrain (FBM Rolling Hills + Ridge Peaks)
// ---------------------------------------------------------------------------

export type ProceduralTerrainProps = {
  grassPBR: PBRMapSet;
  isDaylight: boolean;
  isPlaza?: boolean;
};

export const ProceduralTerrain: React.FC<ProceduralTerrainProps> = ({
  grassPBR,
  isDaylight,
  isPlaza = false,
}) => {
  const geo = useMemo(() => {
    const g = new THREE.PlaneGeometry(140, 140, 88, 88);
    g.rotateX(-Math.PI / 2);
    syncUv2(g);

    const pos = g.attributes.position;
    const count = pos.count;
    const colors = new Float32Array(count * 3);

    const colLow = new THREE.Color(isDaylight ? '#56C24E' : '#439649');
    const colMid = new THREE.Color(isDaylight ? '#3E9D56' : '#357444');
    const colFrost = new THREE.Color('#DCEBFB'); // Crisp immersive-blue sunlit alpine snow
    const tmp = new THREE.Color();

    for (let i = 0; i < count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);

      // Keep road / footpath / main plaza corridor level (|x| < 5.4 && z > -24)
      const distSide = Math.max(0, Math.abs(x) - 5.6);
      const distBack = Math.max(0, -z - 22.0);
      const corridorMask = Math.min(1, Math.hypot(distSide * 0.22, distBack * 0.08));

      // Multi-octave FBM rolling hills + ridge mountains in background
      const hill = fbm2D(x * 0.055 + 3.1, z * 0.055 - 1.7, 4, 29) * 3.8;
      const ridge =
        distBack > 6
          ? ridgeNoise2D(x * 0.045, z * 0.045, 3, 73) * Math.min(11.5, distBack * 0.34)
          : 0;
      const h = (hill + ridge) * corridorMask;
      pos.setY(i, h);

      // Natural elevation & winter ridge snow-dusting vertex blend
      if (h > 4.2 && !isPlaza) {
        const snowT = Math.min(1, (h - 4.2) / 3.8);
        tmp.copy(colMid).lerp(colFrost, snowT);
      } else {
        const nCol = fbm2D(x * 0.14, z * 0.14, 2, 11);
        tmp.copy(colLow).lerp(colMid, nCol);
      }
      colors[i * 3] = tmp.r;
      colors[i * 3 + 1] = tmp.g;
      colors[i * 3 + 2] = tmp.b;
    }

    g.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    g.computeVertexNormals();
    return g;
  }, [isDaylight, isPlaza]);

  const mat = useMemo(
    () =>
      new THREE.MeshPhysicalMaterial({
        map: grassPBR.map,
        normalMap: grassPBR.normalMap,
        normalScale: new THREE.Vector2(0.85, 0.85),
        roughnessMap: grassPBR.roughnessMap,
        roughness: 0.9,
        aoMap: grassPBR.aoMap,
        aoMapIntensity: 0.65,
        vertexColors: true,
        clearcoat: 0.14,
        clearcoatRoughness: 0.55,
        envMapIntensity: 0.85,
      }),
    [grassPBR]
  );

  useEffect(() => {
    return () => {
      geo.dispose();
      mat.dispose();
    };
  }, [geo, mat]);

  return <mesh geometry={geo} material={mat} receiveShadow />;
};

// ---------------------------------------------------------------------------
// 2. Real-Time Deterministic Snow Deformation Field (Footprint Impressions)
// ---------------------------------------------------------------------------

export type SnowDeformTrack = {
  x: number;
  z: number;
  isMoving: boolean;
  seedOffset?: number;
};

export type DeformableSnowFieldProps = {
  snowPBR: PBRMapSet;
  position: [number, number, number];
  width?: number;
  depth?: number;
  timeSec: number;
  tracks: SnowDeformTrack[];
};

export const DeformableSnowField: React.FC<DeformableSnowFieldProps> = ({
  snowPBR,
  position,
  width = 6.4,
  depth = 18.0,
  timeSec,
  tracks,
}) => {
  const geoRef = useRef<THREE.PlaneGeometry>(null);

  const { baseHeights, geo } = useMemo(() => {
    const g = new THREE.PlaneGeometry(width, depth, 44, 64);
    g.rotateX(-Math.PI / 2);
    syncUv2(g);

    const pos = g.attributes.position;
    const base = new Float32Array(pos.count);
    const colors = new Float32Array(pos.count * 3);

    for (let i = 0; i < pos.count; i++) {
      const lx = pos.getX(i);
      const lz = pos.getZ(i);
      const edgeX = Math.max(0, 1.0 - Math.pow(Math.abs(lx) / (width * 0.52), 2.4));
      const edgeZ = Math.max(0, 1.0 - Math.pow(Math.abs(lz) / (depth * 0.52), 2.8));
      const drift = (fbm2D(lx * 0.45 + 1.2, lz * 0.35 - 0.8, 3, 55) * 0.24 + 0.04) * edgeX * edgeZ;
      base[i] = drift;
      pos.setY(i, drift);
      colors[i * 3] = 0.96;
      colors[i * 3 + 1] = 0.98;
      colors[i * 3 + 2] = 1.0;
    }
    g.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    g.computeVertexNormals();
    return { baseHeights: base, geo: g };
  }, [width, depth]);

  const mat = useMemo(
    () =>
      new THREE.MeshPhysicalMaterial({
        map: snowPBR.map,
        normalMap: snowPBR.normalMap,
        normalScale: new THREE.Vector2(1.1, 1.1),
        roughnessMap: snowPBR.roughnessMap,
        roughness: 0.42,
        aoMap: snowPBR.aoMap,
        aoMapIntensity: 0.72,
        vertexColors: true,
        clearcoat: 0.62,
        clearcoatRoughness: 0.28,
        ior: 1.31,
        reflectivity: 0.65,
        envMapIntensity: 1.1,
      }),
    [snowPBR]
  );

  // Deform snow vertices along active footprint trail & compress blue AO crevices
  useLayoutEffect(() => {
    const pos = geo.attributes.position as THREE.BufferAttribute;
    const col = geo.attributes.color as THREE.BufferAttribute;

    // Build deterministic past + live footstep craters around active tracks
    const stamps: Array<{ wx: number; wz: number; depth: number }> = [];
    tracks.forEach((tr) => {
      stamps.push({ wx: tr.x - 0.16, wz: tr.z, depth: 0.095 });
      stamps.push({ wx: tr.x + 0.16, wz: tr.z + 0.12, depth: 0.095 });
      if (tr.isMoving) {
        for (let step = 1; step <= 6; step++) {
          const side = step % 2 === 0 ? -0.18 : 0.18;
          const phaseOffset = Math.sin(timeSec * 3.0 + step) * 0.04;
          stamps.push({
            wx: tr.x + side + phaseOffset,
            wz: tr.z + step * 0.58,
            depth: Math.max(0.03, 0.095 - step * 0.01),
          });
        }
      }
    });

    for (let i = 0; i < pos.count; i++) {
      const lx = pos.getX(i);
      const lz = pos.getZ(i);
      const wx = lx + position[0];
      const wz = lz + position[2];
      let y = baseHeights[i];
      let tintBlue = 0.0;

      for (let s = 0; s < stamps.length; s++) {
        const st = stamps[s];
        const dx = wx - st.wx;
        const dz = wz - st.wz;
        const dSq = dx * dx + dz * dz;
        if (dSq < 0.42) {
          const d = Math.sqrt(dSq);
          if (d < 0.28) {
            const k = Math.cos((d / 0.28) * Math.PI * 0.5);
            y -= st.depth * k * k;
            tintBlue = Math.max(tintBlue, k * 0.85);
          } else {
            // Displaced pushed-snow rim around footprint
            const rimK = Math.sin(((d - 0.28) / 0.37) * Math.PI);
            y += st.depth * 0.32 * rimK;
          }
        }
      }

      pos.setY(i, Math.max(-0.02, y));
      // Cool immersive azure compression shading inside compacted snow tracks
      col.setXYZ(i, 0.96 - tintBlue * 0.28, 0.98 - tintBlue * 0.14, 1.0);
    }

    pos.needsUpdate = true;
    col.needsUpdate = true;
    geo.computeVertexNormals();
  }, [geo, baseHeights, position, timeSec, tracks]);

  useEffect(() => {
    return () => {
      geo.dispose();
      mat.dispose();
    };
  }, [geo, mat]);

  return (
    <mesh
      ref={geoRef as never}
      geometry={geo}
      material={mat}
      position={position}
      receiveShadow
      castShadow
    />
  );
};

// ---------------------------------------------------------------------------
// 3. Ray-Marched Atmospheric Scattering Sky + Volumetric Sun Shafts + Fresnel Water
// ---------------------------------------------------------------------------

export type VolumetricAtmosphereProps = {
  isDaylight: boolean;
  isTwilight: boolean;
  timeSec: number;
  sunDirection?: [number, number, number];
};

export const VolumetricAtmosphere: React.FC<VolumetricAtmosphereProps> = ({
  isDaylight,
  isTwilight,
  timeSec,
  sunDirection = [0.45, 0.58, -0.68],
}) => {
  const skyGeo = useMemo(() => new THREE.SphereGeometry(225, 36, 22), []);
  const shaftGeo = useMemo(() => new THREE.ConeGeometry(6.8, 24, 32, 1, true), []);

  const skyMat = useMemo(() => {
    const dir = new THREE.Vector3(...sunDirection).normalize();
    return new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      toneMapped: true,
      uniforms: {
        uSunDir: { value: dir },
        uZenith: { value: new THREE.Color(isTwilight ? '#0B1A3D' : isDaylight ? '#1D4ED8' : '#1E3A8A') },
        uMidSky: { value: new THREE.Color(isTwilight ? '#1E3A8A' : isDaylight ? '#3B82F6' : '#60A5FA') },
        uHorizon: { value: new THREE.Color(isTwilight ? '#EA8C38' : isDaylight ? '#BAE6FD' : '#CFE9FF') },
        uSunColor: { value: new THREE.Color(isTwilight ? '#FDE68A' : '#FFFBEB') },
        uTime: { value: timeSec },
      },
      vertexShader: `
        varying vec3 vWorldDir;
        void main() {
          vWorldDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uSunDir;
        uniform vec3 uZenith;
        uniform vec3 uMidSky;
        uniform vec3 uHorizon;
        uniform vec3 uSunColor;
        varying vec3 vWorldDir;

        void main() {
          vec3 d = normalize(vWorldDir);
          float h = clamp(d.y, 0.0, 1.0);
          // Multi-step Rayleigh atmospheric gradient with immersive azure upper sky
          vec3 col = mix(uHorizon, uMidSky, smoothstep(0.0, 0.28, h));
          col = mix(col, uZenith, pow(smoothstep(0.22, 0.92, h), 0.75));

          // Analytical Mie / Henyey-Greenstein forward scattering around solar disc
          float cosTheta = max(dot(d, normalize(uSunDir)), 0.0);
          float mieWide = pow(cosTheta, 6.0) * 0.28;
          float mieCorona = pow(cosTheta, 48.0) * 0.65;
          float solarDisc = smoothstep(0.9965, 0.9988, cosTheta) * 1.4;
          col += uSunColor * (mieWide + mieCorona + solarDisc);

          gl_FragColor = vec4(col, 1.0);
        }
      `,
    });
  }, [isDaylight, isTwilight, sunDirection, timeSec]);

  // Subtle volumetric air light shafts filtering down cleanly (zero neon glare)
  const shaftMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        fog: false,
        uniforms: {
          uColor: { value: new THREE.Color(isTwilight ? '#FDE68A' : '#E0F2FE') },
          uOpacity: { value: isTwilight ? 0.045 : 0.05 },
          uTime: { value: timeSec },
        },
        vertexShader: `
          varying vec2 vUv;
          varying vec3 vNormalView;
          varying vec3 vViewPos;
          void main() {
            vUv = uv;
            vec4 mv = modelViewMatrix * vec4(position, 1.0);
            vViewPos = -mv.xyz;
            vNormalView = normalize(normalMatrix * normal);
            gl_Position = projectionMatrix * mv;
          }
        `,
        fragmentShader: `
          uniform vec3 uColor;
          uniform float uOpacity;
          uniform float uTime;
          varying vec2 vUv;
          varying vec3 vNormalView;
          varying vec3 vViewPos;
          void main() {
            vec3 n = normalize(vNormalView);
            vec3 v = normalize(vViewPos);
            float fresnelEdge = pow(abs(dot(n, v)), 2.5);
            float verticalFade = smoothstep(0.0, 0.35, vUv.y) * smoothstep(1.0, 0.45, vUv.y);
            float shimmer = 0.85 + 0.15 * sin(uTime * 1.2 + vUv.x * 12.0);
            float a = uOpacity * fresnelEdge * verticalFade * shimmer;
            gl_FragColor = vec4(uColor, a);
          }
        `,
      }),
    [isTwilight, timeSec]
  );

  useEffect(() => {
    return () => {
      skyGeo.dispose();
      shaftGeo.dispose();
      skyMat.dispose();
      shaftMat.dispose();
    };
  }, [skyGeo, shaftGeo, skyMat, shaftMat]);

  return (
    <group>
      <mesh geometry={skyGeo} material={skyMat} />
      {/* Soft Volumetric Sun-Shaft Beams in Midground */}
      <mesh
        geometry={shaftGeo}
        material={shaftMat}
        position={[4.5, 9.5, -16]}
        rotation={[0.25, 0, -0.32]}
      />
      <mesh
        geometry={shaftGeo}
        material={shaftMat}
        position={[-5.2, 10.2, -24]}
        rotation={[0.22, 0, -0.32]}
      />
    </group>
  );
};

// ---------------------------------------------------------------------------
// 4. Ray-Traced Fresnel Water Surface Shader (Reflections & Wave Normals)
// ---------------------------------------------------------------------------

export const RaytracedWaterDisc: React.FC<{
  position: [number, number, number];
  radius?: number;
  timeSec: number;
}> = ({ position, radius = 2.25, timeSec }) => {
  const geo = useMemo(() => new THREE.CircleGeometry(radius, 32), [radius]);
  const mat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        toneMapped: true,
        uniforms: {
          uTime: { value: timeSec },
          uDeepColor: { value: new THREE.Color('#1E40AF') },
          uSkyReflect: { value: new THREE.Color('#93C5FD') },
          uSunSpec: { value: new THREE.Color('#FEF3C7') },
        },
        vertexShader: `
          varying vec2 vUv;
          varying vec3 vWorldPos;
          void main() {
            vUv = uv;
            vec4 wp = modelMatrix * vec4(position, 1.0);
            vWorldPos = wp.xyz;
            gl_Position = projectionMatrix * viewMatrix * wp;
          }
        `,
        fragmentShader: `
          uniform float uTime;
          uniform vec3 uDeepColor;
          uniform vec3 uSkyReflect;
          uniform vec3 uSunSpec;
          varying vec2 vUv;
          varying vec3 vWorldPos;

          void main() {
            vec2 p = (vUv - 0.5) * 2.0;
            float r = length(p);
            // Procedural multi-wave concentric + wind normals
            float w1 = sin(r * 24.0 - uTime * 3.6);
            float w2 = cos(vWorldPos.x * 6.0 + vWorldPos.z * 5.0 + uTime * 2.1);
            vec3 norm = normalize(vec3((w1 * 0.09 + w2 * 0.05), 1.0, (w1 * 0.09 - w2 * 0.05)));

            vec3 viewDir = normalize(cameraPosition - vWorldPos);
            float fresnel = clamp(0.08 + 0.92 * pow(1.0 - max(dot(viewDir, norm), 0.0), 4.0), 0.0, 1.0);
            vec3 refl = reflect(-viewDir, norm);
            float sunHit = pow(max(dot(refl, normalize(vec3(0.45, 0.65, -0.58))), 0.0), 36.0);

            vec3 col = mix(uDeepColor, uSkyReflect, fresnel * 0.88) + uSunSpec * sunHit * 1.15;
            gl_FragColor = vec4(col, 1.0);
          }
        `,
      }),
    [timeSec]
  );

  useEffect(() => {
    return () => {
      geo.dispose();
      mat.dispose();
    };
  }, [geo, mat]);

  return (
    <mesh
      geometry={geo}
      material={mat}
      position={position}
      rotation={[-Math.PI / 2, 0, 0]}
    />
  );
};
