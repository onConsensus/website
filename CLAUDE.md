# Claude instructions for onConsensus/website

## Implementing a supplied design

When asked to implement a supplied design (a Claude Design handoff, an
exported bundle or a design described in an issue), follow
[CONTRIBUTING.md → Implement a Claude Design handoff](CONTRIBUTING.md#implement-a-claude-design-handoff):

- Build it in this stack — Jekyll/Liquid templates (`_layouts/`, `_includes/`),
  Sass partials (`_sass/`, entry `assets/css/main.scss`) and vanilla JS (`js/`)
  — on the existing routes with real collections and data. Keep the desktop
  design, citations, math, corrections, embargo gating and editorial metadata.
- Work on a topic branch from current `main`, push it, and open a **draft**
  pull request against `main`, or link the existing one. If the runtime hands
  PR creation to its own Changes UI, report the pushed branch truthfully
  instead of claiming a PR exists.
- Say plainly which design artifacts or device checks were unavailable, and
  work from the issue and any board details you were given.
- In the PR, list the checks actually run and their results
  (`JEKYLL_ENV=production bundle exec jekyll build`, and for layout work
  `node tests/mobile/check_mobile.js` against a local server).
- Keep private design or chat URLs out of the repository and PR. Do not merge,
  deploy, or change secrets or repository permissions.

## Recovering an implementation

Read [the recovery and publication steps](CONTRIBUTING.md#when-a-finished-design-cannot-push)
if an implementation exists in a chat without GitHub writes. Preserve the work
using the verified transfer. For an active PR, update its assigned branch.
Before reporting publication, verify the PR URL, head SHA and draft state on
GitHub. Report missing checks explicitly.
