"""Run four matched cases through the pinned upstream Raft state machine."""

import argparse
import json
from pathlib import Path
import subprocess


def observe():
    raw = subprocess.check_output(["go", "run", "-mod=readonly", "."], cwd=Path(__file__).resolve().parent)
    result = json.loads(raw)
    cases = result["cases"]
    scenarios = {(c["write_during_partition"], c["pre_vote"]): c for c in cases}
    expected = {(True, False): [], (True, True): ["A"], (False, False): ["C"], (False, True): ["C"]}
    leaders = {key: [name for name, state in zip(result["node_order"], case["after_first_election_exchange"])
                     if state["role"] == "StateLeader"] for key, case in scenarios.items()}
    result["checks"] = {
        "four_distinct_matched_cases": len(cases) == len(scenarios) == 4,
        "leaders_at_message_boundary_match_expected_cases": leaders == expected,
        "isolated_terms_reflect_preliminary_or_real_campaigns": all(
            c["before_healing"][2]["term"] == (2 if c["pre_vote"] else 2 + result["isolated_attempts"]) for c in cases),
        "no_committed_index_moves_backwards": all(
            later["committed_index"] >= earlier["committed_index"] for c in cases
            for earlier, later in zip(c["before_healing"], c["after_first_election_exchange"])),
    }
    if not all(result["checks"].values()):
        raise ValueError(result["checks"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(observe(), indent=2) + "\n", encoding="utf-8")
