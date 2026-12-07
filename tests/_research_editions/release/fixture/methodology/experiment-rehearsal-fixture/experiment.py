"""Rehearsal fixture for the release tools (B8, #127). Not research.

Five synthetic cases; four are marked ready. The output is fixed so that the
release tests can rebuild the same bytes on any machine.
"""
import json
import sys

CASES = {'A': True, 'B': True, 'C': False, 'D': True, 'E': True}


def main():
    ready = sorted(name for name, flag in CASES.items() if flag)
    result = {'study': 'experiment-rehearsal-fixture', 'cases': sorted(CASES),
              'reported': {'ready': len(ready), 'cases': len(CASES), 'ready_cases': ready},
              'checks': {'five_cases': len(CASES) == 5, 'ready_listed': len(ready) == 4}}
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
