"""Checkpoint publication cadence and consistency-proof cost (#132), as registered in protocol/v1.json.

A client holds a verified checkpoint at size a and catches up to size b of a
1,025-entry RFC 9162 log. Under periodic-k it verifies one consistency proof to
every published multiple of k strictly between a and b, then one to b; under
direct it verifies one proof from a to b. For every route the study counts H
(proof hashes), C (checkpoints verified) and V (hash invocations of the RFC
verification steps). Every distinct hop is verified by the upstream Go verifier,
through the parent study's verify(), and by verifier.py.
"""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from functools import cache
import hashlib
import importlib.util
from itertools import combinations
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
METHODS = HERE.parent
PROTOCOL = HERE / "protocol" / "v1.json"
LOG_SIZE = 1025
DIGEST_BYTES = 32
SIZES = tuple(sorted({2 ** j + d for j in range(1, 11) for d in (-1, 0, 1)}))
PERIODS = tuple(k for k in SIZES if k <= 513)
POLICIES = ("direct",) + tuple(f"periodic-{k}" for k in PERIODS)
RETROSPECTIVE_LIMIT = 128
SMALL_HOP = (3, 7)
LARGE_HOP = (513, 1025)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pinned_inputs():
    """The parent files the protocol pins, by path and SHA-256; a changed parent stops the run."""
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    root = METHODS.parent
    for item in protocol["inputs"]:
        actual = _sha256(root / item["path"])
        if actual != item["sha256"]:
            raise ValueError(f"{item['path']}: SHA-256 {actual} differs from protocol v1 ({item['sha256']})")
    return protocol


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PROTOCOL_DATA = _pinned_inputs()
PARENT = _load("checkpoint_consistency_parent", METHODS / "experiment-checkpoint-consistency" / "experiment.py")
INCLUSION = _load("merkle_inclusion_parent", METHODS / "experiment-merkle-inclusion" / "experiment.py")
VERIFIER = _load("checkpoint_cadence_verifier", HERE / "verifier.py")

RECORDS = tuple(f"release-{i:04d}".encode("ascii") for i in range(LOG_SIZE))
LEAVES = tuple(INCLUSION.leaf_hash(record) for record in RECORDS)
AMENDED_FIRST_LEAF = INCLUSION.leaf_hash(b"amended-release-0000")


def _split(size):
    return 1 << ((size - 1).bit_length() - 1)


@cache
def node(start, size):
    """MTH of leaves[start:start + size] (RFC 9162 section 2.1.1)."""
    if size == 1:
        return LEAVES[start]
    split = _split(size)
    return INCLUSION.parent_hash(node(start, split), node(start + split, size - split))


@cache
def amended_node(start, size):
    """The same tree in a history whose first leaf was replaced."""
    if start > 0:
        return node(start, size)
    if size == 1:
        return AMENDED_FIRST_LEAF
    split = _split(size)
    return INCLUSION.parent_hash(amended_node(start, split), node(start + split, size - split))


def make_case(old, new, history=node):
    return {"old_size": old, "new_size": new, "old_root": node(0, old), "new_root": history(0, new),
            "path": [history(start, size) for start, size in PARENT.proof_ranges(old, new)]}


def period_of(policy):
    return None if policy == "direct" else int(policy.split("-")[1])


def route_sizes(a, b, period):
    """Checkpoints a client verifies, in order, starting from its verified state a."""
    if period is None:
        return [a, b]
    first = (a // period + 1) * period
    return [a] + list(range(first, b, period)) + [b]


def route_is_complete(a, b, period, sizes):
    """Accounting check written from the definition, not from route_sizes()."""
    published = {m for m in range(a + 1, b) if period is not None and m % period == 0}
    return (sizes[0] == a and sizes[-1] == b and all(x < y for x, y in zip(sizes, sizes[1:]))
            and set(sizes[1:-1]) == published)


@cache
def hop_hashes(old, new):
    return len(PARENT.proof_ranges(old, new))


@cache
def hop_verifier_hashes(old, new):
    case = make_case(old, new)
    accepted, count = VERIFIER.verify_consistency(old, new, case["old_root"], case["new_root"], case["path"])
    if not accepted:
        raise ValueError(f"verifier.py rejected the generated proof {old} -> {new}")
    return count


def route(a, b, policy):
    sizes = route_sizes(a, b, period_of(policy))
    hops = list(zip(sizes, sizes[1:]))
    return {"id": f"a{a}-b{b}-{policy}", "a": a, "b": b, "policy": policy, "sizes": sizes,
            "H": sum(hop_hashes(x, y) for x, y in hops), "C": len(hops),
            "V": sum(hop_verifier_hashes(x, y) for x, y in hops)}


# Fixture kind -> the parent study's fixture of the same kind (methodology/experiment-checkpoint-consistency/
# result.json). Kinds with no parent counterpart map to None: two nodes swapped, wrong old root, wrong new root
# and the valid 513 -> 1,025 hop. Their expected verdicts follow RFC 9162 section 2.1.4.2 alone.
PARENT_FIXTURE_KIND = {"rfc-3-of-7": "three-to-seven", "rfc-4-of-7": "four-to-seven", "rfc-6-of-7": "six-to-seven",
                       "truncated-path": "truncated-path", "extra-node": "extra-node",
                       "first-leaf-replaced": "later-history-replaced-first-leaf"}


def parent_fixture_of(name):
    kind = name.split("-", 1)[1] if name.startswith(("small-", "large-")) else name
    return PARENT_FIXTURE_KIND.get(kind)


def fixtures():
    """Accept and reject cases replayed by both verifiers and published as consistency-vectors.json."""
    cases = [(f"rfc-{old}-of-7", make_case(old, 7), True) for old in (3, 4, 6)]
    for label, (old, new) in (("small", SMALL_HOP), ("large", LARGE_HOP)):
        good = make_case(old, new)
        path = good["path"]
        if len(path) < 2 or path[0] == path[1]:
            raise ValueError(f"{old} -> {new} cannot carry the swapped-nodes fixture")
        flip = lambda digest: digest[:-1] + bytes([digest[-1] ^ 1])
        if label == "large":
            cases.append((f"{label}-valid", good, True))
        cases += [
            (f"{label}-truncated-path", {**good, "path": path[:-1]}, False),
            (f"{label}-extra-node", {**good, "path": path + [node(0, 1)]}, False),
            (f"{label}-two-nodes-swapped", {**good, "path": [path[1], path[0]] + path[2:]}, False),
            (f"{label}-wrong-old-root", {**good, "old_root": flip(good["old_root"])}, False),
            (f"{label}-wrong-new-root", {**good, "new_root": flip(good["new_root"])}, False),
            (f"{label}-first-leaf-replaced", make_case(old, new, amended_node), False),
        ]
    return cases


def vectors_document():
    rows = [{"id": name, "old_size": case["old_size"], "new_size": case["new_size"],
             "old_root_hex": case["old_root"].hex(), "new_root_hex": case["new_root"].hex(),
             "path_hex": [value.hex() for value in case["path"]], "expected": expected}
            for name, case, expected in fixtures()]
    document = {"schema_version": 1,
                "description": "RFC 9162 consistency proofs over ASCII leaves release-0000 onward with SHA-256. "
                               "Each case gives old and new tree sizes and roots and the proof path, hex encoded; "
                               "expected is the verdict of RFC 9162 section 2.1.4.2.",
                "generator": "methodology/experiment-checkpoint-cadence/experiment.py --emit-vectors",
                "vectors": rows}
    return (json.dumps(document, indent=2) + "\n").encode("utf-8")


def python_verdicts(cases):
    return [VERIFIER.verify_consistency(c["old_size"], c["new_size"], c["old_root"], c["new_root"], c["path"])[0]
            for c in cases]


def route_table(routes):
    lines = ["route_id,a,b,policy,hashes,checkpoints,verifier_hashes"]
    lines += [f"{r['id']},{r['a']},{r['b']},{r['policy']},{r['H']},{r['C']},{r['V']}" for r in routes]
    return ("\n".join(lines) + "\n").encode("ascii")


def informative(row):
    return row["policy"] != "direct" and row["C"] > 1


def ratio(value):
    value = Fraction(value)
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def summarise(rows):
    """Every number in reported, from the route rows alone (a, b, policy, H, C, V)."""
    by_trace = defaultdict(dict)
    for row in rows:
        by_trace[row["a"], row["b"]][row["policy"]] = row
    traces = sorted(by_trace)
    retro = {t for t in traces if t[1] <= RETROSPECTIVE_LIMIT}

    def stratum(trace, period):
        return "aligned" if trace[0] % period == 0 else "unaligned"

    scopes = {"all": traces, "without_retrospective": [t for t in traces if t not in retro]}

    totals = {}
    for metric, key in (("hashes", "H"), ("checkpoints", "C"), ("verifier_hashes", "V")):
        per_policy = {}
        for policy in POLICIES:
            entry = {scope: sum(by_trace[t][policy][key] for t in chosen) for scope, chosen in scopes.items()}
            period = period_of(policy)
            if period is not None:
                for name in ("aligned", "unaligned"):
                    part = {}
                    for scope, chosen in scopes.items():
                        picked = [t for t in chosen if stratum(t, period) == name]
                        part[scope] = {"traces": len(picked), "total": sum(by_trace[t][policy][key] for t in picked)}
                    entry[name] = {**part["all"], "without_retrospective": part["without_retrospective"]}
            per_policy[policy] = entry
        totals[metric] = per_policy

    periodic = [row for row in rows if row["policy"] != "direct"]
    useful = [row for row in periodic if informative(row)]
    direct = {t: by_trace[t]["direct"]["H"] for t in traces}
    def h1_counts(chosen):
        return {"informative_routes": len(chosen),
                "cheaper_than_direct": sum(row["H"] < direct[row["a"], row["b"]] for row in chosen),
                "equal_to_direct": sum(row["H"] == direct[row["a"], row["b"]] for row in chosen),
                "more_than_direct": sum(row["H"] > direct[row["a"], row["b"]] for row in chosen)}

    h1 = {**h1_counts(useful),
          "without_retrospective": h1_counts([row for row in useful if (row["a"], row["b"]) not in retro])}

    def h2_block(chosen, periods):
        sums = [sum(by_trace[t][f"periodic-{k}"]["H"] for t in chosen) for k in periods]
        if not chosen:
            # No trace in this stratum: there is nothing to compare, so no verdict rather than holds=false.
            return {"traces": 0, "hashes": sums, "holds": None, "empty": True}
        return {"traces": len(chosen), "hashes": sums, "holds": sums[1] < sums[0] and sums[1] < sums[2]}

    def h2_full(chosen, periods):
        # Strata by the centre period 2^j (registered reading); "unaligned" can still start on a multiple of
        # 2^j - 1 or 2^j + 1, so a robustness split by any of the three periods is reported beside it.
        return {**h2_block(chosen, periods),
                "strata": {name: h2_block([t for t in chosen if stratum(t, periods[1]) == name], periods)
                           for name in ("aligned", "unaligned")},
                "strata_any_period": {
                    "any_aligned": h2_block([t for t in chosen if any(t[0] % k == 0 for k in periods)], periods),
                    "none_aligned": h2_block([t for t in chosen if all(t[0] % k for k in periods)], periods)}}

    h2 = {}
    for j in range(1, 10):
        periods = [2 ** j - 1, 2 ** j, 2 ** j + 1]
        chosen = [t for t in traces if all(informative(by_trace[t][f"periodic-{k}"]) for k in periods)]
        h2[f"j{j}"] = {"periods": periods, **h2_full(chosen, periods),
                       "without_retrospective": h2_full([t for t in chosen if t not in retro], periods)}

    strata = {}
    for period in PERIODS:
        entry = {}
        for scope, chosen in scopes.items():
            useful_traces = [t for t in chosen if informative(by_trace[t][f"periodic-{period}"])]
            entry[scope] = {"informative_traces": len(useful_traces),
                            "aligned_informative_traces": sum(t[0] % period == 0 for t in useful_traces)}
        strata[f"periodic-{period}"] = {**entry["all"], "without_retrospective": entry["without_retrospective"]}

    def compare(hf, hc, cf, cc):
        """Finer policy (hf, cf) against coarser policy (hc, cc)."""
        if (hf, cf) == (hc, cc):
            return "equal", None
        if hf <= hc and cf <= cc:
            return "finer_dominates", None
        if hc <= hf and cc <= cf:
            return "coarser_dominates", None
        if hf < hc:
            # The registered case: the finer period has fewer hashes and more checkpoints. Below M* bytes of
            # metadata per checkpoint it costs fewer total bytes.
            return "trade_off", ratio(Fraction(DIGEST_BYTES * (hc - hf), cf - cc))
        # Not in the protocol: the finer period has more hashes and fewer checkpoints. Counted, no M*.
        return "reverse_trade_off", None

    break_even = []
    ordered = [f"periodic-{k}" for k in PERIODS] + ["direct"]
    for i, finer in enumerate(ordered):
        for coarser in ordered[i + 1:]:
            row = [finer, coarser]
            for scope in scopes:
                row += list(compare(totals["hashes"][finer][scope], totals["hashes"][coarser][scope],
                                    totals["checkpoints"][finer][scope], totals["checkpoints"][coarser][scope]))
            for chosen in scopes.values():
                counts = Counter(compare(by_trace[t][finer]["H"], by_trace[t][coarser]["H"],
                                         by_trace[t][finer]["C"], by_trace[t][coarser]["C"])[0] for t in chosen)
                row += [counts["finer_dominates"], counts["equal"], counts["coarser_dominates"],
                        counts["trade_off"], counts["reverse_trade_off"]]
            break_even.append(row)

    hops = sum(row["C"] for row in rows)
    return {"grid": {"sizes": len({s for t in traces for s in t}), "traces": len(traces), "routes": len(rows),
                     "degenerate_routes": len(periodic) - len(useful), "informative_routes": len(useful),
                     "hops": hops, "longest_route_hops": max(row["C"] for row in rows),
                     "retrospective_traces": len(retro)},
            "h1": h1, "h2": h2, "totals": totals, "alignment": strata,
            "direct": [[a, b, direct[a, b]] for a, b in traces],
            "break_even": {"columns": ["finer", "coarser", "outcome_on_totals", "break_even_metadata_bytes",
                                       "outcome_on_totals_without_retrospective",
                                       "break_even_metadata_bytes_without_retrospective",
                                       "traces_finer_dominates", "traces_equal", "traces_coarser_dominates",
                                       "traces_trade_off", "traces_reverse_trade_off",
                                       "traces_finer_dominates_without_retrospective",
                                       "traces_equal_without_retrospective",
                                       "traces_coarser_dominates_without_retrospective",
                                       "traces_trade_off_without_retrospective",
                                       "traces_reverse_trade_off_without_retrospective"],
                           "basis": "added to the registered per-trace definition: outcome and M* on per-policy "
                                    "totals, over all 406 traces and over the 235 without the retrospective ones; "
                                    "trace columns count the per-trace outcome over all 406 traces and, with the "
                                    "_without_retrospective suffix, over the 235; trade_off is "
                                    "the registered direction (finer period: fewer hashes, more checkpoints), "
                                    "reverse_trade_off the other",
                           "rows": break_even}}


def planned_strata():
    """Control accounting: every stratum denominator, from the arithmetic definitions alone, not the routes.

    A period k is informative on (a, b) when some multiple of k lies strictly between a and b, which is
    (b - 1) // k > a // k; a trace is aligned to k when a % k == 0. Returns the same shapes summarise() reports.
    """
    traces = list(combinations(SIZES, 2))
    scopes = {"all": traces, "without_retrospective": [t for t in traces if t[1] > RETROSPECTIVE_LIMIT]}
    useful = lambda t, k: (t[1] - 1) // k > t[0] // k
    alignment, stratum_traces, h2 = {}, {}, {}
    for k in PERIODS:
        entry, part = {}, {}
        for scope, chosen in scopes.items():
            hit = [t for t in chosen if useful(t, k)]
            entry[scope] = {"informative_traces": len(hit), "aligned_informative_traces": sum(t[0] % k == 0 for t in hit)}
            part[scope] = {"aligned": sum(t[0] % k == 0 for t in chosen), "unaligned": sum(t[0] % k != 0 for t in chosen)}
        alignment[f"periodic-{k}"] = {**entry["all"], "without_retrospective": entry["without_retrospective"]}
        stratum_traces[f"periodic-{k}"] = part
    for j in range(1, 10):
        periods = (2 ** j - 1, 2 ** j, 2 ** j + 1)
        counts = {}
        for scope, chosen in scopes.items():
            hit = [t for t in chosen if all(useful(t, k) for k in periods)]
            counts[scope] = {"traces": len(hit), "aligned": sum(t[0] % periods[1] == 0 for t in hit),
                             "unaligned": sum(t[0] % periods[1] != 0 for t in hit),
                             "any_aligned": sum(any(t[0] % k == 0 for k in periods) for t in hit),
                             "none_aligned": sum(all(t[0] % k for k in periods) for t in hit)}
        h2[f"j{j}"] = counts
    return alignment, stratum_traces, h2


def strata_match(reported):
    alignment, stratum_traces, h2 = planned_strata()
    if reported["alignment"] != alignment:
        return False
    for metric in ("hashes", "checkpoints", "verifier_hashes"):
        for policy, part in stratum_traces.items():
            entry = reported["totals"][metric][policy]
            for name in ("aligned", "unaligned"):
                if (entry[name]["traces"] != part["all"][name]
                        or entry[name]["without_retrospective"]["traces"] != part["without_retrospective"][name]):
                    return False
    for key, scopes in h2.items():
        for scope, counts in scopes.items():
            block = reported["h2"][key] if scope == "all" else reported["h2"][key]["without_retrospective"]
            observed = {"traces": block["traces"],
                        **{name: block["strata"][name]["traces"] for name in ("aligned", "unaligned")},
                        **{name: block["strata_any_period"][name]["traces"] for name in ("any_aligned", "none_aligned")}}
            if observed != counts:
                return False
    return True


def table_totals(table):
    """Control reported_recomputed, second path: stratum totals and H1, straight from the CSV route table.

    Written apart from summarise(): one pass over the table lines, a start a is aligned to k when a % k == 0,
    a trace is retrospective when b <= 128, a route is informative when it has more than one hop. Returns
    {(metric, policy, stratum, scope): (traces, total)} and {scope: H1 counts}.
    """
    keys = {"hashes": 4, "checkpoints": 5, "verifier_hashes": 6}
    lines = table.decode("ascii").splitlines()[1:]
    direct, sums = {}, defaultdict(lambda: [0, 0])
    parsed = []
    for line in lines:
        cells = line.split(",")
        a, b, policy = int(cells[1]), int(cells[2]), cells[3]
        values = [int(cells[4]), int(cells[5]), int(cells[6])]
        parsed.append((a, b, policy, values))
        if policy == "direct":
            direct[a, b] = values[0]
    h1 = {scope: {"informative_routes": 0, "cheaper_than_direct": 0, "equal_to_direct": 0, "more_than_direct": 0}
          for scope in ("all", "without_retrospective")}
    for a, b, policy, values in parsed:
        if policy == "direct":
            continue
        period = int(policy.split("-")[1])
        stratum = "unaligned" if a % period else "aligned"
        in_scopes = ("all",) if b <= RETROSPECTIVE_LIMIT else ("all", "without_retrospective")
        for scope in in_scopes:
            for metric, index in keys.items():
                cell = sums[metric, policy, stratum, scope]
                cell[0] += 1
                cell[1] += values[index - 4]
            if values[1] > 1:
                outcome = ("cheaper_than_direct" if values[0] < direct[a, b] else
                           "equal_to_direct" if values[0] == direct[a, b] else "more_than_direct")
                h1[scope]["informative_routes"] += 1
                h1[scope][outcome] += 1
    return {key: tuple(value) for key, value in sums.items()}, h1


def table_totals_match(reported, table):
    sums, h1 = table_totals(table)
    reported_h1 = {key: value for key, value in reported["h1"].items() if key != "without_retrospective"}
    if reported_h1 != h1["all"] or reported["h1"]["without_retrospective"] != h1["without_retrospective"]:
        return False
    for metric, per_policy in reported["totals"].items():
        for policy, entry in per_policy.items():
            if policy == "direct":
                continue
            for stratum in ("aligned", "unaligned"):
                block = entry[stratum]
                for scope, part in (("all", block), ("without_retrospective", block["without_retrospective"])):
                    if (part["traces"], part["total"]) != sums.get((metric, policy, stratum, scope), (0, 0)):
                        return False
            # The two strata partition each scope.
            for scope in ("all", "without_retrospective"):
                parts = [entry[name] if scope == "all" else entry[name]["without_retrospective"]
                         for name in ("aligned", "unaligned")]
                if sum(part["total"] for part in parts) != entry[scope]:
                    return False
    return True


def table_comparisons(table):
    """Control reported_recomputed, third path: direct totals, H2 and the break-even table, from the CSV alone.

    Written apart from summarise() and table_totals(). The hash size comes from hashlib, not DIGEST_BYTES.
    A trace (a, b) is retrospective when b <= 128; a periodic route is informative when it has more than one
    hop; H2 strata split on a % (2^j) and on a % k for any of the three periods. Returns the direct totals as
    {(metric, scope): total}, the H2 blocks keyed like reported["h2"], the break-even columns and rows, and the
    per-trace direct lengths as [a, b, H].
    """
    hash_bytes = hashlib.sha256().digest_size
    grid = defaultdict(dict)
    for line in table.decode("ascii").splitlines()[1:]:
        _, a, b, policy, h, c, v = line.split(",")
        grid[int(a), int(b)][policy] = (int(h), int(c), int(v))
    traces = sorted(grid)
    scopes = (("all", traces), ("without_retrospective", [t for t in traces if t[1] > RETROSPECTIVE_LIMIT]))

    direct = {(metric, scope): sum(grid[t]["direct"][index] for t in chosen)
              for scope, chosen in scopes
              for index, metric in enumerate(("hashes", "checkpoints", "verifier_hashes"))}

    def block(chosen, ks):
        hashes = [sum(grid[t][f"periodic-{k}"][0] for t in chosen) for k in ks]
        if not chosen:
            return {"traces": 0, "hashes": hashes, "holds": None, "empty": True}
        return {"traces": len(chosen), "hashes": hashes, "holds": hashes[1] < min(hashes[0], hashes[2])}

    h2 = {}
    for j in range(1, 10):
        ks = [2 ** j - 1, 2 ** j, 2 ** j + 1]
        blocks = {}
        for scope, chosen in scopes:
            hit = [t for t in chosen if min(grid[t][f"periodic-{k}"][1] for k in ks) > 1]
            blocks[scope] = {**block(hit, ks),
                             "strata": {"aligned": block([t for t in hit if t[0] % ks[1] == 0], ks),
                                        "unaligned": block([t for t in hit if t[0] % ks[1] != 0], ks)},
                             "strata_any_period": {
                                 "any_aligned": block([t for t in hit if 0 in [t[0] % k for k in ks]], ks),
                                 "none_aligned": block([t for t in hit if 0 not in [t[0] % k for k in ks]], ks)}}
        h2[f"j{j}"] = {"periods": ks, **blocks["all"], "without_retrospective": blocks["without_retrospective"]}

    def outcome(fine, coarse):
        dh, dc = fine[0] - coarse[0], fine[1] - coarse[1]
        if dh == 0 and dc == 0:
            return "equal", None
        if dh <= 0 and dc <= 0:
            return "finer_dominates", None
        if dh >= 0 and dc >= 0:
            return "coarser_dominates", None
        if dh < 0:
            return "trade_off", Fraction(-dh * hash_bytes, dc)
        return "reverse_trade_off", None

    names = ("finer_dominates", "equal", "coarser_dominates", "trade_off", "reverse_trade_off")
    columns = ["finer", "coarser"]
    for suffix in ("", "_without_retrospective"):
        columns += [f"outcome_on_totals{suffix}", f"break_even_metadata_bytes{suffix}"]
    for suffix in ("", "_without_retrospective"):
        columns += [f"traces_{name}{suffix}" for name in names]
    policies = [f"periodic-{k}" for k in sorted(PERIODS)] + ["direct"]
    rows = []
    for i, finer in enumerate(policies):
        for coarser in policies[i + 1:]:
            row = [finer, coarser]
            for _, chosen in scopes:
                fine = [sum(grid[t][finer][index] for t in chosen) for index in (0, 1)]
                coarse = [sum(grid[t][coarser][index] for t in chosen) for index in (0, 1)]
                row += list(outcome(fine, coarse))
            for _, chosen in scopes:
                seen = Counter(outcome(grid[t][finer], grid[t][coarser])[0] for t in chosen)
                row += [seen[name] for name in names]
            rows.append(row)
    lengths = [[a, b, grid[a, b]["direct"][0]] for a, b in traces]
    return direct, h2, columns, rows, lengths


def table_comparisons_match(reported, table):
    return comparisons_match(reported, table_comparisons(table))


def comparisons_match(reported, expected):
    """Compare reported with the output of table_comparisons(); split out so the tests can reuse one recount."""
    direct, h2, columns, rows, lengths = expected
    # The per-trace direct lengths are the protocol's comparator; sums alone would miss values moved between traces.
    if reported["direct"] != lengths:
        return False
    for (metric, scope), total in direct.items():
        if reported["totals"][metric]["direct"][scope] != total:
            return False
    if reported["h2"] != h2:
        return False
    if reported["break_even"]["columns"] != columns:
        return False
    reported_rows = reported["break_even"]["rows"]
    if len(reported_rows) != len(rows):
        return False
    for got, want in zip(reported_rows, rows):
        # M* is reported as an exact fraction "n" or "n/d"; compare it as a number.
        got = [Fraction(cell) if index in (3, 5) and cell is not None else cell for index, cell in enumerate(got)]
        if got != want:
            return False
    return True


def recount(reported, table):
    """Control reported_recomputed: rebuild the rows from the CSV route table and compare."""
    lines = table.decode("ascii").splitlines()
    header = lines[0].split(",")
    rows = []
    for line in lines[1:]:
        values = dict(zip(header, line.split(",")))
        rows.append({"a": int(values["a"]), "b": int(values["b"]), "policy": values["policy"],
                     "H": int(values["hashes"]), "C": int(values["checkpoints"]), "V": int(values["verifier_hashes"])})
    expected = summarise(rows)
    # distinct_hops needs the checkpoint lists, which the table does not carry; accounting checks it.
    grid = {key: value for key, value in reported["grid"].items() if key != "distinct_hops"}
    return (grid == expected["grid"] and all(reported[key] == expected[key] for key in expected if key != "grid")
            and table_totals_match(reported, table) and table_comparisons_match(reported, table))


def study():
    traces = list(combinations(SIZES, 2))
    routes = [route(a, b, policy) for a, b in traces for policy in POLICIES]
    distinct = sorted({hop for r in routes for hop in zip(r["sizes"], r["sizes"][1:])})
    hop_cases = [make_case(old, new) for old, new in distinct]
    named = fixtures()
    upstream = PARENT.verify(hop_cases + [case for _, case, _ in named])
    upstream_hops, upstream_fixtures = upstream[:len(hop_cases)], upstream[len(hop_cases):]
    local_hops = python_verdicts(hop_cases)
    local_fixtures = python_verdicts([case for _, case, _ in named])

    reported = summarise(routes)
    table = route_table(routes)
    reported["grid"]["distinct_hops"] = len(distinct)
    reported["route_table"] = {"format": "csv", "rows": len(routes), "bytes": len(table),
                               "sha256": hashlib.sha256(table).hexdigest(), "emitted_by": "--emit-routes PATH"}
    vectors = vectors_document()
    reported["vectors"] = {"path": "scripts/experiment-tools/consistency-vectors.json", "cases": len(named),
                           "sha256": hashlib.sha256(vectors).hexdigest()}

    plan = {"traces": 406, "routes": 10962, "degenerate": 3341, "informative": 7215, "hops": 381750,
            "distinct": 3641, "longest": 1024, "retrospective": 171}
    h2_planned = [375, 367, 352, 328, 295, 253, 202, 142, 73]
    strata_planned = {15: (24, 349), 16: (61, 344), 17: (21, 330)}
    archive = {row["leaves"]: row["root_sha256"]
               for row in json.loads((METHODS / "experiment-merkle-inclusion/result.json").read_text())["cases"]}
    archived = [s for s in SIZES if s in archive]
    published = sorted({s for r in routes for s in r["sizes"][1:-1]} | {65, 511, 512, 513})
    rfc_paths = {3: [(2, 1), (3, 1), (0, 2), (4, 3)], 4: [(4, 3)], 6: [(4, 2), (6, 1), (0, 4)]}
    rfc_v = {3: 4, 4: 1, 6: 3}
    parent_routes = json.loads((METHODS / "experiment-checkpoint-consistency/result.json").read_text())["routes"]
    parent_totals = {tuple(r["checkpoints"]): r["total_hashes"] for r in parent_routes}
    parent_fixtures = {f["id"]: f["expected"] for f in json.loads(
        (METHODS / "experiment-checkpoint-consistency/result.json").read_text())["fixtures"]}
    mapped = [(name, expected, parent_fixture_of(name)) for name, _, expected in named]
    trace_64_128 = {r["policy"]: r for r in routes if (r["a"], r["b"]) == (64, 128)}
    grid = reported["grid"]

    checks = {
        "oracle_accepts_every_hop": (len(hop_cases) == plan["distinct"] and all(v is True for v in upstream_hops)
                                     and local_hops == upstream_hops),
        "negative_fixtures_rejected": (upstream_fixtures == [expected for _, _, expected in named]
                                       and local_fixtures == upstream_fixtures
                                       and sum(not expected for _, _, expected in named) == 12
                                       and len({parent for _, _, parent in mapped if parent}) == 6
                                       and all(expected == parent_fixtures[parent]
                                               for _, expected, parent in mapped if parent)),
        "roots_match_inclusion_archive": (len(archived) == 25
                                          and all(node(0, s).hex() == archive[s] for s in archived)
                                          and all(node(0, s) == INCLUSION.roster_root(LEAVES[:s]) for s in published)),
        "rfc_examples": all(PARENT.proof_ranges(old, 7) == path
                            and hop_verifier_hashes(old, 7) == rfc_v[old] for old, path in rfc_paths.items()),
        "accounting": (len(SIZES) == 29 and grid["sizes"] == 29 and grid["traces"] == plan["traces"]
                       and grid["routes"] == plan["routes"] == len(traces) * len(POLICIES)
                       and grid["degenerate_routes"] == plan["degenerate"]
                       and grid["informative_routes"] == plan["informative"] and grid["hops"] == plan["hops"]
                       and grid["distinct_hops"] == plan["distinct"] and grid["longest_route_hops"] == plan["longest"]
                       and grid["retrospective_traces"] == plan["retrospective"]
                       and len({r["id"] for r in routes}) == len(routes)
                       and all(route_is_complete(r["a"], r["b"], period_of(r["policy"]), r["sizes"]) for r in routes)
                       and [reported["h2"][f"j{j}"]["traces"] for j in range(1, 10)] == h2_planned
                       and strata_match(reported)
                       and all(reported["alignment"][f"periodic-{k}"]["aligned_informative_traces"] == aligned
                               and reported["alignment"][f"periodic-{k}"]["informative_traces"] == count
                               for k, (aligned, count) in strata_planned.items())),
        "parent_regression": (trace_64_128["direct"]["H"] == parent_totals[(64, 128)] == 1
                              and trace_64_128["periodic-32"]["H"] == parent_totals[(64, 96, 128)] == 4
                              and trace_64_128["periodic-1"]["H"] == parent_totals[tuple(range(64, 129))] == 319),
        "doubling_costs_one_hash": all(hop_hashes(2 ** j, 2 ** (j + 1)) == 1 for j in range(10)),
        "v_bound": all(hop_hashes(*hop) - 1 <= hop_verifier_hashes(*hop) <= 2 * hop_hashes(*hop) for hop in distinct),
    }
    checks["reported_recomputed"] = recount(reported, table)
    if not all(checks.values()):
        raise ValueError(checks)
    return {"experiment": "experiment-checkpoint-cadence", "schema_version": 1,
            "protocol": {"path": "methodology/experiment-checkpoint-cadence/protocol/v1.json",
                         "sha256": _sha256(PROTOCOL)},
            "model": {"leaves": "ASCII release-0000 through release-1024", "hash": "SHA-256, RFC 9162 section 2.1.1",
                      "sizes": list(SIZES), "periods": list(PERIODS),
                      "policy": "periodic-k verifies one proof to every multiple of k strictly between a and b, "
                                "then one to b; direct verifies one proof from a to b",
                      "unit": "H counts proof hashes (32 bytes each); C counts checkpoints verified; V counts "
                              "HASH(0x01 || ...) invocations of verifier.py (RFC 9162 section 2.1.4.2)",
                      "oracle": "github.com/transparency-dev/merkle v0.0.2 proof.VerifyConsistency, via the "
                                "parent study's verify()",
                      "aggregation": "uniform over the 406 traces; alignment stratum of a period k: start a is a "
                                     "multiple of k; H2 strata use the centre period 2^j, and strata_any_period "
                                     "splits by any of 2^j - 1, 2^j, 2^j + 1, and a stratum with no trace has "
                                     "holds null and empty true; every total, H1 and the per-trace break-even "
                                     "counts are also given without_retrospective (the 171 traces with "
                                     "b <= 128 left out)"},
            "fixtures": [{"id": name, "expected": expected, "parent_fixture": parent_fixture_of(name),
                          "upstream": up, "verifier_py": local}
                         for (name, _, expected), up, local in zip(named, upstream_fixtures, local_fixtures)],
            "reported": reported, "checks": checks}


def dumps(data):
    """Indented JSON with every list of scalars on one line, so the route-level lists stay compact."""
    text = json.dumps(data, indent=2)
    return re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r",\s*\n\s*", ", ", m.group(1)) + "]", text) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="write result.json here")
    parser.add_argument("--emit-routes", type=Path, help="write the 10,962-row route table (CSV) here")
    parser.add_argument("--emit-vectors", type=Path, help="write consistency-vectors.json here (no Go needed)")
    args = parser.parse_args()
    if not (args.output or args.emit_routes or args.emit_vectors):
        parser.error("give --output, --emit-routes or --emit-vectors")
    if args.emit_vectors:
        args.emit_vectors.write_bytes(vectors_document())
    if args.emit_routes:
        routes = [route(a, b, policy) for a, b in combinations(SIZES, 2) for policy in POLICIES]
        args.emit_routes.write_bytes(route_table(routes))
    if args.output:
        args.output.write_text(dumps(study()), encoding="utf-8")


if __name__ == "__main__":
    main()
