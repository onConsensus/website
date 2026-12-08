"""Independent joint-majority oracle (protocol/v1.json, `oracle`).

Written from the joint-consensus rule: while in the joint configuration a decision
needs separate majorities of the old voters ABCDE and the new voters ABCFG. It
reads only the schedule (maintenance member, arm, return tick) and an observed
first applied tick. It imports nothing from the harness and knows nothing of etcd.
"""

OLD, NEW = frozenset("ABCDE"), frozenset("ABCFG")
HORIZON = 24


def active(maintenance, arm, return_tick, tick):
    """Members active at a tick: everyone but D and the maintenance member, and E only when the schedule has it online."""
    members = set("ABCDEFG") - {"D", maintenance}
    e_online = arm == "keep" or (return_tick is not None and tick >= return_tick)
    if not e_online:
        members.discard("E")
    return frozenset(members)


def jm(members):
    """At least 3 of ABCDE and at least 3 of ABCFG."""
    return len(members & OLD) >= 3 and len(members & NEW) >= 3


def first_jm_tick(maintenance, arm, return_tick, horizon=HORIZON):
    return next((t for t in range(horizon + 1) if jm(active(maintenance, arm, return_tick, t))), None)


# Rows worked by hand in protocol/v1.json: (maintenance, arm, return tick, tick, expected jm).
HAND_ROWS = {
    "R1": ("A", "ret", None, 10, False),
    "R2": ("A", "ret", 5, 5, True),
    "R3": ("A", "ret", 5, 4, False),
    "R4": ("F", "ret", None, 10, True),
    "R5": ("C", "keep", None, 1, True),
    "R6": ("B", "ret", 0, 1, True),
}


def hand_rows_hold():
    return {row: jm(active(m, arm, r, t)) == expected for row, (m, arm, r, t, expected) in HAND_ROWS.items()}


def o1_o2(maintenance, arm, return_tick, first_applied):
    """O1: no application if jm is never true by the horizon. O2: never applied before the first jm tick."""
    first = first_jm_tick(maintenance, arm, return_tick)
    if first is None:
        return first_applied is None
    return first_applied is None or first_applied >= first


def o3(snapshots):
    """jm on each validator reply set equals joint_won in experiment-council-handover/result.json."""
    return [jm(frozenset(row["affirmative_responders"])) == row["joint_won"] for row in snapshots]
