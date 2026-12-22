"""A released toy edition and a local release source, for the edition gate (B10, #125). Not research.

    python3 tests/_research_editions/fixtures/build_gate_fixture.py DIRECTORY

Builds B8's rehearsal fixture (tests/_research_editions/release/), runs the dry run, the methods review, the
release assembly, the approval and the release-section step with the real tools, then:

- fills the manifest's `release` section and commits SHA256SUMS and approval.json under `release/`;
- publishes the article as `_posts/2026-12-01-experiment-rehearsal-fixture.md` and commits the result as
  `methodology/experiment-rehearsal-fixture/result.json`;
- writes DIRECTORY/source, a LocalSource holding the published, immutable release, the attestation of
  approval.json from research-release.yml on main, and the approved research-release run.

build(directory, revision='correction') or revision='withdrawal' then releases a v1.1 that supersedes v1.0 (R10 of
the B15 rehearsal, #127). A correction adds the article's `corrections:` entry, a withdrawal its `retracted:` notice.
Both releases, approvals and packages stay in the tree, and only v1.1 is current.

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


REVISION = '1.1'
NOTICES = {'correction': 'Rehearsal correction: this notice is the only change.',
           'withdrawal': 'Rehearsal withdrawal: the fixture edition is withdrawn.'}
FRONT_MATTER = {'correction': 'corrections:\n  - date: 2026-12-02\n    note: "{notice}"\n',
                'withdrawal': 'retracted:\n  date: 2026-12-02\n  reason: "{notice}"\n'}


def build(directory, embargo_until=None, revision=None):
    """Return {'root', 'source', 'fixture', 'directory'} for a released fixture edition under DIRECTORY."""
    directory = Path(directory)
    fixture = Fixture(directory / 'repo', embargo_until)
    source = directory / 'source'
    (source / 'releases').mkdir(parents=True)
    (source / 'runs').mkdir()
    write_json(source / 'attestations.json', {})
    publish(fixture, directory, source, RUN_ID, '2026-12-01')
    if revision:
        revise(fixture, directory, source, revision)
    return {'root': fixture.root, 'source': source, 'fixture': fixture, 'directory': directory}


def revise(fixture, directory, source, kind):
    """Release v1.1 of KIND ('correction' or 'withdrawal') over the released v1.0, with the real tools."""
    old_path = fixture.root / build_fixture.FOLDER / 'edition.json'
    old = json.loads(old_path.read_text())
    article = fixture.root / build_fixture.ARTICLE
    notice = NOTICES[kind]
    article.write_text(article.read_text().replace('\nsitemap: false\n',
                                                   f'\n{FRONT_MATTER[kind].format(notice=notice)}sitemap: false\n', 1))
    (fixture.root / POST).unlink()  # one article at a time while the study is checked; publish() writes it again
    constants = build_fixture.VERSION, build_fixture.FOLDER
    build_fixture.VERSION, build_fixture.FOLDER = REVISION, release.edition_folder(STUDY, REVISION)
    try:
        fixture.source = fixture.commit(f'{kind}: rehearsal fixture article')
        fixture.result = fixture.run_study()
        fixture.package = build_fixture.archive(fixture.write_run(), fixture.root)
        fixture.archive = fixture.commit('research: archive verified experiment evidence')
        manifest = fixture.manifest()
        manifest['edition']['protocol'] = old['edition']['protocol']  # registered once, by v1.0's source commit
        manifest['edition']['supersedes'] = {'version': VERSION, 'edition_digest': old['edition_digest'],
                                             'kind': kind, 'notice': notice}
        fixture.write_manifest(manifest)
        fixture.commit(f'edition: rehearsal fixture v{REVISION}')
        new = publish(fixture, directory / REVISION, source, '78', '2026-12-03')
    finally:
        build_fixture.VERSION, build_fixture.FOLDER = constants
    old['release']['superseded_by'] = {'version': REVISION, 'edition_digest': new['edition_digest']}
    old_path.write_bytes(release.pretty(old))
    fixture.commit(f'publish: v{VERSION} is superseded by v{REVISION}')


def publish(fixture, directory, source, run_id, day):
    """Review, assemble, approve and record the fixture's current version; return its manifest."""
    folder, version = build_fixture.FOLDER, build_fixture.VERSION
    tag = release.tag_name(STUDY, version)
    directory.mkdir(parents=True, exist_ok=True)
    dry = fixture.assemble(directory / 'dry')
    fixture.review(dry['edition_digest'], dry['bundle_manifest_sha256'], version=version, at=f'{day}T01:00:00Z')
    out = directory / 'release'
    fixture.assemble(out, mode='release')
    candidate = fixture.git('rev-parse', 'HEAD')
    extras = directory / 'extras'
    extras.mkdir()
    replay = {'outcome': 'match', 'isolation': 'netns', 'replayed_at': f'{day}T02:00:00Z',
              'host': {'kind': 'actions', 'run_id': run_id, 'attempt': '1'}}
    (extras / 'machine-replay.json').write_bytes(release.pretty(replay))
    (directory / 'approvals.json').write_text(json.dumps([approval(APPROVER)]))
    if release.main(['approve', str(out), '--root', str(fixture.root), '--candidate', candidate,
                     '--approvals', str(directory / 'approvals.json'), '--triggering-actor', 'rehearsal-author',
                     '--run-id', run_id, '--attempt', '1', '--extra', str(extras / 'machine-replay.json'),
                     '--at', f'{day}T03:00:00Z', '--out', str(extras / 'approval.json')]):
        raise SystemExit('approve failed')
    section_path = directory / 'release-section.json'
    if release.main(['release-section', str(out), '--root', str(fixture.root), '--candidate', candidate,
                     '--approval', str(extras / 'approval.json'),
                     '--machine-replay', str(extras / 'machine-replay.json'), '--replay-run-id', run_id,
                     '--replay-attempt', '1', '--deployment-id', '5', '--published-at', f'{day}T03:05:00Z',
                     '--out', str(section_path)]):
        raise SystemExit('release-section failed')
    manifest = fixture.read_manifest()
    manifest['release'] = json.loads(section_path.read_text())
    fixture.write_manifest(manifest)
    committed = fixture.root / folder / 'release'
    committed.mkdir()
    shutil.copyfile(out / release.SUMS, committed / release.SUMS)
    shutil.copyfile(extras / 'approval.json', committed / 'approval.json')
    fixture.write(POST, (fixture.root / build_fixture.ARTICLE).read_bytes())
    fixture.write(f'methodology/{STUDY}/result.json', fixture.result)
    fixture.commit(f'publish: rehearsal fixture v{version}')

    assets = {path.name: release.sha256(path.read_bytes()) for path in [*out.iterdir(), *extras.iterdir()]}
    record = {'draft': False, 'immutable': True, 'verified': True, 'assets': assets}
    write_json(source / 'releases' / (tag.replace('/', '__') + '.json'), record)
    attestations = json.loads((source / 'attestations.json').read_text())
    attestations[release.sha256((committed / 'approval.json').read_bytes())] = {
        'signer_workflow': f'{REPOSITORY}/.github/workflows/research-release.yml', 'source_ref': 'refs/heads/main'}
    write_json(source / 'attestations.json', attestations)
    write_json(source / 'runs' / f'{run_id}.json', {
        'run': {'id': int(run_id), 'event': 'workflow_dispatch', 'path': '.github/workflows/research-release.yml',
                'head_branch': 'main'},
        'approvals': [approval(APPROVER)]})
    return manifest


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    built = build(sys.argv[1])
    print(f"root {built['root']}\nsource {built['source']}")
