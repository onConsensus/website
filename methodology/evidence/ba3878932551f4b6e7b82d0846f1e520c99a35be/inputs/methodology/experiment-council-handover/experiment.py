"""Reproduce the signed council handover with the pinned etcd quorum package."""

import argparse
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    subprocess.run(["go", "version"], stdout=sys.stderr, check=True)
    result = subprocess.check_output(["go", "run", "-mod=readonly", "."], cwd=root)
    args.output.write_bytes(result)
