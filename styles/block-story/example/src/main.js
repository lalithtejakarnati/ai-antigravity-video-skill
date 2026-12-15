// Boot: fonts -> script + timing -> Three.js 3D engine -> captions -> shots.
// Renders 3D WebGL frame to #gl, blits to #cv (with @therealkai37 9:16-in-16:9 blurred pillarboxes when wide),
// draws subtle 2D atmosphere, compilation chapter badge, & pure white pop captions.
import { W, H, setCtx, ctx, clamp, setResolution } from './core/lib.js';
import { T, loadTiming } from './core/timing.js';
import { buildCaptions, drawCaption, drawCompilationOverlay, captionList } from './core/captions.js';
import { makeEngine3D, RES } from './core/engine3d.js';
import { buildShots } from './shots.js';

const cv = document.getElementById('cv');
const GL = document.getElementById('gl');
setCtx(cv.getContext('2d'));
const OP = (window.OP = { ready: false });

function draw(t) {
  t = clamp(t, 0, T.dur - 1e-4);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha = 1;
  ctx.letterSpacing = '0px';
  ctx.filter = 'none';
  const S = OP._shots;
  let i = S.length - 1;
  while (i > 0 && S[i].at > t) i--;
  const sh = S[i];
  const end = i < S.length - 1 ? S[i + 1].at : T.dur;
  const d = end - sh.at;
  const lt = t - sh.at;

  const isWide = W > H;
  const storyW = isWide ? 608 : W;
  const storyH = H;
  const storyX = isWide ? Math.round((W - storyW) / 2) : 0;
  const frameRect = { x: storyX, y: 0, w: storyW, h: storyH, isWide };

  const blit = (opts = {}) => {
    const slideX = opts.slideX || 0;
    const zoomScale = opts.zoomScale || 1;
    // Slight edge-pad scale during whip-slides so background edges never expose empty canvas
    const minPadScale = slideX ? 1 + (Math.abs(slideX) * 2.2) / storyW : 1;
    const effScale = Math.max(zoomScale, minPadScale);

    if (isWide) {
      // @therealkai37 Signature 16:9 Compilation Layout: live zoomed Gaussian-blurred pillarboxes
      ctx.save();
      ctx.filter = 'blur(24px) brightness(0.72)';
      const cropY = Math.round(GL.height * 0.14);
      const cropH = Math.round(GL.height * 0.72);
      ctx.drawImage(GL, 0, cropY, GL.width, cropH, -56, -56, W + 112, H + 112);
      ctx.restore();

      // Subtle vertical rim glow/vignette framing the centered 9:16 story action
      ctx.save();
      ctx.fillStyle = 'rgba(0, 0, 0, 0.42)';
      ctx.fillRect(storyX - 8, 0, storyW + 16, storyH);
      ctx.beginPath();
      ctx.rect(storyX, 0, storyW, storyH);
      ctx.clip();
      const dw = storyW * effScale;
      const dh = storyH * effScale;
      const dx = storyX + (storyW - dw) / 2 + slideX;
      const dy = (storyH - dh) / 2;
      ctx.drawImage(GL, dx, dy, dw, dh);
      ctx.restore();

      ctx.save();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(storyX, 0); ctx.lineTo(storyX, storyH);
      ctx.moveTo(storyX + storyW, 0); ctx.lineTo(storyX + storyW, storyH);
      ctx.stroke();
      ctx.restore();
    } else {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, W, H);
      ctx.clip();
      const dw = W * effScale;
      const dh = H * effScale;
      const dx = (W - dw) / 2 + slideX;
      const dy = (H - dh) / 2;
      ctx.drawImage(GL, dx, dy, dw, dh);
      ctx.restore();
    }
  };

  ctx.save();
  sh.draw(lt, d, t, blit, frameRect);
  ctx.restore();

  if (isWide && sh.chapter) {
    drawCompilationOverlay(sh.chapter.num, sh.chapter.title, Math.max(0, t - sh.chapter.startAt));
  }

  ctx.globalAlpha = 1;
  ctx.letterSpacing = '0px';
  ctx.filter = 'none';
  const fade = Math.min(clamp(t / 0.14), clamp((T.dur - t) / 0.35));
  if (fade < 1) {
    ctx.fillStyle = '#000';
    ctx.globalAlpha = 1 - fade;
    ctx.fillRect(0, 0, W, H);
    ctx.globalAlpha = 1;
  }
  drawCaption(t);
}

(async () => {
  try {
    await document.fonts.load('900 100px Inter');
    await document.fonts.load('800 100px Inter');
    const script = await (await fetch('script.json', { cache: 'no-store' })).json();
    const q = new URLSearchParams(location.search);
    const isWide =
      q.get('aspect') === '16:9' ||
      q.get('w') === '1920' ||
      script.aspect === '16:9' ||
      script.format === '16:9' ||
      script.format === 'widescreen' ||
      script.format === 'horizontal' ||
      script.format === 'long';
    if (isWide) {
      setResolution(1920, 1080);
    }
    cv.width = W;
    cv.height = H;
    await loadTiming();
    buildCaptions(script);

    // Render 3D WebGL strictly at crisp 9:16 (608x1080 in 16:9 compilation mode, 1080x1920 in Shorts)
    const glW = isWide ? 608 : W;
    const glH = H;
    GL.width = Math.round(glW * RES);
    GL.height = Math.round(glH * RES);
    const E = makeEngine3D(GL, { w: GL.width, h: GL.height });
    const { shots, cues } = buildShots(E, script);
    shots.sort((a, b) => a.at - b.at);

    OP._shots = shots;
    OP.script = script;
    OP.duration = () => T.dur;
    OP.draw = draw;
    OP.frame = (t, qRatio = 0.92) => {
      draw(t);
      return cv.toDataURL('image/jpeg', qRatio);
    };
    OP.shots = () =>
      shots.map((s, idx) => ({
        id: s.id,
        at: +s.at.toFixed(3),
        end: +(idx < shots.length - 1 ? shots[idx + 1].at : T.dur).toFixed(3),
        note: s.note || '',
      }));
    OP.captions = () =>
      captionList().map((c) => ({
        s: +c.s.toFixed(3),
        e: +c.e.toFixed(3),
        text: c.words.map((w) => (w.hi ? '*' : '') + w.txt).join(' '),
      }));
    OP.cues = () => cues.slice().sort((a, b) => a.t - b.t);
    OP.ready = true;

    if (!q.has('capture')) {
      if (q.has('t')) {
        draw(+q.get('t'));
      } else {
        const audio = new Audio('data/mix.wav');
        let t0 = null;
        const btn = document.getElementById('play');
        btn.hidden = false;
        btn.onclick = () => {
          btn.hidden = true;
          t0 = performance.now();
          audio.currentTime = 0;
          audio.play().catch(() => {});
        };
        const loop = (now) => {
          const t = t0 == null ? 0 : (now - t0) / 1000;
          draw(t);
          if (t0 != null && t > T.dur) {
            t0 = null;
            btn.hidden = false;
          }
          requestAnimationFrame(loop);
        };
        requestAnimationFrame(loop);
      }
    }
  } catch (e) {
    OP.bootError = String((e && e.stack) || e);
    console.error(e);
  }
})();
