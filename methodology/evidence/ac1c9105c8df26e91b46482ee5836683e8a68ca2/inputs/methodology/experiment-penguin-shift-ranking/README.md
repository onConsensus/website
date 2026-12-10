# Penguin model ranking under island and season shifts (#134)

Does the training schedule a developer would choose on validation rows still hold up on an island or a
season it was not trained on? This folder implements the confirmatory protocol in
[`protocol/v1.json`](protocol/v1.json) (SHA-256
`f267c9ea24943cd2815c31edb6995257eb56b3ca9d4c54f6bdb059fc6e637535`). The protocol was registered on its own,
before any of this code existed, in d8f5e7e (#219). It holds the nine split definitions with every expected count, the
hypotheses, the tie band, the controls and the limits. Read it first. This README only explains how to run and
check the implementation.

The data are already partly scored. The parent study,
[`experiment-penguin-islands`](../experiment-penguin-islands/experiment.py), has already scored 585 of the 803 held-out
row evaluations here. The protocol records this as `data_exposure: partly_scored`.

## Data credit

The records are the parent study's unmodified `penguins.csv`, read through the parent's `load_data()`, which
checks the file's SHA-256. The simplified Palmer Penguins dataset is distributed by Allison Marie Horst,
Alison Presmanes Hill and Kristen B. Gorman under CC0 1.0 Universal. The field measurements were collected by
Kristen Gorman and Palmer Station Antarctica Long Term Ecological Research. The source revision, the
citations and the data-use links are in
[`../experiment-penguin-islands/DATA-SOURCE.md`](../experiment-penguin-islands/DATA-SOURCE.md).

## What runs

**Data.** The 342 complete rows; a row's ID is its 1-based data-row number in the CSV.

**Splits.** Nine prospective splits, defined in `inclusion.cases`:

- S3 to S5 hold out one season.
- S6 to S8 hold out one island.
- S9 to S11 hold out one island in 2009 and train on the other islands in 2007 and 2008.

The parent's two folds run as retrospective controls S1 and S2. They use the parent's rule (all training rows,
no validation) and must reproduce the parent's published confusion tables.

**Validation and fit rows.** Within each (island, year, species) cell of the training rows, in file order,
every fifth row is a validation row. The rest are fit rows. Means and scales come from the fit rows only, as
per-island counts, sums and sums of squares that are then added together.

**Candidates.** Four schedules, each with 32 full-batch steps per client at rate 0.3, from zero weights, on the
parent's 15-parameter softmax model:

- pooled;
- FedAvg with 4 local steps (8 rounds);
- FedAvg with 16 local steps (2 rounds);
- FedAvg with 32 local steps (1 round).

FedAvg with 1 local step is a control, not a candidate.

**Selection.** The candidate with the highest validation macro recall wins. Ties go to the lowest validation
mean log loss, rounded to 8 places, and then to the fixed order pooled, fedavg-32, fedavg-16, fedavg-4.

**Comparison.** For two candidates on a split, `D` is the number of scored held-out records the first gets
right and the second gets wrong, minus the reverse. They differ when `|D| >= 3`.

- H1 counts the splits on which no candidate beats the selected one by 3 or more.
- H2 counts the pooled-versus-FedAvg comparisons with `|D| <= 2`.

## Files

| File | Role |
|---|---|
| `experiment.py` | Builds the splits from the protocol, trains every candidate and control, selects, compares, runs the eleven registered controls and writes `result.json`. Loads the parent's `experiment.py` by path, pinned by SHA-256. |
| `result.json` | The digest-checked result. Fields: `splits` has, per split, the validation row IDs, the held-out row IDs, the fit statistics, the selection, each candidate's validation and held-out counts, its confusion table, the species it assigned to absent-class rows and its prediction for every held-out row (one letter per row, `A`, `C` or `G`, in `held_out_rows` order), and the six paired tables with discordant row IDs. `retrospective_controls` holds S1 and S2. `reported` holds the H1 and H2 counts, the selection table, worst-island recall, the baseline comparison and the totals. |
| `claims.json` | `no_article`: no article is bound yet (D12). It defines the two claims named in the protocol, `selection-holds-splits` (primary, as protocol rule 8 requires) and `pooled-federated-ties`, with their domains. |
| `../../scripts/experiment-tools/split_audit.py` | Downstream example: audits any CSV's splits before training (disjointness, per-class support, absent classes, majority baseline). |

## Controls

Each control is a key in `checks`. A red control stops the run.

| Control | Check |
|---|---|
| `data_pin_and_parent_regression` | 342 complete rows through the parent's `load_data()`. On S1 and S2, FedAvg with 1, 4 and 16 local steps reproduces the parent's published correct counts and confusion tables. |
| `split_integrity` | Fit, validation and held-out row IDs are pairwise disjoint. Every count in `params.expected` equals the count recomputed here. The 36 planned cases are the 36 run. |
| `federated_moments` | The per-island sums give the same means and scales as a direct two-pass computation over the fit rows, to within 1e-9. |
| `one_step_fedavg_equals_pooled` | FedAvg with 1 local step equals pooled within 1e-12 on all eleven splits. |
| `exact_first_step` | The first step from zero weights equals its value in exact rational arithmetic. |
| `finite_difference_gradient` | The parent's gradient matches central differences of a separately written loss. |
| `confusion_recount` | Each confusion table equals a recount from the prediction letters, and the island counts add up to the totals. |
| `equal_budget` | Every candidate runs `32 x fit rows` example-gradient visits and 32 steps per client. Payload bytes are `15 x 8 x 2 x clients x rounds`, as in the protocol. |
| `majority_baseline` | The baseline from a separate function equals the protocol. On S1 and S2 every parent schedule beats it by 3 or more records. All weights are finite. |
| `exposure_labels` | The rows already scored, recomputed from the parent's fold years, equal the protocol. |
| `reported_recomputed` | Three checks: H1, H2, the scored and absent counts and the baseline margin are recomputed from the prediction table; every supporting enumeration in the protocol matches; the gradient-visit total is 275,040. |

`scripts/experiment-tools/test_penguin_shift_ranking.py` checks that the controls catch injected faults:

| Injected fault | Control it trips |
|---|---|
| A validation row copied into the fit rows | `split_integrity` |
| Scales taken from all training rows | `federated_moments` |
| A 33-step candidate | `equal_budget` |
| A flipped prediction letter | `confusion_recount` |
| A changed parent result | Refused |

## Run it

From the repository root:

```bash
python3 scripts/run_experiments.py --study experiment-penguin-shift-ranking
```

To run the experiment alone and compare its output with `result.json`:

```bash
python3 -I methodology/experiment-penguin-shift-ranking/experiment.py --output /tmp/penguin-shift.json
```

```bash
cmp /tmp/penguin-shift.json methodology/experiment-penguin-shift-ranking/result.json
```

The run takes about a second.

## Audit your own splits

```bash
python3 scripts/experiment-tools/split_audit.py --data methodology/experiment-penguin-islands/penguins.csv --splits methodology/experiment-penguin-shift-ranking/protocol/v1.json --label species --groups island,year
```

The command prints one line per split. It exits 1 in any of these cases:

- training and held-out rows overlap;
- a count differs from the split's declared `expected` counts;
- a held-out class is absent from training, and the split does not declare it (unless you pass
  `--allow-absent`).

It exits 2 on an unknown column.

`--splits` also accepts a plain `{"splits": [...]}` file, so you can point it at your own CSV.

## Limits

The protocol's `limits` apply in full:

- three islands and three seasons, with no population intervals;
- six of the nine splits score Adelie only;
- on S6 and S9 the majority baseline is already perfect;
- 258 held-out rows belong to a species absent from training;
- no outside implementation checks the trained weights.
