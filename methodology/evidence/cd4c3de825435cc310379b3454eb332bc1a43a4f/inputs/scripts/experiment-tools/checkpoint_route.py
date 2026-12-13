"""Show what a client pays to catch up from one checkpoint to another (#132).

For a start size and an end size of the study's RFC 9162 log (1 <= start < end <= 1,025)
this prints, as JSON, H (consistency-proof hashes; bytes are 32 x H), C (checkpoints
verified) and V (hash invocations of the RFC 9162 section 2.1.4.2 verification steps)
for three policies: one direct proof, a proof to every checkpoint published every
--period entries, and every-update delivery (period 1). Checkpoint metadata,
signatures and latency are not counted; add C x your metadata size to compare.

The method is the published one in methodology/experiment-checkpoint-cadence/
experiment.py, loaded by path. It needs only the Python standard library.

Example:
  python3 scripts/experiment-tools/checkpoint_route.py --start 65 --end 1025 --period 64
"""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("checkpoint_cadence_method",
                                               ROOT / "methodology/experiment-checkpoint-cadence/experiment.py")
METHOD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(METHOD)


def report(start, end, period):
    if not 1 <= start < end <= METHOD.LOG_SIZE:
        raise ValueError(f"need 1 <= start < end <= {METHOD.LOG_SIZE}")
    if period < 1:
        raise ValueError("period must be at least 1")
    policies = {"direct": "direct", f"periodic-{period}": f"periodic-{period}", "every-update": "periodic-1"}
    rows = {}
    for label, policy in policies.items():
        row = METHOD.route(start, end, policy)
        rows[label] = {"hashes": row["H"], "proof_bytes": METHOD.DIGEST_BYTES * row["H"],
                       "checkpoints": row["C"], "verifier_hashes": row["V"]}
    return {"start": start, "end": end, "period": period, "policies": rows,
            "excludes": "checkpoint metadata, signatures, transport and latency"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=int, required=True, help="size of the client's last verified checkpoint")
    parser.add_argument("--end", type=int, required=True, help="size of the head it catches up to")
    parser.add_argument("--period", type=int, required=True, help="the log publishes a checkpoint every PERIOD entries")
    args = parser.parse_args()
    try:
        result = report(args.start, args.end, args.period)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
