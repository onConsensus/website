"""Tests for scripts/edition_gate.py and the deploy workflow (B5, #125). Standard library only.

    python3 -m unittest scripts/test_publication_gate.py

The Jekyll tests build tests/_research_editions/nested-posts/ with the site's bundle. They are skipped when
`bundle` is not installed, unless PUBLICATION_GATE_REQUIRE_JEKYLL=1 (set in publication-gate.yml).
"""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import edition_gate as gate  # noqa: E402

COMMIT = 'c' * 40
CLOCK = '2026-12-15T14:00:00Z'
WORKFLOW = ROOT / '.github/workflows/deploy.yml'
FIXTURE = ROOT / 'tests/_research_editions/nested-posts'
REQUIRE_JEKYLL = os.environ.get('PUBLICATION_GATE_REQUIRE_JEKYLL') == '1'


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)

    def site(self, files=None):
        site = self.tmp / 'site'
        files = files or {'index.html': 'home', 'feed/a.html': 'a', 'lists/x.pdf': b'%PDF'}
        for name, raw in files.items():
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw if isinstance(raw, bytes) else raw.encode())
        return site

    def data(self):
        data = self.tmp / 'data'
        data.mkdir()
        (data / 'embargoes.yml').write_text('sealed:\n  embargo_until: 2026-12-15T14:00:00Z\n')
        (data / 'bitcoin.yml').write_text('tip_height: 1\n')
        return data

    def built(self):
        """A site with research-editions.json and its deploy record, as `build` leaves them."""
        site = self.site()
        gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        record = self.tmp / 'record'
        gate.build_record(site, COMMIT, 1, CLOCK, self.data(), record)
        return site, record


class FileListTests(Folder):
    def test_list_is_sorted_posix_and_skips_git_folders(self):
        site = self.site({'b.html': 'b', 'a/z.css': 'z', '.github/x': 'x', 'a/.git/config': 'c', '.well-known/k': 'k'})
        files = gate.site_files(site)
        self.assertEqual(['.well-known/k', 'a/z.css', 'b.html'], list(files))
        self.assertEqual(gate.sha256(b'z'), files['a/z.css'])

    def test_list_round_trips(self):
        files = gate.site_files(self.site())
        self.assertEqual(files, gate.parse_file_list(gate.file_list(files)))

    def test_symbolic_links_are_followed_like_the_pages_tar(self):
        site = self.site()
        (site / 'link.html').symlink_to(site / 'index.html')
        self.assertEqual(gate.sha256(b'home'), gate.site_files(site)['link.html'])

    def test_malformed_list_is_rejected(self):
        for text in ('nothex  a\n', f'{"0" * 64} a\n', f'{"0" * 64}  a\n{"1" * 64}  a\n'):
            with self.assertRaises(gate.GateError, msg=text):
                gate.parse_file_list(text)


class EditionsTests(Folder):
    def test_no_index_means_no_editions(self):
        out = self.tmp / 'site/research-editions.json'
        digest = gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', out)
        self.assertEqual({'schema_version': 1, 'site_commit': COMMIT, 'built_at': CLOCK, 'editions': []},
                         json.loads(out.read_text()))
        self.assertEqual(gate.sha256(out.read_bytes()), digest)

    def test_only_released_editions_are_listed(self):
        index = self.tmp / 'research_editions.json'
        index.write_text(json.dumps({
            'experiment-b': {'package': 'methodology/evidence/' + 'b' * 40, 'version': '1.0', 'status': 'released'},
            'experiment-a': {'package': 'methodology/evidence/' + 'a' * 40},
            'experiment-c': {'package': 'methodology/evidence/' + 'c' * 40, 'status': 'withheld'}}))
        listed = gate.editions_document(COMMIT, CLOCK, index)['editions']
        self.assertEqual(['experiment-a', 'experiment-b'], [entry['study'] for entry in listed])
        self.assertEqual('1.0', listed[1]['version'])

    def test_bad_clock_and_commit_are_rejected(self):
        with self.assertRaises(gate.GateError):
            gate.editions_document(COMMIT, '2026-12-15 14:00', self.tmp / 'absent.json')
        with self.assertRaises(gate.GateError):
            gate.editions_document('main', CLOCK, self.tmp / 'absent.json')


class RecordTests(Folder):
    def test_record_holds_clock_commit_attempt_data_and_list(self):
        site, record = self.built()
        written = json.loads((record / gate.RECORD).read_text())
        self.assertEqual((COMMIT, 1, CLOCK, 4), (written['site_commit'], written['run_attempt'], written['clock'],
                                                 written['file_count']))
        self.assertEqual({'bitcoin.yml', 'embargoes.yml'}, set(written['data']))
        self.assertTrue((record / 'embargoes.yml').is_file())
        self.assertEqual(gate.sha256((site / 'research-editions.json').read_bytes()),
                         written['research_editions_sha256'])

    def test_record_needs_research_editions_and_an_empty_folder(self):
        with self.assertRaisesRegex(gate.GateError, 'research-editions.json'):
            gate.build_record(self.site(), COMMIT, 1, CLOCK, self.tmp, self.tmp / 'record')
        site, record = self.built()
        with self.assertRaisesRegex(gate.GateError, 'not empty'):
            gate.build_record(site, COMMIT, 1, CLOCK, self.tmp / 'data', record)
        with self.assertRaisesRegex(gate.GateError, 'attempt'):
            gate.build_record(site, COMMIT, 0, CLOCK, self.tmp / 'data', self.tmp / 'other')

    def test_unchanged_artifact_passes(self):
        site, record = self.built()
        self.assertEqual(COMMIT, gate.verify_site(site, record)['site_commit'])
        self.assertEqual(0, gate.main(['site-digest', '--site', str(site), '--record', str(record)]))

    def test_changed_added_or_missing_file_fails(self):
        for change in ('edit', 'add', 'remove'):
            with self.subTest(change):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                site, record = self.built()
                if change == 'edit':
                    (site / 'feed/a.html').write_text('<div class="article__body">sealed body</div>')
                elif change == 'add':
                    (site / 'feed/new.html').write_text('new')
                else:
                    (site / 'lists/x.pdf').unlink()
                with self.assertRaisesRegex(gate.GateError, 'not the tree the build recorded'):
                    gate.verify_site(site, record)
                self.assertEqual(1, gate.main(['site-digest', '--site', str(site), '--record', str(record)]))

    def test_altered_record_fails(self):
        site, record = self.built()
        (record / 'embargoes.yml').write_text('{}\n')
        with self.assertRaisesRegex(gate.GateError, 'embargoes.yml'):
            gate.verify_site(site, record)
        (record / gate.FILES).write_text((record / gate.FILES).read_text().replace('feed/a.html', 'feed/b.html'))
        with self.assertRaisesRegex(gate.GateError, 'files_sha256'):
            gate.read_record(record)

    def test_editions_file_must_name_the_recorded_build(self):
        site, record = self.built()
        written = json.loads((record / gate.RECORD).read_text())
        other = 'd' * 40
        gate.write_editions(other, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        listing = gate.file_list(gate.site_files(site))
        (record / gate.FILES).write_text(listing)
        written['files_sha256'] = gate.sha256(listing.encode())
        (record / gate.RECORD).write_text(gate.pretty(written))
        with self.assertRaisesRegex(gate.GateError, 'different commit'):
            gate.verify_site(site, record)


class UnpackTests(Folder):
    def tar(self, members):
        path = self.tmp / 'artifact.tar'
        with tarfile.open(path, 'w') as archive:
            for name, raw, kind in members:
                info = tarfile.TarInfo(name)
                info.type = kind
                if kind == tarfile.SYMTYPE:
                    info.linkname = '/etc/passwd'
                info.size = len(raw) if kind == tarfile.REGTYPE else 0
                archive.addfile(info, io.BytesIO(raw) if kind == tarfile.REGTYPE else None)
        return path

    def test_pages_style_tar_unpacks_and_matches(self):
        site, record = self.built()
        path = self.tmp / 'artifact.tar'
        subprocess.run(['tar', '--dereference', '--hard-dereference', '--directory', str(site), '-cf', str(path),
                        '--exclude=.git', '--exclude=.github', '.'], check=True)
        out = self.tmp / 'unpacked'
        self.assertEqual(4, gate.unpack(path, out))
        gate.verify_site(out, record)

    def test_links_and_escaping_paths_are_refused_before_extracting(self):
        for members in ([('./a', b'a', tarfile.REGTYPE), ('./b', b'', tarfile.SYMTYPE)],
                        [('../evil', b'x', tarfile.REGTYPE)], [('/abs', b'x', tarfile.REGTYPE)]):
            with self.subTest(members[-1][0]):
                out = self.tmp / f'out-{len(list(self.tmp.iterdir()))}'
                with self.assertRaises(gate.GateError):
                    gate.unpack(self.tar(members), out)
                self.assertEqual([], list(out.iterdir()))


class PostverifyTests(unittest.TestCase):
    def run_postverify(self, responses, expected, timeout=60):
        calls, now = [], [0.0]

        def get(url):
            calls.append(url)
            response = responses[min(len(calls), len(responses)) - 1]
            if isinstance(response, Exception):
                raise response
            return response

        def sleep(seconds):
            now[0] += seconds

        attempts = gate.postverify('https://example.invalid/research-editions.json', expected, timeout, 15,
                                   get=get, sleep=sleep, clock=lambda: now[0])
        return attempts, calls

    def test_match_after_a_stale_copy_and_an_error_passes(self):
        good = b'{"site_commit": "new"}\n'
        attempts, calls = self.run_postverify([b'old', OSError('404'), good], gate.sha256(good))
        self.assertEqual(3, attempts)
        self.assertEqual(3, len(set(calls)), 'every fetch carries a different cache-busting query')
        self.assertTrue(all('?postverify=' in url for url in calls))

    def test_served_copy_that_never_matches_fails_after_the_timeout(self):
        with self.assertRaisesRegex(gate.GateError, 'still differs'):
            self.run_postverify([b'another publisher'], gate.sha256(b'artifact'), timeout=300)

    def test_fixture_url_with_other_bytes_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            served = Path(temporary) / 'research-editions.json'
            served.write_text('{"site_commit": "older"}\n')
            with self.assertRaises(gate.GateError):
                gate.postverify(served.as_uri(), gate.sha256(b'artifact'), timeout=0, interval=1,
                                get=lambda url: Path(url.split('?')[0][len('file://'):]).read_bytes())

    def test_bad_expected_digest_is_rejected(self):
        with self.assertRaises(gate.GateError):
            gate.postverify('https://example.invalid/x', '', 0, 1, get=lambda url: b'')


def jobs(source):
    """Split deploy.yml into {job: text}; standard library only, so no YAML parser."""
    body = source.split('\njobs:\n', 1)[1]
    names = re.findall(r'^  ([a-z_]+):\n', body, re.M)
    blocks = re.split(r'^  [a-z_]+:\n', body, flags=re.M)[1:]
    return dict(zip(names, blocks))


def condition(block):
    match = re.search(r'^    if: >-\n((?:      .*\n)+)', block, re.M)
    return ' '.join(match.group(1).split()) if match else None


def evaluate(expression, context):
    """Evaluate the small subset of GitHub expressions the deploy conditions use."""
    def lookup(match):
        return repr(lookup_path(match.group(0)))

    def lookup_path(path):
        value = context
        for part in path.split('.'):
            value = value.get(part) if isinstance(value, dict) else None
        return value

    python = re.sub(r"'[^']*'", lambda match: '\0' + match.group(0) + '\0', expression)
    pieces = python.split('\0')
    for index in range(0, len(pieces), 2):
        piece = re.sub(r'\b(?:github|needs)(?:\.[A-Za-z_]+)+', lookup, pieces[index])
        pieces[index] = piece.replace('||', ' or ').replace('&&', ' and ')
    return bool(eval(''.join(pieces), {'__builtins__': {}}))  # noqa: S307 - test-only, fixed expressions


class WorkflowTests(unittest.TestCase):
    source = WORKFLOW.read_text()

    def context(self, event='workflow_run', run_event='push', repository='onConsensus/website',
                conclusion='success', build='true'):
        return {'github': {'event_name': event, 'repository': 'onConsensus/website',
                           'event': {'workflow_run': {'event': run_event, 'conclusion': conclusion,
                                                      'head_repository': {'full_name': repository}}}},
                'needs': {'decide': {'outputs': {'build': build}}}}

    def test_every_action_is_pinned_by_sha(self):
        actions = re.findall(r'uses: ([^\s]+)', self.source)
        self.assertTrue(actions)
        self.assertNotRegex(self.source, r'@v\d')
        self.assertTrue(all(re.fullmatch(r'[^@]+@[a-f0-9]{40}', action) for action in actions), actions)
        self.assertRegex(self.source, r'playwright@\d+\.\d+\.\d+\b')
        self.assertRegex(self.source, r'opentimestamps-client==\d+\.\d+\.\d+\b')

    def test_job_graph_and_permissions(self):
        found = jobs(self.source)
        self.assertEqual(['decide', 'build', 'verify', 'publish', 'postverify'], list(found))
        self.assertIn('\npermissions:\n  contents: read\n\n', self.source)
        for name, block in found.items():
            self.assertIn('    permissions:\n', block, name)
            writes = set(re.findall(r'^      ([a-z-]+): write$', block, re.M))
            self.assertEqual({'pages', 'id-token'} if name == 'publish' else set(), writes, name)
        self.assertIn('      pages: read', found['build'])
        self.assertRegex(found['verify'], r'    permissions:\n      contents: read\n    steps:')

    def test_build_checks_out_main_and_uses_one_clock(self):
        build = jobs(self.source)['build']
        self.assertIn('          ref: main\n', build)
        self.assertIn('--config "_config.yml,$RUNNER_TEMP/clock.yml"', build)
        self.assertIn('EMBARGO_NOW: ${{ steps.clock.outputs.clock }}', build)
        self.assertEqual(1, build.count('date -u +%Y-%m-%dT%H:%M:%SZ)\n          printf'))
        verify = jobs(self.source)['verify']
        self.assertIn('ref: ${{ needs.build.outputs.commit }}', verify)
        self.assertIn('EMBARGO_NOW: ${{ needs.build.outputs.clock }}', verify)
        self.assertIn('EMBARGO_DATA_DIR="$RUNNER_TEMP/deploy-record"', verify)

    def test_publish_and_verify_refuse_another_attempts_artifact(self):
        found = jobs(self.source)
        for name in ('verify', 'publish'):
            steps = found[name].split('    steps:\n', 1)[1]
            first = steps.split('\n      - ', 2)[0]
            self.assertIn('Refuse an artifact built in another run attempt', first, name)
            self.assertIn('BUILT: ${{ needs.build.outputs.attempt }}', first)
            self.assertIn('[ "$BUILT" != "$GITHUB_RUN_ATTEMPT" ]', first)
            self.assertIn('exit 1', first)
        self.assertIn('needs: [build, verify]', found['publish'])

    def test_triggers(self):
        head = self.source.split('\npermissions:', 1)[0]
        for line in ('    - cron: "7 * * * *"', '    - cron: "37 * * * *"', '  workflow_dispatch:',
                     '    workflows: [Scientific experiments, timestamps, list-bundles, audio, broadsheet]',
                     '    types: [completed]', '  push:\n    branches: [main]'):
            self.assertIn(line, head)
        names = {re.search(r'^name: (.+)$', path.read_text(), re.M).group(1)
                 for path in (ROOT / '.github/workflows').glob('*.yml')}
        for name in ('Scientific experiments', 'timestamps', 'list-bundles', 'audio', 'broadsheet'):
            self.assertIn(name, names)

    def test_every_job_carries_the_workflow_run_condition(self):
        found = jobs(self.source)
        guard = condition(found['decide'])
        self.assertTrue(guard)
        for name, block in found.items():
            self.assertIn(guard, condition(block), name)

    def test_condition_allows_own_successful_runs_and_other_events(self):
        for name, block in jobs(self.source).items():
            expression = condition(block)
            for event in ('push', 'schedule', 'workflow_dispatch'):
                self.assertTrue(evaluate(expression, self.context(event=event)), (name, event))
            self.assertTrue(evaluate(expression, self.context()), name)
            self.assertTrue(evaluate(expression, self.context(run_event='schedule')), name)

    def test_condition_skips_pull_requests_forks_and_failures(self):
        for name, block in jobs(self.source).items():
            expression = condition(block)
            for changes in ({'run_event': 'pull_request'}, {'run_event': 'pull_request_target'},
                            {'repository': 'someone/website'}, {'conclusion': 'failure'},
                            {'conclusion': 'cancelled'}):
                self.assertFalse(evaluate(expression, self.context(**changes)), (name, changes))

    def test_build_is_skipped_when_main_is_already_served(self):
        expression = condition(jobs(self.source)['build'])
        self.assertFalse(evaluate(expression, self.context(build='false')))
        self.assertTrue(evaluate(expression, self.context(event='schedule', build='true')))

    def test_no_job_uses_the_triggering_runs_code(self):
        self.assertNotIn('github.event.workflow_run.head_sha', self.source)
        self.assertNotIn('github.event.workflow_run.head_branch', self.source)
        self.assertEqual(3, self.source.count('uses: actions/checkout@'))


class EmbargoOverrideTests(Folder):
    def assert_embargo(self, site, clock, data):
        environment = {**os.environ, 'EMBARGO_NOW': clock, 'EMBARGO_DATA_DIR': str(data)}
        return subprocess.run(['ruby', str(ROOT / 'scripts/assert_embargo.rb'), str(site)], env=environment,
                              capture_output=True, text=True)

    def sealed_site(self, body):
        surfaces = {'atom.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                    'feed.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                    'feed.json': '{"items": []}', 'search.json': '[]'}
        page = ('<article class="article--embargoed"><aside class="embargo-seal"></aside></article>'
                if not body else '<div class="article__body">body</div>')
        return self.site({**surfaces, 'feed/sealed.html': page})

    @unittest.skipUnless(shutil.which('ruby'), 'ruby is not installed')
    def test_recorded_clock_and_data_decide_the_assertion(self):
        site, data = self.sealed_site(body=True), self.data()
        before = self.assert_embargo(site, '2026-12-15T13:59:59Z', data)
        self.assertEqual(1, before.returncode, before.stdout + before.stderr)
        self.assertIn('body div leaked despite active embargo', before.stderr)
        self.assertEqual(1, self.assert_embargo(site, '2026-12-15T14:00:00Z', data).returncode,
                         'a lifted post must also appear in search.json')

    @unittest.skipUnless(shutil.which('ruby'), 'ruby is not installed')
    def test_sealed_page_passes_before_the_recorded_clock(self):
        outcome = self.assert_embargo(self.sealed_site(body=False), '2026-12-15T13:59:59Z', self.data())
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)


class NestedPostsTests(Folder):
    """Build the nested-posts fixture with the site's Jekyll (K18 in the #125 plan)."""

    def setUp(self):
        super().setUp()
        if not shutil.which('bundle'):
            if REQUIRE_JEKYLL:
                self.fail('bundle is required (PUBLICATION_GATE_REQUIRE_JEKYLL=1)')
            self.skipTest('bundle is not installed')

    def site_excludes(self):
        text = (ROOT / '_config.yml').read_text()
        block = re.search(r'^exclude:\n((?:(?:  - .*|  #.*)\n)+)', text, re.M).group(1)
        return [entry.strip().strip('"') for entry in re.findall(r'^  - (.+)$', block, re.M)]

    def build(self, clock, exclude):
        config = self.tmp / f'config-{len(list(self.tmp.iterdir()))}.yml'
        entries = ''.join(f'  - "{entry}"\n' for entry in ['README.md', *exclude])
        config.write_text(f'title: Nested-posts fixture\ntime: {clock}\nexclude:\n{entries}')
        out = self.tmp / f'out-{len(list(self.tmp.iterdir()))}'
        environment = {**os.environ, 'BUNDLE_GEMFILE': str(ROOT / 'Gemfile'), 'LC_ALL': 'C.UTF-8',
                       'JEKYLL_ENV': 'production'}
        subprocess.run(['bundle', 'exec', 'jekyll', 'build', '--quiet', '--source', str(FIXTURE),
                        '--destination', str(out), '--config', str(config)], env=environment, check=True,
                       cwd=self.tmp)
        lines = (out / 'index.html').read_text().split()
        return lines[0], lines[1:]

    def test_site_excludes_archived_inputs(self):
        self.assertIn('methodology/evidence/*/inputs', self.site_excludes())

    def test_with_the_exclude_exactly_one_post_before_the_clock(self):
        site_time, posts = self.build('2026-12-15T13:59:59Z', self.site_excludes())
        self.assertEqual('2026-12-15T13:59:59+00:00', site_time, '`time:` in an overlay config sets site.time')
        self.assertEqual(['/2026/01/01/essay.html'], posts)

    def test_time_reaching_the_post_date_publishes_it(self):
        site_time, posts = self.build('2026-12-15T14:00:00Z', self.site_excludes())
        self.assertEqual('2026-12-15T14:00:00+00:00', site_time)
        self.assertEqual(['/2026/12/15/timed.html', '/2026/01/01/essay.html'], posts)

    def test_without_the_exclude_jekyll_publishes_the_archived_copy(self):
        excludes = [entry for entry in self.site_excludes() if entry != 'methodology/evidence/*/inputs']
        _, posts = self.build('2026-12-15T13:59:59Z', excludes)
        self.assertEqual(['/methodology/evidence/' + 'a' * 40 + '/inputs/2026/01/01/x.html',
                          '/2026/01/01/essay.html'], posts)


if __name__ == '__main__':
    unittest.main()
