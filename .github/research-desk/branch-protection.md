# Protecting `main`: what to decide, and who writes to it (#284, P6)

Nothing here is switched on. On 13 December 2026 `main` had no protection, no ruleset and no required checks. Changing
that is an owner's decision in the repository settings.

## Proposed required checks

These jobs run on every pull request, or are the summary of one that does, so a required check cannot stay pending:

- `Editorial lane` (`editorial.yml`): always reports, also when the router skips the lane.
- `Scientific evidence` (`experiments.yml`)
- `Jekyll build + htmlproofer` (`build-check.yml`)
- `Build site` (`preview.yml`)

`scripts/test_ci_lanes.py` fails if one of these names changes or its workflow gains a path filter. Do not require
`Publication gate unit tests`, `Fixed-clock embargo builds` or `Workflow lint (advisory)`: their workflows run only
for some paths, and a required check that does not run blocks the merge.

## What pushes to `main`

These use the Actions token. A rule that requires pull requests stops all of them unless it lets them through.

| Workflow | Writes | How it pushes |
| --- | --- | --- |
| `audio.yml` | `_data/audio.yml`, `audio/` | `scripts/push_with_retry.sh` |
| `broadsheet.yml` | `print/<month>.pdf` | `scripts/push_with_retry.sh` |
| `list-bundles.yml` | `lists/` | `scripts/push_with_retry.sh` |
| `broadsheet-vrt.yml` | print baselines, on a manual refresh | `scripts/push_with_retry.sh` |
| `timestamps.yml` | `.ots` proofs and `_data/timestamps.yml` | `git push origin HEAD:main` |
| `experiments.yml` | `methodology/evidence/` | `scripts/archive_evidence_with_retry.sh` |

`screenshot-baselines.yml` and the visual report of `preview.yml` push to their own branches (`screenshot-baselines`,
`pr-screenshots`), so scope any rule to `refs/heads/main`.

## Before enforcing

1. Create the ruleset in evaluate mode, for `refs/heads/main` only.
2. Let each writer above push once and read the rule insights.
3. Give the writers a bypass, or move them to pull requests, and only then enforce.
