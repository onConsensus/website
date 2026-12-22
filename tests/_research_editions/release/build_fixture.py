"""Build the toy rehearsal edition as a throwaway git repository (B8, #127). Not research.

    python3 tests/_research_editions/release/build_fixture.py [DIRECTORY]

The repository has three commits on main with fixed authors and dates: the
fixture study, its archived evidence package (written by the real archiver),
and the edition manifest. Run with a directory, it also assembles the release
files there and prints their SHA256SUMS. The test suite
scripts/test_publication_release.py uses the same builder.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import experiment_evidence as evidence  # noqa: E402
from archive_experiment_evidence import archive  # noqa: E402
import edition_release as release  # noqa: E402

STUDY = 'experiment-rehearsal-fixture'
VERSION = '1.0'
ARTICLE = f'_drafts/{STUDY}.md'
FOLDER = release.edition_folder(STUDY, VERSION)
ENVIRONMENT = {'GIT_AUTHOR_NAME': 'Rehearsal Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
               'GIT_COMMITTER_NAME': 'Rehearsal Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
               'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


class FixtureRepository:
    def __init__(self, directory, prepare=None):
        """prepare(root), when given, edits the copied fixture study before its first commit (a test variant)."""
        self.root = Path(directory)
        self.clock = 0
        shutil.copytree(HERE / 'fixture', self.root)
        if prepare is not None:
            prepare(self.root)
        shutil.copytree(ROOT / 'methodology/schemas', self.root / 'methodology/schemas')
        shutil.copyfile(ROOT / release.DATA_LICENSE_FILE, self.root / release.DATA_LICENSE_FILE)  # every bundle carries it
        (self.root / '_data').mkdir()
        (self.root / '_data/.keep').write_text('')
        self.git('init', '-q', '-b', 'main')
        self.source = self.commit('rehearsal fixture study')
        self.result = self.run_study()
        self.package = archive(self.write_run(), self.root)
        self.archive = self.commit('research: archive verified experiment evidence')
        self.write_manifest(self.manifest())
        self.candidate = self.commit('edition: rehearsal fixture v1.0')

    def git(self, *args):
        self.clock += 1
        stamp = f'2026-12-01T00:{self.clock // 60:02d}:{self.clock % 60:02d}Z'
        environment = {**os.environ, **ENVIRONMENT, 'GIT_AUTHOR_DATE': stamp, 'GIT_COMMITTER_DATE': stamp}
        return subprocess.check_output(['git', '-c', 'commit.gpgsign=false', *args], cwd=self.root, text=True,
                                       env=environment).strip()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-qm', message)
        return self.git('rev-parse', 'HEAD')

    def write(self, relative, raw):
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw if isinstance(raw, bytes) else raw.encode())

    def run_study(self):
        return subprocess.check_output([sys.executable, '-I', f'methodology/{STUDY}/experiment.py'], cwd=self.root)

    def write_run(self):
        run = self.root.parent / f'{self.root.name}-run'
        shutil.rmtree(run, ignore_errors=True)
        run.mkdir()
        (run / f'{STUDY}.json').write_bytes(self.result)
        result = json.loads(self.result, parse_float=evidence.Decimal)  # as run_experiments.py reads it
        coverage = evidence.verify_article(self.root, STUDY, result)
        receipt = {'schema_version': 2, 'source_commit': self.source, 'source_modified': False, 'run_id': '1',
                   'attempt': '1', 'event': 'push', 'actor': 'rehearsal-fixture',
                   'started_at': '2026-12-01T00:00:10Z', 'completed_at': '2026-12-01T00:00:20Z',
                   'inputs': evidence.input_files(self.root, (STUDY,)),
                   'results': [{'study': STUDY, 'result_sha256': sha256(self.result), 'controls': result['checks'],
                                'verified_article_values': coverage['records']}]}
        (run / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        return run

    def manifest(self):
        package = f'methodology/evidence/{self.source}'
        protocol = f'methodology/{STUDY}/protocol/v1.json'
        result = json.loads(self.result, parse_float=evidence.Decimal)  # as run_experiments.py reads it
        coverage = evidence.verify_article(self.root, STUDY, result)
        read = lambda path: (self.root / path).read_bytes()
        edition = {
            'study': STUDY, 'version': VERSION, 'rehearsal': False, 'class': 'retrospective', 'supersedes': None,
            'protocol': {'path': protocol, 'version': 1, 'sha256': sha256(read(protocol)),
                         'registration': {'commit': self.source, 'committed_at': '2026-12-01T00:00:02Z',
                                          'package': package, 'run_id': '1'}},
            'source': {'commit': self.source, 'package': package,
                       'package_manifest_sha256': sha256(read(f'{package}/manifest.json')),
                       'archive_commit': self.archive},
            'runs': [{'run_id': '1', 'attempt': 1, 'event': 'push', 'actor': 'rehearsal-fixture',
                      'host': {'kind': 'github_hosted', 'runner': 'ubuntu-24.04'}, 'workflow_sha': self.source,
                      'source_commit': self.source, 'started_at': '2026-12-01T00:00:10Z',
                      'completed_at': '2026-12-01T00:00:20Z', 'conclusion': 'success', 'role': 'primary',
                      'receipt_sha256': sha256(read(f'{package}/receipt.json')), 'artifacts': [], 'note': ''}],
            'case_ledger': {'kind': 'enumerated', 'path': None, 'sha256': None, 'planned': 5, 'completed': 5,
                            'censored': 0, 'failed': 0, 'missing': 0, 'excluded': [],
                            'result_denominator_field': 'reported.cases', 'result_denominator': 5},
            'raw_data': [],
            'analysis': {'command': f'python3 scripts/run_experiments.py --study {STUDY}',
                         'scripts': [{'path': f'methodology/{STUDY}/experiment.py',
                                      'sha256': sha256(read(f'methodology/{STUDY}/experiment.py'))}],
                         'result': {'path': f'results/{STUDY}.json', 'sha256': sha256(self.result)},
                         'controls': len(result['checks']), 'controls_passed': len(result['checks'])},
            'figures': [],
            'article': {'slug': STUDY, 'source_path': ARTICLE, 'sha256': sha256(read(ARTICLE)),
                        'claims_sha256': sha256(read(f'methodology/{STUDY}/claims.json')), 'status': 'bound',
                        'primary': [{'claim': r['claim'], 'field': r['field'], 'expected': r['expected']}
                                    for r in coverage['records'] if r['region'] == 'body'],
                        'bindings': len(coverage['records']),
                        'unmarked_body_numerals': coverage['unmarked_body_numerals']},
            'deviations': [],
            'dates': {'subject': None, 'run_started_at': '2026-12-01T00:00:10Z',
                      'run_completed_at': '2026-12-01T00:00:20Z'},
            'replay': f'python3 scripts/replay_experiment_evidence.py {package} --study {STUDY}'}
        manifest = {'schema_version': 1, 'edition': edition, 'edition_digest': '', 'release': None}
        manifest['edition_digest'] = release.edition_digest(manifest)
        return manifest

    def write_manifest(self, manifest, digest=True):
        if digest:
            manifest['edition_digest'] = release.edition_digest(manifest)
        self.write(f'{FOLDER}/edition.json', release.pretty(manifest))

    def read_manifest(self):
        return json.loads((self.root / FOLDER / 'edition.json').read_text())

    def review(self, edition_digest, bundle_digest, decision='accept', **changes):
        record = {'schema_version': 1, 'study': STUDY, 'version': VERSION, 'reviewer': 'second-editor',
                  'decision': decision, 'edition_digest': edition_digest, 'bundle_manifest_sha256': bundle_digest,
                  'claim': 'In five synthetic fixture cases, four are marked ready.', 'limits': [],
                  'replay_evidence': 'replay-receipt.json', 'at': '2026-12-01T01:00:00Z', 'consent_to_credit': False}
        record.update(changes)
        replay = {'schema_version': 1, 'tool': 'scripts/cold_replay.py', 'outcome': 'match', 'isolation': 'netns',
                  'package': {'source_commit': self.source,
                              'manifest_sha256': self.read_manifest()['edition']['source']['package_manifest_sha256']}}
        self.write(f'{FOLDER}/review/methods-review.json', release.pretty(record))
        self.write(f'{FOLDER}/review/replay-receipt.json', release.pretty(replay))
        return self.commit('review: rehearsal fixture v1.0')

    def assemble(self, out, mode='dry-run', candidate=None, **options):
        return release.assemble(self.root, STUDY, VERSION, candidate or self.git('rev-parse', 'HEAD'), out, mode,
                                main_ref='main', log=lambda *_: None, **options)


def main():
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as temporary:
        fixture = FixtureRepository(Path(temporary) / 'repo')
        out = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(temporary) / 'release'
        dry = fixture.assemble(Path(temporary) / 'dry')
        fixture.review(dry['edition_digest'], dry['bundle_manifest_sha256'])
        outcome = fixture.assemble(out, mode='release')
        print(f'candidate {fixture.git("rev-parse", "HEAD")}')
        print(f'edition_digest {outcome["edition_digest"]}')
        print(f'bundle-manifest.json {outcome["bundle_manifest_sha256"]}')
        print((out / release.SUMS).read_text(), end='')


if __name__ == '__main__':
    main()
