// Fast Three.js WebGL Cinema Engine for 3D Block-World Storytelling (@therealkai37 / @Gneef aesthetic).
import * as THREE from 'three';
import { W, H } from './lib.js';
export { W, H };

const Q = new URLSearchParams(typeof location !== 'undefined' ? location.search : '');
export const RES = +(Q.get('res') || 1);
export const SHADOW = +(Q.get('shadow') || 1024);

export function makeEngine3D(canvas, { w = W, h = H } = {}) {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  renderer.setSize(w, h, false);
  renderer.setPixelRatio(1);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  return {
    renderer,
    render(scene, camera, opts = {}) {
      if (opts.exposure != null) renderer.toneMappingExposure = opts.exposure;
      renderer.render(scene, camera);
    },
    resize(nw, nh) {
      renderer.setSize(nw, nh, false);
    },
  };
}

export function lightRig3D(scene, {
  key = '#FFF1DA',
  keyI = 2.6,
  keyPos = [7, 13, 8],
  rimCol = '#9AC8FF',
  rimI = 0.85,
  sky = '#BFE2FF',
  ground = '#6D685C',
  hemiI = 1.15,
  shadowBox = 15,
  target = [0, 1, 0],
} = {}) {
  const g = new THREE.Group();
  scene.add(g);

  const k = new THREE.DirectionalLight(key, keyI);
  k.position.set(...keyPos);
  k.target.position.set(...target);
  k.castShadow = true;
  k.shadow.mapSize.set(SHADOW, SHADOW);
  k.shadow.bias = -0.0005;
  k.shadow.normalBias = 0.025;
  Object.assign(k.shadow.camera, {
    left: -shadowBox,
    right: shadowBox,
    top: shadowBox,
    bottom: -shadowBox,
    near: 0.5,
    far: 50,
  });
  k.shadow.camera.updateProjectionMatrix();
  g.add(k, k.target);

  const r = new THREE.DirectionalLight(rimCol, rimI);
  r.position.set(-8, 6, -9);
  g.add(r);

  const hemi = new THREE.HemisphereLight(sky, ground, hemiI);
  g.add(hemi);
  return { key: k, rim: r, hemi, group: g };
}

export function camera3D(fov = 44) {
  return new THREE.PerspectiveCamera(fov, W / H, 0.1, 450);
}
