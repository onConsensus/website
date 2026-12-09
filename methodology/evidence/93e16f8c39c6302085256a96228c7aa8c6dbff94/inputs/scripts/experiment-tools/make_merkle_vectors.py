"""Export small language-neutral examples from the archived Merkle experiment."""

import argparse
import json
import runpy
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEFAULT_STUDY = HERE.parents[1] / "methodology" / "experiment-merkle-inclusion"


def export(study_dir):
    method = runpy.run_path(str(study_dir / "experiment.py"))
    census = json.loads((study_dir / "result.json").read_text(encoding="utf-8"))
    archived_roots = {row["leaves"]: row["root_sha256"] for row in census["cases"]}
    vectors = []
    for size, index in ((1, 0), (3, 0), (3, 2), (4, 1), (5, 3), (5, 4),
                        (1024, 0), (1025, 0), (1025, 1024)):
        records = [f"release-{i:04d}".encode("ascii") for i in range(size)]
        leaves = [method["leaf_hash"](r) for r in records]

        def subtree(start, length):
            return method["roster_root"](leaves[start:start + length])

        root = subtree(0, size).hex()
        if root != archived_roots[size]:
            raise ValueError(f"Root disagrees with archived census at size {size}")
        siblings = method["inclusion_path"](index, 0, size, subtree)
        vectors.append({
            "id": f"size-{size}-leaf-{index}", "tree_size": size, "leaf_index": index,
            "leaf_hex": records[index].hex(), "root_hex": root,
            "siblings_hex": [node.hex() for node in siblings], "expected": True,
        })

    base = next(v for v in vectors if v["id"] == "size-5-leaf-3")
    siblings = base["siblings_hex"]
    mutations = {
        "wrong-record": {"leaf_hex": b"release-0002".hex()},
        "wrong-index": {"leaf_index": 2},
        "index-out-of-bounds": {"leaf_index": 5},
        "wrong-tree-size": {"tree_size": 4},
        "reversed-siblings": {"siblings_hex": list(reversed(siblings))},
        "missing-sibling": {"siblings_hex": siblings[:-1]},
        "extra-sibling": {"siblings_hex": siblings + [base["root_hex"]]},
        "short-digest": {"siblings_hex": [siblings[0][:-2], *siblings[1:]]},
        "wrong-root": {"root_hex": "00" * 32},
    }
    vectors.extend({**base, **change, "id": label, "expected": False}
                   for label, change in mutations.items())
    for vector in vectors:
        accepted = method["verify"](
            bytes.fromhex(vector["leaf_hex"]), vector["leaf_index"], vector["tree_size"],
            [bytes.fromhex(value) for value in vector["siblings_hex"]],
            bytes.fromhex(vector["root_hex"]),
        )
        if accepted != vector["expected"]:
            raise ValueError(f"Published verifier disagrees with {vector['id']}")
    return {
        "schema_version": 1,
        "algorithm": "RFC 9162 binary Merkle inclusion with SHA-256",
        "specification": "https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3",
        "encoding": "Hexadecimal strings encode bytes. leaf_hex gives the original record bytes. Leaf prefix 00 and interior prefix 01 are single bytes. siblings_hex is ordered from leaf toward root. Indices are zero-based.",
        "vectors": vectors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, default=DEFAULT_STUDY)
    parser.add_argument("--output", type=Path, default=HERE / "merkle-vectors.json")
    args = parser.parse_args()
    values = export(args.study_dir)
    args.output.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
