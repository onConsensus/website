<!--
Research pull request: a new study, a protocol, a change to a study's method,
inputs or result, an edition, or a research article. Open it with
?template=research.md (see CONTRIBUTING.md, "Research pull requests").
Fill in every section; write "none" rather than deleting one.
-->

## What & why

<!-- One paragraph: what this PR changes in the study or article, and why. -->

## Study and protocol

- Study: `methodology/<study>/`
- Class: <!-- exploratory | retrospective | confirmatory | independent_replication -->
- Protocol: `methodology/<study>/protocol/v<N>.json`, SHA-256 `<hex>` <!-- or "none registered" -->
- Registered by: <!-- this PR, or the commit that merged it -->
- Edition: <!-- methodology/editions/<study>/v<M>.<m>/edition.json and its edition_digest, or "none" -->

## Narrowest claim

<!-- Quote the protocol's narrowest_claim, or the one sentence this PR supports. Then list what must not be claimed. -->

## Deviations from the protocol

<!-- Each difference between what ran and what the protocol says, with the reason. "None" if there are none. -->

## Checks run

<!-- Each command and its result, as run on this branch. Say which checks were not run and why. -->

- [ ] `python3 scripts/run_experiments.py --study <study>`: <!-- result -->
- [ ] `python3 -I -m unittest discover -s scripts -p 'test_*.py'`: <!-- result -->
- [ ] `python3 -I scripts/experiment_edition.py verify <manifest>` (when an edition is added or changed), and `verify <manifest> --for-release` for a release candidate: <!-- result -->
- [ ] `JEKYLL_ENV=production bundle exec jekyll build` (when the article or a template changes): <!-- result -->

## Evidence

<!-- The Actions run of this PR's head, the package path methodology/evidence/<commit>/ once archived, and any committed provenance/ records. Run pages expire; the package and provenance/ are what stays. -->

## Reported numbers, recounted by hand

<!-- For each number the article reports, recount it from result.json (field path, value, how it was counted). -->

| Article text | Result field | Recount |
|---|---|---|
| | | |

## Editorial sign-off

<!--
The editor signs off on the interpretation and on the unmarked prose. While no
second editor exists, the owner signs off, and a decision on their own article
is recorded as "approved by the author as owner; no independent approver" or
"reviewed by the author as owner; no independent reviewer".
-->

- [ ] Interpretation matches the narrowest claim and the protocol's limits.
- [ ] Unmarked body numerals: <!-- count from the receipt's claims.unmarked_body_numerals --> reviewed; none of them reports a result.
- [ ] Reviews skipped before merge are listed here and on the tracking issue as owed.
