"""handover_status.py against the validator-return fixture: regenerate each fixture trace and compare."""
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import unittest

import handover_status

STUDY = Path(__file__).resolve().parents[2] / "methodology/experiment-validator-return"
FIXTURE = json.loads((STUDY / "fixture/case.json").read_text())
EXPECTED = json.loads((STUDY / "fixture/expected-status.json").read_text())


@unittest.skipUnless(shutil.which("go"), "Go is needed to regenerate the fixture traces")
class HandoverStatusTests(unittest.TestCase):
    traces = {}

    @classmethod
    def setUpClass(cls):
        for arm, run in FIXTURE["runs"].items():
            raw = subprocess.check_output(shlex.split(run["command"]), cwd=STUDY)
            cls.traces[arm] = (raw, json.loads(raw))

    def test_fixture_commands_reproduce_the_recorded_traces(self):
        for arm, run in FIXTURE["runs"].items():
            raw, _ = self.traces[arm]
            self.assertEqual((hashlib.sha256(raw).hexdigest(), len(raw)), (run["trace_sha256"], run["trace_bytes"]), arm)

    def test_status_view_matches_the_expected_rows(self):
        for arm, expected in EXPECTED.items():
            rows = handover_status.status(self.traces[arm][1])
            got = [{k: row[k] for k in ("tick", "leader_committed_index", "incoming_applied_exit", "leader_outgoing_voters")}
                   for row in rows]
            self.assertEqual(got, expected, arm)

    def test_verdicts(self):
        keep = handover_status.status(self.traces["keep"][1])
        ret = handover_status.status(self.traces["ret"][1])
        self.assertEqual(keep[-1]["verdict"], f"exit applied at tick {FIXTURE['runs']['keep']['first_applied_tick']}")
        self.assertEqual(ret[-1]["verdict"], "waiting")
        self.assertIsNone(FIXTURE["runs"]["ret"]["first_applied_tick"])
        self.assertTrue(all(row["motion_accepted"] for row in keep + ret))
        # E returned at tick 19 with every message one tick late: by tick 24 the leader has
        # committed and applied the exit, but fewer than three incoming voters have.
        self.assertLess(len(ret[-1]["incoming_applied_exit"]), 3)


if __name__ == "__main__":
    unittest.main()
