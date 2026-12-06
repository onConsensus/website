/* On Consensus — wide tables, code and equations in long-form pages.
 *
 * Each of these already scrolls inside its own box (`.table-scroll`, `pre`,
 * `.katex-display`), so the page never scrolls sideways. This script makes
 * that box usable only when it actually overflows (design handoff, task 3):
 *
 *   · it becomes a named, focusable region, so arrow keys scroll it;
 *   · a visible line above it says how to operate it;
 *   · code blocks get a "Wrap lines" switch (aria-pressed) as an alternative
 *     to scrolling.
 *
 * A box that fits gets none of this, so readers are not told to scroll
 * something that does not move, and keyboard users meet no empty tab stops.
 * Without JavaScript tables keep their static focusable region and code and
 * equations simply scroll.
 */
(function () {
  'use strict';

  var SCOPE = '.article__body, .paper__notes, .page-article__body';
  var regions = [];

  function kindOf(el) {
    if (el.classList.contains('table-scroll')) return 'table';
    if (el.classList.contains('katex-display')) return 'equation';
    return 'code';
  }

  function labelFor(el, kind) {
    if (kind === 'table') {
      var cap = el.querySelector('caption');
      var name = cap ? cap.textContent.replace(/\s+/g, ' ').trim() : '';
      return (name ? 'Table: ' + name : 'Table') + ', scrolls sideways';
    }
    if (kind === 'equation') return 'Equation, scrolls sideways';
    return 'Code, scrolls sideways';
  }

  function setup(el) {
    var kind = kindOf(el);
    // Code blocks may sit in Rouge's `.highlight` wrapper; the bar goes above it.
    var outer = kind === 'code' ? (el.closest('.highlight') || el) : el;
    if (outer.previousElementSibling && outer.previousElementSibling.classList.contains('overflow-bar')) return;

    var bar = document.createElement('div');
    bar.className = 'overflow-bar';
    bar.hidden = true;
    var hint = document.createElement('p');
    hint.className = 'overflow-bar__hint';
    hint.setAttribute('aria-hidden', 'true');
    hint.textContent = 'Wider than the column: swipe it, or select it and use ← →';
    bar.appendChild(hint);

    var wrapBtn = null;
    if (kind === 'code') {
      wrapBtn = document.createElement('button');
      wrapBtn.type = 'button';
      wrapBtn.className = 'overflow-bar__wrap';
      wrapBtn.setAttribute('aria-pressed', 'false');
      wrapBtn.textContent = 'Wrap lines';
      wrapBtn.addEventListener('click', function () {
        var on = !el.classList.contains('is-wrapped');
        el.classList.toggle('is-wrapped', on);
        wrapBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
        update(region);
      });
      bar.appendChild(wrapBtn);
    }
    outer.parentNode.insertBefore(bar, outer);

    var region = { el: el, kind: kind, bar: bar, hint: hint, wrapBtn: wrapBtn,
                   hadTabindex: el.hasAttribute('tabindex'),
                   tex: kind === 'equation' ? texOf(el) : '' };
    regions.push(region);
    update(region);
  }

  // Equations (design handoff, accessibility spec: "valid line breaks at
  // '='"). A display equation wider than the column is re-rendered from its
  // own TeX in KaTeX's inline mode with \displaystyle, which keeps display
  // sizes but lets the line wrap after relations (=, ≥, ≤) and binary
  // operators at the top level. KaTeX's MathML stays in the output for
  // assistive technology. When the column is wide enough again the original
  // display rendering returns. If one unbreakable piece is still too wide,
  // the box keeps scrolling with the usual hint.
  function texOf(el) {
    var ann = el.querySelector('annotation[encoding="application/x-tex"]');
    return ann ? ann.textContent : '';
  }

  function breakEquation(r) {
    var el = r.el;
    if (r.broken || !r.tex || !window.katex || typeof window.katex.render !== 'function') return;
    if (/\\tag\b|\\begin\{/.test(r.tex)) return; // aligned blocks and tags need display mode
    r.displayHtml = el.innerHTML;
    r.naturalWidth = el.scrollWidth;
    try {
      window.katex.render('\\displaystyle ' + r.tex, el, {
        displayMode: false, output: 'htmlAndMathml', throwOnError: true, strict: 'ignore'
      });
    } catch (_) {
      el.innerHTML = r.displayHtml;
      return;
    }
    r.broken = true;
    el.classList.add('is-broken');
  }

  function unbreakEquation(r) {
    if (!r.broken) return;
    r.el.innerHTML = r.displayHtml;
    r.el.classList.remove('is-broken');
    r.broken = false;
  }

  function update(r) {
    var el = r.el;
    if (r.kind === 'equation' && el.clientWidth > 0) {
      if (r.broken && r.naturalWidth <= el.clientWidth + 1) unbreakEquation(r);
      if (!r.broken && el.scrollWidth > el.clientWidth + 1) breakEquation(r);
    }
    var over = el.scrollWidth > el.clientWidth + 1;
    var wrapped = el.classList.contains('is-wrapped');
    el.classList.toggle('is-overflowing', over);
    if (over) {
      el.setAttribute('tabindex', '0');
      el.setAttribute('role', 'region');
      el.setAttribute('aria-label', labelFor(el, r.kind));
    } else {
      // A box that fits is not a stop in the tab order and needs no name.
      el.removeAttribute('tabindex');
      el.removeAttribute('role');
      el.removeAttribute('aria-label');
    }
    r.hint.hidden = !over;
    r.bar.hidden = !(over || wrapped);
  }

  function updateAll() {
    for (var i = 0; i < regions.length; i++) update(regions[i]);
  }

  function init() {
    var scopes = document.querySelectorAll(SCOPE);
    for (var s = 0; s < scopes.length; s++) {
      var found = scopes[s].querySelectorAll('.table-scroll, pre, .katex-display');
      for (var i = 0; i < found.length; i++) {
        // The citation block manages its own <pre> and copy controls.
        if (found[i].closest('.cite')) continue;
        if (found[i].tagName === 'PRE' && found[i].closest('.table-scroll')) continue;
        setup(found[i]);
      }
    }
    if (!regions.length) return;
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { updateAll(); });
      for (var j = 0; j < regions.length; j++) ro.observe(regions[j].el);
    }
    window.addEventListener('resize', updateAll);
    // Web fonts and KaTeX can change widths after first paint.
    window.addEventListener('load', updateAll);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(updateAll);
  }

  // js/math.js renders equations on DOMContentLoaded; let it finish first.
  function start() { setTimeout(init, 0); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
