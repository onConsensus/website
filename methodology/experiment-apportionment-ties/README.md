# Apportionment tie rules (#131)

Does the number of one-seat enlargements in which Hamilton's largest-remainder rule takes a seat from some
group depend on the deterministic tie rule? This folder implements the confirmatory protocol in
[`protocol/v1.json`](protocol/v1.json) (SHA-256
`b2461321c9cd6d690e3e2d6c2d05516955a5c7bae36916b5e0548f9cee9e86f3`). The protocol was registered on its own,
before any of this code existed, in ae4458a (#215). It holds the definitions, the hypothesis, the fourteen
controls, the compute path and the limits. Read it first. This README only explains how to run and check the
implementation.

The grid is partly scored. The parent study, [`experiment-apportionment`](../experiment-apportionment/experiment.py),
has already published 4,872 of the 261,145 transitions here (total 30, three groups, house sizes 3 to 15, ties by
label order). The protocol records this as `data_exposure: partly_scored`.

## What runs

**Grid.** Every ordered profile of positive integer weights with total W = 30 or 31 among n = 3 or 4 groups
(8,555 profiles), and every enlargement from h to h + 1 seats for h = 0 to W − 1 (261,145 transitions).

**Methods and rules.** Hamilton (largest remainder) and Jefferson (D'Hondt), each under four deterministic tie rules:

- `index`, label order (also called low-index);
- `high-index`, reverse label order, used only by controls;
- `larger-weight`, larger weights first, then label order;
- `smaller-weight`, smaller weights first, then label order.

For each transition the study also counts how many of the n! priority orders lose a seat, whether some pair of
tie-set members at h and h + 1 shows a loss, and the stratum:

- S0: no cutoff tie at either end;
- S1: ties only among equal-weight groups;
- S2: any other tie.

**Blocks.** The case-ledger unit is the block: one cell (W, n) at one house size h, with every ordered profile of
the cell, compared at h and h + 1. There are 122 blocks, with IDs such as `w31-n4-h03`. Every count and
denominator is over transitions, not blocks.

**Two paths** (protocol `stopping_rule` and limits, overview K13):

- The suite, in `reproduce` on every relevant pull request and on the main push, recomputes the 30 blocks of
  cell `w30-n3` (12,180 transitions). It also recomputes every sixteenth of the other 92 blocks and records only
  their digests. A pass takes about 5 s.
- The full sweep of all 122 blocks runs once, through `.github/workflows/bounded-dispatch.yml` with study
  `apportionment-ties`, profile `sweep`, on `main` with `protocol_sha256` set to the protocol's digest. Its
  record is committed later under `sweep/<run_id>/`. `experiment.py` then reads that record, binds every block
  table to the digest its ledger row records, and reports the sweep totals and H1. Until then `reported.sweep`
  says `not_run`.
- Only the owner dispatches the sweep, after an explicit go-ahead on #131. No code enforces "once": the
  workflow accepts any dispatch on `main` with the right digest. A dispatch that was not the registered one
  is still listed in the sweep record.
- The protocol allows a second dispatch only to replace blocks that failed by timeout or a lost runner. Here
  that means GitHub's **Re-run failed jobs** on the same workflow run, which keeps the run ID and records a new
  attempt. `case_ledger.py aggregate` reads one run ID, so a fresh dispatch is a second full sweep, not a
  replacement of failed blocks.
- Both profiles keep the protocol's `compute_ceiling` of 5 MiB compressed. That is lower than the global
  ceiling in `case_ledger.py`, and both the plan and the aggregate enforce it.

Profile `subgrid` rehearses the dispatch path on the 30 blocks of `w30-n3`, whose block digests are already
public in `result.json`. It needs no protocol digest.

## Files

| File | Role |
|---|---|
| `experiment.py` | The method: profiles, the two methods under each rule, their tie structure, one block (`--block ID`, canonical JSON on stdout) and the suite run (`--output`). Loads the parent's `experiment.py` by path, pinned by SHA-256, for the parent regression only. |
| `oracle.py` | The independent check. Generate-and-test over the closed-form conditions of each method, exact integer comparison, no sorting of remainders, no shared code. It builds each rule's priority order itself, from the rule's definition. A rule's choice is the lexicographically largest tie-set member in that order. |
| `cases.py` | The 122 planned blocks, the suite's subgrid and sample, and the independent counts (binomial coefficients, partitions) for `grid_counts`. |
| `result.json` | The digest-checked suite result. `reported.subgrid` holds the counts for cell `w30-n3`, by method, rule, stratum and cell, and `from_zero`, the 0 → 1 seat transitions on their own line. `reported.parent_overlap` holds the parent regression. `reported.suite_blocks` holds the SHA-256 of each recomputed block. `reported.sweep` holds the sweep totals once recorded. |
| `claims.json` | `no_article`: no article is bound yet (D3). It defines the three primary claims named in the protocol (`loss-index`, `loss-larger-weight`, `loss-smaller-weight`) and `loss-every-order`, over the sweep's 261,145 transitions. |
| `../../scripts/experiment-tools/tie_rules.py` | Downstream example: both methods at h and h + 1 under a chosen tie rule, with tie sets, stratum and losses under every named rule. |
| `../../scripts/experiment-tools/tie-vectors.json` | The same reports for 8 cases × 3 rule classes, for checking an implementation in another language. |

## Controls

Each control is a key in `checks`. A red control stops the run. Block-level controls are evaluated inside every
block. The suite covers its 36 blocks, and the sweep covers all 122: each block's output carries its own checks,
and the dispatch refuses a block with a false one.

| Control | Check |
|---|---|
| `grid_counts` | Per-cell profiles equal C(W − 1, n − 1), classes equal the partition count, and the totals are 8,555 / 261,145 / 269,700 / 586 / 17,885. The plan has 122 unique block IDs, and once a sweep record exists its ledger has 122 rows for 122 blocks. Before that, the ledger clause checks the plan only |
| `parent_regression` | On total 30, three groups, h = 3 to 15 under `index`, the recount reproduces 153 of 4,872 losses, 54 of 3,570 with no cutoff tie, 0 Jefferson losses and 416 of 5,278 Jefferson quota violations, as published. Every allocation equals the parent's `hamilton()` and `jefferson()` |
| `oracle_tie_sets_and_rule_choice` | At every allocation, both methods' tie sets equal the oracle's, and each rule's allocation, computed by its defining algorithm, is a member and equals the oracle's selection |
| `seat_conservation` | Every allocation sums to its house size |
| `hamilton_within_quota` | Every Hamilton allocation is between the lower and upper quota |
| `jefferson_house_monotone` | No Jefferson transition loses a seat under any of the n! priority orders |
| `prime_total_hamilton` | With W = 31, no Hamilton transition is in S2, and the three rule classes agree in every stratum |
| `label_symmetry` | `index` and `high-index` agree in every stratum, and every label-symmetric count over ordered profiles equals the sum over classes of orbit size times the class value |
| `order_sensitivity_needs_s2` | A transition on which two priority orders disagree is in S2 |
| `hamilton_period` | alloc(h + W) = alloc(h) + weights under each rule, for h = 0 to W |
| `fixtures` | `[6,6,2]` 10 → 11; `[2,6,22]` 7 → 8 with no cutoff tie; Jefferson `[1,1,28]` at 15 above its upper quota of 14; the three-member tie set of `[1,4,25]` at 10 |
| `subgrid_matches_sweep` | Each suite block's SHA-256 equals the sweep's for the same block. Before the sweep record exists, this has nothing to compare |
| `ledger_complete` | 122 unique planned blocks. With a sweep record, its ledger has each planned block once, completed, with run ID and attempt, and every table is bound to its digest |
| `reported_recomputed` | Every number in `reported.subgrid` and `reported.sweep` is recounted from the block tables by code that shares nothing with the summary. That covers losses by rule (the primary metric), the order counts, each cell's `rule_classes_equal`, the 0 → 1 line, the totals without the parent overlap, H1 and both smallest witnesses. Every supporting enumeration in the protocol matches |
| `from_zero_no_loss` | Required by the protocol's limits, in addition to its fourteen controls: no 0 → 1 seat transition is a loss under any rule or any priority order, in every block and on the reported line |

`scripts/experiment-tools/test_apportionment_ties.py` checks that the controls catch injected faults:

| Injected fault | What catches it |
|---|---|
| A rule that picks the wrong tie-set member | `oracle_tie_sets_and_rule_choice` |
| A tie seat given outside the tie set; a quota-respecting allocation against remainder order | The oracle's tie set |
| A parent double that changes one allocation | `parent_regression` |
| A changed parent input | Refused (SHA-256 differs from the protocol) |
| Periodicity broken above W seats | `hamilton_period` |
| Jefferson's tie structure replaced by Hamilton's | `jefferson_house_monotone`, `oracle_tie_sets_and_rule_choice` |
| A grid missing one ordering | `label_symmetry` |
| Every transition placed in S2, or in S0 | `prime_total_hamilton`, `order_sensitivity_needs_s2` |
| A sweep table changed after its digest was recorded, or a missing block | `ledger_complete` |
| A suite block that differs from the sweep's | `subgrid_matches_sweep` |
| A changed derived total: losses by rule, an order count, a cell's `rule_classes_equal`, the 0 → 1 line, H1, a witness or the overlap-free totals | `reported_recomputed` |
| A loss from zero seats | `from_zero_no_loss` |
| A method priority order that differs from the rule's definition | `oracle_tie_sets_and_rule_choice` (the oracle builds its own) |
| A sweep ledger with a duplicated row | `grid_counts`. `case_ledger.py aggregate` writes one row per planned block, so on a dispatched record this fails only together with `ledger_complete`. It is a cross-check for a hand-edited record or one from the wrong profile |
| A changed count in `result.json` | `run_experiments.py`: "recomputed SHA-256 … differs" |

## Run it

From the repository root:

```bash
python3 scripts/run_experiments.py --study experiment-apportionment-ties
```

To run the suite alone and compare its output with `result.json`:

```bash
python3 -I methodology/experiment-apportionment-ties/experiment.py --output /tmp/apportionment-ties.json
```

```bash
cmp /tmp/apportionment-ties.json methodology/experiment-apportionment-ties/result.json
```

To compute one block, use a suite block such as `w31-n4-h03`, from `cases.sample()`. Until the dispatched sweep is
recorded, do not compute blocks outside the suite (cell `w30-n3` and the sample):

```bash
python3 -I methodology/experiment-apportionment-ties/experiment.py --block w31-n4-h03
```

## Check a council's tie rule

```bash
python3 scripts/experiment-tools/tie_rules.py --weights 1,4,25 --seats 10 --rule smaller-weight
```

The command prints both methods' allocations at 10 and 11 seats under the smaller-weight rule. It also prints each
complete tie set, the stratum, whether a seat is lost under each named rule, and how many of the 3! priority orders
lose one. Bad input (a zero weight, a trailing comma, an unknown rule, more than 8 groups) exits non-zero with
nothing on stdout. The limit of 8 groups keeps the count of losing priority orders fast, because it enumerates
the orders of the tied groups. `test_tie_rules.py` checks every field of every committed vector against
`oracle.py`: tie sets, allocations, tied groups, stratum, losses by rule, losing-order counts and the
tie-resolution flag, with exact key sets, not only against the library that wrote them.

## Limits

The protocol's `limits` apply in full. In particular:

- the counts are cells of a chosen grid (totals 30 and 31, three and four groups, no minimum seat), not
  frequencies, and say nothing about any real electorate;
- Jefferson's counts cover house sizes up to the total weight only;
- the implementation's author saw the suite cell's outcome before merge, as the protocol states;
- on 8 December 2026, review agents of a coordinating session ran the full sweep locally on head `2379657`, and
  at least one computed H1. Nothing was dispatched, and the outputs were deleted. The verdict was not passed on
  to the owner. The owner disclosed this on #131. The sweep record and the article's statement of prior
  exploration will list it.
