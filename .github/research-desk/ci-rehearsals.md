# CI rehearsals, 23 December 2026

Hosted runs on a scratch branch, with a read-only token. Nothing was released, deployed or pushed to `main`. Run pages
and artifacts expire; this file keeps the results. Unit tests cover the same rules and run on every relevant change.

## Release graph (#279)

The real `research-release.yml`, dispatched with `mode=release` and `publish=no`, edition
`experiment-checkpoint-cadence` v1.0 at `54dcd84`. Its jobs, `needs` and `if:` were unchanged except for one added
fault in `unit_tests`. The copy had no environment, no write permission and no release step. It accepted the scratch
branch, and it assembled in dry-run mode because the candidate was not on `main` and has no review records.

| Case | Run | `unit_tests` | `assemble`, `replay` | `promote` |
| --- | --- | --- | --- | --- |
| Test job fails | [51343681059](https://github.com/onConsensus/website/actions/runs/51343681059) | failure | success | **skipped** |
| Test job cancelled, by its time limit | [51343699394](https://github.com/onConsensus/website/actions/runs/51343699394) | cancelled | success | **skipped** |
| Test job skipped | [51343719895](https://github.com/onConsensus/website/actions/runs/51343719895) | skipped | success | **skipped** |
| Fails once, then "Re-run failed jobs" | [51344468589](https://github.com/onConsensus/website/actions/runs/51344468589) | failure, then success | success, attempt 1 kept | attempt 1 skipped; attempt 2 ran and was **refused** |
| Unmodified file, dispatched from another branch | [51343567082](https://github.com/onConsensus/website/actions/runs/51343567082), dry-run | success | **refused**: not `main`; replay skipped | skipped |

In the re-run, `promote` was attempt 2 and still received replay attempt 1, the attempt named in the receipt. It
fetched both artifacts by ID and checked their digests. Then the real `approve` step stopped it: "no approval for
research-editorial on this run".

That a receipt from another run or attempt is refused is covered by `scripts/test_publication_release.py`, and by the
run of 22 December recorded on #279. **Not exercised:** the environment's approval prompt, and everything after an
approval. That needs the sandbox (#127).

## Broadsheet (#283, J3)

[Run 51342587555](https://github.com/onConsensus/website/actions/runs/51342587555): the steps of `broadsheet.yml`, with
the push replaced by a message.

| Case | Outcome |
| --- | --- |
| A month without posts (2026-01) | Skipped, with the notice "no posts in 2026-01" |
| A month with posts and a committed PDF (2026-04) | Rendered afresh and committed; reached the push |
| A month with posts and no committed PDF (2026-04, file removed) | Rendered and committed; reached the push |
| The renderer writes nothing | **Failed**: "2026-04 has posts but no PDF was rendered". The committed PDF did not pass for this run's |
| The renderer writes a file that is not a PDF | **Failed**, same message |
| Month `2026-13` | **Refused**: "month must be YYYY-MM" |

## Newer runtimes (#284, P3)

[Run 51343422749](https://github.com/onConsensus/website/actions/runs/51343422749) built the whole site, with its EPUBs
and PDFs, at one fixed clock under six setups. It compared every file by SHA-256, and every PDF by its text and page
images.

| Setup | Files that differ, of 4,501 | PDFs that differ, of 5 |
| --- | --- | --- |
| Ruby 3.2 and Node 20 (then in use), built twice | 1, `sitemap.xml` | 0 |
| Ruby 3.3 | the same file | 0 |
| Ruby 3.4 | the same file | 0 |
| Node 22 | the same file | 0 |
| Node 24 | the same file | 0 |

`sitemap.xml` holds the build's file times, so it differs between any two builds. The embargo and edition checks passed
in every setup, and `Gemfile.lock` did not change.

Ruby 3.2 reached the end of its support on 1 April 2026; 3.4 is in normal maintenance (ruby-lang.org's branch table,
read on 23 December 2026). Node 20 ended on 30 April 2026; 24 is supported until 30 April 2028 (Node's release
schedule, read on 25 December 2026).

**Decided by the owner on 23 December 2026:** move the site to Ruby 3.4 and Node 24, one at a time, by editing
`.ruby-version` and `.node-version`. Ruby goes first. The study runtimes (Python 3.12.12, Node 24.22.3, Go 1.27.4, Ruby 3.2 in the rendered-claims job) are
pinned in the study workflows on purpose. Leave them alone.

## Dependabot (#284, P5)

Every action is pinned to a commit and every tool to a version, so without Dependabot updates arrive only when somebody
makes them.

- **For it:** pinned actions stop getting security fixes. Dependabot can update a commit pin and its version comment.
- **Against it:** `experiments.yml`, `Gemfile` and `Gemfile.lock` are study inputs. Merging a bump there replays the
  studies and can archive a new evidence package. Bumping the visual tools changes the screenshots.
- **Decided by the owner on 23 December 2026:** `github-actions` only, monthly, in one grouped pull request, without
  auto-merge. `bundler` and `npm` stay manual. The configuration is `.github/dependabot.yml`.
- **Left out on purpose:** `experiments.yml`, because it is a study input. Its action pins get no update from
  Dependabot and must be updated by hand.
