// True 3D Roblox-Style Block-World Cinema Kit (@therealkai37 / @Gneef aesthetic).
// Provides articulated 3D R6 blocky characters with dynamic procedural facial expressions,
// glowing chest counters, overhead HUD tags, companion NPCs, and 6 rich cached 3D worlds.
import * as THREE from 'three';
import { lightRig3D } from './engine3d.js';

const rnd = (i) => {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};

const TEX_CACHE = new Map();
function makeCanvasTex(key, w, h, drawFn, repeat = [1, 1]) {
  if (!TEX_CACHE.has(key)) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    drawFn(c.getContext('2d'), w, h);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = 4;
    TEX_CACHE.set(key, t);
  }
  const cloned = TEX_CACHE.get(key).clone();
  cloned.repeat.set(repeat[0], repeat[1]);
  cloned.needsUpdate = true;
  return cloned;
}

const stdMat = (opts = {}) => new THREE.MeshStandardMaterial({ roughness: 0.72, metalness: 0.06, ...opts });

function addBox(w, h, d, m, x, y, z, parent) {
  const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
  b.position.set(x, y, z);
  b.castShadow = true;
  b.receiveShadow = true;
  if (parent) parent.add(b);
  return b;
}

function addCyl(r1, r2, h, m, x, y, z, parent, seg = 16) {
  const c = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, seg), m);
  c.position.set(x, y, z);
  c.castShadow = true;
  c.receiveShadow = true;
  if (parent) parent.add(c);
  return c;
}

function shadeHex(hex, k = 0.8) {
  const c = new THREE.Color(hex);
  c.multiplyScalar(k);
  return '#' + c.getHexString();
}

// ---------- Procedural Painted Textures ----------
const WTEX = {
  grass: (col = '#57B847') => makeCanvasTex('grass_' + col, 256, 256, (g, w, h) => {
    g.fillStyle = col;
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 650; i++) {
      g.fillStyle = shadeHex(col, 0.84 + rnd(i) * 0.32);
      g.fillRect(rnd(i * 3) * w, rnd(i * 7) * h, 6, 12);
    }
  }, [24, 24]),

  road: () => makeCanvasTex('road_main', 256, 256, (g, w, h) => {
    g.fillStyle = '#363A44';
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 320; i++) {
      g.fillStyle = 'rgba(255,255,255,0.03)';
      g.fillRect(rnd(i * 2) * w, rnd(i * 5) * h, 4, 4);
    }
    // Road side stripes & center dashes
    g.fillStyle = '#F2F4F8';
    g.fillRect(10, 0, 8, h);
    g.fillRect(w - 18, 0, 8, h);
    g.fillStyle = '#FFD43B';
    g.fillRect(w / 2 - 5, 20, 10, 96);
    g.fillRect(w / 2 - 5, 148, 10, 96);
  }, [1, 14]),

  siding: (col = '#E46A4D') => makeCanvasTex('sid_' + col, 256, 256, (g, w, h) => {
    for (let i = 0; i < 8; i++) {
      const y = i * 32;
      g.fillStyle = shadeHex(col, 0.92 + (i % 2) * 0.08);
      g.fillRect(0, y, w, 30);
      g.fillStyle = shadeHex(col, 0.65);
      g.fillRect(0, y + 30, w, 2);
    }
  }, [2, 2]),

  checker: (c1 = '#DCE8F5', c2 = '#4D72A8', rep = [10, 10]) => makeCanvasTex(`chk_${c1}_${c2}`, 128, 128, (g, w, h) => {
    const half = w / 2;
    g.fillStyle = c1; g.fillRect(0, 0, w, h);
    g.fillStyle = c2; g.fillRect(0, 0, half, half); g.fillRect(half, half, half, half);
  }, rep),

  studioFloor: (c1 = '#EFF6FF', c2 = '#CBD5E1') => makeCanvasTex(`studio_floor_${c1}_${c2}`, 128, 128, (g, w, h) => {
    const half = w / 2;
    g.fillStyle = c1; g.fillRect(0, 0, w, h);
    g.fillStyle = c2; g.fillRect(0, 0, half, half); g.fillRect(half, half, half, half);
  }, [16, 16]),

  studioWallArt: () => makeCanvasTex('studio_wall_art', 512, 256, (g, w, h) => {
    g.fillStyle = '#FFFFFF';
    g.fillRect(0, 0, w, h);
    g.strokeStyle = '#CBD5E1';
    g.lineWidth = 10;
    g.strokeRect(8, 8, w - 16, h - 16);
    const cols = ['#2563EB', '#10B981', '#F59E0B'];
    for (let i = 0; i < 3; i++) {
      g.fillStyle = cols[i];
      g.beginPath(); g.roundRect(44 + i * 150, 56 + (i % 2) * 32, 116, 104, 16); g.fill();
      g.fillStyle = 'rgba(255,255,255,0.45)';
      g.fillRect(60 + i * 150, 80 + (i % 2) * 32, 84, 12);
    }
  }, [1, 1]),
};

function makeSkySphere(topHex, horHex, botHex = horHex) {
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    toneMapped: false,
    uniforms: {
      top: { value: new THREE.Color(topHex) },
      hor: { value: new THREE.Color(horHex) },
      bot: { value: new THREE.Color(botHex) },
    },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform vec3 top, hor, bot; varying vec3 vP; void main(){ float y = vP.y; vec3 c = y > 0.0 ? mix(hor, top, pow(clamp(y * 1.45, 0.0, 1.0), 0.7)) : mix(hor, bot, clamp(-y * 2.0, 0.0, 1.0)); gl_FragColor = vec4(c, 1.0); }',
  });
  const m = new THREE.Mesh(new THREE.SphereGeometry(260, 24, 16), mat);
  m.renderOrder = -20;
  return m;
}

export function makeSignTexture(lines, { bg = '#F8FAFC', border = '#EF4444', fg = '#111827', accent = '#EF4444' } = {}) {
  return makeCanvasTex(`sign_${lines.join('|')}_${bg}_${border}`, 512, 320, (g, w, h) => {
    g.fillStyle = bg;
    g.beginPath(); g.roundRect(0, 0, w, h, 24); g.fill();
    g.strokeStyle = border;
    g.lineWidth = 18;
    g.beginPath(); g.roundRect(14, 14, w - 28, h - 28, 18); g.stroke();
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    const step = (h - 60) / Math.max(1, lines.length);
    lines.forEach((ln, idx) => {
      const txt = ln.replace(/^!/, '');
      const isHot = ln.startsWith('!') || idx === 0;
      let fs = isHot ? 64 : 44;
      g.font = `900 ${fs}px Inter, sans-serif`;
      while (g.measureText(txt).width > w - 64 && fs > 18) {
        fs -= 3;
        g.font = `900 ${fs}px Inter, sans-serif`;
      }
      g.fillStyle = ln.startsWith('!') ? accent : fg;
      g.fillText(txt, w / 2, 42 + step * (idx + 0.5));
    });
  });
}

// ---------- Character Look Presets ----------
export const AVATAR_PRESETS = {
  leo:      { skin: '#F4C7A1', shirt: '#E0483E', pants: '#2B4C7E', shoes: '#FFFFFF', hair: '#EA6B26', hairStyle: 'spiky', floral: false },
  maya:     { skin: '#EEB996', shirt: '#8B5CF6', pants: '#1E293B', shoes: '#F472B6', hair: '#4A2C1D', hairStyle: 'bob',   floral: false, lashes: true },
  sam:      { skin: '#F2C5A0', shirt: '#2563EB', pants: '#1F2937', shoes: '#FBBF24', hair: '#1E1B18', hairStyle: 'part',  floral: false },
  owen:     { skin: '#DFAC89', shirt: '#0EA5E9', pants: '#334155', shoes: '#F8FAFC', hair: '#654321', hairStyle: 'cap',   capCol: '#1E293B' },
  grandma:  { skin: '#F2C6A5', shirt: '#342B4B', pants: '#2B233F', shoes: '#18181B', hair: '#E2E8F0', hairStyle: 'bun',   floral: true,  lashes: true },
  kai_sim:  { skin: '#F3C8A4', shirt: '#1E293B', pants: '#0F172A', shoes: '#38BDF8', hair: '#271912', hairStyle: 'spiky', trimCol: '#38BDF8' },
  zoe:      { skin: '#E9B490', shirt: '#10B981', pants: '#1E293B', shoes: '#FDE047', hair: '#3B2314', hairStyle: 'bun',   trimCol: '#A7F3D0', lashes: true },
  principal:{ skin: '#ECC09B', shirt: '#1F2937', pants: '#111827', shoes: '#090D16', hair: '#64748B', hairStyle: 'part',  tie: '#EF4444' },
  shadow:   { skin: '#090B10', shirt: '#090B10', pants: '#05060A', shoes: '#05060A', hair: '#05060A', hairStyle: 'spiky', isShadow: true },
};

// ---------- Articulated Roblox-Style 3D R6 Character ----------
export class BlockAvatar {
  constructor(presetName = 'leo') {
    const c = { ...(AVATAR_PRESETS[presetName] || AVATAR_PRESETS.leo) };
    this.c = c;
    this.group = new THREE.Group();

    // Dynamic Face Canvas (512x512 for razor-sharp @Gneef black-ink curves)
    this.faceCanvas = document.createElement('canvas');
    this.faceCanvas.width = 512;
    this.faceCanvas.height = 512;
    this.faceCtx = this.faceCanvas.getContext('2d');
    this.faceTex = new THREE.CanvasTexture(this.faceCanvas);
    this.faceTex.colorSpace = THREE.SRGBColorSpace;
    this._faceKey = '';

    // Dynamic Chest Counter Canvas
    this.chestCanvas = document.createElement('canvas');
    this.chestCanvas.width = 256;
    this.chestCanvas.height = 128;
    this.chestCtx = this.chestCanvas.getContext('2d');
    this.chestTex = new THREE.CanvasTexture(this.chestCanvas);
    this.chestTex.colorSpace = THREE.SRGBColorSpace;
    this._chestKey = '';

    // Overhead Sprite HUD (for Floating $ / Level / Rule values)
    this.hudCanvas = document.createElement('canvas');
    this.hudCanvas.width = 320;
    this.hudCanvas.height = 110;
    this.hudCtx = this.hudCanvas.getContext('2d');
    this.hudTex = new THREE.CanvasTexture(this.hudCanvas);
    this.hudTex.colorSpace = THREE.SRGBColorSpace;
    this._hudKey = '';

    // Materials (crinkled cotton shirts & sporty striped pants matching @Gneef aesthetic)
    this.skinMat = stdMat({ color: c.skin, roughness: 0.62 });
    const shirtTex = makeCanvasTex(`shirt_v2_${presetName}`, 256, 256, (g, w, h) => {
      g.fillStyle = c.shirt;
      g.fillRect(0, 0, w, h);

      // Stylized crinkled cotton fabric folds & soft crease highlights
      g.lineCap = 'round';
      for (let i = 0; i < 14; i++) {
        const y0 = 28 + rnd(i * 11) * (h - 56);
        const x0 = 16 + rnd(i * 17) * (w - 90);
        const dx = 42 + rnd(i * 23) * 58;
        const dy = (rnd(i * 29) - 0.5) * 26;
        g.strokeStyle = i % 2 === 0 ? 'rgba(0,0,0,0.13)' : 'rgba(255,255,255,0.11)';
        g.lineWidth = 3 + (i % 3);
        g.beginPath();
        g.moveTo(x0, y0);
        g.quadraticCurveTo(x0 + dx * 0.5, y0 + dy * 1.4, x0 + dx, y0 + dy);
        g.stroke();
      }
      // Crew collar & bottom hem rib shading
      g.fillStyle = 'rgba(0,0,0,0.16)';
      g.fillRect(0, h - 18, w, 18);
      g.fillStyle = shadeHex(c.shirt, 0.78);
      g.beginPath();
      g.ellipse(w * 0.5, 6, 46, 22, 0, 0, Math.PI);
      g.fill();

      if (c.floral) {
        for (let i = 0; i < 24; i++) {
          const fx = (rnd(i * 3) * 0.8 + 0.1) * w;
          const fy = (rnd(i * 7) * 0.8 + 0.1) * h;
          g.fillStyle = ['#FB923C', '#F472B6', '#FACC15', '#F87171'][i % 4];
          g.beginPath(); g.arc(fx, fy, 11, 0, 7); g.fill();
          g.fillStyle = '#FEF08A';
          g.beginPath(); g.arc(fx, fy, 4, 0, 7); g.fill();
        }
      } else if (c.tie) {
        g.fillStyle = '#F8FAFC';
        g.beginPath(); g.moveTo(w * 0.36, 0); g.lineTo(w * 0.64, 0); g.lineTo(w * 0.5, 48); g.closePath(); g.fill();
        g.fillStyle = c.tie;
        g.beginPath(); g.moveTo(w * 0.45, 14); g.lineTo(w * 0.55, 14); g.lineTo(w * 0.58, 175); g.lineTo(w * 0.5, 200); g.lineTo(w * 0.42, 175); g.closePath(); g.fill();
      } else if (!c.isShadow) {
        // Hoodie kangaroo pocket + crisp drawstring / sporty cotton seam
        g.fillStyle = shadeHex(c.shirt, 0.80);
        g.beginPath(); g.roundRect(w * 0.22, h * 0.62, w * 0.56, h * 0.26, 16); g.fill();
        g.strokeStyle = 'rgba(255,255,255,0.16)';
        g.lineWidth = 3;
        g.stroke();
        g.fillStyle = c.trimCol || 'rgba(255,255,255,0.55)';
        g.fillRect(w * 0.44, 10, 4, 48);
        g.fillRect(w * 0.54, 10, 4, 48);
      }
    });
    const pantsTex = makeCanvasTex(`pants_v2_${presetName}`, 128, 128, (g, w, h) => {
      g.fillStyle = c.pants;
      g.fillRect(0, 0, w, h);
      if (!c.isShadow) {
        // Crinkled denim/cotton knee creases
        for (let i = 0; i < 6; i++) {
          g.strokeStyle = i % 2 === 0 ? 'rgba(0,0,0,0.18)' : 'rgba(255,255,255,0.08)';
          g.lineWidth = 3;
          g.beginPath();
          g.moveTo(14, 34 + i * 14);
          g.quadraticCurveTo(w * 0.5, 38 + i * 14 + (i % 2 ? 4 : -4), w - 14, 34 + i * 14);
          g.stroke();
        }
        // Sporty dual side stripes + hem cuff
        const stripeCol = c.trimCol || 'rgba(248,250,252,0.82)';
        g.fillStyle = stripeCol;
        g.fillRect(10, 0, 7, h);
        g.fillRect(21, 0, 4, h);
        g.fillRect(w - 17, 0, 7, h);
        g.fillRect(w - 25, 0, 4, h);
        g.fillStyle = 'rgba(0,0,0,0.22)';
        g.fillRect(0, h - 12, w, 12);
      }
    });
    this.shirtMat = stdMat({ map: shirtTex, roughness: 0.74 });
    this.pantsMat = stdMat({ map: pantsTex, roughness: 0.76 });
    this.shoeMat = stdMat({ color: c.shoes, roughness: 0.52 });
    this.soleMat = stdMat({ color: c.isShadow ? '#05060A' : '#F8FAFC', roughness: 0.65 });
    this.hairMat = stdMat({ color: c.hair, roughness: 0.80 });

    // Hierarchy: bodyPivot (hip center at y = 0.72)
    this.hips = new THREE.Group();
    this.hips.position.set(0, 0.72, 0);
    this.group.add(this.hips);

    // Torso
    this.torso = new THREE.Group();
    this.torso.position.set(0, 0.40, 0);
    this.hips.add(this.torso);
    this.torsoMesh = addBox(0.84, 0.84, 0.42, this.shirtMat, 0, 0, 0, this.torso);

    // Optional Glowing Chest Display Badge
    this.chestMat = new THREE.MeshBasicMaterial({ map: this.chestTex, toneMapped: false });
    this.chestMesh = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.28, 0.05), [
      stdMat({ color: '#111827' }), stdMat({ color: '#111827' }),
      stdMat({ color: '#111827' }), stdMat({ color: '#111827' }),
      this.chestMat, stdMat({ color: '#111827' }),
    ]);
    this.chestMesh.position.set(0, 0.14, 0.22);
    this.chestMesh.visible = false;
    this.torso.add(this.chestMesh);

    // Head Group (Roblox cylindrical head look + neck stud + painted front decal plane)
    this.head = new THREE.Group();
    this.head.position.set(0, 0.69, 0);
    this.torso.add(this.head);

    addCyl(0.14, 0.16, 0.14, this.skinMat, 0, -0.30, 0, this.head, 16);
    this.headMesh = addCyl(0.29, 0.29, 0.56, this.skinMat, 0, 0, 0, this.head, 24);
    const capTop = addCyl(0.23, 0.29, 0.06, this.skinMat, 0, 0.30, 0, this.head, 24);
    capTop.castShadow = false;
    this.faceMat = new THREE.MeshBasicMaterial({ map: this.faceTex, transparent: true, toneMapped: false });
    const facePlane = new THREE.Mesh(new THREE.PlaneGeometry(0.46, 0.46), this.faceMat);
    facePlane.position.set(0, 0.01, 0.292);
    this.head.add(facePlane);

    // 3D Block Hair / Cap (castShadow=false avoids temple cylinder seam shadows)
    if (!c.isShadow) {
      const noSh = (m) => { m.castShadow = false; return m; };
      if (c.hairStyle === 'spiky') {
        noSh(addBox(0.64, 0.18, 0.62, this.hairMat, 0, 0.25, -0.02, this.head));
        noSh(addBox(0.58, 0.20, 0.24, this.hairMat, 0, 0.18, -0.22, this.head));
        noSh(addBox(0.24, 0.16, 0.24, this.hairMat, -0.14, 0.34, 0.08, this.head)).rotation.z = 0.35;
        noSh(addBox(0.24, 0.16, 0.24, this.hairMat, 0.12, 0.35, 0.06, this.head)).rotation.z = -0.3;
      } else if (c.hairStyle === 'bob') {
        noSh(addBox(0.66, 0.20, 0.64, this.hairMat, 0, 0.25, -0.02, this.head));
        noSh(addBox(0.14, 0.52, 0.54, this.hairMat, -0.31, -0.02, -0.04, this.head));
        noSh(addBox(0.14, 0.52, 0.54, this.hairMat, 0.31, -0.02, -0.04, this.head));
        noSh(addBox(0.64, 0.48, 0.16, this.hairMat, 0, 0.02, -0.26, this.head));
      } else if (c.hairStyle === 'bun') {
        noSh(addBox(0.62, 0.18, 0.60, this.hairMat, 0, 0.25, -0.02, this.head));
        noSh(addBox(0.26, 0.24, 0.24, this.hairMat, 0, 0.35, -0.26, this.head));
      } else if (c.hairStyle === 'cap') {
        const capM = stdMat({ color: c.capCol || '#1E293B' });
        noSh(addBox(0.64, 0.20, 0.62, capM, 0, 0.25, 0, this.head));
        noSh(addBox(0.58, 0.06, 0.34, capM, 0, 0.17, 0.32, this.head));
      } else {
        noSh(addBox(0.62, 0.18, 0.60, this.hairMat, 0, 0.25, -0.02, this.head));
        noSh(addBox(0.58, 0.28, 0.18, this.hairMat, 0, 0.08, -0.23, this.head));
      }
    }

    // Overhead Sprite HUD (positioned cleanly above hair without top-edge clipping)
    this.hudSprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: this.hudTex,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
    }));
    this.hudSprite.position.set(0, 0.72, 0);
    this.hudSprite.scale.set(1.16, 0.39, 1);
    this.hudSprite.visible = false;
    this.head.add(this.hudSprite);

    // Arms (pivot at shoulder y = 0.38 inside torso)
    this.armL = new THREE.Group();
    this.armL.position.set(-0.62, 0.36, 0);
    this.torso.add(this.armL);
    this.armLMesh = addBox(0.36, 0.78, 0.38, this.shirtMat, 0, -0.32, 0, this.armL);
    addBox(0.34, 0.18, 0.36, this.skinMat, 0, -0.68, 0, this.armL);

    this.armR = new THREE.Group();
    this.armR.position.set(0.62, 0.36, 0);
    this.torso.add(this.armR);
    this.armRMesh = addBox(0.36, 0.78, 0.38, this.shirtMat, 0, -0.32, 0, this.armR);
    addBox(0.34, 0.18, 0.36, this.skinMat, 0, -0.68, 0, this.armR);

    // Held Props Anchor at Right Hand
    this.handPropAnchor = new THREE.Group();
    this.handPropAnchor.position.set(0, -0.76, 0.18);
    this.armR.add(this.handPropAnchor);
    this._buildHandProps();

    // Frosted mottled stone texture for lower-leg stone encasement
    const stoneTex = makeCanvasTex('frosted_stone_v1', 128, 128, (g, w, h) => {
      g.fillStyle = '#94A3B8';
      g.fillRect(0, 0, w, h);
      for (let i = 0; i < 180; i++) {
        g.fillStyle = i % 3 === 0 ? '#CBD5E1' : (i % 3 === 1 ? '#64748B' : '#E2E8F0');
        g.fillRect(rnd(i * 3) * w, rnd(i * 7) * h, 6 + (i % 8), 5 + (i % 6));
      }
      g.strokeStyle = '#475569';
      g.lineWidth = 2.5;
      g.beginPath();
      g.moveTo(14, 22); g.lineTo(48, 52); g.lineTo(36, 98);
      g.moveTo(84, 14); g.lineTo(70, 62); g.lineTo(106, 94);
      g.stroke();
    });
    const stoneMat = stdMat({ map: stoneTex, roughness: 0.92, metalness: 0.04 });
    const frostMat = stdMat({ color: '#E2E8F0', roughness: 0.88, metalness: 0.02 });

    // Legs (pivot at hip) + sneaker sole + detachable frosted stone leg blocks
    this.legL = new THREE.Group();
    this.legL.position.set(-0.22, -0.02, 0);
    this.hips.add(this.legL);
    addBox(0.38, 0.60, 0.40, this.pantsMat, 0, -0.31, 0, this.legL);
    addBox(0.39, 0.12, 0.46, this.shoeMat, 0, -0.61, 0.03, this.legL);
    addBox(0.40, 0.055, 0.48, this.soleMat, 0, -0.68, 0.03, this.legL);
    this.stoneBlockL = new THREE.Group();
    addBox(0.48, 0.56, 0.52, stoneMat, 0, -0.45, 0.02, this.stoneBlockL);
    addBox(0.53, 0.11, 0.56, frostMat, 0, -0.17, 0.02, this.stoneBlockL);
    this.stoneBlockL.visible = false;
    this.legL.add(this.stoneBlockL);

    this.legR = new THREE.Group();
    this.legR.position.set(0.22, -0.02, 0);
    this.hips.add(this.legR);
    addBox(0.38, 0.60, 0.40, this.pantsMat, 0, -0.31, 0, this.legR);
    addBox(0.39, 0.12, 0.46, this.shoeMat, 0, -0.61, 0.03, this.legR);
    addBox(0.40, 0.055, 0.48, this.soleMat, 0, -0.68, 0.03, this.legR);
    this.stoneBlockR = new THREE.Group();
    addBox(0.48, 0.56, 0.52, stoneMat, 0, -0.45, 0.02, this.stoneBlockR);
    addBox(0.53, 0.11, 0.56, frostMat, 0, -0.17, 0.02, this.stoneBlockR);
    this.stoneBlockR.visible = false;
    this.legR.add(this.stoneBlockR);

    // Pogo Stick attached optionally beneath avatar feet
    this.pogoGroup = new THREE.Group();
    addCyl(0.05, 0.04, 1.35, stdMat({ color: '#EF4444', metalness: 0.4 }), 0, 0.68, 0.36, this.pogoGroup, 10);
    addBox(0.62, 0.08, 0.10, stdMat({ color: '#1F2937' }), 0, 1.34, 0.36, this.pogoGroup);
    addBox(0.46, 0.06, 0.12, stdMat({ color: '#FACC15' }), 0, 0.25, 0.36, this.pogoGroup);
    this.pogoGroup.visible = false;
    this.group.add(this.pogoGroup);

    // @Gneef Red Wheelbarrow rig (for saving steps down the street!)
    this.wheelbarrowGroup = new THREE.Group();
    const wbRedM = stdMat({ color: '#DC2626', roughness: 0.48, metalness: 0.25 });
    const wbWoodM = stdMat({ color: '#B45309', roughness: 0.82 });
    const wbDarkM = stdMat({ color: '#111827', roughness: 0.6 });
    // Tub body & sloped front wall
    addBox(0.86, 0.10, 1.02, wbRedM, 0, 0.48, 0.12, this.wheelbarrowGroup);
    addBox(0.08, 0.44, 1.06, wbRedM, -0.42, 0.68, 0.12, this.wheelbarrowGroup);
    addBox(0.08, 0.44, 1.06, wbRedM, 0.42, 0.68, 0.12, this.wheelbarrowGroup);
    const wbFront = addBox(0.86, 0.46, 0.08, wbRedM, 0, 0.70, 0.66, this.wheelbarrowGroup);
    wbFront.rotation.x = 0.26;
    addBox(0.86, 0.42, 0.08, wbRedM, 0, 0.68, -0.38, this.wheelbarrowGroup);
    // Wooden handles extending backward + support legs
    addBox(0.08, 0.08, 1.75, wbWoodM, -0.34, 0.42, -0.10, this.wheelbarrowGroup);
    addBox(0.08, 0.08, 1.75, wbWoodM, 0.34, 0.42, -0.10, this.wheelbarrowGroup);
    addBox(0.07, 0.42, 0.07, wbDarkM, -0.32, 0.21, -0.32, this.wheelbarrowGroup);
    addBox(0.07, 0.42, 0.07, wbDarkM, 0.32, 0.21, -0.32, this.wheelbarrowGroup);
    // Front wheel & rim
    this.wbWheel = new THREE.Group();
    this.wbWheel.position.set(0, 0.28, 0.84);
    const tire = addCyl(0.28, 0.28, 0.14, wbDarkM, 0, 0, 0, this.wbWheel, 16);
    tire.rotation.z = Math.PI / 2;
    const hub = addCyl(0.14, 0.14, 0.16, stdMat({ color: '#CBD5E1', metalness: 0.7 }), 0, 0, 0, this.wbWheel, 12);
    hub.rotation.z = Math.PI / 2;
    this.wheelbarrowGroup.add(this.wbWheel);
    this.wheelbarrowGroup.visible = false;
    this.group.add(this.wheelbarrowGroup);

    this.drawFace('neutral', 0, 0, false);
  }

  _buildHandProps() {
    this.props = {};
    // Flashlight
    const fl = new THREE.Group();
    addCyl(0.06, 0.06, 0.38, stdMat({ color: '#1E293B', metalness: 0.5 }), 0, 0, 0.14, fl, 10).rotation.x = Math.PI / 2;
    addCyl(0.09, 0.07, 0.1, new THREE.MeshBasicMaterial({ color: '#FEF08A', toneMapped: false }), 0, 0, 0.34, fl, 10).rotation.x = Math.PI / 2;
    fl.visible = false; this.handPropAnchor.add(fl); this.props.flashlight = fl;

    // Glowing Phone
    const ph = new THREE.Group();
    addBox(0.18, 0.30, 0.03, stdMat({ color: '#0F172A' }), 0, 0.05, 0.08, ph);
    addBox(0.14, 0.24, 0.035, new THREE.MeshBasicMaterial({ color: '#38BDF8', toneMapped: false }), 0, 0.05, 0.082, ph);
    ph.visible = false; this.handPropAnchor.add(ph); this.props.phone = ph;

    // Money Stack
    const cash = new THREE.Group();
    addBox(0.28, 0.14, 0.18, stdMat({ color: '#22C55E' }), 0, 0.02, 0.1, cash);
    addBox(0.08, 0.15, 0.19, stdMat({ color: '#FEF08A' }), 0, 0.02, 0.1, cash);
    cash.visible = false; this.handPropAnchor.add(cash); this.props.money = cash;

    // Golden Key
    const key = new THREE.Group();
    addBox(0.08, 0.08, 0.38, stdMat({ color: '#FACC15', metalness: 0.7, roughness: 0.25 }), 0, 0.02, 0.2, key);
    key.visible = false; this.handPropAnchor.add(key); this.props.key = key;

    // Screwdriver / Tool
    const tool = new THREE.Group();
    addCyl(0.04, 0.04, 0.2, stdMat({ color: '#EF4444' }), 0, 0, 0.08, tool, 8).rotation.x = Math.PI / 2;
    addCyl(0.015, 0.015, 0.3, stdMat({ color: '#CBD5E1', metalness: 0.8 }), 0, 0, 0.28, tool, 8).rotation.x = Math.PI / 2;
    tool.visible = false; this.handPropAnchor.add(tool); this.props.tool = tool;
  }

  drawFace(mood = 'neutral', blink = 0, talk = 0, _lieGlow = false) {
    const moodMap = {
      hook: 'curious',
      tense: 'determined',
      triumph: 'happy',
      warm: 'happy',
      twist: 'shock',
    };
    const effMood = moodMap[mood] || mood;
    const talkQ = talk <= 0.08 ? 0 : Math.round(Math.min(1, talk) * 3) / 3;
    const key = `${effMood}|${blink > 0.5 ? 1 : 0}|${talkQ}`;
    if (key === this._faceKey) return;
    this._faceKey = key;

    const g = this.faceCtx;
    g.clearRect(0, 0, 512, 512);
    g.save();
    g.scale(2, 2);

    if (this.c.isShadow) {
      // Glowing eerie eyes for Shadow twin
      g.fillStyle = effMood === 'angry' || effMood === 'scared' ? '#EF4444' : '#F8FAFC';
      g.beginPath(); g.ellipse(82, 106, 18, 24, 0, 0, 7); g.fill();
      g.beginPath(); g.ellipse(174, 106, 18, 24, 0, 0, 7); g.fill();
      g.restore();
      this.faceTex.needsUpdate = true;
      return;
    }

    // Rosy cheeks (happy / heart_eyes / smug / curious)
    if (effMood === 'happy' || effMood === 'heart_eyes' || effMood === 'smug' || effMood === 'curious') {
      g.fillStyle = (effMood === 'happy' || effMood === 'heart_eyes') ? 'rgba(244, 114, 182, 0.52)' : 'rgba(244, 114, 182, 0.28)';
      g.beginPath(); g.ellipse(46, 146, 22, 13, 0, 0, 7); g.fill();
      g.beginPath(); g.ellipse(210, 146, 22, 13, 0, 0, 7); g.fill();
    }

    // Anime gloom / panic vertical stripes + soft sweat droplet
    if (effMood === 'scared' || effMood === 'shock') {
      if (effMood === 'scared') {
        g.fillStyle = 'rgba(59, 130, 246, 0.35)';
        for (let sx = 44; sx <= 204; sx += 16) g.fillRect(sx, 14, 6, 44);
      }
      g.fillStyle = '#38BDF8';
      g.strokeStyle = '#090D16';
      g.lineWidth = 5;
      g.beginPath();
      g.moveTo(222, 42);
      g.quadraticCurveTo(238, 72, 222, 86);
      g.quadraticCurveTo(206, 72, 222, 42);
      g.closePath();
      g.fill();
      g.stroke();
      g.fillStyle = '#E0F2FE';
      g.beginPath(); g.arc(219, 69, 4, 0, 7); g.fill();
    }

    // Cartoon red anger vein on temple
    if (effMood === 'angry') {
      g.strokeStyle = '#EF4444';
      g.lineWidth = 7;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(206, 44); g.lineTo(220, 56); g.lineTo(234, 44);
      g.moveTo(206, 76); g.lineTo(220, 64); g.lineTo(234, 76);
      g.stroke();
    }

    // Waterfall tears for crying
    if (effMood === 'crying' || effMood === 'sad') {
      g.fillStyle = '#38BDF8';
      g.fillRect(62, 120, 32, 98);
      g.fillRect(162, 120, 32, 98);
      g.fillStyle = '#E0F2FE';
      g.fillRect(70, 126, 10, 82);
      g.fillRect(170, 126, 10, 82);
    }

    // Eyes (Razor-sharp black-ink decals)
    const exL = 82, exR = 174, ey = 104;
    const isIntense = effMood === 'shock' || effMood === 'scared' || effMood === 'crying' || effMood === 'angry' || effMood === 'dizzy' || effMood === 'heart_eyes';
    const drawLashes = (ex, isRight) => {
      if (!this.c.lashes) return;
      g.strokeStyle = '#090D16';
      g.lineWidth = 7;
      g.lineCap = 'round';
      const dir = isRight ? 1 : -1;
      g.beginPath();
      g.moveTo(ex + dir * 18, ey - 16); g.lineTo(ex + dir * 30, ey - 26);
      g.moveTo(ex + dir * 21, ey - 4); g.lineTo(ex + dir * 33, ey - 10);
      g.stroke();
    };

    if (effMood === 'happy') {
      // Crisp black-ink ^ ^ happy arched eyes
      g.strokeStyle = '#090D16';
      g.lineWidth = 11.5;
      g.lineCap = 'round';
      g.lineJoin = 'round';
      for (const [idx, ex] of [exL, exR].entries()) {
        g.beginPath();
        g.moveTo(ex - 25, ey + 10);
        g.quadraticCurveTo(ex, ey - 24, ex + 25, ey + 10);
        g.stroke();
        drawLashes(ex, idx === 1);
      }
    } else if (effMood === 'heart_eyes') {
      // Glossy crimson-pink hearts with crisp black-ink outline
      for (const ex of [exL, exR]) {
        g.save();
        g.translate(ex, ey + 4);
        g.fillStyle = '#F43F5E';
        g.strokeStyle = '#090D16';
        g.lineWidth = 6.5;
        g.lineJoin = 'round';
        g.beginPath();
        g.moveTo(0, 22);
        g.bezierCurveTo(-30, 2, -28, -28, 0, -10);
        g.bezierCurveTo(28, -28, 30, 2, 0, 22);
        g.closePath();
        g.fill();
        g.stroke();
        g.fillStyle = '#FFFFFF';
        g.beginPath(); g.arc(-9, -8, 4.5, 0, 7); g.fill();
        g.restore();
      }
    } else if (blink > 0.5 && !isIntense) {
      g.strokeStyle = '#090D16';
      g.lineWidth = 10;
      g.lineCap = 'round';
      g.beginPath(); g.moveTo(exL - 22, ey + 2); g.quadraticCurveTo(exL, ey - 8, exL + 22, ey + 2); g.stroke();
      g.beginPath(); g.moveTo(exR - 22, ey + 2); g.quadraticCurveTo(exR, ey - 8, exR + 22, ey + 2); g.stroke();
    } else if (effMood === 'dizzy') {
      g.strokeStyle = '#090D16';
      g.lineWidth = 11;
      g.lineCap = 'round';
      for (const ex of [exL, exR]) {
        g.beginPath();
        g.moveTo(ex - 20, ey - 20); g.lineTo(ex + 20, ey + 20);
        g.moveTo(ex + 20, ey - 20); g.lineTo(ex - 20, ey + 20);
        g.stroke();
      }
    } else if (effMood === 'deadpan') {
      for (const [idx, ex] of [exL, exR].entries()) {
        g.fillStyle = '#FFFFFF';
        g.strokeStyle = '#090D16';
        g.lineWidth = 7.5;
        g.beginPath(); g.ellipse(ex, ey + 5, 24, 17, 0, 0, 7); g.fill(); g.stroke();
        g.fillStyle = '#090D16';
        g.beginPath(); g.arc(ex + 3, ey + 7, 8, 0, 7); g.fill();
        g.fillStyle = this.c.skin;
        g.fillRect(ex - 29, ey - 20, 58, 22);
        g.strokeStyle = '#090D16';
        g.lineWidth = 9.5;
        g.lineCap = 'round';
        g.beginPath(); g.moveTo(ex - 26, ey + 2); g.lineTo(ex + 26, ey + 2); g.stroke();
        drawLashes(ex, idx === 1);
      }
    } else if (effMood === 'shock' || effMood === 'scared' || effMood === 'crying') {
      for (const [idx, ex] of [exL, exR].entries()) {
        g.fillStyle = '#FFFFFF';
        g.strokeStyle = '#090D16';
        g.lineWidth = 8.5;
        g.beginPath(); g.ellipse(ex, ey, 28, 35, 0, 0, 7); g.fill(); g.stroke();
        const pupilR = effMood === 'shock' ? 8.5 : (effMood === 'scared' ? 9.5 : 13);
        g.fillStyle = '#090D16';
        g.beginPath(); g.arc(ex, ey + (effMood === 'crying' ? 6 : 1), pupilR, 0, 7); g.fill();
        g.fillStyle = '#FFFFFF';
        g.beginPath(); g.arc(ex - 4, ey - 6, 4.5, 0, 7); g.fill();
        drawLashes(ex, idx === 1);
      }
    } else if (effMood === 'smug' || effMood === 'curious') {
      [exL, exR].forEach((ex, idx) => {
        const isSquint = idx === 1;
        g.fillStyle = '#090D16';
        g.beginPath();
        g.ellipse(ex, ey + (isSquint ? 4 : 0), isSquint ? 20 : 21, isSquint ? 14 : 28, 0, 0, 7);
        g.fill();
        g.fillStyle = '#FFFFFF';
        g.beginPath(); g.arc(ex + (effMood === 'smug' ? 4 : -5), ey - (isSquint ? 1 : 8), isSquint ? 5 : 8, 0, 7); g.fill();
        g.beginPath(); g.arc(ex + 6, ey + 9, 3.5, 0, 7); g.fill();
        drawLashes(ex, idx === 1);
      });
    } else {
      [exL, exR].forEach((ex, idx) => {
        if (effMood === 'angry') {
          g.fillStyle = '#FFFFFF';
          g.strokeStyle = '#090D16';
          g.lineWidth = 8;
          g.beginPath(); g.ellipse(ex, ey + 6, 24, 20, 0, 0, 7); g.fill(); g.stroke();
          g.fillStyle = '#090D16';
          g.beginPath(); g.arc(ex, ey + 6, 10.5, 0, 7); g.fill();
          g.fillStyle = '#FFFFFF';
          g.beginPath(); g.arc(ex - 4, ey + 1, 3.8, 0, 7); g.fill();
        } else {
          g.fillStyle = '#090D16';
          g.beginPath(); g.ellipse(ex, ey, 20, 28, 0, 0, 7); g.fill();
          g.fillStyle = '#FFFFFF';
          g.beginPath(); g.arc(ex - 6, ey - 9, 8, 0, 7); g.fill();
          g.beginPath(); g.arc(ex + 6, ey + 9, 4, 0, 7); g.fill();
        }
        drawLashes(ex, idx === 1);
      });
    }

    // Bold Black-Ink Eyebrows
    g.strokeStyle = '#090D16';
    g.lineWidth = 10.5;
    g.lineCap = 'round';
    if (effMood === 'angry' || effMood === 'determined') {
      g.lineWidth = 12;
      g.beginPath(); g.moveTo(exL - 28, ey - 40); g.lineTo(exL + 26, ey - 14); g.stroke();
      g.beginPath(); g.moveTo(exR + 28, ey - 40); g.lineTo(exR - 26, ey - 14); g.stroke();
    } else if (effMood === 'shock' || effMood === 'scared' || effMood === 'crying') {
      g.beginPath(); g.moveTo(exL - 24, ey - 44); g.quadraticCurveTo(exL, ey - 58, exL + 22, ey - 48); g.stroke();
      g.beginPath(); g.moveTo(exR + 24, ey - 44); g.quadraticCurveTo(exR, ey - 58, exR - 22, ey - 48); g.stroke();
    } else if (effMood === 'smug' || effMood === 'curious') {
      g.beginPath(); g.moveTo(exL - 22, ey - 38); g.quadraticCurveTo(exL, ey - 50, exL + 20, ey - 36); g.stroke();
      g.beginPath(); g.moveTo(exR - 20, ey - 24); g.lineTo(exR + 22, ey - 28); g.stroke();
    } else if (effMood === 'happy' || effMood === 'heart_eyes') {
      g.lineWidth = 8.5;
      g.beginPath(); g.moveTo(exL - 20, ey - 36); g.quadraticCurveTo(exL, ey - 48, exL + 20, ey - 36); g.stroke();
      g.beginPath(); g.moveTo(exR - 20, ey - 36); g.quadraticCurveTo(exR, ey - 48, exR + 20, ey - 36); g.stroke();
    }

    // Expressive Black-Ink Mouths + Word-Window Lip-Sync
    const my = 172;
    g.strokeStyle = '#090D16';
    g.lineWidth = 9.5;
    g.lineJoin = 'round';
    g.lineCap = 'round';
    if (talkQ > 0.08) {
      g.fillStyle = '#991B1B';
      g.beginPath(); g.ellipse(128, my + 4, 20 + talkQ * 10, 10 + talkQ * 16, 0, 0, 7); g.fill(); g.stroke();
      g.fillStyle = '#FB7185';
      g.beginPath(); g.ellipse(128, my + 12, 12, 6, 0, 0, 7); g.fill();
    } else if (effMood === 'shock') {
      g.fillStyle = '#DC2626';
      g.beginPath(); g.ellipse(128, my + 8, 25, 30, 0, 0, 7); g.fill(); g.stroke();
      g.fillStyle = '#FB7185';
      g.beginPath(); g.ellipse(128, my + 22, 15, 10, 0, 0, 7); g.fill();
    } else if (effMood === 'scared') {
      g.fillStyle = '#991B1B';
      g.beginPath(); g.roundRect(88, my - 10, 80, 38, 18); g.fill(); g.stroke();
      g.fillStyle = '#FFFFFF';
      g.fillRect(96, my - 6, 64, 10);
      g.fillRect(96, my + 16, 64, 10);
    } else if (effMood === 'crying') {
      g.fillStyle = '#991B1B';
      g.beginPath(); g.ellipse(128, my + 14, 28, 20, 0, Math.PI, Math.PI * 2); g.closePath(); g.fill(); g.stroke();
    } else if (effMood === 'dizzy') {
      g.beginPath();
      g.moveTo(96, my + 6); g.quadraticCurveTo(112, my - 10, 128, my + 6);
      g.quadraticCurveTo(144, my + 22, 160, my + 6); g.stroke();
      g.fillStyle = '#FB7185';
      g.beginPath(); g.arc(140, my + 16, 12, 0, Math.PI); g.fill(); g.stroke();
    } else if (effMood === 'angry') {
      g.fillStyle = '#FFFFFF';
      g.beginPath();
      g.moveTo(92, my + 18);
      g.quadraticCurveTo(128, my - 6, 164, my + 18);
      g.lineTo(160, my + 28);
      g.quadraticCurveTo(128, my + 8, 96, my + 28);
      g.closePath();
      g.fill();
      g.stroke();
    } else if (effMood === 'happy' || effMood === 'heart_eyes') {
      g.fillStyle = '#991B1B';
      g.beginPath(); g.arc(128, my - 8, 40, 0, Math.PI); g.closePath(); g.fill();
      g.fillStyle = '#FFFFFF';
      g.fillRect(94, my - 8, 68, 12);
      g.fillStyle = '#FB7185';
      g.beginPath(); g.ellipse(128, my + 18, 21, 12, 0, 0, 7); g.fill();
      g.lineWidth = 9;
      g.beginPath(); g.arc(128, my - 8, 40, 0, Math.PI); g.closePath(); g.stroke();
    } else if (effMood === 'smug') {
      g.beginPath(); g.moveTo(100, my + 8); g.quadraticCurveTo(134, my + 18, 158, my - 6); g.stroke();
    } else if (effMood === 'deadpan' || effMood === 'determined') {
      g.beginPath(); g.moveTo(98, my + 8); g.lineTo(158, my + 6); g.stroke();
    } else {
      g.beginPath(); g.moveTo(104, my + 4); g.quadraticCurveTo(128, my + 18, 152, my + 4); g.stroke();
    }
    g.restore();
    this.faceTex.needsUpdate = true;
  }

  setChestCounter(txt = '', danger = false) {
    if (!txt) {
      this.chestMesh.visible = false;
      return;
    }
    this.chestMesh.visible = true;
    const key = `${txt}|${danger ? 1 : 0}`;
    if (key === this._chestKey) return;
    this._chestKey = key;

    const g = this.chestCtx;
    g.clearRect(0, 0, 256, 128);
    g.fillStyle = '#070B14';
    g.beginPath(); g.roundRect(4, 4, 248, 120, 18); g.fill();
    const borderCol = danger ? '#EF4444' : '#34D399';
    g.strokeStyle = borderCol;
    g.lineWidth = 10;
    g.beginPath(); g.roundRect(8, 8, 240, 112, 14); g.stroke();

    g.fillStyle = danger ? (/^(0|000,?000|00:00)$/.test(txt) ? '#EF4444' : '#F59E0B') : '#34D399';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    let fs = 54;
    g.font = `900 ${fs}px Inter, sans-serif`;
    while (g.measureText(txt).width > 214 && fs > 20) {
      fs -= 3;
      g.font = `900 ${fs}px Inter, sans-serif`;
    }
    g.fillText(txt, 128, 66);
    this.chestTex.needsUpdate = true;
  }

  setHudBadge(txt = '', color = '#4FD1E8') {
    if (!txt) {
      this.hudSprite.visible = false;
      return;
    }
    this.hudSprite.visible = true;
    const key = `${txt}|${color}`;
    if (key === this._hudKey) return;
    this._hudKey = key;

    const g = this.hudCtx;
    g.clearRect(0, 0, 320, 110);
    g.fillStyle = 'rgba(11, 15, 25, 0.90)';
    g.strokeStyle = color;
    g.lineWidth = 6;
    g.beginPath(); g.roundRect(10, 12, 300, 86, 22); g.fill(); g.stroke();
    g.fillStyle = color;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    let fs = 42;
    g.font = `900 ${fs}px Inter, sans-serif`;
    while (g.measureText(txt).width > 260 && fs > 18) {
      fs -= 2;
      g.font = `900 ${fs}px Inter, sans-serif`;
    }
    g.fillText(txt, 160, 56);
    this.hudTex.needsUpdate = true;
  }

  setPose({
    anim = 'idle',
    t = 0,
    lt = 1,
    mood = 'neutral',
    blink = 0,
    talk = 0,
    chestText = '',
    chestDanger = false,
    hudText = '',
    hudColor = '#4FD1E8',
    lieGlow = false,
    stone = false,
    prop = '',
  } = {}) {
    this.drawFace(mood, blink, talk, lieGlow);
    this.setChestCounter(chestText, chestDanger);
    this.setHudBadge(hudText, hudColor);

    Object.entries(this.props).forEach(([k, mesh]) => {
      mesh.visible = (k === prop);
    });
    this.pogoGroup.visible = (anim === 'pogo');
    this.wheelbarrowGroup.visible = (anim === 'wheelbarrow');
    this.stoneBlockL.visible = !!stone;
    this.stoneBlockR.visible = !!stone;

    // Keep shirt/hair/skin consistent and non-neon
    this.skinMat.color.set(this.c.skin);
    this.shirtMat.color.set('#FFFFFF');
    this.pantsMat.color.set('#FFFFFF');

    // Snappy Roblox squash-and-stretch reaction pop on cut
    const popEnv = lt < 0.14 ? Math.sin((lt / 0.14) * Math.PI) * 0.09 : 0;
    this.group.scale.set(1 - popEnv * 0.45, 1 + popEnv, 1 - popEnv * 0.45);

    // Reset pivots cleanly
    this.hips.position.y = 0.72;
    this.hips.rotation.set(0, 0, 0);
    this.torso.rotation.set(0, 0, 0);
    this.head.rotation.set(0, 0, 0);
    this.armL.rotation.set(0, 0, 0);
    this.armR.rotation.set(0, 0, 0);
    this.legL.rotation.set(0, 0, 0);
    this.legR.rotation.set(0, 0, 0);

    // Expressive head attitude + lip-sync head bob
    if (mood === 'curious' || mood === 'smug' || mood === 'deadpan') {
      this.head.rotation.z = mood === 'deadpan' ? -0.11 : 0.12;
    } else if (mood === 'scared' || mood === 'shock') {
      this.head.rotation.z = Math.sin(t * 28) * 0.055;
    }
    this.head.rotation.x = talk > 0.3 ? Math.sin(t * 18) * 0.04 : 0;

    if (stone && anim !== 'wheelbarrow') {
      // Lower legs locked inside frosted stone blocks while upper torso panics/reacts
      this.torso.rotation.x = -0.06;
      this.torso.rotation.z = Math.sin(t * 14) * 0.05;
      this.armL.rotation.x = -0.55;
      this.armR.rotation.x = -0.55;
      this.armL.rotation.z = -0.35;
      this.armR.rotation.z = 0.35;
    } else if (anim === 'wheelbarrow') {
      // Sitting comfortably inside rolling red wheelbarrow saving steps!
      this.hips.position.y = 0.92 + Math.sin(t * 12) * 0.025;
      this.torso.rotation.x = -0.18;
      this.legL.rotation.x = -1.25;
      this.legR.rotation.x = -1.25;
      this.armL.rotation.x = -0.75;
      this.armR.rotation.x = -0.75;
      this.armL.rotation.z = -0.22;
      this.armR.rotation.z = 0.22;
      this.wbWheel.rotation.x = t * 11;
    } else if (anim === 'push') {
      const s = Math.sin(t * 9);
      this.hips.position.y = 0.72 + Math.abs(Math.cos(t * 9)) * 0.08;
      this.torso.rotation.x = 0.24;
      this.legL.rotation.x = s * 0.68;
      this.legR.rotation.x = -s * 0.68;
      this.armL.rotation.x = -1.15;
      this.armR.rotation.x = -1.15;
    } else if (anim === 'run' || anim === 'walk') {
      const freq = anim === 'run' ? 13 : 6.5;
      const amp = anim === 'run' ? 0.95 : 0.52;
      const s = Math.sin(t * freq);
      this.hips.position.y = 0.72 + Math.abs(Math.cos(t * freq)) * (anim === 'run' ? 0.14 : 0.05);
      this.torso.rotation.x = anim === 'run' ? 0.22 : 0.06;
      this.legL.rotation.x = s * amp;
      this.legR.rotation.x = -s * amp;
      this.armL.rotation.x = -s * amp * 0.9;
      this.armR.rotation.x = prop ? -0.9 : (s * amp * 0.9);
    } else if (anim === 'panic') {
      const w = Math.sin(t * 18);
      this.hips.position.y = 0.72 + Math.abs(Math.sin(t * 14)) * 0.08;
      this.torso.rotation.z = w * 0.12;
      this.armL.rotation.x = -2.4 + Math.sin(t * 16) * 0.35;
      this.armR.rotation.x = -2.4 - Math.sin(t * 16) * 0.35;
      this.armL.rotation.z = -0.35;
      this.armR.rotation.z = 0.35;
      this.head.rotation.y = Math.sin(t * 10) * 0.25;
    } else if (anim === 'zipline') {
      this.armL.rotation.x = -2.8;
      this.armR.rotation.x = -2.8;
      this.torso.rotation.x = -0.15 + Math.sin(t * 4) * 0.08;
      this.legL.rotation.x = 0.25 + Math.sin(t * 5) * 0.18;
      this.legR.rotation.x = -0.1 + Math.cos(t * 5) * 0.18;
    } else if (anim === 'pogo') {
      const hop = Math.abs(Math.sin(t * 8.5));
      this.hips.position.y = 0.78 + hop * 0.65;
      this.pogoGroup.position.y = hop * 0.65;
      this.armL.rotation.x = -1.2;
      this.armR.rotation.x = -1.2;
      this.legL.rotation.x = 0.35;
      this.legR.rotation.x = 0.35;
    } else if (anim === 'float') {
      this.hips.position.y = 1.25 + Math.sin(t * 2.5) * 0.28;
      this.torso.rotation.z = Math.sin(t * 1.8) * 0.18;
      this.armL.rotation.z = -0.9 + Math.sin(t * 4) * 0.4;
      this.armR.rotation.z = 0.9 - Math.sin(t * 4) * 0.4;
    } else if (anim === 'sit') {
      this.hips.position.y = 0.56;
      this.legL.rotation.x = -1.4;
      this.legR.rotation.x = -1.4;
      this.armL.rotation.x = -0.5;
      this.armR.rotation.x = -0.5;
    } else if (anim === 'celebrate') {
      const jmp = Math.abs(Math.sin(t * 8)) * 0.35;
      this.hips.position.y = 0.72 + jmp;
      this.armL.rotation.x = -2.45 + Math.sin(t * 10) * 0.22;
      this.armR.rotation.x = -2.45 - Math.sin(t * 10) * 0.22;
      this.armL.rotation.z = -0.36;
      this.armR.rotation.z = 0.36;
    } else if (anim === 'stone') {
      this.torso.rotation.x = -0.08;
      this.armL.rotation.z = -0.18;
      this.armR.rotation.z = 0.18;
    } else {
      // Lively breathing idle + subtle head glance
      this.hips.position.y = 0.72 + Math.sin(t * 3.0) * 0.025;
      this.armL.rotation.z = -0.10 - Math.sin(t * 2.2) * 0.04;
      this.armR.rotation.z = 0.10 + Math.sin(t * 2.2) * 0.04;
      if (prop) this.armR.rotation.x = -0.95 + Math.sin(t * 2.5) * 0.06;
      this.head.rotation.y = Math.sin(t * 1.6) * 0.14;
    }
  }
}

// ---------- Companions (Blocky Shiba Dog, AI Drone, Buzzing Bees) ----------
export function createCompanions() {
  // Blocky Dog
  const dog = new THREE.Group();
  const furM = stdMat({ color: '#E89B48' }), creamM = stdMat({ color: '#FFF4DC' }), darkM = stdMat({ color: '#111827' });
  addBox(0.50, 0.42, 0.92, furM, 0, 0.50, 0, dog);
  addBox(0.42, 0.24, 0.44, creamM, 0, 0.44, 0.34, dog);
  addBox(0.44, 0.42, 0.42, furM, 0, 0.78, 0.48, dog);
  addBox(0.24, 0.18, 0.24, creamM, 0, 0.68, 0.66, dog);
  addBox(0.10, 0.08, 0.08, darkM, 0, 0.74, 0.77, dog);
  addBox(0.08, 0.08, 0.04, darkM, -0.11, 0.84, 0.70, dog);
  addBox(0.08, 0.08, 0.04, darkM, 0.11, 0.84, 0.70, dog);
  addBox(0.12, 0.16, 0.10, furM, -0.15, 1.04, 0.48, dog);
  addBox(0.12, 0.16, 0.10, furM, 0.15, 1.04, 0.48, dog);
  const dLegs = [[-0.16, 0.34], [0.16, 0.34], [-0.16, -0.34], [0.16, -0.34]].map(([x, z]) =>
    addBox(0.14, 0.32, 0.14, furM, x, 0.18, z, dog)
  );
  const tail = addBox(0.14, 0.28, 0.14, furM, 0, 0.78, -0.45, dog);
  tail.rotation.x = -0.4;
  dog.update = (t) => {
    dog.position.y = Math.abs(Math.sin(t * 10)) * 0.14;
    dLegs.forEach((l, i) => { l.rotation.x = Math.sin(t * 10 + (i < 2 ? 0 : Math.PI)) * 0.55; });
    tail.rotation.z = Math.sin(t * 14) * 0.35;
  };

  // Friendly Daylight Studio Helper Drone (non-neon)
  const drone = new THREE.Group();
  addCyl(0.38, 0.38, 0.26, stdMat({ color: '#334155', metalness: 0.4, roughness: 0.35 }), 0, 0, 0, drone, 16);
  const ringMat = stdMat({ color: '#2563EB', roughness: 0.4 });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.44, 0.04, 8, 24), ringMat);
  ring.rotation.x = Math.PI / 2;
  drone.add(ring);
  const eye = new THREE.Mesh(new THREE.SphereGeometry(0.15, 12, 8), stdMat({ color: '#10B981', roughness: 0.3 }));
  eye.position.set(0, 0, 0.34);
  drone.add(eye);
  drone.update = (t, alert = false) => {
    const col = alert ? '#F59E0B' : '#2563EB';
    ringMat.color.set(col);
    eye.material.color.set(alert ? '#EF4444' : '#10B981');
    drone.position.y = 2.4 + Math.sin(t * 3.5) * 0.18;
    drone.rotation.y = Math.sin(t * 1.6) * 0.35;
  };

  // Buzzing Bees Swarm
  const bees = new THREE.Group();
  const beeList = [];
  for (let i = 0; i < 6; i++) {
    const b = new THREE.Group();
    addBox(0.18, 0.14, 0.24, stdMat({ color: '#FACC15' }), 0, 0, 0, b);
    addBox(0.19, 0.15, 0.08, stdMat({ color: '#111827' }), 0, 0, 0, b);
    addBox(0.28, 0.03, 0.14, stdMat({ color: '#E0F2FE', transparent: true, opacity: 0.8 }), 0, 0.1, 0, b);
    bees.add(b);
    beeList.push(b);
  }
  bees.update = (t) => {
    beeList.forEach((b, i) => {
      const a = t * 5 + i * 1.1;
      b.position.set(Math.cos(a) * 0.9, 1.9 + Math.sin(t * 7 + i) * 0.45, Math.sin(a) * 0.9);
      b.rotation.y = -a;
    });
  };

  // Park / Sidewalk Wooden Bench
  function buildBench() {
    const b = new THREE.Group();
    const woodM = stdMat({ color: '#C2783C', roughness: 0.78 });
    const ironM = stdMat({ color: '#1E293B', metalness: 0.55, roughness: 0.45 });
    // Seat planks & backrest planks
    addBox(1.9, 0.08, 0.24, woodM, 0, 0.52, -0.14, b);
    addBox(1.9, 0.08, 0.24, woodM, 0, 0.52, 0.14, b);
    addBox(1.9, 0.20, 0.07, woodM, 0, 0.84, -0.26, b);
    addBox(1.9, 0.20, 0.07, woodM, 0, 1.08, -0.26, b);
    // Cast-iron legs & armrests
    [-0.82, 0.82].forEach((lx) => {
      addBox(0.08, 0.52, 0.56, ironM, lx, 0.26, 0, b);
      addBox(0.07, 0.66, 0.08, ironM, lx, 0.84, -0.26, b);
      addBox(0.08, 0.07, 0.52, ironM, lx, 0.76, -0.02, b);
    });
    return b;
  }
  const bench = buildBench();

  // Surreal Glowing Sky Strings (vertical puppet/control threads reaching into sky)
  const sky_strings = new THREE.Group();
  const strMat = new THREE.MeshBasicMaterial({ color: '#BAE6FD', transparent: true, opacity: 0.78, toneMapped: false });
  const strGlowMat = new THREE.MeshBasicMaterial({ color: '#FACC15', transparent: true, opacity: 0.92, toneMapped: false });
  const stringThreads = [];
  const strOffsets = [[-0.65, 0.18], [0.65, 0.18], [-0.26, 0.08], [0.26, 0.08], [0, -0.14]];
  strOffsets.forEach(([sx, sz], idx) => {
    const col = addCyl(0.024, 0.018, 24.0, strMat, sx, 13.4, sz, sky_strings, 6);
    col.castShadow = false;
    const node = addCyl(0.055, 0.055, 0.09, strGlowMat, sx, 2.5 + idx * 0.45, sz, sky_strings, 8);
    node.castShadow = false;
    stringThreads.push({ col, node, baseY: 2.5 + idx * 0.45, idx });
  });
  sky_strings.update = (t) => {
    stringThreads.forEach((s) => {
      s.node.position.y = s.baseY + Math.sin(t * 3.4 + s.idx * 0.9) * 0.35;
      s.col.rotation.z = Math.sin(t * 2.2 + s.idx) * 0.015;
    });
  };

  return { dog, drone, bees, bench, sky_strings, buildBench };
}

// ---------- Soft Natural Sunlight Shafts (Zero Neon / No Additive Glow) ----------
function addShadowBeams(scene, { color = '#FFFBEB', opacity = 0.045, count = 4, spreadX = 8, startY = 8.5, z = -3.0, rotZ = -0.44 } = {}) {
  const g = new THREE.Group();
  const mat = new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity: Math.min(0.06, opacity),
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.NormalBlending,
  });
  for (let i = 0; i < count; i++) {
    const w = 1.4 + (i % 2) * 0.8;
    const beam = new THREE.Mesh(new THREE.PlaneGeometry(w, 18), mat);
    beam.position.set(-spreadX * 0.5 + (i / Math.max(1, count - 1)) * spreadX, startY, z - i * 1.6);
    beam.rotation.z = rotZ;
    beam.rotation.y = 0.14;
    beam.renderOrder = 5;
    g.add(beam);
  }
  scene.add(g);
  return g;
}

// ---------- 6 Cached 3D Worlds ----------
function buildSuburbanHouse(wallCol, roofCol, accentCol) {
  const g = new THREE.Group();
  addBox(4.8, 3.2, 4.4, stdMat({ map: WTEX.siding(wallCol) }), 0, 1.6, 0, g);
  const shape = new THREE.Shape();
  shape.moveTo(-2.7, 0); shape.lineTo(0, 1.9); shape.lineTo(2.7, 0); shape.closePath();
  const roofGeo = new THREE.ExtrudeGeometry(shape, { depth: 4.8, bevelEnabled: false });
  const roof = new THREE.Mesh(roofGeo, stdMat({ color: roofCol, roughness: 0.85 }));
  roof.position.set(0, 3.2, -2.4);
  roof.castShadow = true; roof.receiveShadow = true;
  g.add(roof);
  // Front door + lit warm windows + porch step
  addBox(1.0, 2.0, 0.12, stdMat({ color: accentCol }), 0, 1.0, 2.21, g);
  [-1.45, 1.45].forEach((wx) => {
    addBox(0.95, 0.95, 0.12, stdMat({ color: '#FFFFFF' }), wx, 1.9, 2.21, g);
    addBox(0.75, 0.75, 0.14, new THREE.MeshBasicMaterial({ color: '#BAE6FD', toneMapped: false }), wx, 1.9, 2.22, g);
  });
  addBox(2.2, 0.25, 1.2, stdMat({ color: '#D6CFC2' }), 0, 0.12, 2.7, g);
  return g;
}

function buildPineTree(s = 1, col = '#2E7D32') {
  const g = new THREE.Group();
  addCyl(0.28 * s, 0.36 * s, 1.8 * s, stdMat({ color: '#6D4C41' }), 0, 0.9 * s, 0, g, 8);
  addBox(2.4 * s, 1.3 * s, 2.4 * s, stdMat({ color: col }), 0, 2.2 * s, 0, g);
  addBox(1.8 * s, 1.2 * s, 1.8 * s, stdMat({ color: shadeHex(col, 1.12) }), 0, 3.2 * s, 0, g);
  addBox(1.1 * s, 1.1 * s, 1.1 * s, stdMat({ color: shadeHex(col, 1.22) }), 0, 4.1 * s, 0, g);
  return g;
}

export function buildAllWorlds() {
  const worlds = {};

  // 1. DAYLIGHT SUBURBAN TOWN (Gneef / Kai Classic)
  {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog('#BFE7FF', 26, 88);
    scene.add(makeSkySphere('#1D5CE8', '#7CC4FF', '#CDEEFF'));
    const lights = lightRig3D(scene, { key: '#FFF7E0', keyI: 2.95, keyPos: [10, 16, 12], sky: '#D6EEFF', ground: '#3F6212', hemiI: 1.15, shadowBox: 13 });

    // Clouds
    for (let i = 0; i < 6; i++) {
      const c = addBox(6 + (i % 3) * 2, 1.8, 3, new THREE.MeshBasicMaterial({ color: '#FFFFFF', toneMapped: false }), -24 + i * 11, 16 + (i % 2) * 3, -32 - (i % 3) * 8, scene);
      c.castShadow = false;
    }

    const ground = new THREE.Mesh(new THREE.PlaneGeometry(140, 140), stdMat({ map: WTEX.grass('#4CB944') }));
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    scene.add(ground);

    const road = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 120), stdMat({ map: WTEX.road() }));
    road.rotation.x = -Math.PI / 2;
    road.position.set(0, 0.02, -10);
    road.receiveShadow = true;
    scene.add(road);

    // Crisp Sidewalk Curbs along the sunny street
    const curbM = stdMat({ color: '#E2E8F0', roughness: 0.78 });
    addBox(0.9, 0.12, 120, curbM, -3.95, 0.06, -10, scene);
    addBox(0.9, 0.12, 120, curbM, 3.95, 0.06, -10, scene);

    const houseCols = [['#E05A47', '#7F1D1D', '#FACC15'], ['#3B82F6', '#1E3A8A', '#F8FAFC'], ['#10B981', '#065F46', '#FDE047'], ['#F59E0B', '#78350F', '#FFFFFF']];
    for (let i = 0; i < 4; i++) {
      const [wc, rc, ac] = houseCols[i];
      const hL = buildSuburbanHouse(wc, rc, ac);
      hL.position.set(-7.6, 0, -i * 9 - 2);
      hL.rotation.y = Math.PI / 2;
      scene.add(hL);
      const hR = buildSuburbanHouse(houseCols[(i + 2) % 4][0], rc, ac);
      hR.position.set(7.6, 0, -i * 9 - 5);
      hR.rotation.y = -Math.PI / 2;
      scene.add(hR);
      const tL = buildPineTree(1.05, '#2E7D32'); tL.position.set(-5.2, 0, -i * 9 + 2); scene.add(tL);
      const tR = buildPineTree(0.95, '#16A34A'); tR.position.set(5.2, 0, -i * 9 - 1); scene.add(tR);
    }

    // Utility poles + overhead zip-line wire (for Grandma ziplining beat!)
    [-4.2, 4.2].forEach((x) => {
      addCyl(0.14, 0.16, 7.0, stdMat({ color: '#5C4033' }), x, 3.5, -2, scene, 8);
    });
    const wire = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 9.0, 6), stdMat({ color: '#111827' }));
    wire.rotation.z = Math.PI / 2;
    wire.position.set(0, 6.2, -2);
    scene.add(wire);

    // Crisp diagonal sun/shadow light shafts across street
    addShadowBeams(scene, { color: '#FFFBEB', opacity: 0.075, count: 4, spreadX: 7.5, startY: 8.5, z: -2.5, rotZ: -0.45 });

    // Floating roadside World Rule Signboard (swappable texture, repositioned per aspect!)
    const signGroup = new THREE.Group();
    addCyl(0.07, 0.07, 2.9, stdMat({ color: '#94A3B8' }), 0, 1.45, 0, signGroup, 8);
    const signFaceMat = new THREE.MeshBasicMaterial({ map: makeSignTexture(['NO', 'RUNNING', '!EMERGENCIES', '!ONLY']), toneMapped: false });
    const signBoard = new THREE.Mesh(new THREE.BoxGeometry(1.9, 1.25, 0.10), [
      stdMat({ color: '#CBD5E1' }), stdMat({ color: '#CBD5E1' }), stdMat({ color: '#CBD5E1' }), stdMat({ color: '#CBD5E1' }),
      signFaceMat, stdMat({ color: '#CBD5E1' }),
    ]);
    signBoard.position.set(0, 2.85, 0.06);
    signBoard.castShadow = true;
    signGroup.add(signBoard);
    signGroup.position.set(2.0, 0, -4.0);
    signGroup.rotation.y = -0.22;
    scene.add(signGroup);

    worlds.town = { scene, lights, signFaceMat, signGroup, anim(t, opts = {}) {} };
  }

  // 2. WARM SCHOOL CLASSROOM ('Room 9' / Classroom Scenes)
  {
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#27221E');
    const lights = lightRig3D(scene, { key: '#FFE6BF', keyI: 2.5, keyPos: [-5, 9, 6], sky: '#FEF3C7', ground: '#92400E', hemiI: 1.3, shadowBox: 12 });

    const fl = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), stdMat({ map: WTEX.checker('#DCE8F5', '#3B6BA5', [12, 12]), roughness: 0.5 }));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; scene.add(fl);

    const wallM = stdMat({ color: '#FDE68A' });
    addBox(24, 8, 0.3, wallM, 0, 4, -7.5, scene);
    addBox(0.3, 8, 24, wallM, -7.5, 4, 0, scene);
    addBox(0.3, 8, 24, wallM, 7.5, 4, 0, scene);

    // Front Chalkboard + Teacher Desk + Door
    const boardGroup = new THREE.Group();
    addBox(5.2, 2.2, 0.14, stdMat({ color: '#78350F' }), 0, 4.05, -7.32, boardGroup);
    const boardMat = new THREE.MeshBasicMaterial({ map: makeSignTexture(['ROOM 9', '!EMPTY BY 3:00'], { bg: '#14532D', border: '#854D0E', fg: '#F8FAFC', accent: '#FACC15' }), toneMapped: false });
    addBox(4.8, 1.85, 0.18, boardMat, 0, 4.05, -7.28, boardGroup);
    scene.add(boardGroup);

    // Door with Red 'PAST DUE / ROOM 9' Frame
    const doorMesh = addBox(1.8, 3.8, 0.2, stdMat({ color: '#9A3412' }), -4.6, 1.9, -7.30, scene);

    // Window & Curtain (Right Wall) + Diagonal Window Sunlight Shadow Beams
    addBox(0.15, 3.2, 4.2, new THREE.MeshBasicMaterial({ color: '#BAE6FD', toneMapped: false }), 7.32, 3.3, -1.5, scene);
    const curtain = addBox(0.25, 3.4, 1.8, stdMat({ color: '#DC2626' }), 7.22, 3.3, -0.3, scene);
    addShadowBeams(scene, { color: '#FEF08A', opacity: 0.08, count: 3, spreadX: 4.5, startY: 4.8, z: -1.5, rotZ: 0.58 });

    // Wall Clock above Board
    addCyl(0.65, 0.65, 0.12, new THREE.MeshBasicMaterial({ color: '#FFFFFF' }), 4.6, 4.8, -7.28, scene, 20).rotation.x = Math.PI / 2;
    const clockHand = addBox(0.07, 0.45, 0.15, stdMat({ color: '#111827' }), 4.6, 4.95, -7.20, scene);

    // 6 Wooden Student Desks
    const desks = [];
    for (let row = 0; row < 2; row++) {
      for (let col = -1; col <= 1; col++) {
        const dg = new THREE.Group();
        addBox(1.4, 0.12, 0.9, stdMat({ color: '#D97706' }), 0, 1.05, 0, dg);
        addBox(1.1, 0.9, 0.7, stdMat({ color: '#475569' }), 0, 0.5, 0, dg);
        addBox(1.0, 0.12, 0.8, stdMat({ color: '#B45309' }), 0, 0.68, 0.9, dg);
        dg.position.set(col * 2.5, 0, -2.5 + row * 2.6);
        scene.add(dg);
        desks.push(dg);
      }
    }

    worlds.classroom = {
      scene, lights, signFaceMat: boardMat, signGroup: boardGroup, boardMat, doorMesh, curtain, clockHand, desks,
      anim(t, opts = {}) {
        clockHand.rotation.z = opts.alarm ? t * 4.0 : -t * 0.35;
        if (opts.curtainOpen) curtain.position.z = -1.6 + Math.sin(t * 2) * 0.1;
        desks.forEach((d, idx) => { d.rotation.y = opts.creepy ? Math.sin(t * 1.5 + idx) * 0.25 : 0; });
      },
    };
  }

  // 3. EERIE MIDNIGHT STREET ('Sleep Illegal After 12 / 3 AM Knocks')
  {
    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2('#131126', 0.036);
    scene.add(makeSkySphere('#080716', '#251B42', '#131126'));
    const lights = lightRig3D(scene, { key: '#A5B4FC', keyI: 1.55, keyPos: [-8, 16, 10], rimCol: '#F43F5E', rimI: 1.1, sky: '#312E81', ground: '#0F172A', hemiI: 0.95 });

    // Glowing Full Moon
    const moon = new THREE.Mesh(new THREE.SphereGeometry(5.5, 24, 16), new THREE.MeshBasicMaterial({ color: '#FEF9C3', toneMapped: false }));
    moon.position.set(0, 26, -68);
    scene.add(moon);

    const gnd = new THREE.Mesh(new THREE.PlaneGeometry(140, 140), stdMat({ color: '#1E293B', roughness: 0.4 }));
    gnd.rotation.x = -Math.PI / 2; gnd.receiveShadow = true; scene.add(gnd);
    const road = new THREE.Mesh(new THREE.PlaneGeometry(7.0, 120), stdMat({ map: WTEX.road(), roughness: 0.35 }));
    road.rotation.x = -Math.PI / 2; road.position.set(0, 0.02, -10); road.receiveShadow = true; scene.add(road);

    for (let i = 0; i < 4; i++) {
      const h = buildSuburbanHouse('#334155', '#0F172A', '#EF4444');
      h.position.set(-7.5, 0, -i * 9 - 2); h.rotation.y = Math.PI / 2; scene.add(h);
      const hR = buildSuburbanHouse('#1E293B', '#090D16', '#EF4444');
      hR.position.set(7.5, 0, -i * 9 - 5); hR.rotation.y = -Math.PI / 2; scene.add(hR);
      // Warm Amber Streetlamp
      [-4.2, 4.2].forEach((lx) => {
        addCyl(0.08, 0.1, 4.5, stdMat({ color: '#111827' }), lx, 2.25, -i * 9, scene, 8);
        addBox(0.4, 0.4, 0.4, new THREE.MeshBasicMaterial({ color: '#FDE047', toneMapped: false }), lx, 4.6, -i * 9, scene);
      });
    }

    const nightSignGroup = new THREE.Group();
    const nightSignMat = new THREE.MeshBasicMaterial({ map: makeSignTexture(['PAST DUE', '!MIDNIGHT RULE'], { bg: '#450A0A', border: '#EF4444', fg: '#FFFFFF', accent: '#FACC15' }), toneMapped: false });
    addBox(2.0, 1.15, 0.12, nightSignMat, 0, 2.4, 0, nightSignGroup);
    nightSignGroup.position.set(1.9, 0, -4.4);
    nightSignGroup.rotation.y = -0.22;
    scene.add(nightSignGroup);

    const alarmLight = new THREE.PointLight('#EF4444', 0, 20, 1.5);
    alarmLight.position.set(0, 4, 2);
    scene.add(alarmLight);

    worlds.night_town = {
      scene, lights, signFaceMat: nightSignMat, signGroup: nightSignGroup, alarmLight,
      anim(t, opts = {}) {
        alarmLight.intensity = opts.alarm ? (0.5 + 0.5 * Math.sin(t * 14)) * 18 : 0;
      },
    };
  }

  // 4. COLORFUL DAYLIGHT STUDIO & TECH LAB (PromptLogic Colorful Daylight Rule - Zero Neon)
  {
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#EFF6FF');
    scene.fog = new THREE.Fog('#DBEAFE', 28, 92);
    scene.add(makeSkySphere('#2563EB', '#93C5FD', '#EFF6FF'));
    const lights = lightRig3D(scene, { key: '#FFFFFF', keyI: 2.65, keyPos: [6, 14, 10], rimCol: '#93C5FD', rimI: 0.75, sky: '#EFF6FF', ground: '#94A3B8', hemiI: 1.25 });

    const floor = new THREE.Mesh(new THREE.PlaneGeometry(140, 140), stdMat({ map: WTEX.studioFloor('#EFF6FF', '#CBD5E1'), roughness: 0.45 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

    // Colorful crisp daylight tech studio architecture & whiteboard
    addBox(24, 7.5, 0.3, stdMat({ color: '#FFFFFF' }), 0, 3.75, -8.5, scene);
    addBox(24, 0.45, 0.35, stdMat({ color: '#2563EB' }), 0, 0.25, -8.35, scene);
    addBox(5.6, 2.8, 0.16, stdMat({ color: '#CBD5E1' }), 0, 3.5, -8.25, scene);
    addBox(5.2, 2.5, 0.18, new THREE.MeshBasicMaterial({ map: WTEX.studioWallArt(), toneMapped: false }), 0, 3.5, -8.18, scene);

    // Workbench & friendly plants
    addBox(3.8, 0.16, 1.3, stdMat({ color: '#D97706' }), 0, 0.96, -5.0, scene);
    addBox(1.25, 0.8, 0.08, stdMat({ color: '#1E293B' }), -0.75, 1.55, -5.2, scene);
    addBox(1.1, 0.66, 0.1, stdMat({ color: '#2563EB' }), -0.75, 1.55, -5.18, scene);
    addBox(1.25, 0.8, 0.08, stdMat({ color: '#1E293B' }), 0.75, 1.55, -5.2, scene);
    addBox(1.1, 0.66, 0.1, stdMat({ color: '#10B981' }), 0.75, 1.55, -5.18, scene);
    [-4.8, 4.8].forEach((px) => {
      addCyl(0.42, 0.34, 0.7, stdMat({ color: '#F59E0B' }), px, 0.35, -6.2, scene, 10);
      addBox(0.88, 0.88, 0.88, stdMat({ color: '#10B981' }), px, 1.05, -6.2, scene);
    });

    const studioSignMat = new THREE.MeshBasicMaterial({ map: makeSignTexture(['+$100 / BLINK', '!PRICES SCALE'], { bg: '#FFFFFF', border: '#2563EB', fg: '#1E293B', accent: '#10B981' }), toneMapped: false });
    const studioBoard = addBox(2.9, 1.45, 0.14, studioSignMat, 0, 3.05, -6.4, scene);

    const alarmLight = new THREE.PointLight('#F59E0B', 0, 18, 1.5);
    alarmLight.position.set(0, 4.5, 2);
    scene.add(alarmLight);

    const labWorld = {
      scene, lights, signFaceMat: studioSignMat, signGroup: studioBoard, holoBoard: studioBoard, alarmLight,
      anim(t, opts = {}) {
        studioBoard.position.y = 3.05 + Math.sin(t * 2.2) * 0.08;
        alarmLight.intensity = opts.alarm ? (0.5 + 0.5 * Math.sin(t * 10)) * 8 : 0;
      },
    };
    worlds.lab_studio = labWorld;
    worlds.cyber_city = labWorld;
  }

  // 5. HOSPITAL / CONTAINMENT LAB CORRIDOR
  {
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#0F172A');
    const lights = lightRig3D(scene, { key: '#E2E8F0', keyI: 2.3, keyPos: [0, 8, 6], rimCol: '#38BDF8', rimI: 1.0, sky: '#BAE6FD', ground: '#334155', hemiI: 1.25 });

    const fl = new THREE.Mesh(new THREE.PlaneGeometry(24, 32), stdMat({ map: WTEX.checker('#E2E8F0', '#94A3B8', [10, 14]), roughness: 0.35 }));
    fl.rotation.x = -Math.PI / 2; fl.receiveShadow = true; scene.add(fl);

    const wM = stdMat({ color: '#CBD5E1' });
    addBox(0.3, 6.5, 32, wM, -5.2, 3.25, -4, scene);
    addBox(0.3, 6.5, 32, wM, 5.2, 3.25, -4, scene);
    addBox(12, 6.5, 0.3, stdMat({ color: '#334155' }), 0, 3.25, -14, scene);
    // Double Security Vault Doors + overhead lights
    addBox(3.4, 4.2, 0.22, stdMat({ color: '#475569', metalness: 0.6 }), 0, 2.1, -13.8, scene);
    const labSignMat = new THREE.MeshBasicMaterial({ map: makeSignTexture(['SECURITY', '!ALERT LEVEL 5'], { bg: '#111827', border: '#EF4444', fg: '#38BDF8', accent: '#EF4444' }), toneMapped: false });
    addBox(2.8, 1.1, 0.14, labSignMat, 0, 4.9, -13.65, scene);
    [-2, -6, -10].forEach((z) => {
      addBox(2.4, 0.14, 0.5, new THREE.MeshBasicMaterial({ color: '#F0F9FF', toneMapped: false }), 0, 5.8, z, scene);
    });

    // Crisp overhead spotlight beams
    addShadowBeams(scene, { color: '#BAE6FD', opacity: 0.08, count: 3, spreadX: 4.0, startY: 5.2, z: -2.0, rotZ: -0.22 });

    const sirenBeacon = addCyl(0.24, 0.24, 0.32, new THREE.MeshBasicMaterial({ color: '#EF4444', toneMapped: false }), 0, 5.6, -12, scene, 12);
    const alarmLight = new THREE.PointLight('#EF4444', 0, 22, 1.5);
    alarmLight.position.set(0, 5, -6);
    scene.add(alarmLight);

    worlds.facility = {
      scene, lights, signFaceMat: labSignMat, sirenBeacon, alarmLight,
      anim(t, opts = {}) {
        const on = !!opts.alarm;
        sirenBeacon.visible = on;
        alarmLight.intensity = on ? (0.5 + 0.5 * Math.sin(t * 16)) * 24 : 0;
      },
    };
  }

  // 6. SURREAL FLOATING SKY VOID ('What If / Endless Portal')
  {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog('#C4B5FD', 24, 90);
    scene.add(makeSkySphere('#3B0764', '#DDD6FE', '#A78BFA'));
    const lights = lightRig3D(scene, { key: '#FEF08A', keyI: 2.5, keyPos: [9, 14, 10], rimCol: '#C084FC', rimI: 1.2, sky: '#EDE9FE', ground: '#4C1D95', hemiI: 1.3 });

    // Floating Island Platform
    addBox(12, 1.4, 12, stdMat({ map: WTEX.checker('#F8FAFC', '#C4B5FD', [6, 6]) }), 0, -0.7, 0, scene);
    addBox(12.2, 0.35, 12.2, stdMat({ color: '#FACC15' }), 0, -1.5, 0, scene);

    // Floating Surreal Mirror Portal Archway
    const arch = new THREE.Group();
    addBox(0.45, 4.6, 0.45, stdMat({ color: '#F59E0B', metalness: 0.6 }), -1.6, 2.3, -4.2, arch);
    addBox(0.45, 4.6, 0.45, stdMat({ color: '#F59E0B', metalness: 0.6 }), 1.6, 2.3, -4.2, arch);
    addBox(3.65, 0.45, 0.45, stdMat({ color: '#F59E0B', metalness: 0.6 }), 0, 4.6, -4.2, arch);
    const portalMat = new THREE.MeshBasicMaterial({ color: '#38BDF8', toneMapped: false, transparent: true, opacity: 0.78 });
    const portalPlane = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 4.2), portalMat);
    portalPlane.position.set(0, 2.3, -4.2);
    arch.add(portalPlane);
    scene.add(arch);

    // Surreal Sky Strings & crisp ethereal sunbeam shafts
    addShadowBeams(scene, { color: '#FDE047', opacity: 0.085, count: 4, spreadX: 8, startY: 8.0, z: -2.0, rotZ: -0.35 });
    const skyStrM = new THREE.MeshBasicMaterial({ color: '#F8FAFC', transparent: true, opacity: 0.48, toneMapped: false });
    for (let i = -3; i <= 3; i++) {
      if (i === 0) continue;
      addCyl(0.015, 0.015, 28, skyStrM, i * 1.4, 13, -3.5 - Math.abs(i) * 0.7, scene, 6).castShadow = false;
    }

    // Orbiting Surreal Floating Cubes
    const cubes = [];
    for (let i = 0; i < 8; i++) {
      const cb = addBox(1.1, 1.1, 1.1, stdMat({ color: i % 2 ? '#F472B6' : '#38BDF8' }), Math.cos(i) * 8, 2 + i * 0.8, Math.sin(i) * 8 - 4, scene);
      cubes.push(cb);
    }

    worlds.sky_void = {
      scene, lights, portalMat, cubes,
      anim(t) {
        cubes.forEach((c, i) => {
          c.position.y = 2.5 + Math.sin(t * 2.2 + i) * 0.7;
          c.rotation.x = t * 0.7 + i;
          c.rotation.y = t * 0.9 + i;
        });
      },
    };
  }

  return worlds;
}
