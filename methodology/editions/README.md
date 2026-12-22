# Research editions

A research edition is one `(study, MAJOR.MINOR)` manifest. It pins a protocol
version, the evidence package archived for one source commit, the article and
`claims.json` bytes held in that package, and the runs that produced it
(#126). Its schema is
[`methodology/schemas/edition.schema.json`](../schemas/edition.schema.json).
The field meanings and the canonical JSON behind `edition_digest` are in
[`methodology/schemas/README.md`](../schemas/README.md).

- An **edition candidate** has `release: null`.
- A **rehearsal edition** has `edition.rehearsal: true`. It can never be
  released, and the tool refuses to write a `release` section into it.
- A **released edition** has `rehearsal: false` and a `release` section
  whose `published_at` is set. That section records `data_license:
  "CC0-1.0"`, and the release bundle carries a copy of `LICENSE-DATA`
  from the candidate commit, so a downloaded bundle states its terms
  (owner decision 12, #123).

## Layout

```
methodology/editions/<study>/v<MAJOR>.<MINOR>/
  edition.json     written by scripts/experiment_edition.py (build, release)
  provenance/      committed Actions API records the edition relies on
    runs/<run_id>.json
  review/          the reviewer's records (the owner; no second editor exists);
                   the one hand-written folder
  release/         approval.json, approval.sigstore.json and SHA256SUMS,
                   copied by `release` from the promote job's record
```

`_data/research_editions.json` is the derived index that Liquid and
`scripts/edition_gate.py` read. Only `experiment_edition.py` writes it, and a
test fails if it differs from what the manifests give.

## Commands

Run from the repository root with Python 3.12 or later and no packages.

```sh
# Save the Actions record of the run that archived the package, then build.
python3 scripts/collect_run_record.py RUN_ID --repository onConsensus/website \
  --out methodology/editions/STUDY/vM.m/provenance
python3 -I scripts/experiment_edition.py build --study STUDY --version M.m --source SHA [--rehearsal]
# A registered dispatch (role grid or confirmation) is listed beside the primary run; save its record first:
python3 scripts/collect_run_record.py DISPATCH_RUN_ID --repository onConsensus/website \
  --out methodology/editions/STUDY/vM.m/provenance
python3 -I scripts/experiment_edition.py build ... --dispatch confirmation DISPATCH_RUN_ID 'NOTE'

python3 -I scripts/experiment_edition.py verify methodology/editions/STUDY/vM.m/edition.json
# As the release gate checks a candidate (edition_release.py runs this before tagging):
python3 -I scripts/experiment_edition.py verify methodology/editions/STUDY/vM.m/edition.json --for-release
python3 -I scripts/experiment_edition.py digest methodology/editions/STUDY/vM.m/edition.json --check
python3 -I scripts/experiment_edition.py index --check

# After the promote job of research-release.yml, with its release-record artifact unpacked:
python3 -I scripts/experiment_edition.py release methodology/editions/STUDY/vM.m/edition.json --record DIR
```

`build` derives every field from the following sources. Nothing is typed by
hand, and the same inputs give the same bytes.

- **The repository:** the protocol and the commit that registered it, and the
  commit that archived the package.
- **The package and its receipt:** the result, the article and claims bytes,
  the controls and the bound values.
- **The committed Actions record of the run:** its times, actor and
  conclusion, and any earlier attempts.

## What `verify` rejects

The numbers follow the #126 plan.

1. **Manifest:**
   - a schema error;
   - an `edition_digest` that does not match the `edition` section;
   - a study or version that differs from the path;
   - an `edition` section changed after `release` was first set on main.
2. **Protocol:**
   - a protocol file that does not hash to `protocol.sha256`;
   - a protocol that differs from its copy in the source or registration
     package;
   - a protocol that changed after registration;
   - no registration package;
   - a registration commit, time or run that does not match git and the
     package.
3. **Class:**
   - an edition class that differs from the protocol class.
   - **Retrospective:** no `prior_exploration`, or no output that already
     existed at registration.
   - **Confirmatory:**
     - the registering commit changes other study files or the article;
     - an output already existed at registration;
     - the registration is not an earlier ancestor of the source;
     - a run started before registration;
     - the seeds depend on the registering commit.
   - **Exploratory:** any `release` section.
   - **Replication:** no original edition, or the same actor with no
     deviation recorded.
   - **Sampled study (K4):** `result.seed_commit` differs from the
     registration commit.
4. **Package:**
   - the package fails `verify_package`;
   - the manifest, receipt or result digest differs;
   - a control is not `true`;
   - `analysis.scripts`, `analysis.command` or `replay` differs from what
     `build` derives from the package;
   - the primary run is not the run that archived the package;
   - a pinned figure (`figures[]` with a `path`) whose path is not a
     normalised path under `images/experiments/`, whose digest differs from
     the package receipt's input or from the package's `inputs/` copy, or a
     figure with a path and no digest (or the reverse).
5. **Article:**
   - a `no_article` edition that records figures (a figure belongs to an
     article; `claims.json` refuses one too);
   - the package's article or claims copy differs from the recorded digests;
   - a primary claim's expected text differs from the package receipt;
   - the list of primary claims, the figures, the slug, the binding count or
     `unmarked_body_numerals` differs from the package's `claims.json` and
     receipt (a receipt from before the claims block holds no such count);
   - for a candidate checked with `verify --for-release` (the release gate),
     the current article, `claims.json` or a pinned figure asset no longer
     hashes to the recorded digest: a stale candidate must be rebuilt before
     release. A plain `verify` reports it only as a warning, because the
     rebuild needs the archived package of the merge that changed the
     article and so cannot land in the same pull request as the edit. For a
     released edition it is also a warning: it is held to its package, and
     the publication gate restores the approved bytes, pinned figures
     included. Before it changes any file, the enforcing gate fails closed
     on a symlink in `_posts`, `_data`, `timestamps`, `methodology` or
     `images` (and, when it withholds a post, anywhere in the repository
     outside `.git` and the build, cache and vendor folders, `_drafts`
     included), and
     on a figure path that is not a normalised path under
     `images/experiments/`. Each write also refuses a symlink at, or on the
     way to, its own path: the article and its `.ots` proof,
     `methodology/<study>/` files, figures, withheld posts and their derived
     files, `_data/audio.yml` and the appendix data. The proof's source in
     `timestamps/history/` is read, not written, and is refused the same way.
     Derived files are not taken from `tests/_research_editions`, the
     gate's own fixtures, which Jekyll does not serve. Every other folder is
     searched, including underscore folders inside collections such as
     `_papers/`, which Jekyll does serve.
   - for a candidate checked with `verify --for-release`, the pinned article
     still holds a draft marker: `TO WRITE`, `TO CHECK`, `TO RECORD` or
     `TO DRAW`, in capitals, HTML comments included. A plain `verify` reports
     it as a warning. A released edition is not checked for them.
   - For a candidate, a difference in today's checker output is a warning.
6. **Cases and denominator:**
   - `planned` is not the sum of the outcomes, or differs from the protocol;
   - missing cases;
   - the case ledger file's rows, statuses or case IDs disagree;
   - for an enumerated ledger built with `--case-counts`, the completed and
     censored counts differ from the `case_ledger.counts_field` the package
     result reports;
   - the result denominator differs from the planned one;
   - a primary claim uses another denominator.
7. **Exclusions:** an excluded case whose rule the protocol does not declare.
8. **Runs:**
   - an attempt listed without its predecessors;
   - the same run attempt listed twice, under one role or two;
   - not exactly one primary run;
   - a non-primary run with no note;
   - the primary run's entries, or the run dates, differ from what `build`
     derives from its committed Actions record. If that record is missing, a
     plain `verify` warns and `verify --for-release` fails;
   - for registered dispatches (roles `grid` and `confirmation`):
     - a dispatch run whose Actions record is not committed in the edition's
       `provenance/runs/`, or whose entries differ from what `build` derives
       from that record;
     - when the rows of the pinned case ledger name runs: confirmation runs
       that are not exactly those runs, or one of those runs listed under
       another role. An unreleased edition with no dispatch entry at all (a
       candidate built before these roles existed) that lists no confirmation
       run only gets a warning, until it is rebuilt with
       `--dispatch confirmation`; any other edition without its confirmation
       run fails. `verify --for-release`, which the release gate runs, turns
       that warning into a failure, so such a candidate cannot be released.
       It does the same for rule 5's stale article, claims or figure asset, and
       for its draft markers;
       other warnings, such as rule 5's checker drift, are not affected;
     - a dispatch record that is not the record of that run (its `run_id` or
       an attempt's `id`), or that is malformed, and a ledger `run_id` that is
       not a GitHub Actions run id.
   - `build --dispatch` reads records only from the edition's own
     `provenance/` folder, the one `verify` checks. The --dispatch NOTE, the
     `--deviation` text and the `--supersedes` NOTICE are the only hand-typed
     inputs; `verify` checks that a note is present, not what it says.
9. **Release:**
   - a decision citing another digest;
   - an approver or methods reviewer who is an author. The one exception is
     the owner, while no second editor exists (owner decisions): the decision
     records `independent: false` and the exact `disclosure`, "approved by the
     author as owner; no independent approver" or "reviewed by the author as
     owner; no independent reviewer". When `.github/research-desk/people.json`
     is present, the person must be its `owner` and `second_editors` must be
     empty, read as the file stood when `release` was first set on main, so
     naming a second editor later does not void a past decision;
   - `independent: false` or a `disclosure` on a decision whose person is not
     an author;
   - a methods review of `accept_with_limits` that states no `limits`. The
     release section copies them from `methods-review.json`, and the article's
     appendix lists them;
   - a replay that did not match;
   - `published_at` that is null or earlier than the approval;
   - a minor version without `supersedes`;
   - a `supersedes` naming a digest no manifest has;
   - a rehearsal with a `release` section (K9);
   - a publication more than `SLIP_DAYS` (7) days after the article's
     `date:`. That needs a new minor version with the corrected date (owner
     decision 14; the owner set the number at seven).

Checks that read git history pass trivially when the history does not reach
the commits they need, as in a one-commit replay checkout.

The check that `runs[]` omits no attempt needs the Actions API, so it is
`edition_release.py check-runs` (B9), not `verify`.
