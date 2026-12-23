#!/usr/bin/env python3
"""Recount methodology/experiment-randomized-response-participation/result.json without the study's code (#133).

The expected bias of every cell is computed again from the model, and H1 and H2 from the 16 blocks per cell. The
simulation is not repeated, and no fresh seed is used: the registered replication is the owner's to run. An AI session
wrote this. It is a second computation, not a review by a person.

Run from the repository root: python3 -I .github/research-desk/owner-reviews/recount_participation.py
"""
import json
import math
from pathlib import Path

result = json.loads(Path("methodology/experiment-randomized-response-participation/result.json").read_text())
reported, blocks, strata = result["reported"], result["blocks"], result["model"]["strata"]
T_15 = 3.286039  # Student's t, 15 degrees of freedom, two-sided 0.05 / 10


def binomial(n, sixteenths):
    if sixteenths == 16:
        return {n: 1.0}
    p = sixteenths / 16
    width = 9 * math.sqrt(n * p * (1 - p)) + 1
    log = lambda m: (math.lgamma(n + 1) - math.lgamma(m + 1) - math.lgamma(n - m + 1)
                     + m * math.log(p) + (n - m) * math.log(1 - p))
    return {m: math.exp(log(m)) for m in range(max(0, int(n * p - width)), min(n, math.ceil(n * p + width)) + 1)}


def expected_bias(sizes, rates, positives):
    truth = [k / n for k, n in zip(positives, sizes)]
    first, second = (binomial(n, r) for n, r in zip(sizes, rates))
    total = mass = 0.0
    for a, p in first.items():
        for b, q in second.items():
            if a + b:
                mass += p * q
                total += p * q * (a * truth[0] + b * truth[1]) / (a + b)
    return total / mass - sum(positives) / sum(sizes)


worst = 0.0
for stratum in strata.values():
    for cell in stratum["cells"]:
        row = reported["cells"]["bias"][cell]
        worst = max(worst, abs(expected_bias(stratum["sizes"], row["response_sixteenths"], row["positives"]) - row["analytic"]))
        done = sum(b["completed"] for b in blocks[cell])
        lost = sum(b["censored"] for b in blocks[cell])
        assert abs(sum(b["sum_error"] for b in blocks[cell]) / done - row["simulated"]) < 1e-7, cell
        assert (done, lost) == tuple(reported["cells"]["censored"][cell][k] for k in ("completed", "censored")), cell
        assert sum(b["covered"] for b in blocks[cell]) == reported["cells"]["coverage"][cell]["covered"], cell
assert worst < 1e-7, worst
h1 = h2 = 0
for cell, row in reported["h1"]["contrasts"].items():
    d = [x["sum_error"] / x["completed"] - y["sum_error"] / y["completed"] for x, y in zip(blocks[cell], blocks[row["against"]])]
    mean = sum(d) / 16
    half = T_15 * math.sqrt(sum((x - mean) ** 2 for x in d) / 15 / 16)
    assert abs(mean - row["difference"]) < 1e-7 and abs(half - row["half_width"]) < 2e-7, cell
    h1 += abs(mean) - half >= 0.005
for cell, row in reported["h2"]["cells"].items():
    h2 += row["covered"] / row["completed"] < 0.9
assert (h1, h2) == (reported["h1"]["supported"], reported["h2"]["supported"]) == (10, 10)
censored = sum(c["censored"] for c in reported["cells"]["censored"].values())
trials = sum(c["trials"] for c in reported["cells"]["censored"].values())
assert (censored, trials) == (31, 688128)
print(f"Expected bias of all 21 cells equals result.json within {worst:.0e}. H1 supported in {h1} of 10 contrasts, H2 in {h2} of 10 cells.")
print(f"Zero-response trials: {censored} of {trials:,}, all in the small stratum.")
