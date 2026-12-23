#!/usr/bin/env python3
"""Recount methodology/experiment-penguin-shift-ranking/result.json without the study's code (#134).

Every correct answer is counted again from penguins.csv, the listed splits and the printed prediction letters. The
training itself is not repeated. An AI session wrote this. It is a second computation, not a review by a person.

Run from the repository root: python3 -I .github/research-desk/owner-reviews/recount_penguin_shift_ranking.py
"""
import csv
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path

STUDY = Path("methodology/experiment-penguin-shift-ranking")
FEATURES = ["bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g"]
result = json.loads((STUDY / "result.json").read_text())
reported = result["reported"]
with open("methodology/experiment-penguin-islands/penguins.csv", encoding="utf-8") as stream:
    rows = {n: r for n, r in enumerate(csv.DictReader(stream), start=1) if all(r[f] != "NA" for f in FEATURES)}
LETTER = dict(zip(result["species_order"], result["prediction_letters"]))
assert len(rows) == reported["data"]["complete_rows"] == 342


def picked(where):
    return [n for n, r in rows.items() if r["island"] in where.get("islands", [r["island"]])
            and int(r["year"]) in where.get("years", [int(r["year"])])]


holds, tied, held_rows, absent, discordant, saturated, losers = 0, 0, 0, 0, 0, [], []
for split in result["splits"]:
    name = split["split"]
    train, held = picked(split["train"]), picked(split["held_out"])
    assert held == split["held_out_rows"] and len(train) == split["training_rows"] and not set(train) & set(held), name
    cells = defaultdict(list)
    for n in train:
        cells[rows[n]["island"], rows[n]["year"], rows[n]["species"]].append(n)
    assert sorted(split["validation_row_ids"]) == sorted(n for c in cells.values() for n in c[4::5]), name
    fit = Counter(rows[n]["species"] for n in train if n not in set(split["validation_row_ids"]))
    assert dict(fit) == {k: v for k, v in split["fit_by_species"].items() if v}, name
    scored = [n for n in held if fit[rows[n]["species"]]]
    held_rows += len(held)
    absent += len(held) - len(scored)
    right = {}
    for candidate, row in split["candidates"].items():
        answer = dict(zip(held, row["predicted"]))
        assert len(row["predicted"]) == len(held)
        right[candidate] = {n for n in scored if answer[n] == LETTER[rows[n]["species"]]}
        assert len(right[candidate]) == reported["evaluations"][f"{name}-{candidate}"]["correct"], (name, candidate)
    chosen = split["selection"]["selected"]
    best = min(split["candidates"], key=lambda c: split["candidates"][c]["validation"]["mean_log_loss"])
    assert best == chosen == reported["selection"][name]["selected"], name
    holds += all(len(right[c]) - len(right[chosen]) < 3 for c in right)
    for c in right:
        if c != "pooled":
            difference = len(right["pooled"]) - len(right[c])
            tied += abs(difference) <= 2
            if abs(difference) > 2:
                losers.append(f"{name}:{c} {difference:+d}")
    majority = fit.most_common(1)[0][0]
    if sum(rows[n]["species"] == majority for n in scored) == len(scored):
        saturated.append(name)
assert (holds, len(result["splits"])) == (reported["h1"]["splits_holding"], reported["h1"]["splits"]) == (9, 9)
assert (tied, 3 * 9) == (reported["h2"]["tied_comparisons"], reported["h2"]["comparisons"]) == (24, 27)
assert [x.split()[0] for x in losers] == reported["h2"]["not_tied"]
assert saturated == reported["baseline"]["saturated"] == ["S6", "S9"]
assert (held_rows, absent) == (reported["data"]["held_out_rows"], reported["data"]["absent_class_rows"]) == (803, 258)
print(f"H1 holds on {holds} of 9 splits. H2: {tied} of 27 tied; not tied: {', '.join(losers)} (pooled minus FedAvg).")
print(f"Held-out rows {held_rows}, {absent} of an absent species. Saturated splits: {', '.join(saturated)}.")
print("All 36 correct counts, the splits, the validation rows and the selections equal result.json.")
