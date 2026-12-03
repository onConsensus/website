# Vendored KaTeX

Version **0.16.11**, MIT licensed (see `LICENSE.txt`).

Provenance: extracted from the official npm tarball `katex@0.16.11`
(`npm pack katex@0.16.11`, shasum `4bc84d5584f996abece5f01c6ad11304276a33f5`),
which ships the prebuilt `dist/`. The GitHub repository contains source only —
`dist/` is produced by the project's rollup build and is not committed there.

Vendored, not loaded from a CDN, for the same reason the body faces and
Lunr are vendored: pages on this site make no third-party network calls. See
`_includes/head.html` and `js/search.js`.

## What is here, and what was left out

| Kept | Why |
| --- | --- |
| `katex.min.js` | The renderer. |
| `katex.min.css` | Unmodified upstream. |
| `fonts/*.woff2` | 20 faces, ~296 KB. |

The upstream `dist/fonts/` also ships `.woff` and `.ttf` of every face, tripling
the payload to ~1.2 MB. Those are omitted. `katex.min.css` still lists them in
each `@font-face` `src:`, which is deliberate and harmless: `woff2` is listed
first, every browser that can run this site supports it, and a browser stops at
the first `src` entry it can load — so the absent files are never requested. The
CSS is left byte-identical to upstream so a version bump is a straight recopy.

`contrib/auto-render.min.js` is not vendored. Authors write double-dollar
math in Markdown; kramdown 2.4's explicit `mathjax` engine emits `\(...\)`
for inline expressions and `\[...\]` for display expressions. The local
`js/math.js` renderer recognizes those backslash markers in prose and
converts them with the vendored KaTeX library.

The renderer excludes code, preformatted text, editable fields, and existing
math output. It does not scan ordinary `$` currency delimiters. Older
`math/tex` script elements and `.kdmath` wrappers remain supported for
compatibility, but they are not the current compiler's output. Successful
rendering includes HTML and MathML; unavailable or failed rendering retains
readable TeX.

## Upgrading

```
npm pack katex@<version>
tar xzf katex-<version>.tgz
cp package/dist/katex.min.js package/dist/katex.min.css assets/katex/
cp package/dist/fonts/*.woff2 assets/katex/fonts/
cp package/LICENSE assets/katex/LICENSE.txt
```

Then update the version at the top of this file.
