"""A released toy edition and a local release source, for the edition gate (B10, #125). Not research.

    python3 tests/_research_editions/fixtures/build_gate_fixture.py DIRECTORY

Builds B8's rehearsal fixture (tests/_research_editions/release/), runs the dry run, the methods review, the
release assembly, the approval and the release-section step with the real tools, then:

- fills the manifest's `release` section and commits SHA256SUMS and approval.json under `release/`;
- publishes the article as `_posts/2026-12-01-experiment-rehearsal-fixture.md` and commits the result as
  `methodology/experiment-rehearsal-fixture/result.json`;
- writes DIRECTORY/source, a LocalSource holding the published, immutable release, the attestation of
  approval.json from research-release.yml on main, and the approved research-release run.

The rehearsal flag stays false (K9 in the #125 plan): this is a gate fixture, never the real council edition.
scripts/test_publication_gate.py uses `build(directory)` and changes the result to make each negative case.
"""
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests/_research_editions/release'))

import build_fixture  # noqa: E402
import edition_release as release  # noqa: E402

STUDY = build_fixture.STUDY
VERSION = build_fixture.VERSION
POST = f'_posts/2026-12-01-{STUDY}.md'
TAG = release.tag_name(STUDY, VERSION)
REPOSITORY = 'onConsensus/website'
RUN_ID = '77'
APPROVER = 'second-editor'


def approval(login, state='approved'):
    return {'environments': [{'name': release.EDITORIAL_ENVIRONMENT}], 'state': state, 'comment': 'Checked.',
            'user': {'login': login}}


class Fixture(build_fixture.FixtureRepository):
    """B8's fixture, optionally with `embargo_until` in the article's front matter before it is committed."""

    def __init__(self, directory, embargo_until=None):
        self.embargo_until = embargo_until
        super().__init__(directory)

    def commit(self, message):
        if self.embargo_until and message == 'rehearsal fixture study':
            article = self.root / build_fixture.ARTICLE
            text = article.read_text()
            article.write_text(text.replace('\nsitemap: false\n',
                                            f"\nembargo_until: '{self.embargo_until}'\nsitemap: false\n", 1))
        return super().commit(message)


def build(directory, embargo_until=None):
    """Return {'root', 'source', 'fixture', 'directory'} for a released fixture edition under DIRECTORY."""
    directory = Path(directory)
    fixture = Fixture(directory / 'repo', embargo_until)
    dry = fixture.assemble(directory / 'dry')
    fixture.review(dry['edition_digest'], dry['bundle_manifest_sha256'])
    out = directory / 'release'
    fixture.assemble(out, mode='release')
    candidate = fixture.git('rev-parse', 'HEAD')
    extras = directory / 'extras'
    extras.mkdir()
    replay = {'outcome': 'match', 'isolation': 'netns', 'replayed_at': '2026-12-01T02:00:00Z'}
    (extras / 'machine-replay.json').write_bytes(release.pretty(replay))
    (directory / 'approvals.json').write_text(json.dumps([approval(APPROVER)]))
    if release.main(['approve', str(out), '--root', str(fixture.root), '--candidate', candidate,
                     '--approvals', str(directory / 'approvals.json'), '--triggering-actor', 'rehearsal-author',
                     '--run-id', RUN_ID, '--attempt', '1', '--extra', str(extras / 'machine-replay.json'),
                     '--at', '2026-12-01T03:00:00Z', '--out', str(extras / 'approval.json')]):
        raise SystemExit('approve failed')
    section_path = directory / 'release-section.json'
    if release.main(['release-section', str(out), '--root', str(fixture.root), '--candidate', candidate,
                     '--approval', str(extras / 'approval.json'),
                     '--machine-replay', str(extras / 'machine-replay.json'), '--replay-run-id', RUN_ID,
                     '--replay-attempt', '1', '--deployment-id', '5', '--published-at', '2026-12-01T03:05:00Z',
                     '--out', str(section_path)]):
        raise SystemExit('release-section failed')
    manifest = fixture.read_manifest()
    manifest['release'] = json.loads(section_path.read_text())
    fixture.write_manifest(manifest)
    committed = fixture.root / build_fixture.FOLDER / 'release'
    committed.mkdir()
    shutil.copyfile(out / release.SUMS, committed / release.SUMS)
    shutil.copyfile(extras / 'approval.json', committed / 'approval.json')
    fixture.write(POST, (fixture.root / build_fixture.ARTICLE).read_bytes())
    fixture.write(f'methodology/{STUDY}/result.json', fixture.result)
    fixture.commit('publish: rehearsal fixture v1.0')

    source = directory / 'source'
    (source / 'releases').mkdir(parents=True)
    (source / 'runs').mkdir()
    assets = {path.name: release.sha256(path.read_bytes()) for path in [*out.iterdir(), *extras.iterdir()]}
    record = {'draft': False, 'immutable': True, 'verified': True, 'assets': assets}
    write_json(source / 'releases' / (TAG.replace('/', '__') + '.json'), record)
    write_json(source / 'attestations.json', {
        release.sha256((committed / 'approval.json').read_bytes()): {
            'signer_workflow': f'{REPOSITORY}/.github/workflows/research-release.yml',
            'source_ref': 'refs/heads/main'}})
    write_json(source / 'runs' / f'{RUN_ID}.json', {
        'run': {'id': int(RUN_ID), 'event': 'workflow_dispatch', 'path': '.github/workflows/research-release.yml',
                'head_branch': 'main'},
        'approvals': [approval(APPROVER)]})
    return {'root': fixture.root, 'source': source, 'fixture': fixture, 'directory': directory}


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    built = build(sys.argv[1])
    print(f"root {built['root']}\nsource {built['source']}")
