"""Recompute the canonical block of the validator-return study and check it (protocol/v1.json).

Builds the harness once, runs the 544 planned runs of block g in one batch,
applies the ten registered controls and the independent oracle, reports the
hypotheses H0 to H4 under `reported.hypotheses` (results, never `checks`), and
verifies any committed confirmation/<run_id>/ folder by re-running every eighth
held-out case. Raw traces are not kept; each run's trace SHA-256 is.

    python3 -I methodology/experiment-validator-return/experiment.py --output result.json
    python3 -I methodology/experiment-validator-return/experiment.py --write-fixture   # development only
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parents[1]
TREATMENT = ("e_offline", "e_return")
# One row per run in result.json. Maintenance member, arm, return tick and delay are read from the case ID.
COLUMNS = ("case_id", "status", "first_jm_tick", "first_applied_tick", "trace_sha256", "trace_bytes")  # the policy's own events, skipped when comparing arms


def load(name):
    # -I excludes the script directory from sys.path, so load siblings by path.
    spec = importlib.util.spec_from_file_location(name, FOLDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cases = load("cases")
oracle = load("oracle")


def build(directory):
    binary = Path(directory) / "validator-return"
    subprocess.run(["go", "build", "-mod=readonly", "-o", str(binary), "."], cwd=FOLDER, check=True)
    return binary


def execute(binary, runs, confirmation=None):
    """Run a plan in one batch process. Returns (raw trace bytes or None, failure text or None) per run."""
    stdin = "".join(json.dumps(run["params"], sort_keys=True) + "\n" for run in runs)
    command = [str(binary), "--batch", "--fixture", str(ROOT / "methodology/experiment-raft-handover-trace/council.json")]
    if confirmation:
        command += ["--confirmation", str(confirmation)]
    out = subprocess.run(command, input=stdin.encode(), capture_output=True, check=True, cwd=FOLDER).stdout
    lines = out.splitlines(keepends=True)
    if len(lines) != len(runs):
        raise ValueError(f"{len(runs)} runs planned, {len(lines)} traces returned")
    results = []
    for line in lines:
        data = json.loads(line)
        results.append((None, data["failed"]) if "failed" in data and len(data) == 1 else (line, None))
    return results


def control_ok(trace):
    """Keys A1, A2 and B1: three valid signatures from two institutions, no proposal, starting configuration throughout."""
    return (not trace["exit_proposed"] and not trace["authorization"]["accepted"]
            and trace["authorization"]["valid_signatures"] == 3 and trace["authorization"]["distinct_institutions"] == 2
            and not any(e["kind"] in ("propose_exit", "apply_configuration") for e in trace["events"])
            and all(n["configuration_applied_index"] == 1 and n["incoming_voters"] == "ABCDE" and n["outgoing_voters"] == ""
                    for f in trace["frames"] for n in f["nodes"]))


def ledger_problems(runs, rows):
    """Planned = completed + censored, failed 0, missing 0, no duplicate IDs. Each problem names its case ID."""
    planned = [run["case_id"] for run in runs]
    seen = [row["case_id"] for row in rows]
    problems = [f"missing {case_id}" for case_id in sorted(set(planned) - set(seen))]
    problems += [f"unplanned {case_id}" for case_id in sorted(set(seen) - set(planned))]
    problems += [f"duplicate {case_id}" for case_id in sorted({c for c in seen if seen.count(c) > 1})]
    problems += [f"failed {row['case_id']}" for row in rows if row["status"] == "failed"]
    return problems


def heldout_agreement(canonical_rows, outcomes):
    """H4: for every held-out pair, both arms' applied-by-24 outcomes equal those of the canonical twin cell."""
    canonical = {row["case_id"][2:]: row["applied_by_limit"] for row in canonical_rows if row["kind"] in ("pair", "keep")}
    agreeing, differing, planned = 0, [], 0
    for block in cases.HELD_OUT:
        for m in cases.MAINTENANCE:
            for d in cases.DELAYS:
                keep_id = f"{block}-{m}-rna-d{d}-keep"
                for r in cases.RETURN_TICKS:
                    ret_id = f"{block}-{m}-r{cases.r_label(r)}-d{d}-ret"
                    planned += 1
                    same = all(case_id in outcomes and outcomes[case_id]["applied_by_limit"] == canonical[case_id.split("-", 1)[1]]
                               for case_id in (ret_id, keep_id))
                    if same:
                        agreeing += 1
                    else:
                        differing.append(ret_id[:-4])
    return {"planned_pairs": planned, "agreeing_pairs": agreeing, "differing_pairs": differing}


def without_params(trace):
    return {k: v for k, v in trace.items() if k != "params"}


def first_event(left, right):
    a = [e for e in left["events"] if e["kind"] not in TREATMENT]
    b = [e for e in right["events"] if e["kind"] not in TREATMENT]
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return {"position": i, "ret": x, "keep": y}
    return None if len(a) == len(b) else {"position": min(len(a), len(b)), "ret": None, "keep": None}


def first_state(left, right):
    """First tick and member whose stored, committed or applied state differs between the arms (activity is the treatment)."""
    for x, y in zip(left["frames"], right["frames"]):
        for a, b in zip(x["nodes"], y["nodes"]):
            fields = sorted(k for k in a if k != "active" and a[k] != b[k])
            if fields:
                return {"tick": x["tick"], "node": a["node"], "ret": {k: a[k] for k in fields}, "keep": {k: b[k] for k in fields}}
    return None


def leader_committed_by(trace, tick):
    frame = trace["frames"][tick]
    return frame["nodes"]["ABCDEFG".index(trace["leader"])]["committed_index"] >= 4


def record(run, raw, failure):
    """The compact per-run record kept in result.json."""
    row = {"case_id": run["case_id"], "pair_id": run["pair_id"], "kind": run["kind"], "maintenance": run["maintenance"],
           "arm": run["arm"], "return_tick": run["return_tick"], "delay": run["delay"],
           "first_jm_tick": None if run["kind"] == "control" else
           oracle.first_jm_tick(run["maintenance"], run["arm"], run["return_tick"])}
    if failure is not None:
        return {**row, "status": "failed", "failure": failure}
    trace = json.loads(raw)
    status = "completed" if trace["applied_by_limit"] or run["kind"] == "control" else "censored"
    return {**row, "status": status, "applied_by_limit": trace["applied_by_limit"],
            "first_applied_tick": trace["first_applied_tick"], "initial_state_sha256": trace["initial_state_sha256"],
            "trace_sha256": hashlib.sha256(raw).hexdigest(), "trace_bytes": len(raw)}


def hypotheses(rows, confirmations=()):
    by_id = {row["case_id"]: row for row in rows}
    pair_rows = [row for row in rows if row["kind"] == "pair"]
    keep = {(row["maintenance"], row["delay"]): row for row in rows if row["kind"] == "keep"}
    h0 = [row["case_id"] for row in rows if row["kind"] in ("pair", "keep", "placebo") and row["delay"] == 0
          and row["first_applied_tick"] != row["first_jm_tick"]]
    h1 = [row["pair_id"] for row in pair_rows if row["maintenance"] in ("F", "G")
          and row["applied_by_limit"] != keep[(row["maintenance"], row["delay"])]["applied_by_limit"]]
    thresholds, h2 = {}, []
    for d in cases.DELAYS:
        per_member = {}
        for m in cases.SHARED:
            applied = [r for r in cases.RETURN_TICKS if by_id[f"g-{m}-r{cases.r_label(r)}-d{d}-ret"]["applied_by_limit"]]
            threshold = max([r for r in applied if r is not None], default=0)
            expected = [r for r in cases.RETURN_TICKS if r is not None and r <= threshold]
            if applied != expected:
                h2.append(f"m={m} d={d}: applied at r={applied}, not exactly r <= {threshold}")
            per_member[m] = threshold
        if len(set(per_member.values())) != 1:
            h2.append(f"d={d}: thresholds differ among A, B and C: {per_member}")
        thresholds[str(d)] = per_member
    common = [thresholds[str(d)]["A"] for d in cases.DELAYS]
    if any(later > earlier for earlier, later in zip(common, common[1:])):
        h2.append(f"thresholds rise with delay: {common}")
    h3 = [f"g-{m}-d{d}" for (m, d), row in sorted(keep.items()) if not row["applied_by_limit"]]
    return {
        "H0_no_delay_applies_at_first_jm_tick": {"holds": not h0, "counter_examples": h0},
        "H1_incoming_only_maintenance_never_differs": {"holds": not h1, "counter_examples": h1},
        "H2_shared_member_threshold_per_delay": {"holds": not h2, "counter_examples": h2,
                                                 "thresholds_by_delay": thresholds},
        "H3_keep_applies_in_every_pair": {"holds": not h3, "counter_examples": h3},
        "H4_held_out_orders_agree": (
            {"holds": not confirmations[0]["differing_pairs"], "counter_examples": confirmations[0]["differing_pairs"]}
            if confirmations else
            {"holds": None, "counter_examples": [], "note": "not tested until a confirmation/<run_id>/ folder is committed (C9)"}),
    }


def grid_report(rows):
    keep = {(row["maintenance"], row["delay"]): row for row in rows if row["kind"] == "keep"}
    pair_rows = [row for row in rows if row["kind"] == "pair"]
    twin = lambda row: keep[(row["maintenance"], row["delay"])]
    return {
        "planned_pairs": len(pair_rows),
        "ret_applied": sum(row["applied_by_limit"] for row in pair_rows),
        "keep_applied": sum(twin(row)["applied_by_limit"] for row in pair_rows),
        "discordant_keep_only": sorted(row["pair_id"] for row in pair_rows
                                       if twin(row)["applied_by_limit"] and not row["applied_by_limit"]),
        "discordant_ret_only": sorted(row["pair_id"] for row in pair_rows
                                      if row["applied_by_limit"] and not twin(row)["applied_by_limit"]),
        "ret_censored": sorted(row["case_id"] for row in pair_rows if row["status"] == "censored"),
        "keep_censored": sorted(row["case_id"] for row in keep.values() if row["status"] == "censored"),
        "keep_distinct_runs": len(keep),
        "failed": sorted(row["case_id"] for row in rows if row["status"] == "failed"),
        "missing": [],
    }


def transition_map(rows):
    by_id = {row["case_id"]: row for row in rows}
    out = []
    for d in cases.DELAYS:
        for r in cases.RETURN_TICKS:
            cell = {m: by_id[f"g-{m}-r{cases.r_label(r)}-d{d}-ret"] for m in cases.MAINTENANCE}
            out.append({"delay": d, "return_tick": r,
                        "shared_applied": "".join(m for m in cases.SHARED if cell[m]["applied_by_limit"]),
                        "incoming_only_applied": "".join(m for m in "FG" if cell[m]["applied_by_limit"]),
                        "first_applied_tick": {m: cell[m]["first_applied_tick"] for m in cases.MAINTENANCE},
                        "keep_first_applied_tick": {m: by_id[f"g-{m}-rna-d{d}-keep"]["first_applied_tick"]
                                                    for m in cases.MAINTENANCE},
                        "seen_before_registration": d == 0 and r in (5, None)})
    return out


def recount(rows):
    """An independent recount of the headline numbers from the serialized rows."""
    rows = json.loads(json.dumps(rows))
    keep = {f'{row["maintenance"]}{row["delay"]}': row["applied_by_limit"] for row in rows if row["kind"] == "keep"}
    pairs = [row for row in rows if row["kind"] == "pair"]
    ret = sum(1 for row in pairs if row["applied_by_limit"] is True)
    kept = sum(1 for row in pairs if keep[f'{row["maintenance"]}{row["delay"]}'] is True)
    both = sum(1 for row in pairs if row["applied_by_limit"] and keep[f'{row["maintenance"]}{row["delay"]}'])
    return {"planned_pairs": len(pairs), "ret_applied": ret, "keep_applied": kept,
            "discordant_keep_only": kept - both, "discordant_ret_only": ret - both}


def confirmation_folders(root=None):
    root = Path(root) if root else FOLDER / "confirmation"
    return sorted(root.glob("*/receipt.json")) if root.is_dir() else []


def verify_confirmations(binary, canonical_rows, root=None):
    """Every eighth held-out case ID, in sorted order, re-run against its recorded digest. H4 from outcomes.jsonl."""
    checks, reports = [], []
    for receipt_path in confirmation_folders(root):
        folder = receipt_path.parent
        receipt = json.loads(receipt_path.read_text())
        runs = [run for block in cases.HELD_OUT for run in cases.plan(block, receipt["block_seeds"][block])]
        outcomes = {row["case_id"]: row for row in map(json.loads, (folder / "outcomes.jsonl").read_text().splitlines())}
        sample = [run for i, run in enumerate(sorted(runs, key=lambda run: run["case_id"])) if i % 8 == 0]
        results = execute(binary, sample, confirmation=folder)
        checks.append(all(raw is not None and hashlib.sha256(raw).hexdigest() == outcomes[run["case_id"]]["trace_sha256"]
                          for run, (raw, _) in zip(sample, results)))
        reports.append({"run_id": folder.name, "sampled": len(sample), **heldout_agreement(canonical_rows, outcomes)})
    return checks, reports


def observe(write_fixture=False):
    runs = cases.plan("g")
    with tempfile.TemporaryDirectory() as directory:
        binary = build(directory)
        results = execute(binary, runs)
        traces = {run["case_id"]: (json.loads(raw) if raw else None) for run, (raw, _) in zip(runs, results)}
        rows = [record(run, raw, failure) for run, (raw, failure) in zip(runs, results)]
        confirmation_checks, confirmation_reports = verify_confirmations(binary, rows)
        raws = {run["case_id"]: raw for run, (raw, _) in zip(runs, results)}
        fixture = fixture_case(rows)
    by_id = {row["case_id"]: row for row in rows}
    live = [row for row in rows if row["kind"] != "control"]
    ok = all(row["status"] != "failed" for row in rows)

    snapshots = json.loads((ROOT / "methodology/experiment-council-handover/result.json").read_text())["validator_snapshots"]
    trace_study = json.loads((ROOT / "methodology/experiment-raft-handover-trace/result.json").read_text())["summary"]
    keep_twin = lambda run: traces[f'g-{run["maintenance"]}-rna-d{run["delay"]}-keep']

    bridge = ok and all(
        leader_committed_by(traces[f'g-{row["maintenance"]}-{"rna" if row["retain_e"] else "rnv"}-d0-{"keep" if row["retain_e"] else "ret"}'], 4)
        == row["leader_committed_exit"] for row in trace_study) and len(trace_study) == 10 and all(
        by_id[f"g-{m}-r05-d0-ret"]["first_applied_tick"] is not None and by_id[f"g-{m}-r05-d0-ret"]["first_applied_tick"] <= 8
        for m in cases.MAINTENANCE) and all(
        row["first_applied_tick"] is not None and row["first_applied_tick"] - row["first_jm_tick"] <= 4
        for row in live if row["delay"] == 0 and row["first_jm_tick"] is not None and row["first_jm_tick"] <= 20)
    controls_ok = ok and all(control_ok(traces[row["case_id"]]) for row in rows if row["kind"] == "control")
    grid = grid_report(rows) if ok else None
    checks = {
        "oracle_safety": ok and all(oracle.o1_o2(r["maintenance"], r["arm"], r["return_tick"], r["first_applied_tick"]) for r in live),
        "oracle_matches_hand_rows_and_128_snapshots": all(oracle.hand_rows_hold().values()) and len(snapshots) == 128
        and all(oracle.o3(snapshots)),
        "no_delay_matches_trace_study_and_oracle": bridge,
        "placebo_zero_absence": ok and all(without_params(traces[r["case_id"]]) == without_params(keep_twin(r))
                                           for r in runs if r["kind"] == "placebo"),
        "invalid_authorization_never_proposed": controls_ok and sum(r["kind"] == "control" for r in rows) == 4,
        "paired_starting_states_match": ok and all(
            by_id[r["case_id"]]["initial_state_sha256"] == by_id[f'g-{r["maintenance"]}-rna-d{r["delay"]}-keep']["initial_state_sha256"]
            for r in runs if r["kind"] in ("pair", "placebo")),
        "indices_ordered": ok and all(n["applied_index"] <= n["committed_index"] <= n["stored_index"]
                                      for t in traces.values() for f in t["frames"] for n in f["nodes"]),
        "ledger_complete": len(runs) == 544 and not ledger_problems(runs, rows),
        "reported_recomputes": ok and recount(rows) == {k: (len(v) if isinstance(v, list) else v)
                                                        for k, v in grid.items() if k in recount(rows)},
        "heldout_sample_digests_match": all(confirmation_checks),
    }
    discordant = []
    if ok:
        for run, twin in cases.pairs(runs):
            a, b = by_id[run["case_id"]], by_id[twin["case_id"]]
            if a["applied_by_limit"] != b["applied_by_limit"]:
                discordant.append({"pair_id": run["pair_id"],
                                   "first_divergent_event": first_event(traces[run["case_id"]], traces[twin["case_id"]]),
                                   "first_committed_or_applied_divergence": first_state(traces[run["case_id"]], traces[twin["case_id"]])})
    reported = {
        "grid": grid,
        "hypotheses": hypotheses(rows, confirmation_reports) if ok else None,
        "transition_map": transition_map(rows) if ok else None,
        "discordant_pairs": discordant,
        "confirmation": {"status": "verified" if confirmation_reports else "not_run", "folders": confirmation_reports,
                         "planned_pairs": 1000,
                         "agreeing_pairs": confirmation_reports[0]["agreeing_pairs"] if confirmation_reports else None},
        "fixture": {"ret": fixture["ret"], "keep": fixture["keep"]},
    }
    fixture_files(traces, raws, fixture, write=write_fixture)
    if not all(checks.values()):
        raise ValueError(f"a registered control failed: {checks}")
    return {"study": "experiment-validator-return", "protocol": "protocol/v1.json",
            "engine": "go.etcd.io/raft/v3 v3.6.0",
            "model": "Seven nodes, voters ABCDE to ABCFG via an explicit joint configuration applied on all seven before tick 0. "
                     "At tick 0 D and the maintenance member go offline for the run; in arm ret E is offline from tick 0 and "
                     "active from the start of its return tick; in arm keep E stays online. The leader proposes the exit once. "
                     "Every message is delivered d logical ticks after it was produced, dropped if its receiver is offline then. "
                     "ElectionTick 1000, HeartbeatTick 1, CheckQuorum off, PreVote on. Applied by tick 24: the pilot's completion rule.",
            "grid": {"columns": list(COLUMNS), "runs": [[row.get(c) for c in COLUMNS] for row in rows],
                     "planned_runs": len(runs), "delivery_order": "canonical: sorted by sender, then receiver",
                     "initial_state_sha256": {m: by_id[f"g-{m}-rna-d0-keep"]["initial_state_sha256"] for m in cases.MAINTENANCE}},
            "reported": reported, "checks": checks}


def fixture_case(rows):
    """By rule, not by eye: m = C, d = 1, the smallest r at which arm ret is not applied by tick 24 (never if all are)."""
    by_id = {row["case_id"]: row for row in rows}
    r = next((r for r in cases.RETURN_TICKS if not by_id[f"g-C-r{cases.r_label(r)}-d1-ret"].get("applied_by_limit")), None)
    return {"ret": f"g-C-r{cases.r_label(r)}-d1-ret", "keep": "g-C-rna-d1-keep", "return_tick": r}


def status_rows(trace):
    """What a controller's status view shows after each tick (the contract of handover_status.py)."""
    leader = "ABCDEFG".index(trace["leader"])
    out = []
    for frame in trace["frames"]:
        nodes = frame["nodes"]
        out.append({"tick": frame["tick"], "leader_committed_index": nodes[leader]["committed_index"],
                    "incoming_applied_exit": "".join(n["node"] for n in nodes if n["node"] in "ABCFG"
                                                     and n["configuration_applied_index"] == 4 and n["outgoing_voters"] == ""),
                    "leader_outgoing_voters": nodes[leader]["outgoing_voters"]})
    return out


def fixture_files(traces, raws, fixture, write):
    folder = FOLDER / "fixture"
    r = fixture["return_tick"]
    case = {"rule": "m = C, d = 1, the smallest return tick at which arm ret is not applied by tick 24 (never if every one is)",
            "runs": {}}
    for arm, case_id in (("ret", fixture["ret"]), ("keep", fixture["keep"])):
        policy = f"--policy ret --return-tick {'never' if r is None else r}" if arm == "ret" else "--policy keep"
        raw = raws[case_id]
        case["runs"][arm] = {"case_id": case_id,
                             "command": f"go run -mod=readonly . --case C {policy} --delay 1 --order canonical --ticks 24",
                             "first_applied_tick": traces[case_id]["first_applied_tick"],
                             "trace_sha256": hashlib.sha256(raw).hexdigest(), "trace_bytes": len(raw)}
    expected = {arm: status_rows(traces[case_id]) for arm, case_id in (("ret", fixture["ret"]), ("keep", fixture["keep"]))}
    files = {"case.json": case, "expected-status.json": expected}
    for name, value in files.items():
        text = json.dumps(value, indent=2, sort_keys=True) + "\n"
        if write:
            folder.mkdir(exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        elif not (folder / name).is_file() or (folder / name).read_text(encoding="utf-8") != text:
            raise ValueError(f"fixture/{name} is stale; regenerate with --write-fixture and review the change")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--write-fixture", action="store_true", help="development only: rewrite fixture/ from this run")
    args = parser.parse_args()
    result = observe(write_fixture=args.write_fixture)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
