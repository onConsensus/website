# Rehearsal record: council handover (unpublished) and the fixture edition (sandbox)

**Status: draft. No rehearsal below has been run.** Every result reads
"not run" and names what blocks it. This file is filled in as each run
happens. It is complete only when every row has a result and the second
editor has approved the pull request that adds the final version (#127, B15).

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

| Needed | Plan item | State on 7 December 2026 |
|---|---|---|
| `promote` behind `research-editorial` | B12 | open pull request, not merged |
| Enforced publication gate, `deploy` fixture dispatches | B5, B10, B11 (#125) | not started; B5 waits until 16 December |
| Council-handover edition manifest, `rehearsal: true` | A14 (#126) | absent |
| `experiment_edition.py` (`verify`, `release`) | A11b (#126) | absent |
| Pinned research image and Codespace | B3, B4 | merged; the image package is still private |
| `research-editorial` environment, immutable releases | administrator (B6 audit) | not confirmed |
| Sandbox repository, a public copy | administrator decision 4 | does not exist |
| Second editor | owner decision 6 | not named |
| Fixture copies with `rehearsal: false` (`tests/_research_editions/rehearsal/`) | this item | waiting on A14 and B11 |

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
| R1 | The second editor replays the package from a fresh Codespace at the candidate (`cold_replay.py`, offline) | `outcome: match`, isolation `netns`; receipt committed as `review/replay-receipt.json` | — | not run | second editor; A14 |
| R2 | `dry-run` of v1.0, twice at the same candidate | both print the same `bundle-manifest.json` digest; `machine-replay.json` matches with isolation `netns` | — | not run | A14 |
| R3 | `dry-run` with the candidate on a branch other than main | `assemble` fails with `WrongRefError` | — | not run | A14 |
| R4 | A dispatch from a ref other than main | fails at the first step | — | not run | none; possible today |
| R5 | A deliberately stale figure ("3 of 5") in a candidate article | `assemble` fails with `ArticleError`; nothing is written | — | not run | A14 |
| R6 | `release`, `publish: no`: Guillaume dispatches and the second editor approves | `approval.json` names the second editor and the digests; `gh attestation verify` passes; the draft round trip passes; the draft is deleted; no tag exists | — | not run | B12, environment, second editor, A14 |
| R7 | `release`, `publish: no`: the second editor rejects | `promote` never starts; the run fails; nothing is written | — | not run | B12, environment, second editor |
| R8 | The author is the only approver | refused by the author rule (`ApprovalError`) | — | not run | B12, environment |
| R9 | A mismatched deployment: a fixture build that fails `verify` | `deploy` is blocked | — | not run | B5, B11 |
| R10 | `rehearsal-site` builds for v1.0, v1.1 with the correction notice and both links, and a withdrawal with the retraction banner | three `rehearsal-site` artifacts, none deployed | — | not run | B11, fixture copies |

## Part 2. Sandbox repository: fixture edition, published

| # | Rehearsal | Expected outcome | Run, attempt, API record | Result | Blocked by |
|---|---|---|---|---|---|
| S1 | v1.0 `release`, `publish: yes` | published and immutable; `gh release verify` and `gh release verify-asset` pass for every file | — | not run | sandbox, B12 |
| S2 | v1.0 again | refused as a duplicate (`DuplicateReleaseError`) | — | not run | sandbox, B12 |
| S3 | v1.1 published with `supersedes` | correction release; v1.0 untouched | — | not run | sandbox, B12, A11b |
| S4 | A Pages failure, then a retry against the same tag and digest | the release is untouched; the redeploy serves the same digest | — | not run | sandbox, B5, B11 |
| S5 | A reverted publication commit | the page is withheld at the next deploy | — | not run | sandbox, B5, B11 |
| S6 | An artifact rollback | the served manifest is v1.0 again | — | not run | sandbox, B11 |
| S7 | The other person dispatches and the author approves | refused by the author rule, although GitHub allows it | — | not run | sandbox, B12 |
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

    gh api repos/onConsensus/website/releases --jq length     # expect 0
    gh api 'repos/onConsensus/website/tags?per_page=100' --jq '[.[].name | select(startswith("edition/"))] | length'   # expect 0
    git ls-tree --name-only origin/main _posts/ | grep experiment   # expect no output

In the sandbox, `_posts/` must contain no council article.

| Check | Output | Result |
|---|---|---|
| No release in the real repository | — | not run |
| No `edition/**` tag in the real repository | — | not run |
| No `_posts/*experiment*` file on main | — | not run |
| No council article in the sandbox's `_posts/` | — | not run |

## Sign-off

The second editor signs by approving the pull request that adds the
completed record. Until then this record supports no claim.
