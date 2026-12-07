"""Run the Node AES key-wrap study through the repository experiment runner."""
import argparse
from pathlib import Path
import subprocess

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    script = Path(__file__).with_name("measure.mjs")
    raw = subprocess.check_output(["node", str(script)])
    output.write_bytes(raw)
