"""Tests for scripts/edition_gate.py and the deploy workflow (B5, #125). Standard library only.

    python3 -m unittest scripts/test_publication_gate.py

The Jekyll tests build tests/_research_editions/nested-posts/ with the site's bundle. They are skipped when
`bundle` is not installed, unless PUBLICATION_GATE_REQUIRE_JEKYLL=1 (set in publication-gate.yml).
The download text tests need pdftotext (poppler-utils) under the same rule.
"""
import contextlib
import io
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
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


class PostverifyFilesTests(Folder):
    """#282 (C3): after publish, the reader-facing files are compared with the deploy record, not only the manifest."""
    SERVED = {'index.html': 'home', 'feed/open.html': 'open article', 'feed/sealed.html': 'seal page',
              'search.json': '[]', 'feed.xml': '<rss/>', 'corrections/index.html': 'corrections',
              'corrections/feed.xml': '<feed/>', 'lists/a.pdf': b'%PDF-a', 'lists/a.epub': b'PK-a',
              'lists/a/bundle.html': 'bundle', 'print/2026-12.pdf': b'%PDF-print',
              'assets/css/main.css': 'body{}'}
    SELECTED = ['assets/css/main.css', 'corrections/feed.xml', 'corrections/index.html', 'feed.xml',
                'feed/sealed.html', 'lists/a.epub', 'lists/a.pdf', 'print/2026-12.pdf', 'research-editions.json',
                'search.json']

    def built(self, files=None, embargoes=None):
        site = self.site(files or self.SERVED)
        gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        data = self.data()
        if embargoes is not None:
            (data / 'embargoes.yml').write_text(embargoes)
        record = self.tmp / 'record'
        gate.build_record(site, COMMIT, 1, CLOCK, data, record)
        return site, record

    def serve(self, site, stale=None):
        """A fake fetch of SITE: STALE maps a path to the number of fetches that still get older bytes."""
        stale, calls = dict(stale or {}), []

        def get(url):
            calls.append(url)
            base, query = url.split('?', 1)
            self.assertRegex(query, r'^postverify=\d+-\d+$')
            path = base[len('https://example.invalid/'):]
            if stale.get(path, 0) > 0:
                stale[path] -= 1
                return b'an older copy'
            source = site / path
            if not source.is_file():
                raise OSError(f'HTTP 404 for {path}')
            return source.read_bytes()
        return get, calls

    def run_files(self, selected, get, timeout=60):
        now = [0.0]

        def sleep(seconds):
            now[0] += seconds

        with contextlib.redirect_stdout(io.StringIO()):
            return gate.postverify_files('https://example.invalid/', selected, timeout, 15, get=get, sleep=sleep,
                                         clock=lambda: now[0])

    def test_default_selection_is_the_reader_files_and_each_embargoed_article(self):
        site, record = self.built()
        selected = gate.served_selection(record)
        self.assertEqual(self.SELECTED, list(selected))
        self.assertEqual(gate.sha256((site / 'feed/sealed.html').read_bytes()), selected['feed/sealed.html'])

    def test_all_selected_files_matching_pass_in_one_round(self):
        site, record = self.built()
        get, calls = self.serve(site)
        self.assertEqual(1, self.run_files(gate.served_selection(record), get))
        self.assertEqual(len(self.SELECTED), len(calls))
        self.assertIn('https://example.invalid/lists/a.pdf?postverify=1-', ' '.join(calls))

    def test_a_file_that_is_stale_then_fresh_passes_and_matched_files_are_not_fetched_again(self):
        site, record = self.built()
        get, calls = self.serve(site, stale={'search.json': 2})
        self.assertEqual(3, self.run_files(gate.served_selection(record), get))
        self.assertEqual(len(self.SELECTED) + 2, len(calls))
        searches = [url for url in calls if '/search.json?' in url]
        self.assertEqual(3, len(set(searches)), 'every round carries a different cache-busting query')

    def test_a_file_that_stays_stale_fails_and_is_named(self):
        site, record = self.built()
        get, _ = self.serve(site, stale={'lists/a.epub': 1000})
        (site / 'print/2026-12.pdf').unlink()
        with self.assertRaises(gate.GateError) as caught:
            self.run_files(gate.served_selection(record), get, timeout=300)
        message = str(caught.exception)
        self.assertIn('2 of 10 served files still differ', message)
        self.assertIn('lists/a.epub: served digest', message)
        self.assertIn('print/2026-12.pdf: fetch failed', message)
        self.assertNotIn('search.json', message)

    def test_an_empty_selection_or_a_pattern_without_a_recorded_file_is_rejected(self):
        _, record = self.built()
        with self.assertRaisesRegex(gate.GateError, 'no served files'):
            gate.served_selection(record, [])
        with self.assertRaisesRegex(gate.GateError, 'no served files'):
            self.run_files({}, lambda url: b'')
        with self.assertRaisesRegex(gate.GateError, r'no file matching: feed/missing\.html, lists/\*\.zip'):
            gate.served_selection(record, ['search.json', 'feed/missing.html', 'lists/*.zip'])
        self.assertEqual(['feed/open.html'], list(gate.served_selection(record, ['feed/open.html'])))

    def test_a_default_file_missing_from_the_build_is_rejected(self):
        files = {name: raw for name, raw in self.SERVED.items() if not name.startswith('print/')}
        _, record = self.built(files)
        with self.assertRaisesRegex(gate.GateError, r'no file matching: print/\*\.pdf$'):
            gate.served_selection(record)

    def test_an_embargoed_slug_without_its_article_page_is_rejected(self):
        # The gate withholds research posts before build_embargoes.rb runs, so a recorded slug always has a page.
        _, record = self.built(embargoes='sealed:\n  embargo_until: x\ngone:\n  embargo_until: y\n')
        with self.assertRaisesRegex(gate.GateError, r'no file matching: feed/gone\.html$'):
            gate.served_selection(record)

    def test_patterns_match_one_segment_at_a_time(self):
        _, record = self.built()
        self.assertEqual(['lists/a.epub', 'lists/a.pdf'], list(gate.served_selection(record, ['lists/*.*'])))
        self.assertFalse(gate.path_matches('lists/a/bundle.html', 'lists/*.html'))
        self.assertFalse(gate.path_matches('x/lists/a.pdf', 'lists/*.pdf'))

    def test_embargo_slugs_read_the_written_map(self):
        cases = {'--- {}\n': [], '---\n': [], '': [],
                 '---\nsealed:\n  embargo_until: x\n"quoted-slug":\n  a: 1\n# note\n': ['sealed', 'quoted-slug']}
        for text, slugs in cases.items():
            (self.tmp / 'embargoes.yml').write_text(text)
            self.assertEqual(slugs, gate.embargo_slugs(self.tmp), text)
        for text in ('sealed: {}\n', 'Not A Slug:\n', '- sealed\n', '../x:\n'):
            (self.tmp / 'embargoes.yml').write_text(text)
            with self.assertRaisesRegex(gate.GateError, 'not a post slug'):
                gate.embargo_slugs(self.tmp)
        self.assertEqual([], gate.embargo_slugs(self.tmp / 'absent'))

    def test_without_recorded_embargo_data_no_article_page_is_selected(self):
        _, record = self.built()
        written = json.loads((record / gate.RECORD).read_text())
        del written['data']['embargoes.yml']
        (record / gate.RECORD).write_text(gate.pretty(written))
        self.assertNotIn('feed/sealed.html', gate.served_selection(record))

    def test_an_altered_file_list_is_rejected(self):
        _, record = self.built()
        listing = record / gate.FILES
        listing.write_text(listing.read_text().replace('search.json', 'searc2.json'))
        with self.assertRaisesRegex(gate.GateError, 'does not match files_sha256'):
            gate.served_selection(record)

    def test_command_line_against_a_served_copy(self):
        import functools
        import http.server
        import threading
        site, record = self.built()
        handler = functools.partial(type('Quiet', (http.server.SimpleHTTPRequestHandler,),
                                         {'log_message': lambda *args: None}), directory=str(site))
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_address[1]}'
        argv = ['postverify-files', '--url', url, '--record', str(record), '--timeout', '0', '--interval', '1']
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            self.assertEqual(0, gate.main(argv), errors.getvalue())
        self.assertIn('10 served files match the deploy record (1 rounds)', out.getvalue())
        (site / 'corrections/feed.xml').write_text('<feed>an older edition</feed>')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
            self.assertEqual(1, gate.main(argv))
        self.assertIn('corrections/feed.xml: served digest', errors.getvalue())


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
        piece = re.sub(r'\b(?:github|needs|inputs)(?:\.[A-Za-z_]+)+', lookup, pieces[index])
        piece = piece.replace('||', ' or ').replace('&&', ' and ')
        pieces[index] = re.sub(r'!(?!=)', ' not ', piece)
    return bool(eval(''.join(pieces), {'__builtins__': {}}))  # noqa: S307 - test-only, fixed expressions


class WorkflowTests(unittest.TestCase):
    source = WORKFLOW.read_text()

    def context(self, event='workflow_run', run_event='push', repository='onConsensus/website',
                conclusion='success', build='true', inputs=None):
        return {'github': {'event_name': event, 'repository': 'onConsensus/website',
                           'event': {'workflow_run': {'event': run_event, 'conclusion': conclusion,
                                                      'head_repository': {'full_name': repository}}}},
                'needs': {'decide': {'outputs': {'build': build}}}, 'inputs': inputs or {}}

    def test_every_action_is_pinned_by_sha(self):
        actions = re.findall(r'uses: ([^\s]+)', self.source)
        self.assertTrue(actions)
        self.assertNotRegex(self.source, r'@v\d')
        self.assertTrue(all(re.fullmatch(r'[^@]+@[a-f0-9]{40}', action) for action in actions), actions)
        self.assertIn('run: bash .github/ci-tools/install.sh render\n', jobs(self.source)['build'])
        self.assertRegex(self.source, r'opentimestamps-client==\d+\.\d+\.\d+\b')

    def test_job_graph_and_permissions(self):
        found = jobs(self.source)
        self.assertEqual(['decide', 'build', 'verify', 'publish', 'postverify',
                          'rollback', 'rollback_publish', 'rollback_postverify'], list(found))
        self.assertIn('\npermissions:\n  contents: read\n\n', self.source)
        for name, block in found.items():
            self.assertIn('    permissions:\n', block, name)
            writes = set(re.findall(r'^      ([a-z-]+): write$', block, re.M))
            self.assertEqual({'pages', 'id-token'} if name in ('publish', 'rollback_publish') else set(), writes,
                             name)
        self.assertRegex(found['rollback'], r'    permissions:\n      contents: read\n      actions: read\n    outputs')
        self.assertIn('      pages: read', found['build'])
        self.assertRegex(found['verify'], r'    permissions:\n      contents: read\n    steps:')
        for name in ('postverify', 'rollback_postverify'):
            self.assertRegex(found[name], r'    permissions:\n      contents: read\n    steps:', name)

    def test_postverify_checks_the_served_files_against_this_runs_record(self):
        # #282 (C3): after the manifest, the reader-facing files, from the record of the build that was published.
        block = jobs(self.source)['postverify']
        order = ['edition_gate.py postverify --url', 'actions/download-artifact@',
                 'name: deploy-record-${{ needs.build.outputs.attempt }}',
                 'edition_gate.py postverify-files --url "$PAGE_URL"']
        positions = [block.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        self.assertIn('--record "$RUNNER_TEMP/deploy-record" --timeout 300 --interval 15', block)
        self.assertNotIn('run-id:', block, 'the record comes from this run')
        build = jobs(self.source)['build']
        self.assertIn('name: deploy-record-${{ github.run_attempt }}', build)
        self.assertIn('needs: [build, publish]', block)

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

    def test_every_build_that_hides_an_embargo_uses_one_clock(self):
        # #278: the EPUB generator, Jekyll and the embargo assertion of one run see one instant.
        deploy = jobs(self.source)['build']
        for name in ('list-bundles.yml', 'broadsheet.yml', 'preview.yml'):
            source = (ROOT / '.github/workflows' / name).read_text()
            build = jobs(source)['build']
            with self.subTest(name):
                builds = [line for line in source.splitlines() if 'exec jekyll build' in line]
                self.assertTrue(builds)
                for line in builds:
                    self.assertIn('--config "_config.yml,$RUNNER_TEMP/clock.yml"', line)
                self.assertEqual(1, source.count('date -u +%Y-%m-%dT%H:%M:%SZ'))
                self.assertLess(build.index('id: clock'), build.index('exec jekyll build'))
            deploy += build
        steps = [step for step in deploy.split('\n      - ')
                 if re.search(r'^ +(run: )?.*ruby scripts/(build_list_bundles|assert_embargo)\.rb', step, re.M)]
        self.assertEqual(6, len(steps))
        for step in steps:
            self.assertIn('EMBARGO_NOW: ${{ steps.clock.outputs.clock }}', step)

    def test_preview_checks_the_downloads_it_renders(self):
        build = jobs((ROOT / '.github/workflows/preview.yml').read_text())['build']
        order = ['build_list_bundles.rb', 'exec jekyll build', 'git archive HEAD lists print',
                 'node scripts/render_list_bundles.js', 'node scripts/render_print.js', 'test_editions.rb _site']
        positions = [build.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        # The browser deploy.yml renders the reader PDFs with.
        install = 'run: bash .github/ci-tools/install.sh render\n'
        self.assertIn(install, jobs(self.source)['build'])
        self.assertLess(build.index(install), build.index('node scripts/render_list_bundles.js'))

    def test_the_visual_baseline_is_built_behind_the_same_gate(self):
        # #281: a post the gate withholds must be missing from both sides of the comparison.
        command = re.compile(r'edition_gate\.py gate --mode enforce .*\n.*\n')
        found = [command.search((ROOT / '.github/workflows' / name).read_text())
                 for name in ('preview.yml', 'screenshot-baselines.yml')]
        self.assertTrue(all(found))
        self.assertEqual(found[0].group(0), found[1].group(0))
        baseline = found[1].string
        self.assertLess(found[1].start(), baseline.index('ruby scripts/build_changelog.rb'))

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

    def test_an_ignored_workflow_run_takes_a_group_of_its_own(self):
        # A run that no job acts on must not replace the waiting deploy in pages-deploy (deploy 47800996808,
        # replaced on 7 December by 47801342209, which skipped every job).
        block = re.search(r'^concurrency:\n  group: >-\n((?:    .*\n)+)  cancel-in-progress: false\n', self.source,
                          re.M)
        self.assertTrue(block)
        group = ' '.join(block.group(1).split())
        match = re.fullmatch(r"\$\{\{ \((.+)\) && 'pages-deploy' \|\| format\('pages-deploy-ignored-\{0\}', "
                             r"github\.run_id\) \}\}", group)
        self.assertTrue(match, group)
        guard = match.group(1)
        self.assertEqual(condition(jobs(self.source)['decide']), guard)
        for event in ('push', 'schedule', 'workflow_dispatch'):
            self.assertTrue(evaluate(guard, self.context(event=event)), event)
        self.assertTrue(evaluate(guard, self.context()))
        for context in (self.context(conclusion='failure'), self.context(run_event='pull_request'),
                        self.context(repository='someone/fork')):
            self.assertFalse(evaluate(guard, context))

    def test_every_job_carries_the_workflow_run_condition(self):
        found = jobs(self.source)
        guard = condition(found['decide'])
        self.assertTrue(guard)
        for name, block in found.items():
            self.assertIn(guard, condition(block), name)

    def test_condition_allows_own_successful_runs_and_other_events(self):
        for name, block in jobs(self.source).items():
            if name.startswith('rollback'):
                continue  # dispatch-only; RollbackWorkflowTests
            expression = condition(block)
            for event in ('push', 'schedule'):
                self.assertTrue(evaluate(expression, self.context(event=event)), (name, event))
            dispatch = self.context(event='workflow_dispatch', inputs={'publish': True, 'fixture': ''})
            self.assertTrue(evaluate(expression, dispatch), (name, 'workflow_dispatch'))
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
        self.assertEqual(5, self.source.count('uses: actions/checkout@'))
        for name in ('rollback', 'rollback_postverify'):
            self.assertIn('          ref: main\n', jobs(self.source)[name])


class RollbackWorkflowTests(unittest.TestCase):
    """B14: rollback jobs run only on a rollback dispatch, and then nothing is built."""
    source = WORKFLOW.read_text()

    def context(self, event='workflow_dispatch', **inputs):
        values = {'publish': True, 'fixture': '', 'rollback_run_id': ''}
        values.update(inputs)
        return {'github': {'event_name': event, 'repository': 'onConsensus/website',
                           'event': {'workflow_run': {'event': 'push', 'conclusion': 'success',
                                                      'head_repository': {'full_name': 'onConsensus/website'}}}},
                'needs': {'decide': {'outputs': {'build': 'true'}}},
                'inputs': values if event == 'workflow_dispatch' else {}}

    def runs(self, name, context):
        return evaluate(condition(jobs(self.source)[name]), context)

    def test_rollback_dispatch_builds_nothing_and_runs_the_rollback_chain(self):
        rollback = self.context(rollback_run_id='123')
        self.assertFalse(self.runs('build', rollback))
        for name in ('rollback', 'rollback_publish', 'rollback_postverify'):
            self.assertTrue(self.runs(name, rollback), name)

    def test_rollback_dry_run_checks_but_does_not_publish(self):
        dry = self.context(rollback_run_id='123', publish=False)
        self.assertTrue(self.runs('rollback', dry))
        self.assertFalse(self.runs('rollback_publish', dry))
        self.assertFalse(self.runs('rollback_postverify', dry))

    def test_rollback_jobs_never_run_otherwise(self):
        for context in (self.context(), self.context(event='push'), self.context(event='schedule'),
                        self.context(event='workflow_run'), self.context(fixture='gate-edition', publish=False)):
            for name in ('rollback', 'rollback_publish', 'rollback_postverify'):
                self.assertFalse(self.runs(name, context), (name, context['github']['event_name']))
            self.assertTrue(self.runs('build', context))

    def check_dispatch(self, **inputs):
        """Run the rollback job's own check-dispatch line with its step env filled from the inputs."""
        block = jobs(self.source)['rollback']
        step = next(part for part in block.split('\n      - ') if 'check-dispatch' in part)
        env = dict(re.findall(r'^          ([A-Z_]+): \$\{\{ inputs\.([a-z_]+) \}\}$', step, re.M))
        line = next(line for line in step.splitlines() if 'check-dispatch' in line)
        words = shlex.split(line)
        self.assertEqual(['python3', 'scripts/edition_gate.py'], words[:2])
        argv = [inputs[env[word[1:]]] if word.startswith('$') else word for word in words[2:]]
        errors = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
            code = gate.main(argv)
        return code, errors.getvalue()

    def test_rollback_with_a_fixture_reaches_check_dispatch(self):
        # Not skipped silently: the rollback job runs, its check-dispatch line receives the fixture and
        # refuses the combination before the reviewed site is looked up.
        both = self.context(rollback_run_id='123', fixture='gate-edition', publish=False)
        self.assertTrue(self.runs('rollback', both))
        self.assertFalse(self.runs('rollback_publish', both))
        block = jobs(self.source)['rollback']
        self.assertIn('          FIXTURE: ${{ inputs.fixture }}\n', block)
        self.assertIn('check-dispatch --fixture "$FIXTURE" --publish "$PUBLISH" --rollback-run-id "$RUN"', block)
        code, errors = self.check_dispatch(fixture='gate-edition', publish='false', rollback_run_id='123')
        self.assertEqual(1, code)
        self.assertIn('a rollback cannot use a fixture', errors)
        self.assertEqual((0, ''), self.check_dispatch(fixture='', publish='false', rollback_run_id='123'))
        self.assertEqual((0, ''), self.check_dispatch(fixture='', publish='true', rollback_run_id='123'))

    def test_a_refused_rollback_source_fails_its_step(self):
        # The hosted drill of 22 December 2026: tee hid the refusal, and the job went on without an artifact name.
        step = next(s for s in jobs(self.source)['rollback'].split('\n      - ') if 'rollback-source' in s)
        script = textwrap.dedent(step.split('        run: |\n', 1)[1])
        with tempfile.TemporaryDirectory() as folder:
            stub = Path(folder) / 'python3'
            for refused, expected in (('no', 0), ('yes', 1)):
                stub.write_text('#!/bin/sh\ncase "$*" in *rollback-source*) echo artifact=x; '
                                f'[ {refused} = no ] || exit 1;; esac\n')
                stub.chmod(0o755)
                output = Path(folder) / 'output'
                output.write_text('')
                result = subprocess.run(['bash', '-e', '-c', script], capture_output=True, text=True, env={
                    'PATH': f'{folder}:{os.environ["PATH"]}', 'GITHUB_OUTPUT': str(output), 'RUN': '1',
                    'FIXTURE': '', 'PUBLISH': 'false'})
                with self.subTest(refused=refused):
                    self.assertEqual(expected, result.returncode, result.stderr)

    def test_rollback_chain_checks_before_it_publishes(self):
        block = jobs(self.source)['rollback']
        order = ['check-dispatch', 'rollback-source', 'actions/download-artifact@', 'site-digest --site',
                 'rollback-check', 'assert_embargo.rb --downloads --allow-lifted-seal "$RUNNER_TEMP/site"\n          EMBARGO_DATA_DIR=_data',
                 'actions/upload-pages-artifact@']
        positions = [block.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        self.assertIn('run-id: ${{ inputs.rollback_run_id }}', block)
        self.assertIn('needs: rollback\n', jobs(self.source)['rollback_publish'])
        self.assertIn('BUILT: ${{ needs.rollback.outputs.attempt }}', jobs(self.source)['rollback_publish'])
        self.assertIn('EXPECTED: ${{ needs.rollback.outputs.editions_sha256 }}',
                      jobs(self.source)['rollback_postverify'])

    def test_downloads_are_read_for_withheld_text_after_rendering(self):
        build = jobs(self.source)['build']
        order = ['node scripts/render_print.js', 'ruby scripts/assert_embargo.rb --downloads _site',
                 'edition_gate.py build-record']
        positions = [build.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        verify = jobs(self.source)['verify']
        self.assertIn('command -v pdftotext >/dev/null || sudo apt-get install -y poppler-utils', verify)
        self.assertIn('assert_embargo.rb --downloads \\\n'
                      '            --gate-state "$RUNNER_TEMP/deploy-record/edition-gate.json" "$RUNNER_TEMP/site"', verify)
        rollback = jobs(self.source)['rollback']
        self.assertEqual(2, rollback.count(
            'ruby scripts/assert_embargo.rb --downloads --allow-lifted-seal "$RUNNER_TEMP/site"'))
        # Only a rollback may serve a lifted post still sealed; no build, preview or verify job may.
        uses = {path.name: path.read_text().count('--allow-lifted-seal')
                for path in (ROOT / '.github/workflows').glob('*.yml')}
        self.assertEqual({'deploy.yml': 2}, {name: count for name, count in uses.items() if count})
        self.assertIn('command -v pdftotext >/dev/null || sudo apt-get install -y poppler-utils', rollback)

    def test_rollback_keeps_the_checked_record_and_postverify_reads_it_in_the_same_run(self):
        # #282 (C3): rollback_postverify cannot reach the reviewed run's artifacts, so rollback hands it the
        # record it has just checked the site against, as an artifact of this run.
        block = jobs(self.source)['rollback']
        order = ['site-digest --site "$RUNNER_TEMP/site" --record "$RUNNER_TEMP/reviewed/deploy-record"',
                 'rollback-check', 'name: rollback-record-${{ github.run_attempt }}',
                 'actions/upload-pages-artifact@']
        positions = [block.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        upload = block.split('Keep the checked deploy record for the served-file check', 1)[1].split('\n      - ', 1)[0]
        self.assertIn('uses: actions/upload-artifact@', upload)
        self.assertIn('path: ${{ runner.temp }}/reviewed/deploy-record', upload)
        self.assertIn('if-no-files-found: error', upload)
        after = jobs(self.source)['rollback_postverify']
        order = ['edition_gate.py postverify --url', 'actions/download-artifact@',
                 'name: rollback-record-${{ needs.rollback.outputs.attempt }}',
                 'edition_gate.py postverify-files --url "$PAGE_URL"']
        positions = [after.index(marker) for marker in order]
        self.assertEqual(sorted(positions), positions)
        self.assertNotIn('run-id:', after, 'the record comes from this run')
        self.assertIn('PAGE_URL: ${{ needs.rollback_publish.outputs.page_url }}', after)

    def test_verify_keeps_the_reviewed_site_only_on_an_edition_change(self):
        verify = jobs(self.source)['verify']
        self.assertIn("if: ${{ steps.change.outputs.changed == 'true' }}", verify)
        self.assertIn('name: reviewed-site-${{ needs.build.outputs.commit }}', verify)
        self.assertIn('retention-days: 90', verify.split('Keep the reviewed site for rollback', 1)[1])
        self.assertIn('${{ runner.temp }}/pages/artifact.tar\n            ${{ runner.temp }}/deploy-record', verify)


class RollbackTests(Folder):
    """B14: the rollback source, the artifact's editions against main, and the dispatch inputs."""

    def write_manifest(self, study, version, digest='d' * 64, release=None, rehearsal=False):
        path = self.tmp / f'methodology/editions/{study}/v{version}/edition.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        release = {'tag': f'edition/{study}/v{version}', 'superseded_by': None} if release is None else release
        path.write_text(json.dumps({'edition_digest': digest, 'edition': {'rehearsal': rehearsal},
                                    'release': release}))

    def site(self, *editions):
        site = self.tmp / 'site'
        site.mkdir(exist_ok=True)
        (site / 'research-editions.json').write_text(json.dumps({'site_commit': COMMIT, 'editions': [
            {'study': study, 'version': version, 'edition_digest': digest} for study, version, digest in editions]}))
        return site

    def test_still_released_edition_passes(self):
        self.write_manifest('s', '1.0')
        self.assertEqual([], gate.rollback_problems(self.site(('s', '1.0', 'd' * 64)), self.tmp))

    def test_an_artifact_without_editions_passes(self):
        self.assertEqual([], gate.rollback_problems(self.site(), self.tmp))

    def test_editions_main_no_longer_releases_are_refused(self):
        self.write_manifest('gone', '1.0', release={})
        (self.tmp / 'methodology/editions/gone/v1.0/edition.json').write_text(
            json.dumps({'edition_digest': 'd' * 64, 'edition': {'rehearsal': False}, 'release': None}))
        self.write_manifest('changed', '1.0', digest='e' * 64)
        self.write_manifest('withdrawn', '1.0', release={'tag': 't', 'withdrawn': {'reason': 'error'}})
        problems = gate.rollback_problems(self.site(('gone', '1.0', 'd' * 64), ('changed', '1.0', 'd' * 64),
                                                    ('withdrawn', '1.0', 'd' * 64), ('missing', '1.0', 'd' * 64)),
                                          self.tmp)
        joined = '\n'.join(problems)
        for text in ('gone v1.0: no longer released on main', 'changed v1.0: main\'s manifest has another '
                     'edition_digest', 'withdrawn v1.0: withdrawn on main', 'missing v1.0: main has no manifest'):
            self.assertIn(text, joined)

    def test_superseded_by_a_withdrawal_is_refused_and_by_a_release_is_not(self):
        self.write_manifest('s', '1.0', release={'tag': 't', 'superseded_by': '1.1'})
        self.write_manifest('s', '1.1', release={'tag': 't', 'superseded_by': {'version': '1.2'}})
        self.write_manifest('s', '1.2', release={'tag': 't', 'superseded_by': None})
        site = self.site(('s', '1.0', 'd' * 64))
        self.assertEqual([], gate.rollback_problems(site, self.tmp))
        self.write_manifest('s', '1.2', release={'tag': 't', 'superseded_by': None, 'withdrawn': True})
        self.assertEqual(['s v1.0: superseded by v1.2, which is a withdrawal'], gate.rollback_problems(site, self.tmp))

    def test_check_dispatch_rollback_inputs(self):
        self.assertIsNone(gate.check_dispatch('', 'true', rollback_run_id='47726448910'))
        for bad in ('0', '12a', '../1', '1 2', '-1'):
            with self.subTest(bad=bad), self.assertRaises(gate.GateError):
                gate.check_dispatch('', 'true', rollback_run_id=bad)
        with self.assertRaisesRegex(gate.GateError, 'cannot use a fixture'):
            gate.check_dispatch('gate-edition', 'false', rollback_run_id='1')

    def source(self, run=None, artifacts=None):
        responses = {
            'repos/onConsensus/website/actions/runs/5': run if run is not None else {
                'path': '.github/workflows/deploy.yml', 'head_branch': 'main', 'event': 'schedule',
                'repository': {'full_name': 'onConsensus/website'},
                'head_repository': {'full_name': 'onConsensus/website'}},
            'repos/onConsensus/website/actions/runs/5/artifacts?per_page=100': {'artifacts': artifacts if artifacts
                                                                                 is not None else [
                {'name': 'github-pages', 'expired': False}, {'name': 'deploy-record-1', 'expired': False},
                {'name': 'reviewed-site-' + COMMIT, 'expired': False}]}}

        def run_gh(args):
            return Completed(0, json.dumps(responses[args[-1]]))
        return gate.GitHubSource('onConsensus/website', run=run_gh)

    def test_rollback_source_names_the_reviewed_site(self):
        self.assertEqual('reviewed-site-' + COMMIT, gate.rollback_source(self.source(), '5'))

    def test_rollback_source_refusals(self):
        good = self.source().execute(['gh', 'api', 'repos/onConsensus/website/actions/runs/5'])
        run = json.loads(good.stdout)
        cases = {
            'is not a run of': dict(run, path='.github/workflows/preview.yml'),
            'did not run on main': dict(run, head_branch='feature'),
            'head_repository is not': dict(run, head_repository={'full_name': 'someone/website'}),
        }
        for message, changed in cases.items():
            with self.subTest(message=message), self.assertRaisesRegex(gate.GateError, message):
                gate.rollback_source(self.source(run=changed), '5')
        with self.assertRaisesRegex(gate.GateError, 'kept no reviewed-site artifact'):
            gate.rollback_source(self.source(artifacts=[{'name': 'github-pages', 'expired': False}]), '5')
        with self.assertRaisesRegex(gate.GateError, 'has expired'):
            gate.rollback_source(self.source(artifacts=[{'name': 'reviewed-site-' + COMMIT, 'expired': True}]), '5')
        with self.assertRaisesRegex(gate.GateError, 'digits only'):
            gate.rollback_source(self.source(), '5; rm')

    def test_edition_change(self):
        site = self.site(('s', '1.0', 'd' * 64))
        same = json.dumps({'site_commit': 'other', 'editions': [{'study': 's', 'version': '1.0',
                                                                  'edition_digest': 'd' * 64}]}).encode()
        self.assertFalse(gate.edition_list_changed(site, 'https://example.invalid', get=lambda url: same))
        self.assertTrue(gate.edition_list_changed(site, 'https://example.invalid',
                                                  get=lambda url: b'{"editions": []}'))

        def unreachable(url):
            raise OSError('offline')
        self.assertTrue(gate.edition_list_changed(site, 'https://example.invalid', get=unreachable))

    def packed(self):
        """A site with its record, packed as upload-pages-artifact does it; returns (site, tar)."""
        site = self.tmp / 'known-good'
        for name in (*gate.HIDDEN_FILES, 'index.html'):
            (site / name).parent.mkdir(parents=True, exist_ok=True)
            (site / name).write_text(name)
        gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        gate.build_record(site, COMMIT, '1', CLOCK, self.tmp / 'nodata', self.tmp / 'record')
        tar = self.tmp / 'artifact.tar'
        subprocess.run(['tar', '--dereference', '--hard-dereference', '--directory', str(site), '-cf', str(tar),
                        '--exclude=.git', '--exclude=.github', '.'], check=True)
        return site, tar

    def test_hidden_files_survive_packaging_and_no_others_are_allowed(self):
        site, tar = self.packed()
        gate.unpack(tar, self.tmp / 'out')
        self.assertEqual(sorted(gate.HIDDEN_FILES), gate.check_hidden_files(self.tmp / 'out'))
        self.assertEqual(sorted(gate.HIDDEN_FILES), gate.check_hidden_files(site))
        gate.verify_site(self.tmp / 'out', self.tmp / 'record')
        for extra in ('.env', '.git/config', 'feed/.draft/a.html'):
            with self.subTest(extra):
                (site / extra).parent.mkdir(parents=True, exist_ok=True)
                (site / extra).write_text('x')
                with self.assertRaisesRegex(gate.GateError, re.escape(extra) + ': not an allowed hidden path'):
                    gate.check_hidden_files(site)
                (site / extra).unlink()
        (site / gate.HIDDEN_FILES[1]).unlink()
        with self.assertRaisesRegex(gate.GateError, 'policy: missing'):
            gate.check_hidden_files(site)
        with self.assertRaisesRegex(gate.GateError, 'no site directory'):
            gate.check_hidden_files(self.tmp / 'nowhere')

    def test_hidden_files_are_checked_before_packaging_and_after_unpacking(self):
        build, verify = jobs(WORKFLOW.read_text())['build'], jobs(WORKFLOW.read_text())['verify']
        preview = jobs((ROOT / '.github/workflows/preview.yml').read_text())['build']
        for text, check, later in ((build, 'hidden-files --site _site', 'name: Upload a rehearsal site'),
                                   (preview, 'hidden-files --site _site', 'name: Upload site artifact'),
                                   (verify, 'hidden-files --site "$RUNNER_TEMP/site"', 'name: Assert embargo gating')):
            self.assertLess(text.index(check), text.index(later))
        self.assertLess(verify.index('edition_gate.py unpack'), verify.index('hidden-files'))

    def test_every_pages_artifact_keeps_hidden_files(self):
        # From v4 on upload-pages-artifact leaves out .well-known/ unless told otherwise.
        steps = WORKFLOW.read_text().split('uses: actions/upload-pages-artifact@')[1:]
        self.assertEqual(2, len(steps))
        for step in steps:
            self.assertIn('          include-hidden-files: true\n', step.split('\n\n', 1)[0])

    def test_tampered_artifact_is_refused_by_the_record(self):
        site = self.tmp / 'reviewed'
        (site / 'feed').mkdir(parents=True)
        (site / 'feed/a.html').write_text('approved')
        gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        gate.build_record(site, COMMIT, '1', CLOCK, self.tmp / 'nodata', self.tmp / 'record')
        gate.verify_site(site, self.tmp / 'record')
        (site / 'feed/a.html').write_text('changed after review')
        with self.assertRaisesRegex(gate.GateError, 'bytes differ'):
            gate.verify_site(site, self.tmp / 'record')


class EmbargoOverrideTests(Folder):
    def assert_embargo(self, site, clock, data, source_root=None):
        environment = {**os.environ, 'EMBARGO_NOW': clock, 'EMBARGO_DATA_DIR': str(data)}
        if source_root is not None:
            environment['EMBARGO_SOURCE_ROOT'] = str(source_root)
        return subprocess.run(['ruby', str(ROOT / 'scripts/assert_embargo.rb'), str(site)], env=environment,
                              capture_output=True, text=True)

    CORRECTIONS = '<rss version="2.0"><channel>{}</channel></rss>'

    def sealed_site(self, body, corrections='', head=''):
        surfaces = {'atom.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                    'feed.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                    'feed.json': '{"items": []}', 'search.json': '[]',
                    'corrections/feed.xml': self.CORRECTIONS.format(corrections)}
        page = ('<article class="article--embargoed"><aside class="embargo-seal"></aside></article>'
                if not body else '<div class="article__body">body</div>')
        return self.site({**surfaces, 'feed/sealed.html': head + page})

    def source(self, front):
        root = self.tmp / 'source'
        (root / '_posts').mkdir(parents=True, exist_ok=True)
        (root / '_posts/2026-04-30-sealed.md').write_text(
            f'---\ntitle: Sealed\n{front}---\n\nThe four operators agreed to hold the disclosure until the '
            'window closed.\n')
        return root

    @unittest.skipUnless(shutil.which('ruby'), 'ruby is not installed')
    def test_a_sealed_posts_correction_in_the_corrections_feed_fails(self):
        item = '<item><guid isPermaLink="false">https://example.invalid/feed/sealed#correction-20261206-0</guid></item>'
        outcome = self.assert_embargo(self.sealed_site(body=False, corrections=item), '2026-12-15T13:59:59Z',
                                      self.data())
        self.assertEqual(1, outcome.returncode, outcome.stdout + outcome.stderr)
        self.assertIn('embargoed entry appears in corrections/feed.xml', outcome.stderr)

    @unittest.skipUnless(shutil.which('ruby'), 'ruby is not installed')
    def test_seal_page_metadata_from_the_body_fails(self):
        head = ('<meta name="description" content="The four operators agreed to hold the disclosure until the '
                'window closed.">')
        outcome = self.assert_embargo(self.sealed_site(body=False, head=head), '2026-12-15T13:59:59Z', self.data(),
                                      self.source(''))
        self.assertEqual(1, outcome.returncode, outcome.stdout + outcome.stderr)
        self.assertIn('sets no excerpt: or description:', outcome.stderr)
        self.assertIn('page metadata repeats the sealed body', outcome.stderr)

    @unittest.skipUnless(shutil.which('ruby'), 'ruby is not installed')
    def test_seal_page_metadata_from_the_excerpt_passes(self):
        head = '<meta property="og:description" content="An embargoed editorial commitment.">'
        outcome = self.assert_embargo(self.sealed_site(body=False, head=head), '2026-12-15T13:59:59Z', self.data(),
                                      self.source('excerpt: An embargoed editorial commitment.\n'))
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)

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


def tiny_pdf(lines):
    """A one-page PDF that pdftotext reads back as `lines`."""
    def escape(text):
        return text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    content = 'BT /F1 9 Tf 40 750 Td 12 TL ' + ' '.join(f'({escape(line)}) Tj T*' for line in lines) + ' ET'
    objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R '
               '/Resources << /Font << /F1 5 0 R >> >> >>',
               f'<< /Length {len(content)} >>\nstream\n{content}\nendstream',
               '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, offsets = bytearray(b'%PDF-1.4\n'), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f'{number} 0 obj\n{body}\nendobj\n'.encode()
    start = len(out)
    out += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    out += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets)
    out += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    return bytes(out)


def tiny_epub(chapters):
    """An EPUB-shaped ZIP: stored mimetype, deflated chapters."""
    import zipfile
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('mimetype', 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
        for index, body in enumerate(chapters, 1):
            archive.writestr(f'OEBPS/ch-{index:02d}.xhtml', f'<html><body>{body}</body></html>',
                             compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


class DownloadTextTests(Folder):
    """assert_embargo.rb --downloads (#282): withheld prose stays out of PDFs, EPUBs and HTML editions."""

    SEALED = 'The four operators agreed to hold the disclosure until the window closed.'
    SIGNED = 'Each operator signed the same statement before the sealed commit was made.'
    OTHER = 'An unrelated article about light clients and data availability sampling.'
    RESEARCH = 'The withheld study measured proving latency across three independent markets.'
    BEFORE, AFTER = '2026-12-15T13:59:59Z', '2026-12-15T14:00:00Z'

    def setUp(self):
        super().setUp()
        if not shutil.which('ruby'):
            self.skipTest('ruby is not installed')
        if not shutil.which('pdftotext'):
            if REQUIRE_JEKYLL:
                self.fail('pdftotext is required (PUBLICATION_GATE_REQUIRE_JEKYLL=1)')
            self.skipTest('pdftotext is not installed')
        self.data_dir, self.source_root = self.data(), self.source()

    def source(self):
        root = self.tmp / 'source'
        (root / '_posts').mkdir(parents=True)
        (root / '_lists').mkdir()
        (root / '_posts/2026-04-30-sealed.md').write_text(
            f'---\ntitle: Sealed\ndate: 2026-04-30 09:00:00 +0000\nexcerpt: An embargoed commitment.\n---\n\n'
            f'{self.SEALED}\n\n{self.SIGNED}\n')
        (root / '_posts/2026-03-01-research.md').write_text(f'---\ntitle: Research\n---\n\n{self.RESEARCH}\n')
        (root / '_lists/x.md').write_text('---\nslug: x\nentries:\n  - slug: sealed\n---\n')
        return root

    def sealed_site(self, lifted=False, seal_text='', **downloads):
        page = (f'<div class="article__body"><p>{self.SEALED}</p></div>' if lifted else
                f'<article class="article--embargoed"><aside class="embargo-seal">{seal_text}</aside></article>')
        search = '[{"url": "/feed/sealed"}]' if lifted else '[]'
        files = {'atom.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                 'feed.xml': '<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
                 'feed.json': '{"items": []}', 'search.json': search,
                 'corrections/feed.xml': '<rss version="2.0"><channel></channel></rss>',
                 'feed/sealed.html': page,
                 'print/2026-04/index.html': f'<p>{self.OTHER}</p>',
                 'print/2026-04.pdf': tiny_pdf([self.OTHER]),
                 'lists/x/bundle/index.html': f'<p>{self.OTHER}</p>',
                 'lists/x.pdf': tiny_pdf([self.OTHER]),
                 'lists/x.epub': tiny_epub([f'<p>{self.OTHER}</p>'])}
        files.update(downloads)
        return self.site(files)

    def check(self, site, clock, *options):
        environment = {**os.environ, 'EMBARGO_NOW': clock, 'EMBARGO_DATA_DIR': str(self.data_dir),
                       'EMBARGO_SOURCE_ROOT': str(self.source_root), 'LC_ALL': 'C.UTF-8'}
        return subprocess.run(['ruby', str(ROOT / 'scripts/assert_embargo.rb'), *options, str(site)],
                              env=environment, capture_output=True, text=True)

    def assertFails(self, outcome, *messages):
        self.assertEqual(1, outcome.returncode, outcome.stdout + outcome.stderr)
        for message in messages:
            self.assertIn(message, outcome.stderr)

    def test_clean_downloads_pass_while_sealed(self):
        outcome = self.check(self.sealed_site(), self.BEFORE, '--downloads')
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)
        self.assertIn('1 withheld and 0 lifted posts checked in 5 downloads', outcome.stdout)

    def test_sealed_text_in_a_pdf_fails_and_passed_without_the_option(self):
        site = self.sealed_site(**{'print/2026-04.pdf': tiny_pdf([self.OTHER, self.SEALED[:30], self.SEALED[30:]])})
        self.assertFails(self.check(site, self.BEFORE, '--downloads'), '[sealed] sealed text appears in print/2026-04.pdf')
        self.assertEqual(0, self.check(site, self.BEFORE).returncode, 'the page checks alone do not read downloads')

    def test_sealed_text_in_an_epub_chapter_fails(self):
        site = self.sealed_site(**{'lists/x.epub': tiny_epub([f'<p>{self.OTHER}</p>', f'<p>{self.SIGNED}</p>'])})
        self.assertFails(self.check(site, self.BEFORE, '--downloads'), 'sealed text appears in lists/x.epub')

    def test_sealed_text_in_an_html_edition_fails_through_markup(self):
        marked = self.SIGNED.replace('signed', '<em>signed</em>').replace('sealed commit', 'sealed&#x20;commit')
        site = self.sealed_site(**{'lists/x/bundle/index.html': f'<p>{marked}</p>'})
        self.assertFails(self.check(site, self.BEFORE, '--downloads'), 'sealed text appears in lists/x/bundle/index.html')

    def test_a_sentence_the_seal_page_shows_is_public(self):
        site = self.sealed_site(seal_text=self.SEALED, **{'lists/x.pdf': tiny_pdf([self.SEALED])})
        outcome = self.check(site, self.BEFORE, '--downloads')
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)

    def test_a_body_the_seal_page_shows_entirely_leaves_nothing_to_check(self):
        site = self.sealed_site(seal_text=self.SEALED + ' ' + self.SIGNED)
        self.assertFails(self.check(site, self.BEFORE, '--downloads'), 'has no sentence of eight words or more')

    def test_lifted_post_must_be_in_its_month_and_list_editions(self):
        present = {'print/2026-04/index.html': f'<p>{self.SEALED}</p><p>{self.SIGNED}</p>',
                   'print/2026-04.pdf': tiny_pdf([self.SEALED, self.SIGNED]),
                   'lists/x/bundle/index.html': f'<p>{self.SEALED}</p><p>{self.SIGNED}</p>',
                   'lists/x.pdf': tiny_pdf([self.SEALED, self.SIGNED]),
                   'lists/x.epub': tiny_epub([f'<p>{self.SEALED}</p><p>{self.SIGNED}</p>'])}
        outcome = self.check(self.sealed_site(lifted=True, **present), self.AFTER, '--downloads')
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)
        self.assertIn('0 withheld and 1 lifted posts', outcome.stdout)
        stale = {**present, 'print/2026-04.pdf': tiny_pdf([self.OTHER]), 'lists/x.epub': tiny_epub(['<p>old</p>'])}
        self.assertFails(self.check(self.sealed_site(lifted=True, **stale), self.AFTER, '--downloads'),
                         'lifted post missing from print/2026-04.pdf (0 of 2 sentences found)',
                         'lifted post missing from lists/x.epub')

    def test_a_rollback_may_keep_a_lifted_post_sealed(self):
        option = '--allow-lifted-seal'
        site = self.sealed_site()
        self.assertFails(self.check(site, self.AFTER, '--downloads'), 'embargo seal still rendered post-lift',
                         'lifted entry missing from search.json', 'lifted post missing from print/2026-04.pdf')
        outcome = self.check(site, self.AFTER, '--downloads', option)
        self.assertEqual(0, outcome.returncode, outcome.stdout + outcome.stderr)
        self.assertIn('lifted, but still sealed on this site: sealed', outcome.stdout)

    def test_the_rollback_option_leaves_an_active_embargo_as_strict(self):
        option = '--allow-lifted-seal'
        leaks = {'article body': ({'feed/sealed.html': '<div class="article__body"></div>'},
                                  'body div leaked despite active embargo'),
                 'download': ({'lists/x.pdf': tiny_pdf([self.SEALED])}, 'sealed text appears in lists/x.pdf'),
                 'search': ({'search.json': '[{"url": "/feed/sealed"}]'}, 'embargoed entry appears in search.json')}
        for name, (files, message) in leaks.items():
            with self.subTest(name):
                self.assertFails(self.check(self.sealed_site(**files), self.BEFORE, '--downloads', option), message)

    def test_the_rollback_option_needs_a_whole_seal_page(self):
        option = '--allow-lifted-seal'
        pages = {'neither body nor seal': '<article></article>',
                 'seal and body': '<article class="article--embargoed"><aside class="embargo-seal"></aside>'
                                  '<div class="article__body"></div></article>'}
        for name, page in pages.items():
            with self.subTest(name):
                site = self.sealed_site(**{'feed/sealed.html': page})
                self.assertFails(self.check(site, self.AFTER, '--downloads', option), '[sealed] ')

    def test_lifted_post_needs_a_month_edition(self):
        site = self.sealed_site(lifted=True)
        (site / 'print/2026-04/index.html').unlink()
        self.assertFails(self.check(site, self.AFTER, '--downloads'), 'no month edition')

    def test_gate_withheld_text_in_a_download_fails(self):
        state = self.tmp / 'state.json'
        state.write_text(json.dumps({'withheld': ['research']}))
        clean = self.check(self.sealed_site(), self.BEFORE, '--downloads', '--gate-state', str(state))
        self.assertEqual(0, clean.returncode, clean.stdout + clean.stderr)
        site = self.sealed_site(**{'lists/x.pdf': tiny_pdf([self.RESEARCH])})
        self.assertFails(self.check(site, self.BEFORE, '--downloads', '--gate-state', str(state)),
                         '[research] withheld text appears in lists/x.pdf')

    def test_gate_withheld_post_without_a_source_fails(self):
        state = self.tmp / 'state.json'
        state.write_text(json.dumps({'withheld': ['gone']}))
        self.assertFails(self.check(self.sealed_site(), self.BEFORE, '--downloads', '--gate-state', str(state)),
                         "[gone] withheld post's source not found")

    def test_unreadable_downloads_fail(self):
        site = self.sealed_site(**{'print/2026-04.pdf': b'%PDF-1.4 truncated', 'lists/x.epub': b'not a zip'})
        self.assertFails(self.check(site, self.BEFORE, '--downloads'),
                         'cannot read print/2026-04.pdf', 'cannot read lists/x.epub')

    def test_gate_state_needs_the_downloads_option(self):
        self.assertFails(self.check(self.sealed_site(), self.BEFORE, '--gate-state', 'state.json'),
                         'only read with --downloads')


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


sys.path.insert(0, str(ROOT / 'tests/_research_editions/fixtures'))
_TEMPLATE = {}


def gate_template():
    """Build the released fixture once; each test copies it."""
    if 'built' not in _TEMPLATE:
        import build_gate_fixture
        temporary = tempfile.TemporaryDirectory()
        _TEMPLATE['temporary'] = temporary
        _TEMPLATE['module'] = build_gate_fixture
        _TEMPLATE['built'] = build_gate_fixture.build(Path(temporary.name))
    return _TEMPLATE['built'], _TEMPLATE['module']


def tearDownModule():
    if 'temporary' in _TEMPLATE:
        _TEMPLATE['temporary'].cleanup()


class RevisionFixtureTests(Folder):
    """R10 of B15 (#127): a released v1.1 correction or withdrawal over the released v1.0."""

    def test_each_revision_passes_the_enforced_gate_and_links_both_versions(self):
        gate_template()
        import build_gate_fixture as fixture
        manifest_path = f'methodology/editions/{fixture.STUDY}/v%s/edition.json'
        for kind, front_matter in (('correction', '\ncorrections:\n'), ('withdrawal', '\nretracted:\n')):
            with self.subTest(kind):
                built = fixture.build(self.tmp / kind, revision=kind)
                root, source = built['root'], gate.LocalSource(built['source'])
                old, new = (json.loads((root / (manifest_path % v)).read_text()) for v in ('1.0', '1.1'))
                self.assertEqual({'version': '1.0', 'edition_digest': old['edition_digest'], 'kind': kind,
                                  'notice': fixture.NOTICES[kind]}, new['edition']['supersedes'])
                self.assertEqual({'version': '1.1', 'edition_digest': new['edition_digest']},
                                 old['release']['superseded_by'])
                report = gate.gate(root, source)
                self.assertEqual([('1.0', 'pass', False), ('1.1', 'pass', True)],
                                 [(r['version'], r['verdict'], r['current']) for r in report['rows'] if 'version' in r])
                state = gate.enforce(root, report, log=lambda *_: None)
                self.assertIn(front_matter, (root / fixture.POST).read_text())
                entry = gate.appendix_entries(root, report, state)[fixture.STUDY]
                self.assertEqual([('1.0', None, '1.1'), ('1.1', '1.0', None)],
                                 [(v['version'], v['supersedes'], v['superseded_by']) for v in entry['versions']])

    def test_the_dispatch_accepts_each_revision_fixture(self):
        for name in ('gate-correction', 'gate-withdrawal'):
            workspace, source = self.tmp / name, self.tmp / f'{name}-source'
            for folder in ('_posts', 'methodology/evidence', 'methodology/editions'):
                (workspace / folder).mkdir(parents=True)
            apply = gate.check_dispatch(name, 'false', ROOT)
            subprocess.run([sys.executable, str(apply), str(workspace), str(source)], check=True, capture_output=True)
            self.assertEqual(['v1.0', 'v1.1'], sorted(p.name for p in workspace.glob('methodology/editions/*/v*')))
            self.assertEqual(2, len(list((source / 'releases').iterdir())))
            with self.assertRaisesRegex(gate.GateError, 'publish: false'):
                gate.check_dispatch(name, 'true', ROOT)


class GateTests(Folder):
    """B10: report mode classifies posts and checks the chain for each released edition."""

    def setUp(self):
        super().setUp()
        built, self.module = gate_template()
        self.root = self.tmp / 'repo'
        self.source = self.tmp / 'source'
        shutil.copytree(built['root'], self.root, symlinks=True)
        shutil.copytree(built['source'], self.source)
        self.study = self.module.STUDY
        self.folder = self.root / f'methodology/editions/{self.study}/v{self.module.VERSION}'
        self.tag_file = self.source / 'releases' / (self.module.TAG.replace('/', '__') + '.json')

    def report(self, served=None, allow_mutable=False):
        return gate.gate(self.root, gate.LocalSource(self.source), served, allow_mutable)

    def row(self, report, subject):
        return next(row for row in report['rows'] if row['subject'].startswith(subject))

    def verdict(self, **options):
        report = self.report(**options)
        row = self.row(report, self.study if report['editions'] else '_posts/')
        return row['verdict'], ' '.join(row['detail'])

    def manifest(self):
        return json.loads((self.folder / 'edition.json').read_text())

    def write_manifest(self, manifest, digest=True):
        if digest:
            manifest['edition_digest'] = gate.release_tools().edition_digest(manifest)
        (self.folder / 'edition.json').write_text(gate.pretty(manifest))

    def edit_json(self, path, change):
        value = json.loads(Path(path).read_text())
        change(value)
        Path(path).write_text(gate.pretty(value))

    def package(self):
        return self.root / self.manifest()['edition']['source']['package']

    def assert_fails(self, needle, **options):
        verdict, detail = self.verdict(**options)
        self.assertEqual('would fail', verdict, detail)
        self.assertIn(needle, detail)

    # Positive cases

    def test_real_site_has_no_editions_and_the_folding_essay_is_not_one(self):
        report = gate.gate(ROOT, gate.LocalSource(self.tmp / 'empty'), None)
        self.assertEqual(len(list((ROOT / '_posts').glob('*.md'))), report['posts'])
        self.assertEqual((0, 0, 0), (report['editions'], report['counts']['would fail'],
                                     report['counts']['would withhold']))
        folding = self.row(report, '_posts/2026-04-01-folding-schemes-without-romance.md')
        self.assertEqual('not a research edition', folding['verdict'])
        self.assertTrue((ROOT / 'methodology/folding-schemes-without-romance').is_dir())

    def test_approved_fixture_passes_every_link(self):
        report = self.report()
        self.assertEqual((1, 1, 1), (report['posts'], report['editions'], report['counts']['pass']))
        verdict, detail = self.verdict()
        self.assertEqual('pass', verdict, detail)
        self.assertIn('new to the site: checks 5-7 ran', detail)

    def test_edition_already_served_skips_checks_5_to_7(self):
        (self.source / 'attestations.json').unlink()
        verdict, detail = self.verdict(served={self.manifest()['edition_digest']})
        self.assertEqual('pass', verdict, detail)
        self.assertNotIn('checks 5-7', detail)

    def test_unrelated_essay_and_rolling_index_change_nothing(self):
        (self.root / '_posts/2026-12-02-an-essay.md').write_text('---\ntitle: Essay\n---\nText.\n')
        (self.root / '_data/experiment_evidence.json').write_text(json.dumps(
            {self.study: {'package': 'methodology/evidence/' + 'f' * 40}}))
        report = self.report()
        self.assertEqual('pass', self.row(report, self.study)['verdict'])
        self.assertEqual('not a research edition', self.row(report, '_posts/2026-12-02-an-essay.md')['verdict'])

    def test_main_ahead_passes_and_says_it_would_restore(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nA correction under review.\n')
        verdict, detail = self.verdict()
        self.assertEqual('pass', verdict, detail)
        self.assertIn('main is ahead', detail)

    def test_mutable_release_passes_only_with_allow_mutable(self):
        self.edit_json(self.tag_file, lambda record: record.update(immutable=False))
        self.assert_fails('is not immutable')
        self.assertEqual('pass', self.verdict(allow_mutable=True)[0])

    def test_a11b_verify_runs_when_it_is_on_main(self):
        script = self.root / 'scripts/experiment_edition.py'
        script.parent.mkdir(exist_ok=True)
        script.write_text('import sys\nsys.exit(0)\n')
        self.assertIn('experiment_edition.py verify ran', self.verdict()[1])
        script.write_text('import sys\nprint("frozen section changed", file=sys.stderr)\nsys.exit(1)\n')
        self.assert_fails('experiment_edition.py verify: frozen section changed')

    # Negative cases: "would fail"

    def test_missing_receipt(self):
        (self.package() / 'receipt.json').unlink()
        self.assert_fails('package')

    def test_no_package(self):
        shutil.rmtree(self.package())
        self.assert_fails('absent')

    def test_package_file_with_a_flipped_byte(self):
        target = next(p for p in sorted((self.package() / 'inputs').rglob('*')) if p.is_file())
        raw = bytearray(target.read_bytes())
        raw[0] ^= 1
        target.write_bytes(bytes(raw))
        self.assert_fails('package')

    def test_failed_control(self):
        receipt = self.package() / 'receipt.json'
        self.edit_json(receipt, lambda r: r['results'][0]['controls'].update(
            {next(iter(r['results'][0]['controls'])): False}))
        self.assert_fails('package')

    def test_article_digest_differs_from_the_manifest(self):
        manifest = self.manifest()
        manifest['edition']['article']['sha256'] = '0' * 64
        self.write_manifest(manifest)
        self.assert_fails('article.sha256 is not the package copy')

    def test_hand_edited_digest_is_caught(self):
        manifest = self.manifest()
        manifest['edition']['analysis']['controls_passed'] -= 1
        self.write_manifest(manifest, digest=False)
        self.assert_fails('edition_digest')

    def test_release_is_a_draft(self):
        self.edit_json(self.tag_file, lambda record: record.update(draft=True))
        self.assert_fails('is a draft')

    def test_no_release(self):
        self.tag_file.unlink()
        self.assert_fails('no release for')

    def test_asset_digest_differs(self):
        name = self.manifest()['release']['asset']['name']
        self.edit_json(self.tag_file, lambda record: record['assets'].update({name: '1' * 64}))
        self.assert_fails(f'asset {name} digest')

    def test_committed_approval_differs_from_the_released_asset(self):
        self.edit_json(self.folder / 'release/approval.json', lambda a: a.update(comment='edited'))
        self.assert_fails('asset approval.json differs')

    def test_approver_is_an_author(self):
        manifest = self.manifest()
        manifest['release']['editorial_approval']['approver'] = 'rehearsal-author'
        self.write_manifest(manifest)

        def change(approval):
            approval['approver'] = 'rehearsal-author'
        self.edit_json(self.folder / 'release/approval.json', change)
        approval_digest = gate.sha256((self.folder / 'release/approval.json').read_bytes())
        self.edit_json(self.tag_file, lambda record: record['assets'].update({'approval.json': approval_digest}))
        self.assert_fails('is an author of the article')

    def approve_as(self, approver, **basis):
        manifest = self.manifest()
        manifest['release']['editorial_approval'].update(approver=approver, **basis)
        self.write_manifest(manifest)

        def change(approval):
            approval.update(approver=approver, **basis)
        self.edit_json(self.folder / 'release/approval.json', change)
        approval_digest = gate.sha256((self.folder / 'release/approval.json').read_bytes())
        self.edit_json(self.tag_file, lambda record: record['assets'].update({'approval.json': approval_digest}))
        # The stand-in attestation and the run's approvals follow the new approval.json.
        attestations = self.source / 'attestations.json'
        if attestations.is_file():
            self.edit_json(attestations, lambda found: found.update({approval_digest: next(iter(found.values()))}))
        for record in (self.source / 'runs').glob('*.json'):
            self.edit_json(record, lambda run: [a['user'].update(login=approver) for a in run.get('approvals', [])])

    def name_owner(self, owner, second_editors=()):
        # The fixture's history recorded its release before people.json named an owner. These tests start a
        # history of their own (commit_root) or none: without history the gate reads the working tree.
        if not getattr(self, 'own_history', False):
            shutil.rmtree(self.root / '.git', ignore_errors=True)
        people = self.root / '.github/research-desk/people.json'
        people.parent.mkdir(parents=True, exist_ok=True)
        people.write_text(json.dumps({'schema_version': 1, 'owner': owner, 'second_editors': list(second_editors),
                                      'authors': {}}))

    # Owner decision on #127: the owner may approve their own article while no second editor exists, and the
    # record says so.
    OWNER = {'independent': False, 'disclosure': 'approved by the author as owner; no independent approver'}

    REVIEW = {'independent': False, 'disclosure': 'reviewed by the author as owner; no independent reviewer'}

    def review_as(self, reviewer, **basis):
        manifest = self.manifest()
        manifest['release']['methods_review'].update(reviewer=reviewer, **basis)
        self.write_manifest(manifest)

    def test_the_owner_as_methods_reviewer_passes_when_recorded(self):
        self.name_owner('rehearsal-author')
        self.review_as('rehearsal-author', **self.REVIEW)
        self.assertEqual('pass', self.verdict()[0], self.verdict()[1])

    def test_the_owner_as_methods_reviewer_without_the_disclosure_fails(self):
        self.name_owner('rehearsal-author')
        self.review_as('rehearsal-author')
        self.assert_fails('reviewer rehearsal-author is an author of the article')

    def test_an_author_reviewer_who_is_not_the_owner_fails(self):
        self.name_owner('someone-else')
        self.review_as('rehearsal-author', **self.REVIEW)
        self.assert_fails('reviewer rehearsal-author is an author and not the owner someone-else')

    def test_the_owner_as_reviewer_with_a_second_editor_listed_fails(self):
        self.name_owner('rehearsal-author', ['second-editor'])
        self.review_as('rehearsal-author', **self.REVIEW)
        self.assert_fails('reviewer rehearsal-author is an author, and a second editor exists')

    def test_the_owner_approving_their_own_article_passes_when_recorded(self):
        self.name_owner('rehearsal-author')
        self.approve_as('rehearsal-author', **self.OWNER)
        self.assertEqual('pass', self.verdict()[0], self.verdict()[1])

    def test_the_owner_approving_without_the_disclosure_fails(self):
        self.name_owner('rehearsal-author')
        self.approve_as('rehearsal-author')
        self.assert_fails('is an author of the article')

    def test_an_author_who_is_not_the_owner_fails_even_when_recorded(self):
        self.name_owner('someone-else')
        self.approve_as('rehearsal-author', **self.OWNER)
        self.assert_fails('not the owner someone-else')

    def test_the_owner_exception_ends_with_a_second_editor(self):
        self.name_owner('rehearsal-author', ['second-editor'])
        self.approve_as('rehearsal-author', **self.OWNER)
        self.assert_fails('a second editor exists')

    def test_the_owner_exception_needs_people_json(self):
        self.approve_as('rehearsal-author', **self.OWNER)
        self.assert_fails('not the owner')

    def commit_root(self, message):
        environment = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
                       'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid'}
        for args in (['init', '-q', '-b', 'main'], ['add', '-A'], ['-c', 'commit.gpgsign=false', 'commit', '-qm', message]):
            subprocess.run(['git', *args], cwd=self.root, check=True, env=environment, capture_output=True)
        self.own_history = True

    def test_a_second_editor_named_after_the_release_voids_nothing(self):
        self.name_owner('rehearsal-author')
        self.approve_as('rehearsal-author', **self.OWNER)
        self.commit_root('release recorded while no second editor exists')
        self.name_owner('rehearsal-author', ['second-editor'])
        self.commit_root('name the second editor')
        self.assertEqual('pass', self.verdict()[0], self.verdict()[1])

    def test_people_json_is_read_as_it_stood_at_the_release(self):
        self.name_owner('rehearsal-author', ['second-editor'])
        self.approve_as('rehearsal-author', **self.OWNER)
        self.commit_root('release recorded although a second editor exists')
        self.name_owner('rehearsal-author')
        self.assert_fails('a second editor exists')

    def test_approval_and_release_section_disagree_on_independence(self):
        manifest = self.manifest()
        manifest['release']['editorial_approval'].update(self.OWNER)
        self.write_manifest(manifest)
        self.assert_fails('disagree on whether the approval is independent')

    def test_release_section_edited_by_hand(self):
        manifest = self.manifest()
        manifest['release']['editorial_approval']['approver'] = 'someone-else'
        self.write_manifest(manifest)
        self.assert_fails('disagree on approver or authors')

    def test_attestation_missing_for_a_new_edition(self):
        (self.source / 'attestations.json').unlink()
        self.assert_fails('no attestation')

    def test_attestation_from_another_workflow(self):
        self.edit_json(self.source / 'attestations.json', lambda a: [v.update(
            signer_workflow='onConsensus/website/.github/workflows/other.yml') for v in a.values()])
        self.assert_fails('no attestation')

    def test_run_is_not_an_approved_release_dispatch(self):
        run = self.source / 'runs' / f'{self.module.RUN_ID}.json'
        self.edit_json(run, lambda r: r['run'].update(event='push'))
        self.assert_fails('is not a workflow_dispatch')
        self.edit_json(run, lambda r: (r['run'].update(event='workflow_dispatch'), r.update(approvals=[])))
        self.assert_fails('has no research-editorial approval')

    def test_gh_release_verify_fails(self):
        self.edit_json(self.tag_file, lambda record: record.update(verified=False))
        self.assert_fails('gh release verify failed')

    def test_swapped_slug(self):
        manifest = self.manifest()
        manifest['edition']['article']['slug'] = 'experiment-council-handover'
        self.write_manifest(manifest)
        self.assert_fails('is not the article of')

    def test_released_edition_without_a_post_file(self):
        (self.root / self.module.POST).unlink()
        self.assert_fails('0 post files')

    # Negative cases: "would withhold"

    def assert_withheld(self):
        (self.root / 'feed').mkdir(exist_ok=True)
        (self.root / f'feed/{self.study}.bib').write_text('@misc{}\n')
        (self.root / f'audio').mkdir(exist_ok=True)
        (self.root / f'audio/{self.study}.mp3').write_bytes(b'ID3')
        (self.root / '_data/audio.yml').write_text(f'{self.study}:\n  url: "/audio/{self.study}.mp3"\n')
        report = self.report()
        row = self.row(report, self.module.POST)
        self.assertEqual((0, 'would withhold'), (report['editions'], row['verdict']))
        detail = ' '.join(row['detail'])
        for path in (f'feed/{self.study}.bib', f'audio/{self.study}.mp3', f'_data/audio.yml (entry {self.study})'):
            self.assertIn(f'would remove {path}', detail)
        self.assertNotIn('would remove methodology/', detail)

    def test_research_post_without_a_release_is_withheld(self):
        manifest = self.manifest()
        manifest['release'] = None
        self.write_manifest(manifest)
        self.assert_withheld()

    def test_rehearsal_edition_is_withheld(self):
        manifest = self.manifest()
        manifest['edition']['rehearsal'] = True
        self.write_manifest(manifest)
        self.assert_withheld()

    def test_research_post_with_no_manifest_is_withheld(self):
        shutil.rmtree(self.root / 'methodology/editions')
        self.assert_withheld()

    # Report mode

    def test_report_mode_prints_a_summary_and_never_fails(self):
        (self.package() / 'receipt.json').unlink()
        summary = self.tmp / 'summary.md'
        code = gate.main(['gate', '--mode', 'report', '--root', str(self.root), '--source', str(self.source),
                          '--served-url', 'none', '--summary', str(summary)])
        self.assertEqual(0, code)
        self.assertIn('| would fail |', summary.read_text())
        self.assertEqual(0, gate.main(['gate', '--mode', 'report', '--root', str(self.root),
                                       '--repository', 'not a repository', '--served-url', 'none']))

    def test_report_mode_changes_nothing(self):
        before = gate.site_files(self.root)
        gate.main(['gate', '--mode', 'report', '--root', str(self.root), '--source', str(self.source),
                   '--served-url', 'none'])
        self.assertEqual(before, gate.site_files(self.root))


class Completed:
    def __init__(self, returncode=0, stdout='', stderr=''):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class GitHubSourceTests(unittest.TestCase):
    def test_release_digests_and_immutability_are_read(self):
        body = json.dumps({'draft': False, 'immutable': True, 'assets': [
            {'name': 'a.tar', 'digest': 'sha256:' + 'a' * 64}, {'name': 'old', 'digest': None}]})
        source = gate.GitHubSource('o/r', run=lambda args: Completed(stdout=body))
        self.assertEqual({'draft': False, 'immutable': True, 'assets': {'a.tar': 'a' * 64, 'old': None}},
                         source.release('edition/x/v1.0'))

    def test_missing_release_is_none_and_errors_retry_three_times(self):
        self.assertIsNone(gate.GitHubSource('o/r', run=lambda args: Completed(1, stderr='HTTP 404')).release('t'))
        calls, pauses = [], []
        source = gate.GitHubSource('o/r', run=lambda args: calls.append(args) or Completed(1, stderr='HTTP 502'),
                                   sleep=pauses.append)
        with self.assertRaisesRegex(gate.GateError, 'failed three times'):
            source.release('t')
        self.assertEqual((3, [2, 4]), (len(calls), pauses))

    def test_attestation_is_verified_against_the_release_workflow_on_main(self):
        seen = []
        source = gate.GitHubSource('o/r', run=lambda args: seen.append(args) or Completed())
        identity = source.attestation('approval.json')
        self.assertEqual('refs/heads/main', identity['source_ref'])
        self.assertIn('o/r/.github/workflows/research-release.yml', seen[0])
        self.assertIsNone(gate.GitHubSource('o/r', run=lambda args: Completed(1)).attestation('approval.json'))


class GateWorkflowTests(unittest.TestCase):
    def test_build_enforces_the_gate_before_any_generator_or_jekyll_step(self):
        build = jobs(WORKFLOW.read_text())['build']
        steps = build.split('\n      - name: ')
        self.assertTrue(steps[1].startswith('Checkout the tip of main'), steps[1][:40])
        self.assertTrue(steps[2].startswith('Check the dispatch inputs and apply a rehearsal fixture'), steps[2][:60])
        self.assertTrue(steps[3].startswith('Edition gate (enforced)'), steps[3][:40])
        self.assertIn('edition_gate.py gate --mode enforce --source "$EDITION_SOURCE"', steps[3])
        self.assertIn('--state "$RUNNER_TEMP/edition-gate.json"', steps[3])
        self.assertNotIn('--mode report', build)
        later = '\n'.join(steps[4:])
        self.assertIn('--state "$RUNNER_TEMP/edition-gate.json" --out _site/research-editions.json', later)
        self.assertIn('--gate-state "$RUNNER_TEMP/edition-gate.json"', later)


class EnforceTests(GateTests):
    """B11: enforce mode restores approved bytes, withholds unreleased posts and fails closed."""

    def enforce(self, *extra):
        return gate.main(['gate', '--mode', 'enforce', '--root', str(self.root), '--source', str(self.source),
                          '--served-url', 'none', '--state', str(self.tmp / 'state.json'), *extra])

    def state(self):
        return json.loads((self.tmp / 'state.json').read_text())

    def approved_article(self):
        manifest = self.manifest()
        article = manifest['edition']['article']
        return (self.root / manifest['edition']['source']['package'] / 'inputs' / article['source_path']).read_bytes()

    def test_verified_edition_changes_nothing(self):
        before = gate.site_files(self.root)
        self.assertEqual(0, self.enforce())
        after = gate.site_files(self.root)
        # The only new file is the appendix data for Jekyll (B13), which .gitignore keeps out of commits.
        self.assertIn(gate.APPENDIX_DATA, after)
        del after[gate.APPENDIX_DATA]
        self.assertEqual(before, after)
        state = self.state()
        self.assertEqual(([self.study], [], [False]), ([e['study'] for e in state['editions']], state['withheld'],
                                                       [e['main_ahead'] for e in state['editions']]))

    def test_main_ahead_is_restored_with_its_proof_and_study_files(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nA correction under review.\n')
        (self.root / f'{self.module.POST}.ots').write_bytes(b'proof of the newer text')
        approved_sha = self.manifest()['edition']['article']['sha256']
        history = self.root / 'timestamps/history' / self.study
        history.mkdir(parents=True)
        (history / f'{approved_sha}.ots').write_bytes(b'proof of the approved text')
        claims = self.root / f'methodology/{self.study}/claims.json'
        approved_claims = claims.read_bytes()
        claims.write_text('{"edited": true}\n')
        (self.root / f'methodology/{self.study}/notes-only-on-main.md').write_text('kept\n')
        self.assertEqual(0, self.enforce())
        self.assertEqual(self.approved_article(), post.read_bytes())
        self.assertEqual(b'proof of the approved text', (self.root / f'{self.module.POST}.ots').read_bytes())
        self.assertEqual(approved_claims, claims.read_bytes())
        self.assertTrue((self.root / f'methodology/{self.study}/notes-only-on-main.md').is_file())
        self.assertTrue(self.state()['editions'][0]['main_ahead'])
        document = gate.editions_document(COMMIT, CLOCK, self.tmp / 'absent.json', self.tmp / 'state.json')
        self.assertEqual([{'study': self.study, 'version': '1.0', 'main_ahead': True,
                           'edition_digest': self.manifest()['edition_digest']}], document['editions'])

    def test_a_redrawn_pinned_figure_is_restored_with_the_article(self):
        asset = 'images/experiments/fixture-chart.svg'
        approved = b'<svg xmlns="http://www.w3.org/2000/svg"><title>approved</title></svg>\n'
        (self.package() / 'inputs' / asset).parent.mkdir(parents=True, exist_ok=True)
        (self.package() / 'inputs' / asset).write_bytes(approved)
        manifest = self.manifest()
        manifest['edition']['figures'] = [{'name': 'chart', 'path': asset, 'sha256': hashlib.sha256(approved).hexdigest(),
                                           'data_table': 't'}]
        self.write_manifest(manifest)
        served = self.root / asset
        served.parent.mkdir(parents=True, exist_ok=True)
        served.write_bytes(b'<svg><title>redrawn on main</title></svg>\n')
        logged = []
        row = {'manifest': self.folder.relative_to(self.root).as_posix() + '/edition.json', 'study': self.study,
               'post': self.module.POST, 'version': self.module.VERSION}
        self.assertTrue(gate.restore(self.root, row, gate.release_tools(), log=logged.append))
        self.assertEqual(approved, served.read_bytes())
        self.assertIn(asset, logged[0])
        self.assertFalse(gate.restore(self.root, row, gate.release_tools(), log=logged.append))  # already approved

    def pinned_figure_row(self, asset='images/experiments/fixture-chart.svg'):
        approved = b'<svg xmlns="http://www.w3.org/2000/svg"><title>approved</title></svg>\n'
        (self.package() / 'inputs' / 'images/experiments').mkdir(parents=True, exist_ok=True)
        (self.package() / 'inputs' / 'images/experiments/fixture-chart.svg').write_bytes(approved)
        manifest = self.manifest()
        manifest['edition']['figures'] = [{'name': 'chart', 'path': asset, 'data_table': 't',
                                           'sha256': hashlib.sha256(approved).hexdigest()}]
        self.write_manifest(manifest)
        row = {'manifest': self.folder.relative_to(self.root).as_posix() + '/edition.json', 'study': self.study,
               'post': self.module.POST, 'version': self.module.VERSION}
        return row, approved

    def test_a_pinned_figure_is_restored_when_its_folder_is_gone(self):
        row, approved = self.pinned_figure_row()
        shutil.rmtree(self.root / 'images/experiments', ignore_errors=True)
        self.assertTrue(gate.restore(self.root, row, gate.release_tools(), log=lambda line: None))
        self.assertEqual(approved, (self.root / 'images/experiments/fixture-chart.svg').read_bytes())

    def test_restore_refuses_a_figure_outside_images_experiments(self):
        for asset in ('_posts/fixture-chart.svg', 'images/experiments/../../_posts/x.svg',
                      'images/experiments//fixture-chart.svg', 'images/experiments/./fixture-chart.svg',
                      'images/experiments/fixture\0chart.svg'):
            with self.subTest(asset=asset):
                row, _ = self.pinned_figure_row(asset)
                with self.assertRaisesRegex(gate.GateError, 'not a normalised path under images/experiments/'):
                    gate.restore(self.root, row, gate.release_tools(), log=lambda line: None)

    def test_restore_refuses_to_write_through_a_symlink(self):
        row, _ = self.pinned_figure_row()
        elsewhere = self.tmp / 'elsewhere'
        elsewhere.mkdir()
        shutil.rmtree(self.root / 'images/experiments', ignore_errors=True)
        (self.root / 'images').mkdir(exist_ok=True)
        (self.root / 'images/experiments').symlink_to(elsewhere)
        with self.assertRaisesRegex(gate.GateError, 'refusing to write through the symlink images/experiments'):
            gate.restore(self.root, row, gate.release_tools(), log=lambda line: None)
        self.assertEqual([], list(elsewhere.iterdir()))
        (self.root / 'images/experiments').unlink()
        (self.root / 'images/experiments').mkdir()
        (self.root / 'images/experiments/fixture-chart.svg').symlink_to(elsewhere / 'target.svg')
        with self.assertRaisesRegex(gate.GateError, 'symlink images/experiments/fixture-chart.svg'):
            gate.restore(self.root, row, gate.release_tools(), log=lambda line: None)
        self.assertFalse((elsewhere / 'target.svg').exists())

    def outside(self, name):
        elsewhere = self.tmp / 'elsewhere'
        elsewhere.mkdir(exist_ok=True)
        target = elsewhere / name
        target.write_bytes(b'outside the repository\n')
        return target

    def test_restore_refuses_a_symlinked_article_proof_or_study_file(self):
        row, _ = self.pinned_figure_row()
        post = self.root / self.module.POST
        approved_sha = self.manifest()['edition']['article']['sha256']
        history = self.root / 'timestamps/history' / self.study
        history.mkdir(parents=True, exist_ok=True)
        (history / f'{approved_sha}.ots').write_bytes(b'proof of the approved text')
        original = post.read_bytes()
        cases = {
            'article': (post, None),
            'proof': (self.root / f'{self.module.POST}.ots', 'edit'),
            'study file': (self.root / f'methodology/{self.study}/claims.json', None),
        }
        for name, (link, edit) in cases.items():
            with self.subTest(name):
                post.write_bytes(original + (b'\nEdited on main.\n' if edit else b''))
                target = self.outside(f'{name}.txt')
                kept = None
                if link.exists() or link.is_symlink():
                    kept = link.read_bytes() if not link.is_symlink() else None
                    link.unlink()
                link.symlink_to(target)
                with self.assertRaisesRegex(gate.GateError, 'refusing to write through the symlink'):
                    gate.restore(self.root, row, gate.release_tools(), log=lambda line: None)
                self.assertEqual(b'outside the repository\n', target.read_bytes())
                link.unlink()
                if kept is not None:
                    link.write_bytes(kept)
        post.write_bytes(original)

    def test_restore_refuses_a_symlinked_proof_source(self):
        row, _ = self.pinned_figure_row()
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nEdited on main.\n')
        approved_sha = self.manifest()['edition']['article']['sha256']
        history = self.root / 'timestamps/history' / self.study
        history.mkdir(parents=True, exist_ok=True)
        secret = self.outside('secret.txt')
        (history / f'{approved_sha}.ots').symlink_to(secret)
        with self.assertRaisesRegex(gate.GateError,
                                    f'refusing to read through the symlink timestamps/history/{self.study}/'):
            gate.restore(self.root, row, gate.release_tools(), log=lambda line: None)
        proof = self.root / f'{self.module.POST}.ots'
        self.assertFalse(proof.exists() and proof.read_bytes() == secret.read_bytes())

    def test_enforce_refuses_symlinks_under_the_gate_folders_before_any_change(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nA correction under review.\n')  # restore would rewrite it
        for link in ('_data/linked.yml', 'images/experiments/linked.svg', 'timestamps/linked.ots',
                     f'methodology/{self.study}/linked.json'):
            with self.subTest(link=link):
                target = self.outside(Path(link).name)
                path = self.root / link
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(target)
                before = gate.site_files(self.root)
                self.assertEqual(1, self.enforce())
                self.assertEqual(before, gate.site_files(self.root))
                self.assertEqual(b'outside the repository\n', target.read_bytes())
                path.unlink()

    def test_enforce_refuses_a_symlinked_posts_folder(self):
        elsewhere = self.tmp / 'elsewhere-posts'
        shutil.move(str(self.root / '_posts'), str(elsewhere))
        (self.root / '_posts').symlink_to(elsewhere)
        listing = sorted(p.name for p in elsewhere.iterdir())
        self.assertEqual(1, self.enforce())
        self.assertEqual(listing, sorted(p.name for p in elsewhere.iterdir()))

    def test_appendix_audio_and_withheld_files_refuse_symlinks(self):
        report, state = {'rows': []}, {'editions': [], 'withheld': []}
        appendix = self.root / gate.APPENDIX_DATA
        appendix.parent.mkdir(parents=True, exist_ok=True)
        target = self.outside('appendix.json')
        if appendix.exists():
            appendix.unlink()
        appendix.symlink_to(target)
        with self.assertRaisesRegex(gate.GateError, 'symlink _data/research_edition_appendix.json'):
            gate.write_appendix(self.root, report, state, log=lambda line: None)
        self.assertTrue(target.exists())
        appendix.unlink()
        audio = self.root / '_data/audio.yml'
        kept = audio.read_bytes() if audio.is_file() else None
        if audio.exists():
            audio.unlink()
        outside_audio = self.outside('audio.yml')
        outside_audio.write_text(f'{self.study}:\n  file: x.mp3\n')
        audio.symlink_to(outside_audio)
        with self.assertRaisesRegex(gate.GateError, 'symlink _data/audio.yml'):
            gate.remove_audio_entry(self.root, self.study)
        self.assertIn(self.study, outside_audio.read_text())
        audio.unlink()
        if kept is not None:
            audio.write_bytes(kept)
        post_target = self.outside('post.md')
        linked_post = self.root / '_posts/2026-01-01-linked-post.md'
        linked_post.symlink_to(post_target)
        with self.assertRaisesRegex(gate.GateError, 'symlink _posts/2026-01-01-linked-post.md'):
            gate.withhold(self.root, {'slug': 'linked-post', 'posts': ['_posts/2026-01-01-linked-post.md']},
                          log=lambda line: None)
        self.assertTrue(post_target.exists())

    def test_scan_symlinks_reports_linked_folders_and_entries_without_entering_them(self):
        elsewhere = self.tmp / 'elsewhere-scan'
        (elsewhere / 'inside').mkdir(parents=True)
        (elsewhere / 'inside/deep.txt').symlink_to(elsewhere / 'missing')
        self.assertEqual([], gate.scan_symlinks(self.root))
        shutil.move(str(self.root / '_posts'), str(self.tmp / 'real-posts'))
        (self.root / '_posts').symlink_to(elsewhere)
        (self.root / '_data').mkdir(exist_ok=True)
        (self.root / '_data/linked').symlink_to(elsewhere)
        self.assertEqual(['_data/linked', '_posts'], gate.scan_symlinks(self.root))

    def test_the_repository_tracks_no_symlink_under_the_gate_folders(self):
        listing = subprocess.run(['git', 'ls-files', '-s', '--', *gate.GATE_FOLDERS], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual([], [line.split('\t', 1)[1] for line in listing if line.startswith('120000 ')])

    def test_restored_article_without_an_archived_proof_drops_the_newer_proof(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nEdited.\n')
        (self.root / f'{self.module.POST}.ots').write_bytes(b'proof of the newer text')
        self.assertEqual(0, self.enforce())
        self.assertFalse((self.root / f'{self.module.POST}.ots').exists())

    def test_unverifiable_edition_fails_and_changes_nothing(self):
        (self.package() / 'receipt.json').unlink()
        (self.root / 'feed').mkdir()
        (self.root / f'feed/{self.study}.bib').write_text('@misc{}\n')
        before = gate.site_files(self.root)
        self.assertEqual(1, self.enforce())
        self.assertEqual(before, gate.site_files(self.root))
        self.assertFalse((self.tmp / 'state.json').exists())

    def test_gate_error_fails_closed(self):
        self.assertEqual(1, gate.main(['gate', '--mode', 'enforce', '--root', str(self.root),
                                       '--repository', 'not a repository', '--served-url', 'none']))

    def unrelease(self):
        manifest = self.manifest()
        manifest['release'] = None
        self.write_manifest(manifest)
        (self.root / f'{self.module.POST}.ots').write_bytes(b'proof')
        (self.root / '_data/audio.yml').write_text(f'{self.study}:\n  url: "/audio/{self.study}.mp3"\n')

    def test_a_symlinked_derived_file_refuses_withholding_before_any_change(self):
        self.unrelease()
        for link in (f'audio/{self.study}.mp3', f'{self.study}.pdf'):
            with self.subTest(link=link):
                target = self.outside(Path(link).name)
                path = self.root / link
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(target)
                before = gate.site_files(self.root)
                self.assertEqual(1, self.enforce())
                self.assertEqual(before, gate.site_files(self.root))  # the post, its proof and audio.yml are kept
                self.assertEqual(b'outside the repository\n', target.read_bytes())
                path.unlink()

    def test_a_symlinked_folder_cannot_hide_a_withheld_posts_derived_files(self):
        self.unrelease()
        elsewhere = self.tmp / 'elsewhere-feed'
        elsewhere.mkdir()
        (elsewhere / f'{self.study}.bib').write_text('@misc{}')
        (self.root / 'feed').symlink_to(elsewhere)
        before = gate.site_files(self.root)
        self.assertEqual(1, self.enforce())
        self.assertEqual(before, gate.site_files(self.root))
        self.assertTrue((elsewhere / f'{self.study}.bib').exists())

    def test_withhold_itself_refuses_a_symlinked_derived_file(self):
        target = self.outside('signature.sig')
        (self.root / 'signatures').mkdir(exist_ok=True)
        (self.root / f'signatures/{self.study}.sig').symlink_to(target)
        with self.assertRaisesRegex(gate.GateError, f'symlink signatures/{self.study}.sig'):
            gate.withhold(self.root, {'slug': self.study, 'posts': []}, log=lambda line: None)
        self.assertTrue((self.root / f'signatures/{self.study}.sig').is_symlink())

    def test_a_malformed_figure_path_is_refused_before_any_change(self):
        # The report would already fail such an edition (schema, inventory); stub the report to reach the hoist.
        report = self.report()
        self.assertTrue(any(row['verdict'] == 'pass' and row['current'] for row in report['rows']))
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nA correction under review.\n')
        manifest = self.manifest()
        manifest['edition']['figures'] = [{'name': 'chart', 'path': '_posts/chart.svg', 'sha256': '0' * 64,
                                           'data_table': 't'}]
        self.write_manifest(manifest)
        before = gate.site_files(self.root)
        with self.assertRaisesRegex(gate.GateError, 'not a normalised path under images/experiments/'):
            gate.enforce(self.root, report, log=lambda line: None)
        self.assertEqual(before, gate.site_files(self.root))

    def test_unreleased_post_and_derived_files_are_removed(self):
        manifest = self.manifest()
        manifest['release'] = None
        self.write_manifest(manifest)
        (self.root / f'{self.module.POST}.ots').write_bytes(b'proof')
        for path, raw in ((f'feed/{self.study}.bib', '@misc{}'), (f'feed/{self.study}.ris', 'TY'),
                          (f'feed/{self.study}.hayagriva.yaml', 'x: 1'), (f'signatures/{self.study}.sig', 's'),
                          (f'audio/{self.study}.mp3', 'ID3'), ('audio/other-essay.mp3', 'ID3'),
                          (f'feed/{self.study}-follow-up.bib', 'kept')):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(raw)
        (self.root / '_data/audio.yml').write_text(
            f'# narration\nother-essay:\n  url: "/audio/other-essay.mp3"\n{self.study}:\n'
            f'  url: "/audio/{self.study}.mp3"\n  bytes: 3\nlast-essay:\n  url: "/audio/last-essay.mp3"\n')
        self.assertEqual(0, self.enforce())
        self.assertEqual([self.study], self.state()['withheld'])
        for path in (self.module.POST, f'{self.module.POST}.ots', f'feed/{self.study}.bib',
                     f'feed/{self.study}.ris', f'feed/{self.study}.hayagriva.yaml', f'signatures/{self.study}.sig',
                     f'audio/{self.study}.mp3'):
            self.assertFalse((self.root / path).exists(), path)
        for path in ('audio/other-essay.mp3', f'feed/{self.study}-follow-up.bib',
                     f'methodology/{self.study}/claims.json', f'_drafts/{self.study}.md'):
            self.assertTrue((self.root / path).exists(), path)
        self.assertEqual('# narration\nother-essay:\n  url: "/audio/other-essay.mp3"\n'
                         'last-essay:\n  url: "/audio/last-essay.mp3"\n',
                         (self.root / '_data/audio.yml').read_text())

    def test_the_walked_scan_skips_vendor_and_node_modules(self):
        # Bundler and npm trees hold links the gate never walks: they must not block a withheld post.
        self.unrelease()
        target = self.outside('gem.rb')
        for link in ('vendor/bundle/gem.rb', 'assets/js/node_modules/pkg/index.js', 'node_modules/.bin/tool'):
            (self.root / link).parent.mkdir(parents=True, exist_ok=True)
            (self.root / link).symlink_to(target)
        self.assertEqual([], gate.walked_symlinks(self.root))
        self.assertEqual(0, self.enforce())
        self.assertEqual([self.study], self.state()['withheld'])
        self.assertEqual(b'outside the repository\n', target.read_bytes())

    def test_withholding_keeps_the_gate_fixtures_and_removes_served_files(self):
        # Jekyll serves scripts/, tests/mobile/ and underscore folders inside a collection (copied to the site root),
        # but not tests/_research_editions/, the gate's fixtures.
        self.unrelease()
        kept = (f'tests/_research_editions/release/fixture/_drafts/{self.study}.md',
                f'tests/_research_editions/{self.study}.json')
        removed = (f'scripts/{self.study}.py', f'scripts/experiment-tools/{self.study}.csv',
                   f'tests/mobile/{self.study}.json', f'feed/_posts/{self.study}.pdf',
                   f'_papers/sub/_x/{self.study}.pdf', f'_lists/a/b/_c/{self.study}.lst',
                   f'_papers/_x/{self.study}.top', f'feed/.hidden/{self.study}.bin',
                   f'tests/_other/{self.study}.json')
        for path in (*kept, *removed):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text('fixture')
        self.assertEqual(sorted(removed), [p for p in gate.derived_files(self.root, self.study) if p in removed])
        self.assertEqual(0, self.enforce())
        for path in kept:
            self.assertTrue((self.root / path).exists(), path)
        for path in removed:
            self.assertFalse((self.root / path).exists(), path)


class AppendixTests(EnforceTests):
    """B13: the appendix data comes only from verified manifests, and a manifest it cannot print fails the gate."""

    def appendix(self):
        return json.loads((self.root / gate.APPENDIX_DATA).read_text())

    def test_an_owner_review_carries_its_disclosure_into_the_appendix(self):
        self.name_owner('rehearsal-author')
        self.review_as('rehearsal-author', **self.REVIEW)
        self.assertEqual(0, self.enforce())
        self.assertEqual(self.REVIEW['disclosure'], self.appendix()[self.study]['methods_review']['disclosure'])

    def test_an_owner_approval_carries_its_disclosure_into_the_appendix(self):
        self.name_owner('rehearsal-author')
        self.approve_as('rehearsal-author', **self.OWNER)
        self.assertEqual(0, self.enforce())
        self.assertEqual(self.OWNER['disclosure'], self.appendix()[self.study]['editorial_approval']['disclosure'])

    def test_an_independent_approval_has_no_disclosure(self):
        self.assertEqual(0, self.enforce())
        self.assertIsNone(self.appendix()[self.study]['editorial_approval']['disclosure'])

    def test_appendix_entry_matches_the_manifest(self):
        self.assertEqual(0, self.enforce())
        manifest = self.manifest()
        entry = self.appendix()[self.study]
        edition, release = manifest['edition'], manifest['release']
        self.assertEqual({'article': edition['article']['sha256'], 'result': edition['analysis']['result']['sha256'],
                          'package_manifest': edition['source']['package_manifest_sha256'],
                          'release_asset': release['asset']['sha256'], 'edition': manifest['edition_digest']},
                         entry['digests'])
        self.assertEqual(('1.0', release['tag'], release['published_at'], False),
                         (entry['version'], entry['tag'], entry['published_at'], entry['main_ahead']))
        self.assertEqual(f'/methodology/editions/{self.study}/v1.0/edition.json', entry['manifest_url'])
        self.assertEqual(f'https://github.com/onConsensus/website/tree/{edition["source"]["archive_commit"]}/'
                         f'{edition["source"]["package"]}', entry['package_url'])
        self.assertEqual('https://github.com/onConsensus/website/releases/tag/' + release['tag'], entry['release_url'])
        self.assertEqual({'run_id': '77', 'matched': True, 'at': release['machine_replay']['at'],
                          'run_url': 'https://github.com/onConsensus/website/actions/runs/77'},
                         entry['machine_replay'])
        self.assertEqual(('second-editor', 'https://github.com/onConsensus/website/actions/runs/77'),
                         (entry['editorial_approval']['approver'], entry['editorial_approval']['run_url']))
        self.assertEqual([{'version': '1.0', 'current': True, 'manifest_url': entry['manifest_url'],
                           'tag': release['tag'], 'supersedes': None, 'superseded_by': None}], entry['versions'])

    def test_reviewer_is_named_only_with_consent(self):
        self.assertEqual(0, self.enforce())
        self.assertIsNone(self.appendix()[self.study]['methods_review']['reviewer'])
        self.assertEqual('accept', self.appendix()[self.study]['methods_review']['decision'])
        manifest = self.manifest()
        manifest['release']['methods_review']['consent_to_credit'] = True
        self.write_manifest(manifest)
        entries = gate.appendix_entries(self.root, gate.gate(self.root, gate.LocalSource(self.source)),
                                        {'editions': [{'study': self.study, 'current': True, 'main_ahead': False}]})
        self.assertEqual('second-editor', entries[self.study]['methods_review']['reviewer'])

    def review_with(self, **changes):
        manifest = self.manifest()
        manifest['release']['methods_review'].update(changes)
        self.write_manifest(manifest)

    def test_an_acceptance_with_limits_passes_and_its_limits_reach_the_appendix(self):
        self.review_with(decision='accept_with_limits', limits=['tested sizes only'])
        self.assertEqual(0, self.enforce())
        review = self.appendix()[self.study]['methods_review']
        self.assertEqual(('accept_with_limits', ['tested sizes only']), (review['decision'], review['limits']))

    def test_an_acceptance_with_limits_that_states_none_or_a_rejection_fails(self):
        for decision, message in (('accept_with_limits', 'accepts with limits but states none'),
                                  ('reject', 'does not accept this edition_digest')):
            with self.subTest(decision=decision):
                self.review_with(decision=decision)
                report = gate.gate(self.root, gate.LocalSource(self.source))
                self.assertIn(message, json.dumps(report, default=str))
                self.assertEqual(1, self.enforce())

    def test_main_ahead_reaches_the_appendix(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text() + '\nA correction under review.\n')
        self.assertEqual(0, self.enforce())
        self.assertTrue(self.appendix()[self.study]['main_ahead'])

    def test_a_missing_approval_field_fails_before_jekyll(self):
        for path in (('editorial_approval', 'at'), ('methods_review', 'at'), ('machine_replay', 'run_id'),
                     ('published_at',)):
            with self.subTest(path='.'.join(path)):
                manifest = self.manifest()
                original = json.loads(json.dumps(manifest))
                target = manifest['release']
                for key in path[:-1]:
                    target = target[key]
                del target[path[-1]]
                self.write_manifest(manifest)
                report = gate.gate(self.root, gate.LocalSource(self.source))
                self.assertEqual('would fail', report['rows'][0]['verdict'])
                self.assertIn(f'release.{".".join(path)} is missing; the appendix would print it blank',
                              report['rows'][0]['detail'])
                self.assertEqual(1, self.enforce())
                self.assertFalse((self.root / gate.APPENDIX_DATA).exists())
                self.write_manifest(original)

    def test_release_more_than_seven_days_after_the_article_date_fails(self):
        for published, verdict in (('2026-12-08T23:59:59Z', 'pass'), ('2026-12-09T00:00:00Z', 'would fail')):
            with self.subTest(published=published):
                manifest = self.manifest()
                manifest['release']['published_at'] = published
                self.write_manifest(manifest)
                report = gate.gate(self.root, gate.LocalSource(self.source))
                self.assertEqual(verdict, report['rows'][0]['verdict'], report['rows'][0]['detail'])

    def test_front_matter_date_wins_over_the_file_name(self):
        post = self.root / self.module.POST
        post.write_text(post.read_text().replace('---\n', '---\ndate: 2026-11-20 09:00:00 +0000\n', 1))
        self.assertEqual('2026-11-20', gate.article_date(post))
        self.assertIn('more than 7 days', '\n'.join(gate.slip_problems(self.root, self.module.POST, self.manifest())))

    def test_no_edition_writes_no_appendix_and_removes_a_stale_one(self):
        manifest = self.manifest()
        manifest['release'] = None
        self.write_manifest(manifest)
        (self.root / gate.APPENDIX_DATA).write_text('{"stale": {}}\n')
        self.assertEqual(0, self.enforce())
        self.assertFalse((self.root / gate.APPENDIX_DATA).exists())

    def test_appendix_data_is_never_committed(self):
        ignored = subprocess.run(['git', 'check-ignore', '-q', gate.APPENDIX_DATA], cwd=ROOT)
        self.assertEqual(0, ignored.returncode)


class AppendixRenderTests(Folder):
    """B13: render _includes/methodology-appendix.html with the site's Jekyll on a minimal site."""

    ROLLING = {'bindings': 3, 'controls': 5, 'package': '/methodology/evidence/' + 'a' * 40,
               'result_sha256': 'b' * 64, 'run_id': '9', 'source_commit': 'a' * 40}

    def setUp(self):
        super().setUp()
        if not shutil.which('bundle'):
            if REQUIRE_JEKYLL:
                self.fail('bundle is required (PUBLICATION_GATE_REQUIRE_JEKYLL=1)')
            self.skipTest('bundle is not installed')

    def entry(self, versions):
        digest = {name: name[0] * 64 for name in ('article', 'result', 'package_manifest', 'release_asset', 'edition')}
        current = versions[-1]
        return {
            'study': 'fixture-study', 'version': current, 'edition_digest': digest['edition'],
            'tag': f'edition/fixture-study/v{current}', 'published_at': '2026-12-01T03:05:00Z',
            'manifest_url': f'/methodology/editions/fixture-study/v{current}/edition.json',
            'release_url': f'https://github.com/onConsensus/website/releases/tag/edition/fixture-study/v{current}',
            'package_url': 'https://github.com/onConsensus/website/tree/' + 'c' * 40 + '/methodology/evidence/x',
            'archive_commit': 'c' * 40, 'package': 'methodology/evidence/x', 'digests': digest,
            'machine_replay': {'run_id': '77', 'matched': True, 'at': '2026-12-01T02:00:00Z',
                               'run_url': 'https://github.com/onConsensus/website/actions/runs/77'},
            'methods_review': {'reviewer': None, 'decision': 'accept', 'at': '2026-12-01T01:00:00Z'},
            'editorial_approval': {'approver': 'second-editor', 'at': '2026-12-01T03:00:00Z',
                                   'run_url': 'https://github.com/onConsensus/website/actions/runs/78'},
            'main_ahead': False,
            'versions': [{'version': v, 'current': v == current, 'tag': f'edition/fixture-study/v{v}',
                          'manifest_url': f'/methodology/editions/fixture-study/v{v}/edition.json',
                          'supersedes': versions[i - 1] if i else None,
                          'superseded_by': versions[i + 1] if i + 1 < len(versions) else None}
                         for i, v in enumerate(versions)]}

    def render(self, appendix=None, rolling=None):
        site = self.tmp / f'site-{len(list(self.tmp.iterdir()))}'
        (site / '_includes').mkdir(parents=True)
        (site / '_data').mkdir()
        shutil.copyfile(ROOT / '_includes/methodology-appendix.html', site / '_includes/methodology-appendix.html')
        (site / '_data/methodology.yml').write_text(
            'fixture-study:\n  files:\n    - name: experiment.py\n      url: /methodology/fixture-study/experiment.py\n'
            '      bytes: 10\n      sha256: "' + 'd' * 64 + '"\n')
        if appendix is not None:
            (site / '_data/research_edition_appendix.json').write_text(json.dumps({'fixture-study': appendix}))
        if rolling is not None:
            (site / '_data/experiment_evidence.json').write_text(json.dumps({'fixture-study': rolling}))
        (site / 'page.html').write_text('---\nslug: fixture-study\n---\n{% include methodology-appendix.html %}\n')
        out = site / '_out'
        environment = {**os.environ, 'BUNDLE_GEMFILE': str(ROOT / 'Gemfile'), 'LC_ALL': 'C.UTF-8',
                       'JEKYLL_ENV': 'production'}
        subprocess.run(['bundle', 'exec', 'jekyll', 'build', '--quiet', '--source', str(site),
                        '--destination', str(out)], env=environment, check=True, cwd=self.tmp)
        return re.sub(r'\s+', ' ', (out / 'page.html').read_text())

    def test_rolling_evidence_alone_is_never_called_reviewed(self):
        html = self.render(rolling=self.ROLLING)
        self.assertIn('Machine-checked experimental evidence, not yet reviewed', html)
        self.assertIn('It checked 3 article values against the result.', html)
        self.assertNotIn('Reviewed', html)
        self.assertNotIn('approved', html)

    def test_released_edition_shows_three_review_lines_links_and_digests(self):
        html = self.render(appendix=self.entry(['1.0']), rolling=self.ROLLING)
        self.assertIn('Reviewed experimental evidence', html)
        self.assertNotIn('not yet reviewed', html)
        self.assertIn('Machine replay: <a href="https://github.com/onConsensus/website/actions/runs/77">run 77</a> '
                      'reproduced the result on <time datetime="2026-12-01T02:00:00Z">1 December 2026</time>.', html)
        self.assertIn('Methods review: the methods reviewer accepted the method on', html)
        self.assertIn('Editorial approval: second-editor approved the release on', html)
        self.assertIn('released <time datetime="2026-12-01T03:05:00Z">1 December 2026</time>', html)
        self.assertIn('href="/methodology/editions/fixture-study/v1.0/edition.json"', html)
        self.assertIn('Release <code>edition/fixture-study/v1.0</code>', html)
        for digest in self.entry(['1.0'])['digests'].values():
            self.assertIn(f'<code>{digest}</code>', html)
        self.assertNotIn('A revision is in review', html)
        self.assertNotIn('Versions of this edition', html)
        self.assertNotIn('independent approver', html)

    def test_an_owner_review_is_disclosed_on_the_page(self):
        entry = self.entry(['1.0'])
        entry['methods_review'].update(reviewer=None,
                                       disclosure='reviewed by the author as owner; no independent reviewer')
        html = self.render(appendix=entry)
        self.assertIn('Methods review: the methods reviewer accepted the method on', html)
        self.assertIn('<strong>Reviewed by the author as owner; no independent reviewer.</strong>', html)

    def test_the_limits_of_an_acceptance_are_listed_and_escaped_on_the_page(self):
        entry = self.entry(['1.0'])
        entry['methods_review'].update(decision='accept_with_limits', limits=['sizes < 8 only', 'one seed family'])
        html = self.render(appendix=entry)
        self.assertIn('the methods reviewer accepted the method with limits on', html)
        self.assertIn('<li>sizes &lt; 8 only</li>', html)
        self.assertIn('<li>one seed family</li>', html)
        self.assertNotIn('Limits stated by the reviewer', self.render(appendix=self.entry(['1.0'])))

    def test_an_owner_approval_is_disclosed_on_the_page(self):
        entry = self.entry(['1.0'])
        entry['editorial_approval'].update(approver='guillaumelauzier',
                                           disclosure='approved by the author as owner; no independent approver')
        html = self.render(appendix=entry)
        self.assertIn('Editorial approval: guillaumelauzier approved the release on', html)
        self.assertIn('<strong>Approved by the author as owner; no independent approver.</strong>', html)

    def test_named_reviewer_and_revision_in_review(self):
        entry = self.entry(['1.0'])
        entry['methods_review']['reviewer'] = 'methods-reviewer'
        entry['main_ahead'] = True
        html = self.render(appendix=entry)
        self.assertIn('Methods review: methods-reviewer accepted the method on', html)
        self.assertIn('A revision is in review. This page shows approved version 1.0.', html)

    def test_version_history_links_both_ways(self):
        html = self.render(appendix=self.entry(['1.0', '1.1']))
        self.assertIn('<a href="/methodology/editions/fixture-study/v1.0/edition.json">Version 1.0</a>, superseded by '
                      '<a href="/methodology/editions/fixture-study/v1.1/edition.json">version 1.1</a>', html)
        self.assertIn('<a href="/methodology/editions/fixture-study/v1.1/edition.json">Version 1.1</a> (this page), '
                      'supersedes <a href="/methodology/editions/fixture-study/v1.0/edition.json">version 1.0</a>',
                      html)

    def test_no_evidence_renders_neither_block(self):
        html = self.render()
        self.assertNotIn('methodology__evidence', html)
        self.assertIn('Reproduce this', html)


class AssertSiteTests(Folder):
    STUDY = 'experiment-x'

    def state(self, withheld=(), editions=None):
        editions = [{'study': self.STUDY, 'version': '1.0', 'current': True, 'edition_digest': 'd' * 64,
                     'result_sha256': gate.sha256(b'{"result": 1}'), 'main_ahead': False}] \
            if editions is None else editions
        return {'schema_version': 1, 'mode': 'enforce', 'editions': editions, 'withheld': list(withheld)}

    def good_site(self, extra=None):
        editions = {'schema_version': 1, 'editions': [{'study': self.STUDY, 'edition_digest': 'd' * 64}]}
        return self.site({'index.html': '<a href="/feed/experiment-withheld-follow-up">other</a>',
                          f'feed/{self.STUDY}.html': 'edition', f'methodology/{self.STUDY}/result.json':
                          '{"result": 1}', 'research-editions.json': json.dumps(editions),
                          'methodology/experiment-withheld/claims.json': '{}',
                          'timestamps/experiment-withheld.ots': 'proof', **(extra or {})})

    def test_good_site_passes(self):
        self.assertEqual((1, 1), gate.assert_site(self.good_site(), self.state(['experiment-withheld'])))

    def test_withheld_slug_in_a_path_fails(self):
        for path in ('feed/experiment-withheld.html', 'audio/experiment-withheld.mp3',
                     'feed/experiment-withheld.bib', 'tags/experiment-withheld/index.html'):
            with self.subTest(path):
                shutil.rmtree(self.tmp / 'site', ignore_errors=True)
                site = self.good_site({path: 'x'})
                with self.assertRaisesRegex(gate.GateError, 'withheld experiment-withheld'):
                    gate.assert_site(site, self.state(['experiment-withheld']))

    def test_reference_to_a_withheld_feed_page_fails(self):
        for path in ('search.json', 'atom.xml', 'archive/index.html'):
            with self.subTest(path):
                shutil.rmtree(self.tmp / 'site', ignore_errors=True)
                site = self.good_site({path: '{"url": "/feed/experiment-withheld"}'})
                with self.assertRaisesRegex(gate.GateError, 'refers to feed/experiment-withheld'):
                    gate.assert_site(site, self.state(['experiment-withheld']))

    def test_approved_edition_must_be_present_and_exact(self):
        cases = {'page': lambda site: (site / f'feed/{self.STUDY}.html').unlink(),
                 'result': lambda site: (site / f'methodology/{self.STUDY}/result.json').write_text('{}'),
                 'listing': lambda site: (site / 'research-editions.json').write_text('{"editions": []}')}
        for name, change in cases.items():
            with self.subTest(name):
                shutil.rmtree(self.tmp / 'site', ignore_errors=True)
                site = self.good_site()
                change(site)
                with self.assertRaises(gate.GateError):
                    gate.assert_site(site, self.state())

    def test_superseded_version_need_not_be_listed(self):
        state = self.state(editions=[{'study': self.STUDY, 'version': '0.9', 'current': False,
                                      'edition_digest': 'e' * 64, 'result_sha256': '0' * 64, 'main_ahead': False}])
        self.assertEqual((0, 1), gate.assert_site(self.site({'index.html': ''}), state))

    def test_state_is_recorded_and_checked_in_the_deploy_record(self):
        site = self.site()
        gate.write_editions(COMMIT, CLOCK, self.tmp / 'absent.json', site / 'research-editions.json')
        state = self.tmp / 'state.json'
        state.write_text(gate.pretty(self.state()))
        record = self.tmp / 'record'
        gate.build_record(site, COMMIT, 1, CLOCK, self.tmp, record, state)
        self.assertEqual(state.read_bytes(), (record / gate.GATE_STATE).read_bytes())
        gate.read_record(record)
        (record / gate.GATE_STATE).write_text('{}')
        with self.assertRaisesRegex(gate.GateError, 'edition-gate.json'):
            gate.read_record(record)


class DispatchTests(unittest.TestCase):
    def test_ordinary_build(self):
        self.assertIsNone(gate.check_dispatch('', 'true', ROOT))
        self.assertIsNone(gate.check_dispatch('', 'false', ROOT))

    def test_fixture_with_publish_fails_at_once(self):
        with self.assertRaisesRegex(gate.GateError, 'publish: false'):
            gate.check_dispatch('gate-edition', 'true', ROOT)

    def test_fixture_name_rules(self):
        for name in ('../release', 'gate-edition/x', 'gate.edition', 'Gate', 'missing-fixture'):
            with self.subTest(name), self.assertRaises(gate.GateError):
                gate.check_dispatch(name, 'false', ROOT)
        self.assertEqual(ROOT / 'tests/_research_editions/gate-edition/apply.py',
                         gate.check_dispatch('gate-edition', 'false', ROOT))


class ReleaseGuardTests(Folder):
    def repository(self, base_release, head_release):
        root = self.tmp / 'repo'
        manifest = root / 'methodology/editions/experiment-x/v1.0/edition.json'
        manifest.parent.mkdir(parents=True)
        environment = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
                       'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid',
                       'GIT_CONFIG_GLOBAL': os.devnull}
        git = lambda *args: subprocess.run(['git', '-c', 'commit.gpgsign=false', *args], cwd=root, env=environment,
                                           check=True, capture_output=True)
        git('init', '-q', '-b', 'main')
        refs = []
        for release_section in (base_release, head_release):
            manifest.write_text(json.dumps({'edition': {}, 'release': release_section}))
            git('add', '-A')
            git('commit', '-qm', 'x', '--allow-empty')
            refs.append(subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, capture_output=True, text=True,
                                       check=True).stdout.strip())
        return root, refs

    def test_new_release_section_needs_the_actions_source(self):
        root, (base, head) = self.repository(None, {'tag': 'edition/experiment-x/v1.0'})
        for build_type in ('legacy', 'unknown'):
            with self.assertRaisesRegex(gate.GateError, 'Pages build_type'):
                gate.release_guard(root, base, head, build_type)
        self.assertEqual(['methodology/editions/experiment-x/v1.0/edition.json'],
                         gate.release_guard(root, base, head, 'workflow'))

    def test_other_changes_pass_while_legacy(self):
        root, (base, head) = self.repository(None, None)
        self.assertEqual([], gate.release_guard(root, base, head, 'legacy'))
        root2 = self.tmp / 'repo'
        shutil.rmtree(root2)
        root, (base, head) = self.repository({'tag': 'a'}, {'tag': 'a', 'superseded_by': None})
        self.assertEqual([], gate.release_guard(root, base, head, 'legacy'))


class FixtureModeWorkflowTests(unittest.TestCase):
    source = WORKFLOW.read_text()

    def context(self, event='workflow_dispatch', **inputs):
        return WorkflowTests.context(WorkflowTests(), event=event, inputs=inputs)

    def test_dispatch_inputs(self):
        head = self.source.split('\npermissions:', 1)[0]
        self.assertIn('      publish:\n        description:', head)
        self.assertIn('        type: boolean\n        default: true', head)
        self.assertIn("      fixture:\n        description:", head)

    def test_fixture_site_is_never_the_pages_artifact(self):
        build = jobs(self.source)['build']
        pages = build.split('- name: Upload Pages artifact\n', 1)[1].split('\n      - name:', 1)[0]
        self.assertIn('if: ${{ !inputs.fixture }}', pages)
        rehearsal = build.split('- name: Upload a rehearsal site (never deployed)\n', 1)[1].split('\n      - name:', 1)[0]
        self.assertIn('if: ${{ inputs.fixture }}', rehearsal)
        self.assertIn('name: rehearsal-site', rehearsal)

    def test_verify_publish_and_postverify_skip_a_fixture_or_publish_false(self):
        found = jobs(self.source)
        for name in ('verify', 'publish', 'postverify'):
            expression = condition(found[name])
            self.assertFalse(evaluate(expression, self.context(fixture='gate-edition', publish=False)), name)
            self.assertTrue(evaluate(expression, self.context(event='push')), name)
            self.assertTrue(evaluate(expression, self.context(event='schedule')), name)
            self.assertTrue(evaluate(expression, self.context(fixture='', publish=True)), name)
        for name in ('publish', 'postverify'):
            self.assertFalse(evaluate(condition(found[name]), self.context(fixture='', publish=False)), name)
        self.assertTrue(evaluate(condition(found['verify']), self.context(fixture='', publish=False)))

    def test_verify_asserts_the_gate_and_the_rendered_values(self):
        verify = jobs(self.source)['verify']
        self.assertIn('edition_gate.py assert-site --site "$RUNNER_TEMP/site"', verify)
        self.assertIn('--state "$RUNNER_TEMP/deploy-record/edition-gate.json"', verify)
        self.assertIn('check_experiment_rendering.py check "$RUNNER_TEMP/site" --published', verify)

    def test_preview_enforces_the_gate_before_generating_or_building(self):
        preview = (ROOT / '.github/workflows/preview.yml').read_text()
        gate_at = preview.index('edition_gate.py gate --mode enforce')
        self.assertLess(gate_at, preview.index('ruby scripts/build_changelog.rb'))
        self.assertLess(gate_at, preview.index('bundle exec jekyll build'))

    def test_preview_asserts_the_gate_on_the_built_site_before_uploading_it(self):
        build = jobs((ROOT / '.github/workflows/preview.yml').read_text())['build']
        order = [build.index(step) for step in (
            '--state "$RUNNER_TEMP/edition-gate.json" --summary', 'bundle exec jekyll build',
            'edition_gate.py editions --commit', '--out _site/research-editions.json',
            'edition_gate.py assert-site --site _site --state "$RUNNER_TEMP/edition-gate.json"',
            'actions/upload-artifact')]
        self.assertEqual(sorted(order), order)


if __name__ == '__main__':
    unittest.main()
