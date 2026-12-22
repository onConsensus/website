import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class MerkleContractTests(unittest.TestCase):
    def test_vectors_reproduce_and_the_reference_accepts_expected_cases(self):
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "fixture.json"
            subprocess.run([sys.executable, str(HERE / "make_merkle_vectors.py"), "--output", str(output)],
                           check=True)
            self.assertEqual(output.read_bytes(), (HERE / "merkle-vectors.json").read_bytes())
            subprocess.run(["node", str(HERE / "check-merkle.mjs"), "--vectors", str(output)], check=True)

    def test_adapter_boundary_fails_on_incorrect_results(self):
        with tempfile.TemporaryDirectory() as scratch:
            adapter = Path(scratch) / "adapter.mjs"
            adapter.write_text("export async function verifyInclusion() { return true; }\n")
            observed = subprocess.run(["node", str(HERE / "check-merkle.mjs"), "--verifier", str(adapter)],
                                      capture_output=True, text=True)
            self.assertEqual(observed.returncode, 1)
            cases = json.loads((HERE / "merkle-vectors.json").read_text())["vectors"]
            for case in cases:
                if not case["expected"]:
                    self.assertIn(case["id"] + ":", observed.stderr)
