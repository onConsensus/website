"""Recompute each registered study, verify its published JSON and record provenance."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
METHODS = ROOT / "methodology"
STUDIES = ("experiment-council-handover", "experiment-quorum-availability", "experiment-federated-drift",
           "experiment-randomized-response", "experiment-apportionment",
           "experiment-merkle-inclusion", "experiment-wrapped-key-lengths",
           "experiment-checkpoint-consistency",
           "experiment-raft-prevote", "experiment-penguin-islands", "experiment-maine-ranked-choice")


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
        generated.replace(destination / (study + ".json"))
    print(f"{study}: {len(checks)} controls, result SHA-256 {actual_hash}", flush=True)
    return {"study": study, "controls": list(checks), "result_sha256": actual_hash,
            "script_sha256": sha256(source)}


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
    results = [reproduce(study, dest) for study in studies]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--",
                                     "methodology", "scripts/run_experiments.py"], cwd=ROOT, text=True)
    evidence = {"source_commit": commit, "methodology_or_runner_modified": bool(dirty.strip()),
                "python": platform.python_version(), "platform": platform.platform(),
                "machine": platform.machine(), "runner_image": os.environ.get("ImageVersion"),
                "workflow_sha": os.environ.get("GITHUB_WORKFLOW_SHA"),
                "event": os.environ.get("GITHUB_EVENT_NAME"),
                "run_id": os.environ.get("GITHUB_RUN_ID"), "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
                "runner_sha256": sha256(Path(__file__)), "results": results}
    receipt.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(receipt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
