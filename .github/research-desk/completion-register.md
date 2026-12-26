# Completion register

**As of 25 December 2026, `main` at `e3945eb`.** This file says what is done, what is open and who can do it, for every
issue of the final completion programme. AI sessions keep it. It records no review and no approval: those exist only
where the owner posted them.

The programme began with 20 open issues. #279, #280 and #282 to #285 are closed; 14 are open. Each of those waits for
the owner in some part, or for issues that do.

## What only the owner can do

In order of effect. Each row can be done alone.

| # | Action | Why nobody else can | Do this | Blocks |
| ---: | --- | --- | --- | --- |
| 1 | Authorise the sweep | The check accepts only a comment typed by the owner on github.com | Review, then post the comment in [apportionment-ties.md](owner-reviews/apportionment-ties.md) on #131 | All of #131 |
| 2 | Run the fresh-seed replication, once | The protocol names the owner | Two commands in [participation.md](owner-reviews/participation.md) | #133 |
| 3 | Rewrite four drafts, as decided on 23 December | The prose is AI-drafted; the standards ask for a human-written edition | [rewriting.md](owner-reviews/rewriting.md): #130, #132, #133, #134; set each `date:` in the same edit | Every release |
| 4 | Release #132, or move its date again | The owner dated the article 15 January 2027. After 22 January (UTC) a release fails the seven-day rule | Needs the rewrite and questions 1 to 6 of its review pack first | #132 |
| 5 | Certify the release path | Needs administrator rights and approvals | [Below](#release-path-127) | Every release |
| 6 | Do the written reviews | They are recorded as owed by the owner | [The packs](owner-reviews/README.md), one comment each | #124, #126, #129 to #134 |
| 7 | Replay in a new Codespace | Needs a person, and a public research image | [licences-and-pilots.md](owner-reviews/licences-and-pilots.md) | #128, and R1 of #127 |
| 8 | Confirm five licences and the RFC 8032 vectors | `confirmed_by` names a person who read them | [licences-and-pilots.md](owner-reviews/licences-and-pilots.md) | #128 |
| 9 | Test on real devices | No session has a phone or a screen reader | [Checklist below](#device-checklist-9-36) | #9, #36 |

### Release path (#127)

1. Run the settings audit and post its output on #127:

   ```bash
   scripts/audit_release_settings.sh onConsensus/website > audit.json
   ```

   Expected: an environment `research-editorial`, limited to `main`, with you as required reviewer, "prevent
   self-review" off, administrator bypass off and no secrets. Immutable releases on (seen on 23 December).
2. Create a public sandbox copy, and name it on #127. It needs the same environment and immutable releases. Sessions
   may work only in repositories you add.
3. R8 and S7 need a second account. **Decided by the owner on 23 December 2026:** both are recorded as "not run: no
   second account", and the unit tests stand as the evidence. No account is created for it.

### Settings (#284)

All three were decided by the owner on 23 December 2026.

| Subject | Decision | Effect |
| --- | --- | --- |
| Ruby 3.4 and Node 24 for the site | Yes, one at a time | Done: #316, then #320 |
| Dependabot | GitHub Actions only, monthly, grouped, no auto-merge | `bundler`, `npm` and the actions in `experiments.yml` stay manual, because changes there replay the studies |
| Required checks on `main` | Not yet. Decide again when S11 of #127 has shown whether the five bots can still push | [branch-protection.md](branch-protection.md) |

### Device checklist (#9, #36)

On an iPhone in Safari and an Android phone in Chrome. Note the model, system version and date.

1. Open the front page, a long article with mathematics, `/verify/` and `/glossary/`. Nothing scrolls sideways except
   wide tables and formulas inside their own box.
2. Open the menu and the search, and type. The keyboard hides neither the field nor the first results.
3. Turn the phone, and an iPad if you have one. The page fits after each turn.
4. Set the largest text size in the system or browser. All text stays readable.
5. In an article, open a citation, go back, open the contents and jump to a section. The heading is not hidden.
6. With VoiceOver or TalkBack, read the masthead, one heading list, one table and one formula. Each has a sensible name.

## Register

"Done" is on `main`. Each merged pull request ran its own checks. Test commands run from the repository root unless a
folder is named.

### #279 · Release tests before promotion

- **Asked:** a failed, cancelled or skipped test blocks promotion; a re-run keeps the replay's attempt; rollback with a
  fixture is refused.
- **Done:** #305, #306. All cases rehearsed on GitHub with the real job graph; results in [ci-rehearsals.md](ci-rehearsals.md).
- **Open:** nothing in the repository. The approval prompt itself is S1 to S13 of #127.
- **Test:** `cd scripts && python3 -m unittest test_publication_release.py` → 100 pass.
- **Closed** on 23 December 2026, with the evidence in the last comment.

### #280 · Study changes reach science; archive retry

- **Asked:** every study change is classified, also renames and non-ASCII names; a rejected push keeps competing commits
  and regenerates the evidence; layout checks run on pull requests.
- **Done:** #305, #307. [Run 51177058700](https://github.com/onConsensus/website/actions/runs/51177058700) rehearsed
  the retry. Its red job was a wrong expectation of the rehearsal: the archiver links a package only when all inputs
  match, which is the safe rule. No production rule changed. The mobile and transfer checks have run on #308 to #310.
- **Open:** nothing. A rejected push has not yet happened on `main`.
- **Test:** `python3 -m unittest scripts/test_ci_lanes.py`; `cd scripts && python3 -m unittest test_publication_archive.py`.
- **Closed** on 23 December 2026, with the evidence in the last comment.

### #282 · Files that readers receive

- **Asked:** check the served files after publishing; roll back to a known artifact; refuse a missing, expired or
  withdrawn one.
- **Done:** #305, #306, #307. Drills on GitHub: known good
  [51341485547](https://github.com/onConsensus/website/actions/runs/51341485547) passed, missing
  [51341778491](https://github.com/onConsensus/website/actions/runs/51341778491) refused. Nothing was deployed. Expired and
  withdrawn artifacts: unit tests only.
- **Decided by the owner:** the 14-file set stays; a red `postverify` is an alarm only; older sites from before a lift
  are allowed.
- **Test:** `python3 -m unittest scripts/test_publication_gate.py` → 306 pass (needs the Ruby bundle).
- **Closed** on 23 December 2026, with the evidence in the last comment.

### #283 · Rarely run workflows

- **Asked:** J1 to J7 of the audit: a workflow that produces nothing must fail.
- **Done:** #305 to #307. On `main` since then: list bundles
  [51110197572](https://github.com/onConsensus/website/actions/runs/51110197572), narration
  [51172952211](https://github.com/onConsensus/website/actions/runs/51172952211) (12 skipped, nothing generated, no paid
  call) and timestamps [51308911288](https://github.com/onConsensus/website/actions/runs/51308911288), all green. Broadsheet
  rehearsed in six cases (#310); its next real run is 1 January 2027.
- **Decided by the owner:** router checks stay separate; no schedule for external links.
- **Closed** on 23 December 2026, with the evidence in the last comment.

### #284 · CI controls

- **Asked:** time limits, pins, locked tools, least privilege, linting, updates, required checks.
- **Done:** #305, #306; time limits for every job in #310.
- **Also done:** Ruby 3.4 (#316), Node 24 (#320), Dependabot (#317) and the packaging fix its first pull request
  needed (#321, #322). The three decisions are made.
- **By hand:** the action pins in `experiments.yml`, which Dependabot skips.
- **Test:** `actionlint`; `python3 -m unittest scripts/test_ci_lanes.py`.
- **Closed** on 25 December 2026, with the evidence in the last comment.

### #285 · CI audit

- **Asked:** every audit claim is handled, or left with a reason.
- **Done:** 26 of 26 claims are assigned: R1 to R3 → #279, S1 to S3 → #280, V1 to V3 → #281, C1 and C2 → #278, C3 → #282,
  C4 → timestamps guard in #305, J1 to J7 → #283, P1 to P6 → #284. #278 and #281 are closed as completed, and their
  workflows are green on `main`.
- **Closed** on 25 December 2026, with the evidence in the last comment.

### #124 · Evidence for rendered claims

- **Done:** A2 to A10 and #304, listed on the issue. The audit in [claims.md](owner-reviews/claims.md) covers all 21 registered studies: 0 problems,
  and five kinds of fault are refused for every bound study.
- **Open, owner:** claim approvals, denominators and domains (A2 to A10); the smoke pull requests before the first release.
- **Test:** `python3 -I .github/research-desk/owner-reviews/audit_claims.py`.

### #125 · Gate on the reviewed package

- **Done:** #174, #177, #181, #187, #193, #304. The rehearsal site of run 47889108234 was downloaded and inspected on 23
  December by [run 51347031383](https://github.com/onConsensus/website/actions/runs/51347031383): the digest equals the
  recorded one, 2,904 files, toy edition 1.0 present, embargo check passed. The same bytes are kept there until 23 March 2027.
- **Open, owner:** the review of the deploy graph (B5): `decide → build → verify → publish → postverify`, where only
  `publish` can write to Pages. The sandbox rollback drill (B14) needs the sandbox.

### #126 · Protocols and editions

- **Done:** #293, #303, #304. `main` holds six protocols, each unchanged since registration. The index is up to date.
- **Open, owner:** [council-handover.md](owner-reviews/council-handover.md).
- **Test:** `python3 -I scripts/experiment_edition.py index --check`.

### #127 · Releases and corrections

- **Done:** R2, R3, R4 and R10 passed; R5 passed locally. See
  [the rehearsal record](rehearsals/2026-12-council-handover.md).
- **Open:** R1, R6 to R9 and S1 to S13. All need the owner's settings, a sandbox or a second account.
- **Never:** the council-handover edition is not published anywhere.

### #128 · Fresh Codespace

- **Done:** pinned container, staged modules, offline replay. All module and licence digests verified on 23 December.
- **Open, owner:** the package's visibility, the Codespace replay, five licences, the RFC vectors.
- **Test:** `python3 scripts/stage_go_modules.py verify`.

### #129 · Bounded dispatch

- **Done:** #145, #157, #196 and the pilots. Three records re-verified offline; 135 intake tests pass.
- **Open, owner:** approve the three records.

### #130 · Validator return

- **Done:** the held-out run and its approval (#230, #233), the figure and mechanism (#252, #309), and a candidate that
  passes the release check (#311).
- **Open, owner:** [validator-return.md](owner-reviews/validator-return.md), the rewrite and a new date.

### #131 · Apportionment ties

- **Done:** protocol, implementation, dispatch tooling (#294).
- **Open:** the go-ahead, then the sweep, the article and the edition. **The sweep has never run.**

### #132 · Checkpoint cadence

- **Done:** candidate v1.0 and an independent recount (#308).
- **Stale:** #314 changed the article, and the owner will rewrite it, so candidate v1.0 must be rebuilt from the new text.
- **Open, owner:** [checkpoint-cadence.md](owner-reviews/checkpoint-cadence.md): questions 1 to 6, and
  the rewrite.

### #133 · Participation

- **Done:** protocol, implementation, bound draft (#299), recount.
- **Open:** the owner's replication, rewrite and reviews; then the first candidate.

### #134 · Penguin schedules

- **Done:** protocol, result, drafted prose (#299), recount.
- **Open, owner:** [penguin-shift-ranking.md](owner-reviews/penguin-shift-ranking.md). The candidate on `main` is stale
  until the rewrite is done.

### #9 and #36 · Mobile and redesign

- **Done:** #15, #45, #46, #307. On 23 December every page (306) was measured at eight widths, with open details, in
  landscape and at 200% text. At 200% text 17 pages were too wide on a phone. The fix is #313.
- **Open, owner:** real iPhone and Android, and a screen reader. Browser engines on Linux are not iOS Safari.
- **Open, minor:** when a window grows from 768 to 1024 px, the header's Follow button can stick out by 20 px in WebKit and
  Firefox. In WebKit it hit 48 of 77 sampled pages of `main`; 45 were right after 0.3 seconds. Pages loaded at that width
  fit. Cause unknown. See [run 51350469758](https://github.com/onConsensus/website/actions/runs/51350469758), and step 3 of
  the device checklist.
- **Test:** `node tests/mobile/check_mobile.js` after a production build.

### #123 · Research desk

- **Closure:** after #124 to #134. Not before.

## To continue

1. Check which of the pull requests below have merged, and bring this file up to date.
2. Close an issue only with a comment that lists its evidence, and only if its "Open" line is empty.
3. After a merge that changes a study input, wait for the new package before building an edition.
4. Before any release: `experiment_edition.py verify … --for-release`, then `research-release.yml` in `dry-run`.

| Pull request | For | State |
| --- | --- | --- |
| #310 | #279, #282, #283, #284 | Merged; `main` green |
| #311 | #130 | Merged; the candidate still passes the release check |
| #312 | This file and the review packs | Merged on 23 December. The packs still need human review. |
| #313 | #9, text at 200% | Merged |
| #315 | #132, its date and the decision to rewrite | Merged |
| #316, #317, #320 to #322 | #284 | Merged; `main` green |

Scratch branches that only the owner can delete: `claude/ci-rehearsal-179797561419243`,
`claude/ci-rehearsal-179797561419243-readme` and `claude/ci-rehearsal-179797561419243-study`. They must never be merged.

## Compare an edition with current study evidence

From the root of a clean checkout, record the revision and compare one **explicit** study and version.

```sh
git rev-parse HEAD
python3 -I .github/research-desk/compare_edition.py experiment-council-handover 1.0
python3 -I .github/research-desk/test_compare_edition.py
```

The command reads only `_data/research_editions.json` and `_data/experiment_evidence.json`.
It prints the edition package and indexed status alongside the current study package and run ID.
Compare `same_package` and `same_result_digest` separately. Equal result digests can occur across different
commits. That alone establishes neither independent reproduction nor publication. Missing or inconsistent
comparison fields return `NO_DECISION` and exit 1. Check both entries and the exact version before retrying.

This is a local index comparison. It does not verify package bytes, signatures, reviewer identity or what readers
can see. For the authoritative manifest and release checks, follow the
[research edition procedures](../../methodology/editions/README.md).
