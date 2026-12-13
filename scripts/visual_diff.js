#!/usr/bin/env node
// visual_diff.js — Playwright-driven screenshot capture and comparator.
//
// Source (exactly one)
//   SITE_DIR      a built site, served locally by `serveSite` from
//                 tests/mobile/check_mobile.js (`/a/b` → a/b.html, as on
//                 GitHub Pages; anything missing is a 404).
//   PREVIEW_URL   a hosted deploy of the site.
//
// Modes
//   MODE=capture  Screenshot every page in PAGES into OUT_DIR/screenshots/
//                 and write OUT_DIR/screenshots/manifest.json (slugs,
//                 viewport, source commit). Any page that is not `ok`
//                 exits 1, so an incomplete capture never becomes a
//                 baseline.
//   MODE=compare  Screenshot as above, then diff each image against
//                 BASELINE_DIR/<slug>.png (default `baselines/`) with
//                 pixelmatch, writing OUT_DIR/diffs/<slug>.png. Pages whose
//                 diff exceeds DIFF_THRESHOLD_PCT are flagged in the report
//                 but do not fail the run; infrastructure errors do.
//   Both modes need an empty or absent OUT_DIR (a non-empty one is
//   refused), write OUT_DIR/rows.json and OUT_DIR/visual-diff-report.md,
//   and assert that OUT_DIR/screenshots holds exactly one VIEWPORT-sized
//   PNG per PAGES slug. Sizes are read from the PNG header, so capture
//   needs neither pngjs nor pixelmatch.
//
// Legacy interface (MODE and OUT_DIR both unset), kept for preview.yml
// until its visual-diff job moves to MODE=compare: writes screenshots/,
// diffs/ and visual-diff-report.md in the working directory and diffs
// against baselines/ only when BASELINES_EXIST=true.
//
// When IMAGE_BASE_URL is set, the report embeds inline images (current
// screenshot + diff overlay) for every regressed page. The
// image-publishing step in `preview.yml` pushes the images to a public
// `pr-screenshots` branch and passes that branch's
// raw.githubusercontent.com base.
//
// `node scripts/visual_diff.js --self-test` checks the size, stray and
// missing-file checks on PNG-header fixtures, then the server, the capture
// failure path and the OUT_DIR refusal on a synthetic site; it needs no
// built site.
//
// The page list is intentionally small — the goal is to catch
// layout-relevant regressions on representative templates, not to
// fingerprint every URL.

const fs   = require('fs');
const os   = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const { serveSite, chromium } = require('../tests/mobile/check_mobile');

const PAGES = [
  { slug: 'home',        url: '/' },
  { slug: 'feed',        url: '/feed/' },
  { slug: 'section',     url: '/sections/research/' },
  { slug: 'article',     url: '/feed/folding-schemes-without-romance' },
  { slug: 'author',      url: '/m-vellum' },
  { slug: 'series',      url: '/series/notes-on-rollup-centralization/' },
  { slug: 'tags-index',  url: '/tags/' },
  { slug: 'tag',         url: '/tags/zk/' },
  { slug: 'glossary',    url: '/glossary/' },
  { slug: 'lists',       url: '/lists/' },
  { slug: 'list',        url: '/lists/rollup-centric-ethereum-from-first-principles/' },
  { slug: 'standards',   url: '/standards/' },
];

const VIEWPORT = { width: 1280, height: 900 };
const DIFF_THRESHOLD_PCT = 0.5;  // pixel difference > 0.5% triggers a flag
const MANIFEST = 'manifest.json';

function fail(message) {
  console.error(`[visual-diff] ${message}`);
  process.exit(1);
}

// Width and height from a PNG's IHDR chunk, without decoding the image.
function pngSize(file) {
  const buf = fs.readFileSync(file);
  if (buf.length < 24 || buf.readUInt32BE(0) !== 0x89504e47 || buf.toString('latin1', 12, 16) !== 'IHDR') {
    throw new Error(`${file} is not a PNG`);
  }
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

// Exactly one VIEWPORT-sized PNG per slug, and nothing else but `extra`.
function checkScreenshots(dir, slugs, viewport, extra = []) {
  const problems = [];
  const expected = slugs.map(s => `${s}.png`);
  const found = fs.existsSync(dir) ? fs.readdirSync(dir) : [];
  for (const name of expected) {
    if (!found.includes(name)) { problems.push(`missing ${name}`); continue; }
    const size = pngSize(path.join(dir, name));
    if (size.width !== viewport.width || size.height !== viewport.height) {
      problems.push(`${name} is ${size.width}x${size.height}, expected ${viewport.width}x${viewport.height}`);
    }
  }
  for (const name of found) {
    if (!expected.includes(name) && !extra.includes(name)) problems.push(`unexpected ${name}`);
  }
  return problems;
}

function sourceCommit() {
  if (process.env.GITHUB_SHA) return process.env.GITHUB_SHA;
  try {
    return execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  } catch (_) {
    return null;
  }
}

function readConfig(env) {
  const legacy = !env.MODE && !env.OUT_DIR;
  const previewUrl = (env.PREVIEW_URL || '').replace(/\/+$/, '');
  const siteDir = env.SITE_DIR || '';
  if (!previewUrl === !siteDir) fail('set exactly one of SITE_DIR (a built site) or PREVIEW_URL (a hosted deploy)');
  const config = {
    legacy, previewUrl, siteDir,
    imageBaseUrl: (env.IMAGE_BASE_URL || '').replace(/\/+$/, ''),
  };
  if (legacy) {
    return { ...config, mode: env.BASELINES_EXIST === 'true' ? 'compare' : 'capture', outDir: '.', baselineDir: 'baselines' };
  }
  if (env.MODE !== 'capture' && env.MODE !== 'compare') fail('MODE must be capture or compare');
  if (!env.OUT_DIR) fail('OUT_DIR is required with MODE');
  const outDir = path.resolve(env.OUT_DIR);
  if (fs.existsSync(outDir) && (!fs.statSync(outDir).isDirectory() || fs.readdirSync(outDir).length > 0)) {
    fail(`refusing to write into non-empty OUT_DIR ${outDir}`);
  }
  return { ...config, mode: env.MODE, outDir, baselineDir: path.resolve(env.BASELINE_DIR || 'baselines') };
}

function report(rows, config) {
  const lines = [];
  lines.push('## Visual diff vs `main`');
  lines.push('');
  if (config.mode !== 'compare') {
    lines.push('_No baselines on the `screenshot-baselines` branch yet — this run produced reference screenshots only._');
    lines.push('');
  }
  lines.push('| Page | URL | Status | Diff |');
  lines.push('|---|---|---|---|');
  const flagged = [];
  for (const r of rows) {
    const overThreshold = r.diffPct !== null && r.diffPct > DIFF_THRESHOLD_PCT;
    if (overThreshold) flagged.push(r);
    const diffCell = r.diffPct === null ? '—'
      : (overThreshold ? `**${r.diffPct.toFixed(2)}%** (over ${DIFF_THRESHOLD_PCT}%)` : `${r.diffPct.toFixed(2)}%`);
    lines.push(`| \`${r.slug}\` | \`${r.url}\` | ${r.status} | ${diffCell} |`);
  }
  lines.push('');
  lines.push(`Threshold: ${DIFF_THRESHOLD_PCT}%. Pages over the threshold: **${flagged.length}**.`);
  lines.push('');

  // Inline image embeds for every regressed page. The image-publish
  // step in `preview.yml` pushes the screenshot+diff PNGs to a
  // public `pr-screenshots` branch and passes IMAGE_BASE_URL pointing
  // at raw.githubusercontent.com for that branch + this PR's
  // subdirectory. When that publish hasn't happened (e.g. first-run,
  // local dry-run), we fall back to the artifact-link line.
  if (flagged.length > 0) {
    lines.push('### Pages with layout-relevant changes');
    lines.push('');
    if (config.imageBaseUrl) {
      for (const r of flagged) {
        lines.push(`#### \`${r.slug}\` — ${r.diffPct.toFixed(2)}% changed`);
        lines.push('');
        lines.push(`URL on preview: \`${r.url}\``);
        lines.push('');
        lines.push(`<table><tr>`);
        lines.push(`<td><b>Current</b><br/><img src="${config.imageBaseUrl}/screenshots/${r.slug}.png" width="480"/></td>`);
        lines.push(`<td><b>Diff overlay</b><br/><img src="${config.imageBaseUrl}/diffs/${r.slug}.png" width="480"/></td>`);
        lines.push(`</tr></table>`);
        lines.push('');
      }
    } else {
      lines.push('Inline preview images unavailable (image-publish step did not run).');
      lines.push('Diff PNGs and current screenshots are attached as the `visual-diff` workflow artifact (14-day retention).');
      lines.push('');
    }
  } else {
    lines.push('Diff PNGs and current screenshots are attached as the `visual-diff` workflow artifact (14-day retention).');
  }
  return lines.join('\n');
}

async function main(config) {
  const shotDir = path.join(config.outDir, 'screenshots');
  const diffDir = path.join(config.outDir, 'diffs');
  fs.mkdirSync(shotDir, { recursive: true });
  fs.mkdirSync(diffDir, { recursive: true });

  // pngjs and pixelmatch are only needed to diff, so capture runs without them.
  let PNG, pixelmatch;
  if (config.mode === 'compare') {
    ({ PNG } = require('pngjs'));
    pixelmatch = require('pixelmatch');
  }

  let server = null, browser = null;
  const rows = [];
  try {
    let base = config.previewUrl;
    if (config.siteDir) {
      server = await serveSite(path.resolve(config.siteDir));
      base = `http://127.0.0.1:${server.address().port}`;
    }
    browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
    const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1 });
    const page    = await context.newPage();

    for (const entry of PAGES) {
      const target = base + entry.url;
      const shotPath = path.join(shotDir, `${entry.slug}.png`);
      let status = 'ok', diffPct = null;

      try {
        const resp = await page.goto(target, { waitUntil: 'networkidle', timeout: 30_000 });
        if (!resp || !resp.ok()) {
          status = `http ${resp ? resp.status() : 'no-response'}`;
        } else {
          await page.waitForTimeout(400); // settle webfonts
          await page.screenshot({ path: shotPath, fullPage: false });
        }
      } catch (e) {
        status = `error: ${e.message.split('\n')[0]}`;
      }

      if (status === 'ok' && config.mode === 'compare') {
        const basePath = path.join(config.baselineDir, `${entry.slug}.png`);
        if (fs.existsSync(basePath)) {
          const a = PNG.sync.read(fs.readFileSync(basePath));
          const b = PNG.sync.read(fs.readFileSync(shotPath));
          if (a.width === b.width && a.height === b.height) {
            const diff = new PNG({ width: a.width, height: a.height });
            const px = pixelmatch(a.data, b.data, diff.data, a.width, a.height, { threshold: 0.1 });
            fs.writeFileSync(path.join(diffDir, `${entry.slug}.png`), PNG.sync.write(diff));
            diffPct = ((px / (a.width * a.height)) * 100);
          } else {
            status = `dimension-change (${a.width}x${a.height} → ${b.width}x${b.height})`;
          }
        } else {
          status = 'no-baseline';
        }
      }

      rows.push({ slug: entry.slug, url: entry.url, status, diffPct });
      console.log(`[visual-diff] ${entry.slug} ${entry.url} ${status} ${diffPct !== null ? diffPct.toFixed(3) + '%' : ''}`);
    }
  } finally {
    if (browser) await browser.close();
    if (server) server.close();
  }

  fs.writeFileSync(path.join(config.outDir, 'visual-diff-report.md'), report(rows, config));

  // Non-zero exit only on infra failure, not on diff regression — we
  // want the PR review to see the diff, not have the job fail and
  // hide it.
  const infraFailures = rows.filter(r => r.status.startsWith('error') || r.status.startsWith('http')).length;
  if (config.legacy) return infraFailures > 0 ? 1 : 0;

  fs.writeFileSync(path.join(config.outDir, 'rows.json'), JSON.stringify(rows, null, 2) + '\n');
  let code = infraFailures > 0 ? 1 : 0;
  if (config.mode === 'capture') {
    const notOk = rows.filter(r => r.status !== 'ok');
    if (notOk.length > 0) {
      console.error(`[visual-diff] capture incomplete: ${notOk.map(r => `${r.slug} (${r.status})`).join(', ')}`);
      code = 1;
    }
  }
  const problems = checkScreenshots(shotDir, PAGES.map(p => p.slug), VIEWPORT);
  for (const p of problems) console.error(`[visual-diff] screenshots: ${p}`);
  if (problems.length > 0) code = 1;
  if (code === 0 && config.mode === 'capture') {
    const commit = sourceCommit();
    if (!commit) {
      console.error('[visual-diff] no source commit: set GITHUB_SHA or run inside a git checkout');
      return 1;
    }
    const manifest = { slugs: PAGES.map(p => p.slug), viewport: VIEWPORT, commit };
    fs.writeFileSync(path.join(shotDir, MANIFEST), JSON.stringify(manifest, null, 2) + '\n');
    console.log(`[visual-diff] captured ${PAGES.length} pages at ${VIEWPORT.width}x${VIEWPORT.height} from ${commit}`);
  }
  return code;
}

// Synthetic fixtures only: no built site, no pngjs, no network.
async function selfTest() {
  const http = require('http');
  const assert = require('assert');
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'visual-diff-'));
  const site = path.join(tmp, 'site');
  const write = (file, text) => {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
  };
  const html = title => `<!doctype html><title>${title}</title><body style="margin:0;background:#fff"><h1>${title}</h1></body>`;
  for (const entry of PAGES) {
    const rel = entry.url.endsWith('/') ? entry.url + 'index.html' : entry.url + '.html';
    write(path.join(site, rel), html(entry.slug));
  }
  write(path.join(site, '404.html'), html('Not found'));
  const article = PAGES.find(p => p.slug === 'article');
  assert.ok(article && !article.url.endsWith('/'), 'the article route is extension-less');

  const status = (port, url) => new Promise((resolve, reject) => {
    http.get({ host: '127.0.0.1', port, path: url }, res => { res.resume(); resolve(res.statusCode); }).on('error', reject);
  });
  const inherited = { ...process.env };
  for (const name of ['SITE_DIR', 'PREVIEW_URL', 'MODE', 'OUT_DIR', 'BASELINE_DIR', 'BASELINES_EXIST', 'IMAGE_BASE_URL']) {
    delete inherited[name];
  }
  const run = env => spawnSync(process.execPath, [__filename], {
    encoding: 'utf8', env: { ...inherited, GITHUB_SHA: 'self-test', ...env },
  });
  const ok = msg => console.log(`[visual-diff] self-test ok: ${msg}`);

  // checkScreenshots on its own fixtures: a real capture never yields a
  // wrong-sized or stray image, so only these prove the checks exist.
  // pngSize reads the signature and IHDR alone, so a header is enough.
  const pngHeader = (width, height) => {
    const buf = Buffer.alloc(24);
    buf.writeUInt32BE(0x89504e47, 0);
    buf.writeUInt32BE(0x0d0a1a0a, 4);
    buf.writeUInt32BE(13, 8);
    buf.write('IHDR', 12, 'latin1');
    buf.writeUInt32BE(width, 16);
    buf.writeUInt32BE(height, 20);
    return buf;
  };
  const slugs = PAGES.map(p => p.slug);
  const fixtures = path.join(tmp, 'fixtures');
  const fixture = name => path.join(fixtures, name);
  for (const slug of slugs) write(fixture(`${slug}.png`), pngHeader(VIEWPORT.width, VIEWPORT.height));
  const check = (extra = []) => checkScreenshots(fixtures, slugs, VIEWPORT, extra);
  const viewport = `${VIEWPORT.width}x${VIEWPORT.height}`;
  const [first] = slugs;

  try {
    assert.deepStrictEqual(check(), []);
    write(fixture(`${first}.png`), pngHeader(1, 1));
    assert.deepStrictEqual(check(), [`${first}.png is 1x1, expected ${viewport}`]);
    write(fixture(`${first}.png`), pngHeader(VIEWPORT.width * 2, VIEWPORT.height * 2));
    assert.deepStrictEqual(check(), [`${first}.png is ${VIEWPORT.width * 2}x${VIEWPORT.height * 2}, expected ${viewport}`]);
    ok(`checkScreenshots: a ${first}.png that is not ${viewport} → reported`);
    write(fixture(`${first}.png`), pngHeader(VIEWPORT.width, VIEWPORT.height));
    write(fixture('stray.png'), pngHeader(VIEWPORT.width, VIEWPORT.height));
    assert.deepStrictEqual(check(), ['unexpected stray.png']);
    assert.deepStrictEqual(check(['stray.png']), []);
    ok('checkScreenshots: a stray.png → reported unless allowed');
    fs.rmSync(fixture('stray.png'));
    fs.rmSync(fixture(`${first}.png`));
    assert.deepStrictEqual(check(), [`missing ${first}.png`]);
    ok(`checkScreenshots: no ${first}.png → reported`);

    const server = await serveSite(site);
    const port = server.address().port;
    try {
      assert.strictEqual(await status(port, article.url), 200);
      ok(`extension-less ${article.url} → 200`);
      assert.strictEqual(await status(port, '/feed/no-such-page'), 404);
      ok('missing /feed/no-such-page → 404');
    } finally {
      server.close();
    }

    const full = path.join(tmp, 'full');
    let r = run({ SITE_DIR: site, OUT_DIR: full, MODE: 'capture' });
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    assert.deepStrictEqual(checkScreenshots(path.join(full, 'screenshots'), PAGES.map(p => p.slug), VIEWPORT, [MANIFEST]), []);
    const manifest = JSON.parse(fs.readFileSync(path.join(full, 'screenshots', MANIFEST), 'utf8'));
    assert.deepStrictEqual(manifest, { slugs: PAGES.map(p => p.slug), viewport: VIEWPORT, commit: 'self-test' });
    ok(`complete capture → exit 0, ${PAGES.length} PNGs at ${VIEWPORT.width}x${VIEWPORT.height} and ${MANIFEST}`);

    fs.renameSync(path.join(site, article.url + '.html'), path.join(tmp, 'article.html'));
    const partial = path.join(tmp, 'partial');
    r = run({ SITE_DIR: site, OUT_DIR: partial, MODE: 'capture' });
    assert.notStrictEqual(r.status, 0, r.stdout + r.stderr);
    assert.match(r.stdout, new RegExp(`${article.slug} \\S+ http 404`));
    assert.ok(!fs.existsSync(path.join(partial, 'screenshots', MANIFEST)), 'a failed capture writes no manifest');
    ok(`capture with ${article.url} missing → exit ${r.status}, no manifest`);

    r = run({ SITE_DIR: site, OUT_DIR: full, MODE: 'capture' });
    assert.notStrictEqual(r.status, 0);
    assert.match(r.stderr, /refusing to write into non-empty OUT_DIR/);
    ok(`non-empty OUT_DIR → refused, exit ${r.status}`);

    r = run({ SITE_DIR: site, PREVIEW_URL: 'http://127.0.0.1:9', OUT_DIR: path.join(tmp, 'both'), MODE: 'capture' });
    assert.notStrictEqual(r.status, 0);
    assert.match(r.stderr, /exactly one of SITE_DIR/);
    ok('SITE_DIR and PREVIEW_URL together → refused');
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log('[visual-diff] self-test passed');
}

module.exports = { PAGES, VIEWPORT, pngSize, checkScreenshots };

if (require.main === module) {
  const run = process.argv.includes('--self-test') ? selfTest().then(() => 0) : main(readConfig(process.env));
  run.then(code => process.exit(code), e => { console.error(e); process.exit(1); });
}
