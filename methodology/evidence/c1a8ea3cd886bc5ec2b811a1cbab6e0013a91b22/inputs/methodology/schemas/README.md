# Research record schemas

These JSON Schema files describe the records that bind a study to its
protocol, its evidence and its article (#126, with the claim contract of
#124). Protocols are enforced: `scripts/run_experiments.py` checks every
protocol file before it reproduces any study (see below). Claims v2 is
enforced too: `verify_article()` checks every registered study's
`claims.json` against its article (rules 1 to 5), and
`unregistered_research_articles()` rejects a research article that has no
registered study. Edition manifests are not enforced yet.

- [`claims.schema.json`](claims.schema.json): claim bindings, version 2,
  saying which numbers in an article are bound to which result fields. Read
  from `methodology/<study>/claims.json`.
- [`protocol.schema.json`](protocol.schema.json): a registered protocol
  version, `methodology/<study>/protocol/v<N>.json`.
- [`edition.schema.json`](edition.schema.json): a research edition manifest,
  `methodology/editions/<study>/v<MAJOR>.<MINOR>/edition.json`.
- [`case-ledger.schema.json`](case-ledger.schema.json): one line of a case
  ledger (JSON Lines, one line per planned case), the file named by
  `edition.case_ledger.path`.

`examples/` holds one valid and at least two invalid instances per schema.
The invalid ones show what is rejected. The valid ones are
[claims](examples/claims.valid.json), [protocol](examples/protocol.valid.json),
[edition](examples/edition.valid.json) and
[case-ledger line](examples/case-ledger.valid.json).

## Validating

`scripts/experiment_evidence.py` validates with the standard library only:

```python
evidence.validate(instance, schema)        # raises ValueError naming each JSON path
evidence.schema_errors(instance, schema)   # returns the messages instead
evidence.check_schema(schema)              # rejects keywords the validator does not implement
```

The schemas use only this subset of JSON Schema 2020-12: `type`, `required`,
`properties`, `additionalProperties`, `enum`, `const`, `pattern`, `items`,
`minItems`, `minLength`, `minimum` and `oneOf`, plus the annotations
`$schema`, `$id`, `$comment`, `title` and `description`. A test fails if a
schema uses any other keyword. Any standard validator gives the same answers
on these files. Patterns use only syntax that ECMA-262 and Python's `re` read
alike: character classes, `[0-9]` instead of `\d`, groups, quantifiers and
lookahead. `integer` excludes booleans and floats. `const` and `enum` compare
JSON types, so `true` never equals `1`.

## Canonical JSON and the edition digest

`edition_digest` is the SHA-256 of the UTF-8 bytes of

```python
json.dumps(manifest["edition"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
```

The `edition` section may contain only objects, arrays, strings, integers,
booleans and null. Every numeric field is an `integer`, and decimals such as a
precision target are strings, so no float formatting is involved. For that set
of values the output should equal RFC 8785 canonical JSON. A test recomputes
the digest of [`examples/edition.valid.json`](examples/edition.valid.json).
Filling in the `release` section never changes the digest.

## Identifiers

- Case IDs and pair IDs: a letter or digit, then up to 63 letters, digits,
  `.`, `_` or `-` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). Fixed here so that
  protocols can name cases before any harness exists.
- Study names: lowercase words joined by single hyphens, equal to the
  directory under `methodology/`.
- Paths: repository-relative, with no leading `/` or `.` and no `..` segment.
- Times: RFC 3339 with seconds and an explicit offset. No time is typed by
  hand. Each comes from git, the Actions API or the job that recorded it.

## Number tokens in headline regions

With `"status": "bound"`, every number in an article's title, subtitle and
excerpt must be a bound claim or be listed in `context_numerals`. A number is:

- a digit token: an optional sign, digits with optional thousands separators
  and a decimal part, then an optional `%` or ordinal suffix (`st`, `nd`,
  `rd`, `th`);
- a number word: the cardinals zero to ninety-nine, `hundred`, `thousand`,
  `million`, `half`, `third(s)`, `quarter(s)`, `twice` and `double(d)`.

A word such as "one" that is not a count is listed in `context_numerals` with
a reason. A number written any other way ("a couple of") is outside the
machine check and stays with the editor.

## Rules that span fields or files

A schema checks one file. These rules relate two fields or two files, so they
are code. The pull request named in brackets adds each rule.

Claims (#124):

1. Every registered study has a `claims.json`. `study` equals its directory,
   and `article_slug` equals `study` unless the status is `no_article`.
2. `partial` and `legacy_unbound` are allowed only for the study names
   frozen in `experiment_evidence.py`, and never when the article is in
   `_posts/`. Both sets have been empty since A10, so every registered study
   with an article is `bound`. A `legacy_unbound` file has an empty `claims`
   object, and its article has no marker.
3. Every name in `primary` is a key of `claims` and has a `domain`. A primary
   claim's displayed text includes its unit, and also its denominator when
   it is a `ratio`.
4. Every `{"claim": …}` in a table, every `context_tables` entry and every
   figure's `data_table` names something that exists. A figure's `asset`,
   when declared, is a normalised path under `images/experiments/` naming a
   committed file (#130). It is an evidence input: the receipt's `inputs`
   and the archived package hold its digest and bytes, and an edition
   records them in `figures[]`. The edition checks hold the asset to the
   package (rule 4 of `experiment_edition.py`) and report a changed asset
   as stale, like the article (its rule 5). A `no_article` study declares
   no figures.
5. A `percent` with a `denominator` shows field ÷ denominator × 100; without
   one, its field is already a fraction of one (a probability such as
   `81/1000`) and shows as field × 100. `rounding.mode: "exact"` fails if any
   digit would be dropped. A `labels`
   map must cover every value the result holds.

Protocols (#126). `verify_protocols()` in `scripts/experiment_evidence.py`
enforces rules 6 to 10 on every `methodology/*/protocol/v*.json`,
including folders whose study is not yet in `STUDIES`. Each such file is
also an evidence input, so the package archived for the merge that adds a
protocol holds its bytes and the run that recorded it. That package is the
registration witness.

6. `study` equals the directory, and `version` equals `N` in `v<N>.json`.
   `supersedes.version` is `version - 1`, and `supersedes.sha256` is the
   digest of that file.
7. A protocol file never changes or disappears after it first reaches main.
   An amendment is a new version. "Reaches main" means a commit on the
   first-parent line of `origin/main` (of `HEAD` when the checkout has no
   `origin/main`, as on main itself or in a replay) adds the file. Edits
   inside the registering pull request are harmless. The check compares
   blob IDs, so it needs the git history that the `reproduce` job fetches.
8. `primary_metric.claims` equals the `primary` list of the study's
   `claims.json`, in the same order. (Added with claims v2, #124.) Only the
   highest protocol version binds, since it supersedes the earlier ones. A
   study with no `claims.json` yet, as when a protocol is registered before
   its harness, passes. On a mismatch, `claims.json` changes: the registered
   protocol cannot, short of adding the next version.
9. `inclusion.kind: "fixed_cases"` lists exactly `planned_cases` cases.
   `"sample"` has a non-null `seed_derivation`. Case IDs are unique.
10. A `confirmatory` protocol whose `inputs` already exist in the repository
    sets `data_exposure`.
11. Every commit named in `seed_derivation.depends_on` was merged through
    GitHub with a verified signature, and the API response is committed.
    (Needs the GitHub API, so it runs in the intake and release tools of
    #129 and #127, not in the offline suite.)

Editions (#126, the edition tool PR):

12. `edition_digest` matches the canonical JSON of `edition`. Once `release`
    is set on main, `edition` and `edition_digest` never change.
13. `class` equals the protocol's class. The protocol and package digests
    match the files. The registering commit and its run come before every
    run listed in `runs`.
14. `case_ledger.planned` equals `completed + censored + failed + missing`,
    the protocol's `planned_cases` and the ledger's line count. `missing` is
    0. Every excluded case names an exclusion declared in the protocol, and
    the result's denominator equals `planned_denominator`. When an enumerated
    ledger records `counts_field` (`build --case-counts`), its `completed` and
    `censored` equal the sums of that result field's per-cell counts.
15. Attempt numbers have no gaps, and exactly one run has the role `primary`.
16. Every decision in `release` cites `edition_digest`. Neither `approver`
    nor `reviewer` is among `authors`, except the owner while no second editor
    exists: that decision sets `independent` to false and `disclosure` to
    "approved by the author as owner; no independent approver" (approval) or
    "reviewed by the author as owner; no independent reviewer" (methods
    review). `independent` absent means true, and `disclosure` is present only
    when it is false. `.github/research-desk/people.json` names the `owner` and
    the `second_editors`. `published_at` follows the approval. An exploratory
    or rehearsal edition never has a `release` section. `release.data_license`
    is `"CC0-1.0"`: generated evidence data is CC0 1.0 (owner decision 12,
    #123), and every release bundle carries the repository's `LICENSE-DATA`.
17. For a sampled study, the result's `seed_commit` equals the protocol's
    registration commit.

## Changing a schema

The evidence-contract owner changes these files, and the second editor
approves every change. While no second editor exists
(`second_editors` in `.github/research-desk/people.json` is empty), the
repository owner approves them. After the first merge, any change is a new
pull request with written agreement from the release maintainer and the
workflow owner. Changes are additive where possible. A breaking change raises
`schema_version`.
