// Auto-generated production animated movie visuals for Style: inside-out (Channel: backpage)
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

  const total = T.lines.length;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const lObj = T.lines[i];
    const rawTxt = lObj ? (typeof lObj === 'string' ? lObj : lObj.text || '') : '';
    const lineTxt = String(rawTxt).toLowerCase();
    const beat = detectNarrativeBeat(i, total, lineTxt);

    let cam = [W / 2, Math.round(H * 0.45)];
    let zoom = 0.06;
    if (beat === 1) { cam = [W / 2, Math.round(H * 0.46)]; zoom = 0.09; }
    else if (beat === 2) { cam = [W / 2, Math.round(H * 0.43)]; zoom = 0.12; }
    else if (beat === 3) { cam = [W / 2, Math.round(H * 0.40)]; zoom = 0.14; }
    else if (beat === 4) { cam = [W / 2, Math.round(H * 0.45)]; zoom = 0.08; }
    else if (beat === 5) { cam = [W / 2, Math.round(H * 0.44)]; zoom = 0.09; }

    add({
      id,
      at: st,
      cam,
      zoom,
      note: `Inside Out Movie Shot ${i + 1} - Beat ${beat}`,
      draw(lt, d, t) {
        const cx = W / 2, cy = Math.round(H * 0.45);
        const manS = isWide ? 0.66 : 0.98;
        const manY = isWide ? Math.round(H * 0.46) : Math.round(H * 0.45);
        const wantsBrain = /\b(brain|mind|psycholog|memory|dream|cognit|think|neuron|illusi)\b/.test(lineTxt);
        const wantsHeart = /\b(heart|fear|panic|blood|stress|adrenalin|pulse)\b/.test(lineTxt);
        const xrMode = wantsHeart ? 'heart' : 'stomach';

        if (beat === 0) {
          // ACT I: Bright flat vector room + hero walks smoothly in with living breathing
          K.room(t);
          const enterP = clamp(lt / (d * 0.55));
          const mx = lerp(cx - (isWide ? 360 : 280), cx, eo(enterP));
          const isMoving = enterP < 0.96;
          K.man({
            x: mx, y: manY, s: manS,
            dir: 1,
            walk: isMoving ? lt * 6.5 : null,
            breath: t * 3.0,
            look: Math.sin(t * 2.2) * 0.5,
            blink: blink(t),
            eyes: 'n',
            mouth: 'smile',
            arm: isMoving ? undefined : K.armPose(K.ARM.down, K.ARM.point, clamp((lt - d * 0.5) * 2)),
          });
          K.cinemaBars(eo(seg(lt, 0, 0.35)) * 0.85);
        } else if (beat === 1) {
          // ACT II: Signature X-Ray Anatomy Cutaway + Sweeping Cyan Scanline
          K.xray(t);
          const wx = lerp(cx - (isWide ? 240 : 180), cx + (isWide ? 40 : 20), eo(clamp(lt / (d * 0.75))));
          const pulse = Math.abs(Math.sin(t * 3.5));
          K.man({
            x: wx, y: manY, s: manS * 1.06,
            dir: 1,
            walk: lt * 5.2,
            xray: true,
            xrayHead: wantsBrain,
            xrayMode: xrMode,
            pulse,
            eyes: 'wide',
            mouth: 'o',
            brow: 0.7,
            blink: blink(t),
            look: 0.4,
            holding: (hx, hy) => K.magnifyingGlass(hx + 24, hy - 18, 0.85, -0.4 + Math.sin(t * 2.5) * 0.2),
          });
          // Pulsing diagnostic sonar ring over body/head
          const scanR = ((lt * 320) % 420);
          ctx.save();
          ctx.beginPath();
          ctx.arc(wx, wantsBrain ? (manY - 350 * manS) : manY, scanR, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(79, 209, 232, ${(1 - scanR / 420) * 0.55})`;
          ctx.lineWidth = 6;
          ctx.stroke();
          ctx.restore();
        } else if (beat === 2) {
          // ACT III: Sudden Danger Alert - Red Warning Triangles, ShockLines & Stumble
          K.xray(t);
          // Soft crimson alert vignette flash
          const flash = 0.14 + 0.10 * Math.abs(Math.sin(t * 7));
          ctx.fillStyle = `rgba(214, 40, 57, ${flash})`;
          ctx.fillRect(-300, -300, W + 600, H + 600);

          const stumble = Math.sin(t * 14) * 12;
          K.man({
            x: cx + stumble, y: manY, s: manS,
            dir: 1,
            lean: -12 + Math.sin(t * 8) * 3,
            eyes: 'wide',
            mouth: 'o',
            brow: 1,
            look: Math.sin(t * 8) * 0.6,
            arm: K.ARM.mouth,
            armL: K.ARM.wave,
          });
          K.shockLines(cx + stumble, manY - 350 * manS, 145 * manS, clamp(lt * 5));
          const wScale = eob(seg(lt, 0.1, 0.35)) * (isWide ? 0.85 : 1.0);
          K.warning(isWide ? cx + 440 : cx + 310, isWide ? 300 : 420, wScale);
          K.arrow(isWide ? cx - 420 : cx - 280, isWide ? 420 : 540, 220, 0.25 + Math.sin(t * 6) * 0.12, 0.9);
        } else if (beat === 3) {
          // ACT IV: Psychological Close-Up (Big Head + Stopwatch + Heartbeat + Sweat Drop)
          K.xray(t);
          const cuS = isWide ? 1.48 : 1.92;
          const cuY = isWide ? 940 : 1410;
          K.man({
            x: cx, y: cuY, s: cuS,
            dir: 1,
            breath: t * 4.5,
            xray: (i % 2 === 1),
            xrayHead: wantsBrain,
            xrayMode: xrMode,
            eyes: 'wide',
            mouth: 'flat',
            brow: 0.9,
            frown: true,
            look: Math.sin(t * 3.8) * 0.8,
            blink: blink(t),
          });
          // Rolling sweat bead on temple
          const headCenterY = cuY - 350 * cuS;
          const drip = (lt * 110) % 75;
          circle(cx + 68 * cuS, headCenterY - 40 + drip, 6, C.cyan);

          // Stopwatch ticking + beating heart flanking the hero
          const swX = isWide ? cx - 460 : 210, swY = isWide ? 440 : 460;
          K.stopwatch(swX, swY, isWide ? 0.45 : 0.42, t * 4.5);
          K.heart(isWide ? cx + 460 : W - 210, isWide ? 440 : 460, isWide ? 0.65 : 0.58, Math.abs(Math.sin(t * 6)));
          K.cinemaBars(1.0);
        } else if (beat === 4) {
          // ACT V: High-Speed Kinetic Sprint & RedX Obstacle Shatter
          K.room(t);
          const rx = lerp(W * 0.12, W * 0.88, clamp(lt / (d * 0.92)));
          K.man({
            x: rx, y: manY, s: manS,
            dir: 1,
            walk: lt * 14.5,
            lean: 16,
            eyes: 'n',
            mouth: 'flat',
            brow: 0.8,
            look: 0.8,
          });
          K.speedLines(rx - 90 * manS, manY - 120 * manS, 0.85);
          // Flashing red X obstacle left behind as hero sprints past
          const xAlpha = clamp(1.2 - lt / (d * 0.7));
          if (xAlpha > 0.05) {
            K.redX(cx + (isWide ? 360 : 240), cy, isWide ? 0.45 : 0.52, xAlpha * 0.85);
          }
        } else if (beat === 5) {
          // ACT VI: Monumental Breakthrough Climax (Organic Core Burst + Golden Rays)
          K.insideStomach(t, 0.85);
          // Expanding golden & cyan resonance waves
          for (let w = 0; w < 3; w++) {
            const rr0 = ((lt * 520 + w * 250) % 820);
            ctx.save();
            ctx.beginPath();
            ctx.arc(cx, cy, rr0, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(255, 212, 59, ${(1 - rr0 / 820) * 0.65})`;
            ctx.lineWidth = 10;
            ctx.stroke();
            ctx.restore();
          }
          K.burst(cx, cy - 60, 2.2 + Math.sin(t * 6) * 0.25, 0.95);
          K.man({
            x: cx, y: manY + 20, s: manS * 1.04,
            dir: 1,
            breath: t * 3.5,
            eyes: 'n',
            mouth: 'grin',
            look: 0,
            arm: K.armPose(K.ARM.down, K.ARM.wave, eo(clamp(lt / 0.5))),
            armL: K.armPose(K.ARM.down, K.ARM.wave, eo(clamp(lt / 0.5))),
          });
          K.cinemaBars(0.8);
        } else {
          // ACT VII: Cinematic Letterbox Finale & Direct-to-Camera Hook
          K.room(t);
          const turnP = eo(clamp(lt / 0.9));
          K.man({
            x: cx, y: manY, s: manS * 1.05,
            dir: 1,
            breath: t * 2.8,
            look: lerp(0.8, 0, turnP),
            blink: blink(t),
            eyes: 'n',
            mouth: 'smirk',
            smirk: true,
            arm: K.armPose(K.ARM.down, K.ARM.point, turnP),
            finger: Math.sin(t * 6) * 0.22,
          });
          K.cinemaBars(eo(seg(lt, 0, 0.4)));
        }
      }
    });

    if (beat === 2) {
      cue(st, 'alarm', { dur: 1.4, gain: 0.65 });
      cue(st, 'slam');
    } else if (beat === 3) {
      cue(st, 'tock');
      cue(st + 0.4, 'tock');
    } else if (beat === 4) {
      cue(st, 'zip', { gain: 0.7 });
      cue(st + 0.25, 'thud');
    } else if (beat === 5) {
      cue(st, 'sparkle', { dur: 1.2, gain: 0.7 });
      cue(st, 'boing', { gain: 0.55 });
    } else if (beat === 1) {
      cue(st, 'whoosh');
      cue(st + 0.25, 'pop');
    } else {
      cue(st, 'whoosh', { gain: 0.5 });
    }
  }

  return { shots: S, cues: CUES };
}
