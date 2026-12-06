/* On Consensus — reading-list read marks and the Next up card.
 *
 * Design handoff (List board): each public entry gets a "Mark as read"
 * switch (aria-pressed), the list shows how many published entries are
 * read (role=status), and the Next up card moves to the first unread entry.
 *
 * Marks live in this browser's localStorage under one key, keyed by post
 * slug, so an article read through one list is marked in every list. No
 * request is made and nothing leaves the browser. Without JavaScript, or
 * when storage is blocked, the page keeps its static "Start here" card and
 * the switches stay hidden.
 *
 * Held (embargoed) entries are never in the DOM, so they cannot be marked
 * or offered as "next"; the server-rendered note counts them.
 */
(function () {
  'use strict';

  var KEY = 'oc-read';
  var root = document.querySelector('[data-reading-list]');
  if (!root) return;

  function load() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || '{}');
      return v && typeof v === 'object' ? v : {};
    } catch (_) { return null; }
  }

  function save(marks) {
    try {
      var keys = Object.keys(marks);
      if (keys.length) localStorage.setItem(KEY, JSON.stringify(marks));
      else localStorage.removeItem(KEY);
      return true;
    } catch (_) { return false; }
  }

  var marks = load();
  // Storage blocked (private mode, policy): keep the static page.
  if (marks === null) return;

  var entries = Array.prototype.slice.call(root.querySelectorAll('[data-entry]'));
  if (!entries.length) return;

  var progress = root.querySelector('[data-list-progress]');
  var privacy = root.querySelector('[data-list-privacy]');
  var next = root.querySelector('[data-list-next]');
  var heldNote = root.querySelector('.reading-list__held');
  var heldCount = heldNote ? parseInt(heldNote.textContent, 10) || 0 : 0;

  function setText(sel, text) {
    if (!next) return;
    var nodes = next.querySelectorAll(sel);
    for (var i = 0; i < nodes.length; i++) nodes[i].textContent = text;
  }

  function render() {
    var read = 0, nextEntry = null;
    entries.forEach(function (li) {
      var done = !!marks[li.getAttribute('data-slug')];
      if (done) read++;
      else if (!nextEntry) nextEntry = li;
    });

    entries.forEach(function (li) {
      var done = !!marks[li.getAttribute('data-slug')];
      var isNext = li === nextEntry;
      var state = li.querySelector('[data-entry-state]');
      var btn = li.querySelector('[data-entry-mark]');
      li.classList.toggle('is-read', done);
      li.classList.toggle('is-next', isNext);
      if (state) {
        state.textContent = done ? 'Read ✓' : isNext ? 'Next' : 'Not started';
        state.hidden = false;
      }
      if (btn) {
        btn.setAttribute('aria-pressed', done ? 'true' : 'false');
        btn.hidden = false;
      }
    });

    if (progress) {
      var text = read + ' of ' + entries.length + ' published entr' + (entries.length === 1 ? 'y' : 'ies') + ' read';
      if (heldCount) text += ' · ' + heldCount + ' held';
      // The first count is written before the region is shown, so only
      // later changes (a reader's own clicks) are announced.
      if (progress.textContent !== text) progress.textContent = text;
      progress.hidden = false;
    }
    if (privacy) privacy.hidden = false;

    if (!next) return;
    var entryBox = next.querySelector('[data-next-entry]');
    var done = next.querySelector('[data-next-done]');
    if (!nextEntry) {
      setText('[data-next-kicker]', 'You have read every published entry');
      if (entryBox) entryBox.hidden = true;
      if (done) done.hidden = false;
      return;
    }
    if (entryBox) entryBox.hidden = false;
    if (done) done.hidden = true;
    setText('[data-next-kicker]', read ? 'Continue · next unread entry' : 'Start here');
    setText('[data-next-num]', nextEntry.getAttribute('data-num'));
    setText('[data-next-title]', nextEntry.getAttribute('data-title'));
    setText('[data-next-min]', nextEntry.getAttribute('data-min'));
    setText('[data-next-meta]', nextEntry.getAttribute('data-desk') + ' desk · ' + nextEntry.getAttribute('data-date'));
    var note = next.querySelector('[data-next-note]');
    if (note) {
      note.textContent = nextEntry.getAttribute('data-note') || '';
      note.hidden = !note.textContent;
    }
    var link = next.querySelector('[data-next-link]');
    if (link) link.setAttribute('href', nextEntry.getAttribute('data-url'));
  }

  entries.forEach(function (li) {
    var btn = li.querySelector('[data-entry-mark]');
    if (!btn) return;
    btn.addEventListener('click', function () {
      var slug = li.getAttribute('data-slug');
      var fresh = load() || {};
      if (fresh[slug]) delete fresh[slug];
      else fresh[slug] = 1;
      if (!save(fresh)) return;
      marks = fresh;
      render();
    });
  });

  // Another tab marked something: stay in step without announcing it.
  window.addEventListener('storage', function (e) {
    if (e.key !== KEY && e.key !== null) return;
    var fresh = load();
    if (fresh === null) return;
    marks = fresh;
    render();
  });

  render();
})();
