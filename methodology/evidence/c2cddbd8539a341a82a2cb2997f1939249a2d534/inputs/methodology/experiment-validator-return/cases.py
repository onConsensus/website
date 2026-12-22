"""Planned cases of the validator-return study (protocol/v1.json): grid, case IDs, pairs and held-out seeds.

Pure standard library. Block g is the canonical delivery order. Blocks h1 and h2
are the held-out orders; their seeds exist only through confirm_plan(), which
requires the registered protocol's digest, the main ref and the freeze commit.
"""
import hashlib
from pathlib import Path
import subprocess

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parents[1]
PROTOCOL = FOLDER / "protocol" / "v1.json"
MAINTENANCE = ("A", "B", "C", "F", "G")
SHARED = ("A", "B", "C")
RETURN_TICKS = tuple(range(1, 25)) + (None,)   # None: E does not return within the horizon
DELAYS = (0, 1, 2, 3)
TICKS = 24
HELD_OUT = ("h1", "h2")
FROZEN = ("main.go", "go.mod", "go.sum", "cases.py", "oracle.py", "experiment.py", "protocol")


def r_label(r):
    return "nv" if r is None else f"{r:02d}"


def plan(block, order_seed=None):
    """Every planned run of one block, sorted by case ID: 500 ret, 20 keep, 20 placebo, 4 controls."""
    if (block == "g") != (order_seed is None):
        raise ValueError("block g uses the canonical order; a held-out block needs its seed")
    order = {"order": "canonical"} if order_seed is None else {"order": "seeded", "order_seed": order_seed}
    runs = []

    def add(case_id, kind, m, arm, r, d, pair=None, invalid=False):
        params = {"maintenance": m, "policy": arm, "return_tick": r, "delay": d, "ticks": TICKS,
                  "invalid_authorization": invalid, **order}
        runs.append({"case_id": case_id, "pair_id": pair, "group": f"{block}-{m}-d{d}", "block": block,
                     "kind": kind, "maintenance": m, "arm": arm, "return_tick": r, "delay": d, "params": params})

    for m in MAINTENANCE:
        for d in DELAYS:
            for r in RETURN_TICKS:
                pair = f"{block}-{m}-r{r_label(r)}-d{d}"
                add(f"{pair}-ret", "pair", m, "ret", r, d, pair=pair)
            add(f"{block}-{m}-rna-d{d}-keep", "keep", m, "keep", None, d)
            add(f"{block}-{m}-r00-d{d}-ret", "placebo", m, "ret", 0, d)
    for d in DELAYS:
        add(f"{block}-C-ctl-d{d}-invalid", "control", "C", "keep", None, d, invalid=True)
        runs[-1]["group"] = f"{block}-C-d{d}"
    return sorted(runs, key=lambda run: run["case_id"])


def pairs(runs):
    """(ret run, keep twin) for every planned pair of a block."""
    keep = {(r["maintenance"], r["delay"]): r for r in runs if r["kind"] == "keep"}
    return [(r, keep[(r["maintenance"], r["delay"])]) for r in runs if r["kind"] == "pair"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def freeze_commit(source_commit):
    """git rev-list -1 --first-parent <source commit> -- <frozen paths>, as protocol/v1.json defines it."""
    folder = FOLDER.relative_to(ROOT).as_posix()
    return git("rev-list", "-1", "--first-parent", source_commit, "--", *(f"{folder}/{path}" for path in FROZEN))


def block_seed(freeze, k):
    """First 8 bytes of SHA-256('<freeze commit>:<k>'), big-endian, top bit cleared."""
    return int.from_bytes(hashlib.sha256(f"{freeze}:{k}".encode()).digest()[:8], "big") & (2 ** 63 - 1)


def confirm_plan(protocol_sha256, ref, source_commit):
    """The 1,088 held-out runs. Refuses unless the protocol digest and the main ref are given."""
    actual = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()
    if protocol_sha256 != actual:
        raise ValueError(f"{PROTOCOL.name} has SHA-256 {actual}, not {protocol_sha256}")
    if ref != "refs/heads/main":
        raise ValueError(f"held-out orders are derived only on refs/heads/main, not {ref!r}")
    freeze = freeze_commit(source_commit)
    seeds = {block: block_seed(freeze, k) for k, block in enumerate(HELD_OUT, start=1)}
    runs = [run for block in HELD_OUT for run in plan(block, seeds[block])]
    return {"freeze_commit": freeze, "block_seeds": seeds, "runs": runs}
