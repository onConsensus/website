#!/usr/bin/env node
// check_mobile.js — phone layout acceptance checks against a built site.
//
//   JEKYLL_ENV=production bundle exec jekyll build
//   node tests/mobile/check_mobile.js                # serves _site/ itself
//   BASE_URL=http://127.0.0.1:4000 node tests/mobile/check_mobile.js
//
// With no BASE_URL the script serves _site/ on a loopback port, resolving
// extensionless URLs to `.html` the way GitHub Pages does. Set BASE_URL to
// test another server (`bundle exec jekyll serve`, a preview deploy).
//
// Needs Playwright (`require('playwright')`, falling back to
// `@playwright/test`) and its Chromium; see CONTRIBUTING.md for the pinned
// install. CHROMIUM_PATH launches an already-installed Chromium instead of
// Playwright's own download. Checks, on real routes:
//   1. No document-level horizontal overflow (scrollWidth ≤ clientWidth + 1)
//      at 320–1440px, including with the Menu open, search focused and
//      disclosures expanded.
//   2. Phone spec: 56px bar, 24px bar wordmark, 46px home wordmark, 29–33px
//      article title, 26px section heading, 21px card title and 18px deck,
//      18px body, 16px inputs, mono labels ≥ 11.5px, 44px primary controls,
//      20px gutters (16px below 360px).
//   3. Menu sheet: opens as a modal dialog, focus moves in, Tab stays in,
//      Escape closes, focus returns to Menu; closes past the breakpoint.
//   4. Search: native GET form; live results; desk/papers filters; empty
//      state; on a fresh /search/ and after Clear, filter counts match the
//      whole index (empty only where a category has no records) under the
//      browse prompt.
//   5. Desktop (≥ 768px): phone bar hidden, broadsheet masthead shown.
// Also: 200% default text size (CDP Page.setFontSizes), landscape phones and
// print emulation at A4 width.
// Exits non-zero on any failure.

const fs = require('fs');
const http = require('http');
const path = require('path');

let chromium;
try { ({ chromium } = require('playwright')); } catch (_) { ({ chromium } = require('@playwright/test')); }

const SITE = path.resolve(__dirname, '..', '..', '_site');
const MIME = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8', '.json': 'application/json',
  '.xml': 'application/xml', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
  '.gif': 'image/gif', '.ico': 'image/x-icon', '.woff2': 'font/woff2',
  '.woff': 'font/woff', '.mp3': 'audio/mpeg', '.pdf': 'application/pdf',
};

// Static server for _site/: `/a/` → a/index.html, `/a/b` → a/b.html (as on
// GitHub Pages), anything else → 404.html with status 404.
function serveSite(root) {
  if (!fs.existsSync(path.join(root, 'index.html'))) {
    throw new Error(`no built site at ${root}; run \`JEKYLL_ENV=production bundle exec jekyll build\` first, or set BASE_URL`);
  }
  const resolveFile = (urlPath) => {
    const fp = path.normalize(path.join(root, urlPath));
    if (fp !== root && !fp.startsWith(root + path.sep)) return null;
    for (const c of [fp, path.join(fp, 'index.html'), fp + '.html']) {
      if (fs.existsSync(c) && fs.statSync(c).isFile()) return c;
    }
    return null;
  };
  const server = http.createServer((req, res) => {
    let urlPath;
    try { urlPath = decodeURIComponent(new URL(req.url, 'http://x').pathname); } catch (_) { urlPath = '/'; }
    let fp = resolveFile(urlPath);
    let status = 200;
    if (!fp) { fp = path.join(root, '404.html'); status = 404; }
    res.writeHead(status, { 'content-type': MIME[path.extname(fp).toLowerCase()] || 'application/octet-stream' });
    fs.createReadStream(fp).pipe(res);
  });
  return new Promise((resolve, reject) => {
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

let BASE = (process.env.BASE_URL || '').replace(/\/+$/, '');
const ROUTES = [
  '/',
  '/feed/',
  '/feed/on-the-wire-april-twenty-ninth',
  '/feed/folding-schemes-without-romance',
  '/feed/why-consensus-can-be-safe-yet-stop',
  '/feed/making-reads-correct-in-a-replicated-system',
  '/feed/changing-membership-without-losing-agreement',
  '/feed/what-a-quorum-certificate-proves',
  '/feed/data-availability-and-light-clients',
  '/feed/transaction-ordering-mev-and-fairness',
  '/papers/practical-byzantine-fault-tolerance/',
  '/papers/',
  '/glossary/',
  '/glossary/finality/',
  '/lists/rollup-centric-ethereum-from-first-principles/',
  '/lists/consensus-in-operation/',
  '/sections/research/',
  '/search/?q=consensus',
  '/follow/',
  '/podcast/',
];
const WIDTHS = [320, 375, 390, 430, 768, 1024, 1152, 1440];

const failures = [];
let passes = 0;
function check(ok, msg) {
  if (ok) { passes++; } else { failures.push(msg); console.log('FAIL ' + msg); }
}

async function settle(page) {
  await page.evaluate(() => document.fonts && document.fonts.ready);
}

async function overflow(page) {
  return page.evaluate(() => {
    const de = document.documentElement;
    return { cw: de.clientWidth, sw: de.scrollWidth };
  });
}

async function px(page, selector, prop) {
  return page.$eval(selector, (el, p) => parseFloat(getComputedStyle(el)[p]), prop);
}

module.exports = {serveSite, chromium};
if (require.main === module) (async () => {
  let server = null;
  if (!BASE) {
    server = await serveSite(SITE);
    BASE = `http://127.0.0.1:${server.address().port}`;
  }
  console.log(`Checking ${BASE}${server ? ' (serving _site/)' : ''}`);
  const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});

  // 1. Overflow matrix ------------------------------------------------------
  await Promise.all(WIDTHS.map(async (w) => {
    const page = await browser.newPage({ viewport: { width: w, height: 844 } });
    for (const route of ROUTES) {
      await page.goto(BASE + route, { waitUntil: 'networkidle' });
      await settle(page);
      let o = await overflow(page);
      check(o.sw <= o.cw + 1, `overflow ${w}px ${route}: scrollWidth ${o.sw} > clientWidth ${o.cw}`);

      // Expanded disclosures (contents, trust notes, footnotes, citations).
      await page.evaluate(() => document.querySelectorAll('details').forEach((d) => { d.open = true; }));
      o = await overflow(page);
      check(o.sw <= o.cw + 1, `overflow ${w}px ${route} (details open): ${o.sw} > ${o.cw}`);
    }

    // Focused search: masthead input (desktop) or page input.
    await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
    const desktopInput = await page.$('#masthead-search-input');
    if (desktopInput && await desktopInput.isVisible()) {
      await desktopInput.focus();
      await desktopInput.type('consensus');
      const o = await overflow(page);
      check(o.sw <= o.cw + 1, `overflow ${w}px masthead search focused: ${o.sw} > ${o.cw}`);
    }
    await page.goto(BASE + '/search/?q=consensus', { waitUntil: 'networkidle' });
    await page.focus('#search-input');
    let o = await overflow(page);
    check(o.sw <= o.cw + 1, `overflow ${w}px /search/ focused: ${o.sw} > ${o.cw}`);

    if (w < 768) {
      await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
      await page.click('[data-menu-open]');
      o = await overflow(page);
      check(o.sw <= o.cw + 1, `overflow ${w}px menu open: ${o.sw} > ${o.cw}`);
      const sheet = await page.$eval('[data-site-menu]', (el) => {
        const r = el.getBoundingClientRect();
        return { w: r.width, h: r.height, right: r.right };
      });
      check(sheet.right <= w + 1 && Math.abs(sheet.w - w) <= 1, `${w}px menu sheet is full width (${sheet.w})`);
    }
    await page.close();
  }));

  // 1b. 200% default text size (as set in browser preferences), landscape
  //     phones, and print at A4 width ----------------------------------------
  for (const [w, h, scale] of [[320, 640, 2], [390, 844, 2], [844, 390, 1], [667, 375, 1]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    if (scale !== 1) {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.enable');
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: 16 * scale, fixed: 13 * scale } });
    }
    // The last eight overflowed at 200% text before #9's December 2026 sweep.
    for (const route of [...ROUTES, '/papers/in-search-of-an-understandable-consensus-algorithm/', '/verify/', '/print/',
      '/authors/', '/authors/r-okafor/disclosures/', '/guillaume-lauzier', '/methodology/exploratory/',
      '/feed/against-the-protocol-as-literature', '/no-such-page']) {
      await page.goto(BASE + route, { waitUntil: 'networkidle' });
      const o = await overflow(page);
      check(o.sw <= o.cw + 1, `overflow ${w}x${h} text ${scale * 100}% ${route}: ${o.sw} > ${o.cw}`);
    }
    if (w < 768) {
      await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
      await page.click('[data-menu-open]');
      const m = await page.evaluate(() => {
        const body = document.querySelector('.site-menu__body');
        const last = [...document.querySelectorAll('[data-site-menu] a')].pop();
        body.scrollTop = body.scrollHeight;
        const r = last.getBoundingClientRect();
        return { fits: document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1, lastVisible: r.bottom <= window.innerHeight && r.top >= 0 };
      });
      check(m.fits && m.lastVisible, `${w}x${h} text ${scale * 100}%: menu fits and its last link is reachable`);
    }
    await page.close();
  }
  {
    const page = await browser.newPage({ viewport: { width: 673, height: 900 } });
    await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
    await page.emulateMedia({ media: 'print' });
    const d = await page.evaluate(() => ['.masthead__bar', '.site-menu', '.masthead__wordmark'].map((s) => getComputedStyle(document.querySelector(s)).display));
    check(d[0] === 'none' && d[1] === 'none' && d[2] !== 'none', `print at A4 width keeps the broadsheet head (${d})`);
    await page.close();
  }

  // 2. Phone spec at 390 × 844 ---------------------------------------------
  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
    await settle(page);
    const bar = await page.$eval('.masthead__bar', (el) => el.getBoundingClientRect().height);
    check(Math.round(bar) === 56, `bar height 56px (got ${bar})`);
    check(await px(page, '.masthead', 'top') === 0 && await page.$eval('.masthead', (el) => getComputedStyle(el).position) === 'sticky', 'bar is sticky');
    check(await px(page, '.masthead__bar-wordmark', 'fontSize') === 24, 'bar wordmark 24px');
    check(await px(page, '.article__title', 'fontSize') === 29, 'long dispatch title 29px');
    check(await px(page, '.article__deck', 'fontSize') === 18, 'deck 18px');
    check(await page.$eval('.article__deck', (el) => getComputedStyle(el).fontStyle) === 'normal', 'upright deck');
    check(await px(page, '.article__body > p', 'fontSize') === 18, 'body 18px');
    const lh = await page.$eval('.article__body > p', (el) => parseFloat(getComputedStyle(el).lineHeight) / parseFloat(getComputedStyle(el).fontSize));
    check(Math.abs(lh - 1.65) < 0.01, `body line-height 1.65 (got ${lh.toFixed(3)})`);
    check(await px(page, '.article__body h2', 'fontSize') === 26, 'article section heading 26px');
    const gutter = await page.$eval('.article__title', (el) => el.getBoundingClientRect().left);
    check(Math.round(gutter) === 20, `gutter 20px at 390 (got ${gutter})`);

    // Opening viewport: title, deck and reading time fully above the fold.
    const fold = await page.evaluate(() => {
      const bottom = (s) => document.querySelector(s).getBoundingClientRect().bottom;
      const rt = [...document.querySelectorAll('.byline__group')].find((g) => /min read/.test(g.textContent));
      return { title: bottom('.article__title'), deck: bottom('.article__deck'), rt: rt.getBoundingClientRect().bottom };
    });
    check(fold.title < 844 && fold.deck < 844 && fold.rt < 844, `opening viewport shows title, deck and reading time (${JSON.stringify(fold)})`);

    // Contents start collapsed on phones.
    check(await page.$eval('.article-contents__details', (d) => !d.open), 'contents collapsed on phone');

    // Mono labels ≥ 11.5px.
    const small = await page.evaluate(() => {
      const mono = [...document.querySelectorAll('.masthead__bar *, .article__head *, .article-contents *, .continue *')]
        .filter((el) => el.offsetParent && /Plex Mono/.test(getComputedStyle(el).fontFamily) && el.childNodes.length && [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
      return mono.map((el) => [el.className || el.tagName, parseFloat(getComputedStyle(el).fontSize)]).filter(([, s]) => s < 11.5);
    });
    check(small.length === 0, `mono labels ≥ 11.5px (under: ${JSON.stringify(small.slice(0, 5))})`);

    // 44px primary controls.
    for (const sel of ['[data-menu-open]', '.masthead__bar-button--search', '.article-contents summary']) {
      const box = await page.$eval(sel, (el) => { const r = el.getBoundingClientRect(); return [r.width, r.height]; });
      check(box[0] >= 44 && box[1] >= 44, `${sel} ≥ 44px (${box.map(Math.round).join('×')})`);
    }

    await page.goto(BASE + '/', { waitUntil: 'networkidle' });
    await settle(page);
    check(await px(page, '.home__wordmark', 'fontSize') === 46, 'home wordmark 46px');
    check(await px(page, '.home__section-title', 'fontSize') === 26, 'home section heading 26px');
    check(await px(page, '.card-grid--latest .card__title', 'fontSize') === 21, 'card title 21px');
    check(await px(page, '.card--lead .card__deck', 'fontSize') === 18, 'lead deck 18px');
    check(await page.$$eval('.card-grid--latest .card__media', (els) => els.every((a) => a.tagName === 'A' && a.getAttribute('href'))), 'latest thumbnails are links');
    check(await page.$eval('.card--lead', (el) => !!el.querySelector('img')), 'lead story is illustrated');
    check(await page.$$eval('.learn-path', (els) => els.length) >= 2, 'Start learning paths rendered');
    {
      // The papers column shows starter guides and keeps the full list in a
      // closed disclosure, so the home page does not grow with the collection.
      const lib = await page.evaluate(() => {
        const col = document.querySelector('.learn-path--papers');
        if (!col) return null;
        const all = col.querySelector('.learn-path__all');
        const kind = col.querySelector('.learn-path__kind').textContent;
        const total = parseInt((kind.match(/(\d+) guides/) || [])[1], 10);
        const shown = col.querySelectorAll('.learn-path__items li').length;
        return { total, shown, hasAll: !!all, open: all ? all.open : null,
          listed: all ? all.querySelectorAll('dd a').length : 0 };
      });
      check(!!lib, 'Learning library papers column rendered');
      if (lib && lib.total > 8) {
        check(lib.shown > 0 && lib.shown <= 8, `papers column shows a short starter list (${lib.shown} of ${lib.total})`);
        check(lib.hasAll && lib.open === false, 'all guides sit in a closed disclosure');
        check(lib.listed === lib.total, `disclosure lists every guide (${lib.listed}/${lib.total})`);
        await page.click('.learn-path__all > summary');
        check(await page.$eval('.learn-path__all', (el) => el.open), 'All guides disclosure opens');
        await page.click('.learn-path__all > summary');
        // Clicking scrolled the page; the masthead checks below expect the top.
        await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
        await page.waitForTimeout(200);
      } else if (lib) {
        check(lib.shown === lib.total, 'small paper collections are listed in full');
      }
    }
    check(await page.$eval('[data-bar-wordmark]', (el) => getComputedStyle(el).visibility) === 'hidden', 'bar wordmark hidden while home wordmark visible');
    await page.evaluate(() => window.scrollTo(0, 900));
    await page.waitForTimeout(200);
    check(await page.$eval('[data-bar-wordmark]', (el) => getComputedStyle(el).visibility) === 'visible', 'bar wordmark revealed after scrolling');

    await page.goto(BASE + '/search/', { waitUntil: 'networkidle' });
    check(await px(page, '#search-input', 'fontSize') === 16, 'search input 16px');
    await page.close();

    const narrow = await browser.newPage({ viewport: { width: 320, height: 640 } });
    await narrow.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
    const g320 = await narrow.$eval('.article__title', (el) => el.getBoundingClientRect().left);
    check(Math.round(g320) === 16, `gutter 16px below 360 (got ${g320})`);
    await narrow.close();
  }

  // 3. Menu sheet behaviour -------------------------------------------------
  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'networkidle' });
    await page.focus('[data-menu-open]');
    await page.keyboard.press('Enter');
    check(await page.$eval('[data-site-menu]', (el) => el.classList.contains('is-open') && getComputedStyle(el).display !== 'none'), 'menu opens');
    check(await page.$eval('[data-menu-open]', (el) => el.getAttribute('aria-expanded')) === 'true', 'aria-expanded=true when open');
    check(await page.evaluate(() => document.activeElement.matches('[data-menu-close]')), 'focus moves to Close');
    check(await page.$eval('main', (el) => el.hasAttribute('inert')), 'page behind is inert');
    const labels = await page.$$eval('[data-site-menu] a, [data-site-menu] button, [data-site-menu] input', (els) => els.map((e) => e.textContent.trim() || e.value));
    for (const dest of ['Governance', 'Research', 'Development', 'Cryptography', 'Culture', 'Dispatches', 'Papers', 'Glossary', 'Discussions']) {
      check(labels.some((t) => t.startsWith(dest)), `menu links to ${dest}`);
    }
    check(await page.$eval('[data-site-menu] .site-menu__link[aria-current="page"]', (el) => /Dispatches/.test(el.textContent)), 'current desk marked');
    check(await page.$$eval('[data-site-menu] a', (els) => els.filter((a) => a.href === 'https://github.com/onConsensus/website/discussions').length) === 1, 'menu links to GitHub Discussions');
    check(await page.$eval('[data-theme-control]', (el) => !el.closest('[hidden]')), 'appearance controls shown with JS');
    // Tab containment: 60 presses never leave the sheet.
    let escaped = false;
    for (let i = 0; i < 60; i++) {
      await page.keyboard.press('Tab');
      if (!(await page.evaluate(() => !!document.activeElement.closest('[data-site-menu]')))) { escaped = true; break; }
    }
    check(!escaped, 'Tab stays inside the menu');
    await page.keyboard.press('Shift+Tab');
    check(await page.evaluate(() => !!document.activeElement.closest('[data-site-menu]')), 'Shift+Tab stays inside the menu');
    // Theme control applies and persists.
    await page.click('[data-theme-control] input[value="dark"]', { force: true });
    check(await page.evaluate(() => document.documentElement.dataset.theme === 'dark' && localStorage.getItem('oc-theme') === 'dark'), 'Dark theme applies and persists');
    await page.click('[data-theme-control] input[value="auto"]', { force: true });
    await page.keyboard.press('Escape');
    check(await page.$eval('[data-site-menu]', (el) => getComputedStyle(el).display === 'none'), 'Escape closes');
    check(await page.evaluate(() => document.activeElement.matches('[data-menu-open]')), 'focus returns to Menu');
    check(!(await page.$eval('main', (el) => el.hasAttribute('inert'))), 'inert removed after close');
    // Close at the breakpoint.
    await page.click('[data-menu-open]');
    await page.setViewportSize({ width: 1024, height: 800 });
    await page.waitForTimeout(100);
    check(!(await page.$eval('[data-site-menu]', (el) => el.classList.contains('is-open'))), 'menu closes when widened to desktop');
    await page.close();

    // Without JavaScript the sheet still opens via :target.
    const ctx = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } });
    const nojs = await ctx.newPage();
    await nojs.goto(BASE + '/feed/on-the-wire-april-twenty-ninth', { waitUntil: 'load' });
    await nojs.click('[data-menu-open]');
    check(await nojs.$eval('[data-site-menu]', (el) => getComputedStyle(el).display !== 'none'), 'menu opens without JS (:target)');
    await nojs.click('[data-menu-close]');
    check(await nojs.$eval('[data-site-menu]', (el) => getComputedStyle(el).display === 'none'), 'menu closes without JS');
    await ctx.close();
  }

  // Discussions in the desktop Library menu: one link named exactly
  // "Discussions", reached from the keyboard, on the front page and an
  // article. Adding it must not wrap the one-line section bar at 1280px+.
  for (const w of [768, 1024, 1280, 1440]) {
    const page = await browser.newPage({ viewport: { width: w, height: 800 } });
    for (const route of ['/', '/feed/what-a-quorum-certificate-proves']) {
      await page.goto(BASE + route, { waitUntil: 'networkidle' });
      const summary = page.locator('.masthead__library-summary');
      await summary.focus();
      await page.keyboard.press('Enter');
      const link = page.locator('.masthead__nav').getByRole('link', { name: 'Discussions', exact: true });
      const visible = (await link.count()) === 1 && (await link.isVisible());
      check(visible && (await link.getAttribute('href')) === 'https://github.com/onConsensus/website/discussions',
        `${w}px ${route}: Library menu opens from the keyboard with a Discussions link to GitHub Discussions`);
      if (w >= 1280) {
        const rows = await page.$$eval('.masthead__nav-list > li', (els) => new Set(els.map((e) => Math.round(e.getBoundingClientRect().top))).size);
        check(rows === 1, `${w}px ${route}: section bar stays on one line (${rows})`);
      }
    }
    await page.close();
  }

  // 4. Search ---------------------------------------------------------------
  // Browse state (fresh /search/, and again after Clear): every filter chip
  // counts the whole index, matching /search.json, and is marked empty only
  // when its category has no records; the browse prompt shows until a term
  // or filter is chosen.
  async function checkBrowseState(page, when) {
    await page.waitForFunction(() => /Indexed \d+/.test(document.getElementById('search-status').textContent));
    const expected = await page.evaluate(async () => {
      const records = await (await fetch('/search.json')).json();
      // The type switch counts articles, papers and glossary terms.
      const counts = { '': records.length };
      const kind = (r) => (r.type === 'paper' ? 'papers' : r.type === 'glossary' ? 'glossary' : 'articles');
      for (const r of records) counts[kind(r)] = (counts[kind(r)] || 0) + 1;
      return counts;
    });
    const chips = await page.$$eval('.search__chip', (els) => els.map((el) => ({
      value: el.querySelector('input').value,
      count: el.querySelector('[data-count]').textContent,
      empty: el.classList.contains('is-empty'),
    })));
    check(chips.length === 4, `${when}: four-way type switch present (${chips.length})`);
    check(await page.$eval('[data-search-desk]', (el) => el.hidden), `${when}: desk choice hidden outside Articles`);
    // The index must hold real records, and at least one category chip must
    // count some, or every comparison below would pass on zeros.
    const filed = chips.filter((c) => c.value && (expected[c.value] || 0) > 0).length;
    check(expected[''] > 0 && filed > 0,
      `${when}: index has records (${expected['']}) in at least one category (${filed})`);
    // Each chip shows its index count; only a category with no records may
    // be marked empty, so a desk with nothing filed yet still passes.
    for (const c of chips) {
      const want = expected[c.value] || 0;
      check(c.count === String(want) && c.empty === (want === 0),
        `${when}: chip "${c.value || 'all'}" counts ${want}${want ? '' : ' (is-empty)'} (shows ${c.count}${c.empty ? ', is-empty' : ''})`);
    }
    const state = await page.evaluate(() => ({
      hits: document.querySelectorAll('.search__hit').length,
      empty: !document.querySelector('[data-search-empty]').hidden,
      status: document.getElementById('search-status').textContent,
      checked: (document.querySelector('input[name="in"]:checked') || {}).value,
    }));
    check(state.hits === 0 && !state.empty && /Type to search/.test(state.status),
      `${when}: browse prompt, no results (${state.hits} hits, "${state.status}")`);
    check(!state.checked, `${when}: "All" filter selected (${state.checked})`);
  }

  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.goto(BASE + '/search/', { waitUntil: 'networkidle' });
    await checkBrowseState(page, 'fresh /search/');
    await page.close();
  }

  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.goto(BASE + '/search/?q=consensus', { waitUntil: 'networkidle' });
    const form = await page.$eval('[data-search-form]', (f) => [f.getAttribute('method'), f.getAttribute('action')]);
    check(form[0] === 'get' && form[1] === '/search/', `native GET /search/ form (${form})`);
    await page.waitForSelector('.search__hit');
    const all = await page.$$eval('.search__hit', (els) => els.length);
    check(all > 0, `results for "consensus" (${all})`);
    await page.click('.search__chip:has(input[value="papers"])');
    await page.waitForTimeout(150);
    const papers = await page.$$eval('.search__hit .search__hit-section', (els) => els.map((e) => e.textContent));
    check(papers.length > 0 && papers.every((t) => /paper/i.test(t)), `papers filter narrows results (${papers.length})`);
    check(/in=papers/.test(page.url()), 'filter reflected in URL');
    await page.fill('#search-input', 'zzzzqqq');
    await page.waitForTimeout(300);
    check(await page.$eval('[data-search-empty]', (el) => !el.hidden), 'empty state shown');
    await page.click('[data-search-clear]');
    await page.waitForTimeout(150);
    check(await page.$eval('#search-input', (el) => el.value === ''), 'Clear empties the query');
    check(!/[?&](q|in)=/.test(page.url()), `Clear drops q and in from the URL (${page.url()})`);
    await checkBrowseState(page, 'after Clear');
    await page.goto(BASE + '/search/?in=governance', { waitUntil: 'networkidle' });
    await page.waitForSelector('.search__hit');
    check(await page.$$eval('.search__hit-section', (els) => els.every((e) => e.textContent === 'Governance')), 'desk filter browses a desk');
    check(await page.$eval('input[name="in"][value="articles"]', (el) => el.checked) &&
      await page.$eval('[data-search-desk-select]', (el) => el.value === 'governance' && !el.closest('[hidden]')),
      'a desk link selects Articles and shows the desk choice');
    await page.goto(BASE + '/search/?q=consensus&in=papers', { waitUntil: 'networkidle' });
    await page.waitForSelector('.search__hit');
    await page.fill('#search-input', 'multisig');
    await page.waitForTimeout(300);
    const widen = await page.$eval('[data-search-widen-wrap]', (el) => !el.hidden);
    check(widen, 'no-results recovery offers all results when only the filter hides them');
    if (widen) {
      await page.click('[data-search-widen]');
      await page.waitForTimeout(150);
      check(await page.$$eval('.search__hit', (els) => els.length) > 0 && !/[?&]in=/.test(page.url()), 'Show all clears the filter');
    }
    await page.goto(BASE + '/search/?q=raft', { waitUntil: 'networkidle' });
    await page.waitForSelector('.search__hit-link');
    const firstHit = await page.locator('.search__hit-link').first().boundingBox();
    check(firstHit && firstHit.y + Math.min(firstHit.height, 80) <= 844, `first result starts in the opening phone viewport (y=${firstHit && Math.round(firstHit.y)})`);
    for (const [query, url] of [
      ['PBFT', '/papers/practical-byzantine-fault-tolerance/'],
      ['Raft', '/papers/in-search-of-an-understandable-consensus-algorithm/'],
      ['Merkle tree', '/glossary/merkle-tree/'],
      ['liveness', '/glossary/liveness/'],
    ]) {
      await page.goto(BASE + '/search/?q=' + encodeURIComponent(query));
      await page.waitForSelector('.search__hit-link');
      check(await page.locator('.search__hit-link').first().getAttribute('href') === url, query + ' finds the named resource first');
    }
    await page.goto(BASE + '/glossary/finality/');
    const forks = '/feed/postmortem-shadow-fork-of-march-third';
    await page.locator('.concept-readings a[href="' + forks + '"]').click();
    await page.waitForURL(BASE + forks, { waitUntil: "domcontentloaded" });
    check(await page.locator('.article__body a.reading-term[href="/glossary/finality/"]').count() === 1,
      'the Finality lesson links the first prose mention back to the term');

    // A term page carries the glossary's letter rail, with its own letter marked.
    await page.goto(BASE + '/glossary/finality/');
    const rail = page.locator('.glossary-index__az a');
    const letters = await rail.evaluateAll((links) => links.map((a) => ({
      href: a.getAttribute('href'), current: a.hasAttribute('aria-current'), top: a.getBoundingClientRect().top })));
    check(letters.filter((l) => l.current).map((l) => l.href).join() === '/glossary/#glossary-f', 'letter rail marks the term\'s own letter');
    check(letters[0].top === letters[1].top, 'letter rail starts on one line');
    await rail.first().click();
    await page.waitForURL(BASE + letters[0].href, { waitUntil: 'domcontentloaded' });
    const index = await page.evaluate((hrefs) => ({
      same: [...document.querySelectorAll('.glossary-index__az a')].map((a) => '/glossary/' + a.getAttribute('href')).join() === hrefs,
      resolved: hrefs.split(',').every((h) => document.getElementById(h.split('#')[1])),
    }), letters.map((l) => l.href).join());
    check(index.same && index.resolved, 'every letter on the rail resolves on the glossary index');

    // A row's reading time is the one its article states.
    await page.goto(BASE + '/feed/');
    const row = page.locator('.feed-archive__rows .card').first();
    const minutes = await row.locator('.card__time').textContent();
    await page.goto(BASE + await row.locator('.card__title a').getAttribute('href'));
    const stated = await page.locator('.byline__group[title^="Reading time"]').textContent();
    check(minutes.trim() === stated.trim(), `row reading time matches the article (${minutes.trim()} / ${stated.trim()})`);

    await page.close();
  }

  // Opening routes should be visible even when the page fits horizontally.
  for (const width of [390, 768, 1440]) {
    const height = width === 390 ? 844 : width === 768 ? 1024 : 900;
    const page = await browser.newPage({ viewport: { width, height } });
    await page.goto(BASE + '/');
    await settle(page);
    const entry = await page.locator('.start-here__title a').boundingBox();
    check(entry && entry.y >= 0 && entry.y + entry.height <= height, `visible learning entry at ${width}px`);
    const headlines = await page.locator('.home .card__title a').evaluateAll((links) => links.map((a) => a.href));
    check(new Set(headlines).size === headlines.length, 'each homepage story has one full card');
    if (width !== 768) {
      const headline = await page.locator('.card--lead .card__title').boundingBox();
      check(headline && headline.y + headline.height <= height, `lead headline in opening viewport at ${width}px`);
    }
    if (width >= 768) {
      const nav = await page.locator('.masthead__nav-list .masthead__nav-link').evaluateAll((links) =>
        links.every((a) => a.getBoundingClientRect().left >= 0 && a.getBoundingClientRect().right <= document.documentElement.clientWidth));
      check(nav, `all masthead links visible at ${width}px`);
    }
    await page.locator('.start-here__cta').click();
    const read = page.locator('.article__head .reading-action');
    if (width === 390) {
      const box = await read.boundingBox();
      check(box && box.y + box.height <= height, 'reading entry in the opening phone viewport');
    }
    await read.click();
    check(await page.evaluate(() => Boolean(document.getElementById(decodeURIComponent(location.hash.slice(1))))), 'reading entry jumps to the article body');
    await page.close();
  }

  // Long paper titles wrap within the reading measure and leave the guide reachable.
  for (const width of [768, 1024, 1440]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    for (const slug of [
      'bitcoin-a-peer-to-peer-electronic-cash-system',
      'paxos-made-simple',
      'in-search-of-an-understandable-consensus-algorithm',
      'practical-byzantine-fault-tolerance',
    ]) {
      await page.goto(BASE + '/papers/' + slug + '/', { waitUntil: 'networkidle' });
      await settle(page);
      const title = await page.locator('.paper__title').boundingBox();
      const dimensions = await overflow(page);
      check(title && title.x >= 0 && title.x + title.width <= width && dimensions.sw <= dimensions.cw + 1,
        `${slug}: paper heading fits at ${width}px`);
      if (width === 1440) {
        const entry = await page.locator('.paper__read-link').boundingBox();
        check(entry && entry.y >= 0 && entry.y + entry.height <= 900,
          `${slug}: original-paper entry in the opening desktop viewport`);
      }
    }
    await page.close();
  }

  // The sealed preview retains attribution without implying a readable body.
  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    for (const slug of ['coordination-disclosure-window', 'postmortem-shadow-fork-of-march-third']) {
      await page.goto(BASE + '/feed/' + slug, { waitUntil: 'networkidle' });
      const sealed = await page.locator('.embargo-seal').count() > 0;
      const readingTime = await page.locator('.byline [title="Reading time at 220 words/min"]').count();
      const wordCount = await page.locator('.byline [title="Word count"]').count();
      check(readingTime === (sealed ? 0 : 1) && wordCount === (sealed ? 0 : 1),
        `${slug}: reading metadata matches publication availability`);
      check(await page.locator('.byline__author').count() === 1 && await page.locator('.byline time').count() === 1,
        `${slug}: attribution and publication date remain available`);
    }
    await page.close();
  }

  // 5. Desktop keeps the broadsheet ------------------------------------------
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.goto(BASE + '/', { waitUntil: 'networkidle' });
    check(await page.$eval('.masthead__bar', (el) => getComputedStyle(el).display === 'none'), 'desktop: phone bar hidden');
    check(await page.$eval('.masthead__wordmark', (el) => getComputedStyle(el).display !== 'none'), 'desktop: broadsheet wordmark shown');
    check(await page.$eval('.home__masthead', (el) => getComputedStyle(el).display === 'none'), 'desktop: phone home masthead hidden');
    await page.keyboard.press('/');
    check(await page.evaluate(() => document.activeElement.id === 'masthead-search-input'), 'desktop: "/" focuses search');
    for (const slug of [
      'quiet-violence-of-emergency-multisigs',
      'on-the-wire-april-twenty-ninth',
      'prover-markets-against-themselves',
      'postmortem-shadow-fork-of-march-third',
      'folding-schemes-without-romance',
      'against-the-protocol-as-literature',
    ]) {
      await page.goto(BASE + '/feed/' + slug, { waitUntil: 'networkidle' });
      await settle(page);
      const entry = await page.locator('.article__head .reading-action').boundingBox();
      check(entry && entry.y >= 0 && entry.y + entry.height <= 900,
        `${slug}: reading entry in the opening desktop viewport`);
    }
    await page.close();
  }

  // Reading edition (#36). Capture optional matched frames for design review.
  const essay = '/feed/quiet-violence-of-emergency-multisigs';
  for (const width of [390, 768, 1440]) {
    const height = width === 390 ? 844 : width === 768 ? 1024 : 900;
    const page = await browser.newPage({ viewport: {width, height}, reducedMotion:'reduce' });
    async function go(route) { await page.goto(BASE + route); await settle(page); }
    async function capture(label) {
      if (!process.env.DESIGN_FRAMES) return;
      fs.mkdirSync(process.env.DESIGN_FRAMES,{recursive:true});
      await page.screenshot({path:path.join(process.env.DESIGN_FRAMES,label+'-'+width+'.png')});
    }
    const fits = async (selector, startOnly=false) => {
      const pos=await page.locator(selector).first().boundingBox();
      return pos && pos.y >= 0 && pos.y + (startOnly ? 32 : pos.height) <= height;
    };
    await go('/');
    check(await fits('.card--lead .card__title'), width+' lead title visible');
    check(await fits('.start-here__title'), width+' alternate reading visible');
    check(await page.locator('h1').count() === 1, width+' one home H1');
    console.log(width+' home title y='+Math.round((await page.locator('.card--lead .card__title').boundingBox()).y));
    await capture('home');
    await go(essay);
    check(await fits('.edition-review summary'),width+' review status visible');
    check(await fits('.article__body > p',true),width+' first line visible');
    console.log(width+' opening paragraph y='+Math.round((await page.locator('.article__body > p').first().boundingBox()).y));
    check(await page.locator('.research-revision').count()===1,width+' one revision notice');
    check(await page.locator('.story-opening > figure.article__hero').count()===1,width+' one illustration in the opening');
    check(await page.locator('.article__correction-notice a').getAttribute('href')==='#corrections-heading',width+' log linked');
    await capture('reader');
    const contents=page.locator('.article-contents').first();
    if(width===1440) check(await page.locator('.edition-reader > .article-contents').count()===1,'desktop contents in margin');
    else await contents.locator('summary').click();
    // Finish the native section jump before opening a contextual source;
    // the reader closes an existing source panel on hashchange.
    await Promise.all([
      page.evaluate(() => new Promise(resolve => window.addEventListener('hashchange', () => resolve(), {once:true}))),
      contents.locator('li a').first().click(),
    ]);
    const marker = page.locator('a.footnote').first();
    await marker.focus(); await page.keyboard.press('Enter');
    const note = page.locator('.edition-note aside');
    check(await note.isVisible() && await note.evaluate(e=>e===document.activeElement),width+' contextual source receives focus');
    check(await note.getByText('View in sources').getAttribute('href')===await marker.getAttribute('href'),width+' canonical source retained');
    check(await note.locator('[id]').count()===0,width+' no duplicate source ids');
    const size=await overflow(page);check(size.sw<=size.cw+1,width+' source fits');
    await capture('source');
    await note.getByRole('button',{name:'Back to the sentence'}).click();
    check(await marker.evaluate(e=>e===document.activeElement) && !await note.count(),width+' returns focus to sentence');
    await marker.press('Enter'); await page.keyboard.press('Escape');
    check(await marker.evaluate(e=>e===document.activeElement),width+' escape restores citation');
    check(await page.locator('.continue a[href*="in-search-of-an-understandable"]').count()>0,width+' next reading is an actual paper');
    check(await page.locator('a[href="/print/2026-04/"]').count()>0,width+' article links to the browser edition');
    await go('/search/?q=BN254&in=glossary');
    const term=page.locator('.search__hit-link').first();
    await term.waitFor();
    check((await term.getAttribute('href')).endsWith('/glossary/bn254/'),width+' glossary term resolved');
    await capture('search');
    await term.click();
    check(/BN254/i.test(await page.locator('h1').first().innerText()),width+' glossary destination');
    await page.goBack();
    await term.waitFor();
    check((await page.locator('#search-input').inputValue())==='BN254' && new URL(page.url()).searchParams.get('in')==='glossary',width+' Back retains query and filter');
    await go('/papers/paxos-made-simple/');
    const paper=page.locator('.paper__read-link');
    check(/^https?:/.test(await paper.getAttribute('href')),width+' original paper linked');
    check((await paper.boundingBox()).y < (await page.locator('.paper__notes').boundingBox()).y,width+' original precedes notes');
    await capture('paper');
    await go('/feed/');
    const publicRows=page.locator('.feed-archive__rows');
    check(await publicRows.locator('a').count()>0,width+' archive shows public rows');
    const currentArchivePage = page.locator('.pagination [aria-current="page"]');
    if (await currentArchivePage.count()) {
      check((await currentArchivePage.innerText()).trim() === '1',width+' archive root retains page one');
      const olderUrl = await page.locator('.pagination a[rel="next"]').getAttribute('href');
      const olderResponse = await page.request.get(BASE+olderUrl);
      check(olderResponse.ok() && /aria-current="page">2</.test(await olderResponse.text()),width+' older archive page has its own route');
    }

    const held=await page.locator('.feed-archive__held-item a').evaluateAll(links=>links.map(a=>a.pathname));
    const records=await (await page.request.get(BASE+'/search.json')).json();
    const publicLinks=await publicRows.locator('a').evaluateAll(links=>links.map(a=>a.pathname));
    check(!held.some(h=>publicLinks.includes(h)||records.some(r=>r.url===h)),width+' held entries separate from public rows and search');
    if(width===390) {
      for (const route of ['/verify/','/authors/k-arnaud/disclosures/','/authors/m-vellum/disclosures/','/authors/r-okafor/disclosures/',
        '/print/2026-03/','/print/2026-04/','/series/notes-on-rollup-centralization/','/corrections/','/podcast/','/contribute/']) {
        const response=await page.request.get(BASE+route);
        check(response.ok() && /<h1[ >]/i.test(await response.text()),'record route '+route);
      }
      const redirect=await (await page.request.get(BASE+'/submit/')).text();
      check(redirect.includes('/contribute/'),'submit redirects to contribution path');
    }
    await page.close();
  }
  // Deferred design items: reading-list read marks, grouped search,
  // the article Contents bar, equation line breaks, /follow/ and podcast.
  {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
    const list = '/lists/rollup-centric-ethereum-from-first-principles/';
    await page.goto(BASE + list, { waitUntil: 'networkidle' });
    await page.evaluate(() => localStorage.removeItem('oc-read'));
    await page.reload({ waitUntil: 'networkidle' });
    const marks = page.locator('[data-entry-mark]');
    check(await marks.count() > 0 && await marks.first().isVisible(), 'list: read-mark switches shown with JS');
    check(await page.locator('[data-next-kicker]').textContent() === 'Start here', 'list: Next up starts at entry 01');
    await marks.first().click();
    check(await marks.first().getAttribute('aria-pressed') === 'true', 'list: mark is a pressed toggle');
    check(/^1 of \d+ published entr/.test(await page.locator('[data-list-progress]').textContent()), 'list: progress counts the mark');
    const nextHref = await page.locator('[data-next-link]').getAttribute('href');
    const second = await page.locator('[data-entry]').nth(1).getAttribute('data-url');
    check(nextHref === second, `list: Next up moves to the first unread entry (${nextHref})`);
    await page.reload({ waitUntil: 'networkidle' });
    check(await marks.first().getAttribute('aria-pressed') === 'true', 'list: marks persist in this browser');
    await marks.first().click();
    check(await page.evaluate(() => localStorage.getItem('oc-read')) === null, 'list: unmarking everything clears storage');
    const heldTitles = await page.evaluate(() => document.querySelector('[data-reading-list]').textContent);
    // Held until its recorded lift time, listed after it.
    const embargoes = fs.readFileSync(path.resolve(__dirname, '..', '..', '_data', 'embargoes.yml'), 'utf8');
    const lift = Date.parse(embargoes.match(/^coordination-disclosure-window:\n(?: .*\n)*?  embargo_until: '([^']+)'/m)[1]);
    check(/Coordinated Disclosure Window/i.test(heldTitles) === (Date.now() >= lift), 'list: an embargoed entry is named only after its lift');

    await page.goto(BASE + '/search/?q=raft', { waitUntil: 'networkidle' });
    await page.waitForSelector('.search__group');
    const groups = await page.$$eval('.search__group-title', (els) => els.map((e) => e.textContent));
    check(/^Best matches/.test(groups[0] || ''), `search: best matches first (${groups[0]})`);
    check(groups.some((g) => /^Also discusses/.test(g)), 'search: a mentions group');
    check(await page.$$eval('.search__hit-snippet mark', (els) => els.every((m) => m.textContent.toLowerCase() === 'raft')), 'search: snippets mark whole-word matches');
    const more = page.locator('[data-search-more]');
    if (await more.count()) {
      check(await more.getAttribute('aria-expanded') === 'false' && await page.locator('#search-more').isHidden(), 'search: further matches start collapsed');
      await more.click();
      check(await more.getAttribute('aria-expanded') === 'true' && await page.locator('#search-more').isVisible(), 'search: further matches expand');
    }
    {
      // Every result must contain a word starting with the query. "draft"
      // in the AI-assistance notice is not a match for "raft".
      const stray = await page.evaluate(async () => {
        const docs = await (await fetch('/search.json')).json();
        const list = Array.isArray(docs) ? docs : (docs.docs || Object.values(docs));
        const byUrl = new Map(list.map((d) => [d.url, d]));
        const word = /(^|[^0-9a-zÀ-ɏ])raft/i;
        const urls = [...document.querySelectorAll('#search-results li a[href]')]
          .map((a) => new URL(a.href).pathname);
        return [...new Set(urls)].filter((u) => {
          const d = byUrl.get(u);
          return d && !word.test(JSON.stringify(d));
        });
      });
      check(stray.length === 0, `search: no "raft" result matches only inside another word (${stray.length}: ${stray.slice(0, 3).join(', ')})`);
    }

    await page.goto(BASE + '/feed/what-a-quorum-certificate-proves', { waitUntil: 'networkidle' });
    await page.evaluate(() => window.scrollTo(0, 3000));
    await page.waitForTimeout(200);
    const bar = await page.evaluate(() => {
      const n = document.querySelector('.article-contents.is-bar');
      const bar = document.querySelector('.masthead').getBoundingClientRect();
      return n && { top: Math.round(n.getBoundingClientRect().top), under: Math.round(bar.bottom), current: n.querySelector('.article-contents__current').textContent };
    });
    check(bar && Math.abs(bar.top - bar.under) <= 1 && bar.current.length > 0, `article: Contents bar sticks under the phone bar and names the section (${JSON.stringify(bar)})`);
    await page.click('.article-contents summary');
    const target = page.locator('.article-contents__list a').nth(2);
    const id = decodeURIComponent((await target.getAttribute('href')).slice(1));
    await target.click();
    await page.waitForTimeout(400);
    const landed = await page.evaluate((id) => {
      const h = document.getElementById(id);
      return { top: Math.round(h.getBoundingClientRect().top), below: Math.round(document.querySelector('.article-contents').getBoundingClientRect().bottom), focused: document.activeElement === h };
    }, id);
    check(landed.focused && landed.top >= landed.below && landed.top <= landed.below + 48, `article: a Contents jump lands below the bars with focus (${JSON.stringify(landed)})`);
    await page.click('.article-contents summary');
    await page.keyboard.press('Tab');
    await page.keyboard.press('Escape');
    check(await page.evaluate(() => !document.querySelector('.article-contents details').open &&
      document.activeElement === document.querySelector('.article-contents summary')), 'article: Escape closes Contents and returns focus');
    await page.close();
  }
  {
    const page = await browser.newPage({ viewport: { width: 320, height: 700 } });
    await page.goto(BASE + '/feed/what-a-quorum-certificate-proves', { waitUntil: 'networkidle' });
    await page.waitForTimeout(300);
    const eq = await page.evaluate(() => [...document.querySelectorAll('.article__body .katex-display')].map((e) => ({ broken: e.classList.contains('is-broken'), fits: e.scrollWidth <= e.clientWidth + 1, mathml: !!e.querySelector('math') })));
    check(eq.length > 0 && eq.every((e) => e.fits && e.mathml), `equations wrap at 320px and keep MathML (${JSON.stringify(eq)})`);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);
    check(await page.evaluate(() => !document.querySelector('.katex-display.is-broken')), 'equations return to one line when there is room');

    await page.goto(BASE + '/follow/', { waitUntil: 'networkidle' });
    const feeds = await page.$$eval('[data-copy]', (els) => els.map((b) => b.getAttribute('data-copy')));
    check(feeds.length >= 2 && feeds.every((u) => /\/feed\.(xml|json)$/.test(u)), `follow: copy buttons for the site-wide feeds (${feeds})`);
    for (const path of ['/feed.xml', '/feed.json', '/atom.xml']) {
      check((await page.request.get(BASE + path)).ok(), 'follow: ' + path + ' exists');
    }
    await page.goto(BASE + '/podcast/', { waitUntil: 'networkidle' });
    const pod = await page.evaluate(() => ({ empty: !!document.querySelector('.podcast-empty'), feeds: document.querySelectorAll('.podcast-feeds a').length }));
    check(pod.empty ? pod.feeds === 0 : pod.feeds > 0, `podcast: empty state or real feeds, never both (${JSON.stringify(pod)})`);
    check((await page.request.get(BASE + '/podcast.xml')).ok(), 'podcast: the subscribe-now feed exists');
    await page.close();
  }
  {
    const page = await browser.newPage({ javaScriptEnabled:false, viewport:{width:390,height:844}, reducedMotion:'reduce' });
    await page.goto(BASE+essay);
    const mark=page.locator('a.footnote').first();
    const dest=await mark.getAttribute('href');
    await mark.click();
    check(page.url().endsWith(dest),'no JS citation uses canonical anchor');
    check(await page.locator('.footnotes li:target').count()===1,'no JS source resolves');
    await page.close();
  }

  await browser.close();
  if (server) server.close();
  console.log(`\n${passes} passed, ${failures.length} failed`);
  process.exit(failures.length ? 1 : 0);
})().catch((err) => { console.error(err); process.exit(2); });
