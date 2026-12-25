"""Run and independently check the paired validator retirement schedules."""

import argparse
import json
from pathlib import Path
import subprocess

OLD = set("ABCDE")
INCOMING = set("ABCFG")


def finalized(node):
    return (node["commit_index"] == node["applied_index"] == 4
            and node["voters"] == "ABCFG" and node["outgoing_voters"] == "")


def majority(present, voters):
    return len(present & voters) > len(voters) // 2


def case_id(row):
    return f"{row['maintenance']}-{'retain-e' if row['retain_e'] else 'retire-both'}"


def report(summary):
    """Counts the article states, as lists of case IDs (or members) the checker counts itself."""
    stored = {len(row["incoming_members_that_stored_exit"]) for row in summary}
    if len(stored) != 1:
        raise ValueError(f"incoming members storing the exit differ between cases: {sorted(stored)}")
    return {
        "maintenance_choices": sorted({row["maintenance"] for row in summary}),
        "incoming_members_storing_exit_in_every_case": stored.pop(),
        "retire_both_waiting": [case_id(r) for r in summary if not r["retain_e"] and not r["leader_committed_exit"]],
        "retire_both_completed": [case_id(r) for r in summary if not r["retain_e"] and r["leader_committed_exit"]],
        "retain_e_completed": [case_id(r) for r in summary if r["retain_e"] and r["leader_committed_exit"]],
    }


def group_identical_nodes(case):
    """Keep every member visible while recording equal checkpoint states once."""
    for frame in case["frames"]:
        groups = {}
        for node in frame.pop("nodes"):
            state = {k: v for k, v in node.items() if k != "member"}
            key = tuple(state.items())
            if key not in groups:
                groups[key] = {"members": "", **state}
            groups[key]["members"] += node["member"]
        frame["node_groups"] = list(groups.values())


def observe():
    directory = Path(__file__).resolve().parent
    raw = subprocess.check_output(["go", "run", "-mod=readonly", "."], cwd=directory)
    data = json.loads(raw)
    cases = data["cases"]
    checks = {
        "five_distinct_matched_pairs": len(cases) == 10 and {
            (c["maintenance"], c["retain_e"]) for c in cases
        } == {(m, retain) for m in INCOMING for retain in (False, True)},
        "all_positive_cases_admitted_by_three_verified_seats": all(
            c["submitted_enter_joint"] and c["approval"]["valid_signatures"] == 3
            and c["approval"]["distinct_institutions"] == 3 for c in cases),
    }
    rejected = data["authorization_control"]
    checks["three_verified_keys_from_two_seats_leave_the_old_configuration_intact"] = (
        rejected["approval"]["valid_signatures"] == 3 and rejected["approval"]["distinct_institutions"] == 2
        and not rejected["submitted_enter_joint"] and len(rejected["frames"]) == 1
        and all(n["voters"] == "ABCDE" and n["commit_index"] == n["stored_index"] == 2
                for n in rejected["frames"][0]["nodes"]))
    controls = {
        "same_joint_configuration_applied_before_each_cut": [],
        "four_incoming_members_store_the_exit_in_every_case": [],
        "leader_commit_and_online_incoming_application_match_two_roster_count": [],
        "returning_e_allows_exit_by_the_second_horizon": [],
        "indices_remain_ordered": [],
    }
    summary = []
    for c in cases:
        frames = {f["at"]: f["nodes"] for f in c["frames"]}
        joint = frames["applied_joint_before_maintenance"]
        submitted = frames["leave_proposed_and_messages_drained"]
        later = frames["maintenance_horizon"]
        recovery = frames["four_further_ticks_with_e_online"]
        leader = next(n for n in later if n["member"] == c["leader"])
        online = {n["member"] for n in later if n["online"]}
        eligible = majority(online, OLD) and majority(online, INCOMING)
        controls["same_joint_configuration_applied_before_each_cut"].append(all(
            n["voters"] == "ABCFG" and n["outgoing_voters"] == "ABCDE"
            and n["applied_index"] == 3 for n in joint))
        controls["four_incoming_members_store_the_exit_in_every_case"].append(
            len(online & INCOMING) == 4 and all(n["stored_index"] == 4 for n in submitted
                                                  if n["member"] in online & INCOMING))
        controls["leader_commit_and_online_incoming_application_match_two_roster_count"].append(
            leader["commit_index"] == (4 if eligible else 3)
            and all(finalized(n) == eligible for n in later if n["member"] in online & INCOMING))
        controls["returning_e_allows_exit_by_the_second_horizon"].append(
            all(finalized(n) for n in recovery if n["member"] in online & INCOMING))
        controls["indices_remain_ordered"].append(all(n["applied_index"] <= n["commit_index"] <= n["stored_index"]
                                                      for nodes in frames.values() for n in nodes))
        summary.append({"maintenance": c["maintenance"], "retain_e": c["retain_e"],
                        "outgoing_online": len(online & OLD), "incoming_online": len(online & INCOMING),
                        "incoming_members_that_stored_exit": "".join(n["member"] for n in submitted
                                                                     if n["member"] in online & INCOMING
                                                                     and n["stored_index"] == 4),
                        "leader_committed_exit": leader["commit_index"] == 4,
                        "incoming_members_that_applied_exit": "".join(n["member"] for n in later
                                                                      if n["member"] in INCOMING and finalized(n))})
    checks.update({name: all(observations) for name, observations in controls.items()})
    reported = report(summary)
    # Recount from the serialized summary, the form a reader sees in result.json.
    checks["reported_lists_match_case_list"] = reported == report(json.loads(json.dumps(summary))) and (
        len(reported["retire_both_waiting"]) + len(reported["retire_both_completed"]) == len(reported["maintenance_choices"])
        and set(reported["retain_e_completed"]) <= {case_id(r) for r in summary if r["retain_e"]})
    if not all(checks.values()):
        raise ValueError(checks)
    for case in [*cases, rejected]:
        group_identical_nodes(case)
    return {"engine": data["engine"], "ticks_per_observation_window": data["ticks_per_observation_window"],
            "summary": summary, "reported": reported, "checks": checks, "authorization_control": rejected, "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(observe(), indent=2) + "\n", encoding="utf-8")
