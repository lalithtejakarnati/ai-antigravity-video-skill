// Viral @therealkai37 / @Gneef Pop Captions & Compilation Left-Column HUD:
// Crisp 1-2 word pops at ~70% height in heavy Inter-Black, thick #07090F outline + drop shadow,
// ultra-clean pure white #FFFFFF with subtle crimson/amber punch only on climax countdown numbers.
import { ctx, clamp, lerp, seg, eob, W, H } from './lib.js';
import { T, lineWords } from './timing.js';

export const CAP = { size9x16: 98, size16x9: 84 };
let caps = [];
let hiAccentColor = '#FFFFFF';

export function setCaptionAccent(hex) {
  if (hex) hiAccentColor = hex;
}

const SHORT = /^(a|an|the|to|of|in|on|at|by|and|but|or|so|is|it|he|she|we|i|my|no|up|for|was)$/i;

function autoWordChunks(text) {
  const raw = text.split(/\s+/).filter(Boolean);
  const out = [];
  for (let i = 0; i < raw.length; i++) {
    const w = raw[i];
    const n = raw[i + 1];
    const bare = w.replace(/[^A-Za-z']/g, '');
    if (n && SHORT.test(bare) && !/[,.!?;:]$/.test(w) && (w + n).length <= 10) {
      out.push(w + ' ' + n);
      i++;
    } else {
      out.push(w);
    }
  }
  return out;
}

function tightenChunks(rawChunks) {
  const out = [];
  rawChunks.forEach((chunk) => {
    const parts = chunk.split(/\s+/).filter(Boolean);
    if (parts.length <= 2) {
      if (parts.length) out.push(parts.join(' '));
      return;
    }
    for (let i = 0; i < parts.length; i += 2) {
      out.push(parts.slice(i, i + 2).join(' '));
    }
  });
  return out;
}

export function buildCaptions(script) {
  caps = [];
  hiAccentColor = '#FFFFFF';

  script.lines.forEach((ln, i) => {
    const baseChunks = (ln.caps ? ln.caps.split('|') : autoWordChunks(ln.text)).map((s) => s.trim()).filter(Boolean);
    const chunks = tightenChunks(baseChunks);
    const ws = lineWords(i);
    if (!ws.length) return;
    const isClimaxLine = /\b(zero|0|000,000|hit zero|nine,\s*eight|three,\s*two|one\s+step|step\s+one|seconds\s+left|countdown)\b/i.test(ln.text || '');
    const counts = chunks.map((c) => c.split(/\s+/).length);
    const N = counts.reduce((a, b) => a + b, 0) || 1;
    const nm = (w) => String(w).toLowerCase().replace(/[^a-z0-9']+/g, '');
    let acc = 0, from = 0;
    chunks.forEach((c, j) => {
      const first = nm(c.split(/\s+/)[0].replace('*', ''));
      let idx = j === 0 ? 0 : ws.findIndex((w, k) => k > from && first && (nm(w.w) === first || (first.length > 2 && nm(w.w).startsWith(first))));
      if (idx < 0) idx = Math.max(from + (j ? 1 : 0), Math.min(ws.length - 1, Math.round(acc * ws.length / N)));
      acc += counts[j];
      from = idx;
      caps.push({
        line: i,
        s: ws[idx].s - 0.04,
        isClimaxLine,
        words: c.split(/\s+/).map((w) => ({
          txt: w.replace(/\*/g, ''),
          hi: w.includes('*'),
        })),
      });
    });
  });

  caps.forEach((c, k) => {
    const next = caps[k + 1];
    const lineEnd = (T.lines[c.line] && T.lines[c.line].end) || T.dur;
    c.e = next ? (next.s - lineEnd > 0.65 && next.line !== c.line ? lineEnd + 0.28 : next.s) : T.dur;
  });
  return caps;
}

export const captionList = () => caps;

export function drawCaption(t) {
  const c = caps.find((x) => t >= x.s && t < x.e);
  if (!c || !c.words.length) return;

  const isWide = W > H;
  const lt = t - c.s;
  const sc = lt < 0.08
    ? lerp(0.82, 1.04, clamp(lt / 0.08))
    : (lt < 0.14 ? lerp(1.04, 1.0, (lt - 0.08) / 0.06) : 1.0);
  const baseSize = isWide ? CAP.size16x9 : CAP.size9x16;
  const maxW = isWide ? W * 0.80 : W * 0.86;
  const capY = isWide ? Math.round(H * 0.84) : Math.round(H * 0.70);

  ctx.save();
  ctx.font = `900 ${baseSize}px Inter`;
  ctx.letterSpacing = '0px';

  const gap = baseSize * 0.28;
  const widths = c.words.map((w) => ctx.measureText(w.txt).width);
  const totalW = widths.reduce((a, b) => a + b, 0) + gap * Math.max(0, widths.length - 1);
  const fit = Math.min(1, maxW / Math.max(1, totalW));

  ctx.translate(W / 2, capY);
  ctx.scale(sc * fit, sc * fit);
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  let x = -totalW / 2;
  const outlineW = Math.max(14, Math.round(baseSize * 0.25));

  c.words.forEach((w, idx) => {
    const bare = w.txt.replace(/[^A-Za-z0-9]/g, '');
    const isZero = w.hi && /^(0|000000|zero)$/i.test(bare);
    const fillCol = isZero ? '#FF4D5A' : '#FFFFFF';

    // Deep readable shadow + thick #07090F outline (authentic @Gneef / @therealkai37 pure white pop)
    ctx.fillStyle = 'rgba(0,0,0,0.65)';
    ctx.fillText(w.txt, x + 3, 9);
    ctx.lineWidth = outlineW;
    ctx.strokeStyle = '#07090F';
    ctx.strokeText(w.txt, x, 0);
    ctx.fillStyle = fillCol;
    ctx.fillText(w.txt, x, 0);

    x += widths[idx] + gap;
  });

  ctx.restore();
}

export function drawCompilationOverlay(chapterNum = 1, chapterTitle = '', chapterElapsed = 1.0) {
  if (W <= H) return;
  const pop = chapterElapsed < 0.22 ? lerp(0.84, 1.0, eob(seg(chapterElapsed, 0, 0.22))) : 1.0;
  const cleanTitle = String(chapterTitle || '').trim();
  const idxTxt = `#${Math.max(1, chapterNum)}`;

  ctx.save();
  ctx.translate(46, 44);
  ctx.scale(pop, pop);

  ctx.font = '900 30px Inter';
  const numW = ctx.measureText(idxTxt).width;
  ctx.font = '800 26px Inter';
  const titleW = cleanTitle ? ctx.measureText(cleanTitle).width : 0;
  const padX = 20;
  const gap = cleanTitle ? 16 : 0;
  const pillW = Math.min(720, Math.round(padX * 2 + numW + gap + titleW));
  const pillH = 54;

  ctx.fillStyle = 'rgba(7, 11, 20, 0.78)';
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(0, 0, pillW, pillH, 16);
  ctx.fill();
  ctx.stroke();

  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.font = '900 30px Inter';
  ctx.fillStyle = '#FACC15';
  ctx.fillText(idxTxt, padX, pillH / 2 + 1);

  if (cleanTitle) {
    ctx.font = '800 26px Inter';
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText(cleanTitle, padX + numW + gap, pillH / 2 + 1, pillW - (padX * 2 + numW + gap));
  }
  ctx.restore();
}
