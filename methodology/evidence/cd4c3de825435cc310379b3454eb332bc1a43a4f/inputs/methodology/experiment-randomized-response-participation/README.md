# Randomized response under uneven participation (#133)

When the groups of a cohort answer at different rates but the expected number of reports stays the same,
how far does the usual randomized-response estimate move from the whole cohort's true rate? Does the
interval a practitioner would compute still cover it? This folder implements the confirmatory protocol
in [`protocol/v1.json`](protocol/v1.json) (SHA-256
`f16a2ff0c81568ecfa006b04099833810d6551066b4e30e8bcf92d294c5a00c0`). The protocol was registered on its
own, before any of this code existed, in bbf1629 (#218). It holds the model, the 21 cells, both
hypotheses, the ten controls and the limits. Read it first. This README only explains how to run and
check the implementation, and lists the choices the protocol left open.

## What runs

**Cohorts.** Three strata of two groups. Members are indexed group 1 first, and within each group the
true positives come first.

- `large-even`: groups of 2,048 and 2,048 with 512 and 128 positives (cohort rate 5/32);
- `large-skewed`: groups of 1,024 and 3,072 with 256 and 192 positives (cohort rate 7/64);
- `small`: groups of 32 and 32 with 8 and 2 positives (cohort rate 5/32).

Every participation and aligned cell of a stratum expects the same number of responses: 2,048, 2,048 and
8. The complete cells `p16-16` expect every member to respond: 4,096, 4,096 and 64.

**Cells.** Participation `(r1, r2)` is written in sixteenths: each member of group g responds with
probability `r_g/16`. Every stratum has a uniform cell, the protocol's uneven cells, a complete cell
`p16-16` and an aligned cell, in which both groups have the cohort rate. That gives 21 cells: 15
participation cells, 3 complete and 3 aligned, with 18 distinct participation patterns, because each
aligned cell shares its pattern with an uneven cell. Cell IDs
are `<stratum>-<cell>`, for example `large-even-p14-02` and `large-even-aligned-p14-02`.

**Draws.** One `random.Random` per (stratum, block), seeded with the first 8 bytes of
SHA-256(`<seed commit>/<stratum>/<block>`), 16 blocks of 2,048 trials. Per trial: four `getrandbits(N)`
masks give each member a 4-bit draw (member i is bit i), then two AND-ed `getrandbits(N)` masks give the
flips. A member responds when its draw is below `r_g`. Every cell of a stratum uses the same draws, so
the contrasts are paired and respondent sets are nested. The simulator works on whole cohorts as Python
integers, one bit per member.

**Seed commit.** `experiment.py` holds the registering commit as `SEED_COMMIT`, with the command that
checks it:

```sh
git log --diff-filter=A --format=%H -- methodology/experiment-randomized-response-participation/protocol/v1.json
# bbf1629dda0f99d9720488989edaeedd325bc278
```

`experiment_edition.py verify` finds the registering commit with
`git log --first-parent -m --diff-filter=A --format=%H HEAD -- <path>`. On main both commands give
bbf1629.

The protocol's limits note that the seed family was known while the simulator was written: the
registering commit did not exist when the protocol was written, but the implementer knew it while writing
the code. The fresh-seed replication in D9, with the implementation's merge commit `e4119ba` as the seed
commit, addresses that.

**Multiplicity.** As the protocol registers it, the 10 H1 contrasts are Bonferroni-adjusted: each H1
interval is a simultaneous 95% interval, with the t(15) multiplier 3.286039 over 10 contrasts. H2,
coverage, both RMSEs, the per-cell bias and the censored counts are secondary outcomes and are
**unadjusted**. The practitioner's interval in each trial is an ordinary, unadjusted 95% interval.

**Outcomes per trial with at least one response.** The estimate `(Y/m − 1/4)/(1/2)`, its error against
the cohort rate, the practitioner's 95% interval, and the error against the respondents' own true rate.
A trial with no response is censored and counted.

**Oracle.** [`analytic.py`](analytic.py) gives `E[estimate | m ≥ 1] = π2 + (π1 − π2)·E[m1/m | m ≥ 1]`
from the model's definitions. It shares no code with the simulator. The small stratum is summed in full
in `fractions.Fraction`. The large strata use the protocol's registered decimal fallback (see below).

It runs in the `reproduce` job of every relevant pull request and of the main push. A pass takes about
5 s on a laptop, inside the 15 s budget (K13). No bounded dispatch is needed.

## Files

| File | Role |
|---|---|
| `experiment.py` | The simulator and the analysis. `--output` writes `result.json`. `--seed-commit SHA` reruns the registered analysis under another seed family, for the fresh-seed replication. |
| `analytic.py` | The expected estimate per cell: exact Fractions, or the decimal fallback. |
| `result.json` | The digest-checked result. `blocks` holds the per-block table every reported number is computed from. `reported.design` holds the counts. `reported.h1.contrasts` holds the 10 paired contrasts and their verdicts. `reported.h2` holds the coverage verdicts. `reported.cells` holds bias (simulated, standard error, analytic), coverage, both RMSEs and censored trials per cell. |
| `claims.json` | `bound`: binds every number in the article draft `_drafts/experiment-randomized-response-participation.md` (D9), including the protocol's three primary claims and both result tables. |

The sizing tool [`participation.py`](../../scripts/experiment-tools/participation.py) gives, for a
two-group cohort, the analytic bias floor and the expected responses that an RMSE target needs, or
`unreachable`. Its tests are in
[`test_participation.py`](../../scripts/experiment-tools/test_participation.py).

## Run it

```sh
python3 scripts/run_experiments.py --study experiment-randomized-response-participation --output-dir /tmp/participation
python3 scripts/experiment-tools/participation.py --flip 0.25 --groups 2048:0.25,2048:0.0625 --response 0.875,0.125 --target-rmse-pp 2
python3 -m unittest discover -s scripts/experiment-tools -p 'test_participation.py'
```

All three need only Python.

## The analytic oracle: the decimal fallback

The protocol's first choice is exact arithmetic inside a ±12 sd window, finished in Fractions. "If that
exceeds the suite budget, decimal arithmetic at a fixed precision is the deterministic fallback." The
exact windowed path took 4 to 6 s per participation pattern on a laptop. The 16 large-stratum cells have
14 distinct patterns; the two complete patterns cost almost nothing, so 12 non-trivial patterns took
about 50 s or more together, more than three times the 15 s budget. The large strata therefore use the
fallback:

- the integer weights `C(N, m) a^m (b − a)^(N − m)` for `p = a/b` are exact, and each is divided once by
  `b^N` at 50 significant digits, rounding half to even;
- they are accumulated per total `m = m1 + m2` and finished at the same precision;
- the probability mass outside the window is computed exactly in Fractions and must be below 1e-12
  (control `analytic_tail_bound`).

Each large cell then takes about 0.15 to 0.2 s. Two comparisons bound its error in
`R = E[m1/m | m ≥ 1]`. Inside the same window, decimal and Fraction arithmetic agree within 1e-49 on
all 14 large patterns; the largest gap is 9.9e-50, in large-skewed 14/6. Against sums over every
`(m1, m2)`, the window's truncation moves R by at most about 4e-30. The #248 review measured 3.84e-30, in
large-even 14/2 and 2/14, below each cell's exact tail bound. The small stratum is always summed in full
in Fractions, so its values are exact and its tail is 0.

So in the large strata, the "exact expectation" of the protocol's narrowest claim (its Y) is this
50-digit decimal value, not a rational number. The registered sentence stays as written; `claims.json`
says the same in the claim's domain.

## Choices the protocol leaves open

These are implementation choices, not departures. Each is fixed in the code.

1. **Aligned cell IDs.** The aligned cell is named `aligned-p<r1>-<r2>`, for example
   `large-even-aligned-p14-02`, so that it differs from the uneven cell with the same participation.
2. **Simulated bias and its standard error.** The bias is pooled over every trial with at least one
   response. Its standard error is the sample standard deviation of the 16 block means divided by 4.
   The two differ only through censoring, which is negligible outside the small stratum.
3. **Contrasts.** Each H1 contrast is the mean of the 16 paired block-mean differences, uneven minus
   uniform, with a half-width of 3.286039 times its standard error.
4. **Coverage boundary.** A trial covers the cohort rate when `|estimate − rate| ≤ half-width`, so an
   interval that touches the rate counts as covering it.
5. **Error arithmetic.** Each error is computed from integers as one correctly rounded division, for
   example `(N(4Y − m) − 2mP)/(2mN)`. Sums use `math.fsum`.
6. **Window.** The ±12 sd window rounds the standard deviation up to an integer and adds one, which
   only widens it.
7. **Stored precision.** Reported simulated values are rounded to 8 decimal places. Each analytic value
   is stored three ways: as a float, as a 20-place decimal string and, in the small stratum, as an exact
   fraction.
8. **Byte equality.** Control `seed_commit_constant` checks that a run without `--seed-commit` uses the
   constant. The comparison with the committed `result.json` is the runner's digest check, which every
   study already gets. The control is true on every command-line path: `--seed-commit` marks the run as
   a replication, which passes it by definition. For the D9 fresh-seed replication the record should mark
   this control as not applicable, not as passed.
9. **Case IDs.** The protocol's case-ID format describes the grid. Trials are not written one by one:
   `result.json` keeps per-block sums, and every reported number is computed from them.
   Control `reported_recomputed` reruns the same `summarise()` on a JSON round trip of the table, so it
   guards only determinism and serialisation: it cannot catch an error in `summarise()` itself. The
   independent recount is in `test_participation.py`. From a hand-built block table and hand-built
   analytic values, without calling `summarise()`, it rebuilds the whole `reported` tree: the design
   block, every per-cell field (simulated and analytic bias, the analytic decimal, exact form and tail,
   coverage counts and rate, both RMSEs, censored counts) and every contrast and H2 field and count. A
   test requires the two trees to have the same fields in the same order and compares them field by field:
   simulated values must equal the recount rounded to 8 places, and the analytic decimal must be the exact
   text the decimal module gives for the value rounded half to even at 20 places, which the test rebuilds
   from the module's documented rules. The table gives each cell its own block means, spread, completed
   and censored trials, coverage and sums of squares, and its own analytic value and tail. A test checks that
   every field `summarise()` derives per cell takes a different value in each cell (21, or 10 for the
   contrasts and H2; 16 tails, since the small stratum's are exactly 0), and another that reading any per-cell
   field from another cell fails the comparison. The analytic values include a negative zero, a positive
   value that prints as 0E-20, an exact tie at 20 places and values that round differently if divided at fewer than 50 digits. Named
   mutations of `summarise()` (wrong cell, wrong pooling, wrong rounding, wrong order) must each fail the
   comparison, and a further test checks that the comparison reports each kind of changed field at its own
   path. Separately, the analytic fields computed from the registered model must equal the committed
   `result.json`, which pins the 50-digit precision.
10. **Sizing tool.** `participation.py` covers two groups, as the analytic model does. It adds the
    variance with privacy.py's convention, `f(1 − f)/((1 − 2f)² m)` per expected response, so complete
    participation reproduces `privacy.plan()`'s 1,875 reports for a 2-point target at f = 1/4. It does not
    add the variance from the respondents' changing composition. Cohorts up to 256 members are summed
    exactly; larger ones use the decimal fallback.

## Deviations from the protocol

1. **`equal_expected_count` leaves out the complete cells.** The protocol contradicts itself here, in
   two places:
   - the control reads "N1 r1 + N2 r2 is identical across a stratum's cells, exactly";
   - the estimand lists "in every stratum a complete cell p16-16", then says "Every cell of a stratum has
     the same expected number of responses (2,048, 2,048 and 8; N1 r1 + N2 r2 = 16 x that, exactly)".

   A complete cell has N1 r1 + N2 r2 = 16(N1 + N2): 4,096 and 64 expected responses, not 2,048 and 8. So
   the literal check fails for the registered design itself. The exclusion follows the protocol's own
   cell enumeration, "15 participation cells, 3 complete, 3 aligned": the equal-count design applies to
   the 15 participation cells and the 3 aligned cells. The complete cells serve another role, the
   control against the parent's closed form 3/(4N) (`complete_participation`). The control therefore
   checks the uniform, uneven and aligned cells, and every aligned cell's whole positives. No outcome had
   been seen when this was decided. The deviation is recorded here; it goes into the edition record at
   D9b (`--deviation`), where the owner's approval is owed.

## The registered run

`result.json` was generated once, after the code and tests were final, from 2026-12-08T17:28:21Z to
17:28:26Z, by:

```sh
python3 -I methodology/experiment-randomized-response-participation/experiment.py --output …/result.json
```

Its SHA-256 is
`70985adff8e1b503fcc63c77abdda86c12879715434c8224614577c734bc3275`. No earlier run used the registered seed
commit. During development the simulator ran only under other seed families (`000…0` and `111…1`, 40
characters) and with test doubles. Those runs printed control verdicts, counts and wall time, but no
outcome values. Nothing that can change an outcome was edited after the registered run. The later
suite, archive and replay runs, locally and in CI, regenerated identical bytes deterministically. The
run was made from the working tree that became commit 050e1ec (parent 84c68e2). The implementer knew
the registered seed family while writing the simulator (the protocol's own limit); the D9 fresh-seed
replication, with seed commit `e4119ba`, addresses that and is still to be run.

In the two large uniform cells, whose exact bias is 0, the decimal fallback leaves a residue: −4e-51 in
`large-even-p08-08` and −4.5e-37 in `large-skewed-p08-08`. Both are far below the 1e-12 tail bound and
every tolerance.
