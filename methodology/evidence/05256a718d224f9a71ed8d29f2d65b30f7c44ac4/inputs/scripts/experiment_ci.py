"""Relevance and final-status decisions for the always-present scientific check."""
import argparse
import json
import os
from pathlib import Path
import subprocess

PREFIXES = ('_drafts/', '_posts/', 'methodology/', 'scripts/experiment-tools/', '_includes/', '_layouts/', '_data/', 'assets/', 'js/')
FILES = {'.github/workflows/experiments.yml', 'scripts/run_experiments.py', 'scripts/run_council_pilot.py',
         'scripts/experiment_evidence.py', 'scripts/experiment_ci.py', 'scripts/archive_experiment_evidence.py',
         'scripts/replay_experiment_evidence.py', 'scripts/test_experiment_evidence.py',
         '_config.yml', 'Gemfile', 'Gemfile.lock', 'scripts/build_methodology.rb'}


def relevant(paths):
    return any(p.startswith(PREFIXES) or p in FILES for p in paths)


def final_status(needs):
    classification = needs.get('relevance', {})
    if classification.get('result') != 'success' or classification.get('outputs', {}).get('run') not in ('true', 'false'):
        raise ValueError('relevance prerequisite failed or produced no valid decision')
    outputs = classification['outputs']
    run = outputs['run'] == 'true'
    required = {'reproduce': run, 'developer_scenarios': run, 'pilot_regression': run,
                'broader_pilot': outputs.get('pilot') == 'true', 'archive': outputs.get('archive') == 'true'}
    for job, enabled in required.items():
        expected = 'success' if enabled else 'skipped'
        actual = needs.get(job, {}).get('result')
        if actual != expected:
            raise ValueError(f'{job}: expected {expected}, observed {actual}; prerequisite failure propagates')
    return 'Scientific evidence verified.' if run else 'Unrelated edit: scientific prerequisites explicitly skipped; completed successfully.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('relevance', 'status'))
    args = parser.parse_args()
    if args.mode == 'status':
        print(final_status(json.loads(os.environ['NEEDS_JSON'])))
        return
    event_name = os.environ['GITHUB_EVENT_NAME']
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    if event_name == 'workflow_dispatch':
        paths, run = [], True
    else:
        base = event['pull_request']['base']['sha'] if event_name == 'pull_request' else event['before']
        head = event['pull_request']['head']['sha'] if event_name == 'pull_request' else event['after']
        if base == '0' * 40:
            paths, run = [], True
        else:
            paths = subprocess.check_output(['git', 'diff', '--name-only', base, head, '--'], text=True).splitlines()
            run = relevant(paths)
    outputs = {'run': str(run).lower(), 'pilot': str(event_name == 'workflow_dispatch' and os.environ.get('STUDY') == 'council-handover-pilot').lower(),
               'archive': str(event_name == 'push' and run).lower()}
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write(''.join(f'{key}={value}\n' for key, value in outputs.items()))
    print(json.dumps({'changed_files': paths, **outputs}, indent=2))

if __name__ == '__main__':
    main()
