"""Audit predetermined train / held-out splits of a CSV before training anything (#134, D11).

For each split it prints disjointness, per-class support in fit, validation and held-out rows, the classes
absent from training and the majority baseline on the held-out rows that can be scored. It exits non-zero
on an overlap, an unknown column, a count that differs from the split's declared `expected` counts, or a
class absent from training that the split does not declare (unless --allow-absent is given).

--splits takes either a registered protocol (methodology/<study>/protocol/v1.json, whose
inclusion.cases[].params hold `train`, `held_out` and `expected`) or a plain JSON file
{"splits": [{"name": "...", "train": {...}, "held_out": {...}, "expected": {...}?}]}.
A predicate maps a column, or a column name plus "s" ("years" for "year"), to the values it keeps.

Validation rule: within each cell of --groups plus --label among the training rows, in file order, every
--every-th row (default 5) is a validation row; the rest are fit rows. Rows with "NA" or an empty value in a
column whose filled values are all numbers are dropped first, as model inputs would be; --require names
those columns instead.

Example:
  python3 scripts/experiment-tools/split_audit.py --data methodology/experiment-penguin-islands/penguins.csv \
      --splits methodology/experiment-penguin-shift-ranking/protocol/v1.json --label species --groups island,year
"""

import argparse
import csv
import json
from pathlib import Path
import re
import sys

MISSING = ("", "NA")
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?")


class AuditError(ValueError):
    pass


def numeric_columns(rows, columns):
    return [c for c in columns if any(r[c] not in MISSING for r in rows)
            and all(r[c] in MISSING or NUMBER.fullmatch(r[c]) for r in rows)]


def load(path, require):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        rows = [dict(r, _row=n) for n, r in enumerate(reader, start=1)]
    required = require if require is not None else numeric_columns(rows, columns)
    unknown = [c for c in required if c not in columns]
    if unknown:
        raise AuditError(f"unknown column(s) {unknown}; the file has {columns}")
    return columns, [r for r in rows if all(r[c] not in MISSING for c in required)], len(rows)


def read_splits(path):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    if "splits" in spec:
        return [{"name": s["name"], "train": s["train"], "held_out": s["held_out"], "expected": s.get("expected")}
                for s in spec["splits"]]
    splits = {}
    for case in spec["inclusion"]["cases"]:
        p = case["params"]
        splits.setdefault(case["split"], {"name": case["split"], "train": p["train"], "held_out": p["held_out"],
                                          "expected": p.get("expected")})
    return list(splits.values())


def column_of(key, columns):
    if key in columns:
        return key
    if key.endswith("s") and key[:-1] in columns:
        return key[:-1]
    raise AuditError(f"predicate key {key!r} names no column; the file has {columns}")


def select(rows, predicate, columns):
    keys = {column_of(k, columns): {str(v) for v in values} for k, values in predicate.items()}
    return [r for r in rows if all(r[c] in values for c, values in keys.items())]


def audit_split(split, rows, columns, label, groups, every, client):
    for c in [label, *groups, client]:
        if c not in columns:
            raise AuditError(f"unknown column {c!r}; the file has {columns}")
    training = select(rows, split["train"], columns)
    held = select(rows, split["held_out"], columns)
    cells, validation = {}, set()
    for r in training:
        cell = cells.setdefault(tuple(r[g] for g in groups) + (r[label],), [])
        cell.append(r)
        if len(cell) % every == 0:
            validation.add(r["_row"])
    fit = [r for r in training if r["_row"] not in validation]
    classes = sorted({r[label] for r in rows})
    count = lambda part: {c: sum(1 for r in part if r[label] == c) for c in classes}
    fit_by, held_by = count(fit), count(held)
    scored = [r for r in held if fit_by[r[label]]]
    majority = max(classes, key=lambda c: (fit_by[c], -classes.index(c)))
    return {
        "name": split["name"],
        "overlap": sorted({r["_row"] for r in training} & {r["_row"] for r in held}),
        "training_rows": len(training), "fit_rows": len(fit), "validation_rows": len(validation),
        "clients": len({r[client] for r in fit}),
        "fit_by_species": fit_by, "validation_by_species": count([r for r in training if r["_row"] in validation]),
        "held_out_rows": len(held), "held_out_by_species": held_by,
        "absent_classes": [c for c in classes if held_by[c] and not fit_by[c]],
        "scored_rows": len(scored), "absent_class_rows": len(held) - len(scored),
        "majority_baseline": {"predicts": majority, "correct_on_scored": sum(1 for r in scored if r[label] == majority)},
    }


def problems(report, expected, allow_absent):
    found = []
    if report["overlap"]:
        found.append(f"training and held-out rows overlap: {report['overlap'][:10]}")
    if report["training_rows"] == 0 or report["held_out_rows"] == 0:
        found.append("a side of the split is empty")
    declared = expected is not None and expected.get("absent_class_rows") == report["absent_class_rows"]
    if report["absent_classes"] and not (allow_absent or declared):
        found.append(f"held-out classes absent from training: {report['absent_classes']} "
                     "(pass --allow-absent, or declare absent_class_rows in expected)")
    for key, value in (expected or {}).items():
        if key in report and report[key] != value:
            found.append(f"{key}: expected {value}, found {report[key]}")
    return found


def audit(args):
    columns, rows, total = load(args.data, args.require.split(",") if args.require else None)
    groups = [g for g in args.groups.split(",") if g] if args.groups else []
    client = args.client or (groups[0] if groups else args.label)
    out, failed = [], False
    for split in read_splits(args.splits):
        report = audit_split(split, rows, columns, args.label, groups, args.every, client)
        report["problems"] = problems(report, split.get("expected"), args.allow_absent)
        failed |= bool(report["problems"])
        out.append(report)
    return {"rows_read": total, "rows_kept": len(rows), "splits": out}, failed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", required=True)
    parser.add_argument("--splits", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--groups", default="", help="comma-separated columns that define validation cells")
    parser.add_argument("--client", help="column that defines training clients (default: the first group)")
    parser.add_argument("--every", type=int, default=5, help="every n-th row of a cell is a validation row")
    parser.add_argument("--require", help="comma-separated columns that must be filled (default: numeric columns)")
    parser.add_argument("--allow-absent", action="store_true")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)
    try:
        result, failed = audit(args)
    except (AuditError, KeyError, OSError, json.JSONDecodeError) as error:
        print(f"split_audit: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['rows_kept']} of {result['rows_read']} rows kept")
        for s in result["splits"]:
            print(f"{s['name']}: train {s['training_rows']} (fit {s['fit_rows']}, validation {s['validation_rows']}, "
                  f"{s['clients']} clients), held out {s['held_out_rows']}, scored {s['scored_rows']}, "
                  f"absent-class {s['absent_class_rows']}; fit {s['fit_by_species']}; held out {s['held_out_by_species']}; "
                  f"majority {s['majority_baseline']['predicts']} gets {s['majority_baseline']['correct_on_scored']} "
                  f"of {s['scored_rows']}" + ("".join(f"\n  PROBLEM {p}" for p in s["problems"]) or ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
