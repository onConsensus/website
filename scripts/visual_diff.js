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
//   MODE=compare  Check BASELINE_DIR (default `baselines/`) against its own
//                 manifest.json first: no manifest, a listed image that is
//                 missing or not the manifest's viewport, or an unlisted
//                 image exits 1 before anything is captured. Then
//                 screenshot as above and diff each route the baseline
//                 also lists with pixelmatch, writing OUT_DIR/diffs/<slug>.png.
//                 A route this checkout adds or removes, or a changed
//                 viewport, is reported but does not fail: the baseline
//                 refreshes only after merge. Pages whose diff exceeds
//                 DIFF_THRESHOLD_PCT are flagged but do not fail either;
//                 infrastructure errors do.
//   Both modes need an empty or absent OUT_DIR (a non-empty one is
//   refused), write OUT_DIR/results.json and OUT_DIR/visual-diff-report.md,
//   and assert that OUT_DIR/screenshots holds exactly one VIEWPORT-sized
//   PNG per PAGES slug. Sizes are read from the PNG header, so capture
//   needs neither pngjs nor pixelmatch.
//
// `node scripts/visual_diff.js --render DIR` rewrites DIR/visual-diff-report.md
// from DIR/results.json without capturing again, so the report always
// describes the run that produced the images. With IMAGE_BASE_URL set it
// embeds the current screenshot and diff overlay of every flagged page;
// the `visual-report` job in preview.yml first pushes the images to the
// public `pr-screenshots` branch and passes that branch's
// raw.githubusercontent.com base.
//
// `node scripts/visual_diff.js --self-test` checks the size, stray,
// missing-file and baseline-manifest checks on PNG-header fixtures, then
// the server, the capture failure path and the OUT_DIR refusal on a
// synthetic site; it needs no built site. With `--compare` it also runs
// the comparison on that synthetic site, which needs pngjs and pixelmatch.
//
// The page list is intentionally small — the goal is to catch
// layout-relevant regressions on representative templates, not to
// fingerprint every URL.

const fs   = require('fs');
const os   = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
// Playwright is only needed to capture, so --render runs without it.
const browserTools = () => require('../tests/mobile/check_mobile');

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
const RESULTS = 'results.json';
const REPORT = 'visual-diff-report.md';
const SLUG = /^[a-z0-9-]+$/;
const COMMIT = /^[0-9a-f]{7,40}$/;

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

// The baseline branch must agree with its own manifest: unique route
// slugs, a positive integer viewport, exactly one image of that size per
// listed slug and nothing else. Returns { manifest, problems }.
function checkBaseline(dir) {
  const file = path.join(dir, MANIFEST);
  if (!fs.existsSync(file)) return { manifest: null, problems: [`no ${MANIFEST} in ${dir}`] };
  let manifest;
  try {
    manifest = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return { manifest: null, problems: [`${MANIFEST} is not JSON: ${e.message}`] };
  }
  const slugs = manifest && manifest.slugs;
  const viewport = manifest && manifest.viewport;
  const validSlugs = Array.isArray(slugs) && slugs.length > 0 && new Set(slugs).size === slugs.length
    && slugs.every(s => typeof s === 'string' && SLUG.test(s));
  const validViewport = viewport && [viewport.width, viewport.height].every(n => Number.isInteger(n) && n > 0);
  if (!validSlugs || !validViewport) {
    return { manifest: null, problems: [`${MANIFEST} needs a list of unique route slugs and a positive integer viewport`] };
  }
  let problems;
  try {
    problems = checkScreenshots(dir, slugs, viewport, [MANIFEST]);
  } catch (e) {
    problems = [e.message];
  }
  return { manifest, problems };
}

// What this checkout changes relative to a valid baseline manifest. None
// of it fails the comparison: the baseline refreshes only after merge.
function baselineChanges(manifest) {
  const slugs = PAGES.map(p => p.slug);
  return {
    added: slugs.filter(s => !manifest.slugs.includes(s)),
    removed: manifest.slugs.filter(s => !slugs.includes(s)),
    viewportChanged: manifest.viewport.width !== VIEWPORT.width || manifest.viewport.height !== VIEWPORT.height,
  };
}

function readConfig(env) {
  const previewUrl = (env.PREVIEW_URL || '').replace(/\/+$/, '');
  const siteDir = env.SITE_DIR || '';
  if (!previewUrl === !siteDir) fail('set exactly one of SITE_DIR (a built site) or PREVIEW_URL (a hosted deploy)');
  if (env.MODE !== 'capture' && env.MODE !== 'compare') fail('MODE must be capture or compare');
  if (!env.OUT_DIR) fail('OUT_DIR is required');
  const outDir = path.resolve(env.OUT_DIR);
  if (fs.existsSync(outDir) && (!fs.statSync(outDir).isDirectory() || fs.readdirSync(outDir).length > 0)) {
    fail(`refusing to write into non-empty OUT_DIR ${outDir}`);
  }
  return { mode: env.MODE, previewUrl, siteDir, outDir, baselineDir: path.resolve(env.BASELINE_DIR || 'baselines') };
}

const size = v => `${v.width}x${v.height}`;
const list = slugs => slugs.map(s => `\`${s}\``).join(', ');

function report(results, imageBaseUrl) {
  const { rows, baseline } = results;
  const lines = [];
  lines.push('## Visual diff vs `main`');
  lines.push('');
  if (!baseline) {
    lines.push('_Capture only: nothing was compared._');
    lines.push('');
  } else {
    const commit = baseline.commit ? `\`${baseline.commit.slice(0, 12)}\`` : 'an unrecorded commit';
    lines.push(`Compared with the \`screenshot-baselines\` capture of ${commit}.`);
    lines.push('');
    const changes = [];
    if (baseline.viewportChanged) {
      changes.push(`- **Viewport changed** from ${size(baseline.viewport)} to ${size(results.viewport)}: no pixel diffs this run.`);
    }
    if (baseline.added.length) changes.push(`- **Routes added**, not in the baseline yet: ${list(baseline.added)}.`);
    if (baseline.removed.length) changes.push(`- **Routes removed**, still in the baseline: ${list(baseline.removed)}.`);
    if (changes.length) {
      lines.push(...changes);
      lines.push('');
      lines.push('These are reported, not failed: the baseline refreshes from `main` after merge.');
      lines.push('');
    }
  }
  lines.push('| Page | URL | Status | Diff |');
  lines.push('|---|---|---|---|');
  const flagged = [];
  for (const r of rows) {
    const overThreshold = r.diffPct !== null && r.diffPct > results.threshold;
    if (overThreshold) flagged.push(r);
    const diffCell = r.diffPct === null ? '—'
      : (overThreshold ? `**${r.diffPct.toFixed(2)}%** (over ${results.threshold}%)` : `${r.diffPct.toFixed(2)}%`);
    lines.push(`| \`${r.slug}\` | \`${r.url}\` | ${r.status} | ${diffCell} |`);
  }
  lines.push('');
  lines.push(`Threshold: ${results.threshold}%. Pages over the threshold: **${flagged.length}**.`);
  lines.push('');

  // Inline images for every flagged page once the `visual-report` job has
  // pushed them to `pr-screenshots`; otherwise point at the artifact.
  if (flagged.length > 0) {
    lines.push('### Pages with layout-relevant changes');
    lines.push('');
    if (imageBaseUrl) {
      for (const r of flagged) {
        lines.push(`#### \`${r.slug}\` — ${r.diffPct.toFixed(2)}% changed`);
        lines.push('');
        lines.push(`URL: \`${r.url}\``);
        lines.push('');
        lines.push(`<table><tr>`);
        lines.push(`<td><b>Current</b><br/><img src="${imageBaseUrl}/screenshots/${r.slug}.png" width="480"/></td>`);
        lines.push(`<td><b>Diff overlay</b><br/><img src="${imageBaseUrl}/diffs/${r.slug}.png" width="480"/></td>`);
        lines.push(`</tr></table>`);
        lines.push('');
      }
    } else {
      lines.push('Inline images unavailable: the images were not published for this run.');
      lines.push('Diff PNGs and current screenshots are attached as the `visual-diff` workflow artifact (14-day retention).');
      lines.push('');
    }
  } else {
    lines.push('Diff PNGs and current screenshots are attached as the `visual-diff` workflow artifact (14-day retention).');
  }
  return lines.join('\n') + '\n';
}

// Statuses that mean the run itself failed, as opposed to a reported change.
const FAILED = /^(error|http|dimension-change)/;

async function main(config) {
  // A baseline that disagrees with its own manifest fails before anything
  // is captured, and before pngjs is needed.
  let baseline = null;
  if (config.mode === 'compare') {
    const { manifest, problems } = checkBaseline(config.baselineDir);
    if (problems.length > 0) {
      for (const p of problems) console.error(`[visual-diff] baseline: ${p}`);
      console.error('[visual-diff] the baseline disagrees with its own manifest; nothing was compared');
      return 1;
    }
    baseline = {
      commit: typeof manifest.commit === 'string' && COMMIT.test(manifest.commit) ? manifest.commit : null,
      viewport: manifest.viewport,
      slugs: manifest.slugs,
      ...baselineChanges(manifest),
    };
  }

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
  const { serveSite, chromium } = browserTools();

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

      if (status === 'ok' && baseline) {
        if (!baseline.slugs.includes(entry.slug)) {
          status = 'new-route';
        } else if (baseline.viewportChanged) {
          status = 'viewport-change';
        } else {
          const a = PNG.sync.read(fs.readFileSync(path.join(config.baselineDir, `${entry.slug}.png`)));
          const b = PNG.sync.read(fs.readFileSync(shotPath));
          if (a.width === b.width && a.height === b.height) {
            const diff = new PNG({ width: a.width, height: a.height });
            const px = pixelmatch(a.data, b.data, diff.data, a.width, a.height, { threshold: 0.1 });
            fs.writeFileSync(path.join(diffDir, `${entry.slug}.png`), PNG.sync.write(diff));
            diffPct = ((px / (a.width * a.height)) * 100);
          } else {
            status = `dimension-change (${a.width}x${a.height} → ${b.width}x${b.height})`;
          }
        }
      }

      rows.push({ slug: entry.slug, url: entry.url, status, diffPct });
      console.log(`[visual-diff] ${entry.slug} ${entry.url} ${status} ${diffPct !== null ? diffPct.toFixed(3) + '%' : ''}`);
    }
  } finally {
    if (browser) await browser.close();
    if (server) server.close();
  }

  const results = { mode: config.mode, threshold: DIFF_THRESHOLD_PCT, viewport: VIEWPORT, baseline, rows };
  fs.writeFileSync(path.join(config.outDir, RESULTS), JSON.stringify(results, null, 2) + '\n');
  fs.writeFileSync(path.join(config.outDir, REPORT), report(results, ''));
  if (baseline) {
    if (baseline.added.length) console.log(`[visual-diff] routes not in the baseline (reported): ${baseline.added.join(', ')}`);
    if (baseline.removed.length) console.log(`[visual-diff] baseline routes no longer captured (reported): ${baseline.removed.join(', ')}`);
    if (baseline.viewportChanged) console.log(`[visual-diff] viewport ${size(baseline.viewport)} → ${size(VIEWPORT)} (reported)`);
  }

  // Exit non-zero on a failed run, never on a diff over the threshold or
  // a reported route or viewport change: the review should see the diff,
  // not a failed job that hides it.
  let code = 0;
  const failed = rows.filter(r => FAILED.test(r.status));
  if (failed.length > 0) {
    console.error(`[visual-diff] failed: ${failed.map(r => `${r.slug} (${r.status})`).join(', ')}`);
    code = 1;
  }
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

// Rewrite DIR/visual-diff-report.md from DIR/results.json, embedding
// images from IMAGE_BASE_URL when it is set.
function render(dir, imageBaseUrl) {
  const results = JSON.parse(fs.readFileSync(path.join(dir, RESULTS), 'utf8'));
  if (!results || !Array.isArray(results.rows) || typeof results.threshold !== 'number') {
    console.error(`[visual-diff] ${path.join(dir, RESULTS)} is not a results file`);
    return 1;
  }
  fs.writeFileSync(path.join(dir, REPORT), report(results, (imageBaseUrl || '').replace(/\/+$/, '')));
  console.log(`[visual-diff] rendered ${path.join(dir, REPORT)} from ${results.rows.length} rows`);
  return 0;
}

// Synthetic fixtures only: no built site, no network. pngjs and pixelmatch
// are needed only when `compare` is set (`--self-test --compare`).
async function selfTest(compare) {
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
  for (const name of ['SITE_DIR', 'PREVIEW_URL', 'MODE', 'OUT_DIR', 'BASELINE_DIR', 'IMAGE_BASE_URL']) {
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

    // checkBaseline: the baseline must agree with its own manifest.
    const baselineFixture = path.join(tmp, 'baseline-fixture');
    const writeBaseline = (manifest, sizes = {}) => {
      fs.rmSync(baselineFixture, { recursive: true, force: true });
      const v = (manifest && manifest.viewport) || VIEWPORT;
      for (const slug of (manifest && Array.isArray(manifest.slugs) ? manifest.slugs : slugs)) {
        const [w, h] = sizes[slug] || [v.width, v.height];
        write(path.join(baselineFixture, `${slug}.png`), pngHeader(w, h));
      }
      if (manifest !== undefined) write(path.join(baselineFixture, MANIFEST), JSON.stringify(manifest));
    };
    const good = { slugs, viewport: VIEWPORT, commit: 'abc1234' };
    writeBaseline(good);
    assert.deepStrictEqual(checkBaseline(baselineFixture).problems, []);
    writeBaseline(undefined);
    assert.match(checkBaseline(baselineFixture).problems.join(), /no manifest\.json/);
    write(path.join(baselineFixture, MANIFEST), '{not json');
    assert.match(checkBaseline(baselineFixture).problems.join(), /is not JSON/);
    for (const bad of [{ ...good, slugs: [] }, { ...good, slugs: [first, first] }, { ...good, slugs: ['../x'] },
                       { ...good, viewport: { width: 0, height: 900 } }, { slugs }]) {
      writeBaseline(bad);
      assert.match(checkBaseline(baselineFixture).problems.join(), /needs a list of unique route slugs/, JSON.stringify(bad));
    }
    ok('checkBaseline: no manifest, bad JSON, empty, duplicate or unsafe slugs, bad viewport → reported');
    writeBaseline(good);
    fs.rmSync(path.join(baselineFixture, `${first}.png`));
    assert.deepStrictEqual(checkBaseline(baselineFixture).problems, [`missing ${first}.png`]);
    writeBaseline(good);
    write(path.join(baselineFixture, 'unlisted.png'), pngHeader(VIEWPORT.width, VIEWPORT.height));
    assert.deepStrictEqual(checkBaseline(baselineFixture).problems, ['unexpected unlisted.png']);
    writeBaseline(good, { [first]: [1, 1] });
    assert.deepStrictEqual(checkBaseline(baselineFixture).problems, [`${first}.png is 1x1, expected ${viewport}`]);
    writeBaseline(good);
    write(path.join(baselineFixture, `${first}.png`), 'not a png');
    assert.match(checkBaseline(baselineFixture).problems.join(), /is not a PNG/);
    ok('checkBaseline: a missing, unlisted, wrong-sized or non-PNG image → reported');
    const small = { width: 1024, height: 768 };
    writeBaseline({ slugs: [...slugs.slice(1), 'retired'], viewport: small, commit: 'abc1234' });
    assert.deepStrictEqual(checkBaseline(baselineFixture).problems, []);
    assert.deepStrictEqual(baselineChanges(checkBaseline(baselineFixture).manifest),
                           { added: [first], removed: ['retired'], viewportChanged: true });
    assert.deepStrictEqual(baselineChanges(good), { added: [], removed: [], viewportChanged: false });
    ok('baselineChanges: added and removed routes and a changed viewport → found');

    // A baseline that disagrees with its manifest fails before capturing.
    writeBaseline(good);
    fs.rmSync(path.join(baselineFixture, `${first}.png`));
    const refused = path.join(tmp, 'refused');
    let r = run({ SITE_DIR: site, OUT_DIR: refused, MODE: 'compare', BASELINE_DIR: baselineFixture });
    assert.notStrictEqual(r.status, 0, r.stdout + r.stderr);
    assert.match(r.stderr, /baseline: missing/);
    assert.match(r.stderr, /disagrees with its own manifest/);
    assert.ok(!fs.existsSync(path.join(refused, 'screenshots')), 'nothing is captured against a bad baseline');
    ok(`compare against a baseline missing ${first}.png → exit ${r.status}, nothing captured`);

    // --render rewrites the report from saved results, without a browser.
    const saved = path.join(tmp, 'saved');
    write(path.join(saved, RESULTS), JSON.stringify({
      mode: 'compare', threshold: DIFF_THRESHOLD_PCT, viewport: VIEWPORT,
      baseline: { commit: 'abc1234', viewport: VIEWPORT, slugs, added: ['new-page'], removed: [], viewportChanged: false },
      rows: [{ slug: first, url: '/', status: 'ok', diffPct: 2 }, { slug: 'new-page', url: '/new/', status: 'new-route', diffPct: null }],
    }));
    r = spawnSync(process.execPath, [__filename, '--render', saved], {
      encoding: 'utf8', env: { ...inherited, IMAGE_BASE_URL: 'https://example.invalid/base/' },
    });
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    let text = fs.readFileSync(path.join(saved, REPORT), 'utf8');
    assert.ok(text.includes(`<img src="https://example.invalid/base/screenshots/${first}.png"`), text);
    assert.ok(text.includes('**Routes added**, not in the baseline yet: `new-page`.'), text);
    assert.ok(text.includes('Pages over the threshold: **1**.'), text);
    r = spawnSync(process.execPath, [__filename, '--render', saved], { encoding: 'utf8', env: inherited });
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    text = fs.readFileSync(path.join(saved, REPORT), 'utf8');
    assert.ok(!text.includes('<img'), text);
    assert.ok(text.includes('the images were not published for this run'), text);
    ok('--render: report from saved results, inline images only with IMAGE_BASE_URL');

    const server = await browserTools().serveSite(site);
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
    r = run({ SITE_DIR: site, OUT_DIR: full, MODE: 'capture' });
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    assert.deepStrictEqual(checkScreenshots(path.join(full, 'screenshots'), PAGES.map(p => p.slug), VIEWPORT, [MANIFEST]), []);
    const manifest = JSON.parse(fs.readFileSync(path.join(full, 'screenshots', MANIFEST), 'utf8'));
    assert.deepStrictEqual(manifest, { slugs: PAGES.map(p => p.slug), viewport: VIEWPORT, commit: 'self-test' });
    ok(`complete capture → exit 0, ${PAGES.length} PNGs at ${VIEWPORT.width}x${VIEWPORT.height} and ${MANIFEST}`);

    if (compare) {
      const baselineOf = (name, edit) => {
        const dir = path.join(tmp, name);
        fs.cpSync(path.join(full, 'screenshots'), dir, { recursive: true });
        const m = JSON.parse(fs.readFileSync(path.join(dir, MANIFEST), 'utf8'));
        edit(dir, m);
        fs.writeFileSync(path.join(dir, MANIFEST), JSON.stringify(m));
        return dir;
      };
      const compareWith = (name, baselineDir) => {
        const out = path.join(tmp, `compare-${name}`);
        const result = run({ SITE_DIR: site, OUT_DIR: out, MODE: 'compare', BASELINE_DIR: baselineDir });
        const saved = fs.existsSync(path.join(out, RESULTS)) ? JSON.parse(fs.readFileSync(path.join(out, RESULTS), 'utf8')) : null;
        return { result, saved, out };
      };

      let c = compareWith('same', path.join(full, 'screenshots'));
      assert.strictEqual(c.result.status, 0, c.result.stdout + c.result.stderr);
      assert.strictEqual(c.saved.rows.length, PAGES.length);
      for (const row of c.saved.rows) assert.deepStrictEqual([row.status, row.diffPct], ['ok', 0], row.slug);
      assert.deepStrictEqual(checkScreenshots(path.join(c.out, 'diffs'), slugs, VIEWPORT), []);
      ok(`compare a capture with itself → exit 0, ${PAGES.length} rows at 0.00%`);

      // An over-threshold diff is flagged and drawn, and still exits 0.
      c = compareWith('changed', baselineOf('baseline-changed', dir => {
        const { PNG } = require('pngjs');
        const black = new PNG({ width: VIEWPORT.width, height: VIEWPORT.height });
        for (let i = 3; i < black.data.length; i += 4) black.data[i] = 255;
        fs.writeFileSync(path.join(dir, `${first}.png`), PNG.sync.write(black));
      }));
      assert.strictEqual(c.result.status, 0, c.result.stdout + c.result.stderr);
      const changed = c.saved.rows.find(row => row.slug === first);
      assert.strictEqual(changed.status, 'ok');
      assert.ok(changed.diffPct > DIFF_THRESHOLD_PCT, String(changed.diffPct));
      assert.ok(fs.existsSync(path.join(c.out, 'diffs', `${first}.png`)));
      assert.match(fs.readFileSync(path.join(c.out, REPORT), 'utf8'), /Pages over the threshold: \*\*1\*\*\./);
      ok(`${first} against a black baseline → ${changed.diffPct.toFixed(2)}% flagged, exit 0`);

      const last = slugs[slugs.length - 1];
      c = compareWith('added', baselineOf('baseline-added', (dir, m) => {
        fs.rmSync(path.join(dir, `${last}.png`));
        m.slugs = m.slugs.filter(s => s !== last);
      }));
      assert.strictEqual(c.result.status, 0, c.result.stdout + c.result.stderr);
      assert.deepStrictEqual(c.saved.baseline.added, [last]);
      assert.strictEqual(c.saved.rows.find(row => row.slug === last).status, 'new-route');
      assert.match(fs.readFileSync(path.join(c.out, REPORT), 'utf8'), new RegExp(`Routes added.*\`${last}\``));
      ok(`a route the baseline lacks (${last}) → reported as new-route, exit 0`);

      c = compareWith('removed', baselineOf('baseline-removed', (dir, m) => {
        fs.copyFileSync(path.join(dir, `${first}.png`), path.join(dir, 'retired.png'));
        m.slugs.push('retired');
      }));
      assert.strictEqual(c.result.status, 0, c.result.stdout + c.result.stderr);
      assert.deepStrictEqual(c.saved.baseline.removed, ['retired']);
      assert.match(fs.readFileSync(path.join(c.out, REPORT), 'utf8'), /Routes removed.*`retired`/);
      ok('a baseline route no longer captured (retired) → reported, exit 0');

      c = compareWith('viewport', baselineOf('baseline-viewport', (dir, m) => {
        m.viewport = small;
        for (const slug of m.slugs) fs.writeFileSync(path.join(dir, `${slug}.png`), pngHeader(small.width, small.height));
      }));
      assert.strictEqual(c.result.status, 0, c.result.stdout + c.result.stderr);
      assert.ok(c.saved.baseline.viewportChanged);
      for (const row of c.saved.rows) assert.deepStrictEqual([row.status, row.diffPct], ['viewport-change', null], row.slug);
      assert.match(fs.readFileSync(path.join(c.out, REPORT), 'utf8'), /Viewport changed\*\* from 1024x768 to 1280x900/);
      ok('a changed viewport → reported, no pixel diffs, exit 0');

      c = compareWith('missing', baselineOf('baseline-missing', dir => fs.rmSync(path.join(dir, `${first}.png`))));
      assert.notStrictEqual(c.result.status, 0);
      assert.match(c.result.stderr, new RegExp(`baseline: missing ${first}\\.png`));
      ok(`a listed baseline image deleted (${first}) → exit ${c.result.status}`);
    }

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

module.exports = { PAGES, VIEWPORT, pngSize, checkScreenshots, checkBaseline, baselineChanges };

if (require.main === module) {
  const args = process.argv.slice(2);
  let run;
  if (args[0] === '--self-test' && args.length <= 2 && (args.length === 1 || args[1] === '--compare')) {
    run = selfTest(args[1] === '--compare').then(() => 0);
  } else if (args[0] === '--render' && args.length === 2) {
    run = Promise.resolve(render(args[1], process.env.IMAGE_BASE_URL));
  } else if (args.length === 0) {
    run = main(readConfig(process.env));
  } else {
    fail('usage: visual_diff.js [--self-test [--compare] | --render DIR]');
  }
  run.then(code => process.exit(code), e => { console.error(e); process.exit(1); });
}
