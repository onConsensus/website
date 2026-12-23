"""Rank pooled and FedAvg training schedules on nine island and season splits of the Palmer Penguins records.

Implements methodology/experiment-penguin-shift-ranking/protocol/v1.json (#134, D11). The data, the model,
the gradient step and the learning rate come from the parent study, methodology/experiment-penguin-islands,
loaded by path; nothing is copied. Every count, verdict and control is derived in this file and written to
result.json, whose SHA-256 the suite checks.
"""

import argparse
import csv
from fractions import Fraction
import hashlib
import importlib.util
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROTOCOL = HERE / "protocol/v1.json"
PROTOCOL_SHA = "f267c9ea24943cd2815c31edb6995257eb56b3ca9d4c54f6bdb059fc6e637535"
PARENT = ROOT / "methodology/experiment-penguin-islands"
PARENT_SCRIPT_SHA = "2458d7d76da97006d4a930d706b963fd59bd5741d8bae25fcc596b325cd9a24e"
PARENT_RESULT_SHA = "b30ebfe113c5b3213cee52f98dd8465cabeb1022f4dee38f8886c393beb42977"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_parent():
    if sha256(PARENT / "experiment.py") != PARENT_SCRIPT_SHA:
        raise ValueError("Expected the parent study's experiment.py at the pinned SHA-256.")
    spec = importlib.util.spec_from_file_location("penguin_islands", PARENT / "experiment.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


parent = load_parent()
SPECIES, ISLANDS, FEATURES = parent.SPECIES, parent.ISLANDS, parent.FEATURES
STEPS, RATE, PARAMETERS = parent.STEPS, parent.RATE, parent.PARAMETERS
CANDIDATES = (("pooled", None), ("fedavg-4", 4), ("fedavg-16", 16), ("fedavg-32", 32))
TIE_ORDER = ("pooled", "fedavg-32", "fedavg-16", "fedavg-4")  # last selection key
CONTROL_LOCAL = 1  # FedAvg with one local step: a control, not a candidate
VALIDATION_EVERY = 5
BAND = 3  # candidates differ when |D| >= BAND net records
LETTERS = "ACG"  # one letter per species in SPECIES order, for the prediction table


# Data -------------------------------------------------------------------------------------------------------


def load_rows():
    """The parent's complete rows, each with its 1-based CSV data-row number as row ID."""
    data, total = parent.load_data()  # enforces the CSV's SHA-256
    with parent.DATA.open(newline="", encoding="utf-8") as stream:
        ids = [n for n, r in enumerate(csv.DictReader(stream), start=1) if all(r[f] != "NA" for f in FEATURES)]
    if len(ids) != len(data):
        raise ValueError("Row IDs do not line up with the parent's complete rows.")
    rows = [{"id": rid, "year": year, "island": island, "label": label, "x": x}
            for rid, (year, island, label, x) in zip(ids, data)]
    return rows, total


def load_protocol():
    if sha256(PROTOCOL) != PROTOCOL_SHA:
        raise ValueError("protocol/v1.json differs from the registered file.")
    return json.loads(PROTOCOL.read_text(encoding="utf-8"))


def prospective_splits(protocol):
    """The nine split definitions, in protocol order, from inclusion.cases (four cases per split)."""
    splits = {}
    for case in protocol["inclusion"]["cases"]:
        p = case["params"]
        entry = splits.setdefault(case["split"], {"split": case["split"], "shift": p["shift"], "train": p["train"],
                                                  "held_out": p["held_out"], "expected": p["expected"], "cases": {}})
        entry["cases"][p["candidate"]] = {"case_id": case["case_id"], "example_gradient_visits": p["example_gradient_visits"],
                                         "payload_bytes": p.get("payload_bytes")}
    return list(splits.values())


def matches(row, predicate):
    return all(row[key] in predicate[plural] for key, plural in (("year", "years"), ("island", "islands"))
               if plural in predicate)


def partition(training):
    """Every fifth row, in file order, of each (island, year, species) cell is a validation row."""
    cells, validation = {}, []
    for row in training:
        cell = cells.setdefault((row["island"], row["year"], row["label"]), [])
        cell.append(row)
        if len(cell) % VALIDATION_EVERY == 0:
            validation.append(row)
    chosen = {row["id"] for row in validation}
    return [row for row in training if row["id"] not in chosen], validation


def majority(rows):
    """Most frequent species among rows; ties go to the earlier species in SPECIES."""
    counts = [sum(row["label"] == k for row in rows) for k in range(len(SPECIES))]
    return max(range(len(SPECIES)), key=lambda k: (counts[k], -k))


def build_split(rows, definition):
    training = [r for r in rows if matches(r, definition["train"])]
    held = [r for r in rows if matches(r, definition["held_out"])]
    fit, validation = partition(training)
    return {**definition, "training": training, "fit": fit, "validation": validation, "held": held}


# Preprocessing and training -----------------------------------------------------------------------------------


def island_statistics(rows):
    """Per-island count, sums and sums of squares of the four features: what each client can share."""
    stats = {}
    for row in rows:
        n, s, q = stats.get(row["island"], (0, [0.0] * len(FEATURES), [0.0] * len(FEATURES)))
        stats[row["island"]] = (n + 1, [a + v for a, v in zip(s, row["x"])], [a + v * v for a, v in zip(q, row["x"])])
    return stats


def standardizer(split):
    """Means and scales of the fit rows, from per-island sufficient statistics added in ISLANDS order."""
    stats = island_statistics(split["fit"])
    n = sum(stats[i][0] for i in ISLANDS if i in stats)
    sums = [sum(stats[i][1][j] for i in ISLANDS if i in stats) for j in range(len(FEATURES))]
    squares = [sum(stats[i][2][j] for i in ISLANDS if i in stats) for j in range(len(FEATURES))]
    means = [s / n for s in sums]
    return means, [math.sqrt(q / n - m * m) for q, m in zip(squares, means)]


def two_pass_moments(rows):
    """Pooled means and scales computed directly, as the parent does."""
    n = len(rows)
    means = [sum(r["x"][j] for r in rows) / n for j in range(len(FEATURES))]
    return means, [math.sqrt(sum((r["x"][j] - means[j]) ** 2 for r in rows) / n) for j in range(len(FEATURES))]


def transform(rows, means, scales):
    """Parent record layout (island, label, features with intercept), plus the row ID last."""
    return [(r["island"], r["label"], [1.0] + [(v - m) / s for v, m, s in zip(r["x"], means, scales)], r["id"])
            for r in rows]


def schedule(name):
    """(local steps, rounds) of a candidate; pooled is one client running every step."""
    local = dict(CANDIDATES).get(name) or (CONTROL_LOCAL if name == "fedavg-1" else None)
    if name == "pooled":
        return STEPS, 1
    return local, STEPS // local


def train(records, name):
    """Train one schedule from zero weights; returns weights and the counts the budget control reads."""
    local, rounds = schedule(name)
    records = [r[:3] for r in records]  # the parent's record layout
    clients = [[r for r in records if r[0] == island] for island in ISLANDS] if name != "pooled" else [records]
    clients = [c for c in clients if c]
    weights, visits, steps = [0.0] * PARAMETERS, 0, [0] * len(clients)
    for _ in range(rounds):
        models = []
        for c, client in enumerate(clients):
            model = weights
            for _ in range(local):
                model = parent.step(model, client)
                visits += len(client)
                steps[c] += 1
            models.append(model)
        weights = [sum(m[j] * len(client) for m, client in zip(models, clients)) / len(records)
                   for j in range(PARAMETERS)]
    return weights, {"local_steps": local, "rounds": rounds, "clients": len(clients), "steps_per_client": steps,
                     "example_gradient_visits": visits,
                     "payload_bytes": None if name == "pooled" else PARAMETERS * 8 * 2 * len(clients) * rounds}


def predict(weights, records):
    """Predicted species, the probability of the true species, and a confusion table built as rows are seen."""
    out, matrix = [], [[0] * len(SPECIES) for _ in SPECIES]
    for _, label, features, rid in records:
        probs = parent.probabilities(weights, features)
        guess = max(range(len(SPECIES)), key=probs.__getitem__)
        matrix[label][guess] += 1
        out.append((rid, label, guess, probs[label]))
    return out, matrix


def recall_summary(predictions, species):
    """Exact per-species correct / support and macro recall over the given species."""
    per = {SPECIES[k]: {"correct": sum(1 for _, y, g, _ in predictions if y == k and g == k),
                        "support": sum(1 for _, y, _, _ in predictions if y == k)} for k in species}
    macro = sum((Fraction(v["correct"], v["support"]) for v in per.values()), Fraction(0)) / len(per) if per else None
    return per, macro


def mean_log_loss(predictions):
    return round(-math.fsum(math.log(p) for *_, p in predictions) / len(predictions), 8)


def encode(predictions):
    return "".join(LETTERS[g] for _, _, g, _ in predictions)


# Selection and paired comparison ------------------------------------------------------------------------------


def select(evaluations):
    """Highest validation macro recall; then lowest validation log loss (8 places); then TIE_ORDER.

    Returns the selected candidate, the key that decided, and the candidates still tied when that key was applied.
    """
    best = max(e["validation_macro"] for e in evaluations.values())
    tied = [n for n, e in evaluations.items() if e["validation_macro"] == best]
    if len(tied) == 1:
        return tied[0], "validation_macro_recall", list(evaluations)
    low = min(evaluations[n]["validation"]["mean_log_loss"] for n in tied)
    lowest = [n for n in tied if evaluations[n]["validation"]["mean_log_loss"] == low]
    if len(lowest) == 1:
        return lowest[0], "validation_log_loss", tied
    return min(lowest, key=TIE_ORDER.index), "fixed_order", lowest


def pair(split, a, b, ev):
    right = {n: {rid for rid, y, g, _ in ev[n]["scored_predictions"] if y == g} for n in (a, b)}
    ids = [rid for rid, *_ in ev[a]["scored_predictions"]]
    only_a = [rid for rid in ids if rid in right[a] and rid not in right[b]]
    only_b = [rid for rid in ids if rid in right[b] and rid not in right[a]]
    both = sum(1 for rid in ids if rid in right[a] and rid in right[b])
    d = len(only_a) - len(only_b)
    diff = ev[a]["held_macro"] - ev[b]["held_macro"]
    sign = (diff > 0) - (diff < 0)
    return {"split": split, "a": a, "b": b, "both_right": both, "only_a": len(only_a), "only_b": len(only_b),
            "both_wrong": len(ids) - both - len(only_a) - len(only_b), "D": d, "tied": abs(d) < BAND,
            "macro_recall_difference": str(diff), "metric_discordant": sign != ((d > 0) - (d < 0)),
            "only_a_rows": only_a, "only_b_rows": only_b}


# One split -----------------------------------------------------------------------------------------------------


def run_split(split):
    means, scales = standardizer(split)
    fit = transform(split["fit"], means, scales)
    validation = transform(split["validation"], means, scales)
    held = transform(split["held"], means, scales)
    trained_species = sorted({r[1] for r in fit})
    scored = [r for r in held if r[1] in trained_species]
    absent = [r for r in held if r[1] not in trained_species]
    val_species = sorted({r[1] for r in validation})
    scored_species = sorted({r[1] for r in scored})

    evaluations, weights_by = {}, {}
    for name in [n for n, _ in CANDIDATES] + ["fedavg-1"]:
        weights, budget = train(fit, name)
        weights_by[name] = weights
        if name == "fedavg-1":
            continue
        v_pred, _ = predict(weights, validation)
        h_pred, h_matrix = predict(weights, held)
        s_pred = [p for p in h_pred if p[1] in trained_species]
        v_per, v_macro = recall_summary(v_pred, val_species)
        h_per, h_macro = recall_summary(s_pred, scored_species)
        islands = {}
        for island in ISLANDS:
            rows = [p for p, r in zip(h_pred, held) if r[0] == island and r[1] in trained_species]
            if rows:
                per, macro = recall_summary(rows, sorted({p[1] for p in rows}))
                islands[island] = {"per_species": per, "macro_recall": str(macro)}
        evaluations[name] = {
            **budget,
            "validation": {"per_species": v_per, "macro_recall": str(v_macro), "mean_log_loss": mean_log_loss(v_pred)},
            "held_out": {"per_species": h_per, "correct": sum(v["correct"] for v in h_per.values()),
                         "scored": len(s_pred), "macro_recall": str(h_macro),
                         "mean_log_loss": mean_log_loss(s_pred) if s_pred else None,
                         "confusion_actual_by_predicted": h_matrix, "islands": islands},
            "absent_class_assigned": {SPECIES[k]: sum(1 for p in h_pred if p[1] not in trained_species and p[2] == k)
                                      for k in range(len(SPECIES))},
            "predicted": encode(h_pred),
            # Kept in memory only.
            "validation_macro": v_macro, "held_macro": h_macro, "scored_predictions": s_pred,
        }

    selected, key, tied = select(evaluations)
    names = [n for n, _ in CANDIDATES]
    pairs = [pair(split["split"], a, b, evaluations) for i, a in enumerate(names) for b in names[i + 1:]]
    d_vs_selected = {n: next(p["D"] if p["b"] == selected else -p["D"] for p in pairs
                             if {p["a"], p["b"]} == {n, selected}) for n in names if n != selected}
    base = majority(split["fit"])
    base_correct = sum(1 for r in scored if r[1] == base)
    one_step_gap = max(abs(w - c) for w, c in zip(weights_by["fedavg-1"], weights_by["pooled"]))
    finite = all(math.isfinite(w) for weights in weights_by.values() for w in weights)
    return {"finite": finite, "split": split, "means": means, "scales": scales, "fit": fit, "evaluations": evaluations,
            "selected": selected, "deciding_key": key, "tied_before_key": tied, "pairs": pairs,
            "d_vs_selected": d_vs_selected, "baseline": base, "baseline_correct": base_correct,
            "scored": scored, "absent": absent, "one_step_gap": one_step_gap}


# Retrospective controls S1 and S2 (the parent's folds) ----------------------------------------------------------


def parent_fold(rows, year, parent_result):
    """The parent's rule: all earlier seasons train, two-pass moments, no validation; 1, 4 and 16 local steps."""
    training = [r for r in rows if r["year"] < year]
    held = [r for r in rows if r["year"] == year]
    means, scales = two_pass_moments(training)
    records, test = transform(training, means, scales), transform(held, means, scales)
    fold = next(f for f in parent_result["folds"] if f["test_year"] == year)
    base = majority(training)
    out = {"test_year": year, "training_rows": len(training), "held_out_rows": len(held),
           "majority_baseline": {"predicts": SPECIES[base], "correct": sum(r["label"] == base for r in held)},
           "schedules": []}
    visits, matches_parent, gap = 0, True, None
    weights = {}
    for name in ("pooled", "fedavg-1", "fedavg-4", "fedavg-16", "fedavg-32"):
        weights[name], budget = train(records, name)
        visits += budget["example_gradient_visits"]
        _, matrix = predict(weights[name], test)
        correct = sum(matrix[k][k] for k in range(len(SPECIES)))
        entry = {"schedule": name, "correct": correct, "confusion_actual_by_predicted": matrix}
        published = next((s for s in fold["schedules"] if f"fedavg-{s['local_steps']}" == name), None)
        if published is not None:
            entry["parent_correct"] = published["pooled"]["correct"]
            matches_parent &= (published["pooled"]["confusion_actual_by_predicted"] == matrix
                               and published["pooled"]["correct"] == correct)
        out["schedules"].append(entry)
    gap = max(abs(w - c) for w, c in zip(weights["fedavg-1"], weights["pooled"]))
    beaten = all(s["parent_correct"] - out["majority_baseline"]["correct"] >= BAND
                 for s in out["schedules"] if "parent_correct" in s)
    return out, {"visits": visits, "matches_parent": matches_parent, "one_step_gap": gap, "baseline_beaten": beaten,
                 "expected_visits": 5 * STEPS * len(training)}


# Oracles ---------------------------------------------------------------------------------------------------------


def exact_first_step(fit):
    """From zero weights every probability is 1/3; the first step in exact rationals equals the float step."""
    floats = parent.step([0.0] * PARAMETERS, [r[:3] for r in fit])
    if parent.probabilities([0.0] * PARAMETERS, fit[0][2]) != [1 / 3] * len(SPECIES):
        return False
    d, n, third = len(FEATURES) + 1, len(fit), Fraction(1, 3)
    for k in range(len(SPECIES)):
        for j in range(d):
            g = sum(((third - (1 if r[1] == k else 0)) * Fraction(r[2][j]) for r in fit), Fraction(0))
            exact = -Fraction(RATE) * g / n
            if abs(Fraction(floats[k * d + j]) - exact) > Fraction(1, 10 ** 12) * max(1, abs(exact)):
                return False
    return True


def separate_loss(weights, rows):
    """Mean negative log-likelihood, written without the parent's functions."""
    d, total = len(FEATURES) + 1, []
    for _, label, x, *_ in rows:
        scores = [math.fsum(weights[k * d + j] * x[j] for j in range(d)) for k in range(len(SPECIES))]
        top = max(scores)
        total.append(top + math.log(math.fsum(math.exp(s - top) for s in scores)) - scores[label])
    return math.fsum(total) / len(rows)


def finite_difference(fit):
    """The parent's analytic gradient, read off one step, against central differences of separate_loss."""
    weights = [0.0] * PARAMETERS
    records = [r[:3] for r in fit]
    for _ in range(4):
        weights = parent.step(weights, records)
    analytic = [(w - v) / RATE for w, v in zip(weights, parent.step(weights, records))]
    h = 1e-5
    for j in range(PARAMETERS):
        up, down = list(weights), list(weights)
        up[j] += h
        down[j] -= h
        numeric = (separate_loss(up, fit) - separate_loss(down, fit)) / (2 * h)
        if abs(numeric - analytic[j]) > 1e-6:
            return False
    return True


def recount(predicted, held_ids, labels, trained):
    """Confusion counts over scored rows from the prediction table alone (no evaluator code)."""
    table = [[0, 0, 0] for _ in range(3)]
    for letter, rid in zip(predicted, held_ids):
        if labels[rid] in trained:
            table[labels[rid]][LETTERS.index(letter)] += 1
    return table


# Reported numbers ------------------------------------------------------------------------------------------------


def report(results, protocol_splits, rows_by_id, folds, budget_visits):
    by = {r["split"]["split"]: r for r in results}
    h1 = {name: all(d < BAND for d in r["d_vs_selected"].values()) for name, r in by.items()}
    h2 = [f"{p['split']}:{p['b']}" for r in results for p in r["pairs"] if p["a"] == "pooled" and not p["tied"]]
    h2_total = sum(1 for r in results for p in r["pairs"] if p["a"] == "pooled")
    baseline = {}
    for name, r in by.items():
        chosen = r["evaluations"][r["selected"]]["held_out"]["correct"]
        baseline[name] = {"predicts": SPECIES[r["baseline"]], "correct": r["baseline_correct"],
                          "selected_correct": chosen, "D": chosen - r["baseline_correct"],
                          "beaten": chosen - r["baseline_correct"] >= BAND}
    worst = {}
    for name, r in by.items():
        if r["split"]["shift"] != "season":
            continue
        worst[name] = {}
        for cand, e in r["evaluations"].items():
            islands = e["held_out"]["islands"]
            low = min(islands, key=lambda i: (Fraction(islands[i]["macro_recall"]), ISLANDS.index(i)))
            worst[name][cand] = {"island": low, "macro_recall": islands[low]["macro_recall"]}
    exposed_years = {f["test_year"] for f in folds}
    return {
        "data": {"complete_rows": len(rows_by_id),
                 "held_out_rows": sum(len(r["split"]["held"]) for r in results),
                 "scored_rows": sum(len(r["scored"]) for r in results),
                 "absent_class_rows": sum(len(r["absent"]) for r in results),
                 "rows_already_scored": sum(1 for r in results for row in r["split"]["held"]
                                            if row["year"] in exposed_years),
                 "fit_rows": sum(len(r["split"]["fit"]) for r in results),
                 "validation_rows": sum(len(r["split"]["validation"]) for r in results)},
        "h1": {"splits_holding": sum(h1.values()), "splits": len(h1), "by_split": h1,
               "beaten_by": {n: sorted(c for c, d in by[n]["d_vs_selected"].items() if d >= BAND) for n in by}},
        "h2": {"tied_comparisons": h2_total - len(h2), "comparisons": h2_total, "not_tied": h2},
        "selection": {n: {"selected": r["selected"], "deciding_key": r["deciding_key"]} for n, r in by.items()},
        "evaluations": {r["split"]["cases"][c]["case_id"]: {"macro_recall": e["held_out"]["macro_recall"],
                                                            "correct": e["held_out"]["correct"],
                                                            "scored": e["held_out"]["scored"]}
                        for r in results for c, e in r["evaluations"].items()},
        "worst_island": {"splits": len(worst), "by_split": worst,
                         "undefined": sorted((n for n in by if n not in worst), key=lambda s: int(s[1:]))},
        "baseline": {"beaten": sum(v["beaten"] for v in baseline.values()), "by_split": baseline,
                     "saturated": sorted((n for n, v in baseline.items() if v["correct"] == len(by[n]["scored"])),
                                         key=lambda s: int(s[1:]))},
        "pairs": {"count": sum(len(r["pairs"]) for r in results),
                  "metric_discordant": [f"{p['split']}:{p['a']}-{p['b']}" for r in results for p in r["pairs"]
                                        if p["metric_discordant"]]},
        "budget": {"example_gradient_visits": budget_visits},
    }


def recompute_reported(result, labels):
    """reported.h1, h2, data and baseline from result.json's prediction table and the CSV labels only."""
    out = {"h1": 0, "h2": 0, "h2_total": 0, "scored": 0, "absent": 0, "beaten": 0}
    for s in result["splits"]:
        trained = {SPECIES.index(sp) for sp, n in s["fit_by_species"].items() if n}
        ids = s["held_out_rows"]
        right = {}
        for cand, e in s["candidates"].items():
            right[cand] = {rid for rid, letter in zip(ids, e["predicted"])
                           if labels[rid] in trained and LETTERS.index(letter) == labels[rid]}
        scored = [rid for rid in ids if labels[rid] in trained]
        out["scored"] += len(scored)
        out["absent"] += len(ids) - len(scored)
        chosen = s["selection"]["selected"]
        out["h1"] += all(len(right[c] - right[chosen]) - len(right[chosen] - right[c]) < BAND for c in right)
        for cand in right:
            if cand != "pooled":
                out["h2_total"] += 1
                out["h2"] += abs(len(right["pooled"] - right[cand]) - len(right[cand] - right["pooled"])) < BAND
        base = SPECIES.index(s["majority_baseline"]["predicts"])
        out["beaten"] += len(right[chosen]) - sum(labels[rid] == base for rid in scored) >= BAND
    r = result["reported"]
    return out == {"h1": r["h1"]["splits_holding"], "h2": r["h2"]["tied_comparisons"],
                   "h2_total": r["h2"]["comparisons"], "scored": r["data"]["scored_rows"],
                   "absent": r["data"]["absent_class_rows"], "beaten": r["baseline"]["beaten"]}


# Run -----------------------------------------------------------------------------------------------------------


def split_record(r):
    s = r["split"]
    fit_by = {sp: sum(1 for row in s["fit"] if row["label"] == k) for k, sp in enumerate(SPECIES)}
    return {
        "split": s["split"], "shift": s["shift"], "train": s["train"], "held_out": s["held_out"],
        "training_rows": len(s["training"]), "fit_rows": len(s["fit"]), "validation_row_ids": [x["id"] for x in s["validation"]],
        "clients": sorted({x["island"] for x in s["fit"]}, key=ISLANDS.index), "fit_by_species": fit_by,
        "means": [round(m, 8) for m in r["means"]], "scales": [round(v, 8) for v in r["scales"]],
        "held_out_rows": [x["id"] for x in s["held"]],
        "scored_rows": len(r["scored"]), "absent_class_rows": len(r["absent"]),
        "majority_baseline": {"predicts": SPECIES[r["baseline"]], "correct_on_scored": r["baseline_correct"]},
        "selection": {"selected": r["selected"], "deciding_key": r["deciding_key"], "tied_before_key": r["tied_before_key"]},
        "candidates": {n: {k: v for k, v in e.items() if k not in ("validation_macro", "held_macro", "scored_predictions")}
                       for n, e in r["evaluations"].items()},
        "pairs": r["pairs"],
    }


def expected_counts(r, exposed_years):
    s = r["split"]
    return {"training_rows": len(s["training"]), "fit_rows": len(s["fit"]), "validation_rows": len(s["validation"]),
            "clients": len({x["island"] for x in s["fit"]}),
            "fit_by_species": {sp: sum(1 for x in s["fit"] if x["label"] == k) for k, sp in enumerate(SPECIES)},
            "held_out_rows": len(s["held"]),
            "held_out_by_species": {sp: sum(1 for x in s["held"] if x["label"] == k) for k, sp in enumerate(SPECIES)},
            "scored_rows": len(r["scored"]), "absent_class_rows": len(r["absent"]),
            "rows_already_scored_by_parent": sum(1 for x in s["held"] if x["year"] in exposed_years),
            "majority_baseline": {"predicts": SPECIES[r["baseline"]], "correct_on_scored": r["baseline_correct"]}}


def separate_majority(fit_rows):
    """Majority species by a different route: sort the species by (-count, species order)."""
    counts = {}
    for row in fit_rows:
        counts[row["label"]] = counts.get(row["label"], 0) + 1
    return sorted(counts, key=lambda k: (-counts[k], k))[0]


def run(only=None):
    protocol = load_protocol()
    rows, total = load_rows()
    rows_by_id = {r["id"]: r for r in rows}
    labels = {r["id"]: r["label"] for r in rows}
    if sha256(PARENT / "result.json") != PARENT_RESULT_SHA:
        raise ValueError("Expected the parent's result.json at the pinned SHA-256.")
    parent_result = json.loads((PARENT / "result.json").read_text(encoding="utf-8"))
    definitions = [d for d in prospective_splits(protocol) if only is None or d["split"] in only]
    splits = [build_split(rows, d) for d in definitions]
    results = [run_split(s) for s in splits]
    folds, fold_checks = zip(*(parent_fold(rows, year, parent_result) for year in (2008, 2009)))
    exposed_years = {f["test_year"] for f in parent_result["folds"]}

    budget = sum(e["example_gradient_visits"] for r in results for e in r["evaluations"].values())
    budget += sum(STEPS * len(r["split"]["fit"]) for r in results)  # the fedavg-1 control
    budget += sum(c["visits"] for c in fold_checks)
    reported = report(results, definitions, rows_by_id, parent_result["folds"], budget)
    split_records = [split_record(r) for r in results]
    result = {"protocol": {"path": "protocol/v1.json", "sha256": PROTOCOL_SHA},
              "dataset_sha256": parent.DATA_SHA, "input_rows": total, "complete_rows": len(rows),
              "features": FEATURES, "species_order": SPECIES, "prediction_letters": LETTERS,
              "learning_rate": RATE, "parameters": PARAMETERS, "steps_per_client": STEPS,
              "validation_rule": "every fifth row, in file order, of each (island, year, species) cell of the training rows",
              "tie_band_records": BAND, "selection_tie_order": TIE_ORDER,
              "splits": split_records, "retrospective_controls": list(folds), "reported": reported}

    def disjoint(s):
        ids = [{x["id"] for x in s[k]} for k in ("fit", "validation", "held")]
        return not (ids[0] & ids[1] or ids[0] & ids[2] or ids[1] & ids[2]) and len(ids[0]) == len(s["fit"])

    complete = next(e["count"] for e in protocol["inclusion"]["supporting_enumerations"]
                    if e["result_field"] == "reported.data.complete_rows")
    planned = {c["case_id"] for c in protocol["inclusion"]["cases"] if c["split"] in {d["split"] for d in definitions}}
    ran = {s["cases"][c]["case_id"] for s in definitions for c in s["cases"]}
    roundtrip = json.loads(json.dumps(result))
    trained_by = {r["split"]["split"]: {k for k in range(len(SPECIES)) if any(x["label"] == k for x in r["split"]["fit"])}
                  for r in results}
    checks = {
        "data_pin_and_parent_regression": len(rows) == complete and all(c["matches_parent"] for c in fold_checks),
        "split_integrity": planned == ran and all(
            disjoint(r["split"]) and {**expected_counts(r, exposed_years), "rows_already_scored_by_parent": None}
            == {**r["split"]["expected"], "rows_already_scored_by_parent": None} for r in results),
        "federated_moments": all(
            all(abs(a - b) <= 1e-9 * max(1.0, abs(b)) for a, b in zip(r["means"] + r["scales"],
                                                                  sum(two_pass_moments(r["split"]["fit"]), [])))
            for r in results),
        "one_step_fedavg_equals_pooled": all(r["one_step_gap"] <= 1e-12 for r in results)
        and all(c["one_step_gap"] <= 1e-12 for c in fold_checks),
        "exact_first_step": all(exact_first_step(r["fit"]) for r in results),
        "finite_difference_gradient": all(finite_difference(r["fit"]) for r in results),
        "confusion_recount": all(
            recount(e["predicted"], s["held_out_rows"], labels, trained_by[s["split"]])
            == [row if k in trained_by[s["split"]] else [0, 0, 0]
                for k, row in enumerate(e["held_out"]["confusion_actual_by_predicted"])]
            and sum(sum(v["correct"] for v in i["per_species"].values()) for i in e["held_out"]["islands"].values())
            == e["held_out"]["correct"]
            for s in roundtrip["splits"] for e in s["candidates"].values()),
        "equal_budget": all(
            e["example_gradient_visits"] == STEPS * len(r["split"]["fit"])
            == r["split"]["cases"][n]["example_gradient_visits"]
            and all(steps == STEPS for steps in e["steps_per_client"])
            and e["payload_bytes"] == r["split"]["cases"][n]["payload_bytes"]
            for r in results for n, e in r["evaluations"].items())
        and all(c["visits"] == c["expected_visits"] for c in fold_checks),
        "majority_baseline": all(
            SPECIES[separate_majority(r["split"]["fit"])] == r["split"]["expected"]["majority_baseline"]["predicts"]
            and sum(1 for x in r["scored"] if x[1] == separate_majority(r["split"]["fit"]))
            == r["split"]["expected"]["majority_baseline"]["correct_on_scored"] for r in results)
        and all(c["baseline_beaten"] for c in fold_checks)
        and all(r["finite"] for r in results),
        "exposure_labels": all(
            sum(1 for x in r["split"]["held"] if x["year"] in exposed_years)
            == r["split"]["expected"]["rows_already_scored_by_parent"] for r in results),
        "reported_recomputed": recompute_reported(roundtrip, labels),
    }
    if only is None:
        enumerations = {e["result_field"]: e["count"] for e in protocol["inclusion"]["supporting_enumerations"]}
        values = {"reported.data." + k: v for k, v in reported["data"].items()}
        values.update({"reported.pairs.count": reported["pairs"]["count"],
                       "reported.budget.example_gradient_visits": budget})
        checks["reported_recomputed"] &= all(values[f] == n for f, n in enumerations.items())
    return result, checks


def dumps(value):
    """json.dumps with indent 2, except that a list of numbers or strings stays on one line."""
    text = json.dumps(value, indent=2, allow_nan=False)
    return re.sub(r"\[\n\s*([^\[\]{}]*?)\n\s*\]",
                  lambda m: "[" + ", ".join(part.strip() for part in m.group(1).split(",\n")) + "]", text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    dest = parser.parse_args().output
    result, checks = run()
    if not all(checks.values()):
        raise ValueError(checks)
    result["checks"] = checks
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(dumps(result) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
