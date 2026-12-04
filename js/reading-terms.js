// Link the first prose mention of each curated term. The static term links
// remain available at the end of the reading when JavaScript is disabled.
(function () {
  'use strict';

  var body = document.querySelector('.article__body');
  if (!body) return;

  document.querySelectorAll('[data-glossary-term]').forEach(function (term) {
    var names = [term.textContent.trim()];
    if (term.dataset.aliases) names = names.concat(term.dataset.aliases.split('|'));
    var patterns = names.map(function (name) {
      return name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    });
    var pattern = new RegExp('\\b(?:' + patterns.join('|') + ')\\b', 'i');
    var walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    var text;
    while ((text = walker.nextNode())) {
      var parent = text.parentElement;
      if (!parent.closest('p') || parent.closest('a, code, dfn, sup, aside, .footnotes')) continue;
      var match = text.data.match(pattern);
      if (!match) continue;

      var link = document.createElement('a');
      link.setAttribute('href', term.getAttribute('href'));
      link.className = 'reading-term';
      link.textContent = match[0];
      var selected = text.splitText(match.index);
      selected.splitText(match[0].length);
      selected.replaceWith(link);
      break;
    }
  });
})();
