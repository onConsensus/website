/* On Consensus — render kramdown's explicit math markers with local KaTeX.
 *
 * Kramdown 2.4's mathjax engine emits \(...\) inline and \[...\] in blocks.
 * It does not emit .kdmath wrappers. Only those backslash delimiters are
 * recognized in prose; ordinary dollars and code examples stay untouched.
 * Older math/tex script nodes and .kdmath wrappers remain supported.
 *
 * The source remains readable without JavaScript. If KaTeX is unavailable or
 * rendering fails, we retain visible TeX. Successful output includes MathML
 * for assistive technology as well as KaTeX's visual HTML.
 */
(function () {
  'use strict';

  function renderInto(element, tex, displayMode) {
    // Establish a readable fallback before calling a renderer that may fail.
    element.textContent = tex;
    if (!window.katex || typeof window.katex.render !== 'function') return;

    try {
      window.katex.render(tex, element, {
        displayMode: displayMode,
        output: 'htmlAndMathml',
        throwOnError: false,
        errorColor: 'var(--accent)',
        strict: 'ignore'
      });
      element.setAttribute('data-math-rendered', 'true');
    } catch (err) {
      element.textContent = tex;
      if (window.console && window.console.warn) {
        window.console.warn('[math] could not render an expression; keeping TeX.', err);
      }
    }
  }

  function mathElement(tex, displayMode) {
    // Kramdown may put a display marker inside a paragraph. A span keeps the
    // HTML valid there; KaTeX's .katex-display supplies the block presentation.
    var element = document.createElement('span');
    element.className = 'kdmath';
    renderInto(element, tex, displayMode);
    return element;
  }

  // Compatibility with earlier compiler output. Inert script content needs a
  // visible replacement even when the KaTeX asset could not load.
  var legacy = document.querySelectorAll('script[type^="math/tex"], .kdmath:not([data-math-rendered])');
  Array.prototype.forEach.call(legacy, function (element) {
    var tex = element.textContent.trim();
    var isScript = element.tagName === 'SCRIPT';
    var displayMode = isScript
      ? /;\s*mode\s*=\s*display/i.test(element.getAttribute('type'))
      : element.tagName === 'DIV';

    if (!isScript) {
      if (tex.slice(0, 2) === '$$' && tex.slice(-2) === '$$') {
        tex = tex.slice(2, -2).trim();
      } else if (tex.charAt(0) === '$' && tex.slice(-1) === '$') {
        tex = tex.slice(1, -1).trim();
      }
    }
    if (!tex) return;

    if (isScript) {
      var replacement = mathElement(tex, displayMode);
      if (element.id) replacement.id = element.id;
      element.parentNode.replaceChild(replacement, element);
    } else {
      renderInto(element, tex, displayMode);
    }
  });

  // No math renderer: kramdown's visible backslash-delimited TeX is already a
  // usable fallback. Do not hide it inside inert nodes or remove its markers.
  if (!window.katex || typeof window.katex.render !== 'function' || !document.body) return;

  // Snapshot matching text nodes before replacing any of them. Never enter
  // scripts, code examples, editable text, or an already-rendered expression.
  var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: function (node) {
      if (!node.parentElement || node.parentElement.closest(
        'script, style, pre, code, textarea, noscript, svg, math, .katex, .kdmath, [contenteditable]'
      )) return NodeFilter.FILTER_REJECT;
      return /\\(?:\(|\[)/.test(node.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    }
  });
  var nodes = [];
  var node;
  while ((node = walker.nextNode())) nodes.push(node);

  nodes.forEach(function (textNode) {
    var source = textNode.nodeValue;
    var expressions = /\\\(([\s\S]*?)\\\)|\\\[([\s\S]*?)\\\]/g;
    var fragment = document.createDocumentFragment();
    var position = 0;
    var match;

    while ((match = expressions.exec(source))) {
      fragment.appendChild(document.createTextNode(source.slice(position, match.index)));
      var displayMode = match[2] !== undefined;
      fragment.appendChild(mathElement(displayMode ? match[2] : match[1], displayMode));
      position = expressions.lastIndex;
    }
    if (!position) return;
    fragment.appendChild(document.createTextNode(source.slice(position)));
    textNode.parentNode.replaceChild(fragment, textNode);
  });
})();
