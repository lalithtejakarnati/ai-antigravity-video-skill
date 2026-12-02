// Auto-generated production animated movie visuals for Style: primate-econ (Channel: promptlogic)
// Continuous Living Character Motion & Style-Signature Animation synchronized line-by-line
import { ctx, C, W, H, clamp, lerp, seg, eo, eio, eob, rnd, circle, ell, line, rr } from './core/lib.js';
import { L, Le, T } from './core/timing.js';
import * as K from './core/kit.js';

export function buildShots(E) {
  const S = [], CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const blink = (t) => ((t % 3.2) < 0.12 ? 1 : 0);

  const isWide = W > H;
  const BG = '#0D1117';
  const SURFACE = '#161B22';
  const BORDER = '#30363D';
  const ACCENT = '#58A6FF';
  const CREAM = '#E6EDF3';
  const SECONDARY = '#3FB950';
  const HIGHLIGHT = '#BC8CFF';

  function detectNarrativeBeat(i, total, lineTxt) {
    if (i === total - 1 && total > 2) return 6; // Cinematic Letterbox Finale
    if (i === 0) return 0; // Establishing Scene

    // Order prioritizes exact crisis, sprint, tension, and breakthrough triggers without inflection gaps
    if (/\b(alarm|siren|klaxon|shriek|danger|catastroph|warning|meltdown|overload|explod|panic|slam|crash|collapse|mathematical trap|financial trap|fee)/.test(lineTxt)) {
      return 2; // Crisis / Danger Alert
    }
    if (/\b(sprint|run\b|running|race|racing|rush|leap|flee|escape|chase|hurr|dash|dive|diving|override|deploy)/.test(lineTxt)) {
      return 4; // High-Speed Action Sprint
    }
    if (/\b(trapped|strobe|sweat|realiz|dilemma|heart|ponder|stare|breath|dread|fear|shock|too slow|refus|human hands|ignore)/.test(lineTxt)) {
      return 3; // Psychological Close-Up
    }
    if (/\b(unlock|unseal|climax|revelation|golden light|emerald|triumph|breakthrough|seize|solv|stabiliz|surge|compound|autopilot|cyan light|won\b)/.test(lineTxt)) {
      return 5; // Breakthrough Climax
    }
    if (/\b(flashlight|torch|scan|search|investigat|corridor|step|walk|discover|prying|unroll|probe|wireframe|hologram|look|examin|ledger|dossier|pinpoint|xray|brain|body|stomach|chart|data)/.test(lineTxt)) {
      return 1; // Investigation / X-Ray / Data Scan
    }

    const cycle = [0, 1, 2, 3, 4, 5, 6];
    return cycle[i % cycle.length];
  }

  const GROUND = isWide ? Math.round(H * 0.83) : Math.round(H * 0.84);
  const FLOOR = isWide ? Math.round(H * 0.73) : Math.round(H * 0.74);
  const charH = isWide ? 540 : 780;

  // Primate Econ Visual Helpers (Zero-Text Procedural Financial & Compounding Mechanics)
  const drawCinemaLetterbox = (factor = 1.0) => {
    if (factor <= 0) return;
    const barH = Math.round((isWide ? 76 : 108) * factor);
    ctx.save();
    ctx.fillStyle = '#07090C';
    ctx.fillRect(0, 0, W, barH);
    ctx.fillRect(0, H - barH, W, barH);
    ctx.strokeStyle = '#06D6A055';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, barH); ctx.lineTo(W, barH);
    ctx.moveTo(0, H - barH); ctx.lineTo(W, H - barH);
    ctx.stroke();
    ctx.restore();
  };

  const drawEconGrid = (t, isCrash = false) => {
    const grad = ctx.createRadialGradient(W / 2, H * 0.4, 80, W / 2, H * 0.4, Math.max(W, H) * 0.75);
    grad.addColorStop(0, isCrash ? '#2B1018' : '#132043');
    grad.addColorStop(1, '#070B18');
    ctx.fillStyle = grad;
    ctx.fillRect(-300, -300, W + 600, H + 600);

    ctx.strokeStyle = isCrash ? 'rgba(239, 68, 68, 0.10)' : 'rgba(72, 202, 228, 0.09)';
    ctx.lineWidth = 1.5;
    const step = isWide ? 90 : 80;
    for (let x = 0; x <= W; x += step) {
      ctx.beginPath(); ctx.moveTo(x, -200); ctx.lineTo(x, H + 200); ctx.stroke();
    }
    for (let y = 0; y <= H; y += step) {
      ctx.beginPath(); ctx.moveTo(-200, y); ctx.lineTo(W + 200, y); ctx.stroke();
    }
    // Floating wealth/data bokeh motes
    for (let p = 0; p < 30; p++) {
      const px = ((p * 89.1 + t * 38) % (W + 120)) - 60;
      const py = ((p * 127.3 - t * 28 + Math.sin(t + p) * 25) % (H + 120) + H) % H;
      circle(px, py, 2 + (p % 3), isCrash ? 'rgba(239, 68, 68, 0.35)' : 'rgba(6, 214, 160, 0.32)');
    }
  };

  const drawEconChartBoard = (bx, by, bw, bh, lt, d, t, mode = 'growth') => {
    ctx.save();
    ctx.translate(bx, by);
    // Frosted dark card backing
    rr(-bw / 2, -bh / 2, bw, bh, 22);
    ctx.fillStyle = 'rgba(13, 21, 43, 0.86)';
    ctx.fill();
    ctx.strokeStyle = mode === 'crash' ? 'rgba(239, 68, 68, 0.65)' : 'rgba(72, 202, 228, 0.55)';
    ctx.lineWidth = 3;
    ctx.stroke();

    // Inner grid lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
    ctx.lineWidth = 1.5;
    for (let g = -2; g <= 2; g++) {
      const gy = (bh * 0.32) * (g / 2);
      ctx.beginPath(); ctx.moveTo(-bw * 0.44, gy); ctx.lineTo(bw * 0.44, gy); ctx.stroke();
    }

    // Animated Candlestick Bars
    const count = 8;
    const spanX = bw * 0.78;
    const p = clamp(lt / Math.max(d * 0.75, 0.4));
    for (let k = 0; k < count; k++) {
      const kx = -spanX / 2 + (k / (count - 1)) * spanX;
      const appear = clamp((p * count) - k + 0.4);
      if (appear <= 0) continue;

      const wobble = Math.sin(t * 4.5 + k * 0.9) * 8;
      let val0, val1, col;
      if (mode === 'crash') {
        const drop = (k / (count - 1)) * (bh * 0.46);
        val0 = -bh * 0.25 + drop * 0.8 + wobble;
        val1 = val0 + 48 * appear;
        col = k % 3 === 1 ? '#FFD166' : '#EF4444';
      } else {
        const rise = Math.pow((k + 0.5) / count, 1.65) * (bh * 0.56);
        val0 = bh * 0.30 - rise * 0.78 + wobble;
        val1 = val0 - (38 + k * 6) * appear;
        col = (k % 4 === 2 && mode !== 'breakthrough') ? '#EF4444' : '#06D6A0';
      }
      const wickHi = Math.min(val0, val1) - 18;
      const wickLo = Math.max(val0, val1) + 18;
      ctx.strokeStyle = col; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(kx, wickHi); ctx.lineTo(kx, wickLo); ctx.stroke();
      ctx.fillStyle = col;
      const topY = Math.min(val0, val1), hBar = Math.max(Math.abs(val1 - val0), 10);
      rr(kx - 14, topY, 28, hBar, 5);
      ctx.fill();
    }

    // Exponential Compounding Curve & Tracer Orb
    ctx.strokeStyle = mode === 'crash' ? '#EF4444' : '#FFD166';
    ctx.lineWidth = 5;
    ctx.beginPath();
    const steps = 28;
    for (let s = 0; s <= steps; s++) {
      const u = s / steps;
      if (u > p) break;
      const x = -spanX / 2 + u * spanX;
      const y = mode === 'crash'
        ? (-bh * 0.24 + Math.pow(u, 1.8) * (bh * 0.56))
        : (bh * 0.32 - Math.pow(u, 2.3) * (bh * 0.66));
      if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Glowing comet orb leading the compounding curve
    const uOrb = p;
    const orbX = -spanX / 2 + uOrb * spanX;
    const orbY = mode === 'crash'
      ? (-bh * 0.24 + Math.pow(uOrb, 1.8) * (bh * 0.56))
      : (bh * 0.32 - Math.pow(uOrb, 2.3) * (bh * 0.66));
    circle(orbX, orbY, 13 + Math.sin(t * 8) * 3, mode === 'crash' ? '#EF4444' : '#FFD166');
    circle(orbX, orbY, 24, mode === 'crash' ? 'rgba(239,68,68,0.28)' : 'rgba(255,209,102,0.28)');
    ctx.restore();
  };

  const drawFlywheel = (fx, fy, rad, t, speedMult = 1.0, activeColor = '#48CAE4') => {
    ctx.save();
    ctx.translate(fx, fy);
    ctx.save();
    ctx.rotate(t * 1.4 * speedMult);
    ctx.strokeStyle = activeColor;
    ctx.lineWidth = 7;
    for (let arc = 0; arc < 3; arc++) {
      const a0 = arc * ((Math.PI * 2) / 3) + 0.15;
      ctx.beginPath(); ctx.arc(0, 0, rad, a0, a0 + 1.55); ctx.stroke();
    }
    for (let sp = 0; sp < 6; sp++) {
      const sa = sp * (Math.PI / 3);
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(sa) * rad * 0.85, Math.sin(sa) * rad * 0.85); ctx.stroke();
    }
    ctx.restore();
    circle(0, 0, rad * 0.28, '#06D6A0');
    circle(0, 0, rad * 0.14, '#FFFFFF');
    ctx.restore();
  };

  const total = T.lines.length;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const lObj = T.lines[i];
    const rawTxt = lObj ? (typeof lObj === 'string' ? lObj : lObj.text || '') : '';
    const lineTxt = String(rawTxt).toLowerCase();
    const beat = detectNarrativeBeat(i, total, lineTxt);

    let cam = [W / 2, Math.round(H * 0.46)];
    let zoom = 0.05;
    if (beat === 1) { cam = [Math.round(W * 0.48), Math.round(H * 0.47)]; zoom = 0.08; }
    else if (beat === 2) { cam = [W / 2, Math.round(H * 0.44)]; zoom = 0.11; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.41)]; zoom = 0.14; }
    else if (beat === 4) { cam = [W / 2, Math.round(H * 0.46)]; zoom = 0.08; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.45)]; zoom = 0.09; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Primate Econ Movie Shot ${i + 1} - Beat ${beat}`,
      draw(lt, d, t) {
        const cx = W / 2, cy = Math.round(H * 0.42);
        const isCrash = (beat === 2);
        drawEconGrid(t, isCrash);

        const robotY = GROUND - (isWide ? 360 : 500) + Math.sin(t * 5.0) * 18;
        const boardX = isWide ? cx + 380 : cx;
        const boardY = isWide ? cy - 20 : cy - 220;
        const boardW = isWide ? 680 : 820;
        const boardH = isWide ? 420 : 460;

        if (beat === 0) {
          // ACT I: Architect & Drone beside live compounding chart stage
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'growth');
          drawFlywheel(isWide ? cx - 560 : W - 180, isWide ? 240 : 280, isWide ? 82 : 76, t, 1.0, '#48CAE4');
          const enterP = clamp(lt / (d * 0.55));
          const charX = lerp(cx - (isWide ? 440 : 320), isWide ? cx - 260 : cx - 140, eo(enterP));
          K.person({
            x: charX,
            y: GROUND + (enterP < 0.96 ? Math.abs(Math.sin(lt * 6.5)) * 8 : Math.sin(t * 3.0) * 5),
            h: charH, dir: 1,
            walk: enterP < 0.96 ? lt * 6.5 : null,
            lean: enterP < 0.96 ? 8 : Math.sin(t * 2) * 2,
            mood: 'calm', look: [0.6, -0.3], blink: blink(t), glow: true
          });
          K.robotCompanion(charX + (isWide ? 180 : 280), robotY, 1.05, 'happy', t);
          drawCinemaLetterbox(0.95);
        } else if (beat === 1) {
          // ACT II: Telemetry Inspection & Rotating Holographic Flywheel + 3-Bucket Growth Stacks
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'growth');
          const fwX = isWide ? boardX - 240 : cx + 220;
          const fwY = isWide ? cy + 160 : FLOOR - 180;
          drawFlywheel(fwX, fwY, 72, t, 1.8, '#06D6A0');

          const wx = lerp(cx - 280, isWide ? cx - 220 : cx - 110, eo(clamp(lt / (d * 0.7))));
          K.person({
            x: wx, y: GROUND, h: charH, dir: 1,
            walk: lt * 5.2, mood: 'curious', look: [1, -0.2]
          });
          K.hologram(wx + 210, GROUND - 340, 1.0, null, t);
          K.robotCompanion(wx + 220, robotY - 50, 0.95, 'happy', t);
        } else if (beat === 2) {
          // ACT III: Financial Drain / Manual Trap / Market Crash Red Alert
          K.sirenAlert(t, '#EF4444');
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'crash');
          K.sparks(isWide ? cx + 260 : cx + 200, GROUND - 420, 22, t);

          const stumble = Math.sin(t * 12) * 10;
          K.person({
            x: (isWide ? cx - 240 : cx - 40) + stumble,
            y: GROUND, h: charH, dir: 1,
            lean: -14 + Math.sin(t * 6) * 4,
            mood: 'scared',
            arms: { L: [-45 + Math.sin(t * 10) * 16, 45], R: [-35 - Math.cos(t * 10) * 16, 45] },
            look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0
          });
          K.robotCompanion(cx + (isWide ? 40 : 180), robotY + stumble, 1.05, 'scared', t);
        } else if (beat === 3) {
          // ACT IV: Psychological Close-Up (AR Cyber Visor + Rolling Sweat Drop + Dual Flanking Flywheels)
          const closeUpY = isWide ? 450 : 860;
          K.movieCloseUp(cx, closeUpY, isWide ? 165 : 240, {
            mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0]
          });
          // Clean translucent AR telemetry visor stripe over eyes
          const vw = isWide ? 156 : 228, vh = isWide ? 24 : 34;
          rr(cx - vw / 2, closeUpY - (isWide ? 32 : 46), vw, vh, 10);
          ctx.fillStyle = 'rgba(72, 202, 228, 0.25)'; ctx.fill();
          ctx.strokeStyle = 'rgba(72, 202, 228, 0.85)'; ctx.lineWidth = 2.5; ctx.stroke();
          // Glowing rolling sweat drop
          const drip = (lt * 125) % 80;
          circle(cx + (isWide ? 55 : 85), closeUpY - 45 + drip, 4.5, '#FFFFFF');
          // Flanking warning & gold flywheels drawn visible over spotlight
          drawFlywheel(isWide ? 260 : 190, isWide ? 440 : 520, isWide ? 82 : 76, t, 0.9, '#EF4444');
          drawFlywheel(isWide ? W - 260 : W - 190, isWide ? 440 : 520, isWide ? 82 : 76, -t, 0.9, '#FFD166');
          drawCinemaLetterbox(1.1);
        } else if (beat === 4) {
          // ACT V: High-Speed Sprint to Deploy Automated System
          K.speedLines(1, t);
          drawEconChartBoard(cx, isWide ? cy - 80 : cy - 260, boardW * 0.9, boardH * 0.85, lt, d, t, 'growth');
          const sprintX = lerp(W * 0.08, W * 0.90, clamp(lt / (d * 0.92)));
          const sprintCycle = lt * 14.5;
          K.person({
            x: sprintX, y: GROUND - Math.abs(Math.sin(sprintCycle)) * 20,
            h: charH, dir: 1, walk: sprintCycle, lean: 22, mood: 'determined',
            arms: { L: [45, 20], R: [-55, 65] }
          });
          K.sparks(sprintX - 40, GROUND - 130, 24, t);
          K.robotCompanion(sprintX - 150, robotY, 0.95, 'happy', t);
        } else if (beat === 5) {
          // ACT VI: Emerald Breakthrough & Compounding Flywheel Surge!
          drawEconChartBoard(boardX, boardY, boardW, boardH, lt, d, t, 'breakthrough');
          drawFlywheel(isWide ? cx - 480 : cx - 220, isWide ? cy - 20 : cy - 420, 95, t, 3.2, '#06D6A0');
          for (let w = 0; w < 4; w++) {
            const rr0 = ((lt * 560 + w * 240) % 860);
            circle(cx, FLOOR - 180, rr0, `rgba(6, 214, 160, ${(1 - rr0 / 860) * 0.32})`);
          }
          const armRaise = lerp(-20, 65, eo(clamp(lt / 0.7)));
          K.person({
            x: isWide ? cx - 240 : cx - 80, y: GROUND, h: charH, dir: 1,
            mood: 'happy', arms: { L: [armRaise, -40], R: [-armRaise * 0.4, 25] }, glow: true
          });
          K.robotCompanion(cx + (isWide ? -20 : 180), robotY - 40, 1.15, 'happy', t);
          drawCinemaLetterbox(0.85);
        } else {
          // ACT VII: Letterbox Resolution & Final Hook
          drawEconChartBoard(boardX, boardY, boardW * 0.92, boardH * 0.88, d, d, t, 'growth');
          const turnP = eo(clamp(lt / 1.0));
          K.person({
            x: isWide ? cx - 240 : cx - 60, y: GROUND + Math.sin(t * 2.8) * 4,
            h: charH, dir: 1, mood: 'calm', look: [lerp(0.8, 0, turnP), 0],
            blink: blink(t), glow: true
          });
          K.robotCompanion(cx + (isWide ? -10 : 170), robotY, 1.05, 'happy', t);
          drawCinemaLetterbox(eo(seg(lt, 0, 0.4)));
        }
      }
    });

    if (beat === 2) {
      cue(st, 'alarm', { dur: 1.4, gain: 0.65 });
      cue(st, 'thud');
    } else if (beat === 3) {
      cue(st, 'heartbeat');
      cue(st + 0.35, 'thud', { gain: 0.6 });
    } else if (beat === 4) {
      cue(st, 'whoosh', { gain: 0.75 });
      cue(st + 0.25, 'tock');
    } else if (beat === 5) {
      cue(st, 'sparkle', { dur: 1.2, gain: 0.7 });
      cue(st, 'whoosh');
    } else if (beat === 1) {
      cue(st, 'pop');
      cue(st + 0.3, 'tock');
    } else {
      cue(st, 'whoosh', { gain: 0.5 });
    }
  }

  return { shots: S, cues: CUES };
}
