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

- `large-even`: groups of 2,048 and 2,048 with 512 and 128 positives (cohort rate 5/32), 2,048 expected
  responses per cell;
- `large-skewed`: groups of 1,024 and 3,072 with 256 and 192 positives (cohort rate 7/64), 2,048 expected
  responses per cell;
- `small`: groups of 32 and 32 with 8 and 2 positives (cohort rate 5/32), 8 expected responses per cell.

**Cells.** Participation `(r1, r2)` is written in sixteenths: each member of group g responds with
probability `r_g/16`. Every stratum has a uniform cell, the protocol's uneven cells, a complete cell
`p16-16` and an aligned cell, in which both groups have the cohort rate. That gives 21 cells. Cell IDs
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
| `claims.json` | `no_article`: no article is bound yet. It defines the protocol's three primary claims. |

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
exact windowed path took 4 to 6 s per large-stratum cell on a laptop, about 50 s for the 18 large
cells, more than three times the 15 s budget. The large strata therefore use the fallback:

- the integer weights `C(N, m) a^m (b − a)^(N − m)` for `p = a/b` are exact, and each is divided once by
  `b^N` at 50 significant digits, rounding half to even;
- they are accumulated per total `m = m1 + m2` and finished at the same precision;
- the probability mass outside the window is computed exactly in Fractions and must be below 1e-12
  (control `analytic_tail_bound`).

Each large cell then takes about 0.15 to 0.2 s. On cells checked both ways, the two paths agree to well
below 1e-30. The small stratum is always summed in full in Fractions, so its values are exact and its
tail is 0.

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
   study already gets.
9. **Case IDs.** The protocol's case-ID format describes the grid. Trials are not written one by one:
   `result.json` keeps per-block sums, from which control `reported_recomputed` recomputes every
   reported number.
10. **Sizing tool.** `participation.py` covers two groups, as the analytic model does. It adds the
    variance with privacy.py's convention, `f(1 − f)/((1 − 2f)² m)` per expected response, so complete
    participation reproduces `privacy.plan()`'s 1,875 reports for a 2-point target at f = 1/4. It does not
    add the variance from the respondents' changing composition. Cohorts up to 256 members are summed
    exactly; larger ones use the decimal fallback.

## Deviations from the protocol

1. **`equal_expected_count` leaves out the complete cells.** The control reads "N1 r1 + N2 r2 is
   identical across a stratum's cells, exactly". A complete cell `p16-16` has 16(N1 + N2), twice the
   participation cells' value in the large strata. So the literal check fails for the registered design
   itself. The estimand says the equal-count property holds for the participation cells and the aligned
   cell. The control therefore checks the uniform, uneven and aligned cells, and every aligned cell's
   whole positives. No outcome had been seen when this was decided.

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
outcome values. Nothing that can change an outcome was edited after the registered run.

In the two large uniform cells, whose exact bias is 0, the decimal fallback leaves a residue: −4e-51 in
`large-even-p08-08` and −4.5e-37 in `large-skewed-p08-08`. Both are far below the 1e-12 tail bound and
every tolerance.
