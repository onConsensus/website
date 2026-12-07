"""Exhaustive inclusion path length census for selected RFC 9162 tree sizes."""

import argparse
import hashlib
import json
from collections import Counter
from functools import cache
from pathlib import Path

DIGEST_BYTES = hashlib.sha256().digest_size
SIZES = (*range(1, 65), 127, 128, 129, 255, 256, 257, 1023, 1024, 1025)


def leaf_hash(record):
    return hashlib.sha256(b"\x00" + record).digest()


def parent_hash(left, right):
    return hashlib.sha256(b"\x01" + left + right).digest()


def roster_root(leaf_hashes):
    """Independent root calculation from the complete ordered digest roster."""
    level = list(leaf_hashes)
    while len(level) > 1:
        paired = [parent_hash(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            paired.append(level[-1])
        level = paired
    return level[0]


def inclusion_path(index, start, length, subtree):
    """Return the ordered sibling digests from this leaf up to the root."""
    if length == 1:
        return []
    split = 1 << ((length - 1).bit_length() - 1)
    if index < start + split:
        return inclusion_path(index, start, split, subtree) + [subtree(start + split, length - split)]
    return inclusion_path(index, start + split, length - split, subtree) + [subtree(start, split)]


def verify(record, index, size, path, expected_root):
    """Iterative verifier using RFC 9162 section 2.1.3.2."""
    if not 0 <= index < size:
        return False
    node = leaf_hash(record)
    position = index
    last = size - 1
    for sibling in path:
        if last == 0 or len(sibling) != DIGEST_BYTES:
            return False
        if position % 2 or position == last:
            node = parent_hash(sibling, node)
            while position and position % 2 == 0:
                position //= 2
                last //= 2
        else:
            node = parent_hash(node, sibling)
        position //= 2
        last //= 2
    return last == 0 and node == expected_root


def measure(records, size):
    leaves = [leaf_hash(record) for record in records[:size]]
    root = roster_root(leaves)

    @cache
    def subtree(start, length):
        if length == 1:
            return leaves[start]
        split = 1 << ((length - 1).bit_length() - 1)
        return parent_hash(subtree(start, split), subtree(start + split, length - split))

    if subtree(0, size) != root:
        raise ValueError(f"Tree builders disagree for size {size}")
    histogram = Counter()
    for index, record in enumerate(records[:size]):
        path = inclusion_path(index, 0, size, subtree)
        if not verify(record, index, size, path, root):
            raise ValueError(f"Proof failed at size {size}, index {index}")
        histogram[len(path)] += 1
    # Wrong leaf and superfluous sibling controls exercise the actual verifier.
    if verify(b"wrong leaf", size - 1, size, path, root):
        raise ValueError("Verifier accepted the wrong record")
    if verify(records[size - 1], size - 1, size, path + [root], root):
        raise ValueError("Verifier accepted an overlong path")
    total = sum(length * visits for length, visits in histogram.items())
    return {
        "leaves": size,
        "paths_verified": sum(histogram.values()),
        "root_sha256": root.hex(),
        "path_nodes_histogram": dict(sorted(histogram.items())),
        "shortest_nodes": min(histogram),
        "longest_nodes": max(histogram),
        "total_path_nodes": total,
        "mean_nodes": round(total / size, 6),
        "mean_digest_bytes": round(total * DIGEST_BYTES / size, 6),
        "roster_digest_bytes": size * DIGEST_BYTES,
        "roster_without_known_leaf_bytes": (size - 1) * DIGEST_BYTES,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    records = [f"release-{i:04d}".encode("ascii") for i in range(max(SIZES))]
    rows = [measure(records, size) for size in SIZES]
    for row in rows:
        size = row["leaves"]
        if size & (size - 1) == 0 and row["path_nodes_histogram"] != {size.bit_length() - 1: size}:
            raise ValueError(f"Perfect tree has unexpected path lengths for size {size}")
    result = {
        "experiment": "experiment-merkle-inclusion",
        "schema_version": 1,
        "method": "RFC 9162 sections 2.1.1 and 2.1.3 with SHA-256; records are ASCII release-0000 onward. Every leaf at every listed size is queried.",
        "metric": "Sibling digest count or bytes per one uncached single-leaf proof. Roster comprises all ordered leaf digests. No framing, tree-head, record, identifier or transport bytes.",
        "digest_bytes": DIGEST_BYTES,
        "total_verified_paths": sum(row["paths_verified"] for row in rows),
        "checks": {
            "all_paths_verified_by_index_and_size": True,
            "recursive_roots_match_level_order_roster_roots": True,
            "wrong_leaf_rejected_for_each_size": True,
            "overlong_path_rejected_for_each_size": True,
            "perfect_tree_paths_match_log2_size": True,
        },
        "cases": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
