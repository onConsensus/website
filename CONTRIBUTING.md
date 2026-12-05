# Contributing

Thanks for helping keep *On Consensus* sharp. This document covers
design contributions and editorial workflows.

For the full architectural picture, read `replit.md`.

---

## Implement a Claude Design handoff

1. Open the finished design from **Artifacts** in the Claude workspace that owns it.
   Open the design title menu, choose **Hand off to Claude Code**, then **Copy prompt**.
   If a shared link shows **Can view**, reopen the design from that workspace’s Artifacts list.
   Paste the handoff into a repository-connected Claude Code session. Keep the generated
   design link in that private session. For revisions to an open PR, use the existing
   coding session and ask it to update the same branch and PR.
   In the repository picker, enter the full name **onConsensus/website**.
   Searching for the organization alone can return zero results. Select
   that repository and use `main` as the base. Include the design handoff and the related issue
   in the same coding task so the implementer can inspect both. An exported
   design bundle also works as a reference in a local checkout.
2. Create a topic branch from current `main`. Implement the design on the
   existing Jekyll routes. Shared markup lives in `_includes/`, article
   and paper templates in `_layouts/`, and typography and layout rules in
   `_sass/` with `assets/css/main.scss` as the entry point. Use `js/`
   for interaction and render articles, citations and images from the existing
   collections and data.
3. Build and check the site from the repository root. You need Ruby 3.2
   with Bundler and Node 20, the versions the workflows use. Install the
   gems into `vendor/bundle` as CI does, then build:

   ```bash
   bundle config set --local path vendor/bundle
   bundle install
   JEKYLL_ENV=production bundle exec jekyll build
   ```

   Use `bundle exec jekyll serve` to inspect the affected routes with real
   content. Capture the desktop and mobile views that show the change,
   including any menu or search state being changed.

   For layout changes, also run the mobile check. Install Playwright at the
   version pinned in `.github/workflows/broadsheet-vrt.yml`, without adding
   a `package.json` (`node_modules/` is ignored), then download its
   Chromium. On Linux, `--with-deps` installs the system libraries with
   `sudo`; drop it on macOS or when they are already present.

   ```bash
   npm install --no-save --no-package-lock playwright@1.62.1
   npx playwright install --with-deps chromium
   node tests/mobile/check_mobile.js
   ```

   The check serves the built `_site/` itself on a loopback port, resolving
   extensionless article URLs to `.html` as GitHub Pages does, so run the
   build first. To check another server instead, such as
   `bundle exec jekyll serve` or a preview deploy, set
   `BASE_URL=http://127.0.0.1:4000`. Where the browser download is blocked
   but a Chromium is already installed, point `CHROMIUM_PATH` at it. The
   check covers page overflow from 320px to 1440px, the phone type scale,
   Menu keyboard behaviour, and search filters and counts. It exits
   non-zero on any failure.

   When an article changes, refresh its derived reading editions and metadata
   before opening the PR. Node 20 renders EPUB equations with the vendored
   KaTeX bundle, without a network download or an npm dependency. With the
   Ruby gems, Playwright, Chromium, and Poppler available, run:

   ```bash
   bundle exec ruby scripts/build_permaids.rb
   bundle exec ruby scripts/build_citations.rb
   bundle exec ruby scripts/build_feeds.rb
   bundle exec ruby scripts/build_print.rb
   bundle exec ruby scripts/build_list_bundles.rb
   ruby scripts/build_audio.rb
   JEKYLL_ENV=production bundle exec jekyll build
   node scripts/render_print.js
   node scripts/render_list_bundles.js
   bundle exec ruby scripts/check_editions.rb _site
   ```

   Copy the regenerated PDFs from `_site/print/` and `_site/lists/` to their
   matching source directories so a branch-based Pages build serves the same
   text. Rebuild once to expose any newly available PDF links. Keep generated
   EPUBs, citation files, feed stubs, and append-only permaid metadata in the
   same change. The audio generator omits an outdated recording when Piper
   is unavailable, and the audio workflow regenerates it after publication.
   Both PDF renderers accept `CHROMIUM_PATH` for an installed Chromium.

   For intentional monthly content changes, refresh the corresponding
   broadsheet baselines after inspecting the PDF pages. New months require
   baselines because the visual regression workflow selects the latest month.

4. Commit and push the topic branch. In GitHub open a **draft pull request**
   with base `onConsensus/website:main` and the topic branch as head.
   Include the related issue, affected routes, screenshots and checks run.
   Return the GitHub PR URL with the handoff so reviewers can open the diff.

## Audio editions: the pronunciation lexicon

Posts are narrated in CI by [Piper](https://github.com/rhasspy/piper)
using the `en_US-amy-medium` voice. Out of the box Piper mangles
crypto vocabulary — "ZK" becomes a syllable, "EVM" becomes a word,
hex addresses become forty seconds of letter-soup. We fix this with
a pronunciation lexicon that rewrites the prose *before* it reaches
Piper.

**File:** `_data/pronunciation.yml`
**Applied by:** `scripts/build_audio.rb` (during the pre-processing
pass, after markdown is stripped to plain prose, before sha256 +
synthesis)

### Adding a term

Open `_data/pronunciation.yml`. The file has two sections:

```yaml
tokens:
  EVM: "ee vee em"      # whole-word, case-sensitive
  Nimbus: "Nim-bus"

patterns:
  - match: '\bEIP-?(\d+)\b'   # Ruby regex, applied in order
    to:    'E I P \1'
```

Use **tokens** for plain whole-word substitutions. Each key is matched
with word boundaries on both sides and replaced verbatim. Case
matters — add lowercase variants too if the term appears in prose
that way (e.g. both `ZK` and `zk`).

Use **patterns** for anything that needs a regex: numbered standards
(`EIP-1559`, `ERC-4337`), hex addresses (`0xabcdef…`), ENS names,
scientific notation. Patterns run **before** tokens so compound
forms ("ERC-4337") are rewritten before the bare token rule for
"ERC" can clobber the digits.

Replacement guidance:

- Spell phonetically in plain English ("zee kay", not IPA or eSpeak
  phonemes — Piper will not consume them from this file).
- Hyphens are your friend ("multi-sig", "Nether-mind") — Piper
  treats them as syllable hints.
- Keep replacements short. The audio hash is computed *after* the
  rewrite, so a verbose substitution will regenerate every post that
  contains the term.

### Verifying a change

After editing the lexicon, regenerate audio locally and listen:

```bash
PIPER_BIN=piper PIPER_VOICE=/path/to/en_US-amy-medium.onnx \
  ruby scripts/build_audio.rb
```

The script will re-hash any post whose rewritten prose changed and
re-synthesize only those. Spot-check a representative post that
contains the term. If it sounds wrong, iterate — most fixes are a
hyphen or an extra space.

If you don't have Piper installed locally, push the change and let
the `audio.yml` GitHub Actions workflow render it; the PR preview
will surface the new MP3s.

### What not to put in the lexicon

- Per-author idiosyncrasies — keep the lexicon to terms that recur
  across the publication.
- One-off proper nouns from a single article — fix those by editing
  the prose.
- Anything you can't pronounce yourself out loud. If you're guessing,
  ask in the editorial channel before committing.
