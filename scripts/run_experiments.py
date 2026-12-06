"""Recompute each registered study, verify its published JSON and record provenance."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
METHODS = ROOT / "methodology"
STUDIES = ("experiment-council-handover", "experiment-quorum-availability", "experiment-federated-drift",
           "experiment-raft-handover-trace",
           "experiment-federated-sum-encoding",
           "experiment-randomized-response", "experiment-apportionment",
           "experiment-council-voting-power",
           "experiment-dnssec-rollover-cache",
           "experiment-merkle-inclusion", "experiment-wrapped-key-lengths",
           "experiment-checkpoint-consistency",
           "experiment-ffg-finality",
           "experiment-raft-prevote", "experiment-penguin-islands", "experiment-maine-ranked-choice")

# -I deliberately excludes the script directory from sys.path.
spec = importlib.util.spec_from_file_location("experiment_evidence", ROOT / "scripts/experiment_evidence.py")
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reproduce(study, destination):
    source = METHODS / study / "experiment.py"
    baseline = source.with_name("result.json")
    # Use fresh output even when retrying in a directory from an older run.
    with tempfile.TemporaryDirectory(dir=destination) as scratch:
        generated = Path(scratch) / "result.json"
        subprocess.run([sys.executable, "-I", str(source), "--output", str(generated)], check=True)
        data = json.loads(generated.read_text(encoding="utf-8"))
        checks = data["checks"]
        if not checks or any(value is not True for value in checks.values()):
            raise ValueError(f"{study}: one or more experiment controls failed")
        actual_hash = sha256(generated)
        if actual_hash != sha256(baseline):
            raise ValueError(f"{study}: recomputed SHA-256 {actual_hash} differs from {baseline}")
        bindings = evidence.verify_article(ROOT, study, data)
        generated.replace(destination / (study + ".json"))
    print(f"{study}: {len(checks)} controls, result SHA-256 {actual_hash}", flush=True)
    for binding in bindings:
        print(f"  {binding['article']} [{binding['region']}] {binding['field']}: {binding['expected']}", flush=True)
    return {"study": study, "controls": checks, "result_sha256": actual_hash,
            "script_sha256": sha256(source), "verified_article_values": bindings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "_experiment-results")
    parser.add_argument("--study", choices=STUDIES, help="run only this study (default: all)")
    args = parser.parse_args()
    dest = args.output_dir.resolve()
    if dest.is_relative_to(METHODS):
        parser.error("Choose a result directory outside the checked-in methodology tree.")
    dest.mkdir(parents=True, exist_ok=True)
    receipt = dest / "receipt.json"
    receipt.unlink(missing_ok=True)
    studies = (args.study,) if args.study else STUDIES
    started_at = evidence.utc_now()
    try:
        protocols = evidence.verify_protocols(ROOT)
    except ValueError as error:
        sys.exit(str(error))
    for protocol in protocols:
        state = f"registered by {protocol['registered_by']}" if protocol["registered_by"] else "not yet on main"
        print(f"{protocol['path']}: {protocol['class']} protocol, {state}, SHA-256 {protocol['sha256']}", flush=True)
    results = [reproduce(study, dest) for study in studies]
    receipt.write_text(json.dumps(evidence.make_receipt(ROOT, studies, results, started_at, evidence.utc_now()),
                                  indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = ["### Verified scientific evidence", "", "| Article field | Location | Verified display |", "| --- | --- | --- |"]
    for result in results:
        for binding in result["verified_article_values"]:
            summary.append(f"| `{binding['field']}` | `{binding['article']}` · {binding['region']} | {binding['expected']} |")
    summary.extend(["", f"Replay: `{('python3 scripts/run_experiments.py' + (' --study ' + args.study if args.study else ''))}`", ""])
    (dest / "summary.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"Receipt: {receipt}")


if __name__ == "__main__":
    main()
