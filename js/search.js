/* On Consensus — client-side search.
 *
 * Two responsibilities:
 *
 * 1. Site-wide:  bind the `/` keyboard shortcut so it focuses the masthead
 *    search input (or, if we're already on /search/, the page input). Mirrors
 *    the GitHub / DuckDuckGo pattern. Skipped while another input/textarea/
 *    contenteditable is focused, while a modifier key is held, and inside
 *    composition events (so it never eats CJK IME input).
 *
 * 2. On /search/ only:  fetch /search.json once (articles, papers and
 *    glossary terms), build a Lunr index, and
 *    render results live as the user types (debounced). If the URL already
 *    carries `?q=…` (because the masthead form just submitted), pre-run that
 *    query so the page lands with results already on screen.
 *
 * No third-party network calls. Lunr is vendored under /js/vendor/.
 */
(function () {
  'use strict';

  // ---------------------------------------------------------------------------
  // 1. `/` keyboard shortcut — site-wide.
  // ---------------------------------------------------------------------------

  function isTypingTarget(el) {
    if (!el) return false;
    if (el.isContentEditable) return true;
    var tag = el.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
    return false;
  }

  var composing = false;
  document.addEventListener('compositionstart', function () { composing = true; });
  document.addEventListener('compositionend',   function () { composing = false; });

  document.addEventListener('keydown', function (e) {
    if (e.key !== '/') return;
    if (composing) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isTypingTarget(document.activeElement)) return;

    var target = document.querySelector('[data-search-input]');
    if (!target) return;
    e.preventDefault();
    target.focus();
    if (typeof target.select === 'function') target.select();
  });

  // ---------------------------------------------------------------------------
  // 2. /search/ page — Lunr index, filters and live results.
  //
  // States: loading index → ready (prompt) → results | no matches | error.
  // Filters are the native `in` radios of the GET form (empty, `articles`,
  // `papers` or `glossary`) plus a desk select that applies to articles only.
  // The combined filter is one value: a type, or a desk slug for "articles on
  // that desk". Each type shows how many of the current matches it holds;
  // with an empty query that is how many indexed records it holds.
  // The URL is kept in step (`?q=…&in=…`) with history.replaceState, and a
  // desk is written as `in=<desk>` so older desk links keep working.
  // ---------------------------------------------------------------------------

  var pageInput   = document.getElementById('search-input');
  var resultsEl   = document.getElementById('search-results');
  var statusEl    = document.getElementById('search-status');
  if (!pageInput || !resultsEl || !statusEl) return; // not on /search/

  var form        = pageInput.form;
  var clearBtn    = document.querySelector('[data-search-clear]');
  var emptyEl     = document.querySelector('[data-search-empty]');
  var filterEls   = form ? form.querySelectorAll('input[name="in"]') : [];
  var countEls    = document.querySelectorAll('[data-count]');
  var deskWrap    = document.querySelector('[data-search-desk]');
  var deskSel     = document.querySelector('[data-search-desk-select]');
  var shareWrap   = document.querySelector('[data-search-share]');
  var copyBtn     = document.querySelector('[data-search-copy]');
  var widenWrap   = document.querySelector('[data-search-widen-wrap]');
  var widenBtn    = document.querySelector('[data-search-widen]');
  var TYPES       = { '': 1, articles: 1, papers: 1, glossary: 1 };

  var script      = document.currentScript ||
                    document.querySelector('script[data-search-index]');
  var indexUrl    = (script && script.getAttribute('data-search-index')) || '/search.json';

  var idx         = null;   // built lunr index
  var docs        = null;   // raw records, keyed by url
  var order       = [];     // records in index order (newest articles first)
  var ready       = false;
  var failed      = false;

  function setStatus(text) {
    statusEl.textContent = text;
  }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function currentType() {
    for (var i = 0; i < filterEls.length; i++) {
      if (filterEls[i].checked) return filterEls[i].value;
    }
    return '';
  }

  function currentFilter() {
    var type = currentType();
    if (type === 'articles' && deskSel && deskSel.value) return deskSel.value;
    return type;
  }

  function isDesk(value) {
    if (!deskSel || !value || TYPES[value]) return false;
    for (var i = 0; i < deskSel.options.length; i++) {
      if (deskSel.options[i].value === value) return true;
    }
    return false;
  }

  function syncDesk() {
    if (deskWrap) deskWrap.hidden = currentType() !== 'articles';
  }

  function filterLabel(value) {
    if (isDesk(value)) {
      var opt = deskSel.querySelector('option[value="' + value + '"]');
      return opt ? (opt.getAttribute('data-desk-title') || opt.textContent) : value;
    }
    for (var i = 0; i < filterEls.length; i++) {
      if (filterEls[i].value === value) {
        var label = filterEls[i].closest('label');
        var text = label ? label.textContent.replace(/\d+/g, '') : value;
        return text.replace(/\s+/g, ' ').trim();
      }
    }
    return value;
  }

  function setFilter(value) {
    var desk = isDesk(value);
    var type = desk ? 'articles' : (TYPES[value] ? value : '');
    for (var i = 0; i < filterEls.length; i++) {
      filterEls[i].checked = filterEls[i].value === type;
    }
    if (deskSel) deskSel.value = desk ? value : '';
    syncDesk();
  }

  function typeOf(doc) {
    if (doc.type === 'paper') return 'papers';
    if (doc.type === 'glossary') return 'glossary';
    return 'articles';
  }

  function matchesFilter(doc, filter) {
    if (!filter) return true;
    if (TYPES[filter]) return typeOf(doc) === filter;
    return typeOf(doc) === 'articles' && doc.section_slug === filter;
  }

  function syncUrl(query, filter) {
    if (!window.history || !history.replaceState) return;
    var params = new URLSearchParams();
    if (query) params.set('q', query);
    if (filter) params.set('in', filter);
    var qs = params.toString();
    history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
  }

  function renderCounts(pool) {
    var counts = { '': pool.length };
    var desks = {};
    for (var i = 0; i < pool.length; i++) {
      var key = typeOf(pool[i]);
      counts[key] = (counts[key] || 0) + 1;
      if (key === 'articles' && pool[i].section_slug) {
        desks[pool[i].section_slug] = (desks[pool[i].section_slug] || 0) + 1;
      }
    }
    if (deskSel) {
      for (var d = 0; d < deskSel.options.length; d++) {
        var opt = deskSel.options[d];
        var title = opt.value ? (opt.getAttribute('data-desk-title') || opt.value) : 'All desks';
        var n = opt.value ? (desks[opt.value] || 0) : (counts.articles || 0);
        opt.textContent = ready ? title + ' (' + n + ')' : title;
      }
    }
    for (var j = 0; j < countEls.length; j++) {
      var key2 = countEls[j].getAttribute('data-count');
      var n = counts[key2] || 0;
      countEls[j].textContent = ready ? String(n) : '';
      var chip = countEls[j].closest('label');
      if (chip) chip.classList.toggle('is-empty', ready && n === 0);
    }
  }

  // The query as a whole word or phrase, case-insensitive: "raft" matches
  // "Raft" but not "draft". Letters and digits on either side end a match.
  function wordPattern(query) {
    var esc = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp('(^|[^0-9A-Za-z\u00C0-\u024F])(' + esc + ')(?![0-9A-Za-z\u00C0-\u024F])', 'gi');
  }

  // The query at the start of a word: "raft" matches "Raft" and "rafts"
  // but not "draft"; "Pax" still finds "Paxos" while the reader is typing.
  function wordStart(query) {
    var esc = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp('(^|[^0-9A-Za-z\u00C0-\u024F])' + esc, 'i');
  }

  function mentions(text, query) {
    if (!query || !text) return 0;
    var m = String(text).match(wordPattern(query));
    return m ? m.length : 0;
  }

  // Occurrences in a record's readable text (body, summary, section titles).
  function mentionCount(doc, query) {
    return mentions([doc.excerpt, doc.body,
                     (doc.sections || []).map(function (section) { return section.title; }).join(' ')].join(' '), query);
  }

  // A short passage around the first mention in the body, with the match
  // marked. Built from escaped pieces, so record text never becomes markup.
  function snippetHtml(doc, query) {
    var body = String(doc.body || '');
    var m = wordPattern(query).exec(body);
    if (!m) return '';
    var at = m.index + m[1].length;
    var from = Math.max(0, at - 80), to = Math.min(body.length, at + query.length + 120);
    var pre = body.slice(from, at), hit = body.slice(at, at + query.length), post = body.slice(at + query.length, to);
    if (from > 0) pre = '…' + pre.replace(/^\S*\s/, '');
    if (to < body.length) post = post.replace(/\s\S*$/, '') + '…';
    return escapeHtml(pre) + '<mark>' + escapeHtml(hit) + '</mark>' + escapeHtml(post);
  }

  function hitHtml(doc, query, opts) {
    opts = opts || {};
    var heading = opts.level || 'h2';
    var tagsHtml = '';
    if (doc.tags && doc.tags.length) {
      tagsHtml = '<ul class="search__hit-tags">';
      for (var t = 0; t < doc.tags.length; t++) {
        tagsHtml += '<li>#' + escapeHtml(doc.tags[t]) + '</li>';
      }
      tagsHtml += '</ul>';
    }
    var sectionLink = '';
    var phrase = query.toLowerCase();
    if (phrase && doc.sections) {
      var match = doc.sections.find(function (section) {
        return section.title.toLowerCase().includes(phrase);
      });
      if (match) {
        sectionLink = '<a class="search__section-link" href="' + escapeHtml(doc.url + '#' + encodeURIComponent(match.id)) + '">' +
          'Read section: ' + escapeHtml(match.title) + '</a>';
      }
    }
    var kind = doc.type === 'paper' ? 'Annotated paper' :
               doc.type === 'glossary' ? 'Glossary term' : doc.section;
    var byline = doc.type === 'paper' && doc.paper_authors ? doc.paper_authors : doc.author;
    return '<li class="search__hit' + (doc.thumbnail ? ' search__hit--thumb' : '') + '">' +
        '<a class="search__hit-link" href="' + escapeHtml(doc.url) + '">' +
          '<div class="search__hit-text">' +
            '<p class="search__hit-meta">' +
              (doc.label ? '<span>' + escapeHtml(doc.label) + '</span>' : '') +
              (kind ? '<span class="search__hit-section">' + escapeHtml(kind) + '</span>' : '') +
              (doc.date_long ? '<span>' + escapeHtml(doc.date_long) + '</span>' : '') +
              (byline ? '<span class="search__hit-author">' + escapeHtml(byline) + '</span>' : '') +
            '</p>' +
            '<' + heading + ' class="search__hit-title">' + escapeHtml(doc.title) + '</' + heading + '>' +
            (opts.snippet ? '<p class="search__hit-excerpt search__hit-snippet">' + opts.snippet + '</p>' :
             doc.excerpt ? '<p class="search__hit-excerpt">' + escapeHtml(doc.excerpt) + '</p>' : '') +
            (opts.mentions > 1 ? '<p class="search__hit-mentions">' + opts.mentions + ' mentions</p>' : '') +
            tagsHtml +
          '</div>' +
          (doc.thumbnail ? '<img class="search__hit-thumb" src="' + escapeHtml(doc.thumbnail) + '" alt="" loading="lazy" decoding="async" width="96" height="72">' : '') +
        '</a>' + sectionLink +
      '</li>';
  }

  function compactHtml(doc) {
    var kind = doc.type === 'paper' ? 'Annotated paper' :
               doc.type === 'glossary' ? 'Glossary term' : doc.section;
    return '<li class="search__hit search__hit--compact">' +
        '<a class="search__hit-link" href="' + escapeHtml(doc.url) + '">' + escapeHtml(doc.title) + '</a>' +
        (kind ? ' <span class="search__hit-section">' + escapeHtml(kind) + '</span>' : '') +
      '</li>';
  }

  // Design handoff (Search board): with a query, results come in three
  // groups. Best matches name the query in the title, label, aliases or
  // tags; "Also discusses" holds records whose text mentions it more than
  // once, shown with a marked passage; the rest (a single passing mention,
  // or a related term Lunr matched by stem or prefix) wait behind one
  // disclosure. When nothing names or discusses the query, every hit is
  // shown in one plain list rather than hidden.
  function groupHits(shown, query) {
    var groups = { best: [], mentions: [], more: [] };
    for (var i = 0; i < shown.length; i++) {
      var doc = shown[i];
      var names = [doc.title, doc.label].concat(doc.aliases || [], doc.tags || []);
      var named = names.some(function (name) { return mentions(name, query) > 0; });
      var count = mentionCount(doc, query);
      if (named) groups.best.push({ doc: doc, count: count });
      else if (count > 1) groups.mentions.push({ doc: doc, count: count });
      else groups.more.push({ doc: doc, count: count });
    }
    return groups;
  }

  function groupedHtml(shown, query) {
    var g = groupHits(shown, query);
    if (!g.best.length && !g.mentions.length) return null;
    var html = '';
    if (g.best.length) {
      html += '<section class="search__group" aria-labelledby="search-group-best">' +
        '<h2 class="search__group-title" id="search-group-best">Best matches <span class="search__group-note">· title, label or tag</span></h2>' +
        '<ol class="search__results-list">';
      g.best.forEach(function (r) { html += hitHtml(r.doc, query, { level: 'h3', mentions: r.count }); });
      html += '</ol></section>';
    }
    if (g.mentions.length) {
      html += '<section class="search__group" aria-labelledby="search-group-mentions">' +
        '<h2 class="search__group-title" id="search-group-mentions">Also discusses “' + escapeHtml(query) + '”</h2>' +
        '<ol class="search__results-list">';
      g.mentions.forEach(function (r) {
        html += hitHtml(r.doc, query, { level: 'h3', mentions: r.count, snippet: snippetHtml(r.doc, query) });
      });
      html += '</ol></section>';
    }
    if (g.more.length) {
      html += '<section class="search__group search__group--more">' +
        '<h2 class="search__group-title search__group-title--more">' +
          '<button class="search__more-toggle" type="button" aria-expanded="false" aria-controls="search-more" data-search-more>' +
            g.more.length + ' more: passing mentions or related terms<span class="search__more-mark" aria-hidden="true">+</span>' +
          '</button></h2>' +
        '<ul class="search__more-list" id="search-more" hidden>';
      g.more.forEach(function (r) { html += compactHtml(r.doc); });
      html += '</ul></section>';
    }
    return html;
  }

  function lunrSearch(query) {
    var hits = [];
    try {
      // Default Lunr query: OR across terms, title/tags weighted in the index.
      hits = idx.search(query);
    } catch (_) {
      hits = [];
    }
    if (!hits.length) {
      // Forgiving retry for partial words ("cons" → consensus) and bare
      // special characters that make Lunr's parser throw.
      try {
        var safe = query
          .replace(/[:~^*+\-]/g, ' ')
          .split(/\s+/)
          .filter(Boolean)
          .map(function (t) { return t + '*'; })
          .join(' ');
        hits = safe ? idx.search(safe) : [];
      } catch (__) {
        hits = [];
      }
    }
    // Exact matches first: a record whose title, tags or text has a word
    // starting with the query (case-insensitive) outranks a stemmed Lunr
    // hit, so "BN254" or "Paxos" lands on the term and the papers that name
    // it. Matching at a word start keeps "raft" from matching "draft" in
    // the AI-assistance notice that many records carry.
    var needle = wordStart(query);
    var titled = [], exactMatches = [], seen = Object.create(null);
    for (var k = 0; k < order.length; k++) {
      var d = order[k];
      if (needle.test(String(d.title || ''))) {
        titled.push(d);
      } else if (needle.test(haystack(d))) {
        exactMatches.push(d);
      }
    }
    var resolved = titled.concat(exactMatches);
    for (var r = 0; r < resolved.length; r++) seen[resolved[r].url] = true;
    for (var i = 0; i < hits.length; i++) {
      var doc = docs[hits[i].ref];
      if (doc && !seen[doc.url]) { resolved.push(doc); seen[doc.url] = true; }
    }
    // A named definition or algorithm should precede readings that mention it.
    var exact = query.toLowerCase();
    function named(doc) {
      return [doc.title, doc.label].concat(doc.aliases || []).some(function (name) {
        return name && name.toLowerCase() === exact;
      });
    }
    function priority(doc) {
      if (named(doc)) return 2;
      if (exact.includes(' ') && (doc.sections || []).some(function (section) {
        return section.title.toLowerCase().includes(exact);
      })) return 1;
      return 0;
    }
    // Stable sort keeps Lunr's relevance order within each priority.
    return resolved.sort(function (a, b) { return priority(b) - priority(a); });
  }

  function haystack(doc) {
    if (doc._hay == null) {
      doc._hay = [doc.title, (doc.tags || []).join(' '), doc.author,
                  doc.paper_authors, doc.excerpt, doc.body, doc.label,
                  (doc.aliases || []).join(' '), doc.keywords,
                  (doc.sections || []).map(function (section) { return section.title; }).join(' ')]
        .join(' ').toLowerCase();
    }
    return doc._hay;
  }

  function run() {
    var query = (pageInput.value || '').trim();
    syncDesk();
    var filter = currentFilter();
    if (clearBtn) clearBtn.hidden = !(query || filter);
    if (shareWrap) shareWrap.hidden = true;
    if (widenWrap) widenWrap.hidden = true;
    syncUrl(query, filter);

    if (failed) return;
    if (!ready) {
      setStatus('Loading the search index…');
      return;
    }

    // With no query the pool is the whole index: the filter counts say how
    // much each desk holds (never zero for a desk with records), and a
    // chosen filter browses everything in it. Results stay hidden until a
    // term or filter is chosen — see the browse prompt below.
    var pool = query ? lunrSearch(query) : order.slice();
    renderCounts(pool);

    var shown = [];
    for (var i = 0; i < pool.length; i++) {
      if (matchesFilter(pool[i], filter)) shown.push(pool[i]);
    }

    if (!query && !filter) {
      resultsEl.innerHTML = '';
      if (emptyEl) emptyEl.hidden = true;
      setStatus('Indexed ' + order.length + ' articles, papers and glossary terms. Type to search, or pick a filter to browse.');
      return;
    }

    var where = filter ? ' in ' + filterLabel(filter) : '';
    if (!shown.length) {
      resultsEl.innerHTML = '';
      if (emptyEl) emptyEl.hidden = false;
      // Recovery: when only the filter hides matches, offer them in one step.
      if (widenWrap && filter && pool.length) {
        widenWrap.hidden = false;
        if (widenBtn) widenBtn.textContent = 'Show all ' + pool.length + ' result' + (pool.length === 1 ? '' : 's') + ' for “' + query + '”';
      }
      setStatus(query
        ? 'No matches for “' + query + '”' + where + (filter && pool.length ? ' — ' + pool.length + ' in other filters.' : '.')
        : 'Nothing filed' + where + ' yet.');
      return;
    }

    if (emptyEl) emptyEl.hidden = true;
    var html = query ? groupedHtml(shown, query) : null;
    if (html === null) {
      html = '<ol class="search__results-list">';
      for (var j = 0; j < shown.length; j++) html += hitHtml(shown[j], query);
      html += '</ol>';
    }
    resultsEl.innerHTML = html;
    if (shareWrap) shareWrap.hidden = false;
    if (copyBtn) copyBtn.textContent = 'Copy link to these results';
    setStatus(shown.length + ' result' + (shown.length === 1 ? '' : 's') +
              (query ? ' for “' + query + '”' : '') + where + '.');
  }

  function debounce(fn, wait) {
    var t = null;
    return function () {
      var ctx = this, args = arguments;
      if (t) clearTimeout(t);
      t = setTimeout(function () { t = null; fn.apply(ctx, args); }, wait);
    };
  }

  function buildIndex(records) {
    docs = Object.create(null);
    order = [];

    idx = lunr(function () {
      this.ref('url');
      this.field('title',   { boost: 10 });
      this.field('tags',    { boost: 5  });
      this.field('section', { boost: 3  });
      this.field('author',  { boost: 2  });
      this.field('names', { boost: 10 });
      this.field('headings', { boost: 4 });
      this.field('keywords', { boost: 3 });
      this.field('excerpt');
      this.field('body');
      // Keep the original casing/diacritics in the documents we hand back to
      // the renderer — Lunr only sees the tokenised form.
      this.metadataWhitelist = [];

      for (var i = 0; i < records.length; i++) {
        var r = records[i];
        if (!r || !r.url) continue;
        docs[r.url] = r;
        order.push(r);
        this.add({
          url:     r.url,
          title:   r.title   || '',
          tags:    (r.tags   || []).join(' '),
          section: r.section || '',
          author:  [r.author || '', r.paper_authors || ''].join(' '),
          names:   [r.label || ''].concat(r.aliases || []).join(' '),
          headings: (r.sections || []).map(function (section) { return section.title; }).join(' '),
          keywords: r.keywords || '',
          excerpt: r.excerpt || '',
          body:    r.body    || ''
        });
      }
    });
  }

  function readParams() {
    try {
      var params = new URLSearchParams(window.location.search);
      var filter = params.get('in') || '';
      // A no-JS submit sends `in=articles&desk=<slug>`; fold it into one value.
      if (filter === 'articles' && params.get('desk')) filter = params.get('desk');
      return { q: params.get('q') || '', filter: filter };
    } catch (_) {
      return { q: '', filter: '' };
    }
  }

  function toggleMore(e) {
    var btn = e.target.closest && e.target.closest('[data-search-more]');
    if (!btn) return;
    var list = document.getElementById(btn.getAttribute('aria-controls'));
    var open = btn.getAttribute('aria-expanded') !== 'true';
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    var mark = btn.querySelector('.search__more-mark');
    if (mark) mark.textContent = open ? '−' : '+';
    if (list) list.hidden = !open;
  }

  function bootstrap() {
    if (resultsEl) resultsEl.addEventListener('click', toggleMore);
    var initial = readParams();
    if (initial.q) pageInput.value = initial.q;
    if (initial.filter) setFilter(initial.filter);

    // Arriving with a query on a phone: show the results rather than raising
    // the keyboard over them.
    if ((initial.q || initial.filter) && window.matchMedia &&
        matchMedia('(max-width: 47.99em)').matches &&
        document.activeElement === pageInput) {
      pageInput.blur();
    }

    pageInput.addEventListener('input', debounce(run, 120));

    for (var i = 0; i < filterEls.length; i++) {
      filterEls[i].addEventListener('change', function () {
        if (deskSel && currentType() !== 'articles') deskSel.value = '';
        run();
      });
    }
    if (deskSel) deskSel.addEventListener('change', run);

    if (widenBtn) {
      widenBtn.addEventListener('click', function () {
        setFilter('');
        run();
        var first = resultsEl.querySelector('.search__hit-link');
        if (first) first.focus();
      });
    }

    if (copyBtn) {
      copyBtn.addEventListener('click', function () {
        var url = window.location.href;
        var done = function () { copyBtn.textContent = 'Link copied'; };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(done, function () { window.prompt('Copy this link:', url); });
        } else {
          window.prompt('Copy this link:', url);
        }
      });
    }

    // Submitting the form on the search page itself shouldn't reload — we are
    // already here, just run the query (and drop the phone keyboard).
    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        run();
        if (window.matchMedia && matchMedia('(max-width: 47.99em)').matches) pageInput.blur();
      });
    }

    if (clearBtn) {
      clearBtn.addEventListener('click', function () {
        pageInput.value = '';
        setFilter('');
        run();
        pageInput.focus();
      });
    }

    setStatus('Loading the search index…');
    run();
    fetch(indexUrl, { credentials: 'omit' })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (records) {
        buildIndex(records);
        ready = true;
        run();
      })
      .catch(function (err) {
        failed = true;
        setStatus('Search could not load its index (' + err.message + '). ' +
                  'Browse the desks below, or try again later.');
        if (emptyEl) emptyEl.hidden = false;
      });
  }

  if (typeof lunr === 'undefined') {
    // Lunr loads via a separate <script defer>. With both scripts deferred and
    // Lunr listed first, it should be defined by the time we run, but guard
    // against load order changes anyway.
    setStatus('Loading search engine…');
    var wait = setInterval(function () {
      if (typeof lunr !== 'undefined') {
        clearInterval(wait);
        bootstrap();
      }
    }, 50);
    setTimeout(function () {
      if (typeof lunr === 'undefined') {
        clearInterval(wait);
        failed = true;
        setStatus('Search engine failed to load. Browse the desks below instead.');
        if (emptyEl) emptyEl.hidden = false;
      }
    }, 5000);
  } else {
    bootstrap();
  }
})();
