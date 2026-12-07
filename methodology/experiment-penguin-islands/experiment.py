"""Replay full-participation federated softmax on two forward Palmer Penguins splits."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

DATA = Path(__file__).with_name("penguins.csv")
DATA_SHA = "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93"
FEATURES = ("bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g")
SPECIES = ("Adelie", "Chinstrap", "Gentoo")
ISLANDS = ("Biscoe", "Dream", "Torgersen")
D = len(FEATURES) + 1  # One intercept per species.
PARAMETERS = D * len(SPECIES)
RATE = 0.3
STEPS = 32


def load_data():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != DATA_SHA:
        raise ValueError("Expected the archived Palmer Penguins CSV.")
    with DATA.open(newline="", encoding="utf-8") as stream:
        records = list(csv.DictReader(stream))
    complete = [(int(r["year"]), r["island"], SPECIES.index(r["species"]),
                 [float(r[f]) for f in FEATURES]) for r in records if all(r[f] != "NA" for f in FEATURES)]
    return complete, len(records)


def probabilities(weights, features):
    scores = [sum(weights[k * D + j] * x for j, x in enumerate(features)) for k in range(len(SPECIES))]
    largest = max(scores)
    values = [math.exp(score - largest) for score in scores]
    total = sum(values)
    return [v / total for v in values]


def step(weights, records):
    gradient = [0.0] * PARAMETERS
    for _, label, features in records:
        errors = probabilities(weights, features)
        errors[label] -= 1
        for k, error in enumerate(errors):
            for j, value in enumerate(features):
                gradient[k * D + j] += error * value
    return [w - RATE * g / len(records) for w, g in zip(weights, gradient)]


def evaluate(weights, records):
    matrix = [[0 for _ in SPECIES] for _ in SPECIES]
    loss = 0.0
    for _, label, features in records:
        probs = probabilities(weights, features)
        matrix[label][max(range(len(SPECIES)), key=probs.__getitem__)] += 1
        loss -= math.log(probs[label])
    return {"n": len(records), "correct": sum(matrix[k][k] for k in range(len(SPECIES))),
            "mean_log_loss": round(loss / len(records), 8), "confusion_actual_by_predicted": matrix}


def test_season(data, year):
    train_raw = [row for row in data if row[0] < year]
    test_raw = [row for row in data if row[0] == year]
    means = [sum(r[3][j] for r in train_raw) / len(train_raw) for j in range(D - 1)]
    scales = [math.sqrt(sum((r[3][j] - means[j]) ** 2 for r in train_raw) / len(train_raw)) for j in range(D - 1)]

    def transform(rows):
        return [(site, label, [1.0] + [(v - m) / s for v, m, s in zip(xs, means, scales)])
                for _, site, label, xs in rows]

    train, test = transform(train_raw), transform(test_raw)
    clients = [[r for r in train if r[0] == site] for site in ISLANDS]
    central = [0.0] * PARAMETERS
    for _ in range(STEPS):
        central = step(central, train)

    results = []
    for local in (1, 4, 16):
        rounds = STEPS // local
        weights = [0.0] * PARAMETERS
        for _ in range(rounds):
            clients_out = []
            for records in clients:
                model = weights
                for _ in range(local):
                    model = step(model, records)
                clients_out.append(model)
            weights = [sum(model[j] * len(records) for model, records in zip(clients_out, clients)) / len(train)
                       for j in range(PARAMETERS)]
        if local == 1 and max(abs(w - c) for w, c in zip(weights, central)) > 1e-12:
            raise ValueError("One local full-batch step must match a centralized gradient.")
        metrics = {site: evaluate(weights, [r for r in test if r[0] == site]) for site in ISLANDS}
        pooled = evaluate(weights, test)
        if sum(m["correct"] for m in metrics.values()) != pooled["correct"]:
            raise ValueError("Site metrics failed to reconcile.")
        results.append({"local_steps": local, "rounds": rounds, "example_gradient_visits": len(train) * STEPS,
                        "client_full_gradients": len(clients) * STEPS,
                        "model_payload_bytes": PARAMETERS * 8 * 2 * len(clients) * rounds,
                        "pooled": pooled, "islands": metrics})
    return {"test_year": year, "n_train": len(train), "n_test": len(test),
            "train_counts_by_island": dict(zip(ISLANDS, map(len, clients))), "schedules": results}


def article_counts(data, folds):
    """Counts the article quotes, derived from the records and the 2009 fold."""
    by_island = {island: {name: n for k, name in enumerate(SPECIES)
                          if (n := sum(1 for _, i, label, _ in data if i == island and label == k))}
                 for island in ISLANDS}
    full, two = folds[1]["schedules"][0], folds[1]["schedules"][-1]
    adelie, chinstrap = SPECIES.index("Adelie"), SPECIES.index("Chinstrap")
    dream_full, dream_two = full["islands"]["Dream"], two["islands"]["Dream"]
    return {
        "complete_rows_by_island_and_species": by_island,
        "two_round_extra_mistakes_2009": full["pooled"]["correct"] - two["pooled"]["correct"],
        "two_round_extra_mistakes_2009_on_dream": dream_full["correct"] - dream_two["correct"],
        "two_round_extra_chinstraps_called_adelie_2009": (two["pooled"]["confusion_actual_by_predicted"][chinstrap][adelie]
                                                          - full["pooled"]["confusion_actual_by_predicted"][chinstrap][adelie]),
        "dream_chinstraps_2009": sum(dream_full["confusion_actual_by_predicted"][chinstrap]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    dest = parser.parse_args().output
    data, total = load_data()
    folds = [test_season(data, year) for year in (2008, 2009)]
    reported = article_counts(data, folds)
    checks = {"verified_input_sha256": True, "pooled_and_federated_one_step_agree_within_1e-12": True,
              "site_counts_reconcile": True,
              "reported_counts_match_folds": reported == article_counts(data, json.loads(json.dumps(folds)))
              and sum(n for row in reported["complete_rows_by_island_and_species"].values() for n in row.values())
              == len(data)}
    if not all(checks.values()):
        raise ValueError(checks)
    report = {"dataset_sha256": DATA_SHA, "input_rows": total, "complete_rows": len(data),
              "features": FEATURES, "species_order": SPECIES, "learning_rate": RATE, "parameters": PARAMETERS,
              "steps_per_client": STEPS, "assumed_payload": "15 float64 parameters, both directions per client per round",
              "folds": folds, "reported": reported, "checks": checks}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
