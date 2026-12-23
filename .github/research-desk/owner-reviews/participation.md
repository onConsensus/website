# Randomized response with uneven participation (#133): review pack

**Status on 23 December 2026: waiting for one run by the owner.** The protocol says the fresh-seed replication is "run
once by the owner". No AI session has run it.

## The replication

It repeats the registered analysis with random numbers seeded from commit `e4119ba3d95931c8b264712b9863aef78df0b15a`,
which did not exist while the code was written. It takes under a minute. The output goes outside the study folder, so
the registered `result.json` is untouched.

In a Codespace on this repository's `main`:

```bash
python3 -I methodology/experiment-randomized-response-participation/experiment.py --seed-commit e4119ba3d95931c8b264712b9863aef78df0b15a --output /tmp/participation-replication.json
```

```bash
sha256sum /tmp/participation-replication.json && python3 --version && python3 -I .github/research-desk/owner-reviews/compare_participation_replication.py /tmp/participation-replication.json
```

Run it once. Post the whole output of the second command on #133, and attach the file. If a verdict differs, both
results are kept and the narrowest sentence takes the weaker one. The check `seed_commit_constant` does not apply to
this run: it is recorded as not applicable, not as passed.

## What to decide

| # | Question | Evidence | Suggested answer |
| --- | --- | --- | --- |
| 1 | Are H1, H2, the 0.5-point difference, the 90% threshold and the null wording sound as registered? | `protocol/v1.json`. H1 is supported in 10 of 10 contrasts, H2 in 10 of 10 cells. The protocol says the first was predictable | Accept |
| 2 | Is the generator layout right? | One generator per stratum and block, seeded by SHA-256; every cell reuses the same draws | Accept |
| 3 | Is the zero-response handling right? | A trial without a response has no estimate. It is counted as censored: 31 of 688,128 trials, all in the small stratum | Accept |
| 4 | Are the claim names clear? | `claims.json` | Read them |
| 5 | Is the narrowest sentence acceptable? | "The same expected 2,048 reports" is true for the uneven and the equal-rate cell. The article separates estimator accuracy from privacy loss, which is the same in every cell | Accept, and record the wording difference as a deviation in the edition |
| 6 | Do you accept, rewrite or discard the prose? | `_drafts/experiment-randomized-response-participation.md` | Yours alone |

## Checks run on 23 December 2026

`recount_participation.py` uses no study code. It computes the expected bias of all 21 cells again (equal within
10⁻¹³). From the blocks it recounts bias, coverage, all ten intervals, both hypotheses and the 31 trials without a
response. It uses the registered run only.

```bash
python3 -I .github/research-desk/owner-reviews/recount_participation.py
```

## After the replication

The section "TO RECORD" gets the command, seed, versions, file digest and verdicts. Then the first candidate is built
with `--case-counts reported.cells.censored`.
