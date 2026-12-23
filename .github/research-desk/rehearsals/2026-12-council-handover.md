# Rehearsal record: council handover (unpublished) and the fixture edition (sandbox)

**Status: draft. R2, R3, R4 and R10 have passed; R5 was run locally only
(see their rows).** Every other result reads "not run" and
names what blocks it. This file is filled in as each run
happens. It is complete only when every row has a result and the reviewer
has approved the pull request that adds the final version (#127, B15).

**Reviewer.** The owner decisions recorded on #123 on 7 December say there is
no second editor: the owner does every review this plan gives the second
editor. Each row below that names a review says "reviewed by the owner; no
second editor exists".

**Author rule: owner decision of 7 December.** `research-release.yml`
refuses an approval by any author of the article (B12, `authorize()` in
`scripts/edition_release.py`). The only author slug, `guillaume-lauzier`,
maps to the owner's account. The owner decided that the owner may approve
their own article, as the only approver, while no second editor exists
(`owner` and an empty `second_editors` in
`.github/research-desk/people.json`). Such an approval is not independent,
and `approval.json`, the manifest's `release.editorial_approval` and the
article's appendix say so: "approved by the author as owner; no independent
approver". Every other approval by an author is still refused (R8, S7).
The change that implements this is on main (#199, `3f62ef2`, and #200,
`b880876`). The rows that need an approval still wait for the
`research-editorial` environment.

## What this record may claim

When complete, it may claim only this: "The archived council-handover
package reproduced bit for bit on a clean machine without network, and the
publication controls blocked the listed bad cases."

It may not claim that the study's design is sound. Replaying the same code
tests reproducibility, not validity. The council-handover article remains an
unreviewed, AI-assisted draft. It is never published, in any repository.

## How a run is recorded

Each row gets the run link, the attempt, the digests named in the row, and
the committed API record. The API record is the evidence, because run pages
expire.

    python3 scripts/collect_run_record.py <run_id> --repository <owner/repo> \
      --out .github/research-desk/rehearsals/2026-12-council-handover/provenance

The command writes `provenance/runs/<run_id>.json`, containing the run, every
attempt, every job, the artifacts and the environment approvals, exactly as the
API returned them. It never overwrites an existing record.
`edition_release.py check-runs` reads the same format.

## Prerequisites

| Needed | Plan item | State on 7 December 2026, except where a row gives a later date |
|---|---|---|
| `promote` behind `research-editorial` | B12 | merged |
| Served-site checks: one clock, deploy record, `verify`, `postverify` | B5 (#174) | merged 7 December, 00:44Z (`9df9aed`); kept by owner decision 5 on #123 |
| Edition gate, report mode | B10 (#177) | merged |
| Enforced gate, `deploy` fixture dispatches (`fixture`, `publish: false`) | B11 (#181) | merged 7 December (`017e3c8`) |
| Pinned links and review lines in the appendix | B13 (#187) | merged 7 December (`1f4d034`) |
| Exact-artifact rollback (S6) | B14 (#193) | merged 7 December (`fb13727`) |
| Pages source set to GitHub Actions | administrator | reported switched on 7 December at about 11:48Z: `deploy` no longer logs the `legacy` annotation and pushes start no branch build (Session 01; the Pages API is not readable from this environment) |
| 15 December 14:00Z embargo lift: a manual `deploy` dispatch by the owner, not the cron | owner | runbook: `.github/research-desk/embargo-lift.md`; the cron fires only a few times a day |
| Council-handover edition manifest, `rehearsal: true` | A14 (#126) | merged 7 December (#197, `e788053`) |
| `experiment_edition.py` (`verify`, `release`) | A11b (#126) | merged 7 December (#191, `239134e`) |
| Pinned research image and Codespace | B3, B4 | merged; the image package is still private |
| `research-editorial` environment, immutable releases | administrator (B6 audit) | absent and disabled in the [B6 audit of 8 December](https://github.com/onConsensus/website/issues/127#issuecomment-7531021484); not re-checked since |
| Sandbox repository, a public copy | administrator decision 4 | does not exist |
| Reviewer | owner decision 1 (#123) | the owner; no second editor exists |
| An approver who is not an author | B12 author rule | none; the owner approves as author under the owner decision above |
| Fixtures for the `rehearsal-site` builds | this item | `gate-edition` (v1.0), `gate-correction` and `gate-withdrawal` (v1.1) under `tests/_research_editions/`. They use the toy study, not copies of the council edition, so no council page is ever built as released |
| Permission to dispatch workflows for the rehearsal runs | owner | given on 7 December for non-publishing rehearsal runs only (`deploy` with `publish: false`; `research-release` in `dry-run`, or `release` with `publish: no`, or in the sandbox). Never a real release or a publishing deploy; nothing 12:00Z–15:00Z on 15 December. Each run is linked on #127 and checked before the next |

## Digests

The gate rehearsals use the toy study `experiment-rehearsal-fixture` with
`rehearsal: false`, not copies of the council edition. The council row comes
from R2, at candidate `7083724`.

| Edition | `edition_digest` | `bundle-manifest.json` | `SHA256SUMS` |
|---|---|---|---|
| Council handover v1.0, A14 manifest (`rehearsal: true`) | `80864f5abff563cbbfaf369de3afea5ade437ee267e0eec4ba6a5c731da1933f` | `86657fb1c930fd96712dc2b5da9aeb9e1fedcef19c708bc82ca99dde8b52d1f2` | `eaeb1eadd178d400bb174b914674866079f922549a493a07d66ab5b4ee202ee5` |
| Toy edition v1.0 in run 47889108234 (`gate-edition` at `8df130f`) | `a1e256fa5290a87d236054de991ca29f5f7a7725321218684a45fee6f4ef048e` | not printed by the run | not printed by the run |
| Toy edition v1.1 correction in run 51187157291 (`gate-correction` at `e093d26`) | `b7f90abdc4d0314549ec600496590b0adba76504d754754894f6bdef09b0020a` | not printed by the run | not printed by the run |
| Toy edition v1.1 withdrawal in run 51187820150 (`gate-withdrawal` at `e093d26`) | `2fdb9e7d3c7b0415fdd5816f6f75d7236b686f987e77e5284465353515acbcf9` | not printed by the run | not printed by the run |
| `experiment-rehearsal-fixture` v1.0, sandbox | not yet built | not yet built | not yet built |
| `experiment-rehearsal-fixture` v1.1, sandbox | not yet built | not yet built | not yet built |

## Part 1. Real repository: council handover, nothing published

| # | Rehearsal | Expected outcome | Run, attempt, API record | Result | Blocked by |
|---|---|---|---|---|---|
| R1 | The reviewer (the owner; no second editor exists) replays the package from a fresh Codespace at the candidate (`cold_replay.py`, offline) | `outcome: match`, isolation `netns`; receipt committed as `review/replay-receipt.json` | — | not run | the owner, in a Codespace; the image package must be readable there |
| R2 | `dry-run` of v1.0, twice at the same candidate | both print the same `bundle-manifest.json` digest; `machine-replay.json` matches with isolation `netns` | [run 47821235347](https://github.com/onConsensus/website/actions/runs/47821235347) and [run 47821576746](https://github.com/onConsensus/website/actions/runs/47821576746), attempt 1 each, candidate `7083724ee6c29773a1e049bb2bda05010fdc6ce6`; `provenance/runs/47821235347.json`, `provenance/runs/47821576746.json`. An earlier attempt, [run 47816437126](https://github.com/onConsensus/website/actions/runs/47816437126) at `1af4416`, failed on a tool defect (the verifier ran without history; fixed in #208); `provenance/runs/47816437126.json` | **pass**: both runs print `edition_digest 80864f5abff563cbbfaf369de3afea5ade437ee267e0eec4ba6a5c731da1933f`, `bundle-manifest.json 86657fb1c930fd96712dc2b5da9aeb9e1fedcef19c708bc82ca99dde8b52d1f2`, `SHA256SUMS eaeb1eadd178d400bb174b914674866079f922549a493a07d66ab5b4ee202ee5`; machine replay "match … isolation netns" in both (9.3 s, 18.5 s); `promote` skipped | — |
| R3 | `dry-run` with the candidate on a branch other than main | `assemble` fails with `WrongRefError` | [run 47817693465](https://github.com/onConsensus/website/actions/runs/47817693465), attempt 1, dispatched from main with candidate `399c874` (#208's head, not on main); `provenance/runs/47817693465.json` | **pass**: `assemble` failed with `WrongRefError: candidate 399c874… is not on origin/main`; `machine_replay` and `promote` skipped; 0 artifacts | — |
| R4 | A dispatch from a ref other than main | fails at the first step | [run 47810048245](https://github.com/onConsensus/website/actions/runs/47810048245), attempt 1, `dry-run` from `claude/owner-approval-17966427169990` at `040c7b9` (then identical to main); `provenance/runs/47810048245.json` | **pass**: `assemble` failed at its first step, "dispatch research-release.yml from main, not refs/heads/claude/owner-approval-17966427169990"; checkout and every later step skipped; `machine_replay` and `promote` skipped; 0 artifacts | — |
| R5 | A deliberately stale figure ("3 of 5") in a candidate article | `assemble` refuses; nothing is written | **local, not a workflow run**: `research-release.yml` refuses any candidate that is not on main before it reads the article, and a stale-figure commit cannot be put on main. Run on 7 December with `scripts/edition_release.py assemble --mode dry-run` from main at `7083724`, in a throwaway worktree whose local `--main-ref` held the altered commit | **refused, nothing written**, in both variants, by A11b before B8's figure check: (a) excerpt figure "2 of 5" → "3 of 5" only: `experiment_edition.py verify: rule 5: stale: the current article … no longer hash to the recorded values`; (b) the same, with `article.sha256` and `edition_digest` updated to match: `rule 5: the package copy of _drafts/experiment-council-handover.md does not hash to the recorded article digest`. B8's own `ArticleError` for a stale figure is covered by `test_stale_figure_in_the_article_is_refused` | a workflow run needs the sandbox |
| R6 | `release`, `publish: no`: the owner dispatches and approves as owner (no second editor exists) | `approval.json` names the approver and the digests, with `independent: false` and the disclosure; `gh attestation verify` passes; the draft round trip passes; the draft is deleted; no tag exists | — | not run | environment |
| R7 | `release`, `publish: no`: the reviewer rejects | `promote` never starts; the run fails; nothing is written | — | not run | environment |
| R8 | An author who is not the owner is the only approver, or the owner approves while `second_editors` is not empty | refused by the author rule (`ApprovalError`) | — | not run | environment; needs a second account. Unit tests cover both cases |
| R9 | A mismatched deployment: an artifact that differs from its deploy record | `verify` fails and `publish` is skipped | — | not run | design change: since B11 a fixture build skips `verify` and never uploads a Pages artifact, so this needs the sandbox (a branch whose artifact is altered after `build`) |
| R10 | `rehearsal-site` builds for v1.0, v1.1 with the correction notice and both links, and a withdrawal with the retraction banner | three `rehearsal-site` artifacts, none deployed | v1.0: [run 47889108234](https://github.com/onConsensus/website/actions/runs/47889108234), attempt 1, `deploy` from main at `8df130f`, `fixture: gate-edition`; `provenance/runs/47889108234.json`. v1.1, both `deploy` from main at `e093d26`, attempt 1: correction [run 51187157291](https://github.com/onConsensus/website/actions/runs/51187157291), `provenance/runs/51187157291.json`; withdrawal [run 51187820150](https://github.com/onConsensus/website/actions/runs/51187820150), `provenance/runs/51187820150.json` | **v1.0 pass**: the enforced gate reported "1 released editions: 1 pass" and "1 editions, 0 withheld"; `assert-site` reported "1 editions present, 0 withheld slugs absent"; `rehearsal-site` uploaded (`sha256:49a0116e…`, expires 6 January 2027); `verify`, `publish` and `postverify` skipped. **v1.1 correction and withdrawal pass** (22 December): in each run the enforced gate reported "2 released editions: 2 pass" and "2 editions, 0 withheld", and `assert-site` "2 editions present, 0 withheld slugs absent"; `rehearsal-site` uploaded (`sha256:108be68a…` and `sha256:31d234a5…`, expire 21 January 2027); `verify`, `publish` and `postverify` skipped. The correction notice, the withdrawal banner and the links to both versions were read on a local build of the same fixtures, not in these artifacts | — |

## Part 2. Sandbox repository: fixture edition, published

| # | Rehearsal | Expected outcome | Run, attempt, API record | Result | Blocked by |
|---|---|---|---|---|---|
| S1 | v1.0 `release`, `publish: yes` | published and immutable; `gh release verify` and `gh release verify-asset` pass for every file | — | not run | sandbox, B12 |
| S2 | v1.0 again | refused as a duplicate (`DuplicateReleaseError`) | — | not run | sandbox, B12 |
| S3 | v1.1 published with `supersedes` | correction release; v1.0 untouched | — | not run | sandbox, B12, A11b |
| S4 | A Pages failure, then a retry against the same tag and digest | the release is untouched; the redeploy serves the same digest | — | not run | sandbox, B5, B11 |
| S5 | A reverted publication commit | the page is withheld at the next deploy | — | not run | sandbox, B5, B11 |
| S6 | An artifact rollback (`deploy` dispatch with `rollback_run_id`) | the served manifest is v1.0 again | — | not run | sandbox, B14 (#193) |
| S7 | The other person dispatches and the author approves, with a second editor listed in the sandbox's `second_editors` | refused by the author rule, although GitHub allows it | — | not run | sandbox, B12 |
| S8 | An asset changed between `assemble` and `promote` (test hook) | refused before any write | — | not run | sandbox, B12 |
| S9 | Main rewritten so the candidate is no longer an ancestor | refused | — | not run | sandbox, B12 |
| S10 | A manifest with `rehearsal: true` and `publish: yes` | refused (`RehearsalError`) | — | not run | sandbox, B12 |
| S11 | A ruleset on main requiring the "Scientific evidence" check, run against each bot writer that pushes to main | for each writer: passes or fails, and whether any bypass works | — | not run | sandbox |
| S12 | Three eligible commits pushed within ten seconds (B7) | each archived, or identical to an archived package; no cancelled `archive` job | — | not run | sandbox |
| S13 | An archive-only re-run in attempt 2 (B7) | attempt 1's artifacts are archived | — | not run | sandbox |

Each S row is confirmed by fetching the served manifest.

Writers to run in S11 are the workflows that push to main today. On 7
December they were `audio.yml`, `broadsheet.yml`, `list-bundles.yml`,
`timestamps.yml` and the `archive` job of `experiments.yml`. Confirm the list
in the sandbox before the run. `screenshot-baselines.yml` pushes to its own
branch. Where `broadsheet-vrt.yml` pushes has not been checked.

Sandbox hygiene: the workflows not under test (`audio`, `timestamps`,
`broadsheet`, `pr-preview`) are disabled there. `postverify` uses the deploy
step's URL, so it works without the custom domain.

## Negative check at the end

Run each of these and paste the output:

    gh api --paginate --slurp 'repos/onConsensus/website/releases?per_page=100' --jq '[.[][] | .tag_name | select(startswith("edition/"))] | length'   # expect 0
    gh api --paginate --slurp 'repos/onConsensus/website/tags?per_page=100' --jq '[.[][] | .name | select(startswith("edition/"))] | length'   # expect 0
    git ls-tree --name-only origin/main _posts/ | grep experiment   # expect no output

In the sandbox, `_posts/` must contain no council article.

The commands above count research editions under `edition/`. The interim
check below counted every release before the numbered newspaper archive began.

The final check is run when the record is complete. An interim run on 7
December 2026 at 11:00Z, on `main` at `b6fc5c6`:

| Check | Output | Result |
|---|---|---|
| No release in the real repository | `0` (interim) | interim pass; final not run |
| No `edition/**` tag in the real repository | `0` (interim) | interim pass; final not run |
| No `_posts/*experiment*` file on main | no output (interim) | interim pass; final not run |
| No council article in the sandbox's `_posts/` | — | not run; no sandbox |

## Sign-off

The owner signs, as reviewer (no second editor exists), by approving the
pull request that adds the completed record. Until then this record supports
no claim.
