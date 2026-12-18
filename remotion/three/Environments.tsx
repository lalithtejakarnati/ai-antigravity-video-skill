import React, { useEffect, useMemo } from 'react';
import '@react-three/fiber';
import * as THREE from 'three';
import { ChannelTheme, SettingId, seededRandom } from '../types';

export type EnvironmentProps = {
  setting: SettingId;
  theme: ChannelTheme;
  timeSec: number;
  tension?: number;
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

export const Environments: React.FC<EnvironmentProps> = ({ setting, theme, timeSec }) => {
  const isPL = theme.isDaylight;

  const res = useMemo(() => {
    const bag = makeBag();
    const std = (opts: THREE.MeshStandardMaterialParameters) =>
      trackMat(bag, new THREE.MeshStandardMaterial({ roughness: 0.75, metalness: 0.05, ...opts }));
    const basic = (opts: THREE.MeshBasicMaterialParameters) =>
      trackMat(bag, new THREE.MeshBasicMaterial({ toneMapped: false, ...opts }));

    // Common reusable unit geometries
    const skySphere = trackGeo(bag, new THREE.SphereGeometry(220, 24, 16));
    const unitBox = trackGeo(bag, new THREE.BoxGeometry(1, 1, 1));
    const unitCyl = trackGeo(bag, new THREE.CylinderGeometry(1, 1, 1, 12));
    const groundPlane = trackGeo(bag, new THREE.PlaneGeometry(140, 140));
    const roadPlane = trackGeo(bag, new THREE.PlaneGeometry(7.2, 120));
    const interiorFloorPlane = trackGeo(bag, new THREE.PlaneGeometry(26, 28));
    const sunSphere = trackGeo(bag, new THREE.SphereGeometry(4.6, 20, 14));

    // Pitched Roof Prism for houses
    const roofShape = new THREE.Shape();
    roofShape.moveTo(-2.7, 0);
    roofShape.lineTo(0, 1.85);
    roofShape.lineTo(2.7, 0);
    roofShape.closePath();
    const roofGeo = trackGeo(bag, new THREE.ExtrudeGeometry(roofShape, { depth: 4.6, bevelEnabled: false }));

    // Procedural Textures
    const grassTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        const base = isPL ? '#4CB944' : '#3E8E41';
        g.fillStyle = base;
        g.fillRect(0, 0, w, h);
        for (let i = 0; i < 450; i++) {
          g.fillStyle = shadeHex(base, 0.85 + seededRandom(i + 1) * 0.28);
          g.fillRect(seededRandom(i * 3 + 2) * w, seededRandom(i * 7 + 5) * h, 6, 12);
        }
      },
      [24, 24]
    );

    const roadTex = createCanvasTexture(
      bag,
      256,
      256,
      (g, w, h) => {
        g.fillStyle = '#3B4252';
        g.fillRect(0, 0, w, h);
        g.fillStyle = '#F8FAFC';
        g.fillRect(10, 0, 8, h);
        g.fillRect(w - 18, 0, 8, h);
        g.fillStyle = '#F59E0B';
        g.fillRect(w / 2 - 5, 20, 10, 96);
        g.fillRect(w / 2 - 5, 148, 10, 96);
      },
      [1, 14]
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
      grass: std({ map: grassTex }),
      road: std({ map: roadTex }),
      curb: std({ color: '#E2E8F0', roughness: 0.78 }),
      cloud: basic({ color: '#FFFFFF' }),
      trunk: std({ color: '#6D4C41', roughness: 0.85 }),
      pineA: std({ color: isPL ? '#16A34A' : '#2E7D32', roughness: 0.8 }),
      pineB: std({ color: isPL ? '#10B981' : '#388E3C', roughness: 0.8 }),
      houseA: std({ map: sidingTex(isPL ? '#2563EB' : '#D96B4E') }),
      houseB: std({ map: sidingTex(isPL ? '#10B981' : '#4A6FA5') }),
      houseC: std({ map: sidingTex(isPL ? '#F59E0B' : '#C98A3C') }),
      roofSlate: std({ color: '#334155', roughness: 0.85 }),
      roofWarm: std({ color: '#7C2D12', roughness: 0.85 }),
      winDay: basic({ color: '#BAE6FD' }),
      winAmber: basic({ color: '#F59E0B' }),
      doorWood: std({ color: '#9A3412', roughness: 0.7 }),
      doorAmber: std({ color: '#E5A93C', roughness: 0.65 }),
      whiteTrim: std({ color: '#F8FAFC', roughness: 0.65 }),
      classFloor: std({ map: checkerTex('#E2E8F0', '#4D72A8', [12, 12]), roughness: 0.5 }),
      classWall: std({ color: isPL ? '#EFF6FF' : '#FEF3C7', roughness: 0.82 }),
      chalkboard: std({ color: '#14532D', roughness: 0.8 }),
      deskTop: std({ color: '#D97706', roughness: 0.68 }),
      deskMetal: std({ color: '#475569', roughness: 0.5, metalness: 0.3 }),
      curtainRed: std({ color: '#B83A4B', roughness: 0.82 }),
      clockFace: basic({ color: '#FFFFFF' }),
      darkInk: std({ color: '#1E293B', roughness: 0.5 }),
      busShell: std({ color: isPL ? '#F59E0B' : '#D97706', roughness: 0.55 }),
      busInner: std({ color: '#F1F5F9', roughness: 0.75 }),
      busFloor: std({ color: '#334155', roughness: 0.75 }),
      busSeat: std({ color: '#2563EB', roughness: 0.7 }),
      busRail: std({ color: '#CBD5E1', roughness: 0.3, metalness: 0.65 }),
      cobble: std({ map: cobbleTex, roughness: 0.7 }),
      brickSlate: std({ color: '#3B4252', roughness: 0.8 }),
      brickWarm: std({ color: '#5C4033', roughness: 0.8 }),
      moonCream: basic({ color: '#FEF3C7' }),
      studioFloor: std({ map: checkerTex('#EFF6FF', '#CBD5E1', [12, 12]), roughness: 0.45 }),
      studioWall: std({ color: '#FFFFFF', roughness: 0.78 }),
      cobalt: std({ color: '#2563EB', roughness: 0.55 }),
      emerald: std({ color: '#10B981', roughness: 0.6 }),
      amber: std({ color: '#F59E0B', roughness: 0.5 }),
      whiteboard: basic({ map: whiteboardTex }),
      hardwood: std({ map: woodFloorTex, roughness: 0.62 }),
      homeWall: std({ color: isPL ? '#F8FAFC' : '#F4EBD9', roughness: 0.8 }),
      rug: std({ color: isPL ? '#2563EB' : '#B83A4B', roughness: 0.9 }),
      sofa: std({ color: isPL ? '#3B82F6' : '#334155', roughness: 0.85 }),
      gravel: std({ color: '#D6CFC2', roughness: 0.9 }),
      benchWood: std({ color: '#C2783C', roughness: 0.78 }),
      flowerAmber: std({ color: '#F59E0B', roughness: 0.7 }),
      flowerCoral: std({ color: '#EC4899', roughness: 0.7 }),
      flowerBlue: std({ color: '#3B82F6', roughness: 0.7 }),
    };

    return {
      bag,
      geos: {
        skySphere,
        unitBox,
        unitCyl,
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

  const { geos, mats } = res;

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

        {/* Sunlit Window & Curtain */}
        <mesh geometry={geos.unitBox} material={mats.winDay} position={[7.32, 3.3, -1.5]} scale={[0.15, 3.2, 4.2]} />
        <mesh geometry={geos.unitBox} material={mats.curtainRed} position={[7.20, 3.3, -0.3]} scale={[0.25, 3.4, 1.6]} />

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
    const strapSway = Math.sin(timeSec * 3.2) * 0.12;
    return (
      <group>
        <mesh geometry={geos.skySphere} material={mats.skyMat} />
        {/* Moving exterior scenery visible through bus windows */}
        {[0, 1, 2, 3, 4].map((i) => {
          const z = ((i * 12 + scrollZ) % 60) - 35;
          return (
            <group key={`bus_tree_${i}`}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[-5.5, 1.0, z]} scale={[0.25, 2.2, 0.25]} />
              <mesh geometry={geos.unitBox} material={mats.pineA} position={[-5.5, 2.6, z]} scale={[2.2, 1.8, 2.2]} />
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[5.5, 1.0, z - 4]} scale={[0.25, 2.2, 0.25]} />
              <mesh geometry={geos.unitBox} material={mats.pineB} position={[5.5, 2.6, z - 4]} scale={[2.2, 1.8, 2.2]} />
            </group>
          );
        })}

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
    );
  }

  if (setting === 'twilight_plaza') {
    return (
      <group>
        <fog attach="fog" args={['#242938', 24, 82]} />
        <mesh geometry={geos.skySphere} material={mats.skyMat} />
        <mesh geometry={geos.sunSphere} material={mats.moonCream} position={[8, 22, -62]} />

        {/* Cobblestone Plaza Ground */}
        <mesh geometry={geos.groundPlane} material={mats.cobble} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />

        {/* Central Plaza Fountain / Pedestal */}
        <mesh geometry={geos.unitCyl} material={mats.curb} position={[0, 0.35, -6.2]} scale={[2.4, 0.7, 2.4]} castShadow receiveShadow />
        <mesh geometry={geos.unitCyl} material={mats.brickSlate} position={[0, 1.1, -6.2]} scale={[0.7, 1.2, 0.7]} castShadow />

        {/* Cozy Brick Storefronts with Warm Amber Windows (Zero Neon) */}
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
                <mesh
                  geometry={geos.unitBox}
                  material={mats.winAmber}
                  position={[side * -2.32, 2.2, -1.1]}
                  scale={[0.1, 1.1, 1.1]}
                />
                <mesh
                  geometry={geos.unitBox}
                  material={mats.winAmber}
                  position={[side * -2.32, 2.2, 1.1]}
                  scale={[0.1, 1.1, 1.1]}
                />
              </group>
            );
          })
        )}

        {/* Warm Amber Streetlamps */}
        {[-4.2, 4.2].map((x) =>
          [-1, -9].map((z) => (
            <group key={`lamp_${x}_${z}`} position={[x, 0, z]}>
              <mesh geometry={geos.unitCyl} material={mats.darkInk} position={[0, 2.2, 0]} scale={[0.10, 4.4, 0.10]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.winAmber} position={[0, 4.5, 0]} scale={[0.42, 0.48, 0.42]} />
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

        {/* Potted Studio Plants */}
        {[-4.5, 4.5].map((x) => (
          <group key={`plant_${x}`} position={[x, 0, -5.8]}>
            <mesh geometry={geos.unitCyl} material={mats.amber} position={[0, 0.35, 0]} scale={[0.42, 0.7, 0.42]} castShadow />
            <mesh geometry={geos.unitBox} material={mats.emerald} position={[0, 1.05, 0]} scale={[0.85, 0.85, 0.85]} castShadow />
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
        <fog attach="fog" args={[isPL ? '#CFE9FF' : '#B9D6F2', 28, 90]} />
        <mesh geometry={geos.skySphere} material={mats.skyMat} />

        {/* Drifting Stylized Clouds */}
        {[-20, -6, 8, 22].map((x, idx) => (
          <mesh
            key={`pcloud_${idx}`}
            geometry={geos.unitBox}
            material={mats.cloud}
            position={[((x + cloudShift + 28) % 56) - 28, 16 + (idx % 2) * 2.5, -34 - idx * 4]}
            scale={[6.5, 1.8, 3.0]}
          />
        ))}

        {/* Grass & Gravel Park Footpath */}
        <mesh geometry={geos.groundPlane} material={mats.grass} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />
        <mesh geometry={geos.unitBox} material={mats.gravel} position={[0, 0.02, -8]} scale={[3.8, 0.04, 110]} receiveShadow />

        {/* Park Bench */}
        <group position={[2.2, 0, -2.4]} rotation={[0, -0.35, 0]}>
          <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.52, 0]} scale={[1.9, 0.1, 0.6]} castShadow receiveShadow />
          <mesh geometry={geos.unitBox} material={mats.benchWood} position={[0, 0.96, -0.26]} scale={[1.9, 0.42, 0.08]} castShadow />
          <mesh geometry={geos.unitBox} material={mats.darkInk} position={[-0.8, 0.26, 0]} scale={[0.09, 0.52, 0.54]} />
          <mesh geometry={geos.unitBox} material={mats.darkInk} position={[0.8, 0.26, 0]} scale={[0.09, 0.52, 0.54]} />
        </group>

        {/* Trees & Colorful Flower Patches */}
        {[-1, 1].map((side) =>
          [0, 1, 2, 3].map((i) => {
            const x = side * (4.4 + (i % 2) * 1.4);
            const z = -i * 8 - 1.5;
            return (
              <group key={`ptree_${side}_${i}`} position={[x, 0, z]}>
                <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 1.0, 0]} scale={[0.3, 2.0, 0.3]} castShadow />
                <mesh geometry={geos.unitBox} material={i % 2 === 0 ? mats.pineA : mats.pineB} position={[0, 2.4, 0]} scale={[2.4, 1.4, 2.4]} castShadow />
                <mesh geometry={geos.unitBox} material={mats.pineB} position={[0, 3.4, 0]} scale={[1.6, 1.2, 1.6]} castShadow />
                <mesh
                  geometry={geos.unitBox}
                  material={i % 3 === 0 ? mats.flowerAmber : i % 3 === 1 ? mats.flowerCoral : mats.flowerBlue}
                  position={[side * -1.4, 0.14, 1.2]}
                  scale={[0.55, 0.28, 0.55]}
                />
              </group>
            );
          })
        )}
      </group>
    );
  }

  // Default: 'daylight_town'
  const cloudDrift = (timeSec * 0.4) % 48;
  return (
    <group>
      <fog attach="fog" args={[isPL ? '#BFE7FF' : '#CBDCEB', 28, 90]} />
      <mesh geometry={geos.skySphere} material={mats.skyMat} />

      {/* Drifting Clouds */}
      {[-22, -9, 4, 17].map((x, idx) => (
        <mesh
          key={`cloud_${idx}`}
          geometry={geos.unitBox}
          material={mats.cloud}
          position={[((x + cloudDrift + 28) % 56) - 28, 16 + (idx % 2) * 2.5, -34 - idx * 5]}
          scale={[6.2, 1.8, 3.0]}
        />
      ))}

      {/* Grass, Road & Sidewalks */}
      <mesh geometry={geos.groundPlane} material={mats.grass} rotation={[-Math.PI / 2, 0, 0]} receiveShadow />
      <mesh geometry={geos.roadPlane} material={mats.road} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, -10]} receiveShadow />
      <mesh geometry={geos.unitBox} material={mats.curb} position={[-3.95, 0.06, -10]} scale={[0.9, 0.12, 120]} receiveShadow />
      <mesh geometry={geos.unitBox} material={mats.curb} position={[3.95, 0.06, -10]} scale={[0.9, 0.12, 120]} receiveShadow />

      {/* Suburban Houses & Pine Trees */}
      {[0, 1, 2, 3].map((i) => {
        const wallL = i % 3 === 0 ? mats.houseA : i % 3 === 1 ? mats.houseB : mats.houseC;
        const wallR = (i + 1) % 3 === 0 ? mats.houseA : (i + 1) % 3 === 1 ? mats.houseB : mats.houseC;
        const roofM = i % 2 === 0 ? mats.roofSlate : mats.roofWarm;
        const doorM = i % 2 === 0 ? mats.doorAmber : mats.doorWood;
        return (
          <group key={`block_${i}`}>
            {/* Left House */}
            <group position={[-7.6, 0, -i * 9 - 2]} rotation={[0, Math.PI / 2, 0]}>
              <mesh geometry={geos.unitBox} material={wallL} position={[0, 1.6, 0]} scale={[4.8, 3.2, 4.4]} castShadow receiveShadow />
              <mesh geometry={geos.roofGeo} material={roofM} position={[0, 3.2, -2.3]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={doorM} position={[0, 1.0, 2.21]} scale={[1.0, 2.0, 0.12]} />
              <mesh geometry={geos.unitBox} material={mats.winDay} position={[-1.45, 1.9, 2.22]} scale={[0.78, 0.78, 0.12]} />
              <mesh geometry={geos.unitBox} material={mats.winDay} position={[1.45, 1.9, 2.22]} scale={[0.78, 0.78, 0.12]} />
            </group>

            {/* Right House */}
            <group position={[7.6, 0, -i * 9 - 5]} rotation={[0, -Math.PI / 2, 0]}>
              <mesh geometry={geos.unitBox} material={wallR} position={[0, 1.6, 0]} scale={[4.8, 3.2, 4.4]} castShadow receiveShadow />
              <mesh geometry={geos.roofGeo} material={roofM} position={[0, 3.2, -2.3]} castShadow receiveShadow />
              <mesh geometry={geos.unitBox} material={doorM} position={[0, 1.0, 2.21]} scale={[1.0, 2.0, 0.12]} />
              <mesh geometry={geos.unitBox} material={mats.winDay} position={[-1.45, 1.9, 2.22]} scale={[0.78, 0.78, 0.12]} />
              <mesh geometry={geos.unitBox} material={mats.winDay} position={[1.45, 1.9, 2.22]} scale={[0.78, 0.78, 0.12]} />
            </group>

            {/* Pine Trees */}
            <group position={[-5.0, 0, -i * 9 + 2]}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 0.9, 0]} scale={[0.28, 1.8, 0.28]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.pineA} position={[0, 2.2, 0]} scale={[2.3, 1.3, 2.3]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.pineB} position={[0, 3.2, 0]} scale={[1.6, 1.1, 1.6]} castShadow />
            </group>
            <group position={[5.0, 0, -i * 9 - 1]}>
              <mesh geometry={geos.unitCyl} material={mats.trunk} position={[0, 0.9, 0]} scale={[0.26, 1.7, 0.26]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.pineB} position={[0, 2.1, 0]} scale={[2.1, 1.2, 2.1]} castShadow />
              <mesh geometry={geos.unitBox} material={mats.pineA} position={[0, 3.0, 0]} scale={[1.4, 1.0, 1.4]} castShadow />
            </group>
          </group>
        );
      })}
    </group>
  );
};
