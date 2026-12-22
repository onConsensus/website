"""Tests for the release assembler, the directory verifier and the release stores (B8, #127)."""
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

import edition_release as release

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests/_research_editions/release'))
import build_fixture  # noqa: E402

STUDY, VERSION, FOLDER = build_fixture.STUDY, build_fixture.VERSION, build_fixture.FOLDER
TAG = release.tag_name(STUDY, VERSION)
BUNDLE, TABLES = release.asset_names(STUDY, VERSION)


class Case(unittest.TestCase):
    """Each test gets its own copy of one fixture repository built for the class."""

    @classmethod
    def setUpClass(cls):
        cls._template = tempfile.TemporaryDirectory()
        cls.template = build_fixture.FixtureRepository(Path(cls._template.name) / 'repo')

    @classmethod
    def tearDownClass(cls):
        cls._template.cleanup()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        shutil.copytree(self.template.root, self.work / 'repo', symlinks=True)
        self.fixture = object.__new__(build_fixture.FixtureRepository)
        self.fixture.__dict__.update(self.template.__dict__, root=self.work / 'repo')
        self.count = 0

    def out(self):
        self.count += 1
        return self.work / f'out-{self.count}'

    def assemble(self, mode='dry-run', **options):
        return self.fixture.assemble(self.out(), mode, **options)

    def reviewed(self, **changes):
        """Dry run at C1, then commit the review that cites it (C2)."""
        dry = self.assemble()
        self.fixture.review(dry['edition_digest'], dry['bundle_manifest_sha256'], **changes)
        return dry

    def released(self):
        self.reviewed()
        out = self.out()
        self.fixture.assemble(out, 'release')
        return out

    def edit_manifest(self, change):
        manifest = self.fixture.read_manifest()
        change(manifest['edition'])
        self.fixture.write_manifest(manifest)


class AssembleTests(Case):
    def test_assembling_twice_gives_byte_identical_files(self):
        first, second = self.out(), self.out()
        self.fixture.assemble(first)
        self.fixture.assemble(second)
        names = sorted(p.name for p in first.iterdir())
        self.assertEqual(names, sorted(p.name for p in second.iterdir()))
        for name in names:
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)
        self.assertEqual([BUNDLE, TABLES, release.SUMS, release.BUNDLE_MANIFEST, 'edition.json'],
                         sorted(names, key=lambda n: (not n.endswith(('.tar', '.csv')), n)))

    def test_verify_dir_accepts_the_assembled_files(self):
        outcome = self.assemble()
        checked = release.verify_dir(self.work / 'out-1', outcome['edition_digest'], outcome['sums_sha256'])
        self.assertEqual(outcome['edition_digest'], checked['edition_digest'])
        self.assertEqual(0, release.main(['verify-dir', str(self.work / 'out-1')]))

    def test_bundle_is_plain_sorted_and_timeless(self):
        self.assemble()
        with tarfile.open(self.work / 'out-1' / BUNDLE) as tar:
            members = tar.getmembers()
        names = [m.name for m in members]
        self.assertEqual(sorted(names), names)
        self.assertTrue(all(m.isfile() and m.mtime == 0 and m.uid == 0 and m.mode == 0o644 for m in members))
        self.assertIn(f'{FOLDER}/edition.json', names)
        self.assertIn(f'methodology/evidence/{self.fixture.source}/receipt.json', names)
        self.assertIn(f'_drafts/{STUDY}.md', names)
        self.assertIn(f'methodology/{STUDY}/protocol/v1.json', names)

    def test_bundle_carries_the_data_licence(self):
        # Owner decision 12 (#123): a downloaded bundle states its terms.
        self.assemble()
        with tarfile.open(self.work / 'out-1' / BUNDLE) as tar:
            raw = tar.extractfile(release.DATA_LICENSE_FILE).read()
        self.assertEqual((self.fixture.root / release.DATA_LICENSE_FILE).read_bytes(), raw)
        self.assertEqual((ROOT / release.DATA_LICENSE_FILE).read_bytes(), raw)

    def test_tables_list_every_bound_value(self):
        self.assemble()
        rows = (self.work / 'out-1' / TABLES).read_text().splitlines()
        self.assertEqual(','.join(release.TABLE_COLUMNS), rows[0])
        self.assertEqual(['ready,ratio,body,reported.ready,4,reported.cases,5,fixture cases,4 of 5 fixture cases',
                          'ready,ratio,excerpt,reported.ready,4,reported.cases,5,fixture cases,4 of 5 fixture cases'],
                         rows[1:])

    def test_review_commit_keeps_the_bundle_digest_it_cites(self):
        dry = self.reviewed()
        released = self.assemble('release')
        self.assertEqual(dry['bundle_manifest_sha256'], released['bundle_manifest_sha256'])
        self.assertEqual(dry['edition_digest'], released['edition_digest'])
        self.assertIn('methods-review.json', released['files'])
        release.verify_dir(self.work / 'out-2')

    def test_outputs_file_receives_the_digests(self):
        outputs = self.work / 'outputs'
        candidate = self.fixture.git('rev-parse', 'HEAD')
        code = release.main(['assemble', '--root', str(self.fixture.root), '--study', STUDY, '--version', VERSION,
                             '--candidate', candidate, '--out', str(self.out()), '--main-ref', 'main',
                             '--outputs', str(outputs)])
        self.assertEqual(0, code)
        keys = dict(line.split('=', 1) for line in outputs.read_text().splitlines())
        self.assertEqual({'edition_digest', 'bundle_manifest_sha256', 'sums_sha256', 'tag'}, set(keys))
        self.assertEqual(TAG, keys['tag'])


def bind_a_decimal(root):
    """Fixture variant: the result reports a decimal share and the article binds it (a "number" claim)."""
    study = root / 'methodology' / STUDY
    script = study / 'experiment.py'
    script.write_text(script.read_text().replace(
        "'ready_cases': ready}", "'ready_cases': ready, 'share': len(ready) / len(CASES)}"))
    claims = json.loads((study / 'claims.json').read_text())
    claims['claims']['share'] = {'type': 'number', 'field': 'reported.share', 'unit': 'of the fixture cases',
                                 'rounding': {'mode': 'half_even', 'places': 1}, 'display': {'template': '{value}'},
                                 'uses': {'body': 1}}
    (study / 'claims.json').write_text(json.dumps(claims, indent=2) + '\n')
    article = root / build_fixture.ARTICLE
    article.write_text(article.read_text() + '\nThe ready share is <span data-result="fixture:share">0.8</span>.\n')


class DecimalResultTests(unittest.TestCase):
    """A bound decimal value assembles: check_package reads the result with exact digits, as verify does."""

    @classmethod
    def setUpClass(cls):
        cls._temporary = tempfile.TemporaryDirectory()
        cls.fixture = build_fixture.FixtureRepository(Path(cls._temporary.name) / 'repo', prepare=bind_a_decimal)

    @classmethod
    def tearDownClass(cls):
        cls._temporary.cleanup()

    def test_the_result_is_read_with_exact_digits(self):
        manifest = self.fixture.read_manifest()
        result = release.check_package(release.Tree(self.fixture.root, self.fixture.candidate), manifest['edition'])
        self.assertEqual(release.evidence.Decimal('0.8'), result['reported']['share'])
        self.assertIsInstance(result['reported']['share'], release.evidence.Decimal)

    def test_a_bound_decimal_value_assembles(self):
        out = Path(self._temporary.name) / 'out'
        outcome = self.fixture.assemble(out)
        self.assertEqual(self.fixture.read_manifest()['edition_digest'], outcome['edition_digest'])
        rows = (out / TABLES).read_text().splitlines()
        self.assertIn('share,number,body,reported.share,4/5,,,of the fixture cases,0.8', rows)


class AssembleRefusalTests(Case):
    def test_candidate_without_the_data_licence_is_refused(self):
        (self.fixture.root / release.DATA_LICENSE_FILE).unlink()
        self.fixture.commit('drop the data licence')
        with self.assertRaisesRegex(release.PackageError, 'data licence LICENSE-DATA is absent'):
            self.assemble()

    def test_candidate_not_on_main_is_refused(self):
        self.fixture.git('checkout', '-q', '-b', 'side')
        self.fixture.write('notes.txt', 'side branch\n')
        side = self.fixture.commit('side')
        with self.assertRaisesRegex(release.WrongRefError, 'not on main'):
            self.assemble(candidate=side)

    def test_candidate_other_than_the_checkout_is_refused(self):
        with self.assertRaisesRegex(release.WrongRefError, 'not the checked-out commit'):
            self.assemble(candidate=self.fixture.archive)

    def test_short_candidate_is_refused(self):
        with self.assertRaises(release.WrongRefError):
            self.assemble(candidate=self.fixture.candidate[:12])

    def test_absent_package_is_refused(self):
        shutil.rmtree(self.fixture.root / f'methodology/evidence/{self.fixture.source}')
        self.fixture.commit('remove package')
        with self.assertRaisesRegex(release.PackageError, 'absent'):
            self.assemble()

    def test_altered_package_is_refused(self):
        result = self.fixture.root / f'methodology/evidence/{self.fixture.source}/results/{STUDY}.json'
        result.write_text(result.read_text().replace('"ready": 4', '"ready": 5'))
        self.fixture.commit('alter result')
        with self.assertRaisesRegex(release.PackageError, 'digest mismatch'):
            self.assemble()

    def test_failing_control_is_refused_even_in_a_consistent_package(self):
        package = self.fixture.root / f'methodology/evidence/{self.fixture.source}'
        receipt = json.loads((package / 'receipt.json').read_text())
        receipt['results'][0]['controls']['ready_listed'] = False
        (package / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        manifest = json.loads((package / 'manifest.json').read_text())
        raw = (package / 'receipt.json').read_bytes()
        manifest['files']['receipt.json'] = {'sha256': release.sha256(raw), 'bytes': len(raw)}
        (package / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')

        def repoint(edition):
            edition['source']['package_manifest_sha256'] = release.sha256((package / 'manifest.json').read_bytes())
            edition['runs'][0]['receipt_sha256'] = release.sha256(raw)
        self.edit_manifest(repoint)
        self.fixture.commit('forged control')
        with self.assertRaisesRegex(release.PackageError, r"failing control\(s\) \['ready_listed'\]"):
            self.assemble()

    def test_article_different_from_the_manifest_is_refused(self):
        article = self.fixture.root / build_fixture.ARTICLE
        article.write_text(article.read_text() + '\nAn added sentence.\n')
        self.fixture.commit('edit article')
        with self.assertRaisesRegex(release.ArticleError, 'differs from article.sha256'):
            self.assemble()

    def test_stale_figure_in_the_article_is_refused(self):
        article = self.fixture.root / build_fixture.ARTICLE
        article.write_text(article.read_text().replace('4 of 5 fixture cases', '3 of 5 fixture cases'))
        self.edit_manifest(lambda e: e['article'].update(sha256=release.sha256(article.read_bytes())))
        self.fixture.commit('stale figure')
        with self.assertRaisesRegex(release.ArticleError, "expected 1 × '4 of 5 fixture cases'.*'3 of 5"):
            self.assemble()

    def test_primary_claim_text_must_match_the_result(self):
        self.edit_manifest(lambda e: e['article']['primary'][0].update(expected='3 of 5 fixture cases'))
        self.fixture.commit('stale primary')
        with self.assertRaisesRegex(release.ArticleError, 'primary claim ready'):
            self.assemble()

    def test_wrong_edition_digest_is_refused(self):
        manifest = self.fixture.read_manifest()
        manifest['edition']['class'] = 'exploratory'
        self.fixture.write_manifest(manifest, digest=False)
        self.fixture.commit('edit without digest')
        with self.assertRaisesRegex(release.ManifestError, 'recomputed'):
            self.assemble()

    def test_schema_violation_is_refused(self):
        self.edit_manifest(lambda e: e.update(rehearsal='no'))
        self.fixture.commit('bad type')
        with self.assertRaisesRegex(release.ManifestError, r'\$\.edition\.rehearsal'):
            self.assemble()

    def test_working_tree_changes_are_ignored(self):
        expected = self.assemble()
        (self.fixture.root / build_fixture.ARTICLE).write_text('uncommitted\n')
        self.assertEqual(expected['sums_sha256'], self.assemble()['sums_sha256'])

    def test_failing_edition_verifier_is_honoured_once_present(self):
        self.fixture.write('scripts/experiment_edition.py', 'import sys\nsys.exit("verify: refused by A11b")\n')
        self.fixture.commit('stand-in verifier')
        with self.assertRaisesRegex(release.ManifestError, 'refused by A11b'):
            self.assemble()

    def test_the_edition_verifier_runs_with_the_candidates_history(self):
        # experiment_edition.py verify reads git history (R2, run 47816437126: "not a git repository" when it ran
        # in the exported tree). It now runs in a worktree of the candidate, and sees the candidate's commit.
        self.fixture.write('scripts/experiment_edition.py',
                           'import subprocess, sys\n'
                           'head = subprocess.run(["git", "log", "-1", "--format=%s"], capture_output=True, text=True)\n'
                           'sys.exit(0 if "needs history" in head.stdout else "verify: no history")\n')
        candidate = self.fixture.commit('stand-in verifier that needs history')
        self.assemble(candidate=candidate)
        worktrees = self.fixture.git('worktree', 'list', '--porcelain')
        self.assertEqual(1, worktrees.count('worktree '), worktrees)

    def test_the_edition_verifier_is_run_for_release(self):
        # The release gate checks a candidate with --for-release, so rule 8's "no confirmation entry" warning and
        # rule 5's stale article or claims are problems there and the candidate is refused before it is tagged; other
        # warnings, such as rule 5's checker drift, still pass.
        self.fixture.write('scripts/experiment_edition.py',
                           'import sys\nsys.exit(0 if "--for-release" in sys.argv else "verify: not run for release")\n')
        self.fixture.commit('stand-in verifier that needs --for-release')
        self.assemble()

    def test_the_edition_verifiers_warnings_reach_the_assemble_log(self):
        self.fixture.write('scripts/experiment_edition.py',
                           'import sys\nprint("warning: rule 5: checker drift")\nprint("x: verified")\n')
        self.fixture.commit('stand-in verifier that warns')
        lines = []
        release.assemble(self.fixture.root, build_fixture.STUDY, build_fixture.VERSION,
                         self.fixture.git('rev-parse', 'HEAD'), self.out(), main_ref='main', log=lines.append)
        self.assertIn('experiment_edition.py verify --for-release: warning: rule 5: checker drift', lines)
        self.assertIn('experiment_edition.py verify --for-release: passed', lines)
        self.assertFalse([line for line in lines if 'x: verified' in line], lines)

    def test_a_failing_verifier_reports_its_warnings_and_its_error(self):
        self.fixture.write('scripts/experiment_edition.py',
                           'import sys\nprint("warning: rule 5: checker drift")\nsys.exit("verify: refused")\n')
        self.fixture.commit('stand-in verifier that warns and fails')
        with self.assertRaises(release.ManifestError) as caught:
            self.assemble()
        self.assertIn('warning: rule 5: checker drift', str(caught.exception))
        self.assertIn('verify: refused', str(caught.exception))

    def test_release_mode_needs_the_review(self):
        with self.assertRaisesRegex(release.ReviewError, 'methods-review.json is absent'):
            self.assemble('release')

    def test_review_citing_another_bundle_digest_is_refused(self):
        dry = self.assemble()
        self.fixture.review(dry['edition_digest'], 'f' * 64)
        with self.assertRaisesRegex(release.ReviewError, 'cites bundle manifest'):
            self.assemble('release')

    def test_review_citing_another_edition_digest_is_refused(self):
        dry = self.assemble()
        self.fixture.review('e' * 64, dry['bundle_manifest_sha256'])
        with self.assertRaisesRegex(release.ReviewError, 'cites edition digest'):
            self.assemble('release')

    def test_review_decision_reject_is_refused(self):
        self.reviewed(decision='reject')
        with self.assertRaisesRegex(release.ReviewError, "decision is 'reject'"):
            self.assemble('release')

    def test_accept_with_limits_needs_a_limit(self):
        self.reviewed(decision='accept_with_limits')
        with self.assertRaisesRegex(release.ReviewError, 'at least one stated limit'):
            self.assemble('release')

    def test_accept_with_limits_and_a_limit_is_assembled(self):
        self.reviewed(decision='accept_with_limits', limits=['only the tested sizes'])
        self.assemble('release')

    # Owner decision on #127: while no second editor exists, the owner may be the methods reviewer of their own
    # study, recorded with independent false and the disclosure. Every other author-reviewer is refused.

    OWNER_REVIEW = {'reviewer': 'rehearsal-author', 'independent': False,
                    'disclosure': 'reviewed by the author as owner; no independent reviewer'}

    def name_owner(self, owner, second_editors=()):
        path = '.github/research-desk/people.json'
        people = json.loads((self.fixture.root / path).read_text())
        people.update(owner=owner, second_editors=list(second_editors))
        self.fixture.write(path, json.dumps(people, indent=2) + '\n')
        self.fixture.commit('name the owner')

    def test_the_owner_may_review_their_own_study_when_recorded(self):
        self.name_owner('rehearsal-author')
        self.reviewed(**self.OWNER_REVIEW)
        result = self.assemble('release')
        out = self.work / f'out-{self.count}'
        review = json.loads((out / 'methods-review.json').read_text())
        self.assertEqual((False, self.OWNER_REVIEW['disclosure']), (review['independent'], review['disclosure']))
        self.assertTrue(result['edition_digest'])

    def test_the_owner_reviewing_without_the_disclosure_is_refused(self):
        self.name_owner('rehearsal-author')
        self.reviewed(reviewer='rehearsal-author')
        with self.assertRaisesRegex(release.ReviewError, 'reviewer rehearsal-author is an author of the article'):
            self.assemble('release')

    def test_an_author_reviewer_who_is_not_the_owner_is_refused(self):
        self.name_owner('someone-else')
        self.reviewed(**self.OWNER_REVIEW)
        with self.assertRaisesRegex(release.ReviewError, 'is an author and not the owner someone-else'):
            self.assemble('release')

    def test_the_owner_may_not_review_once_a_second_editor_exists(self):
        self.name_owner('rehearsal-author', ['second-editor'])
        self.reviewed(**self.OWNER_REVIEW)
        with self.assertRaisesRegex(release.ReviewError, 'a second editor exists'):
            self.assemble('release')

    def test_an_independent_reviewer_may_not_carry_the_disclosure(self):
        self.reviewed(independent=False, disclosure=self.OWNER_REVIEW['disclosure'])
        with self.assertRaisesRegex(release.ReviewError, 'not an author, so the record is independent'):
            self.assemble('release')

    def test_a_wrong_disclosure_text_fails_the_schema(self):
        self.name_owner('rehearsal-author')
        self.reviewed(reviewer='rehearsal-author', independent=False, disclosure='reviewed by me')
        with self.assertRaisesRegex(release.ReviewError, 'methods-review.json: .*disclosure'):
            self.assemble('release')

    def test_bundle_change_after_review_is_refused(self):
        self.reviewed()
        self.edit_manifest(lambda e: e['deviations'].append({'from_protocol': 'none', 'reason': 'late edit'}))
        self.fixture.commit('edit after review')
        with self.assertRaises(release.ReviewError):
            self.assemble('release')


class VerifyDirTests(Case):
    def setUp(self):
        super().setUp()
        self.directory = self.released()

    def test_tampered_asset_is_refused(self):
        path = self.directory / BUNDLE
        raw = bytearray(path.read_bytes())
        raw[len(raw) // 2] ^= 0x01
        path.write_bytes(bytes(raw))
        with self.assertRaisesRegex(release.TamperError, BUNDLE):
            release.verify_dir(self.directory)

    def test_rebuilt_bundle_with_matching_sums_is_refused(self):
        with tarfile.open(self.directory / BUNDLE) as tar:
            members = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
        name = f'methodology/evidence/{self.fixture.source}/results/{STUDY}.json'
        members[name] = members[name].replace(b'"ready": 4', b'"ready": 5')
        (self.directory / BUNDLE).write_bytes(release.deterministic_tar(members))
        sums = ''.join(f'{release.sha256((self.directory / n).read_bytes())}  {n}\n'
                       for n in sorted(release.read_sums(self.directory)))
        (self.directory / release.SUMS).write_text(sums)
        with self.assertRaisesRegex(release.TamperError, 'differs from bundle-manifest.json'):
            release.verify_dir(self.directory)

    def test_bundle_without_the_data_licence_is_refused(self):
        with tarfile.open(self.directory / BUNDLE) as tar:
            members = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
        del members[release.DATA_LICENSE_FILE]
        listing = json.loads(members[release.BUNDLE_MANIFEST])
        listing['members'] = [m for m in listing['members'] if m['path'] != release.DATA_LICENSE_FILE]
        members[release.BUNDLE_MANIFEST] = release.pretty(listing)
        (self.directory / release.BUNDLE_MANIFEST).write_bytes(members[release.BUNDLE_MANIFEST])
        (self.directory / BUNDLE).write_bytes(release.deterministic_tar(members))
        sums = ''.join(f'{release.sha256((self.directory / n).read_bytes())}  {n}\n'
                       for n in sorted(release.read_sums(self.directory)))
        (self.directory / release.SUMS).write_text(sums)
        with self.assertRaisesRegex(release.IncompleteError, 'does not carry LICENSE-DATA'):
            release.verify_dir(self.directory)

    def test_expected_sums_digest_is_enforced(self):
        with self.assertRaisesRegex(release.TamperError, 'expected digest'):
            release.verify_dir(self.directory, expected_sums='0' * 64)

    def test_missing_asset_is_refused(self):
        (self.directory / TABLES).unlink()
        with self.assertRaisesRegex(release.IncompleteError, TABLES):
            release.verify_dir(self.directory)

    def test_unlisted_file_is_refused(self):
        (self.directory / 'extra.txt').write_text('not listed\n')
        with self.assertRaisesRegex(release.IncompleteError, 'extra.txt'):
            release.verify_dir(self.directory)

    def test_command_names_the_error(self):
        (self.directory / TABLES).unlink()
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/edition_release.py'), 'verify-dir',
                                 str(self.directory)], capture_output=True, text=True)
        self.assertEqual(1, result.returncode)
        self.assertIn('IncompleteError', result.stderr)


class DroppingStore(release.LocalStore):
    """Loses one upload without an error, as an interrupted transfer could."""

    def upload(self, tag, path):
        if Path(path).name != TABLES:
            super().upload(tag, path)


class CorruptingStore(release.LocalStore):
    """Stores altered bytes for the bundle."""

    def upload(self, tag, path):
        super().upload(tag, path)
        if Path(path).name == BUNDLE:
            stored = self._folder(tag) / 'assets' / BUNDLE
            raw = bytearray(stored.read_bytes())
            raw[-2000] ^= 0x01
            stored.write_bytes(bytes(raw))


class StageTests(Case):
    def setUp(self):
        super().setUp()
        self.directory = self.released()
        self.candidate = self.fixture.git('rev-parse', 'HEAD')

    def stage(self, store, **options):
        return release.stage(store, self.directory, self.candidate, log=lambda *_: None, **options)

    def test_publish_creates_the_release_and_tag(self):
        store = release.LocalStore(self.work / 'store')
        self.stage(store, publish=True)
        found = store.lookup(TAG)
        self.assertTrue(found['tag_exists'])
        self.assertFalse(found['release']['draft'])
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()), found['release']['assets'])
        self.assertEqual(self.candidate, found['release']['target'])

    def test_without_publish_the_draft_is_deleted(self):
        store = release.LocalStore(self.work / 'store')
        self.stage(store)
        self.assertEqual({'tag_exists': False, 'release': None}, store.lookup(TAG))

    def test_retry_after_a_leftover_draft_succeeds(self):
        store = release.LocalStore(self.work / 'store')
        store.create_draft(TAG, self.candidate, TAG, 'interrupted attempt')
        store.upload(TAG, self.directory / BUNDLE)
        self.stage(store, publish=True)
        self.assertFalse(store.lookup(TAG)['release']['draft'])

    def test_partial_upload_is_refused_and_leaves_no_draft(self):
        store = DroppingStore(self.work / 'store')
        with self.assertRaisesRegex(release.IncompleteError, 'the draft holds'):
            self.stage(store, publish=True)
        self.assertEqual({'tag_exists': False, 'release': None}, store.lookup(TAG))

    def test_tampered_upload_is_refused_and_leaves_no_draft(self):
        store = CorruptingStore(self.work / 'store')
        with self.assertRaises(release.TamperError):
            self.stage(store, publish=True)
        self.assertEqual({'tag_exists': False, 'release': None}, store.lookup(TAG))

    def test_published_release_is_a_duplicate(self):
        store = release.LocalStore(self.work / 'store')
        self.stage(store, publish=True)
        with self.assertRaisesRegex(release.DuplicateReleaseError, 'already exists'):
            self.stage(store, publish=True)

    def test_existing_tag_is_a_duplicate(self):
        store = release.LocalStore(self.work / 'store')
        store.add_tag(TAG, self.candidate)
        with self.assertRaisesRegex(release.DuplicateReleaseError, 'already exists'):
            self.stage(store, publish=True)
        self.assertIsNone(store.lookup(TAG)['release'])

    def test_rehearsal_manifest_is_never_published(self):
        manifest = json.loads((self.directory / 'edition.json').read_text())
        self.assertFalse(manifest['edition']['rehearsal'])
        self.fixture.git('reset', '-q', '--hard', self.fixture.archive)
        built = self.fixture.manifest()
        built['edition']['rehearsal'] = True
        self.fixture.write_manifest(built)
        self.fixture.commit('rehearsal manifest')
        directory = self.out()
        self.fixture.assemble(directory)
        store = release.LocalStore(self.work / 'store')
        with self.assertRaises(release.RehearsalError):
            release.stage(store, directory, self.fixture.git('rev-parse', 'HEAD'), publish=True, log=lambda *_: None)
        release.stage(store, directory, self.fixture.git('rev-parse', 'HEAD'), log=lambda *_: None)

    def test_tampered_directory_is_refused_before_any_write(self):
        (self.directory / TABLES).write_text('altered\n')
        store = release.LocalStore(self.work / 'store')
        with self.assertRaises(release.TamperError):
            self.stage(store, publish=True)
        self.assertEqual([], list((self.work / 'store/releases').iterdir()))


def attempt(number, sha, **changes):
    record = {'run_attempt': number, 'head_sha': sha, 'event': 'push', 'conclusion': 'success',
              'actor': {'login': 'rehearsal-fixture'}, 'run_started_at': '2026-12-01T00:00:10Z'}
    record.update(changes)
    return record


class RunRecordTests(unittest.TestCase):
    """check-runs against a fake Actions API and a committed provenance folder."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.provenance = Path(temporary.name) / 'provenance'
        self.source, self.registration = 'a' * 40, 'b' * 40
        self.manifest = {'edition': {
            'protocol': {'registration': {'commit': self.registration, 'run_id': '10'}},
            'runs': [{'run_id': '20', 'attempt': 1, 'source_commit': self.source, 'event': 'push',
                      'conclusion': 'success', 'actor': 'rehearsal-fixture', 'started_at': '2026-12-01T00:00:10Z'},
                     {'run_id': None, 'attempt': 1}]}}
        self.api = {'repos/o/r/actions/runs/10': {'run_attempt': 1, 'head_sha': self.registration},
                    'repos/o/r/actions/runs/10/attempts/1': attempt(1, self.registration),
                    'repos/o/r/actions/runs/20': {'run_attempt': 1, 'head_sha': self.source},
                    'repos/o/r/actions/runs/20/attempts/1': attempt(1, self.source)}
        self.log = []

    def check(self):
        release.check_runs(self.manifest, 'o/r', self.api.get, self.provenance, log=self.log.append)

    def test_matching_live_records_pass_and_name_their_source(self):
        self.check()
        self.assertEqual(['run 10: live Actions API', 'run 20: live Actions API'], self.log)

    def test_an_omitted_attempt_is_refused(self):
        self.api['repos/o/r/actions/runs/20']['run_attempt'] = 2
        self.api['repos/o/r/actions/runs/20/attempts/2'] = attempt(2, self.source, conclusion='failure')
        with self.assertRaisesRegex(release.RunRecordError, r'attempt\(s\) \[1, 2\]; runs\[\] lists \[1\]'):
            self.check()

    def test_a_different_attempt_is_refused(self):
        self.api['repos/o/r/actions/runs/20/attempts/1'] = attempt(1, self.registration)
        with self.assertRaisesRegex(release.RunRecordError, 'source_commit'):
            self.check()

    def test_registration_run_at_another_commit_is_refused(self):
        self.api['repos/o/r/actions/runs/10']['head_sha'] = self.source
        with self.assertRaisesRegex(release.RunRecordError, 'registration run 10'):
            self.check()

    def test_expired_run_uses_the_committed_record(self):
        run = self.api.pop('repos/o/r/actions/runs/20')
        record = {'run': run, 'attempts': {'1': self.api.pop('repos/o/r/actions/runs/20/attempts/1')}}
        (self.provenance / 'runs').mkdir(parents=True)
        (self.provenance / 'runs/20.json').write_text(json.dumps(record))
        self.check()
        self.assertEqual('run 20: committed record provenance/runs/20.json', self.log[-1])

    def test_expired_run_without_a_record_is_refused(self):
        del self.api['repos/o/r/actions/runs/10']
        with self.assertRaisesRegex(release.RunRecordError, 'run 10 is no longer served'):
            self.check()


class CheckRunsCommandTests(Case):
    """The command reads the manifest and provenance folder from the candidate commit."""

    def run_command(self):
        candidate = self.fixture.git('rev-parse', 'HEAD')
        expired = lambda path: None  # the API no longer serves any run
        return release.main(['check-runs', '--root', str(self.fixture.root), '--study', STUDY, '--version', VERSION,
                             '--candidate', candidate, '--repository', 'o/r'], fetch=expired)

    def test_expired_runs_without_records_fail(self):
        self.assertEqual(1, self.run_command())

    def test_committed_records_pass(self):
        run = {'run_attempt': 1, 'head_sha': self.fixture.source}
        record = {'run': run, 'attempts': {'1': attempt(1, self.fixture.source)}}
        self.fixture.write(f'{FOLDER}/provenance/runs/1.json', json.dumps(record))
        self.fixture.commit('provenance')
        self.assertEqual(0, self.run_command())


class WorkflowTests(unittest.TestCase):
    """research-release.yml: only promote can write, behind research-editorial; dispatches from main only."""

    text = (ROOT / '.github/workflows/research-release.yml').read_text()

    def jobs(self):
        body = self.text.split('\njobs:\n', 1)[1]
        parts = re.split(r'^  ([a-z_]+):\n', body, flags=re.M)[1:]
        return dict(zip(parts[::2], parts[1::2]))

    def test_only_promote_can_write_and_it_needs_the_environment(self):
        jobs = self.jobs()
        self.assertEqual(['unit_tests', 'assemble', 'replay', 'promote'], list(jobs))
        header = self.text.split('\njobs:\n', 1)[0]
        self.assertNotRegex(header, r':\s*write\b')
        for name, body in jobs.items():
            if name != 'promote':
                self.assertNotRegex(body, r':\s*write\b', name)
                self.assertNotIn('gh release', body, name)
        promote = jobs['promote']
        self.assertIn('environment: research-editorial', promote)
        self.assertIn("inputs.mode == 'release'", promote)
        for permission in ('contents: write', 'id-token: write', 'attestations: write'):
            self.assertIn(permission, promote)
        self.assertNotIn('--clobber', self.text)

    def test_promote_needs_the_unit_tests_to_pass(self):
        jobs = self.jobs()
        promote = jobs['promote']
        self.assertIn('    needs: [unit_tests, assemble, replay]\n', promote)
        # With no status function GitHub applies success() to every need, so a failed, cancelled or
        # skipped unit_tests job skips promote before the research-editorial approval is requested.
        conditions = [line for line in promote.splitlines() if line.startswith('    if:')]
        self.assertEqual(1, len(conditions))
        for function in ('always()', 'cancelled()', 'failure()'):
            self.assertNotIn(function, conditions[0])
        self.assertNotIn('\n    if:', jobs['unit_tests'])
        self.assertNotIn('continue-on-error', jobs['unit_tests'])

    def test_the_release_section_names_the_attempt_that_replayed(self):
        # "Re-run failed jobs" on promote alone runs it in a later attempt than the replay (#279, R3).
        jobs = self.jobs()
        self.assertIn('      attempt: ${{ steps.replay.outputs.attempt }}\n', jobs['replay'])
        self.assertIn('echo "attempt=$GITHUB_RUN_ATTEMPT" >> "$GITHUB_OUTPUT"', jobs['replay'])
        self.assertIn('REPLAY_ATTEMPT: ${{ needs.replay.outputs.attempt }}', jobs['promote'])
        self.assertIn('--replay-attempt "$REPLAY_ATTEMPT"', jobs['promote'])

    def test_promote_applies_the_rules_before_writing(self):
        promote = self.jobs()['promote']
        order = ['refs/heads/main', 'merge-base --is-ancestor', 'verify-dir', 'edition_release.py approve',
                 'attest-build-provenance', 'edition_release.py stage', 'gh release verify', 'release-section']
        positions = [promote.index(step) for step in order]
        self.assertEqual(sorted(positions), positions)
        self.assertIn('github.triggering_actor', promote)

    def test_the_first_assemble_step_refuses_another_ref(self):
        assemble = self.text.split('\n  assemble:', 1)[1]
        first = assemble.split('steps:', 1)[1].split('\n      - ', 2)[1]
        self.assertIn('[ "$REF" = refs/heads/main ]', first)
        self.assertIn('ref: ${{ inputs.candidate }}', assemble)
        self.assertIn('--main-ref origin/main', assemble)

    def test_actions_are_pinned_by_commit(self):
        for line in self.text.splitlines():
            if 'uses:' in line:
                self.assertRegex(line, r'@[0-9a-f]{40} ')


def approval(login, state='approved', environment='research-editorial', comment=''):
    return {'environments': [{'name': environment}], 'state': state, 'comment': comment, 'user': {'login': login}}


class AuthorRuleTests(unittest.TestCase):
    """GitHub only stops whoever started the run; the author rule stops every author of the article."""

    people = {'guillaume-lauzier': 'guillaumelauzier', 'second-editor': 'second-editor-login'}

    def authorize(self, approvals, actor, slugs=('guillaume-lauzier',), owner=None, second_editors=()):
        return release.authorize(approvals, list(slugs), self.people, actor, owner, second_editors)

    def test_author_dispatches_and_the_other_person_approves(self):
        authors, approver, independent = self.authorize([approval('second-editor-login', comment='ok')],
                                                        'guillaumelauzier')
        self.assertEqual(({'guillaume-lauzier': 'guillaumelauzier'}, 'second-editor-login', True),
                         (authors, approver, independent))

    # Owner decision on #127: the owner may approve their own article while no second editor exists.

    def test_the_owner_as_only_approver_passes_and_is_not_independent(self):
        authors, approver, independent = self.authorize([approval('guillaumelauzier')], 'guillaumelauzier',
                                                        owner='guillaumelauzier')
        self.assertEqual(('guillaumelauzier', False), (approver, independent))

    def test_the_owner_exception_ends_when_a_second_editor_exists(self):
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('guillaumelauzier')], 'guillaumelauzier', owner='guillaumelauzier',
                           second_editors=['second-editor-login'])

    def test_an_author_who_is_not_the_owner_is_still_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, r"\['second-editor-login'\] approved but wrote"):
            self.authorize([approval('second-editor-login')], 'guillaumelauzier', slugs=('second-editor',),
                           owner='guillaumelauzier')

    def test_the_owner_among_several_approvers_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('second-editor-login'), approval('guillaumelauzier')], 'someone',
                           owner='guillaumelauzier')

    def test_without_a_named_owner_no_author_may_approve(self):
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('guillaumelauzier')], 'guillaumelauzier', owner=None)

    def test_a_recorded_approval_is_checked_against_the_rule(self):
        problems = release.approval_problems
        self.assertEqual([], problems('o', {'o'}, False, release.OWNER_DISCLOSURE, owner='o', second_editors=[]))
        self.assertEqual([], problems('e', {'o'}, None, None, owner='o', second_editors=['e']))
        self.assertRegex(' '.join(problems('o', {'o'}, True, None)), 'is an author')
        self.assertRegex(' '.join(problems('o', {'o'}, None, None)), 'is an author')
        self.assertRegex(' '.join(problems('o', {'o'}, False, 'approved')), 'must say')
        self.assertRegex(' '.join(problems('a', {'a', 'o'}, False, release.OWNER_DISCLOSURE, owner='o')),
                         'not the owner')
        self.assertRegex(' '.join(problems('o', {'o'}, False, release.OWNER_DISCLOSURE, owner='o',
                                           second_editors=['e'])), 'second editor exists')
        self.assertRegex(' '.join(problems('e', {'o'}, False, release.OWNER_DISCLOSURE)), 'is not an author')

    def test_the_author_as_only_approver_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('guillaumelauzier')], 'guillaumelauzier')

    def test_the_other_person_dispatches_and_the_author_approves_is_refused(self):
        # GitHub allows this (the approver did not start the run); the author rule does not.
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('guillaumelauzier')], 'second-editor-login')

    def test_an_author_among_several_approvers_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'wrote the article'):
            self.authorize([approval('second-editor-login'), approval('guillaumelauzier')], 'someone')

    def test_a_bot_trigger_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'bot'):
            self.authorize([approval('second-editor-login')], 'github-actions[bot]')

    def test_an_unmapped_author_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, r"\['k-arnaud'\] are not in"):
            self.authorize([approval('second-editor-login')], 'guillaumelauzier', slugs=('k-arnaud',))

    def test_no_approval_for_the_environment_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'no approval'):
            self.authorize([approval('second-editor-login', environment='github-pages')], 'guillaumelauzier')

    def test_a_rejection_is_refused(self):
        with self.assertRaisesRegex(release.ApprovalError, 'rejected'):
            self.authorize([approval('second-editor-login', state='rejected')], 'guillaumelauzier')

    def test_author_slugs_come_from_front_matter(self):
        self.assertEqual(['a-b'], release.article_authors(b'---\ntitle: x\nauthor: a-b\n---\nbody'))
        self.assertEqual(['a-b', 'c'], release.article_authors('---\nauthor: [a-b, c]\n---\n'))
        with self.assertRaises(release.ApprovalError):
            release.article_authors('---\ntitle: x\n---\n')


class PromoteTests(Case):
    """approve, stage with extras, and release-section against the fixture and the fake store."""

    def setUp(self):
        super().setUp()
        self.directory = self.released()
        self.candidate = self.fixture.git('rev-parse', 'HEAD')
        self.extras = self.work / 'extras'
        self.extras.mkdir()
        replay = {'outcome': 'match', 'isolation': 'netns', 'replayed_at': '2026-12-01T02:00:00Z',
                  'host': {'kind': 'actions', 'run_id': '77', 'attempt': '1'}}
        (self.extras / 'machine-replay.json').write_bytes(release.pretty(replay))
        (self.work / 'approvals.json').write_text(json.dumps([approval('second-editor', comment='Checked.')]))

    def approve(self, actor='rehearsal-author', approvals=None):
        if approvals is not None:
            (self.work / 'approvals.json').write_text(json.dumps(approvals))
        return release.main(['approve', str(self.directory), '--root', str(self.fixture.root),
                             '--candidate', self.candidate, '--approvals', str(self.work / 'approvals.json'),
                             '--triggering-actor', actor, '--run-id', '77', '--attempt', '1',
                             '--extra', str(self.extras / 'machine-replay.json'), '--at', '2026-12-01T03:00:00Z',
                             '--out', str(self.extras / 'approval.json')])

    def test_approval_names_the_bytes_and_the_people(self):
        self.assertEqual(0, self.approve())
        record = json.loads((self.extras / 'approval.json').read_text())
        checked = release.verify_dir(self.directory)
        self.assertEqual({'rehearsal-fixture': 'rehearsal-author'}, record['authors'])
        self.assertEqual(('second-editor', 'Checked.', 'rehearsal-author'),
                         (record['approver'], record['comment'], record['triggering_actor']))
        for key in ('edition_digest', 'bundle_manifest_sha256', 'sums_sha256'):
            self.assertEqual(checked[key], record[key])
        self.assertEqual(self.candidate, record['candidate'])
        self.assertEqual(release.sha256((self.extras / 'machine-replay.json').read_bytes()),
                         record['extras']['machine-replay.json'])

    def test_the_author_approving_writes_nothing(self):
        self.assertEqual(1, self.approve(actor='second-editor', approvals=[approval('rehearsal-author')]))
        self.assertFalse((self.extras / 'approval.json').exists())

    def test_an_independent_approval_says_so(self):
        self.assertEqual(0, self.approve())
        record = json.loads((self.extras / 'approval.json').read_text())
        self.assertEqual((True, None), (record['independent'], record.get('disclosure')))

    def name_owner(self, owner, second_editors=()):
        path = '.github/research-desk/people.json'
        people = json.loads((self.fixture.root / path).read_text())
        people.update(owner=owner, second_editors=list(second_editors))
        self.fixture.write(path, json.dumps(people, indent=2) + '\n')
        self.fixture.commit('name the owner')
        self.candidate = self.fixture.git('rev-parse', 'HEAD')

    def test_the_owner_approving_their_own_article_is_recorded_plainly(self):
        self.name_owner('rehearsal-author')
        self.assertEqual(0, self.approve(approvals=[approval('rehearsal-author')]))
        record = json.loads((self.extras / 'approval.json').read_text())
        self.assertEqual(('rehearsal-author', False, 'approved by the author as owner; no independent approver'),
                         (record['approver'], record['independent'], record['disclosure']))
        out = self.work / 'release-section.json'
        self.assertEqual(0, release.main(['release-section', str(self.directory), '--root', str(self.fixture.root),
                                          '--candidate', self.candidate, '--approval',
                                          str(self.extras / 'approval.json'),
                                          '--machine-replay', str(self.extras / 'machine-replay.json'),
                                          '--replay-run-id', '77', '--replay-attempt', '1', '--deployment-id', '5',
                                          '--published-at', '2026-12-01T03:05:00Z', '--out', str(out)]))
        granted = json.loads(out.read_text())['editorial_approval']
        self.assertEqual((False, record['disclosure']), (granted['independent'], granted['disclosure']))
        self.assertEqual({'independent': True},
                         {k: v for k, v in json.loads(out.read_text())['methods_review'].items()
                          if k in ('independent', 'disclosure')})

    def test_the_owner_may_not_approve_once_a_second_editor_exists(self):
        self.name_owner('rehearsal-author', ['second-editor'])
        self.assertEqual(1, self.approve(approvals=[approval('rehearsal-author')]))
        self.assertFalse((self.extras / 'approval.json').exists())

    def test_publish_with_extras_and_write_the_release_section(self):
        self.approve()
        (self.extras / 'approval.sigstore.json').write_text('{"bundle": "stand-in"}\n')
        store = release.LocalStore(self.work / 'store')
        extras = sorted(self.extras.iterdir())
        outcome = release.stage(store, self.directory, self.candidate, publish=True, log=lambda *_: None,
                                extras=extras)
        found = store.lookup(TAG)['release']
        self.assertEqual(sorted([*(p.name for p in self.directory.iterdir()), *(p.name for p in extras)]),
                         found['assets'])
        self.assertEqual({p.name for p in extras}, set(outcome['extras']))
        out = self.work / 'release-section.json'
        code = release.main(['release-section', str(self.directory), '--root', str(self.fixture.root),
                             '--candidate', self.candidate, '--approval', str(self.extras / 'approval.json'),
                             '--machine-replay', str(self.extras / 'machine-replay.json'),
                             '--replay-run-id', '77', '--replay-attempt', '1', '--deployment-id', '5',
                             '--published-at', '2026-12-01T03:05:00Z', '--out', str(out)])
        self.assertEqual(0, code)
        section = json.loads(out.read_text())
        self.assertEqual(TAG, section['tag'])
        self.assertEqual(release.sha256((self.directory / BUNDLE).read_bytes()), section['asset']['sha256'])
        self.assertEqual(['rehearsal-author'], section['editorial_approval']['authors'])
        self.assertEqual('second-editor', section['editorial_approval']['approver'])
        self.assertTrue(section['machine_replay']['matched'])
        manifest = self.fixture.read_manifest()
        manifest['release'] = section
        schema = json.loads((ROOT / 'methodology/schemas/edition.schema.json').read_text())
        self.assertEqual([], release.evidence.schema_errors(manifest, schema))
        self.assertEqual(manifest['edition_digest'], release.edition_digest(manifest))
        self.assertEqual('CC0-1.0', section['data_license'])
        for value in (None, 'CC-BY-4.0'):
            with self.subTest(data_license=value):
                changed = dict(section, data_license=value) if value else \
                    {k: v for k, v in section.items() if k != 'data_license'}
                self.assertTrue(release.evidence.schema_errors(dict(manifest, release=changed), schema))

    def test_a_replay_from_another_run_or_attempt_is_refused(self):
        self.approve()
        schema = json.loads((ROOT / 'methodology/schemas/edition.schema.json').read_text())
        record = json.loads((self.extras / 'approval.json').read_text())
        path = self.extras / 'machine-replay.json'
        replay = json.loads(path.read_text())
        for host, run_id, attempt in ((replay['host'], '77', '2'), (replay['host'], '78', '1'),
                                      ({'kind': 'local'}, '77', '1'), (None, '77', '1')):
            with self.subTest(host=host, run_id=run_id, attempt=attempt):
                path.write_text(json.dumps({**replay, 'host': host}))
                with self.assertRaisesRegex(release.ReplayError, f'not run {run_id} attempt {attempt}'):
                    release.release_section(self.directory, record, path, run_id, attempt, 5,
                                            '2026-12-01T03:05:00Z', schema)

    def test_the_release_section_copies_the_stated_limits(self):
        self.approve()
        schema = json.loads((ROOT / 'methodology/schemas/edition.schema.json').read_text())
        approval_record = json.loads((self.extras / 'approval.json').read_text())
        path = self.directory / 'methods-review.json'
        review = json.loads(path.read_text())
        for limits in ([], ['tested sizes only']):
            with self.subTest(limits=limits):
                path.write_text(json.dumps({**review, 'limits': limits,
                                            'decision': 'accept_with_limits' if limits else 'accept'}))
                section = release.release_section(self.directory, approval_record, self.extras / 'machine-replay.json',
                                                  77, 1, 5, '2026-12-01T03:05:00Z', schema)
                self.assertEqual(limits or None, section['methods_review'].get('limits'))

    def test_tampered_extra_is_refused_and_leaves_no_draft(self):
        self.approve()

        class Altering(release.LocalStore):
            def upload(self, tag, path):
                super().upload(tag, path)
                if Path(path).name == 'approval.json':
                    (self._folder(tag) / 'assets/approval.json').write_text('{}')
        store = Altering(self.work / 'store')
        with self.assertRaisesRegex(release.TamperError, 'approval.json'):
            release.stage(store, self.directory, self.candidate, publish=True, log=lambda *_: None,
                          extras=sorted(self.extras.iterdir()))
        self.assertEqual({'tag_exists': False, 'release': None}, store.lookup(TAG))

    def test_an_extra_named_like_a_release_file_is_refused(self):
        clash = self.work / 'clash'
        clash.mkdir()
        (clash / 'edition.json').write_text('{}')
        with self.assertRaisesRegex(release.IncompleteError, 'collide'):
            release.stage(release.LocalStore(self.work / 'store'), self.directory, self.candidate,
                          log=lambda *_: None, extras=[clash / 'edition.json'])


class GitHubStoreTests(unittest.TestCase):
    """The gh commands, recorded by a fake runner. No network."""

    def setUp(self):
        self.calls = []
        self.releases = []
        self.refs = []

        def run(args):
            self.calls.append(args)
            if args[:2] == ['gh', 'api'] and 'matching-refs' in args[-1]:
                return json.dumps(self.refs)
            if args[:2] == ['gh', 'api'] and '/releases?' in args[-1]:
                page = int(args[-1].rsplit('=', 1)[1])
                return json.dumps(self.releases[(page - 1) * 100:page * 100])
            return ''
        self.store = release.GitHubStore('owner/repo', run=run)

    def test_lookup_pages_through_drafts(self):
        self.releases = [{'tag_name': f'other/{n}', 'draft': False, 'assets': [], 'target_commitish': 'x', 'id': n}
                         for n in range(150)]
        self.releases.append({'tag_name': TAG, 'draft': True, 'assets': [{'name': 'b'}, {'name': 'a'}],
                              'target_commitish': 'c' * 40, 'id': 999})
        found = self.store.lookup(TAG)
        self.assertEqual({'tag_exists': False, 'release': {'draft': True, 'assets': ['a', 'b'], 'target': 'c' * 40}},
                         found)
        self.assertIn(f'repos/owner/repo/releases?per_page=100&page=2', self.calls[-1][-1])

    def test_tag_lookup_needs_an_exact_ref(self):
        self.refs = [{'ref': f'refs/tags/{TAG}-old'}]
        self.assertFalse(self.store.lookup(TAG)['tag_exists'])
        self.refs.append({'ref': f'refs/tags/{TAG}'})
        self.assertTrue(self.store.lookup(TAG)['tag_exists'])

    def test_commands_create_drafts_and_never_clobber(self):
        self.store.create_draft(TAG, 'c' * 40, TAG, 'notes')
        self.store.upload(TAG, Path('/tmp/x/file.tar'))
        self.store.download(TAG, 'file.tar', Path('/tmp/y'))
        self.store.publish(TAG)
        flat = [part for call in self.calls for part in call]
        self.assertIn('--draft', self.calls[0])
        self.assertEqual(['--target', 'c' * 40], self.calls[0][self.calls[0].index('--target'):][:2])
        self.assertNotIn('--clobber', flat)
        self.assertEqual(['gh', 'release', 'edit', TAG, '--repo', 'owner/repo', '--draft=false'], self.calls[-1])

    def test_delete_refuses_a_published_release(self):
        self.releases = [{'tag_name': TAG, 'draft': False, 'assets': [], 'target_commitish': 'x', 'id': 7}]
        with self.assertRaises(release.DuplicateReleaseError):
            self.store.delete_draft(TAG)
        self.releases[0]['draft'] = True
        self.store.delete_draft(TAG)
        self.assertEqual(['gh', 'api', '-X', 'DELETE', 'repos/owner/repo/releases/7'], self.calls[-1])

    def test_store_specification(self):
        self.assertIsInstance(release.open_store('github:owner/repo'), release.GitHubStore)
        with self.assertRaises(release.ReleaseError):
            release.open_store('s3:bucket')


if __name__ == '__main__':
    unittest.main()
