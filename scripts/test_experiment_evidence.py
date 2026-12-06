"""Regression tests for article claims, input closure, durable replay and CI status."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import experiment_ci as ci
import experiment_evidence as evidence
from archive_experiment_evidence import archive
from replay_experiment_evidence import verify_package

ROOT = Path(__file__).resolve().parents[1]
STUDY = 'experiment-council-handover'


class ArticleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / '_drafts').mkdir()
        (self.root / 'methodology' / STUDY).mkdir(parents=True)
        self.article = self.root / '_drafts' / (STUDY + '.md')
        self.article.write_text((ROOT / '_drafts' / (STUDY + '.md')).read_text())
        self.spec = self.root / 'methodology' / STUDY / 'claims.json'
        self.spec.write_text((ROOT / 'methodology' / STUDY / 'claims.json').read_text())
        self.result = json.loads((ROOT / 'methodology' / STUDY / 'result.json').read_text())

    def test_reference_values_units_and_denominators(self):
        bindings = evidence.verify_article(self.root, STUDY, self.result)
        self.assertEqual(36, len(bindings))
        self.assertEqual('2 of 5 maintenance cases', bindings[0]['expected'])
        self.assertEqual(5, bindings[0]['denominator'])
        self.assertEqual('5 of 5 maintenance cases', bindings[2]['expected'])

    def test_three_of_five_in_excerpt_is_rejected_with_editor_diagnostic(self):
        self.article.write_text(self.article.read_text().replace('2 of 5 maintenance cases', '3 of 5 maintenance cases', 1))
        with self.assertRaisesRegex(ValueError, r'_drafts/experiment-council-handover.md \[excerpt\] field retire_both_joint_ready: expected.*2 of 5.*observed.*3 of 5') as rejected:
            evidence.verify_article(self.root, STUDY, self.result)
        print(f"Stale-figure negative control: {rejected.exception}")

    def test_stale_table_cell_is_rejected(self):
        self.article.write_text(self.article.read_text().replace('2 of 5 outgoing voters', '3 of 5 outgoing voters', 1))
        with self.assertRaisesRegex(ValueError, r'old_count.*expected.*2 of 5.*observed.*3 of 5'):
            evidence.verify_article(self.root, STUDY, self.result)

    def test_wrong_denominator_and_units_are_rejected(self):
        for old, new in [('2 of 5 maintenance cases', '2 of 7 maintenance cases'), ('2 of 5 maintenance cases', '2 of 5 validators')]:
            original = self.article.read_text()
            self.article.write_text(original.replace(old, new, 1))
            with self.assertRaises(ValueError):
                evidence.verify_article(self.root, STUDY, self.result)
            self.article.write_text(original)

    def test_broken_json_reference_is_rejected(self):
        spec = json.loads(self.spec.read_text())
        spec['claims']['retire']['field'] = 'missing.result'
        self.spec.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError, 'missing.result: broken reference'):
            evidence.verify_article(self.root, STUDY, self.result)

    def test_deleted_or_unknown_marker_cannot_silently_disable_check(self):
        original = self.article.read_text()
        for value in [original.replace("data-result='council:retire'", "class='retire'", 1), original.replace('council:retire', 'council:unknown', 1)]:
            self.article.write_text(value)
            with self.assertRaises(ValueError):
                evidence.verify_article(self.root, STUDY, self.result)

    def test_published_article_is_checked_after_draft_moves(self):
        (self.root / '_posts').mkdir()
        self.article.rename(self.root / '_posts' / ('2026-12-06-' + STUDY + '.md'))
        bindings = evidence.verify_article(self.root, STUDY, self.result)
        self.assertTrue(all(b['article'].startswith('_posts/') for b in bindings))

    def test_manifest_covers_non_python_inputs_and_rendering(self):
        inputs = evidence.input_files(ROOT, (STUDY, 'experiment-wrapped-key-lengths', 'experiment-penguin-islands'))
        for path in ['methodology/experiment-council-handover/main.go', 'methodology/experiment-council-handover/go.sum',
                     'methodology/experiment-council-handover/pilot/main.go', 'methodology/experiment-council-handover/pilot/go.mod',
                     'methodology/experiment-wrapped-key-lengths/measure.mjs', 'methodology/experiment-penguin-islands/penguins.csv',
                     '_drafts/experiment-council-handover.md', '.github/workflows/experiments.yml',
                     'methodology/schemas/protocol.schema.json', 'methodology/schemas/examples/edition.valid.json']:
            self.assertIn(path, inputs)
            self.assertEqual(evidence.digest(ROOT / path), inputs[path])



SCHEMAS = ROOT / 'methodology' / 'schemas'
# Each invalid example must fail, and the first message must name this JSON path.
INVALID_EXAMPLES = {
    'claims.invalid-bound-without-primary.json': '$.primary:',
    'claims.invalid-ratio-without-denominator.json': "$.claims.retire: missing required key 'denominator'",
    'protocol.invalid-class.json': '$.class:',
    'protocol.invalid-unknown-key.json': "$: unknown key 'registered_by'",
    'edition.invalid-float.json': '$.edition.case_ledger.planned: expected integer, found number',
    'edition.invalid-digest.json': '$.edition.article.sha256:',
    'edition.invalid-off-actions-run-without-receipt.json': '$.edition.runs[1].receipt_sha256:',
    'case-ledger.invalid-completed-without-output.json': '$.output_sha256:',
    'case-ledger.invalid-case-id.json': '$.case_id:',
}


class SchemaTests(unittest.TestCase):
    def schema(self, name):
        return json.loads((SCHEMAS / f'{name}.schema.json').read_text())

    def example(self, name):
        return json.loads((SCHEMAS / 'examples' / name).read_text())

    def test_schemas_use_only_supported_keywords(self):
        names = sorted(path.name[:-len('.schema.json')] for path in SCHEMAS.glob('*.schema.json'))
        self.assertEqual(['case-ledger', 'claims', 'edition', 'protocol'], names)
        for name in names:
            evidence.check_schema(self.schema(name))
        for keyword in ('format', '$ref', 'if', 'maxLength', 'minProperties'):
            nested = {'type': 'object', 'properties': {'a': {'type': 'array', 'items': {keyword: 1}}}}
            with self.assertRaisesRegex(ValueError, r'\$\.properties\.a\.items uses unsupported keyword'):
                evidence.check_schema(nested)

    def test_every_schema_has_one_valid_and_at_least_two_invalid_examples(self):
        for name in ('claims', 'protocol', 'edition', 'case-ledger'):
            self.assertTrue((SCHEMAS / 'examples' / f'{name}.valid.json').is_file(), name)
            invalid = list((SCHEMAS / 'examples').glob(f'{name}.invalid-*.json'))
            self.assertGreaterEqual(len(invalid), 2, name)
            self.assertTrue(all(path.name in INVALID_EXAMPLES for path in invalid), name)

    def test_valid_examples_pass(self):
        for path in sorted((SCHEMAS / 'examples').glob('*.valid.json')):
            evidence.validate(json.loads(path.read_text()), self.schema(path.name.split('.')[0]))

    def test_invalid_examples_fail_and_name_the_json_path(self):
        for name, expected in INVALID_EXAMPLES.items():
            with self.subTest(name):
                errors = evidence.schema_errors(self.example(name), self.schema(name.split('.')[0]))
                self.assertTrue(errors)
                self.assertTrue(errors[0].startswith(expected), errors)

    def test_cross_plan_additions_are_accepted(self):
        protocol = self.example('protocol.valid.json')
        protocol['data_exposure'] = 'partly_scored'
        protocol['inclusion'].update(kind='fixed_cases', grid=None,
                                     cases=[{'case_id': 'split-1', 'split': 'holdout', 'params': {'k': 3}}])
        evidence.validate(protocol, self.schema('protocol'))
        del protocol['inclusion']['cases']
        self.assertIn("$.inclusion: missing required key 'cases'", evidence.schema_errors(protocol, self.schema('protocol')))
        edition = self.example('edition.valid.json')
        edition['edition']['runs'].append({**edition['edition']['runs'][0], 'run_id': None, 'host': {'kind': 'codespace'},
                                           'role': 'replication', 'note': 'Second editor replay in a Codespace'})
        evidence.validate(edition, self.schema('edition'))
        edition['release'] = {
            'tag': 'edition/experiment-example/v1.0',
            'asset': {'name': 'edition.tar.gz', 'sha256': 'e' * 64, 'bytes': 1},
            'machine_replay': {'run_id': '1', 'attempt': 1, 'matched': True, 'at': '2026-12-10T00:00:00Z'},
            'methods_review': {'reviewer': 'second-editor', 'decision': 'accept', 'edition_digest': edition['edition_digest'],
                               'replay_evidence': 'run 1', 'at': '2026-12-10T00:00:00Z', 'consent_to_credit': True},
            'editorial_approval': {'authors': ['author-one', 'author-two'], 'approver': 'second-editor', 'decision': 'approve',
                                   'edition_digest': edition['edition_digest'], 'deployment_id': None, 'at': '2026-12-10T00:00:00Z'},
            'published_at': None, 'superseded_by': None}
        evidence.validate(edition, self.schema('edition'))
        edition['release']['editorial_approval']['authors'] = 'author-one'
        with self.assertRaisesRegex(ValueError, r'\$\.release\.editorial_approval\.authors: expected array'):
            evidence.validate(edition, self.schema('edition'))

    def test_protocol_class_rules(self):
        protocol = self.example('protocol.valid.json')
        protocol['prior_exploration'] = ''
        self.assertIn('$.prior_exploration: shorter than 1 character(s)', evidence.schema_errors(protocol, self.schema('protocol')))
        protocol['class'] = 'confirmatory'
        self.assertIn("$.oracle: missing required key 'independent_because'", evidence.schema_errors(protocol, self.schema('protocol')))
        protocol.update({'class': 'exploratory'})
        evidence.validate(protocol, self.schema('protocol'))

    def test_valid_edition_example_carries_its_canonical_digest(self):
        # The definition in methodology/schemas/README.md: UTF-8 bytes of sorted, compact JSON.
        edition = self.example('edition.valid.json')
        canonical = json.dumps(edition['edition'], sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        self.assertEqual(hashlib.sha256(canonical.encode('utf-8')).hexdigest(), edition['edition_digest'])

    def test_json_types_are_strict(self):
        self.assertEqual(['$: expected integer, found boolean'], evidence.schema_errors(True, {'type': 'integer'}))
        self.assertEqual(['$: expected integer, found number'], evidence.schema_errors(2.0, {'type': 'integer'}))
        self.assertEqual(['$: expected 1, found true'], evidence.schema_errors(True, {'const': 1}))
        self.assertEqual([], evidence.schema_errors(3, {'type': 'number', 'minimum': 1}))
        ambiguous = {'oneOf': [{'type': 'string'}, {'minLength': 1}]}
        self.assertEqual(['$: matches 2 alternatives of a oneOf, expected exactly one'], evidence.schema_errors('x', ambiguous))



def git(root, *args):
    return subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false',
                           *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


class ProtocolTests(unittest.TestCase):
    STUDY = 'experiment-example'
    V1 = f'methodology/{STUDY}/protocol/v1.json'

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / 'methodology/schemas').mkdir(parents=True)
        shutil.copy(SCHEMAS / 'protocol.schema.json', self.root / 'methodology/schemas')
        git(self.root, 'init', '-q', '-b', 'main')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'base')
        self.base = git(self.root, 'rev-parse', 'HEAD')
        self.protocol = json.loads((SCHEMAS / 'examples/protocol.valid.json').read_text())

    def write(self, path=None, **changes):
        target = self.root / (path or self.V1)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({**self.protocol, **changes}, indent=2) + '\n')
        return target

    def commit(self, message='change'):
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-qm', message)
        return git(self.root, 'rev-parse', 'HEAD')

    def main_is(self, commit):
        git(self.root, 'update-ref', 'refs/remotes/origin/main', commit)

    def fails(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            evidence.verify_protocols(self.root)

    def test_no_protocols(self):
        self.assertEqual([], evidence.verify_protocols(self.root))

    def test_protocol_is_registered_only_once_it_is_on_main(self):
        self.main_is(self.base)
        git(self.root, 'switch', '-qc', 'register')
        self.write()
        commit = self.commit('register v1')
        [record] = evidence.verify_protocols(self.root)
        self.assertEqual((self.V1, 1, 'retrospective', None), (record['path'], record['version'], record['class'], record['registered_by']))
        self.assertEqual(evidence.digest(self.root / self.V1), record['sha256'])
        self.main_is(commit)
        self.assertEqual(commit, evidence.verify_protocols(self.root)[0]['registered_by'])

    def test_fixups_inside_the_registering_branch_are_harmless(self):
        self.main_is(self.base)
        git(self.root, 'switch', '-qc', 'register')
        self.write()
        self.commit('draft')
        self.write(question='A sharper question?')
        self.commit('fix-up')
        evidence.verify_protocols(self.root)

    def test_registered_protocol_cannot_change_on_a_branch_or_on_main(self):
        self.write()
        registered = self.commit('register v1')
        self.main_is(registered)
        git(self.root, 'switch', '-qc', 'edit')
        self.write(question='Edited later?')
        self.fails(r'v1\.json: changed after it was registered on main by ' + registered)
        self.commit('edit')
        self.fails('changed after it was registered')
        # On main itself (no origin/main in the checkout) the edit is caught too.
        git(self.root, 'update-ref', '-d', 'refs/remotes/origin/main')
        self.fails('changed after it was registered')

    def test_registered_protocol_cannot_be_deleted(self):
        self.write()
        self.main_is(self.commit('register v1'))
        (self.root / self.V1).unlink()
        self.fails(r'v1\.json: deleted after it was registered')

    def test_branch_older_than_a_registration_does_not_need_its_file(self):
        git(self.root, 'switch', '-qc', 'older')
        git(self.root, 'switch', '-q', 'main')
        self.write()
        self.main_is(self.commit('register v1 on main'))
        git(self.root, 'switch', '-q', 'older')
        self.assertFalse((self.root / self.V1).exists())
        self.assertEqual([], evidence.verify_protocols(self.root))

    def test_one_commit_replay_checkout_passes(self):
        self.write()
        self.commit('Reconstruct archived inputs')
        self.assertEqual(1, len(evidence.verify_protocols(self.root)))

    def test_file_names_study_and_version(self):
        for path, changes, pattern in [
                (f'methodology/{self.STUDY}/protocol/v01.json', {}, 'must be named'),
                (f'methodology/{self.STUDY}/protocol/draft.json', {}, 'must be named'),
                ('methodology/experiment-other/protocol/v1.json', {}, r"\$\.study is 'experiment-example'"),
                (self.V1, {'version': 2}, r'\$\.version is 2 but the file is v1\.json'),
                (self.V1, {'class': 'pilot'}, r'\$\.class: "pilot" is not one of')]:
            with self.subTest(path=path, changes=changes):
                target = self.write(path, **changes)
                self.fails(pattern)
                shutil.rmtree(target.parents[1])

    def test_version_chain(self):
        first = self.write()
        self.write(f'methodology/{self.STUDY}/protocol/v3.json', version=3,
                   supersedes={'version': 2, 'sha256': 'a' * 64, 'reason': 'r', 'changes': ['c']})
        self.fails(r'versions \[1, 3\] must run 1, 2, 3')
        (self.root / f'methodology/{self.STUDY}/protocol/v3.json').unlink()
        v2 = f'methodology/{self.STUDY}/protocol/v2.json'
        self.write(v2, version=2)
        self.fails(r'v2\.json: \$\.supersedes must name v1\.json')
        self.write(v2, version=2, supersedes={'version': 1, 'sha256': 'a' * 64, 'reason': 'Amended', 'changes': ['question']})
        self.fails(r'\$\.supersedes\.sha256 is not the SHA-256 of v1\.json')
        self.write(v2, version=2, supersedes={'version': 1, 'sha256': evidence.digest(first), 'reason': 'Amended', 'changes': ['question']})
        self.assertEqual([1, 2], [p['version'] for p in evidence.verify_protocols(self.root)])
        self.write(supersedes={'version': 1, 'sha256': 'a' * 64, 'reason': 'r', 'changes': ['c']})
        self.fails(r'v1\.json: \$\.supersedes must be null in version 1')

    def test_inclusion_exclusions_and_exposure(self):
        inclusion = dict(self.protocol['inclusion'], kind='fixed_cases', grid=None,
                         cases=[{'case_id': 'C-retain'}, {'case_id': 'C-retain'}])
        self.write(inclusion=inclusion)
        self.fails(r'cases lists 2 cases; planned_cases is 10')
        self.fails(r"case_id repeats \['C-retain'\]")
        self.write(inclusion=dict(self.protocol['inclusion'], kind='sample'))
        self.fails(r'\$\.seed_derivation is required')
        self.write(exclusions=[{'id': 'X1', 'rule': 'a'}, {'id': 'X1', 'rule': 'b'}])
        self.fails(r"exclusions\[\]\.id repeats \['X1'\]")
        oracle = dict(self.protocol['oracle'], independent_because='A separate count')
        self.write(**{'class': 'confirmatory', 'oracle': oracle})
        evidence.verify_protocols(self.root)  # its input file does not exist yet
        data = self.root / self.protocol['inputs'][0]['path']
        data.write_text('{}')
        self.fails(r'\$\.data_exposure is required')
        self.write(**{'class': 'confirmatory', 'oracle': oracle, 'data_exposure': 'partly_scored'})
        evidence.verify_protocols(self.root)

    def test_non_json_constants_are_rejected(self):
        target = self.write()
        target.write_text(target.read_text().replace('"planned_cases": 10', '"planned_cases": NaN'))
        self.fails('NaN is not JSON')

    def test_protocols_of_unlisted_folders_join_the_input_closure(self):
        self.write('methodology/experiment-not-yet-coded/protocol/v1.json', study='experiment-not-yet-coded')
        inputs = evidence.input_files(self.root, ())
        self.assertIn('methodology/experiment-not-yet-coded/protocol/v1.json', inputs)

    def test_receipt_records_times_and_actors_outside_results(self):
        with patch.dict(os.environ, {'GITHUB_ACTOR': 'maintainer', 'GITHUB_TRIGGERING_ACTOR': 're-runner'}):
            receipt = evidence.make_receipt(ROOT, (), [], '2026-12-07T10:00:00Z', '2026-12-07T10:01:00Z')
        self.assertEqual(2, receipt['schema_version'])
        self.assertEqual(('2026-12-07T10:00:00Z', '2026-12-07T10:01:00Z', 'maintainer', 're-runner'),
                         (receipt['started_at'], receipt['completed_at'], receipt['actor'], receipt['triggering_actor']))
        self.assertEqual([], receipt['results'])
        self.assertRegex(evidence.utc_now(), r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$')


class StatusTests(unittest.TestCase):
    def needs(self, relevant=True, main=False, pilot=False):
        values = {'relevance': {'result': 'success', 'outputs': {'run': str(relevant).lower(), 'archive': str(main).lower(), 'pilot': str(pilot).lower()}}}
        for job in ['reproduce', 'developer_scenarios', 'pilot_regression']:
            values[job] = {'result': 'success' if relevant else 'skipped'}
        values['archive'] = {'result': 'success' if main else 'skipped'}
        values['broader_pilot'] = {'result': 'success' if pilot else 'skipped'}
        return values

    def test_article_only_and_figure_render_edits_are_relevant(self):
        for path in ['_drafts/new-study.md', '_posts/2026-01-01-study.md', '_includes/methodology-appendix.html', 'methodology/experiment-council-handover/go.sum', 'scripts/run_council_pilot.py', '_config.yml', '_data/methodology.yml', 'Gemfile', 'Gemfile.lock', 'scripts/build_methodology.rb']:
            self.assertTrue(ci.relevant([path]), path)

    def test_unrelated_edit_finishes_with_explicit_success(self):
        self.assertFalse(ci.relevant(['README.md']))
        self.assertIn('completed successfully', ci.final_status(self.needs(False)))

    def test_failed_or_cancelled_prerequisite_propagates(self):
        for job in ['relevance', 'reproduce', 'developer_scenarios', 'pilot_regression']:
            for result in ['failure', 'cancelled', 'skipped']:
                needs = self.needs()
                needs[job]['result'] = result
                with self.assertRaises(ValueError, msg=f'{job}: {result}'):
                    ci.final_status(needs)

    def test_main_archive_and_requested_pilot_are_required(self):
        self.assertIn('verified', ci.final_status(self.needs(main=True, pilot=True)))
        for job in ['archive', 'broader_pilot']:
            needs = self.needs(main=True, pilot=True)
            needs[job]['result'] = 'failure'
            with self.assertRaises(ValueError):
                ci.final_status(needs)

    def test_malformed_relevance_output_does_not_pass(self):
        needs = self.needs(False)
        needs['relevance']['outputs']['run'] = ''
        with self.assertRaises(ValueError):
            ci.final_status(needs)

    def test_workflow_is_unfiltered_read_only_on_prs_and_sha_pinned(self):
        source = (ROOT / '.github/workflows/experiments.yml').read_text()
        self.assertNotIn('    paths:', source)
        self.assertIn('if: always()', source)
        self.assertIn('  contents: read', source)
        self.assertIn("github.event_name == 'push'", source)
        import re
        actions = re.findall(r'uses: ([^\s]+)', source)
        self.assertTrue(actions)
        self.assertTrue(all(re.fullmatch(r'[^@]+@[a-f0-9]{40}', action) for action in actions))

    def test_ordinary_study_diff_still_archives(self):
        for paths in (['methodology/experiment-council-handover/main.go'], ['_drafts/new-study.md'],
                      ['methodology/evidence/' + 'a' * 40 + '/receipt.json', '_drafts/new-study.md']):
            self.assertEqual('true', ci.decide('push', paths, ci.relevant(paths))['archive'], paths)

    def test_archive_output_only_push_does_not_archive_again(self):
        paths = ['methodology/evidence/' + 'a' * 40 + '/receipt.json', '_data/experiment_evidence.json']
        self.assertTrue(ci.relevant(paths))
        self.assertEqual({'run': 'true', 'pilot': 'false', 'archive': 'false'}, ci.decide('push', paths, True))
        self.assertEqual('false', ci.decide('push', ['_data/experiment_evidence.json'], True)['archive'])

    def test_pull_requests_and_dispatches_never_archive(self):
        self.assertEqual('false', ci.decide('pull_request', ['_drafts/x.md'], True)['archive'])
        self.assertEqual('true', ci.decide('workflow_dispatch', [], True, 'council-handover-pilot')['pilot'])

    def artifact(self, members):
        import io, zipfile
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as bundle:
            for name, data in members.items():
                if isinstance(data, zipfile.ZipInfo):
                    bundle.writestr(data, b'target')
                else:
                    bundle.writestr(name, data)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / 'artifact.zip'
        path.write_bytes(buffer.getvalue())
        import hashlib
        return path, hashlib.sha256(buffer.getvalue()).hexdigest(), Path(temporary.name) / 'out'

    def test_artifact_with_producer_digest_unpacks(self):
        path, digest, out = self.artifact({'receipt.json': '{}', 'pilot/summary.json': '{}'})
        self.assertEqual(2, ci.unpack(path, 'sha256:' + digest, out))
        self.assertEqual('{}', (out / 'pilot/summary.json').read_text())

    def test_artifact_with_different_digest_is_rejected_before_unpacking(self):
        path, digest, out = self.artifact({'receipt.json': '{}'})
        other = ('0' if digest[0] != '0' else '1') + digest[1:]
        with self.assertRaisesRegex(ValueError, 'differs from the producer output'):
            ci.unpack(path, other, out)
        self.assertFalse(out.exists())
        with self.assertRaisesRegex(ValueError, 'not a SHA-256'):
            ci.unpack(path, '', out)

    def test_unsafe_artifact_members_are_rejected(self):
        import zipfile
        link = zipfile.ZipInfo('link')
        link.external_attr = (0o120777 << 16)
        for members in ({'../escape': 'x'}, {'/absolute': 'x'}, {'a\\b': 'x'}, {'link': link}):
            path, digest, out = self.artifact(members)
            with self.assertRaisesRegex(ValueError, 'unsafe|symlink'):
                ci.unpack(path, digest, out)
            self.assertFalse(out.exists(), members)

    def test_archive_job_fetches_by_identity_deduplicates_and_queues(self):
        source = (ROOT / '.github/workflows/experiments.yml').read_text()
        archive_job = source.split('\n  archive:\n', 1)[1].split('\n  evidence:\n', 1)[0]
        self.assertNotIn('github.run_attempt', archive_job)
        self.assertIn('needs.reproduce.outputs.results-digest', archive_job)
        self.assertIn('needs.pilot_regression.outputs.pilot-digest', archive_job)
        self.assertIn('archive_experiment_evidence.py --skip-identical', archive_job)
        self.assertIn('queue: max', archive_job)
        self.assertIn('cancel-in-progress: false', archive_job)
        # The reproduce self-test keeps archiving without the flag.
        self.assertIn('python scripts/archive_experiment_evidence.py _experiment-results\n', source)


class PackageTests(unittest.TestCase):
    def test_archive_validates_source_and_result_and_detects_later_corruption(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            root.mkdir()
            (root / 'methodology/experiment-fixture').mkdir(parents=True)
            source = root / 'methodology/experiment-fixture/experiment.py'
            source.write_text('print("fixture")\n')
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            subprocess.run(['git', 'add', '.'], cwd=root, check=True)
            subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'fixture'], cwd=root, check=True)
            commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
            run = Path(temporary) / 'run'
            run.mkdir()
            raw = b'{"checks":{"control":true}}\n'
            (run / 'experiment-fixture.json').write_bytes(raw)
            import hashlib
            receipt = {'schema_version': 2, 'source_commit': commit, 'source_modified': False,
                       'inputs': {'methodology/experiment-fixture/experiment.py': evidence.digest(source)},
                       'results': [{'study': 'experiment-fixture', 'result_sha256': hashlib.sha256(raw).hexdigest(), 'controls': {'control': True}}]}
            (run / 'receipt.json').write_text(json.dumps(receipt))
            (root / '_data').mkdir()
            package = archive(run, root)
            self.assertEqual(commit, verify_package(package)['source_commit'])
            # Re-running the same source keeps the original variable receipt.
            receipt['run_id'] = 'later-attempt'
            (run / 'receipt.json').write_text(json.dumps(receipt))
            archive(run, root)
            self.assertNotIn('run_id', verify_package(package))
            # A late run must not relink a changed current method to old data.
            index = root / '_data/experiment_evidence.json'
            sentinel = {'experiment-fixture': {'source_commit': 'f' * 40}}
            index.write_text(json.dumps(sentinel))
            source.write_text('print("changed method")\n')
            archive(run, root)
            self.assertEqual(sentinel, json.loads(index.read_text()))

            (package / 'results/experiment-fixture.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                verify_package(package)
            receipt['source_modified'] = True
            (run / 'receipt.json').write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, 'clean checked-out'):
                archive(run, root)

    def test_pilot_bounds_fail_before_compiling(self):
        spec = importlib.util.spec_from_file_location('pilot', ROOT / 'scripts/run_council_pilot.py')
        pilot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pilot)
        from argparse import Namespace
        for changes in [dict(seeds=9), dict(seed_start=31, seeds=2), dict(ticks=41), dict(profile='reference', seed_start=1)]:
            args = Namespace(case='C', profile='explore', seed_start=0, seeds=1, ticks=12, output_dir=Path('/tmp/unused'), record_reference=False)
            for key, value in changes.items():
                setattr(args, key, value)
            with self.assertRaises(ValueError):
                pilot.run(args)

if __name__ == '__main__':
    unittest.main()
