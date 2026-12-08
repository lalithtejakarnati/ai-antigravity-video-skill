// Viral @therealkai37 / @Gneef Pop Captions:
// Crisp 1-2 word center-lower pops in heavy rounded sans-serif, thick black outline + drop shadow,
// pure white base with punchy yellow/cyan/crimson highlight on key *emphasis words.
import { ctx, clamp, lerp, seg, eob, W, H } from './lib.js';
import { T, lineWords } from './timing.js';

export const CAP = { size9x16: 96, size16x9: 82 };
let caps = [];
let hiAccentColor = '#FFD43B';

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

export function buildCaptions(script) {
  caps = [];
  if (script && script.channel && String(script.channel).toLowerCase().includes('promptlogic')) {
    hiAccentColor = '#4FD1E8';
  } else {
    hiAccentColor = '#FFD43B';
  }

  script.lines.forEach((ln, i) => {
    const chunks = (ln.caps ? ln.caps.split('|') : autoWordChunks(ln.text)).map((s) => s.trim()).filter(Boolean);
    const ws = lineWords(i);
    if (!ws.length) return;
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
  const sc = lt < 0.09 ? lerp(0.84, 1.0, eob(seg(lt, 0, 0.09))) : 1.0;
  const baseSize = isWide ? CAP.size16x9 : CAP.size9x16;
  const maxW = isWide ? W * 0.78 : W * 0.86;
  const capY = isWide ? Math.round(H * 0.84) : Math.round(H * 0.755);

  ctx.save();
  ctx.font = `900 ${baseSize}px Inter`;
  ctx.letterSpacing = '0px';

  const gap = baseSize * 0.30;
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
  const outlineW = Math.max(12, Math.round(baseSize * 0.24));

  c.words.forEach((w, idx) => {
    const isHot = w.hi;
    const isRed = isHot && /\b(zero|red|dead|die|alarm|slam|stone|never|error|past due|lies|banned)\b/i.test(w.txt);
    const fillCol = isRed ? '#FF4D5A' : (isHot ? hiAccentColor : '#FFFFFF');

    // Deep readable shadow + thick dark outline (authentic Kai / Gneef style)
    ctx.fillStyle = 'rgba(0,0,0,0.55)';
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
