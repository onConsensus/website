"""#279, R3: the replay receipt of attempt 1 is accepted as attempt 1's and refused as this attempt's.

Uses the synthetic edition of test_publication_release.py; nothing is released.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import test_publication_release as tests  # noqa: E402

receipt = json.loads(Path(sys.argv[1]).read_text())
tests.PromoteTests.setUpClass()
case = tests.PromoteTests('test_publish_with_extras_and_write_the_release_section')
case.setUp()
try:
    path = case.extras / 'machine-replay.json'
    path.write_text(json.dumps({**json.loads(path.read_text()), 'host': receipt['host']}))
    assert case.approve() == 0

    def section(attempt):
        return tests.release.main(['release-section', str(case.directory), '--root', str(case.fixture.root),
                                   '--candidate', case.candidate, '--approval', str(case.extras / 'approval.json'),
                                   '--machine-replay', str(path), '--replay-run-id', os.environ['GITHUB_RUN_ID'],
                                   '--replay-attempt', str(attempt), '--deployment-id', '5',
                                   '--published-at', '2026-12-01T03:05:00Z', '--out', str(case.work / 'section.json')])
    replayed, current = os.environ['REPLAY_ATTEMPT'], os.environ['GITHUB_RUN_ATTEMPT']
    codes = section(replayed), section(current)
finally:
    case.doCleanups()
    tests.PromoteTests.doClassCleanups()
print(f'receipt made in attempt {receipt["host"]["attempt"]}; job output says {replayed}; this attempt is {current}')
print(f'release-section with attempt {replayed}: exit {codes[0]}; with attempt {current}: exit {codes[1]}')
sys.exit(0 if replayed != current and codes[0] == 0 and codes[1] != 0 else 1)
