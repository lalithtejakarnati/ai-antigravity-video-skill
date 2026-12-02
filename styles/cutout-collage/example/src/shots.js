// Auto-generated production animated movie visuals for Style: cutout-collage (Channel: backpage)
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
  const BG = '#1E2024';
  const SURFACE = '#2A2E35';
  const BORDER = '#3E4450';
  const ACCENT = '#E5A93C';
  const CREAM = '#F4EBD9';
  const SECONDARY = '#B83A4B';
  const HIGHLIGHT = '#4A90E2';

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

  const GROUND = isWide ? Math.round(H * 0.82) : Math.round(H * 0.84);
  const FLOOR = isWide ? Math.round(H * 0.72) : Math.round(H * 0.74);
  const charH = isWide ? 580 : 820;

  const drawCinemaLetterbox = (factor = 1.0) => {
    if (factor <= 0) return;
    const barH = Math.round((isWide ? 84 : 115) * factor);
    ctx.save();
    ctx.fillStyle = '#07090C';
    ctx.fillRect(0, 0, W, barH);
    ctx.fillRect(0, H - barH, W, barH);
    ctx.strokeStyle = '#E5A93C55';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, barH); ctx.lineTo(W, barH);
    ctx.moveTo(0, H - barH); ctx.lineTo(W, H - barH);
    ctx.stroke();
    ctx.restore();
  };

  const drawAtmosphereParticles = (t, count = 35, color = 'rgba(255, 230, 180, 0.28)') => {
    ctx.save();
    for (let p = 0; p < count; p++) {
      const px = ((p * 79.3 + t * 45) % (W + 200)) - 100;
      const py = ((p * 113.7 + Math.sin(t * 1.5 + p) * 40 + t * 20) % (H + 200)) - 100;
      const pr = 1.5 + ((p * 7) % 3.5);
      circle(px, py, pr, color);
    }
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

    let cam = [W / 2, Math.round(H * 0.46)], zoom = 0.05;
    if (beat === 1) { cam = [Math.round(W * 0.48), Math.round(H * 0.48)]; zoom = 0.08; }
    else if (beat === 2) { cam = [W / 2, Math.round(H * 0.44)]; zoom = 0.12; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.42)]; zoom = 0.15; }
    else if (beat === 4) { cam = [Math.round(W * 0.5), Math.round(H * 0.46)]; zoom = 0.08; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.45)]; zoom = 0.07; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Shot ${i + 1} - Beat ${beat} (cutout-collage)`,
      draw(lt, d, t) {
        ctx.fillStyle = BG;
        ctx.fillRect(0, 0, W, H);
        const cx = W / 2, cy = Math.round(H * 0.44);

        if (true) {
          let bgType = 'noir_city';
          if (/\b(ruin|ancient|rome|egypt|temple|pyramid)\b/.test(lineTxt)) bgType = 'ancient_ruins';
          else if (/\b(bunker|vault|tunnel|shaft|subterranean)\b/.test(lineTxt)) bgType = 'bunker';
          else if (/\b(office|desk|cabinet|dossier|record)\b/.test(lineTxt)) bgType = 'noir_office';
          else if (beat === 2 || beat === 4 || beat === 5) bgType = 'bunker';

          K.movieBackdrop(bgType, { night: true, t, alarm: (beat === 2 || beat === 4), wheelTurn: (beat === 5) });
          drawAtmosphereParticles(t, 40, 'rgba(180, 210, 240, 0.35)');

          if (beat === 0) {
            const enterP = clamp(lt / (d * 0.55));
            const charX = lerp(cx - 360, cx - 40, eo(enterP));
            const isMoving = enterP < 0.98;
            K.person({
              x: charX, y: GROUND + (isMoving ? Math.abs(Math.sin(lt * 6.5)) * 8 : Math.sin(t * 3.0) * 5),
              h: charH, cap: '#1C1C22', dir: 1, walk: isMoving ? lt * 6.5 : null,
              lean: isMoving ? 8 : Math.sin(t * 2) * 2, mood: 'calm', look: [isMoving ? 0.8 : 0.2, 0],
              blink: blink(t), glow: true
            });
          } else if (beat === 1) {
            const charX = lerp(cx - 300, cx + 50, eo(clamp(lt / (d * 0.85))));
            K.person({
              x: charX, y: GROUND - Math.abs(Math.sin(lt * 6.0)) * 10, h: charH, cap: '#1C1C22', dir: 1,
              walk: lt * 6.0, mood: 'curious', look: [1, 0],
              hold: (hx, hy) => K.flashlight(hx + 10, hy, 1.2, true, -0.06 + Math.sin(t * 2.5) * 0.12)
            });
          } else if (beat === 2) {
            K.sirenAlert(t, '#EF4444'); K.sparks(cx + 200, GROUND - 500, 28, t);
            const stumble = Math.sin(t * 12) * 10;
            K.person({
              x: cx - 40 + stumble, y: GROUND, h: charH, cap: '#1C1C22', dir: 1,
              lean: -16 + Math.sin(t * 6) * 4, mood: 'scared',
              arms: { L: [-50 + Math.sin(t * 10) * 18, 45], R: [-35 - Math.cos(t * 10) * 18, 50] },
              look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0
            });
          } else if (beat === 3) {
            const closeUpY = isWide ? 440 : 860;
            K.movieCloseUp(cx, closeUpY, isWide ? 170 : 250, { mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0] });
            circle(cx + (isWide ? 45 : 70), closeUpY - 45 + ((lt * 130) % 80), 3.5, 'rgba(255,255,255,0.75)');
          } else if (beat === 4) {
            K.speedLines(1, t);
            const sprintX = lerp(W * 0.08, W * 0.92, clamp(lt / (d * 0.92)));
            K.person({
              x: sprintX, y: GROUND - Math.abs(Math.sin(lt * 15)) * 22, h: charH, cap: '#1C1C22',
              dir: 1, walk: lt * 15, lean: 24, mood: 'determined', arms: { L: [45, 20], R: [-55, 65] }
            });
            K.sparks(sprintX - 40, GROUND - 120, 30, t);
          } else if (beat === 5) {
            for (let w = 0; w < 4; w++) {
              const r = ((lt * 580 + w * 240) % 880);
              circle(cx, FLOOR - 180, r, 'rgba(242, 178, 62, ' + (1 - r / 880) * 0.42 + ')');
            }
            const armRaise = lerp(-20, 65, eo(clamp(lt / 0.8)));
            K.person({ x: cx - 40, y: GROUND, h: charH, cap: '#1C1C22', dir: 1, mood: 'happy', arms: { L: [armRaise, -40], R: [-armRaise * 0.4, 25] }, glow: true });
          } else {
            K.person({ x: cx, y: GROUND + Math.sin(t * 2.8) * 4, h: charH, cap: '#1C1C22', dir: 1, mood: 'calm', look: [lerp(0.8, 0, eo(clamp(lt / 1.1))), 0], blink: blink(t), glow: true });
          }
        } else {
          let scifiBg = (beat === 1 || beat === 4) ? 'server_vault' : 'cyber_deck';
          K.movieBackdrop(scifiBg, { night: true, t, alarm: (beat === 2 || beat === 4) });
          drawAtmosphereParticles(t, 35, 'rgba(88, 166, 255, 0.35)');
          const robotY = GROUND - 420 + Math.sin(t * 5.0) * 22;

          if (beat === 0) {
            const enterP = clamp(lt / (d * 0.55));
            K.person({ x: lerp(cx - 360, cx - 40, eo(enterP)), y: GROUND, h: charH, dir: 1, walk: enterP < 0.98 ? lt * 6.5 : null, mood: 'calm', look: [0.4, -0.2], blink: blink(t), glow: true });
            K.robotCompanion(cx + 170, robotY, 1.15, 'happy', t);
          } else if (beat === 1) {
            K.person({ x: lerp(cx - 260, cx - 40, eo(clamp(lt / (d * 0.75)))), y: GROUND, h: charH, dir: 1, walk: lt * 5.5, mood: 'curious', look: [1, 0] });
            K.hologram(cx + 180, GROUND - 340, 1.1, null, t);
            K.robotCompanion(cx + 180, robotY - 70, 0.95, 'happy', t);
          } else if (beat === 2) {
            K.sirenAlert(t, '#EF4444'); K.sparks(cx + 260, GROUND - 400, 26, t);
            const stumble = Math.sin(t * 12) * 10;
            K.person({ x: cx - 40 + stumble, y: GROUND, h: charH, dir: 1, lean: -14, mood: 'scared', look: [Math.sin(t * 8) * 0.35, -0.4], blink: 0 });
            K.robotCompanion(cx + 160, robotY + stumble, 1.1, 'scared', t);
          } else if (beat === 3) {
            const closeUpY = isWide ? 440 : 860;
            K.movieCloseUp(cx, closeUpY, isWide ? 170 : 250, { mood: 'worried', spotlight: true, look: [Math.sin(t * 3.5) * 0.38, 0] });
          } else if (beat === 4) {
            K.speedLines(1, t);
            const sprintX = lerp(W * 0.08, W * 0.92, clamp(lt / (d * 0.92)));
            K.person({ x: sprintX, y: GROUND - Math.abs(Math.sin(lt * 15)) * 22, h: charH, dir: 1, walk: lt * 15, lean: 22, mood: 'determined' });
            K.robotCompanion(sprintX - 140, robotY, 0.95, 'happy', t);
          } else if (beat === 5) {
            for (let w = 0; w < 4; w++) {
              const r = ((lt * 580 + w * 240) % 880);
              circle(cx, FLOOR - 180, r, 'rgba(52, 211, 153, ' + (1 - r / 880) * 0.42 + ')');
            }
            K.person({ x: cx - 40, y: GROUND, h: charH, dir: 1, mood: 'happy', glow: true });
            K.robotCompanion(cx + 170, robotY - 50, 1.2, 'happy', t);
          } else {
            K.person({ x: cx - 40, y: GROUND + Math.sin(t * 2.8) * 4, h: charH, dir: 1, mood: 'calm', look: [lerp(0.8, 0, eo(clamp(lt / 1.1))), 0], blink: blink(t), glow: true });
            K.robotCompanion(cx + 160, robotY, 1.05, 'happy', t);
          }
        }

        if (beat === 0 || beat === 6) drawCinemaLetterbox(1.0);
        else if (beat === 3) drawCinemaLetterbox(1.25);
        else if (beat === 5) drawCinemaLetterbox(0.85);
        else if (false && (i % 3 === 0)) drawCinemaLetterbox(0.95);
      }
    });

    if (beat === 2) { cue(st, 'alarm', { dur: 1.5, gain: 0.7 }); cue(st, 'thud'); }
    else if (beat === 3) { cue(st, 'heartbeat'); cue(st + 0.35, 'thud', { gain: 0.6 }); }
    else if (beat === 4) { cue(st, 'whoosh', { gain: 0.75 }); cue(st + 0.25, 'tock'); }
    else if (beat === 5) { cue(st, 'sparkle', { dur: 1.2, gain: 0.7 }); cue(st, 'whoosh'); }
    else if (beat === 1) { cue(st, 'pop'); cue(st + 0.3, 'tock'); }
    else { cue(st, 'whoosh', { gain: 0.5 }); }
  }

  return { shots: S, cues: CUES };
}
