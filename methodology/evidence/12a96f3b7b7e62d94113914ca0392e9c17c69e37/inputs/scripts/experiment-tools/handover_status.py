"""What a membership controller's status view should show at each tick of a validator handover.

Reads one trace of methodology/experiment-validator-return (the harness writes one
JSON line per run) and prints, after every logical tick: whether the motion was
accepted, on how many incoming voters the exit is stored, the leader's committed
index, the outgoing voters still in the leader's applied configuration, and
"exit applied at tick T" or "waiting".

    cd methodology/experiment-validator-return
    go run -mod=readonly . --case C --policy ret --return-tick 19 --delay 1 --ticks 24 > /tmp/trace.json
    python3 scripts/experiment-tools/handover_status.py /tmp/trace.json
"""

import argparse
import json
from pathlib import Path

INCOMING = "ABCFG"
EXIT_INDEX = 4  # the empty ConfChangeV2 that leaves joint consensus


def status(trace):
    """One row per recorded tick. A member has applied the exit when its configuration index is 4 with no outgoing voters."""
    leader = "ABCDEFG".index(trace["leader"])
    applied_at = None
    rows = []
    for frame in trace["frames"]:
        nodes = frame["nodes"]
        lead = nodes[leader]
        applied = "".join(n["node"] for n in nodes if n["node"] in INCOMING
                          and n["configuration_applied_index"] == EXIT_INDEX and n["outgoing_voters"] == "")
        done = (lead["committed_index"] >= EXIT_INDEX and lead["node"] in applied and len(applied) >= 3)
        if done and applied_at is None:
            applied_at = frame["tick"]
        rows.append({
            "tick": frame["tick"],
            "motion_accepted": trace["authorization"]["accepted"],
            "exit_stored_on_incoming": sum(n["stored_index"] >= EXIT_INDEX for n in nodes if n["node"] in INCOMING),
            "leader_committed_index": lead["committed_index"],
            "leader_outgoing_voters": lead["outgoing_voters"],
            "incoming_applied_exit": applied,
            "verdict": f"exit applied at tick {applied_at}" if applied_at is not None else "waiting",
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--json", action="store_true", help="print the rows as JSON")
    args = parser.parse_args()
    rows = status(json.loads(args.trace.read_text()))
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    for row in rows:
        print(f"tick {row['tick']:>2}  motion {'accepted' if row['motion_accepted'] else 'rejected'}  "
              f"exit stored on {row['exit_stored_on_incoming']}/5 incoming  leader commit {row['leader_committed_index']}  "
              f"outgoing [{row['leader_outgoing_voters'] or '-'}]  {row['verdict']}")


if __name__ == "__main__":
    main()
