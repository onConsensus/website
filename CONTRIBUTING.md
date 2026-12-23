# Contributing

Thanks for helping keep *On Consensus* sharp. This document covers
design contributions and editorial workflows.

For the full architectural picture, read `replit.md`.

---

## Publish a numbered edition

The masthead links the current newspaper edition to its permanent GitHub Release.
The archive shows the current count of public articles. Editors advance the edition
number when they choose a new issue for publication.

1. Select a commit already on `main` that contains the edition you want readers
   to be able to download. Record its full 40-character Git SHA.
2. In a pull request, append the next consecutive number to
   [the publication edition archive](_data/publication_editions.json). Include
   the commit and the titles and slugs of the public articles in reading order.
   Use Edition 12 as the example. Keep previous records intact.
3. Review the contents and merge the pull request. The publication-editions
   workflow creates the release at the recorded commit under `edition-N`. Open
   the edition link in the site masthead to check the release and its contents.

The numbered release archive begins with Edition 12. Scientific research
editions use `edition/<study>/v<version>` and follow the
[research release process](methodology/editions/README.md).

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
3. Build and check the site from the repository root. You need Ruby 3.4
   with Bundler and Node 20, the versions the workflows read from
   `.ruby-version` and `.node-version`. Install the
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
   version locked in `.github/ci-tools/visual/`, the one the committed
   screenshots use (`node_modules/` is ignored), then download its
   Chromium. On Linux, `--with-deps` installs the system libraries with
   `sudo`; drop it on macOS or when they are already present.

   ```bash
   npm ci --prefix .github/ci-tools/visual
   export NODE_PATH="$PWD/.github/ci-tools/visual/node_modules"
   .github/ci-tools/visual/node_modules/.bin/playwright install --with-deps chromium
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

### Check the reading layout

After a production build, run `node tests/mobile/check_publication.js`
with the same Playwright setup as the mobile suite. It discovers routes
from the built site and checks for a single main heading and page overflow
at 320, 768 and 1,440 px. On articles it measures the headline, first prose
paragraph and body, and checks separation from the contents rail.
The reported article also runs across breakpoints with scripts enabled
and disabled, with a legacy grid stylesheet, and with the dark theme.
To replay the historical stylesheet, set `OLD_CSS` to the path of a
compiled pre-edition main.css. `CHROMIUM_PATH` can select a local browser.

### When a finished design cannot push

The design chat and the Code checkout can have different GitHub access.
Select **onConsensus/website** in the Code repository picker and check the
base and assigned topic branch. Continue in the same session for revisions
to an open PR. Copy this into the Code task along with the private handoff.

> Implement the attached design in onConsensus/website on the assigned branch
> from main. Check the related issue and existing PRs. If a transfer file is
> attached, inspect and apply it first. If the board cannot be opened, ask
> for an export or screenshots and identify which screens you can verify.
> Build and test the affected routes. Review the diff and commit messages for
> publication. Push the branch. Open or update one draft PR with a public
> title and summary, the issue, test results and known gaps. Read the PR back
> on GitHub and report its URL, head commit and checks. Do not merge or deploy.

If the Code task pushes but cannot create the PR, check GitHub for an
existing PR on the branch. In **Changes → More PR options**, choose **Create
draft PR**. If publication needs a human review, choose **Manually create
PR** and open the GitHub composer. Check the base, head and commits, write a
public description and select **Draft pull request**. A published branch
alone is an incomplete handoff. Keep private links in the design chat.
If the task cannot push, check the repository picker and report the error.
No credentials are needed in the handoff.

#### Recover committed files from a chat without GitHub writes

A visual board alone uses the handoff in step 1. If a chat has already made
commits in a checkout, ask it to run the following from the repository and
attach the resulting file privately. Set BASE to the actual commit at which
implementation started. The script requires Ruby and Git. In an older
checkout, copy scripts/design_transfer.rb from the receiving checkout to
/tmp and run the copy. Review the file changes before sharing.

```bash
git diff --stat "$BASE" HEAD
ruby scripts/design_transfer.rb export "$BASE" /tmp/edition.txt
```

The attachment contains a binary-capable diff, base commit and result tree.
It includes changed file contents. It omits chat history and commit messages.
In the connected Code checkout, save the attachment outside the repository.
On the assigned topic branch, inspect the file and then stage the changes.

```bash
ruby scripts/design_transfer.rb inspect /tmp/edition.txt
ruby scripts/design_transfer.rb apply /tmp/edition.txt
git diff --cached --check
```

Inspection reconstructs the original tree in a temporary index. This checks
transfer integrity. Review the content and provenance separately. Apply
requires a clean topic branch descended from the base and rehearses a
three-way apply against its current tip. If the base is missing, fetch its
history. If the changes conflict, inspect them and port them deliberately.
Keep the attachment out of git. Continue at step 3 above.
Run `bash tests/handoff/check_transfer.sh` to exercise the transfer offline.

#### Publish a reviewed commit from a Code task

This route has been tested: a Code task fetched a reviewed public commit by
SHA, fast-forwarded its assigned branch, ran the transfer check, pushed, and
opened and read back a draft PR. Publication still depends on the session's
GitHub access and on human review. The work must already be reachable from
onConsensus/website as a reviewed public branch or commit. If the design is
private, attach a transfer file or board export to the new Code task instead.

If a PR already exists for the work, continue on its branch. If that is not
possible, stop and report it rather than opening a duplicate. Otherwise,
adapt this task. Replace the placeholders and keep the title and body
public.

> In onConsensus/website, check that the assigned branch is based on main.
> Fetch reviewed commit `<SHA>` (or branch `<branch>`) from origin, verify
> its diff only touches `<files>`, and integrate it by fast-forward or
> cherry-pick. Run `<checks>`. Push the branch and create a draft PR against
> onConsensus/website:main with title "`<public title>`" and body
> "`<public body, e.g. Related to #NN …>`". Read the PR back on GitHub and
> report its number, draft state, base, head and head commit. Do not include
> private or chat links, merge, deploy or change permissions. If the commit
> cannot be fetched, report the error and the assigned branch.

## Research pull requests

A pull request that adds a study, registers a protocol, changes a study's
method, inputs or result, adds an edition, or changes a research article uses
the research template. GitHub picks it from the `template` query parameter,
so open the pull request from this link with your branch name in place of
`BRANCH`:

```text
https://github.com/onConsensus/website/compare/main...BRANCH?template=research.md
```

The template is [`.github/PULL_REQUEST_TEMPLATE/research.md`](.github/PULL_REQUEST_TEMPLATE/research.md).
It asks for the following:

- **The study and protocol:** the study's class, its protocol path and
  version, and any edition.
- **The narrowest claim**, and any deviations from the protocol.
- **The checks run**, each with its result, and the evidence.
- **The reported numbers**, recounted by hand from `result.json`.
- **The editor's sign-off** on the interpretation and on the unmarked prose,
  with the count of unmarked numerals from the receipt.

Classes, protocols and editions are described in
[`methodology/README.md`](methodology/README.md#study-classes-protocols-and-editions)
and [`methodology/editions/README.md`](methodology/editions/README.md).

A few rules apply to every research pull request:

- A registered protocol never changes. To amend one, add the next version.
- A confirmatory protocol is merged on its own, before any code that uses it.
- While no second editor exists, the owner signs off. A decision on the
  owner's own article is recorded as "approved by the author as owner; no
  independent approver" or "reviewed by the author as owner; no independent
  reviewer".
- A review skipped before merge is listed in the pull request and on its
  tracking issue as owed.

Every other pull request uses the default template.

## CI lanes

On a pull request, `scripts/ci_lanes.py` sorts each changed path into
lanes, so an article, an experiment, a UI change and an editorial change
each run their own checks. Pushes to `main` and manual runs always run
the editorial checks. On a push, science runs when
`experiment_ci.relevant()` matches a changed path; a manual run of
`Scientific experiments` runs every science job. Since #212, `relevant()`
also matches `_authors/`, `_series/`, `_third_party/`, the root feed and
search files, `validate_frontmatter.rb`, `stage_go_modules.py` and the
router, because the science jobs read them. A push touching only those
runs science on `main`; the archive job writes no new evidence package
unless a study input changed (`--skip-identical`).

On a pull request the router is deliberately narrower than `relevant()`
for one set of paths: plain drafts and posts (no research, date or feed
reason), `.md.ots` proofs, and static stylesheets, scripts, fonts and
other files under `assets/` and `js/`. No evidence input is among them:
`scripts/test_ci_lanes.py` checks that every evidence input gets a
science reason. The rendered-claims check reads built article pages,
`search.json`, every `.xml` feed and every `feed.json`, so rule C05 sends
an `assets/` or `js/` path to science when it is `.xml` or `.json`, a
symlink, or a file with front matter at the head or the base (except an
empty block on a `.scss`, `.sass`, `.css` or `.js` file, as on
`assets/css/main.scss`). Such a file could become a feed or be placed at
an article URL. The tests also check that the rendered-claims check reads
no feed with any suffix now under `assets/` or `js/` (or `.rss`, `.atom`,
`.html` and other feed-like suffixes), and that its only walks over the
built site are the `*.xml` and `*.json` feed globs.

| Paths | Lanes |
|---|---|
| Workflows, `_config.yml`, `Gemfile*`, the router itself, any unmatched path | every lane |
| Markdown, `_drafts/`, `_posts/`, `_pages/`, `_papers/`, `_lists/`, generated pages, Vale and validator files | editorial (posts and pages also ui) |
| `methodology/`, experiment scripts, `_third_party/` | science |
| `_layouts/`, `_includes/`, `_data/`, `_authors/`, `_series/` | ui or editorial, and science |
| `_sass/`, `assets/`, `js/`, site build scripts | ui |
| Embargo, edition and release tooling | release |

A draft or post goes to science only if it is a research article (an
`experiment-` slug, an `experiments` tag, a `data-result` marker, a
registered study or a methodology folder, at the head or the base, or a
post file name ending in `-<study slug>`), or a post that can change the
staged build: dated yesterday or later, an unreadable date (including a
quoted or spaced `date`, `slug` or `permalink` key), a changed slug or
permalink, or a new post or front-matter edit near the studies' dates
while more than 30 feed entries share that range. A deleted, renamed or
nested (`<folder>/_posts/`) article always does.

| Lane | Runs |
|---|---|
| editorial | Vale prose linter and Frontmatter validator; `Editorial lane` always reports |
| science | reproduce, rendered claims, developer scenarios and the Raft trace; `Scientific evidence` always reports |
| ui | label only: the site build and publication layout checks run on every pull request |
| release | label only: publication-gate and research-release use their own path filters |
| infra | `Lane router checks`: the router's tests and `test_publication_gate.WorkflowTests`; never skips Vale or Frontmatter |

To see how a change is routed, run:

```bash
python3 scripts/ci_lanes.py explain PATH... [--base main]
```

`Check mobile layouts` in `preview.yml` runs the mobile suite
(`node tests/mobile/check_mobile.js`) when a pull request changes layouts,
styles or scripts, and `design-transfer.yml` tests the transfer tool when it
changes. Neither is a required check.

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
