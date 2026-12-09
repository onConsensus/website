"""Run the documented scenarios and save their outputs for review in a PR."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run_case(folder, label, script, *args):
    raw = subprocess.check_output([sys.executable, str(HERE / script), *args], text=True)
    (folder / (label + ".json")).write_text(raw, encoding="utf-8")
    return json.loads(raw)


def percent(probability):
    return f"{float(Fraction(probability)):.2%}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    dest = parser.parse_args().output_dir.resolve()
    dest.mkdir(parents=True, exist_ok=True)

    quorum = ["--domain-up", "0.9", "--phase1", "4", "--phase2", "2"]
    old = run_case(dest, "quorum-three-domains", "quorum.py", "--domains", "2,2,1", *quorum)
    new = run_case(dest, "quorum-four-domains", "quorum.py", "--domains", "2,1,1,1", *quorum)
    privacy = run_case(dest, "privacy", "privacy.py", "--flip", ".25", "--margin-pp", "2", "--confidence", ".95")
    training = run_case(dest, "training", "federated.py", "--profile", "unequal", "--target-loss", ".05",
                        "--max-rounds", "40", "--max-gradients", "120")
    council = run_case(dest, "council", "apportionment.py", "--weights", "2,6,22", "--seats", "7")
    merkle = subprocess.check_output(["node", str(HERE / "check-merkle.mjs")], text=True).strip()
    shutil.copyfile(HERE / "merkle-vectors.json", dest / "merkle-vectors.json")
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "methodology", "scripts/experiment-tools"],
                                    cwd=HERE.parents[1], text=True).strip()
    state = "locally modified" if dirty else "clean"
    node = subprocess.check_output(["node", "--version"], text=True).strip()
    rows = [
        "## Developer scenarios", "",
        f"Revision `{source}` ({state} experiment sources) · Python {platform.python_version()} · Node {node}", "",
        "These examples use synthetic inputs. Each JSON file includes its parameters.", "",
        f"- **Quorum placement.** Recovery-quorum reachability changes from {percent(old['shared_domains']['phase1_reachable'])} "
        f"to {percent(new['shared_domains']['phase1_reachable'])} when one acceptor moves to a fourth independent domain.",
        f"- **Private counts.** {privacy['hoeffding_sufficient_reports']:,} reports suffice for the stated 95% bound at two "
        f"percentage points. {privacy['rmse_target_reports']:,} meet the root mean squared error target.",
        f"- **Council expansion.** Hamilton changes from {council['before']['hamilton']['allocation']} "
        f"to {council['after']['hamilton']['allocation']} when the council gains an eighth seat.",
        f"- **Proof verification.** {merkle}.", "",
        "### Training schedules under two budgets", "",
        "Unequal client curvatures, target excess loss 0.05, at most 40 rounds and 120 client gradient evaluations.", "",
        "| Method | Local steps | Rounds used | Client gradients | Reached target |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for row in training["schedules"]:
        rows.append(f"| {row['method']} | {row['local_steps']} | {row['rounds']} | "
                    f"{row['client_gradient_evaluations']} | {'yes' if row['met_target'] else 'no'} |")
    (dest / "summary.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
