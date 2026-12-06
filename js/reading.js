/* On Consensus — Reading Experience polish.
 *
 * Wires three orthogonal long-form features. None of them block initial
 * paint; the script is loaded with `defer` from `_includes/head.html` and
 * is post-pages-only.
 *
 *   1. Footnote rail.   Kramdown emits a `<div class="footnotes">` block at
 *      the foot of the article and `<sup class="footnote-ref">` markers
 *      inline. We:
 *        a. Clone every `<li>` from that block into the right-hand
 *           marginalia rail (`[data-footnotes-target]` inside
 *           `_includes/footnotes.html`).
 *        b. Wrap each original block in an open <details>. Inline sources
 *           remain available at every viewport, with or without a rail.
 *        c. Mount an IntersectionObserver on every footnote *reference* so
 *           the matching rail item is highlighted (`is-active`) as the
 *           reader scrolls past it. Citation links reopen collapsed notes
 *           before the browser follows their original fragment targets.
 *
 *   2. Glossary popovers.  Reads the `#glossary-data` JSON island injected
 *      by `_includes/glossary-data.html`. For every `<dfn data-term="…">`
 *      on the page, copies the matching definition onto a `data-definition`
 *      attribute and ensures the element is keyboard-focusable. The popover
 *      itself is CSS-only and lives in `_sass/_glossary.scss` — this script
 *      only hydrates the data.
 *
 *   3. Reading progress.  Modern browsers drive the bar via CSS
 *      `animation-timeline: scroll(root)` (see `_sass/_article.scss`), so
 *      the JS path is a *fallback* only. We sniff support via
 *      `CSS.supports('animation-timeline', 'scroll()')` and wire a
 *      requestAnimationFrame-throttled listener only when the browser
 *      cannot drive the bar itself. `prefers-reduced-motion` hides the bar
 *      in CSS — the JS bows out in that case too.
 *
 * No external dependencies. Vanilla JS. Safe to run on pages that lack any
 * of the three feature surfaces — each setup function early-returns when
 * its target nodes are missing.
 */
(function () {
  'use strict';

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }

  function init() {
    setupFootnotes();
    setupFootnoteNavigation();
    setupGlossary();
    setupReadingProgress();
  }

  // ---------------------------------------------------------------------------
  // Helpers.
  // ---------------------------------------------------------------------------

  function fragmentId(hash) {
    var id = String(hash || '').replace(/^#/, '');
    try { return decodeURIComponent(id); }
    catch (_) { return id; }
  }

  // ---------------------------------------------------------------------------
  // 1. Footnotes — clone into rail, wrap inline block in <details>, observe.
  // ---------------------------------------------------------------------------

  function setupFootnotes() {
    var articles = document.querySelectorAll('.article__body');
    var groups = [];

    for (var a = 0; a < articles.length; a++) {
      var article = articles[a];
      var frame = article.closest('.reading');
      var rail = frame && frame.querySelector('[data-footnotes-rail]');
      var target = rail && rail.querySelector('[data-footnotes-target]');
      var group = target && railGroup(target);
      var sources = article.querySelectorAll('.footnotes');

      for (var s = 0; s < sources.length; s++) {
        var source = sources[s];
        // Nested article bodies belong to their own iteration.
        if (source.closest('.article__body') !== article) continue;
        var sourceList = source.querySelector('ol');
        if (!sourceList || !sourceList.children.length) continue;

        if (group) {
          var items = sourceList.children;
          var number = parseInt(sourceList.getAttribute('start'), 10) || 1;
          for (var i = 0; i < items.length; i++) {
            if (items[i].hasAttribute('value')) number = items[i].value;
            var id = items[i].id;
            if (id && !group.items[id]) {
              var clone = items[i].cloneNode(true);
              clone.setAttribute('data-fn-for', id);
              clone.removeAttribute('id');
              // Preserve each body's numbering when lists share one rail.
              clone.setAttribute('value', number);
              // Footnotes can contain authored ids below the list item too.
              var descendants = clone.querySelectorAll('[id]');
              for (var d = 0; d < descendants.length; d++) {
                descendants[d].removeAttribute('id');
              }
              var revs = clone.querySelectorAll('.reversefootnote, [role="doc-backlink"]');
              for (var r = 0; r < revs.length; r++) revs[r].remove();
              target.appendChild(clone);
              group.items[id] = clone;
            }
            number++;
          }
          if (target.children.length) rail.removeAttribute('hidden');
        }

        var details = source.querySelector('details.footnotes-accordion');
        if (!details) {
          details = document.createElement('details');
          details.className = 'footnotes-accordion';
          var summary = document.createElement('summary');
          summary.textContent = 'Sources and notes (' + sourceList.children.length + ')';
          details.appendChild(summary);
          // Move the list so original reference/backlink ids remain intact.
          details.appendChild(sourceList);
          var existingHeading = source.querySelector(':scope > h2, :scope > h3, :scope > h4');
          if (existingHeading) existingHeading.remove();
          source.appendChild(details);
        }
        details.open = true;
      }

      if (group) {
        var refs = article.querySelectorAll('sup[id^="fnref"]');
        for (var f = 0; f < refs.length; f++) {
          if (refs[f].closest('.article__body') === article) group.refs.push(refs[f]);
        }
      }
    }

    for (var g = 0; g < groups.length; g++) observeFootnotes(groups[g]);

    function railGroup(target) {
      for (var g = 0; g < groups.length; g++) {
        if (groups[g].target === target) return groups[g];
      }
      var group = { target: target, refs: [], items: Object.create(null) };
      var existing = target.querySelectorAll('[data-fn-for]');
      for (var i = 0; i < existing.length; i++) {
        group.items[existing[i].getAttribute('data-fn-for')] = existing[i];
      }
      groups.push(group);
      return group;
    }
  }

  function observeFootnotes(group) {
    if (!('IntersectionObserver' in window) || !group.refs.length) return;
    var visible = [];

    var io = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        var ref = entries[i].target;
        var index = visible.indexOf(ref);
        if (entries[i].isIntersecting && index < 0) visible.push(ref);
        else if (!entries[i].isIntersecting && index >= 0) visible.splice(index, 1);
      }
      paintActive();
    }, {
      rootMargin: '-20% 0px -55% 0px',
      threshold: 0
    });

    for (var i = 0; i < group.refs.length; i++) io.observe(group.refs[i]);

    function paintActive() {
      var actives = group.target.querySelectorAll('li.is-active');
      for (var i = 0; i < actives.length; i++) actives[i].classList.remove('is-active');

      for (var j = 0; j < group.refs.length; j++) {
        if (visible.indexOf(group.refs[j]) < 0) continue;
        // Read the link, not the sup's id: repeated references have distinct
        // fnref ids but point to the same source note.
        var link = group.refs[j].querySelector('a[href^="#"]');
        var note = link && group.items[fragmentId(link.getAttribute('href'))];
        if (note) note.classList.add('is-active');
        break;
      }
    }
  }

  function setupFootnoteNavigation() {
    document.addEventListener('click', function (event) {
      var link = event.target.closest && event.target.closest(
        'a.footnote[href^="#"], a.reversefootnote[href^="#"], ' +
        'a[role="doc-noteref"][href^="#"], a[role="doc-backlink"][href^="#"]'
      );
      if (link) revealFootnote(link.getAttribute('href'));
      // Keep native fragment navigation and keyboard behavior.
    });

    function revealLocation() {
      var result = revealFootnote(window.location.hash);
      if (result && result.opened) result.target.scrollIntoView();
    }
    window.addEventListener('hashchange', revealLocation);
    revealLocation();
  }

  function revealFootnote(hash) {
    var target = document.getElementById(fragmentId(hash));
    if (!target || !(target.closest('.footnotes') || target.matches('sup[id^="fnref"]'))) {
      return null;
    }
    var parent = target.parentElement;
    var opened = false;
    while (parent) {
      if (parent.tagName === 'DETAILS' && !parent.open) {
        parent.open = true;
        opened = true;
      }
      parent = parent.parentElement;
    }
    return { target: target, opened: opened };
  }

  // ---------------------------------------------------------------------------
  // 2. Glossary — hydrate `<dfn data-term>` with definitions from the JSON
  //    island. The popover is CSS-only.
  // ---------------------------------------------------------------------------

  function setupGlossary() {
    var island = document.getElementById('glossary-data');
    if (!island) return;

    var data;
    try { data = JSON.parse(island.textContent || '{}'); }
    catch (_) { return; }
    if (!data || typeof data !== 'object') return;

    var dfns = document.querySelectorAll('dfn[data-term]');
    for (var i = 0; i < dfns.length; i++) {
      var dfn = dfns[i];
      var key = dfn.getAttribute('data-term');
      if (!key) continue;
      var entry = data[key];
      if (!entry || !entry.definition) continue;

      // Trim surrounding whitespace (YAML `>-` folded blocks leave a single
      // trailing newline that would break tight popover layouts).
      var definition = String(entry.definition).replace(/\s+/g, ' ').trim();
      dfn.setAttribute('data-definition', definition);

      // Keyboard accessibility — the CSS popover triggers on :focus, so the
      // element needs to be focusable.
      if (!dfn.hasAttribute('tabindex')) dfn.setAttribute('tabindex', '0');
      // Mark it semantically as a definition tooltip target.
      if (!dfn.hasAttribute('role')) dfn.setAttribute('role', 'note');
      if (!dfn.hasAttribute('aria-label')) {
        dfn.setAttribute('aria-label',
          (entry.display || dfn.textContent || key) + ': ' + definition);
      }
    }
  }

  // ---------------------------------------------------------------------------
  // 3. Reading progress — JS fallback for browsers without scroll-timeline.
  // ---------------------------------------------------------------------------

  function setupReadingProgress() {
    var bar = document.querySelector('.reading-progress__bar');
    if (!bar) return;

    // Modern browsers: CSS `animation-timeline: scroll(root)` drives the bar.
    var supportsScrollTL = !!(window.CSS && typeof CSS.supports === 'function' &&
      CSS.supports('animation-timeline', 'scroll()'));
    if (supportsScrollTL) return;

    // Reduced-motion: CSS already hides the bar; nothing to wire.
    if (window.matchMedia &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return;
    }

    var ticking = false;
    function update() {
      var doc = document.documentElement;
      var top = window.pageYOffset || doc.scrollTop || 0;
      var height = (doc.scrollHeight || 0) - (doc.clientHeight || 0);
      var pct = height > 0 ? Math.max(0, Math.min(100, (top / height) * 100)) : 0;
      bar.style.width = pct.toFixed(2) + '%';
      ticking = false;
    }
    function onScroll() {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(update);
    }
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    update();
  }
})();

// The static document owns placement. Only adjust the initial disclosure at each breakpoint.
(function () {
  var frame = document.querySelector('.edition-reader');
  if (!frame) return;
  var nav = frame.querySelector(':scope > .article-contents');
  if (nav) {
    var desktop = matchMedia('(min-width: 60em)');
    var details = nav.querySelector('details');
    function position() {
      if (!desktop.matches && nav.contains(document.activeElement)) return;
      details.open = desktop.matches;
    }
    desktop.addEventListener('change', position);
    position();

    // Below the rail breakpoint the contents become a sticky bar (design
    // handoff, Article board): the summary names the section in view, the
    // list opens beneath it, and Escape closes it and returns focus to the
    // summary. CSS applies the bar only under 60em; the class is inert above.
    var summary = details.querySelector('summary');
    var inView = null;
    if (summary) {
      var label = document.createElement('span');
      label.className = 'article-contents__label';
      while (summary.firstChild) label.appendChild(summary.firstChild);
      summary.appendChild(label);
      inView = document.createElement('span');
      inView.className = 'article-contents__current';
      // Visual only: the list marks the same section with aria-current.
      inView.setAttribute('aria-hidden', 'true');
      summary.appendChild(inView);
      nav.classList.add('is-bar');
      document.documentElement.classList.add('has-contents-bar');
      nav.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape' || desktop.matches || !details.open) return;
        event.preventDefault();
        details.open = false;
        summary.focus();
      });
    }

    var sections = Array.from(nav.querySelectorAll('a')).map(function (a) {
      return [a, document.getElementById(decodeURIComponent(a.hash.slice(1)))];
    });
    sections.forEach(function (pair) {
      pair[0].addEventListener('click', function (event) {
        if (!pair[1] || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        // Preserve the ordinary fragment and make the destination available to keyboard readers.
        if (!pair[1].hasAttribute('tabindex')) pair[1].tabIndex = -1;
        pair[1].focus({preventScroll: true});
        if (!desktop.matches) details.open = false;
      });
    });
    var pending = false;
    function locate() {
      pending = false;
      var current;
      sections.forEach(function (pair) {
        if (pair[1] && pair[1].getBoundingClientRect().top < 150) current = pair[0];
      });
      sections.forEach(function (pair) {
        if (pair[0] === current) pair[0].setAttribute('aria-current', 'location');
        else pair[0].removeAttribute('aria-current');
      });
      if (inView) inView.textContent = current ? current.textContent : '';
    }
    locate();
    window.addEventListener('scroll', function () {
      if (!pending) { pending = true; requestAnimationFrame(locate); }
    }, {passive: true});
  }

  // Enhance ordinary citation links with a contextual note. Modified clicks,
  // direct fragments and the authoritative list keep native link behaviour.
  var active, panel, origin;
  function close(restore) {
    if (!panel) return;
    panel.remove();
    active.removeAttribute('aria-expanded');
    if (restore) active.focus();
    panel = null;
  }
  frame.addEventListener('click', function (event) {
    var a = event.target.closest('a.footnote[href^="#"],a[role="doc-noteref"][href^="#"]');
    if (!a || event.defaultPrevented || event.button || event.ctrlKey || event.altKey || event.shiftKey || event.metaKey) return;
    var target = document.getElementById(decodeURIComponent(a.hash.slice(1)));
    var body = a.closest('.article__body');
    if (!target || !target.closest('.footnotes') || !body || a.closest('.edition-note')) return;
    event.preventDefault();
    if (active === a && panel) { close(true); return; }
    close(false);
    active = a;
    origin = a;
    while (origin.parentElement !== body) origin = origin.parentElement;
    var copy = target.cloneNode(true);
    copy.querySelectorAll('[id]').forEach(function (n) { n.removeAttribute('id'); });
    copy.querySelectorAll('.reversefootnote,[role="doc-backlink"]').forEach(function (n) { n.remove(); });
    panel = document.createElement('div');
    panel.className = 'edition-note';
    var note = document.createElement('aside');
    note.tabIndex = -1;
    var label = document.createElement('strong');
    label.textContent = 'Source ' + a.textContent;
    note.setAttribute('aria-label', label.textContent);
    var full = document.createElement('a');
    full.href = a.hash;
    full.textContent = 'View in sources';
    full.onclick = function () {
      var parent = target.closest('details');
      if (parent) parent.open = true;
    };
    var back = document.createElement('button');
    back.type = 'button';
    back.textContent = 'Back to the sentence';
    back.onclick = function () { close(true); };
    note.append(label, ...copy.childNodes, full, back);
    note.onkeydown = function (e) { if (e.key === 'Escape') close(true); };
    panel.append(note);
    origin.after(panel);
    a.setAttribute('aria-expanded','true');
    note.focus();
  });
  window.addEventListener('hashchange', function () { close(false); });
})();
