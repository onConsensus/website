#!/usr/bin/env node
'use strict';

// Read one JSON batch of {tex, displayMode} expressions from stdin and emit
// MathML strings in the same order. Use the exact KaTeX shipped by the site.
const fs = require('node:fs');
const path = require('node:path');
const katex = require(path.join(__dirname, '..', 'assets', 'katex', 'katex.min.js'));

try {
  const expressions = JSON.parse(fs.readFileSync(0, 'utf8'));
  if (!Array.isArray(expressions)) throw new Error('Expected an array of expressions.');

  const rendered = expressions.map((expression, index) => {
    if (!expression || typeof expression.tex !== 'string' ||
        typeof expression.displayMode !== 'boolean') {
      throw new Error('Expression ' + (index + 1) + ' must contain tex and displayMode.');
    }
    try {
      return katex.renderToString(expression.tex, {
        displayMode: expression.displayMode,
        output: 'mathml',
        throwOnError: true,
        strict: 'ignore',
        trust: false
      });
    } catch (error) {
      throw new Error('Expression ' + (index + 1) + ': ' + error.message);
    }
  });
  process.stdout.write(JSON.stringify(rendered));
} catch (error) {
  // Do not print a stack trace into the single-line minified KaTeX source.
  process.stderr.write('[render_epub_math] ' + error.message + '\n');
  process.exitCode = 1;
}
