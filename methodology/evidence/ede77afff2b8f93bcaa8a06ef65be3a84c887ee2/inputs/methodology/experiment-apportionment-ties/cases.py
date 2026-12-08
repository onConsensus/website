"""Planned cases of experiment-apportionment-ties (protocol/v1.json): the 122 blocks.

Pure standard library. A block is one cell (total weight W, number of groups n) at
one house size h: every ordered profile of the cell, compared at h and h + 1 seats.
The block is the case-ledger unit; every count is over transitions, not blocks.
"""
from math import comb

TOTALS = (30, 31)
GROUPS = (3, 4)
SUBGRID_CELL = (30, 3)       # the suite recomputes every block of this cell
SAMPLE_EVERY = 16            # and every sixteenth of the other blocks, in sorted case-ID order


def case_id(total, groups, house):
    return f"w{total}-n{groups}-h{house:02d}"


def parse(case):
    total, groups, house = case.split("-")
    if not (total[0] == "w" and groups[0] == "n" and house[0] == "h" and len(house) == 3):
        raise ValueError(f"not a block ID: {case!r}")
    block = int(total[1:]), int(groups[1:]), int(house[1:])
    if case_id(*block) != case or block[0] not in TOTALS or block[1] not in GROUPS or not 0 <= block[2] < block[0]:
        raise ValueError(f"not a planned block: {case!r}")
    return block


def blocks():
    """Every planned block as (total, groups, house_before), sorted by case ID."""
    planned = [(w, n, h) for w in TOTALS for n in GROUPS for h in range(w)]
    return sorted(planned, key=lambda block: case_id(*block))


def subgrid():
    return [block for block in blocks() if block[:2] == SUBGRID_CELL]


def sample():
    others = [block for block in blocks() if block[:2] != SUBGRID_CELL]
    return [block for index, block in enumerate(others) if index % SAMPLE_EVERY == 0]


def profiles_in_cell(total, groups):
    """C(W - 1, n - 1) ordered profiles: an independent count for control grid_counts."""
    return comb(total - 1, groups - 1)


def partitions(total, parts, largest=None):
    """Partitions of `total` into exactly `parts` positive parts, each at most `largest` (by recursion)."""
    largest = total if largest is None else largest
    if parts == 0:
        return int(total == 0)
    return sum(partitions(total - first, parts - 1, first) for first in range(1, min(total, largest) + 1))
