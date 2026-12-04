#!/usr/bin/env node
// check_mobile.js — phone layout acceptance checks against a running build.
//
//   bundle exec jekyll serve            # or any server for _site/
//   BASE_URL=http://127.0.0.1:4000 node tests/mobile/check_mobile.js
//
// Needs Playwright's Chromium (`require('playwright')`, falling back to
// `@playwright/test`). Checks, on real routes:
//   1. No document-level horizontal overflow (scrollWidth ≤ clientWidth + 1)
//      at 320–1440px, including with the Menu open, search focused and
//      disclosures expanded.
//   2. Phone spec: 56px bar, 24px bar wordmark, 46px home wordmark, 36px
//      article title, 26px section heading, 21px card title and deck,
//      18px body, 16px inputs, mono labels ≥ 11.5px, 44px primary controls,
//      20px gutters (16px below 360px).
//   3. Menu sheet: opens as a modal dialog, focus moves in, Tab stays in,
//      Escape closes, focus returns to Menu; closes past the breakpoint.
//   4. Search: native GET form; live results; desk/papers filters; empty
//      state.
//   5. Desktop (≥ 768px): phone bar hidden, broadsheet masthead shown.
// Also: 200% default text size (CDP Page.setFontSizes), landscape phones and
// print emulation at A4 width.
// Exits non-zero on any failure.

let chromium;
try { ({ chromium } = require('playwright')); } catch (_) { ({ chromium } = require('@playwright/test')); }

const BASE = (process.env.BASE_URL || 'http://127.0.0.1:4000').replace(/\/+$/, '');
const ROUTES = [
  '/',
  '/feed/',
  '/feed/on-the-wire-april-twenty-ninth',
  '/feed/folding-schemes-without-romance',
  '/papers/practical-byzantine-fault-tolerance/',
  '/papers/',
  '/glossary/',
  '/glossary/finality/',
  '/lists/rollup-centric-ethereum-from-first-principles/',
  '/sections/research/',
  '/search/?q=consensus',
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

(async () => {
  const browser = await chromium.launch();

  // 1. Overflow matrix ------------------------------------------------------
  for (const w of WIDTHS) {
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
  }

  // 1b. 200% default text size (as set in browser preferences), landscape
  //     phones, and print at A4 width ----------------------------------------
  for (const [w, h, scale] of [[320, 640, 2], [390, 844, 2], [844, 390, 1], [667, 375, 1]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    if (scale !== 1) {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.enable');
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: 16 * scale, fixed: 13 * scale } });
    }
    for (const route of ROUTES) {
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
    check(await px(page, '.article__title', 'fontSize') === 36, 'article title 36px');
    check(await px(page, '.article__deck', 'fontSize') === 21, 'deck 21px');
    check(await page.$eval('.article__deck', (el) => getComputedStyle(el).fontStyle) === 'italic', 'deck italic');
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
    check(await px(page, '.card--lead .card__deck', 'fontSize') === 21, 'lead deck 21px');
    check(await page.$$eval('.card-grid--latest .card__media', (els) => els.every((a) => a.tagName === 'A' && a.getAttribute('href'))), 'latest thumbnails are links');
    check(await page.$eval('.card--lead', (el) => !!el.querySelector('img')), 'lead story is illustrated');
    check(await page.$$eval('.learn-path', (els) => els.length) >= 2, 'Start learning paths rendered');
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
    for (const dest of ['Governance', 'Research', 'Development', 'Cryptography', 'Culture', 'Dispatches', 'Papers', 'Glossary']) {
      check(labels.some((t) => t.startsWith(dest)), `menu links to ${dest}`);
    }
    check(await page.$eval('[data-site-menu] .site-menu__link[aria-current="page"]', (el) => /Dispatches/.test(el.textContent)), 'current desk marked');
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

  // 4. Search ---------------------------------------------------------------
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
    await page.goto(BASE + '/search/?in=governance', { waitUntil: 'networkidle' });
    await page.waitForSelector('.search__hit');
    check(await page.$$eval('.search__hit-section', (els) => els.every((e) => e.textContent === 'Governance')), 'desk filter browses a desk');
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
    await page.close();
  }

  await browser.close();
  console.log(`\n${passes} passed, ${failures.length} failed`);
  process.exit(failures.length ? 1 : 0);
})().catch((err) => { console.error(err); process.exit(2); });
