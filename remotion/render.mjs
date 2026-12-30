#!/usr/bin/env node
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, '..');

function parseArgs(argv) {
  const opts = {
    project: '.',
    mode: 'video',
    aspect: '',
    fps: null,
    out: '',
    draft: false,
    frame: 0,
    frameRange: null,
    startSec: null,
    endSec: null,
    ep: null,
    thumbTitle: null,
    noCache: false,
    concurrency: null,
    gl: null,
  };

  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--project' && i + 1 < argv.length) opts.project = argv[++i];
    else if (a.startsWith('--project=')) opts.project = a.slice(10);
    else if (a === '--mode' && i + 1 < argv.length) opts.mode = argv[++i];
    else if (a.startsWith('--mode=')) opts.mode = a.slice(7);
    else if (a === '--aspect' && i + 1 < argv.length) opts.aspect = argv[++i];
    else if (a.startsWith('--aspect=')) opts.aspect = a.slice(9);
    else if (a === '--16:9' || a === '--widescreen' || a === '--horizontal' || a === '--landscape') opts.aspect = '16:9';
    else if (a === '--9:16' || a === '--vertical' || a === '--shorts' || a === '--portrait') opts.aspect = '9:16';
    else if (a === '--fps' && i + 1 < argv.length) opts.fps = Number(argv[++i]) || 24;
    else if (a.startsWith('--fps=')) opts.fps = Number(a.slice(6)) || 24;
    else if (a === '--out' && i + 1 < argv.length) opts.out = argv[++i];
    else if (a.startsWith('--out=')) opts.out = a.slice(6);
    else if (a === '--draft') opts.draft = true;
    else if (a === '--no-cache') opts.noCache = true;
    else if (a === '--frame' && i + 1 < argv.length) opts.frame = Number(argv[++i]) || 0;
    else if (a.startsWith('--frame=')) opts.frame = Number(a.slice(8)) || 0;
    else if (a === '--frame-range' && i + 1 < argv.length) opts.frameRange = argv[++i];
    else if (a.startsWith('--frame-range=')) opts.frameRange = a.slice(14);
    else if (a === '--start' && i + 1 < argv.length) opts.startSec = Number(argv[++i]);
    else if (a.startsWith('--start=')) opts.startSec = Number(a.slice(8));
    else if (a === '--end' && i + 1 < argv.length) opts.endSec = Number(argv[++i]);
    else if (a.startsWith('--end=')) opts.endSec = Number(a.slice(6));
    else if (a === '--ep' && i + 1 < argv.length) opts.ep = Number(argv[++i]);
    else if (a.startsWith('--ep=')) opts.ep = Number(a.slice(5));
    else if (a === '--thumb-title' && i + 1 < argv.length) opts.thumbTitle = argv[++i];
    else if (a.startsWith('--thumb-title=')) opts.thumbTitle = a.slice(14);
    else if (a === '--concurrency' && i + 1 < argv.length) opts.concurrency = Number(argv[++i]);
    else if (a.startsWith('--concurrency=')) opts.concurrency = Number(a.slice(14));
    else if (a === '--gl' && i + 1 < argv.length) opts.gl = argv[++i];
    else if (a.startsWith('--gl=')) opts.gl = a.slice(5);
  }
  return opts;
}

function findChromeExecutable() {
  const candidates = [
    process.env.CHROME,
    process.env.REMOTION_BROWSER_EXECUTABLE,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  ];
  return candidates.find((p) => p && fs.existsSync(p));
}

function collectFilesRecursively(dir) {
  const out = [];
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...collectFilesRecursively(full));
    } else if (entry.isFile() && /\.(ts|tsx|js|jsx|json)$/i.test(entry.name)) {
      out.push(full);
    }
  }
  return out.sort();
}

function computeBundleHash() {
  const h = crypto.createHash('sha256');
  const inputs = [
    path.join(REPO_ROOT, 'remotion.config.ts'),
    path.join(REPO_ROOT, 'tsconfig.json'),
    path.join(REPO_ROOT, 'package.json'),
    ...collectFilesRecursively(path.join(REPO_ROOT, 'remotion')).filter((p) => path.basename(p) !== 'render.mjs'),
  ];
  for (const f of inputs) {
    if (!fs.existsSync(f)) continue;
    h.update(path.relative(REPO_ROOT, f));
    if (path.basename(f) === 'package.json') {
      const pkg = JSON.parse(fs.readFileSync(f, 'utf8'));
      h.update(JSON.stringify({ dependencies: pkg.dependencies, devDependencies: pkg.devDependencies }));
    } else {
      h.update(fs.readFileSync(f));
    }
  }
  return h.digest('hex').slice(0, 16);
}

async function getOrBuildBundle(noCache) {
  const hash = computeBundleHash();
  const cacheRoot = path.join(os.tmpdir(), 'remotion-blockstory-bundle-cache');
  const cacheDir = path.join(cacheRoot, hash);
  const marker = path.join(cacheDir, '.bundle-ready');
  const indexFile = path.join(cacheDir, 'index.html');

  if (!noCache && fs.existsSync(marker) && fs.existsSync(indexFile)) {
    return { serveUrl: cacheDir, cached: true };
  }

  fs.mkdirSync(cacheRoot, { recursive: true });
  const stageDir = path.join(cacheRoot, `${hash}.staging-${process.pid}-${Date.now()}`);
  fs.mkdirSync(stageDir, { recursive: true });

  try {
    await bundle({
      entryPoint: path.join(REPO_ROOT, 'remotion', 'index.ts'),
      outDir: stageDir,
      publicDir: null,
      enableCaching: true,
    });
    fs.writeFileSync(path.join(stageDir, '.bundle-ready'), new Date().toISOString());

    if (fs.existsSync(cacheDir)) {
      fs.rmSync(cacheDir, { recursive: true, force: true });
    }
    try {
      fs.renameSync(stageDir, cacheDir);
    } catch {
      // Another concurrent process may have populated cacheDir first
      if (!fs.existsSync(indexFile)) {
        throw new Error(`Failed to finalize bundle cache at ${cacheDir}`);
      }
      fs.rmSync(stageDir, { recursive: true, force: true });
    }
    return { serveUrl: cacheDir, cached: false };
  } catch (err) {
    fs.rmSync(stageDir, { recursive: true, force: true });
    throw err;
  }
}

function readJsonIfExists(filePath) {
  if (!fs.existsSync(filePath)) return null;
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

function synthesizeTiming(script) {
  const lines = Array.isArray(script?.lines) ? script.lines : [];
  let cursor = Number(script?.lead ?? 0.25);
  const gap = Number(script?.gap ?? 0.22);
  const timedLines = [];
  const words = [];

  lines.forEach((ln, idx) => {
    const rawWords = String(ln?.text || '').trim().split(/\s+/).filter(Boolean);
    const wordDur = 0.34;
    const start = cursor;
    let t = start;
    rawWords.forEach((w) => {
      const s = t;
      const e = t + wordDur * 0.9;
      words.push({ w, line: idx, s: +s.toFixed(3), e: +e.toFixed(3) });
      t += wordDur;
    });
    const end = Math.max(start + 1.2, t);
    timedLines.push({
      i: idx,
      text: ln?.text || '',
      start: +start.toFixed(3),
      end: +end.toFixed(3),
      ...(ln?.emotion ? { expr: ln.emotion } : {}),
    });
    cursor = end + gap;
  });

  const duration = +(cursor + Number(script?.outro ?? 0.5)).toFixed(3);
  return { timedLines, words, duration };
}

function detectAspect(cliAspect, script) {
  const raw = String(
    cliAspect ||
      script?.aspect ||
      script?.format ||
      (script?.width === 1920 && script?.height === 1080 ? '16:9' : '9:16')
  )
    .toLowerCase()
    .trim();
  if (
    raw === '16:9' ||
    raw === '16/9' ||
    raw === '16-9' ||
    raw === 'widescreen' ||
    raw === 'horizontal' ||
    raw === 'landscape' ||
    raw === 'long' ||
    raw === 'long-form' ||
    raw === 'longform'
  ) {
    return '16:9';
  }
  return '9:16';
}

function startAssetServer(projectDir) {
  const mimeMap = {
    '.wav': 'audio/wav',
    '.mp3': 'audio/mpeg',
    '.m4a': 'audio/mp4',
    '.json': 'application/json',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
  };
  const resolvedRoot = path.resolve(projectDir);
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const reqPath = decodeURIComponent((req.url || '/').split('?')[0]);
      const abs = path.resolve(resolvedRoot, reqPath.replace(/^\/+/, ''));
      if (!abs.startsWith(resolvedRoot + path.sep) || !fs.existsSync(abs) || fs.statSync(abs).isDirectory()) {
        res.writeHead(404);
        res.end();
        return;
      }
      const stat = fs.statSync(abs);
      const ext = path.extname(abs).toLowerCase();
      const contentType = mimeMap[ext] || 'application/octet-stream';
      const range = req.headers.range;
      if (range) {
        const m = /^bytes=(\d*)-(\d*)$/.exec(range);
        if (m) {
          const start = m[1] ? parseInt(m[1], 10) : 0;
          const end = m[2] ? Math.min(stat.size - 1, parseInt(m[2], 10)) : stat.size - 1;
          if (start <= end && start < stat.size) {
            res.writeHead(206, {
              'Content-Range': `bytes ${start}-${end}/${stat.size}`,
              'Accept-Ranges': 'bytes',
              'Content-Length': end - start + 1,
              'Content-Type': contentType,
            });
            fs.createReadStream(abs, { start, end }).pipe(res);
            return;
          }
        }
      }
      res.writeHead(200, {
        'Content-Length': stat.size,
        'Accept-Ranges': 'bytes',
        'Content-Type': contentType,
        'Cache-Control': 'no-store',
      });
      fs.createReadStream(abs).pipe(res);
    });
    srv.keepAliveTimeout = 200;
    srv.headersTimeout = 5000;
    srv.listen(0, '127.0.0.1', () => {
      const addr = srv.address();
      resolve({ server: srv, port: typeof addr === 'object' && addr ? addr.port : 0 });
    });
  });
}

function parseFrameRange(opts, fps, totalFrames) {
  if (opts.frameRange) {
    const parts = String(opts.frameRange).split('-').map((n) => parseInt(n.trim(), 10));
    if (parts.length === 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1])) {
      return [Math.max(0, parts[0]), Math.min(totalFrames - 1, parts[1])];
    }
    const single = parseInt(opts.frameRange, 10);
    if (Number.isFinite(single)) {
      return Math.max(0, Math.min(totalFrames - 1, single));
    }
  }
  if (opts.startSec !== null && Number.isFinite(opts.startSec)) {
    const startF = Math.max(0, Math.round(opts.startSec * fps));
    const endF =
      opts.endSec !== null && Number.isFinite(opts.endSec)
        ? Math.min(totalFrames - 1, Math.max(startF, Math.round(opts.endSec * fps) - 1))
        : totalFrames - 1;
    return [startF, endF];
  }
  return null;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const projectDir = path.resolve(REPO_ROOT, opts.project);
  const scriptPath = path.join(projectDir, 'script.json');
  const mode = String(opts.mode || 'video').toLowerCase();
  const isThumb = mode === 'thumb' || mode === 'thumbnail' || mode === 'still';
  const isCheck = mode === 'check';

  if (!fs.existsSync(scriptPath) && !isCheck) {
    throw new Error(`Missing script.json in project directory: ${projectDir}`);
  }

  const script = readJsonIfExists(scriptPath) || {
    title: 'In This Town Readiness Check',
    channel: 'backpage',
    style: 'block-story',
    aspect: opts.aspect || '9:16',
    lines: [{ text: 'In this town, nobody runs.', caps: 'Nobody *RUNS', emotion: 'hook' }],
  };
  const linesData = readJsonIfExists(path.join(projectDir, 'data', 'lines.json'));
  const wordsData = readJsonIfExists(path.join(projectDir, 'data', 'words.json'));
  const storyBible = readJsonIfExists(path.join(projectDir, 'story_bible.json')) || script?.story_bible || null;

  const synth = (!linesData || !Array.isArray(linesData.lines)) ? synthesizeTiming(script) : null;
  const timedLines = linesData?.lines || synth.timedLines;
  const words = Array.isArray(wordsData) ? wordsData : (synth ? synth.words : []);
  const durationSeconds = Math.max(
    0.5,
    Number(linesData?.duration) || (synth ? synth.duration : 10)
  );

  const aspect = detectAspect(opts.aspect, script);
  const fps = Math.max(12, Math.min(60, Math.round(Number(opts.fps || process.env.FPS || script?.fps || 24))));

  const compositionId = isThumb
    ? aspect === '16:9'
      ? 'ThumbnailLong'
      : 'ThumbnailShort'
    : aspect === '16:9'
      ? 'BlockStoryLong'
      : 'BlockStoryShort';

  const { serveUrl, cached } = await getOrBuildBundle(opts.noCache);
  const browserExecutable = findChromeExecutable();
  const isCI = process.env.CI === 'true' || process.env.GITHUB_ACTIONS === 'true';
  const useSoftwareGl =
    process.env.SOFTWARE_GL === '1' ||
    isCI ||
    (process.platform === 'linux' && !process.env.DISPLAY);

  const chromiumOptions = {
    gl: opts.gl || (useSoftwareGl ? 'swangle' : 'angle'),
    headless: true,
    flags: {
      'ignore-gpu-blocklist': true,
      ...(useSoftwareGl ? { 'use-angle': 'swiftshader', 'enable-unsafe-swiftshader': true } : {}),
      ...(process.getuid?.() === 0 || isCI ? { 'no-sandbox': true, 'disable-setuid-sandbox': true } : {}),
    },
  };

  let assetServer = null;
  let audioSrc = null;
  if (!isThumb && !isCheck) {
    const mixRel = fs.existsSync(path.join(projectDir, 'data', 'mix.wav'))
      ? 'data/mix.wav'
      : fs.existsSync(path.join(projectDir, 'data', 'narration.wav'))
        ? 'data/narration.wav'
        : null;
    if (mixRel) {
      assetServer = await startAssetServer(projectDir);
      audioSrc = `http://127.0.0.1:${assetServer.port}/${mixRel}`;
    }
  }

  try {
    const inputProps = {
      script,
      timedLines,
      words,
      durationSeconds,
      fps,
      channelId: script?.channel || 'backpage',
      aspect,
      audioSrc,
      storyBible,
      seriesEpisode: opts.ep ?? script?.episode ?? null,
      seriesTotal: script?.total_episodes ?? null,
      thumbnailTitle: opts.thumbTitle ?? null,
      showCaptions: !isThumb,
    };

    const composition = await selectComposition({
      serveUrl,
      id: compositionId,
      inputProps,
      timeoutInMilliseconds: 120000,
      ...(browserExecutable ? { browserExecutable } : {}),
      chromiumOptions,
    });

    if (isCheck) {
      const summary = {
        ok: true,
        cachedBundle: cached,
        composition: {
          id: composition.id,
          width: composition.width,
          height: composition.height,
          fps: composition.fps,
          durationInFrames: composition.durationInFrames,
        },
        aspect,
        durationSeconds,
        linesCount: Array.isArray(script?.lines) ? script.lines.length : 0,
        wordsCount: words.length,
      };
      console.log(JSON.stringify(summary, null, 2));
      return;
    }

    const projName = path.basename(projectDir) || 'video';
    if (isThumb) {
      const outPath = path.resolve(
        projectDir,
        opts.out || path.join('renders', `${projName}_thumb.png`)
      );
      fs.mkdirSync(path.dirname(outPath), { recursive: true });
      const imageFormat = /\.jpe?g$/i.test(outPath) ? 'jpeg' : 'png';

      await renderStill({
        composition,
        serveUrl,
        output: outPath,
        frame: Math.max(0, opts.frame || 0),
        inputProps,
        timeoutInMilliseconds: 120000,
        imageFormat,
        ...(imageFormat === 'jpeg' ? { jpegQuality: 92 } : {}),
        overwrite: true,
        ...(browserExecutable ? { browserExecutable } : {}),
        chromiumOptions,
      });
      console.log(`Rendered thumbnail: ${outPath} (${composition.width}x${composition.height})`);
      return;
    }

    const defaultOut =
      aspect === '16:9'
        ? path.join('renders', `${projName}_16x9.mp4`)
        : path.join('renders', `${projName}.mp4`);
    const outPath = path.resolve(projectDir, opts.out || defaultOut);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });

    const frameRange = parseFrameRange(opts, composition.fps, composition.durationInFrames);
    const expectedFrames = Array.isArray(frameRange)
      ? frameRange[1] - frameRange[0] + 1
      : typeof frameRange === 'number'
        ? 1
        : composition.durationInFrames;
    const isLongCI = isCI && aspect === '16:9' && durationSeconds > 120;
    const effConcurrency =
      opts.concurrency || (isLongCI ? Math.max(2, Math.min(4, os.cpus().length)) : null);
    let framesRendered = 0;
    const t0 = Date.now();
    await renderMedia({
      composition,
      serveUrl,
      codec: 'h264',
      outputLocation: outPath,
      inputProps,
      timeoutInMilliseconds: 120000,
      ...(frameRange !== null ? { frameRange } : {}),
      crf: opts.draft ? 28 : isLongCI ? 20 : 18,
      x264Preset: opts.draft ? 'ultrafast' : isLongCI ? 'superfast' : 'veryfast',
      jpegQuality: opts.draft ? 80 : isLongCI ? 84 : 92,
      imageFormat: 'jpeg',
      pixelFormat: 'yuv420p',
      overwrite: true,
      ...(effConcurrency ? { concurrency: effConcurrency } : {}),
      ...(browserExecutable ? { browserExecutable } : {}),
      chromiumOptions,
      onProgress: ({ renderedFrames, encodedFrames }) => {
        framesRendered = Math.max(framesRendered, Number(renderedFrames) || 0);
        if (renderedFrames % 48 === 0 || renderedFrames === expectedFrames) {
          process.stdout.write(
            `\r[remotion] rendered ${renderedFrames}/${expectedFrames} · encoded ${encodedFrames} (${aspect})`
          );
        }
      },
    });
    const renderDurationS = +((Date.now() - t0) / 1000).toFixed(3);
    const mem = process.memoryUsage();
    const telemetryDir = path.join(projectDir, 'data');
    fs.mkdirSync(telemetryDir, { recursive: true });
    const telemetryPath = path.join(telemetryDir, 'render_telemetry.json');
    const telemetry = {
      fps: composition.fps,
      framesRendered: framesRendered || expectedFrames,
      renderDurationS,
      rssMb: +(mem.rss / (1024 * 1024)).toFixed(2),
      heapUsedMb: +(mem.heapUsed / (1024 * 1024)).toFixed(2),
      aspect,
      width: composition.width,
      height: composition.height,
      concurrency: opts.concurrency ?? null,
      glBackend: chromiumOptions.gl,
      compositionId: composition.id,
      outputPath: outPath,
      renderedAt: new Date().toISOString(),
    };
    fs.writeFileSync(telemetryPath, JSON.stringify(telemetry, null, 2) + '\n', 'utf8');
    console.log(
      `\nRendered video: ${outPath} (${composition.width}x${composition.height} @ ${composition.fps}fps, ${renderDurationS.toFixed(1)}s)`
    );
  } finally {
    if (assetServer) {
      assetServer.server.closeAllConnections?.();
      assetServer.server.close();
    }
  }
}

main()
  .then(() => {
    process.exit(0);
  })
  .catch((err) => {
    console.error(err);
    process.exit(1);
  });
