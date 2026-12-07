# Rehearsal record: council handover (unpublished) and the fixture edition (sandbox)

**Status: draft. R3 and R4 have passed; R2's first run failed on a tool
defect (fixed in #208).** Every other result reads "not run" and names
what blocks it. This file is filled in as each run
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
Until the change that implements this is on main, the rows that need an
approval stay blocked.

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

| Needed | Plan item | State on 7 December 2026 (updated 11:00Z) |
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
| `research-editorial` environment, immutable releases | administrator (B6 audit) | not confirmed |
| Sandbox repository, a public copy | administrator decision 4 | does not exist |
| Reviewer | owner decision 1 (#123) | the owner; no second editor exists |
| An approver who is not an author | B12 author rule | none; the owner approves as author under the owner decision above, once its change is on main |
| Fixture copies with `rehearsal: false` (`tests/_research_editions/rehearsal/`) | this item | waiting on A14 |
| Permission to dispatch workflows for the rehearsal runs | owner | given on 7 December for non-publishing rehearsal runs only (`deploy` with `publish: false`; `research-release` in `dry-run`, or `release` with `publish: no`, or in the sandbox). Never a real release or a publishing deploy; nothing 12:00Z–15:00Z on 15 December. Each run is linked on #127 and checked before the next |

## Digests

The gate rehearsals use fixture copies with `rehearsal: false`. Their
`edition_digest` therefore differs from A14's, and both are recorded here.

| Edition | `edition_digest` | `bundle-manifest.json` | `SHA256SUMS` |
|---|---|---|---|
| Council handover v1.0, A14 manifest (`rehearsal: true`) | not yet built | not yet built | not yet built |
| Council handover v1.0, fixture copy (`rehearsal: false`) | not yet built | not yet built | not yet built |
| Council handover v1.1 (correction), fixture copy | not yet built | not yet built | not yet built |
| Council handover withdrawal, fixture copy | not yet built | not yet built | not yet built |
| `experiment-rehearsal-fixture` v1.0, sandbox | not yet built | not yet built | not yet built |
| `experiment-rehearsal-fixture` v1.1, sandbox | not yet built | not yet built | not yet built |

## Part 1. Real repository: council handover, nothing published

| # | Rehearsal | Expected outcome | Run, attempt, API record | Result | Blocked by |
|---|---|---|---|---|---|
| R1 | The reviewer (the owner; no second editor exists) replays the package from a fresh Codespace at the candidate (`cold_replay.py`, offline) | `outcome: match`, isolation `netns`; receipt committed as `review/replay-receipt.json` | — | not run | A14 |
| R2 | `dry-run` of v1.0, twice at the same candidate | both print the same `bundle-manifest.json` digest; `machine-replay.json` matches with isolation `netns` | first attempt: [run 47816437126](https://github.com/onConsensus/website/actions/runs/47816437126), attempt 1, candidate `1af4416`; `provenance/runs/47816437126.json` | **not yet passed**: `assemble` failed with `experiment_edition.py verify: fatal: not a git repository`. The release tool ran A11b's verifier in the exported tree, which has no history. Tool defect, not an edition finding. A local `assemble` at `1af4416` with the fix gives `edition_digest 80864f5a…`, `bundle-manifest.json 86657fb1…` | #208 on main, then two runs |
| R3 | `dry-run` with the candidate on a branch other than main | `assemble` fails with `WrongRefError` | [run 47817693465](https://github.com/onConsensus/website/actions/runs/47817693465), attempt 1, dispatched from main with candidate `399c874` (#208's head, not on main); `provenance/runs/47817693465.json` | **pass**: `assemble` failed with `WrongRefError: candidate 399c874… is not on origin/main`; `machine_replay` and `promote` skipped; 0 artifacts | — |
| R4 | A dispatch from a ref other than main | fails at the first step | [run 47810048245](https://github.com/onConsensus/website/actions/runs/47810048245), attempt 1, `dry-run` from `claude/owner-approval-17966427169990` at `040c7b9` (then identical to main); `provenance/runs/47810048245.json` | **pass**: `assemble` failed at its first step, "dispatch research-release.yml from main, not refs/heads/claude/owner-approval-17966427169990"; checkout and every later step skipped; `machine_replay` and `promote` skipped; 0 artifacts | — |
| R5 | A deliberately stale figure ("3 of 5") in a candidate article | `assemble` fails with `ArticleError`; nothing is written | — | not run | #208 (A14 is on main) |
| R6 | `release`, `publish: no`: the owner dispatches and approves as owner (no second editor exists) | `approval.json` names the approver and the digests, with `independent: false` and the disclosure; `gh attestation verify` passes; the draft round trip passes; the draft is deleted; no tag exists | — | not run | the owner-approval change on main; environment; A14 |
| R7 | `release`, `publish: no`: the reviewer rejects | `promote` never starts; the run fails; nothing is written | — | not run | environment; A14 |
| R8 | An author who is not the owner is the only approver, or the owner approves while `second_editors` is not empty | refused by the author rule (`ApprovalError`) | — | not run | environment; needs a second account. Unit tests cover both cases |
| R9 | A mismatched deployment: an artifact that differs from its deploy record | `verify` fails and `publish` is skipped | — | not run | design change: since B11 a fixture build skips `verify` and never uploads a Pages artifact, so this needs the sandbox (a branch whose artifact is altered after `build`) |
| R10 | `rehearsal-site` builds for v1.0, v1.1 with the correction notice and both links, and a withdrawal with the retraction banner | three `rehearsal-site` artifacts, none deployed | — | not run | fixture copies (A14); a dispatch |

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
