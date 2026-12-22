"""Measure independent Merkle consistency proof payloads between nonempty checkpoints."""

import argparse
import base64
from collections import Counter
from functools import cache
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess


LIMIT = 128


@cache
def root(start, size, changed_first=False):
    # The alternate history replaces one public leaf and preserves every later entry.
    if size == 1:
        entry = f"release-{start:03d}".encode("ascii")
        if start == 0 and changed_first:
            entry = b"amended-release-000"
        return sha256(b"\x00" + entry).digest()
    split = 1 << ((size - 1).bit_length() - 1)
    return sha256(b"\x01" + root(start, split, changed_first)
                  + root(start + split, size - split, changed_first)).digest()


def proof_ranges(old, size, start=0, old_root_known=True):
    """Return RFC 9162 SUBPROOF as (start, length) pairs in wire order."""
    if old == size:
        return [] if old_root_known else [(start, size)]
    split = 1 << ((size - 1).bit_length() - 1)
    if old <= split:
        return proof_ranges(old, split, start, old_root_known) + [(start + split, size - split)]
    return proof_ranges(old - split, size - split, start + split, False) + [(start, split)]


def make_case(old, new, changed_first=False):
    path = [root(start, size, changed_first) for start, size in proof_ranges(old, new)]
    return {"old_size": old, "new_size": new, "old_root": root(0, old),
            "new_root": root(0, new, changed_first), "path": path}


def encode_case(case, encode_hash):
    return {**case, "old_root": encode_hash(case["old_root"]), "new_root": encode_hash(case["new_root"]),
            "path": [encode_hash(value) for value in case["path"]]}


def verify(cases):
    def as_base64(value):
        return base64.b64encode(value).decode("ascii")
    rows = (json.dumps(encode_case(case, as_base64)) for case in cases)
    output = subprocess.check_output(["go", "run", "-mod=readonly", "."],
                                     cwd=Path(__file__).resolve().parent,
                                     input="\n".join(rows), text=True)
    verdicts = json.loads(output)
    if len(verdicts) != len(cases):
        raise ValueError("upstream verifier returned the wrong number of verdicts")
    return verdicts


def study():
    pairs = list(combinations(range(1, LIMIT + 1), 2))
    cases = [make_case(old, new) for old, new in pairs]
    lengths = {pair: len(case["path"]) for pair, case in zip(pairs, cases)}

    example = make_case(3, 7)
    other_history = make_case(3, 7, changed_first=True)
    fixtures = [
        ("three-to-seven", example, True),
        ("four-to-seven", make_case(4, 7), True),
        ("six-to-seven", make_case(6, 7), True),
        ("same-checkpoint", make_case(7, 7), True),
        ("same-size-different-root", {**make_case(7, 7), "new_root": root(0, 7, True)}, False),
        ("truncated-path", {**example, "path": example["path"][:-1]}, False),
        ("extra-node", {**example, "path": example["path"] + [root(0, 1)]}, False),
        ("later-history-replaced-first-leaf", other_history, False),
        ("amended-history-with-its-own-checkpoint", {**other_history, "old_root": root(0, 3, True)}, True),
    ]
    verdicts = verify(cases + [case for _, case, _ in fixtures])
    fixture_verdicts = verdicts[len(cases):]
    # The RFC's worked example identifies ordered node ranges in a seven-leaf tree.
    rfc_paths = {3: [(2, 1), (3, 1), (0, 2), (4, 3)], 4: [(4, 3)], 6: [(4, 2), (6, 1), (0, 4)]}

    extra = Counter()
    for old, middle, new in combinations(range(1, LIMIT + 1), 3):
        extra[lengths[old, middle] + lengths[middle, new] - lengths[old, new]] += 1
    routes = []
    for schedule in ([64, 128], [64, 96, 128], [64, 65, 128], list(range(64, 129))):
        hops = [lengths[a, b] for a, b in zip(schedule, schedule[1:])]
        routes.append({"checkpoints": schedule, "hashes_per_proof": hops, "total_hashes": sum(hops),
                       "digest_bytes": 32 * sum(hops)})

    checks = {
        "all_strict_growth_pairs_accepted_by_upstream_verifier": all(verdicts[:len(cases)]) and len(cases) == 8128,
        "three_rfc_examples_match_exact_node_ranges": all(proof_ranges(m, 7) == p for m, p in rfc_paths.items()),
        "all_interoperability_controls_match_expected_verdicts": fixture_verdicts == [v for _, _, v in fixtures],
        "direct_doubling_at_powers_of_two_costs_one_hash": all(lengths[n, 2*n] == 1 for n in [1, 2, 4, 8, 16, 32, 64]),
        "all_three_size_itineraries_counted": sum(extra.values()) == 341376,
        "selected_routes_reproduce_article_payloads": [r["digest_bytes"] for r in routes] == [32, 128, 288, 10208],
        "equal_and_more_expensive_routes_match_totals": min(extra) == 0 and extra[0] == 10026
                                                       and sum(extra.values()) - extra[0] == 331350,
    }
    # Totals the article quotes, stored so its claims can bind them; recomputed here as a control.
    reported = {"three_size_itineraries": sum(extra.values()), "itineraries_costing_the_same": extra[0],
                "itineraries_costing_more": sum(count for cost, count in extra.items() if cost > 0)}
    checks["reported_totals_match_histogram"] = (
        reported["itineraries_costing_the_same"] + reported["itineraries_costing_more"] == reported["three_size_itineraries"]
        == len(list(combinations(range(1, LIMIT + 1), 3))))
    if not all(checks.values()):
        raise ValueError(checks)
    return {"model": {"leaves": "ASCII release-000 through release-127", "hash": "SHA-256",
                      "size_range_inclusive": [1, LIMIT], "proof_transport": "one independent path per hop, no cache",
                      "unit": "32 bytes per transmitted hash, no headers, sizes, roots or signatures",
                      "verifier": "github.com/transparency-dev/merkle v0.0.2 proof.VerifyConsistency"},
            "verified_growth_pairs": len(pairs), "proof_hashes_histogram": dict(sorted(Counter(lengths.values()).items())),
            "extra_hashes_with_one_intermediate_histogram": dict(sorted(extra.items())), "reported": reported,
            "routes": routes,
            "fixtures": [{"id": name, **encode_case(case, bytes.hex), "hash_encoding": "hex",
                          "expected": expected, "verified": actual}
                         for (name, case, expected), actual in zip(fixtures, fixture_verdicts)],
            "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(study(), indent=2) + "\n", encoding="utf-8")
