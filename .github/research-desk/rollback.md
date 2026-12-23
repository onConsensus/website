# Rolling back the published site (B14, #125)

Two ways back, and they are meant to be used together:

1. **Durable: revert the publication commit on `main`.** The next `deploy` run builds and serves the previous
   approved version. This is the rollback that lasts.
2. **Fast: redeploy an exact, reviewed artifact.** A `deploy` dispatch with `rollback_run_id` puts back the
   bytes an earlier deploy served, after checking them again. It lasts **only until the next deploy**: the
   cron runs at :07 and :37, and any push to `main` deploys too. So it buys at most about 30 minutes. Always
   follow it with step 1.

## What is kept

Each `deploy` run whose `verify` job finds that the edition list in `research-editions.json` differs from the
served one keeps its verified Pages artifact and its deploy record as `reviewed-site-<site_commit>`, for 90
days (the most a public repository allows). Runs that change no edition keep nothing. If the served list
cannot be read, the artifact is kept.

To list the runs that kept one (first 100 artifacts; add `&page=2` and so on for more):

```bash
gh api "repos/onConsensus/website/actions/artifacts?per_page=100" --jq '.artifacts[] | select(.name | startswith("reviewed-site-")) | [.name, .workflow_run.id, .expires_at, .expired] | @tsv'
```

## Running a rollback

Actions → `deploy` → Run workflow, branch `main`, with `rollback_run_id` set to the run ID. Leave `fixture`
empty. Set `publish` to false first for a dry run: every check runs and nothing is deployed.

```bash
gh workflow run deploy.yml --ref main -f rollback_run_id=RUN_ID -f publish=false
```

```bash
gh workflow run deploy.yml --ref main -f rollback_run_id=RUN_ID
```

The `rollback` job refuses, and nothing is deployed, when:

- the run is not a `deploy.yml` run on `main` of this repository, kept no `reviewed-site-*` artifact, or its
  artifact has expired;
- the artifact's files differ from that run's deploy record (a tampered or truncated artifact);
- the artifact lists an edition whose manifest on `main` is missing, has another `edition_digest`, is no longer
  released, is marked `withdrawn`, or is superseded by a version that is a withdrawal;
- a sealed post's body would show at the current clock, checked with the embargo data that build used and
  with `main`'s committed `_data/embargoes.yml`.

A site kept before an embargo lifted may come back (owner decision, 23 December 2026). It still shows that post's seal
page, so an article that is already public is hidden again until the next deploy. The job names each such post:
"lifted, but still sealed on this site". Anything still under embargo is checked as strictly as in a build.

Then `rollback_publish` deploys those bytes (refusing an artifact checked in another run attempt), and
`rollback_postverify` fetches the served `research-editions.json` and compares it with the artifact's.

## Afterwards

1. Revert the publication commit on `main` (or merge the fix) before the next cron, so the next deploy serves
   the same approved state.
2. Record the dispatch run, the run it rolled back to, and the served `research-editions.json` digests before
   and after on the tracking issue.

## The restoration drill

Run it after the first deploy that keeps a `reviewed-site-*` artifact, and again after any change to the rollback
jobs. Every step is a dispatch with `publish=false`, so nothing is deployed. For each, note the run link, the time from
dispatch to the end of the `rollback` job, and the outcome.

| Case | `rollback_run_id` | Expected |
| --- | --- | --- |
| Known good | the newest run in the list above with `expired` false | `rollback` succeeds and prints the file count and list digest; compare them with that run's `verify` log |
| Missing | a recent `deploy` run on `main` that is not in the list | refused: "kept no reviewed-site artifact" |
| Expired | a run whose artifact shows `expired` true | refused: "has expired" |
| Withdrawn | a run whose site lists an edition `main` has since withdrawn | refused: "withdrawn on main" |

A case that has no such run yet is recorded as not drilled; `scripts/test_publication_gate.py` covers all four on test
artifacts. When no kept artifact can be used, the fallback is the durable way back: revert the publication commit on
`main` and let `deploy` rebuild. Rehearse it by reverting on a branch and timing the pull request's `Build site` job.

### 22 December 2026

Dry runs from `main` at `e093d26`; nothing was deployed. Times run from dispatch to the end of the `rollback` job.

| Case | Run | Time | Outcome |
| --- | --- | --- | --- |
| Known good | [51186731825](https://github.com/onConsensus/website/actions/runs/51186731825), back to 47814155251 | 49 s | **Refused by the embargo check.** Before that: 2,566 files, list digest `950187a51c1aad1438deb7f6146b34b61bc9beef1d817ec207d6573454498a7d`, equal to that run's `verify` log; every edition still released |
| Missing | [51186928738](https://github.com/onConsensus/website/actions/runs/51186928738), back to 51172952447 | 27 s | Refused, but one step late: a pipe into `tee` hid the refusal, and the job stopped when the downloaded files were not a reviewed site. Fixed since: the step itself now fails |
| With a fixture (#279) | [51187060521](https://github.com/onConsensus/website/actions/runs/51187060521) | 19 s | Refused: "a rollback cannot use a fixture" |
| Expired, withdrawn | none | | Not drilled: no such run exists yet |

The known-good refusal had eight failures, all about the one essay whose embargo lifted on 15 December: the four sites
kept so far are from 7 December and still seal it. The owner decided on 23 December to allow such a rollback, and the
job now accepts it. The two cases were then drilled again, below.

### 23 December 2026

Dry runs from `main` at `496e155`, with publish off; nothing was deployed. Both behaved as intended.

| Case | Run | Time | Outcome |
| --- | --- | --- | --- |
| Known good | [51341485547](https://github.com/onConsensus/website/actions/runs/51341485547), back to 47814155251 | 86 s | **Passed.** 2,566 files, list digest `950187a51c1aad1438deb7f6146b34b61bc9beef1d817ec207d6573454498a7d`, the same as on 22 December; every edition still released. The job names the lifted essay that this site still seals. Publish jobs skipped |
| Missing | [51341778491](https://github.com/onConsensus/website/actions/runs/51341778491), back to 51172952447 | 19 s | **Refused** in the step that looks for the reviewed site: "run 51172952447 kept no reviewed-site artifact". No later step ran |
| Expired, withdrawn | none | | Still not drilled on GitHub, because no such run exists. Unit tests cover them (`scripts/test_publication_gate.py`) |

For comparison, the durable way back: the build job took 3 minutes in
[run 51187157291](https://github.com/onConsensus/website/actions/runs/51187157291).

## Not yet drilled

The plan's drill runs in a sandbox repository: deploy A, deploy B with fixture edition v1.1, roll back to A's
run ID and fetch the served manifest. No sandbox repository exists yet, so the run links belong here once it
has run. Also unconfirmed: that the pinned `deploy-pages` accepts the artifact this run re-uploads, which is
the documented behaviour (it deploys the `github-pages` artifact of its own run).
