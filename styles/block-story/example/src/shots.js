// Auto-generated 3D Block-World Cinema visuals for Style: block-story (Channel: backpage)
// Articulated R6 blocky 3D avatars, facial expressions, chest counters, 6 cached 3D worlds, & dynamic SFX cues.
import * as THREE from 'three';
import { ctx, W, H, clamp, lerp, seg, eo, circle } from './core/lib.js';
import { L, T } from './core/timing.js';
import { camera3D } from './core/engine3d.js';
import { BlockAvatar, createCompanions, buildAllWorlds, makeSignTexture } from './core/blockworld.js';

export function buildShots(E) {
  const S = [];
  const CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +t.toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.06);
  const blink = (t) => ((t % 3.1) < 0.11 ? 1 : 0);

  const isWide = W > H;
  const isBP = true;
  const worlds = buildAllWorlds();
  const companions = createCompanions();

  const cast = {
    leo: new BlockAvatar('leo'),
    maya: new BlockAvatar('maya'),
    sam: new BlockAvatar('sam'),
    owen: new BlockAvatar('owen'),
    grandma: new BlockAvatar('grandma'),
    kai_sim: new BlockAvatar('kai_sim'),
    zoe: new BlockAvatar('zoe'),
    principal: new BlockAvatar('principal'),
    shadow: new BlockAvatar('shadow'),
  };

  const castGroup = new THREE.Group();
  const cam = camera3D(isWide ? 42 : 52);

  // Pre-cache clean diegetic world signs
  const signs = {
    no_run: makeSignTexture(['NO', 'RUNNING', '!EMERGENCIES', '!ONLY']),
    lies: makeSignTexture(['EVERY LIE', '!GLOWS BLUE'], { bg: '#0F172A', border: '#38BDF8', fg: '#FFFFFF', accent: '#38BDF8' }),
    sound: makeSignTexture(['40 dB MAX', '!SILENT TOWN'], { bg: '#FEF2F2', border: '#EF4444', fg: '#111827', accent: '#EF4444' }),
    room9: makeSignTexture(['ROOM 9', '!EMPTY BY 3:00'], { bg: '#14532D', border: '#854D0E', fg: '#F8FAFC', accent: '#FACC15' }),
    past_due: makeSignTexture(['PAST DUE', '!MIDNIGHT RULE'], { bg: '#450A0A', border: '#EF4444', fg: '#FFFFFF', accent: '#FACC15' }),
    blink_cash: makeSignTexture(['+$100 / BLINK', '!PRICES SCALE'], { bg: '#091124', border: '#38BDF8', fg: '#FFFFFF', accent: '#10B981' }),
    lie_cost: makeSignTexture(['1 LIE = -$1,000', '!SYSTEM ACTIVE'], { bg: '#111827', border: '#EF4444', fg: '#FFFFFF', accent: '#FF4D5A' }),
    iq_day: makeSignTexture(['24H TIMER', '!INFINITE IQ'], { bg: '#0B1120', border: '#FACC15', fg: '#FFFFFF', accent: '#FACC15' }),
    lab_alert: makeSignTexture(['SECURITY', '!ALERT LEVEL 5'], { bg: '#111827', border: '#EF4444', fg: '#38BDF8', accent: '#EF4444' }),
  };

  const drawOverlayParticles = (t, count = 24, col = 'rgba(255,255,255,0.28)') => {
    ctx.save();
    for (let p = 0; p < count; p++) {
      const px = ((p * 89.7 + t * 55) % (W + 160)) - 80;
      const py = ((p * 131.3 - t * 38 + Math.sin(t * 1.8 + p) * 28) % (H + 160) + (H + 160)) % (H + 160) - 80;
      circle(px, py, 2.0 + (p % 3) * 1.4, col);
    }
    ctx.restore();
  };

  function detectChapterTheme(textBlob) {
    const b = textBlob.toLowerCase();
    if (/\b(one million steps|million steps|steps left|step one)\b/.test(b)) return 'steps';
    if (/\b(hundred dollars|every blink|\+\$100|every single blink)\b/.test(b)) return 'blink';
    if (/\b(decibel|sound meter|silent town|40 db|forty decibels)\b/.test(b)) return 'sound';
    if (/\b(turns your skin.*blue|glowing blue|every single lie|bracelet.*lie|lie.*\$1,000)\b/.test(b)) return 'lies';
    if (/\b(classroom nine|room nine|empty by three)\b/.test(b)) return 'room9';
    if (/\b(past midnight|sleep.*illegal|clone neighborhood|three knocks)\b/.test(b)) return 'sleep';
    if (/\b(infinite iq|twenty-four hours)\b/.test(b)) return 'iq';
    if (/\b(secret value|floating hud|floating number|level)\b/.test(b)) return 'hud';
    return isBP ? 'town_rule' : 'cyber_rule';
  }

  function analyzeLine(lineTxt, i, total, theme, relIdx, relTotal) {
    const t = lineTxt.toLowerCase();
    // 1. Pick coherent world scene without false indoor triggers on "desk fan" or outdoor "school"
    let worldKey = isBP ? 'town' : 'cyber_city';
    const isOutdoorMotion = /\b(traffic|sidewalk|street|road|zipline|zip-lines|wagon|dogs|fan|blink|billboard|pizza)\b/.test(t);
    const isClassroom = /\b(classroom|chalkboard|homework|locker|algebra|blackboard|room nine|student desks|back row)\b/.test(t)
      || (/\b(school|teacher|exam|quiz)\b/.test(t) && !isOutdoorMotion && theme !== 'steps' && theme !== 'blink');
    if (/\b(grandma)\b/.test(t) && /\b(zip|wire|wires|pulley)\b/.test(t)) {
      worldKey = 'town';
    } else if (isClassroom) {
      worldKey = 'classroom';
    } else if (/\b(midnight|two am|three am|knock|moon|clone|porch|past due|bedroom|asleep)\b/.test(t) || theme === 'sleep') {
      worldKey = 'night_town';
    } else if (/\b(hospital|server|vault|security|backup|database|admin|blackout|wires|beacon)\b/.test(t) && isBP) {
      worldKey = 'facility';
    } else if (/\b(float|gravity|mirror|portal|clouds|hourglass|dream|void|unravel|string)\b/.test(t)) {
      worldKey = 'sky_void';
    } else if (!isBP || /\b(blink|dollar|price|hud|billionaire|code|ai|chip|script|laptop|delete|xp|kiosk)\b/.test(t)) {
      worldKey = 'cyber_city';
    }

    // 2. Pick main hero preset
    let heroKey = isBP ? 'leo' : 'kai_sim';
    if (/\b(grandma)\b/.test(t)) heroKey = 'grandma';
    else if (/\b(maya|elena|clara|zoe|kira)\b/.test(t)) heroKey = /\b(zoe|kira)\b/.test(t) ? 'zoe' : 'maya';
    else if (/\b(sam|liam|noa|evan)\b/.test(t)) heroKey = 'sam';
    else if (/\b(owen|todd|mailman|pogo)\b/.test(t)) heroKey = 'owen';

    // 3. Pick buddy / adversary / companion
    let buddyKey = '';
    if (/\b(shadow|clone|twin)\b/.test(t)) buddyKey = 'shadow';
    else if (/\b(principal|boss|manager|mayor|teacher|billionaire)\b/.test(t)) buddyKey = 'principal';
    else if (/\b(friend|classmate|kids|everybody|everyone|neighbor|sister)\b/.test(t)) {
      buddyKey = heroKey === 'maya' ? 'sam' : 'maya';
    }

    let companion = '';
    if (/\b(dog|puppy|retriever|shiba|dogs)\b/.test(t)) companion = 'dog';
    else if (/\b(bee|bees|swarm)\b/.test(t)) companion = 'bees';
    else if (/\b(drone|ai|chip|server|robot|firewall|scanner)\b/.test(t) || (worldKey === 'cyber_city' && i % 3 === 1 && theme !== 'blink')) companion = 'drone';

    // 4. Pick action & facial mood
    const isDanger = /\b(alarm|siren|red alarm|red light|flashes? red|flashing red|turns? red|crimson|danger|trapped|slams|shut|crash|blackout|panic|zap|clang|vanish|sweat|furious|fire|sparks|flames)\b/.test(t);
    const isChase = /\b(sprint|run\b|running|race|racing|chase|flee|escape|dives|leap|hurr|stampede)\b/.test(t);
    const isWin = /\b(hero|gold|emerald|win|won|jackpot|crown|celebrat|cheering|vip|saved|portal|restored|sparkles|free|buys|shop|income)\b/.test(t);
    const isStone = /\b(stone|freeze|frozen)\b/.test(t) && /\b(statue|legs|zero|turn)\b/.test(t);

    let anim = 'idle';
    let mood = 'curious';
    if (/\b(grandma)\b/.test(t) && /\b(zip|wire|pulley)\b/.test(t)) { anim = 'zipline'; mood = 'happy'; }
    else if (/\b(pogo)\b/.test(t)) { anim = 'pogo'; mood = 'happy'; }
    else if (isStone || /\b(zap|glitch|blackout|knocked out)\b/.test(t)) { anim = isStone ? 'stone' : 'panic'; mood = isStone ? 'crying' : 'dizzy'; }
    else if (isChase) { anim = 'run'; mood = isDanger ? 'scared' : 'determined'; }
    else if (isDanger) { anim = 'panic'; mood = /\b(furious|yell|angry|manager)\b/.test(t) ? 'angry' : 'shock'; }
    else if (/\b(float|gravity|clouds|unravel)\b/.test(t)) { anim = 'float'; mood = 'shock'; }
    else if (worldKey === 'classroom' && /\b(desk|sat|sit|algebra|quiz|class)\b/.test(t)) { anim = 'sit'; mood = 'curious'; }
    else if (isWin) { anim = 'celebrate'; mood = 'happy'; }
    else if (/\b(meanwhile|smartly|donates|kiosk|resets|nobody runs|billionaire|pretend)\b/.test(t)) {
      anim = i % 2 === 1 ? 'walk' : 'idle';
      mood = /\b(smartly|donates|resets|kiosk)\b/.test(t) ? 'smug' : 'deadpan';
    }
    else if (i % 3 === 1) { anim = 'walk'; mood = 'curious'; }

    if (/\b(cry|crying|tear|terrified)\b/.test(t)) mood = 'crying';
    else if (/\b(smugly|smirk|smirking)\b/.test(t)) mood = 'smug';
    else if (/\b(grin|laugh|smile|happy|celebrates)\b/.test(t) && !isDanger) mood = 'happy';
    else if (/\b(angry|yell|bark|furious)\b/.test(t)) mood = 'angry';
    else if (/\b(wait|how many|how fast|would you)\b/.test(t) && !isDanger && !isWin) mood = 'curious';

    // 5. Continuous Theme-Aware Chest Counter & Clean Overhead HUD
    let chestText = '';
    let chestDanger = false;
    if (theme === 'steps') {
      if (isStone || /\b(zero)\b/.test(t)) { chestText = '000,000'; chestDanger = true; }
      else if (/\b(nine|eight|three|two|step one)\b/.test(t)) { chestText = '000,002'; chestDanger = true; }
      else if (/\b(heroic|final.*step)\b/.test(t)) { chestText = '000,001'; chestDanger = true; }
      else if (relIdx <= 1) { chestText = '1,000,000'; }
      else if (isDanger || /\b(flashes red|running out)\b/.test(t)) { chestText = '000,009'; chestDanger = true; }
      else {
        const leftSteps = Math.max(420, 999850 - relIdx * 114200);
        chestText = leftSteps.toLocaleString('en-US');
      }
    } else if (theme === 'blink') {
      if (/\b(zero|donates|kiosk|resets)\b/.test(t)) { chestText = '$0'; }
      else if (/\b(one buck|plummet|buys|pizza shop)\b/.test(t)) { chestText = '$1 PRICE'; }
      else if (/\b(ten million|fifty thousand|furious)\b/.test(t)) { chestText = '$10M'; chestDanger = isDanger; }
      else { chestText = relIdx <= 1 ? '+$100' : '$' + String(100 * (relIdx + 1)); }
    } else if (theme === 'sound' && /\b(decibel|db|forty|fifty|clang|toast|loud|meter)\b/.test(t)) {
      chestText = isDanger ? '82 dB!' : '38 dB';
      chestDanger = isDanger;
    } else if (/\b(second|countdown|timer)\b/.test(t)) {
      chestText = '00:02';
      chestDanger = true;
    } else if (/\b(iq|five-hundred)\b/.test(t) || theme === 'iq') {
      chestText = 'IQ: 500';
    } else if (!isBP) {
      chestText = '$' + String(100 * (relIdx + 1));
    }

    let hudText = '';
    let hudColor = '#4FD1E8';
    if (/\b(error|unknown)\b/.test(t)) { hudText = 'ERROR: 0'; hudColor = '#FF4D5A'; }
    else if (/\b(infinite)\b/.test(t)) { hudText = 'VALUE: ∞'; hudColor = '#FACC15'; }
    else if (theme === 'lies' && /\b(lie|lies|bracelet|zap|cost|thousand|wrist)\b/.test(t)) {
      hudText = isDanger ? '-$1,000' : '+$100';
      hudColor = isDanger ? '#FF4D5A' : '#34D399';
    } else if (theme === 'hud' && /\b(level|hud|luck|crown|value|million)\b/.test(t)) {
      hudText = 'LVL ' + (90 + (i % 10));
      hudColor = '#FACC15';
    } else if (theme === 'blink' && /\b(ten million|fifty thousand)\b/.test(t)) {
      hudText = isDanger ? 'PIZZA: $50K' : '+$100/BLINK';
      hudColor = isDanger ? '#FF4D5A' : '#34D399';
    }

    const lieGlow = (theme === 'lies' || /\b(lie|lies)\b/.test(t)) && /\b(glow|skin|cheek|suit|sleeve|face|sprinkler|blue|cyan)\b/.test(t);

    // 6. Held Prop
    let prop = '';
    if (/\b(phone|screen|app|coach|run)\b/.test(t) && theme === 'iq') prop = 'phone';
    else if (/\b(dollar|cash|money|gold|coin|million|bank)\b/.test(t)) prop = 'money';
    else if (/\b(key)\b/.test(t)) prop = 'key';
    else if (/\b(screwdriver|wires|tool|backup)\b/.test(t)) prop = 'tool';
    else if (/\b(dark|flashlight|midnight|shadow)\b/.test(t)) prop = 'flashlight';

    // 7. World Signboard + Smart Visibility (only shown cleanly on rule/sign beats, hidden on chase/closeup)
    let signTex = signs.no_run;
    if (theme === 'room9' || worldKey === 'classroom') signTex = signs.room9;
    else if (worldKey === 'night_town') signTex = signs.past_due;
    else if (worldKey === 'facility') signTex = signs.lab_alert;
    else if (theme === 'lies') signTex = isBP ? signs.lies : signs.lie_cost;
    else if (theme === 'sound') signTex = signs.sound;
    else if (theme === 'iq') signTex = signs.iq_day;
    else if (theme === 'blink' || !isBP) signTex = signs.blink_cash;

    const closeup = /\b(face|eyes|stare|whisper|blink|tears|makeup|sweat|shock)\b/.test(t);
    const wantsSign = relIdx === 0 || /\b(sign|signs|warn|billboard|rule|past due|board|chalkboard)\b/.test(t);
    const showSign = (relIdx === 0 && theme !== 'hud') || (wantsSign && !closeup && !isChase && anim !== 'zipline');

    return {
      worldKey,
      heroKey,
      buddyKey,
      companion,
      anim,
      mood,
      chestText,
      chestDanger,
      hudText,
      hudColor,
      lieGlow,
      stone: isStone,
      prop,
      signTex,
      showSign,
      alarm: isDanger,
      isChase,
      isWin,
      creepy: /\b(dark|shadow|chair|turn|whisper|clone|knock)\b/.test(t),
      curtainOpen: /\b(curtain|drape|portal|mirror)\b/.test(t),
      confetti: isWin,
      closeup,
    };
  }

  const total = T.lines.length;
  const chapterStarts = [0];
  for (let i = 1; i < total; i++) {
    const lt = ((T.lines[i] && T.lines[i].text) || '').toLowerCase();
    if (/\b(story one|story two|story three|story four|story five|story six|story seven|bonus story|next story)\b/.test(lt)) {
      chapterStarts.push(i);
    }
  }

  let storyChapter = 0;
  for (let i = 0; i < total; i++) {
    const st = cut(i);
    const id = `S${String(i + 1).padStart(2, '0')}`;
    const rawTxt = (T.lines[i] && T.lines[i].text) ? String(T.lines[i].text) : '';
    const lineTxt = rawTxt.toLowerCase();
    const isChapterStart = chapterStarts.includes(i) && i > 0;
    if (isChapterStart) storyChapter++;

    const chStart = chapterStarts[storyChapter] || 0;
    const chEnd = chapterStarts[storyChapter + 1] || total;
    const chText = T.lines.slice(chStart, chEnd).map((x) => (x && x.text) || '').join(' ');
    const theme = detectChapterTheme(chText);
    const dir = analyzeLine(lineTxt, i, total, theme, i - chStart, Math.max(1, chEnd - chStart));

    const camMode = i === 0 ? 0 : (dir.closeup ? 3 : (dir.isChase ? 2 : (dir.anim === 'zipline' ? 4 : (i % 4))));

    add({
      id,
      at: st,
      cam: [W / 2, Math.round(H * 0.45)],
      zoom: 0.04,
      note: `Shot ${i + 1} [${dir.worldKey}/${dir.heroKey}/${dir.anim}]`,
      draw(lt, d, t, blit) {
        const wObj = worlds[dir.worldKey] || worlds.town;
        const shotP = clamp(lt / Math.max(d, 0.2));

        // Ensure world sign matches chapter narrative and is only shown cleanly without edge cropping
        if (wObj.signFaceMat && wObj.signFaceMat.map !== dir.signTex) {
          wObj.signFaceMat.map = dir.signTex;
          wObj.signFaceMat.needsUpdate = true;
        }
        if (wObj.signGroup) {
          wObj.signGroup.visible = !!dir.showSign;
          if (dir.worldKey === 'town') {
            wObj.signGroup.position.set(isWide ? 2.15 : 1.12, 0, isWide ? -3.8 : -4.6);
          } else if (dir.worldKey === 'night_town') {
            wObj.signGroup.position.set(isWide ? 1.95 : 1.05, 0, isWide ? -4.2 : -4.8);
          }
        }

        // Attach shared active cast cleanly into current scene
        castGroup.clear();
        const hero = cast[dir.heroKey] || cast.leo;
        castGroup.add(hero.group);

        let heroX = 0, heroY = 0, heroZ = 0.6;
        if (dir.anim === 'zipline') {
          // Grandma riding overhead across black utility wire (Gneef homage!)
          heroX = lerp(-2.6, 2.6, shotP);
          heroY = 4.35;
          heroZ = -2.0;
          hero.group.rotation.y = heroX > 0 ? -0.3 : 0.3;
        } else if (dir.isChase) {
          heroX = Math.sin(t * 3.0) * 0.35;
          heroZ = lerp(2.0, -3.2, shotP);
          hero.group.rotation.y = Math.PI * (dir.worldKey === 'night_town' ? 0.85 : 0.15);
        } else if (dir.worldKey === 'classroom' && dir.anim === 'sit') {
          heroX = 0.0;
          heroY = 0.35;
          heroZ = -1.6;
          hero.group.rotation.y = 0.25;
        } else {
          heroX = dir.buddyKey ? (isWide ? -0.72 : -0.52) : (Math.sin(i * 1.3) * 0.25);
          heroZ = 0.5;
          hero.group.rotation.y = (dir.buddyKey ? 0.32 : Math.sin(t * 0.8) * 0.22);
        }
        hero.group.position.set(heroX, heroY, heroZ);
        hero.setPose({
          anim: dir.anim,
          t,
          lt,
          mood: dir.mood,
          blink: blink(t),
          talk: Math.max(0, Math.sin(t * 15)),
          chestText: dir.chestText,
          chestDanger: dir.chestDanger,
          hudText: dir.hudText,
          hudColor: dir.hudColor,
          lieGlow: dir.lieGlow,
          stone: dir.stone,
          prop: dir.prop,
        });

        // Secondary Buddy / Principal / Shadow Twin (inside portrait margin!)
        if (dir.buddyKey && cast[dir.buddyKey]) {
          const b = cast[dir.buddyKey];
          castGroup.add(b.group);
          const bx = dir.buddyKey === 'shadow' ? heroX + 0.95 : (heroX + (isWide ? 1.35 : 1.05));
          const bz = dir.buddyKey === 'shadow' ? heroZ - 1.35 + shotP * 0.5 : heroZ - 0.3;
          b.group.position.set(bx, 0, bz);
          b.group.rotation.y = dir.buddyKey === 'shadow' ? 0 : -0.38;
          b.setPose({
            anim: dir.buddyKey === 'shadow' ? (dir.isChase ? 'run' : 'walk') : (dir.alarm ? 'panic' : 'idle'),
            t: t + 0.4,
            lt,
            mood: dir.buddyKey === 'shadow' ? 'angry' : (dir.alarm ? 'shock' : (dir.isWin ? 'happy' : 'deadpan')),
            blink: blink(t + 1.3),
            talk: dir.buddyKey === 'principal' ? 0.8 : 0,
            lieGlow: dir.buddyKey === 'principal' && /\b(suit|sleeve|glow)\b/.test(lineTxt),
          });
        }

        // Companions (Dog / Bees / Drone placed cleanly away from boards)
        if (dir.companion === 'dog') {
          castGroup.add(companions.dog);
          companions.dog.position.set(heroX + (isWide ? 1.15 : 0.82), 0, heroZ + 0.3);
          companions.dog.rotation.y = -0.25;
          companions.dog.update(t);
        } else if (dir.companion === 'bees') {
          castGroup.add(companions.bees);
          companions.bees.position.set(heroX, 0.3, heroZ - 0.4);
          companions.bees.update(t);
        } else if (dir.companion === 'drone') {
          castGroup.add(companions.drone);
          companions.drone.scale.setScalar(0.68);
          companions.drone.position.set(heroX - (isWide ? 1.75 : 1.05), -0.35, heroZ - 1.1);
          companions.drone.update(t, dir.alarm);
        }

        wObj.scene.add(castGroup);
        wObj.anim(t, { alarm: dir.alarm, creepy: dir.creepy, curtainOpen: dir.curtainOpen });

        // Dynamic 3D Cinematography (portrait-safe distance so chest badge + buddies never overlap)
        const baseZ = isWide ? 5.6 : 6.4;
        let cx = heroX, cy = heroY + 1.55, cz = heroZ + baseZ;
        let lookX = heroX, lookY = heroY + 1.15, lookZ = heroZ;
        let tiltZ = 0;

        if (camMode === 0) {
          cx = lerp(isWide ? -1.1 : -0.65, isWide ? 0.55 : 0.35, eo(shotP));
          cy = heroY + lerp(2.1, 1.55, eo(shotP));
          cz = heroZ + lerp(baseZ + 1.2, baseZ - 0.1, eo(shotP));
        } else if (camMode === 2) {
          cx = heroX + (isWide ? 1.45 : 0.95);
          cy = heroY + 1.82;
          cz = heroZ + (isWide ? 4.5 : 5.6);
          lookY = heroY + 1.05;
        } else if (camMode === 3) {
          cx = heroX + (dir.alarm ? Math.sin(t * 28) * 0.05 : 0.18);
          cy = heroY + 1.62 + (dir.alarm ? Math.cos(t * 24) * 0.04 : 0);
          cz = heroZ + (isWide ? 3.1 : 4.1);
          lookY = heroY + 1.42;
          if (dir.alarm) tiltZ = Math.sin(t * 3 + i) * 0.045;
        } else if (camMode === 4) {
          cx = 0.0;
          cy = 2.0;
          cz = heroZ + (isWide ? 5.8 : 7.0);
          lookX = heroX * 0.65;
          lookY = heroY + 0.6;
        } else {
          const ang = lerp(-0.24, 0.24, shotP) * (i % 2 ? 1 : -1);
          const dist = baseZ - shotP * 0.35;
          cx = heroX + Math.sin(ang) * dist;
          cz = heroZ + Math.cos(ang) * dist;
          cy = heroY + 1.6 + Math.sin(t * 1.4) * 0.08;
        }

        // Expressive viral punch-in camera micro-snap on dramatic cuts
        const snapZ = lt < 0.16 && (dir.alarm || dir.mood === 'shock' || dir.mood === 'smug' || dir.stone) ? -0.35 * (1 - lt / 0.16) : 0;
        cam.position.set(cx, cy, cz + snapZ);
        cam.lookAt(lookX, lookY, lookZ);
        if (tiltZ) cam.rotateZ(tiltZ);

        // Render WebGL 3D world cleanly onto 2D canvas
        E.render(wObj.scene, cam, { exposure: dir.worldKey === 'night_town' ? 1.15 : 1.08 });
        blit();

        // Crisp 2D atmospheric finish (Zero raw text on artwork!)
        if (dir.worldKey === 'night_town' || dir.worldKey === 'cyber_city') {
          drawOverlayParticles(t, 26, dir.worldKey === 'cyber_city' ? 'rgba(56, 189, 248, 0.42)' : 'rgba(165, 180, 252, 0.35)');
        } else if (dir.confetti) {
          const cols = ['#FACC15', '#38BDF8', '#10B981', '#F472B6', '#EF4444'];
          for (let k = 0; k < 16; k++) {
            const px = ((k * 107 + t * 140) % (W + 40)) - 20;
            const py = ((k * 83 + t * 230) % (H + 40)) - 20;
            circle(px, py, 7 + (k % 3) * 2, cols[k % cols.length]);
          }
        }

        if (dir.alarm) {
          const pulse = (Math.sin(t * 11) * 0.5 + 0.5) * 0.16;
          const gr = ctx.createRadialGradient(W / 2, H / 2, W * 0.25, W / 2, H / 2, H * 0.72);
          gr.addColorStop(0, 'rgba(239, 68, 68, 0)');
          gr.addColorStop(1, `rgba(239, 68, 68, ${pulse.toFixed(3)})`);
          ctx.fillStyle = gr;
          ctx.fillRect(0, 0, W, H);
        }
      },
    });

    // Viral @therealkai37 / @Gneef Audio SFX Choreography
    if (i === 0 || isChapterStart) {
      cue(st, 'boom', { gain: 0.92 });
      cue(st + 0.05, 'whoosh', { gain: 0.78 });
    } else if (dir.stone || /\b(wait|suddenly|exploded|explodes|slams|clang|zap)\b/.test(lineTxt)) {
      cue(st, 'vineboom', { gain: 0.95 });
      if (/\b(zap|glitch|sprinkler|blackout|cyan)\b/.test(lineTxt)) cue(st + 0.12, 'glitch', { gain: 0.85 });
    } else if (dir.alarm) {
      cue(st, 'subdrop', { gain: 0.85 });
      cue(st + 0.18, 'alarm', { dur: 1.0, gain: 0.52 });
    } else if (dir.isWin) {
      cue(st, 'chime', { gain: 0.85 });
      cue(st + 0.14, 'sparkle', { dur: 0.9, gain: 0.70 });
    } else if (dir.chestText || dir.hudText) {
      cue(st, 'pop', { gain: 0.82 });
      cue(st + 0.24, 'chime', { gain: 0.58 });
    } else if (dir.isChase) {
      cue(st, 'whoosh', { gain: 0.85 });
      cue(st + 0.22, 'riser', { dur: 0.8, gain: 0.65 });
    } else {
      cue(st, 'whoosh', { gain: 0.62 });
    }
  }

  return { shots: S, cues: CUES };
}
