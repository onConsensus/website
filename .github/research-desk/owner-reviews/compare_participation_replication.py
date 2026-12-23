#!/usr/bin/env python3
"""Compare the owner's fresh-seed replication with the registered result (#133). Reads two files, writes nothing.

    python3 -I .github/research-desk/owner-reviews/compare_participation_replication.py REPLICATION.json
"""
import json
import sys
from pathlib import Path

REGISTERED = Path("methodology/experiment-randomized-response-participation/result.json")
SEED = "e4119ba3d95931c8b264712b9863aef78df0b15a"


def compare(first, second):
    """Table lines and the list of cells whose verdict differs."""
    lines, differ = [], []
    for part, group, value in (("h1", "contrasts", "difference"), ("h2", "cells", "coverage")):
        for cell, a in first["reported"][part][group].items():
            b = second["reported"][part][group][cell]
            lines.append(f"| {part.upper()} | {cell} | {a[value]:.5f} {a['verdict']} | {b[value]:.5f} {b['verdict']} |")
            if a["verdict"] != b["verdict"]:
                differ.append(f"{part.upper()} {cell}")
    return lines, differ


def main():
    first, second = json.loads(REGISTERED.read_text()), json.loads(Path(sys.argv[1]).read_text())
    if second["seed_commit"] != SEED:
        sys.exit(f"not the replication: its seed commit is {second['seed_commit']}, expected {SEED}")
    if second["protocol"] != first["protocol"] or second["reported"]["design"] != first["reported"]["design"]:
        sys.exit("not the registered analysis: the protocol or the design differs")
    failed = [k for k, ok in second["checks"].items() if not ok]
    lines, differ = compare(first, second)
    print(f"Seed commit {SEED}. Checks failed: {', '.join(failed) or 'none'}; seed_commit_constant is not applicable.")
    print("| Hypothesis | Cell | Registered | Replication |\n| --- | --- | --- | --- |")
    print("\n".join(lines))
    print(f"Verdicts that differ: {', '.join(differ) or 'none'}.")


if __name__ == "__main__":
    main()
