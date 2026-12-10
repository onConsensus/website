"""Tie-rule sensitivity of Hamilton and Jefferson apportionment (#131, protocol/v1.json).

For every ordered profile of 30 or 31 weight units among three or four groups,
and every one-seat enlargement h -> h + 1 up to the total weight, this computes
each method's complete tie set and the allocation under each named deterministic
tie rule, and counts the enlargements in which some group loses a seat.

Two entry points:

  experiment.py --output result.json   the suite run: every block of cell w30-n3,
                                       every sixteenth other block (digests only),
                                       the global controls, and the full sweep's
                                       totals once its record is committed under
                                       sweep/<run_id>/
  experiment.py --block w31-n4-h03     one block (a suite block here), as canonical
                                       JSON on stdout (used by bounded-dispatch.yml)

Pure standard library. Quotas are compared as cross-multiplied integers. The
independent check is oracle.py, which shares no code with this file.
"""
import argparse
import hashlib
import importlib.util
from itertools import combinations, permutations
import json
from math import factorial
from pathlib import Path
import sys

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parents[1]
PARENT = ROOT / "methodology/experiment-apportionment"
PROTOCOL = FOLDER / "protocol" / "v1.json"
STUDY = "experiment-apportionment-ties"
METHODS = ("hamilton", "jefferson")
RULES = ("index", "high_index", "larger_weight", "smaller_weight")
RULE_CLASSES = ("index", "larger_weight", "smaller_weight")   # H1 compares these three
STRATA = ("S0", "S1", "S2")
PARENT_HOUSES = (3, 15)            # the parent study's house sizes
PARENT_COUNTS = {"hamilton_loss_count": 153, "strict_hamilton_loss_count": 54, "strict_hamilton_transitions": 3570,
                 "jefferson_loss_count": 0, "jefferson_quota_violation_count": 416, "transitions": 4872,
                 "allocations_per_rule": 5278}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cases = load("apportionment_ties_cases", FOLDER / "cases.py")


def canonical(value):
    """The block output format: the same bytes as case_ledger.canonical()."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Profiles and priority orders

def profiles(total, groups):
    """Every ordered tuple of `groups` positive integers summing to `total`, in lexicographic order."""
    if groups == 1:
        yield (total,)
        return
    for first in range(1, total - groups + 2):
        for rest in profiles(total - first, groups - 1):
            yield (first,) + rest


def priority(rule, weights):
    """The rule's priority order: group indices, earliest first."""
    n = len(weights)
    if rule == "index":
        return tuple(range(n))
    if rule == "high_index":
        return tuple(range(n - 1, -1, -1))
    if rule == "larger_weight":
        return tuple(sorted(range(n), key=lambda i: (-weights[i], i)))
    if rule == "smaller_weight":
        return tuple(sorted(range(n), key=lambda i: (weights[i], i)))
    raise ValueError(f"unknown rule {rule!r}; choose one of {', '.join(RULES)}")


# --------------------------------------------------------------------------
# The two methods as deterministic rules

def hamilton(weights, house, order):
    """Largest remainder: round up the groups with the largest fractional parts; equal values go earlier in `order`."""
    total = sum(weights)
    lower, remainder = zip(*(divmod(w * house, total) for w in weights))
    rank = {group: place for place, group in enumerate(order)}
    allocation = list(lower)
    for group in sorted(range(len(weights)), key=lambda i: (-remainder[i], rank[i]))[:house - sum(lower)]:
        allocation[group] += 1
    return tuple(allocation)


def jefferson(weights, house, order):
    """D'Hondt: award seats one at a time to the largest w_i / (a_i + 1); equal values go earlier in `order`."""
    allocation = [0] * len(weights)
    for _ in range(house):
        best = order[0]
        for group in order[1:]:
            # w_g / (a_g + 1) > w_b / (a_b + 1), compared as integers; a later group must be strictly larger
            if weights[group] * (allocation[best] + 1) > weights[best] * (allocation[group] + 1):
                best = group
        allocation[best] += 1
    return tuple(allocation)


ALLOCATE = {"hamilton": hamilton, "jefferson": jefferson}


# --------------------------------------------------------------------------
# Tie structure: every tie set is base + any k of the tied groups T

def hamilton_ties(weights, house):
    """From the sorted remainders: groups above the cutoff remainder go up, k of the groups at it go up."""
    total = sum(weights)
    lower, remainder = zip(*(divmod(w * house, total) for w in weights))
    seats = house - sum(lower)
    if seats == 0:
        return tuple(lower), (), 0
    cutoff = sorted(remainder, reverse=True)[seats - 1]
    base = tuple(f + (r > cutoff) for f, r in zip(lower, remainder))
    tied = tuple(i for i, r in enumerate(remainder) if r == cutoff)
    return base, tied, house - sum(base)


def jefferson_ties(weights, house):
    """From the sequential award: the h-th largest quotient is the smallest w_i / a_i over groups with seats;
    every group with a quotient equal to it can hold the last seat at that value."""
    if house == 0:
        return (0,) * len(weights), (), 0
    award = jefferson(weights, house, tuple(range(len(weights))))
    # the threshold num/den = min over a_i > 0 of w_i / a_i, compared as integers
    num, den = None, None
    for i, a in enumerate(award):
        if a and (num is None or weights[i] * den < num * a):
            num, den = weights[i], a
    base = tuple(a - (a > 0 and weights[i] * den == num * a) for i, a in enumerate(award))
    tied = tuple(i for i, b in enumerate(base) if weights[i] * den == num * (b + 1))
    return base, tied, house - sum(base)


TIES = {"hamilton": hamilton_ties, "jefferson": jefferson_ties}


def normalise(structure):
    """A tie set of one member has no tied groups."""
    base, tied, k = structure
    if k == len(tied):
        return tuple(b + (i in tied) for i, b in enumerate(base)), (), 0
    return structure


def members(structure):
    base, tied, k = structure
    return sorted(tuple(b + (i in chosen) for i, b in enumerate(base)) for chosen in map(set, combinations(tied, k)))


def choose(structure, order):
    """The member a priority order picks: the first k tied groups in that order get the extra seat."""
    base, tied, k = structure
    chosen = [group for group in order if group in tied][:k]
    return tuple(b + (i in chosen) for i, b in enumerate(base))


def loss(before, after):
    return any(a < b for a, b in zip(after, before))


# --------------------------------------------------------------------------
# One block

def stratum(weights, before, after):
    ties = [tied for _, tied, _ in (before, after) if tied]
    if not ties:
        return "S0"
    if all(len({weights[i] for i in tied}) == 1 for tied in ties):
        return "S1"
    return "S2"


def orders_losing(before, after, n):
    """How many of the n! priority orders lose a seat on this transition. Only the relative order of the groups
    tied at either end matters, so each induced order of that union stands for n! / |union|! orders."""
    union = sorted(set(before[1]) | set(after[1]))
    if not union:
        return factorial(n) * loss(before[0], after[0])
    count = sum(loss(choose(before, order), choose(after, order)) for order in permutations(union))
    return count * (factorial(n) // factorial(len(union)))


def inconsistent(before, after):
    """Some member of the tie set at h and some member at h + 1 show a loss."""
    return any(loss(a, b) for a in members(before) for b in members(after))


def empty_side():
    return {"strata": {s: {"transitions": 0, "losses": {r: 0 for r in RULES}, "loss_under_every_order": 0,
                           "loss_under_some_order": 0, "inconsistent_resolution": 0} for s in STRATA},
            "quota_violations": {r: 0 for r in RULES},
            "permutation_classes": {"all": 0, "some": 0, "none": 0}}


def within_quota(weights, house, allocation):
    total = sum(weights)
    return all(w * house // total <= a <= -(-w * house // total) for w, a in zip(weights, allocation))


def orbit(weights):
    size = factorial(len(weights))
    for value in set(weights):
        size //= factorial(weights.count(value))
    return size


def compute_block(total, groups, house, oracle=None):
    """Every count of one block, with the block's own controls. Deterministic: the output is canonical JSON."""
    oracle = oracle or load("apportionment_ties_oracle", FOLDER / "oracle.py")
    last = house + 1 == total
    n = groups
    table = {"case_id": cases.case_id(total, groups, house), "total": total, "groups": groups, "house_before": house,
             "profiles": 0, "classes": 0, "allocations": 0, "class_transitions": 0,
             "hamilton": empty_side(), "jefferson": empty_side(), "witnesses": {}}
    checks = {"oracle_tie_sets_and_rule_choice": True, "seat_conservation": True, "hamilton_within_quota": True,
              "jefferson_house_monotone": True, "order_sensitivity_needs_s2": True, "hamilton_period": True,
              "label_symmetry": True, "prime_total_hamilton": True, "from_zero_no_loss": True}
    symmetric = {m: {} for m in METHODS}      # label-symmetric counts over ordered profiles
    by_class = {m: {} for m in METHODS}       # the same counts as orbit size x class value
    witnesses = {}
    for weights in profiles(total, groups):
        table["profiles"] += 1
        representative = weights == tuple(sorted(weights))
        table["classes"] += representative
        table["class_transitions"] += representative
        checked = (house, house + 1) if last else (house,)
        table["allocations"] += len(checked)
        flags = {}
        for method in METHODS:
            side = table[method]
            before = normalise(TIES[method](weights, house))
            after = normalise(TIES[method](weights, house + 1))
            # Named rules: the defining algorithm, checked against the tie structure and the oracle at every
            # allocation this block owns (h, and h + 1 = W in the last block of a cell).
            rule_alloc = {}
            for size, structure in zip((house, house + 1), (before, after)):
                for rule in RULES:
                    order = priority(rule, weights)
                    chosen = choose(structure, order)
                    if size in checked:
                        defined = ALLOCATE[method](weights, size, order)
                        expected = oracle.TIE_SETS[method](weights, size)
                        if not (defined == chosen and expected == members(structure) and defined in expected
                                and oracle.select(expected, oracle.priority(rule, weights)) == defined):
                            checks["oracle_tie_sets_and_rule_choice"] = False
                        if sum(defined) != size:
                            checks["seat_conservation"] = False
                        if not within_quota(weights, size, defined):
                            side["quota_violations"][rule] += 1
                            if method == "hamilton":
                                checks["hamilton_within_quota"] = False
                        if method == "hamilton":
                            shifted = hamilton(weights, size + total, order)
                            if shifted != tuple(a + w for a, w in zip(defined, weights)):
                                checks["hamilton_period"] = False
                    rule_alloc[rule, size] = chosen
            s = stratum(weights, before, after)
            cell = side["strata"][s]
            cell["transitions"] += 1
            lost = {rule: loss(rule_alloc[rule, house], rule_alloc[rule, house + 1]) for rule in RULES}
            for rule in RULES:
                cell["losses"][rule] += lost[rule]
            count = orders_losing(before, after, n)
            every, some = count == factorial(n), 0 < count < factorial(n)
            cell["loss_under_every_order"] += every
            cell["loss_under_some_order"] += some
            mixed = inconsistent(before, after)
            cell["inconsistent_resolution"] += mixed
            if some and s != "S2":
                checks["order_sensitivity_needs_s2"] = False
            if method == "jefferson" and count:
                checks["jefferson_house_monotone"] = False
            if house == 0 and (count or any(lost.values())):
                checks["from_zero_no_loss"] = False   # protocol limits: 0 -> 1 seat cannot contain a loss
            if representative:
                side["permutation_classes"]["all" if every else "some" if some else "none"] += 1
            values = {f"{s}.transitions": 1, "every": every, "some": some, "inconsistent": mixed}
            for key, value in values.items():
                symmetric[method][key] = symmetric[method].get(key, 0) + value
                if representative:
                    by_class[method][key] = by_class[method].get(key, 0) + orbit(weights) * value
            flags[method] = lost
            if len({lost[r] for r in RULE_CLASSES}) > 1:
                witnesses.setdefault(f"{method}_rule_classes_disagree", {"weights": list(weights), "losses": lost})
            if method == "hamilton" and every:
                witnesses.setdefault("hamilton_loss_under_every_order", {"weights": list(weights)})
    for method in METHODS:
        strata = table[method]["strata"]
        if any(strata[s]["losses"]["index"] != strata[s]["losses"]["high_index"] for s in STRATA):
            checks["label_symmetry"] = False
        if symmetric[method] != by_class[method]:
            checks["label_symmetry"] = False
    if total % 2 and all(total % d for d in range(2, total)):   # a prime total
        strata = table["hamilton"]["strata"]
        if strata["S2"]["transitions"] or any(len({strata[s]["losses"][r] for r in RULE_CLASSES}) > 1 for s in STRATA):
            checks["prime_total_hamilton"] = False
    table["witnesses"] = witnesses
    table["checks"] = checks
    return table


# --------------------------------------------------------------------------
# Adding blocks up

def add(into, value):
    """Sum two block tables of the same shape, key by key."""
    for key, item in value.items():
        if isinstance(item, dict):
            add(into.setdefault(key, {}), item)
        else:
            into[key] = into.get(key, 0) + item
    return into


def side_totals(side):
    strata = side["strata"]
    total = lambda key: sum(strata[s][key] for s in STRATA)
    return {"losses": {r: sum(strata[s]["losses"][r] for s in STRATA) for r in RULES},
            "loss_under_every_order": total("loss_under_every_order"),
            "loss_under_some_order": total("loss_under_some_order"),
            "inconsistent_resolution": total("inconsistent_resolution"),
            "quota_violations": side["quota_violations"], "permutation_classes": side["permutation_classes"],
            "strata": strata}


def summarise(tables):
    """The reported block of a set of block tables: totals, both methods, by stratum and by cell."""
    out = {"blocks": len(tables), "transitions": 0, "allocations": 0, "class_transitions": 0}
    sides = {m: {} for m in METHODS}
    cells = {}
    for table in tables:
        out["transitions"] += table["profiles"]
        out["allocations"] += table["allocations"]
        out["class_transitions"] += table["class_transitions"]
        for method in METHODS:
            add(sides[method], {k: table[method][k] for k in ("strata", "quota_violations", "permutation_classes")})
        key = f"w{table['total']}-n{table['groups']}"
        cell = cells.setdefault(key, {"transitions": 0, "hamilton": {}, "jefferson": {}})
        cell["transitions"] += table["profiles"]
        for method in METHODS:
            add(cell[method], {k: table[method][k] for k in ("strata", "quota_violations", "permutation_classes")})
    for method in METHODS:
        out[method] = side_totals(sides[method])
    for cell in cells.values():
        for method in METHODS:
            cell[method] = side_totals(cell[method])
        losses = cell["hamilton"]["losses"]
        cell["rule_classes_equal"] = len({losses[r] for r in RULE_CLASSES}) == 1
    out["cells"] = dict(sorted(cells.items()))
    out["from_zero"] = from_zero(tables)
    return out


def from_zero(tables):
    """The 0 -> 1 seat transitions on their own line (protocol limits): they cannot contain a loss."""
    first = [t for t in tables if t["house_before"] == 0]
    line = {"blocks": len(first), "transitions": sum(t["profiles"] for t in first)}
    for method in METHODS:
        strata = [t[method]["strata"][s] for t in first for s in STRATA]
        line[method] = {"losses": {r: sum(c["losses"][r] for c in strata) for r in RULES},
                        "loss_under_every_order": sum(c["loss_under_every_order"] for c in strata),
                        "loss_under_some_order": sum(c["loss_under_some_order"] for c in strata)}
    return line


def smallest_witness(tables, key):
    """The first witness ordered by (groups, total, house size before, weights)."""
    found = [(t["groups"], t["total"], t["house_before"], t["witnesses"][key]["weights"], t) for t in tables
             if key in t["witnesses"]]
    if not found:
        return None
    groups, total, house, weights, table = min(found, key=lambda item: item[:4])
    return {"case_id": table["case_id"], "groups": groups, "total": total, "house_before": house,
            **table["witnesses"][key]}


def hypothesis(summary, tables):
    differing = [key for key, cell in summary["cells"].items() if not cell["rule_classes_equal"]]
    return {"holds": not differing, "cells_differing": differing,
            "smallest_witness": smallest_witness(tables, "hamilton_rule_classes_disagree")}


# --------------------------------------------------------------------------
# Global controls

def grid_report():
    cells = {}
    for total in cases.TOTALS:
        for groups in cases.GROUPS:
            listed = list(profiles(total, groups))
            classes = {tuple(sorted(p)) for p in listed}
            cells[f"w{total}-n{groups}"] = {"profiles": len(listed), "classes": len(classes),
                                            "transitions": len(listed) * total, "allocations": len(listed) * (total + 1),
                                            "class_transitions": len(classes) * total,
                                            "formula_profiles": cases.profiles_in_cell(total, groups),
                                            "formula_classes": cases.partitions(total, groups)}
    sum_of = lambda key: sum(cell[key] for cell in cells.values())
    return {"profiles": sum_of("profiles"), "transitions": sum_of("transitions"), "allocations": sum_of("allocations"),
            "classes": sum_of("classes"), "class_transitions": sum_of("class_transitions"),
            "blocks": len(cases.blocks()), "cells": cells}


def supporting_enumerations_hold(reported):
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    return all(lookup(reported, item["result_field"].removeprefix("reported.")) == item["count"]
               for item in protocol["inclusion"]["supporting_enumerations"])


def lookup(data, path):
    for key in path.split("."):
        data = data[key]
    return data


def pinned_parent():
    """The parent's method and published result, refused unless their SHA-256 equal the protocol's inputs."""
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    for item in protocol["inputs"]:
        actual = sha256((ROOT / item["path"]).read_bytes())
        if actual != item["sha256"]:
            raise ValueError(f"{item['path']} has SHA-256 {actual}, not the registered {item['sha256']}")
    module = load("apportionment_parent", PARENT / "experiment.py")
    published = json.loads((PARENT / "result.json").read_text(encoding="utf-8"))
    return module, published


def parent_regression(tables):
    """Counts of the parent's grid recomputed here, and every allocation equal to the parent's hamilton() and jefferson()."""
    parent, published = pinned_parent()
    low, high = PARENT_HOUSES
    order = tuple(range(3))
    same_allocations = all(
        parent.hamilton(list(w), h)[0] == list(hamilton(w, h, order)) and parent.jefferson(list(w), h) == list(jefferson(w, h, order))
        for w in profiles(30, 3) for h in range(low, high + 1))
    blocks = {t["house_before"]: t for t in tables if (t["total"], t["groups"]) == (30, 3)}
    transitions = [blocks[h] for h in range(low, high)]
    ham = lambda t, s=STRATA: sum(t["hamilton"]["strata"][x]["losses"]["index"] for x in s)
    recomputed = {
        "transitions": sum(t["profiles"] for t in transitions),
        "hamilton_loss_count": sum(ham(t) for t in transitions),
        "strict_hamilton_transitions": sum(t["hamilton"]["strata"]["S0"]["transitions"] for t in transitions),
        "strict_hamilton_loss_count": sum(ham(t, ("S0",)) for t in transitions),
        "jefferson_loss_count": sum(t["jefferson"]["strata"][s]["losses"]["index"] for t in transitions for s in STRATA),
        # allocations at h = 3 ... 15: block h owns house size h
        "allocations_per_rule": sum(blocks[h]["profiles"] for h in range(low, high + 1)),
        "jefferson_quota_violation_count": sum(blocks[h]["jefferson"]["quota_violations"]["index"] for h in range(low, high + 1)),
    }
    published_counts = {key: published[key] for key in PARENT_COUNTS}
    ok = same_allocations and recomputed == PARENT_COUNTS == published_counts
    return ok, recomputed


def fixtures(oracle):
    order3 = (0, 1, 2)
    ham = lambda w, h: hamilton(w, h, order3)
    tie = lambda w, h: bool(normalise(hamilton_ties(w, h))[1])
    return {
        "[6,6,2] 10 -> 11": ham((6, 6, 2), 10) == (4, 4, 2) and ham((6, 6, 2), 11) == (5, 5, 1),
        "[2,6,22] 7 -> 8": ham((2, 6, 22), 7) == (1, 1, 5) and ham((2, 6, 22), 8) == (0, 2, 6)
        and not tie((2, 6, 22), 7) and not tie((2, 6, 22), 8),
        "[1,1,28] Jefferson at 15": jefferson((1, 1, 28), 15, order3) == (0, 0, 15) and 28 * 15 // 30 == 14
        and -(-28 * 15 // 30) == 14,
        "[1,4,25] Hamilton tie set at 10": len(oracle.hamilton_set((1, 4, 25), 10)) == 3
        and len(members(normalise(hamilton_ties((1, 4, 25), 10)))) == 3,
    }


# --------------------------------------------------------------------------
# The sweep record (committed after the bounded dispatch)

def sweep_folders(root=None):
    root = Path(root) if root else FOLDER / "sweep"
    return sorted(path for path in root.glob("*") if (path / "outcomes.jsonl").is_file()) if root.is_dir() else []


def read_sweep(folder):
    """Block tables of a committed sweep record, each bound to the digest its ledger row records."""
    ledger = [json.loads(line) for line in (folder / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    outcomes = [json.loads(line) for line in (folder / "outcomes.jsonl").read_text(encoding="utf-8").splitlines()]
    planned = [cases.case_id(*block) for block in cases.blocks()]
    rows = {row["case_id"]: row for row in ledger}
    complete = (sorted(row["case_id"] for row in ledger) == planned and len(rows) == len(ledger)
                and all(row["status"] == "completed" and row["run_id"] and row["attempt"] for row in ledger))
    tables, bound = {}, True
    for outcome in outcomes:
        table = outcome.get("table")
        digest = sha256(canonical(table)) if table is not None else None
        bound &= digest == outcome["trace_sha256"] == rows.get(outcome["case_id"], {}).get("output_sha256")
        bound &= table is not None and table["case_id"] == outcome["case_id"]
        tables[outcome["case_id"]] = table
    complete &= sorted(tables) == planned
    return {"run_id": folder.name, "complete": complete, "bound": bound, "tables": tables,
            "ledger_rows": len(ledger), "ledger_blocks": len(rows)}


# --------------------------------------------------------------------------
# The suite run

def observe():
    oracle = load("apportionment_ties_oracle", FOLDER / "oracle.py")
    sub = [compute_block(*block, oracle=oracle) for block in cases.subgrid()]
    sampled = [compute_block(*block, oracle=oracle) for block in cases.sample()]
    suite_digests = {t["case_id"]: sha256(canonical(t)) for t in sub + sampled}
    grid = grid_report()
    regression_ok, regression = parent_regression(sub)
    fixture_results = fixtures(oracle)
    planned = [cases.case_id(*block) for block in cases.blocks()]
    sweeps = [read_sweep(folder) for folder in sweep_folders()]
    sweep_tables = [list(s["tables"][c] for c in planned) for s in sweeps if s["complete"] and s["bound"]]
    computed = sub + sampled + [t for tables in sweep_tables for t in tables]
    block_ok = lambda name: all(t["checks"][name] for t in computed)
    subgrid = summarise(sub)
    overlap = [t for t in sub if PARENT_HOUSES[0] <= t["house_before"] < PARENT_HOUSES[1]]
    reported = {
        "grid": {key: grid[key] for key in ("profiles", "transitions", "allocations", "classes", "class_transitions", "blocks")},
        "grid_cells": grid["cells"],
        "subgrid": subgrid,
        "parent_overlap": {"transitions": sum(t["profiles"] for t in overlap), "regression": regression},
        "suite_blocks": suite_digests,
        "fixtures": fixture_results,
        "sweep": {"status": "not_run", "planned_blocks": len(planned),
                  "note": "No sweep record yet. Until sweep/<run_id>/ is committed, grid_counts' ledger clause, "
                          "subgrid_matches_sweep and ledger_complete check the plan only, and the sweep totals "
                          "and H1 are not reported."},
    }
    if sweeps:
        tables = sweep_tables[0] if sweep_tables else []
        summary = summarise(tables) if tables else None
        rest = [t for t in tables if not (t["total"] == 30 and t["groups"] == 3 and PARENT_HOUSES[0] <= t["house_before"] < PARENT_HOUSES[1])]
        reported["sweep"] = {
            "status": "verified" if sweep_tables else "invalid", "run_id": sweeps[0]["run_id"],
            **(summary or {}),
            "without_parent_overlap": summarise(rest) if rest else None,
            "hypothesis": hypothesis(summary, tables) if summary else None,
            "smallest_loss_under_every_order": smallest_witness(tables, "hamilton_loss_under_every_order") if tables else None,
        }
    checks = {
        "grid_counts": all(c["profiles"] == c["formula_profiles"] and c["classes"] == c["formula_classes"]
                           for c in grid["cells"].values())
        and (grid["profiles"], grid["transitions"], grid["allocations"], grid["classes"], grid["class_transitions"])
        == (8555, 261145, 269700, 586, 17885) and len(planned) == 122 == len(set(planned))
        # "the ledger has 122 blocks": read from the sweep ledger once one is committed; before that, the plan
        and all(s["ledger_rows"] == 122 == s["ledger_blocks"] for s in sweeps),
        "parent_regression": regression_ok,
        "oracle_tie_sets_and_rule_choice": block_ok("oracle_tie_sets_and_rule_choice"),
        "seat_conservation": block_ok("seat_conservation"),
        "hamilton_within_quota": block_ok("hamilton_within_quota"),
        "jefferson_house_monotone": block_ok("jefferson_house_monotone"),
        "prime_total_hamilton": block_ok("prime_total_hamilton"),
        "label_symmetry": block_ok("label_symmetry"),
        "order_sensitivity_needs_s2": block_ok("order_sensitivity_needs_s2"),
        "hamilton_period": block_ok("hamilton_period"),
        "fixtures": all(fixture_results.values()),
        # Before the sweep record is committed, the next two cover the plan only (see reported.sweep: null).
        "subgrid_matches_sweep": all(all(s["tables"].get(case) is not None and sha256(canonical(s["tables"][case])) == digest
                                         for case, digest in suite_digests.items()) for s in sweeps),
        "ledger_complete": len(planned) == 122 and all(s["complete"] and s["bound"] for s in sweeps),
        "reported_recomputed": recount(sub) == subgrid and supporting_enumerations_hold(reported)
        and (not sweep_tables or sweep_recomputed(sweep_tables[0], reported["sweep"])),
        "from_zero_no_loss": block_ok("from_zero_no_loss") and all(
            not any(line[m]["losses"].values()) and not line[m]["loss_under_every_order"]
            and not line[m]["loss_under_some_order"] for m in METHODS
            for line in [subgrid["from_zero"], reported["sweep"].get("from_zero")] if line is not None),
    }
    if not all(checks.values()):
        raise ValueError(f"a registered control failed: {checks}")
    return {"study": STUDY, "protocol": "protocol/v1.json", "checks": checks, "reported": reported}


def recount(tables):
    """Every number of summarise(tables) again, by plain loops over the block tables. It shares no code with
    summarise, add or side_totals, so a fault in any derived total (losses by rule, the order counts, a cell's
    rule_classes_equal, the 0 -> 1 line) makes the two differ."""
    def side(selected, method):
        strata = {s: {"transitions": 0, "losses": {r: 0 for r in RULES}, "loss_under_every_order": 0,
                      "loss_under_some_order": 0, "inconsistent_resolution": 0} for s in STRATA}
        quota = {r: 0 for r in RULES}
        classes = {"all": 0, "some": 0, "none": 0}
        losses = {r: 0 for r in RULES}
        every = some = mixed = 0
        for t in selected:
            for s in STRATA:
                cell = t[method]["strata"][s]
                strata[s]["transitions"] += cell["transitions"]
                strata[s]["loss_under_every_order"] += cell["loss_under_every_order"]
                strata[s]["loss_under_some_order"] += cell["loss_under_some_order"]
                strata[s]["inconsistent_resolution"] += cell["inconsistent_resolution"]
                every += cell["loss_under_every_order"]
                some += cell["loss_under_some_order"]
                mixed += cell["inconsistent_resolution"]
                for r in RULES:
                    strata[s]["losses"][r] += cell["losses"][r]
                    losses[r] += cell["losses"][r]
            for r in RULES:
                quota[r] += t[method]["quota_violations"][r]
            for k in classes:
                classes[k] += t[method]["permutation_classes"][k]
        return {"losses": losses, "loss_under_every_order": every, "loss_under_some_order": some,
                "inconsistent_resolution": mixed, "quota_violations": quota, "permutation_classes": classes,
                "strata": strata}

    out = {"blocks": len(tables), "transitions": sum(t["profiles"] for t in tables),
           "allocations": sum(t["allocations"] for t in tables),
           "class_transitions": sum(t["class_transitions"] for t in tables)}
    for method in METHODS:
        out[method] = side(tables, method)
    cells = {}
    for key in sorted({f"w{t['total']}-n{t['groups']}" for t in tables}):
        members = [t for t in tables if f"w{t['total']}-n{t['groups']}" == key]
        cell = {"transitions": sum(t["profiles"] for t in members)}
        for method in METHODS:
            cell[method] = side(members, method)
        index_losses = cell["hamilton"]["losses"]
        cell["rule_classes_equal"] = (index_losses["index"] == index_losses["larger_weight"]
                                      == index_losses["smaller_weight"])
        cells[key] = cell
    out["cells"] = cells
    first = [t for t in tables if t["house_before"] == 0]
    line = {"blocks": len(first), "transitions": sum(t["profiles"] for t in first)}
    for method in METHODS:
        totals = side(first, method)
        line[method] = {k: totals[k] for k in ("losses", "loss_under_every_order", "loss_under_some_order")}
    out["from_zero"] = line
    return out


def sweep_recomputed(tables, sweep):
    """The sweep's reported totals, the totals without the parent's overlap, H1 and both witnesses, all again."""
    expected = recount(tables)
    if any(sweep.get(key) != value for key, value in expected.items()):
        return False
    rest = [t for t in tables if not (t["total"] == 30 and t["groups"] == 3
                                      and PARENT_HOUSES[0] <= t["house_before"] < PARENT_HOUSES[1])]
    if sweep.get("without_parent_overlap") != (recount(rest) if rest else None):
        return False
    ordered = sorted(tables, key=lambda t: (t["groups"], t["total"], t["house_before"]))

    def first_witness(key):
        for t in ordered:
            if key in t["witnesses"]:
                return {"case_id": t["case_id"], "groups": t["groups"], "total": t["total"],
                        "house_before": t["house_before"], **t["witnesses"][key]}
        return None

    differing = [key for key, cell in expected["cells"].items() if not cell["rule_classes_equal"]]
    h1 = {"holds": not differing, "cells_differing": differing,
          "smallest_witness": first_witness("hamilton_rule_classes_disagree")}
    return (sweep.get("hypothesis") == h1
            and sweep.get("smallest_loss_under_every_order") == first_witness("hamilton_loss_under_every_order"))


def write(result, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path, help="write the suite result here")
    group.add_argument("--block", help="print one block as canonical JSON, e.g. the suite block w31-n4-h03; compute no other block before the dispatched sweep")
    args = parser.parse_args(argv)
    if args.block:
        try:
            block = cases.parse(args.block)
        except ValueError as error:
            parser.error(str(error))
        table = compute_block(*block)
        sys.stdout.buffer.write(canonical(table))
        return 0 if all(table["checks"].values()) else 1
    write(observe(), args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
