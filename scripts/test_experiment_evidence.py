"""Regression tests for article claims, input closure, durable replay and CI status."""
import copy
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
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
        (self.root / 'methodology' / 'schemas').mkdir()
        shutil.copy(ROOT / 'methodology/schemas/claims.schema.json', self.root / 'methodology/schemas')
        self.result = json.loads((ROOT / 'methodology' / STUDY / 'result.json').read_text(), parse_float=Decimal)

    def test_reference_values_units_and_denominators(self):
        coverage = evidence.verify_article(self.root, STUDY, self.result)
        self.assertEqual(('bound', 'draft', ['retire', 'retain']), (coverage['status'], coverage['location'], coverage['primary']))
        bindings = coverage['records']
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
        post = self.root / '_posts' / ('2026-12-06-' + STUDY + '.md')
        self.article.rename(post)
        with self.assertRaisesRegex(ValueError, "must not carry the 'Experimental research draft' notice"):
            evidence.verify_article(self.root, STUDY, self.result)
        post.write_text('\n'.join(line for line in post.read_text().splitlines()
                                  if evidence.DRAFT_NOTICE not in line) + '\n')
        coverage = evidence.verify_article(self.root, STUDY, self.result)
        self.assertEqual('post', coverage['location'])
        self.assertTrue(all(b['article'].startswith('_posts/') for b in coverage['records']))

    def test_manifest_covers_non_python_inputs_and_rendering(self):
        inputs = evidence.input_files(ROOT, (STUDY, 'experiment-wrapped-key-lengths', 'experiment-penguin-islands'))
        for path in ['methodology/experiment-council-handover/main.go', 'methodology/experiment-council-handover/go.sum',
                     'methodology/experiment-council-handover/pilot/main.go', 'methodology/experiment-council-handover/pilot/go.mod',
                     'methodology/experiment-wrapped-key-lengths/measure.mjs', 'methodology/experiment-penguin-islands/penguins.csv',
                     '_drafts/experiment-council-handover.md', '.github/workflows/experiments.yml',
                     'methodology/schemas/protocol.schema.json', 'methodology/schemas/examples/edition.valid.json']:
            self.assertIn(path, inputs)
            self.assertEqual(evidence.digest(ROOT / path), inputs[path])



class ClaimsContractTests(unittest.TestCase):
    """Claim contract v2 (#124): mandatory, typed, status-bearing claim files."""
    EXAMPLE = 'experiment-example'
    BODY = """
> **Experimental research draft.** Prepared with AI research and writing assistance.

Retiring early kept a joint majority in <span data-result="ex:ready">2 of 5 maintenance cases</span>.

| Case | Verdict |
| --- | --- |
| C | Pending |
| F | Joint majority |
{: data-result-table="ex:cases"}
"""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')
        self.result = {'cases': [{'id': 'C', 'won': False}, {'id': 'F', 'won': True}],
                       'reported': {'ready': ['F', 'G'], 'pairs': 5, 'share': '2/5', 'delta': Decimal('-1.25'),
                                    'big': 7135, 'trials': 10000}}
        self.spec = {'schema_version': 2, 'study': self.EXAMPLE, 'article_slug': self.EXAMPLE, 'prefix': 'ex',
                     'status': 'bound', 'primary': ['ready'],
                     'claims': {'ready': {'type': 'ratio', 'field': 'reported.ready', 'denominator': 'reported.pairs',
                                          'unit': 'maintenance cases', 'uses': {'title': 1, 'excerpt': 1, 'body': 1},
                                          'domain': 'five specified maintenance cases'},
                                'c': {'type': 'boolean', 'field': 'cases.0.won', 'uses': {},
                                      'labels': {'true': 'Joint majority', 'false': 'Pending'}},
                                'f': {'type': 'boolean', 'field': 'cases.1.won', 'uses': {},
                                      'labels': {'true': 'Joint majority', 'false': 'Pending'}}},
                     'tables': {'cases': {'header': ['Case', 'Verdict'], 'rows': [['C', {'claim': 'c'}], ['F', {'claim': 'f'}]]}},
                     'context_numerals': {'title': [], 'subtitle': [{'text': 'seven', 'reason': 'model size'}], 'excerpt': []}}
        self.front = {'title': 'Retiring Early Held in 2 of 5 maintenance cases',
                      'subtitle': 'A seven-node model of a validator handover.',
                      'excerpt': 'It held in <span data-result=\'ex:ready\'>2 of 5 maintenance cases</span>.'}
        self.write()

    def write(self, spec=None, front=None, body=None, study=None, place='_drafts/experiment-example.md', tags='experiments'):
        study = study or self.EXAMPLE
        spec = self.spec if spec is None else spec
        (self.root / 'methodology' / study).mkdir(parents=True, exist_ok=True)
        (self.root / 'methodology' / study / 'claims.json').write_text(json.dumps(spec, indent=2))
        front = {**self.front, **(front or {})}
        lines = ['---', *(f'{key}: {json.dumps(value, ensure_ascii=False)}' for key, value in front.items()),
                 f'slug: {front.get("slug", study)}', f'tags: [{tags}]', '---']
        (self.root / place).write_text('\n'.join(lines) + (self.BODY if body is None else body))

    def check(self, study=None):
        return evidence.verify_article(self.root, study or self.EXAMPLE, self.result)

    def fails(self, pattern, study=None):
        with self.assertRaisesRegex(ValueError, pattern):
            self.check(study)

    def changed(self, **claim):
        spec = copy.deepcopy(self.spec)
        spec['claims']['ready'].update(claim)
        return spec

    def test_bound_example_records_every_region_and_the_table(self):
        coverage = self.check()
        self.assertEqual(['title', 'excerpt', 'body'], [r['region'] for r in coverage['records']])
        self.assertEqual({'cases': {'header': ['Case', 'Verdict'], 'rows': [['C', 'Pending'], ['F', 'Joint majority']]}},
                         coverage['tables'])
        self.assertEqual(2, coverage['records'][0]['value'])

    def test_existing_records_render_as_archived(self):
        archived = json.loads((ROOT / 'methodology/evidence/dbd28d5fc2c8191eeee63ac8b548a77ff1f99c85/receipt.json').read_text())
        for entry in archived['results']:
            if not entry['verified_article_values']:
                continue  # bound after that receipt (raft-handover-trace in A3)
            result = json.loads((ROOT / 'methodology' / entry['study'] / 'result.json').read_text(), parse_float=Decimal)
            records = evidence.verify_article(ROOT, entry['study'], result)['records']
            # A later batch may bind more values (A10 completed the partial studies); every archived one still renders.
            current = [(b['region'], b['claim'], b['expected']) for b in records]
            for archived_record in [(b['region'], b['claim'], b['expected']) for b in entry['verified_article_values']]:
                self.assertIn(archived_record, current, entry['study'])
                current.remove(archived_record)

    def test_missing_claim_file_fails(self):
        (self.root / 'methodology' / self.EXAMPLE / 'claims.json').unlink()
        self.fails('every registered study needs a claims.json')

    def test_frozen_status_sets(self):
        for status, pattern in (('legacy_unbound', 'legacy_unbound is only allowed'), ('partial', 'partial is only allowed')):
            self.write(spec={**self.spec, 'status': status, 'primary': []})
            self.fails(pattern)
        # A10 emptied both sets. The rules stay, so the legacy path is tested on a patched set.
        legacy = 'experiment-penguin-islands'
        self.enterContext(patch.object(evidence, 'LEGACY_UNBOUND', frozenset({legacy})))
        stub = {'schema_version': 2, 'study': legacy, 'article_slug': legacy, 'prefix': 'penguin-islands',
                'status': 'legacy_unbound', 'primary': [], 'claims': {}}
        self.front['excerpt'] = 'A plain excerpt.'
        self.write(spec=stub, study=legacy, place=f'_drafts/{legacy}.md', body='\nNo markers. 153 losses.\n')
        coverage = self.check(legacy)
        self.assertEqual(('legacy_unbound', []), (coverage['status'], coverage['records']))
        self.write(spec={**stub, 'claims': {'x': self.spec['claims']['c']}}, study=legacy, place=f'_drafts/{legacy}.md', body='\n')
        self.fails('a legacy_unbound stub has an empty claims object', legacy)
        self.write(spec=stub, study=legacy, place=f'_drafts/{legacy}.md', body='\n<span data-result="penguin-islands:x">1</span>\n')
        self.fails('a legacy_unbound article may not carry result markers', legacy)
        (self.root / f'_drafts/{legacy}.md').rename(self.root / f'_posts/2026-12-06-{legacy}.md')
        self.write(spec=stub, study=legacy, place=f'_posts/2026-12-06-{legacy}.md', body='\n')
        self.fails('a published research article must be bound', legacy)

    def test_slug_identity_and_single_location(self):
        self.write(spec={**self.spec, 'article_slug': 'experiment-other'})
        self.fails(r"\$\.article_slug must equal the study name")
        self.write(front={'slug': 'experiment-renamed'})
        self.fails('front-matter slug .experiment-renamed. differs from the file name')
        self.write()
        self.write(place='_posts/2026-12-06-experiment-example.md')
        self.fails('expected one draft or published article, found 2')
        (self.root / '_posts/2026-12-06-experiment-example.md').unlink()
        (self.root / '_drafts/experiment-example.md').rename(self.root / '_drafts/renamed-study.md')
        self.fails('expected one draft or published article, found 0')

    def test_tag_and_published_draft_notice(self):
        self.write(tags='governance')
        self.fails('must carry the tag experiments')
        self.write(place='_posts/2026-12-06-experiment-example.md')
        (self.root / '_drafts/experiment-example.md').unlink()
        self.fails("must not carry the 'Experimental research draft' notice")
        self.write(place='_posts/2026-12-06-experiment-example.md', body=self.BODY.replace('Experimental research draft', 'Edited'))
        self.assertEqual('post', self.check()['location'])

    def test_research_article_scan(self):
        (self.root / '_drafts/essay.md').write_text('---\ntitle: "An Essay with 3 Numbers"\ntags: [essays]\n---\nIn 2018, 42 people.\n')
        (self.root / 'methodology/folding-schemes-without-romance').mkdir()
        (self.root / 'methodology/folding-schemes-without-romance/notes.md').write_text('notes')
        (self.root / '_posts/2026-04-01-folding-schemes-without-romance.md').write_text('---\ntitle: "Folding"\n---\nBody.\n')
        self.assertEqual([], evidence.unregistered_research_articles(self.root, (self.EXAMPLE,)))
        self.assertFalse(evidence.is_research_article(self.root, self.root / '_drafts/essay.md', (self.EXAMPLE,)))
        (self.root / '_drafts/tagged.md').write_text('---\ntitle: "T"\ntags: [research, experiments]\n---\nBody.\n')
        (self.root / '_posts/2026-12-01-marked.md').write_text('---\ntitle: "M"\n---\n<span data-result="x:y">1</span>\n')
        (self.root / '_drafts/experiment-unlisted.md').write_text('---\ntitle: "U"\n---\nBody.\n')
        problems = evidence.unregistered_research_articles(self.root, (self.EXAMPLE,))
        self.assertEqual(3, len(problems), problems)
        self.assertIn('_drafts/tagged.md: research article (tag experiments)', problems[1])
        self.assertIn('data-result attribute', problems[2])

    def test_changed_number_in_title_excerpt_or_table_fails(self):
        self.write(front={'title': 'Retiring Early Held in 3 of 5 maintenance cases'})
        self.fails(r'\[title\] field reported\.ready: expected 1 × .2 of 5 maintenance cases.; found it 0 time')
        self.write(front={'excerpt': 'It held in <span data-result=\'ex:ready\'>3 of 5 maintenance cases</span>.'})
        self.fails(r'\[excerpt\] field reported\.ready')
        self.write(body=self.BODY.replace('| F | Joint majority |', '| F | Pending |'))
        self.fails("table 'cases' differs from its binding")

    def test_swapped_cells_and_rows_fail(self):
        self.write(body=self.BODY.replace('| C | Pending |', '| Pending | C |'))
        self.fails("table 'cases' differs")
        self.write(body=self.BODY.replace('| C | Pending |\n| F | Joint majority |', '| F | Joint majority |\n| C | Pending |'))
        self.fails("table 'cases' differs")

    def test_unbound_numbers_in_headline_regions_fail(self):
        for region, text, pattern in (
                ('title', 'Retiring Early Held in 2 of 5 maintenance cases, Twice', r"\[title\]: unbound number\(s\) \['twice'\]"),
                ('subtitle', 'A seven-node model with 3 racks.', r"\[subtitle\]: unbound number\(s\) \['3'\]"),
                ('excerpt', 'In 2018 it held in <span data-result=\'ex:ready\'>2 of 5 maintenance cases</span>.', r"\[excerpt\]: unbound number\(s\) \['2018'\]"),
                ('subtitle', 'A model of a validator handover.', r"context_numerals\.subtitle lists \['seven'\]")):
            with self.subTest(region=region, text=text):
                self.write(front={region: text})
                self.fails(pattern)

    def test_title_takes_no_markup(self):
        self.write(front={'title': 'Held in <span data-result="ex:ready">2 of 5 maintenance cases</span>'})
        self.fails('the title takes no markup')

    def test_typed_rendering(self):
        cases = [({'type': 'count', 'field': 'reported.big', 'unit': 'trials', 'display': {'grouping': True}}, '7,135 trials'),
                 ({'type': 'ratio', 'field': 'reported.big', 'denominator': 'reported.trials', 'unit': 'trials',
                   'display': {'grouping': True}}, '7,135 of 10,000 trials'),
                 ({'type': 'percent', 'field': 'reported.big', 'denominator': 'reported.trials', 'unit': 'of trials',
                   'rounding': {'mode': 'half_even', 'places': 1}}, '71.4% of trials'),
                 ({'type': 'percent', 'field': 'reported.big', 'denominator': 'reported.trials', 'unit': 'of trials',
                   'rounding': {'mode': 'exact', 'places': 2}}, '71.35% of trials'),
                 ({'type': 'percent', 'field': 'reported.big', 'denominator': 'reported.trials', 'unit': 'trials',
                   'rounding': {'mode': 'half_even', 'places': 1},
                   'display': {'grouping': True, 'template': '{value}% of {denominator} {unit}'}}, '71.4% of 10,000 trials'),
                 ({'type': 'percent', 'field': 'reported.big', 'denominator': 'reported.share', 'unit': 'x',
                   'rounding': {'mode': 'half_even', 'places': 0}, 'display': {'template': '{value}% of {denominator}'}}, ValueError),
                 ({'type': 'number', 'field': 'reported.share', 'unit': 'of the pairs', 'rounding': {'mode': 'exact', 'places': 1}}, '0.4 of the pairs'),
                 ({'type': 'number', 'field': 'reported.delta', 'unit': 'units', 'rounding': {'mode': 'half_up', 'places': 1}}, '−1.3 units'),
                 ({'type': 'number', 'field': 'reported.delta', 'unit': 'units', 'rounding': {'mode': 'down', 'places': 1}}, '−1.2 units'),
                 ({'type': 'number', 'field': 'reported.big', 'unit': 'units', 'rounding': {'mode': 'exact', 'places': 0},
                   'display': {'sign': 'always'}}, '+7135 units'),
                 ({'type': 'count', 'field': 'reported.ready', 'unit': 'validators', 'display': {'style': 'words'}}, 'two validators'),
                 ({'type': 'count', 'field': 'reported.big', 'unit': 'x', 'display': {'style': 'words', 'template': '{value}'}}, ValueError),
                 ({'type': 'number', 'field': 'reported.delta', 'unit': 'units', 'rounding': {'mode': 'exact', 'places': 1}}, ValueError),
                 ({'type': 'label', 'field': 'cases.0.id', 'labels': {'F': 'Fox'}}, ValueError),
                 ({'type': 'label', 'field': 'cases.1.id', 'labels': {'F': 'Fox'}}, 'Fox'),
                 ({'type': 'label', 'field': 'cases.1.id'}, 'F'),
                 ({'type': 'label', 'field': 'reported.pairs'}, '5'),
                 ({'type': 'boolean', 'field': 'cases.1.id', 'labels': {'true': 'y', 'false': 'n'}}, ValueError),
                 ({'type': 'count', 'field': 'reported.share', 'unit': 'x'}, ValueError),
                 ({'type': 'count', 'field': 'reported.big', 'unit': 'x', 'display': {'template': '{value} {total}'}}, ValueError)]
        for claim, expected in cases:
            with self.subTest(claim=claim):
                if expected is ValueError:
                    with self.assertRaises(ValueError):
                        evidence.render_claim(claim, self.result)
                else:
                    self.assertEqual(expected, evidence.render_claim(claim, self.result)[0])
        self.assertEqual(['seventy-one', 'twenty', 'zero'], [evidence.number_word(n) for n in (71, 20, 0)])
        with self.assertRaisesRegex(ValueError, 'parse_float=decimal.Decimal'):
            evidence.render_claim({'type': 'number', 'field': 'x', 'unit': 'u', 'rounding': {'mode': 'exact', 'places': 1}}, {'x': 1.5})

    def test_wrong_rounding_places_fail(self):
        spec = self.changed(type='percent', unit='of maintenance cases', rounding={'mode': 'exact', 'places': 1},
                            display={'template': '{value}% {unit}'})
        spec['claims']['ready']['uses'] = {'body': 1}
        self.write(spec=spec, front={'title': 'Retiring Early', 'excerpt': 'No result here.'},
                   body='\n<span data-result="ex:ready">40% of maintenance cases</span>\n')
        self.fails(r"expected 1 × '40\.0% of maintenance cases'")

    def test_primary_claim_must_show_unit_and_denominator(self):
        self.write(spec=self.changed(display={'template': '{value} of {denominator}'}))
        self.fails("primary claim 'ready': its displayed text must include the unit")
        self.write(spec=self.changed(display={'template': '{value} {unit}'}))
        self.fails("must include the denominator")
        spec = copy.deepcopy(self.spec)
        spec['primary'] = []
        self.write(spec=spec)
        self.fails(r'\$\.primary: fewer than 1 item')
        del self.spec['claims']['ready']['domain']
        self.write()
        self.fails("primary claim 'ready' needs a domain")

    def test_tables_must_be_bound_declared_or_marked(self):
        self.write(body=self.BODY + '\n| Input | Value |\n| --- | --- |\n| racks | 3 |\n')
        self.fails('every table in a bound article needs')
        self.write(spec={**self.spec, 'context_tables': ['inputs']},
                   body=self.BODY + '\n| Input | Value |\n| --- | --- |\n| racks | 3 |\n{: data-result-table="ex:inputs"}\n')
        self.check()
        self.write(body=self.BODY.split('| Case')[0])
        self.fails("table 'cases' of methodology/experiment-example/claims.json is not marked")
        self.write(body=self.BODY.replace('| C | Pending |', '| C \\| D | Pending |'))
        self.fails('no escaped pipe')
        self.write(body=self.BODY.replace('ex:cases', 'other:cases'))
        self.fails("does not use the prefix 'ex'")

    def test_figures_need_a_bound_data_table_or_illustration(self):
        self.write(body=self.BODY + '\n<figure><img src="a.svg" alt=""></figure>\n')
        self.fails('every figure in a bound article needs data-result-figure')
        self.write(body=self.BODY + '\n<figure data-result-figure="illustration"><img src="a.svg" alt=""></figure>\n')
        self.check()
        self.write(spec={**self.spec, 'figures': {'wraps': {'data_table': 'cases'}}},
                   body=self.BODY + '\n<figure data-result-figure="wraps"><img src="a.svg" alt=""></figure>\n')
        self.check()
        self.write(spec={**self.spec, 'figures': {'wraps': {'data_table': 'missing'}}})
        self.fails("figure 'wraps' names data table 'missing', which is not a bound table")

    def test_numeral_tokens(self):
        self.assertEqual(['1,025th', '24', 'seven', '70.7%', '+2.5', '−1.5', 'Fifty-four', 'twice'],
                         evidence.numeral_tokens('the 1,025th entry, 24-Byte, seven-node, 70.7%, +2.5 to −1.5; Fifty-four losses twice'))
        self.assertEqual([], evidence.numeral_tokens('v3.6.0 someone often'))


class RaftHandoverBindingTests(unittest.TestCase):
    """A3 (#124): raft-handover-trace is bound, with number words, labels, a positional table and `reported` lists."""
    STUDY = 'experiment-raft-handover-trace'

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas', f'methodology/{self.STUDY}'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / self.STUDY / name, self.root / 'methodology' / self.STUDY)
        self.article = self.root / '_drafts' / f'{self.STUDY}.md'
        self.source = (ROOT / '_drafts' / f'{self.STUDY}.md').read_text(encoding='utf-8')
        self.article.write_text(self.source, encoding='utf-8')

    def result(self):
        return json.loads((self.root / 'methodology' / self.STUDY / 'result.json').read_text(), parse_float=Decimal)

    def check(self):
        return evidence.verify_article(self.root, self.STUDY, self.result())

    def edit(self, old, new):
        self.assertEqual(1, self.source.count(old), old)
        self.article.write_text(self.source.replace(old, new), encoding='utf-8')

    def test_bound_with_words_and_positional_table(self):
        coverage = self.check()
        self.assertEqual(('bound', ['retire', 'retain']), (coverage['status'], coverage['primary']))
        expected = {r['claim']: r['expected'] for r in coverage['records']}
        self.assertEqual({'retire': 'two of five maintenance choices', 'retain': 'five of five maintenance choices',
                          'stored-title': 'Four', 'stored-excerpt': 'Four incoming validators', 'stored-all': 'all four',
                          'waiting': 'three maintenance windows', 'waiting-body': 'three waiting cases'}, expected)
        rows = coverage['tables']['outcomes']['rows']
        self.assertEqual(15, sum(len(row) for row in rows))
        self.assertEqual(['A', 'Index 3. None had applied the exit.', 'Index 4. B, C, F and G had applied it.'], rows[0])
        self.assertEqual(['F', 'Index 4. A, B, C and G had applied it.', 'Index 4. A, B, C and G had applied it.'], rows[3])
        self.assertNotIn(self.STUDY, evidence.LEGACY_UNBOUND | evidence.PARTIAL)

    def test_reported_lists_recount_from_summary(self):
        result = json.loads((ROOT / 'methodology' / self.STUDY / 'result.json').read_text())
        summary, reported = result['summary'], result['reported']
        cid = lambda r: f"{r['maintenance']}-{'retain-e' if r['retain_e'] else 'retire-both'}"
        self.assertEqual([cid(r) for r in summary if not r['retain_e'] and not r['leader_committed_exit']], reported['retire_both_waiting'])
        self.assertEqual([cid(r) for r in summary if not r['retain_e'] and r['leader_committed_exit']], reported['retire_both_completed'])
        self.assertEqual([cid(r) for r in summary if r['retain_e'] and r['leader_committed_exit']], reported['retain_e_completed'])
        self.assertEqual({4}, {len(r['incoming_members_that_stored_exit']) for r in summary})
        self.assertIs(True, result['checks']['reported_lists_match_case_list'])

    def test_changed_excerpt_count_fails(self):
        self.edit(">three maintenance windows<", ">two maintenance windows<")
        self.fails(r"\[excerpt\] field reported\.retire_both_waiting")

    def test_swapped_rows_fail(self):
        a = '| A | Index 3. None had applied the exit. | Index 4. B, C, F and G had applied it. |'
        f = '| F | Index 4. A, B, C and G had applied it. | Index 4. A, B, C and G had applied it. |'
        swapped = self.source.replace(a, '\0').replace(f, a).replace('\0', f)
        self.article.write_text(swapped, encoding='utf-8')
        self.fails("table 'outcomes' differs")

    def test_hand_edited_reported_list_fails(self):
        path = self.root / 'methodology' / self.STUDY / 'result.json'
        result = json.loads(path.read_text())
        result['reported']['retire_both_waiting'].pop()
        path.write_text(json.dumps(result, indent=2) + '\n')
        self.fails(r"field reported\.retire_both_waiting: expected 1 × 'two maintenance windows'")

    def test_removed_table_attribute_fails(self):
        self.edit('{: data-result-table="raft-handover-trace:outcomes"}\n', '')
        self.fails('every table in a bound article needs')

    def test_title_number_must_stay_bound(self):
        self.edit('title: "Four Replicas', 'title: "Five Replicas')
        self.fails(r"\[title\] field reported\.incoming_members_storing_exit_in_every_case: expected 1 × 'Four'")

    def test_capitalize(self):
        claim = {'type': 'count', 'field': 'n', 'unit': 'replicas', 'display': {'style': 'words', 'capitalize': True}}
        self.assertEqual('Four replicas', evidence.render_claim(claim, {'n': 4})[0])
        self.assertEqual('four replicas', evidence.render_claim({**claim, 'display': {'style': 'words'}}, {'n': 4})[0])

    def fails(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            self.check()


class BatchTwoBindingTests(unittest.TestCase):
    """A6 (#124): apportionment, maine-ranked-choice and council-voting-power are bound."""
    # (study, headline edit, expected failure, table cell edit)
    CASES = {
        'experiment-apportionment': (
            ('In <span data-result=\'apportionment:enlargements\'>4,872', 'In <span data-result=\'apportionment:enlargements\'>4,873'),
            r"\[excerpt\] field transitions",
            ('| 8 | 0, 1, 5 | 16, 18, 26 | 0, 2, 6 |', '| 8 | 0, 1, 5 | 16, 18, 26 | 1, 2, 5 |')),
        'experiment-maine-ranked-choice': (
            ('how one candidate’s 142,440 votes', 'how one candidate’s 142,441 votes'),
            r"\[subtitle\] field denominator_comparison\.final_round_continuing\.numerator",
            ('| Jared Golden | 132,013 | +10,427 | 142,440 |', '| Jared Golden | 132,013 | +10,427 | 142,441 |')),
        'experiment-council-voting-power': (
            ("council-voting-power:lu-pivotal'>12 of 720", "council-voting-power:lu-pivotal'>13 of 720"),
            r"\[excerpt\] field rules\.other_qualified_majority\.members\.LU\.pivotal_orders",
            ('| Luxembourg | 0 | 1 | 0 | 12 |', '| Luxembourg | 0 | 1 | 12 | 0 |')),
    }

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')

    def load(self, study):
        (self.root / 'methodology' / study).mkdir()
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / study / name, self.root / 'methodology' / study)
        source = (ROOT / '_drafts' / f'{study}.md').read_text(encoding='utf-8')
        return source, self.root / '_drafts' / f'{study}.md'

    def check(self, study):
        result = json.loads((self.root / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, study, result)

    def test_each_study_is_bound_and_mutations_fail(self):
        for study, (headline, pattern, cell) in self.CASES.items():
            with self.subTest(study=study):
                source, article = self.load(study)
                article.write_text(source, encoding='utf-8')
                coverage = self.check(study)
                self.assertEqual('bound', coverage['status'])
                self.assertNotIn(study, evidence.LEGACY_UNBOUND | evidence.PARTIAL)
                for old, new, expected in ((*headline, pattern), (*cell, 'differs from its binding')):
                    self.assertEqual(1, source.count(old), old)
                    article.write_text(source.replace(old, new), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, expected):
                        self.check(study)

    def test_maine_shares_render_with_their_denominators(self):
        source, article = self.load('experiment-maine-ranked-choice')
        article.write_text(source, encoding='utf-8')
        records = {r['claim']: r['expected'] for r in self.check('experiment-maine-ranked-choice')['records']}
        self.assertEqual('50.62% of 281,371 final continuing ballots', records['final-share'])
        self.assertEqual('49.18% of 289,624 first-round continuing ballots', records['first-share'])
        self.assertEqual('48.11% of all 296,077 ballots in the report', records['all-share'])

    def test_council_reported_list_recounts_from_coalitions(self):
        result = json.loads((ROOT / 'methodology/experiment-council-voting-power/result.json').read_text())
        changed = [c['affirmative_members'] for c in result['coalitions']
                   if c['commission_proposal'] != c['other_qualified_majority']]
        self.assertEqual([['DE', 'FR', 'IT']], changed)
        self.assertEqual(changed, result['reported']['coalitions_with_changed_verdict'])
        self.assertIs(True, result['checks']['reported_lists_match_case_list'])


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
            'data_license': 'CC0-1.0', 'published_at': None, 'superseded_by': None}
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


class BatchFourBindingTests(unittest.TestCase):
    """A8 (#124): quorum-availability, randomized-response and federated-drift are bound."""
    # (study, headline edit, expected failure, table cell edit)
    CASES = {
        'experiment-quorum-availability': (
            ("quorum-availability:excerpt-independent'>8.1%", "quorum-availability:excerpt-independent'>8.2%"),
            r"\[excerpt\] field rows\.1\.phase2_only",
            ('| Three shared racks | 4 / 2 | 81.000% | 99.000% | 18.000% |',
             '| Three shared racks | 4 / 2 | 81.000% | 99.000% | 18.100% |')),
        'experiment-randomized-response': (
            ('>7,135 of 10,000 small-cohort trials', '>7,136 of 10,000 small-cohort trials'),
            r"\[excerpt\] field cases\.0\.trials_abs_error_over_two_percentage_points",
            ('| 4,096 | 1/8 | 0.69 | 0.68 | 39 |', '| 4,096 | 1/8 | 0.69 | 0.68 | 40 |')),
        'experiment-federated-drift': (
            ('When Forty Rounds of Federated Training', 'When Fifty Rounds of Federated Training'),
            r"\[title\] field parameters\.rounds",
            ('| 16 | 0.397433 | 0.215001 | 0.157953 | 0.046226 |', '| 16 | 0.397433 | 0.215001 | 0.157953 | 0.046227 |')),
    }

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')

    def load(self, study):
        (self.root / 'methodology' / study).mkdir()
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / study / name, self.root / 'methodology' / study)
        source = (ROOT / '_drafts' / f'{study}.md').read_text(encoding='utf-8')
        return source, self.root / '_drafts' / f'{study}.md'

    def check(self, study):
        result = json.loads((self.root / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, study, result)

    def test_each_study_is_bound_and_mutations_fail(self):
        for study, (headline, pattern, cell) in self.CASES.items():
            with self.subTest(study=study):
                source, article = self.load(study)
                article.write_text(source, encoding='utf-8')
                coverage = self.check(study)
                self.assertEqual('bound', coverage['status'])
                self.assertNotIn(study, evidence.LEGACY_UNBOUND | evidence.PARTIAL)
                for old, new, expected in ((*headline, pattern), (*cell, 'differs from its binding')):
                    self.assertEqual(1, source.count(old), old)
                    article.write_text(source.replace(old, new), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, expected):
                        self.check(study)

    def test_wrong_rounding_fails(self):
        """"8.1%" written as "8%" fails under exact rounding, in the article and in the claim."""
        study = 'experiment-quorum-availability'
        source, article = self.load(study)
        old = "quorum-availability:excerpt-independent'>8.1%"
        article.write_text(source.replace(old, "quorum-availability:excerpt-independent'>8%"), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, r"expected 1 × '8\.1%'; observed \['8%'\]"):
            self.check(study)
        article.write_text(source, encoding='utf-8')
        claims_path = self.root / 'methodology' / study / 'claims.json'
        spec = json.loads(claims_path.read_text())
        spec['claims']['excerpt-independent']['rounding'] = {'mode': 'exact', 'places': 0}
        claims_path.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError, 'rounding mode exact would drop digits'):
            self.check(study)

    def test_percent_without_denominator_is_a_fraction_of_one(self):
        claim = {'type': 'percent', 'field': 'p', 'unit': 'of snapshots', 'rounding': {'mode': 'exact', 'places': 1}}
        self.assertEqual(('8.1% of snapshots', {'value': '81/1000', 'denominator': None}),
                         evidence.render_claim(claim, {'p': '81/1000'}))
        self.assertEqual('0.0% of snapshots', evidence.render_claim(claim, {'p': '0'})[0])
        with self.assertRaisesRegex(ValueError, 'unknown token'):
            evidence.render_claim({**claim, 'display': {'template': '{value}% of {denominator}'}}, {'p': '81/1000'})
        with self.assertRaisesRegex(ValueError, 'expected a number'):
            evidence.render_claim(claim, {'p': '0.081'})

    def test_federated_reported_values_recount_from_rows(self):
        result = json.loads((ROOT / 'methodology/experiment-federated-drift/result.json').read_text(), parse_float=Decimal)
        rows = {(r['curvature_profile'], r['local_steps'], r['method']): r for r in result['rows']}
        reported = result['reported']
        reduction = reported['unequal_16_step_excess_loss_reduction']
        avg, prox = rows['unequal', 16, 'FedAvg']['excess_pooled_loss'], rows['unequal', 16, 'FedProx']['excess_pooled_loss']
        self.assertEqual(avg, reduction['denominator'])
        self.assertLess(abs(reduction['numerator'] - (avg - prox)), Decimal('1e-15'))
        sites, rounds = len(result['parameters']['sample_counts']), result['parameters']['rounds']
        self.assertEqual({str(s): s * sites * rounds for s in (1, 4, 16)}, reported['local_gradient_evaluations'])
        self.assertTrue(result['checks']['reported_values_match_rows'])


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

    def claims(self, primary, study=None):
        target = self.root / f'methodology/{study or self.STUDY}/claims.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({'version': 2, 'primary': primary}) + '\n')
        return target

    def test_rule_8_primary_claims_must_equal_claims_json(self):
        claims = self.protocol['primary_metric']['claims']
        self.write()
        self.assertEqual(1, len(evidence.verify_protocols(self.root)))  # no claims.json yet: passes
        self.claims(claims)
        evidence.verify_protocols(self.root)
        self.claims(claims[:-1] + ['other'])
        self.fails(r'claims\.json: primary is .* but \$\.primary_metric\.claims of protocol/v1\.json is .*'
                   r'change claims\.json to match, or add protocol v2\.json')
        # Order matters: it is the order the article renders.
        self.write(primary_metric=dict(self.protocol['primary_metric'], claims=['retire', 'retain']))
        self.claims(['retain', 'retire'])
        self.fails('in the same order')
        self.write()
        self.claims(claims, study='experiment-legacy')  # a claims.json with no protocol is a legacy study
        self.claims(claims)
        evidence.verify_protocols(self.root)

    def test_rule_8_the_highest_protocol_version_binds(self):
        first = self.write()
        metric = dict(self.protocol['primary_metric'], claims=['amended'])
        self.write(f'methodology/{self.STUDY}/protocol/v2.json', version=2, primary_metric=metric,
                   supersedes={'version': 1, 'sha256': evidence.digest(first), 'reason': 'Amended', 'changes': ['primary_metric']})
        self.claims(self.protocol['primary_metric']['claims'])
        self.fails(r'protocol/v2\.json is \[\'amended\'\]')
        self.claims(['amended'])
        self.assertEqual([1, 2], [p['version'] for p in evidence.verify_protocols(self.root)])

    def test_rule_8_unreadable_claims_json_fails(self):
        self.write()
        target = self.claims([])
        for text in ('not json', '["a list"]', '{"primary": NaN}'):
            with self.subTest(text=text):
                target.write_text(text)
                self.fails('cannot read its primary list for rule 8')
        target.write_text('{}')
        self.fails(r'primary is None but')

    def test_rule_8_holds_on_the_repository(self):
        records = evidence.verify_protocols(ROOT)
        self.assertTrue(records)

    def split_case(self, case_id, split, train, held_out, expected=None):
        params = {'train': train, 'held_out': held_out}
        if expected is not None:
            params['expected'] = expected
        return {'case_id': case_id, 'split': split, 'params': params}

    def split_protocol(self, cases):
        inclusion = dict(self.protocol['inclusion'], kind='fixed_cases', grid=None, planned_cases=len(cases), cases=cases)
        self.write(inclusion=inclusion)

    def test_seed_derivation_needs_a_dependency(self):
        # #133 D7's negative test: an empty depends_on was accepted.
        seeds = {'rule': 'sha256 of the registering commit', 'depends_on': [], 'shared_within_pair': True}
        self.write(inclusion=dict(self.protocol['inclusion'], kind='sample'), seed_derivation=seeds)
        self.fails(r'\$\.seed_derivation\.depends_on is empty')
        self.write(inclusion=dict(self.protocol['inclusion'], kind='sample'),
                   seed_derivation=dict(seeds, depends_on=['registering commit of this protocol']))
        evidence.verify_protocols(self.root)

    def test_split_predicates_must_not_overlap(self):
        # #134 D10's negative test: a split whose predicates overlap was accepted.
        for train, held_out, overlaps in (({'years': [2007]}, {'years': [2009]}, False),
                                          ({'years': [2007, 2009]}, {'years': [2009]}, True),
                                          ({'islands': ['Dream'], 'years': [2007]}, {'islands': ['Biscoe'], 'years': [2007]}, False),
                                          ({'islands': ['Dream']}, {'years': [2009]}, True),
                                          ({'islands': ['Dream'], 'years': [2007]}, {'islands': ['Dream'], 'years': [2007, 2008]}, True)):
            with self.subTest(train=train, held_out=held_out):
                self.split_protocol([self.split_case('S1-a', 'S1', train, held_out)])
                if overlaps:
                    self.fails(r'cases\[S1-a\]: the train predicate .* can select the same rows')
                else:
                    evidence.verify_protocols(self.root)

    def test_split_predicate_values_must_be_arrays(self):
        # params is free-form in the schema: a scalar would crash the overlap check, a string would be split into letters.
        for train, held_out, bad in (({'years': 2007}, {'years': [2009]}, 'params.train.years'),
                                     ({'years': [2007]}, {'islands': 'Biscoe'}, 'params.held_out.islands')):
            with self.subTest(train=train, held_out=held_out):
                self.split_protocol([self.split_case('S1-a', 'S1', train, held_out)])
                self.fails(r'cases\[S1-a\]: ' + bad.replace('.', r'\.') + r' must list the values the split keeps')

    def test_split_cases_must_declare_the_same_counts(self):
        # #134 D10's negative test: an edited per-case expected count was accepted.
        expected = {'training_rows': 10, 'fit_rows': 8, 'validation_rows': 2, 'fit_by_species': {'A': 5, 'B': 3},
                    'held_out_rows': 4, 'held_out_by_species': {'A': 4, 'B': 0}}
        train, held_out = {'years': [2007]}, {'years': [2009]}
        good = [self.split_case(f'S1-{c}', 'S1', train, held_out, expected) for c in 'ab']
        self.split_protocol(good)
        evidence.verify_protocols(self.root)
        edited = [good[0], self.split_case('S1-b', 'S1', train, held_out, dict(expected, held_out_rows=5))]
        self.split_protocol(edited)
        self.fails(r'cases\[S1-b\]: params\.expected differs from case S1-a of the same split')
        self.split_protocol([good[0], self.split_case('S1-b', 'S1', {'years': [2008]}, held_out, expected)])
        self.fails(r'cases\[S1-b\]: params\.train differs from case S1-a')
        for change, pattern in (({'fit_rows': 7}, r'fit_rows 7 \+ validation_rows 2 != training_rows 10'),
                                ({'fit_by_species': {'A': 5, 'B': 4}}, r'fit_by_species sums to 9, not fit_rows 8'),
                                ({'held_out_by_species': {'A': 3, 'B': 0}}, r'held_out_by_species sums to 3, not held_out_rows 4')):
            with self.subTest(change=change):
                self.split_protocol([self.split_case(f'S1-{c}', 'S1', train, held_out, dict(expected, **change)) for c in 'ab'])
                self.fails(r'cases\[S1-a\]: params\.expected: ' + pattern)

    def test_the_registered_penguin_splits_catch_both_edits(self):
        penguin = json.loads((ROOT / 'methodology/experiment-penguin-shift-ranking/protocol/v1.json').read_text())
        penguin['study'] = self.STUDY
        self.protocol = penguin
        self.write()
        evidence.verify_protocols(self.root)
        cases = copy.deepcopy(penguin['inclusion']['cases'])
        cases[1]['params']['expected']['fit_rows'] += 1  # one case of S3 edited, its siblings not
        self.write(inclusion=dict(penguin['inclusion'], cases=cases))
        self.fails(r'cases\[S3-fedavg-4\]: params\.expected differs from case S3-pooled')
        cases = copy.deepcopy(penguin['inclusion']['cases'])
        for case in cases:
            if case['split'] == 'S9':
                case['params']['held_out']['islands'] = ['Biscoe', 'Dream']  # Dream is also a training island,
        self.write(inclusion=dict(penguin['inclusion'], cases=cases))
        evidence.verify_protocols(self.root)  # but training is 2007-2008 and held out 2009: still disjoint
        for case in cases:
            if case['split'] == 'S9':
                case['params']['held_out']['years'] = [2008, 2009]  # now Dream 2008 rows are on both sides
        self.write(inclusion=dict(penguin['inclusion'], cases=cases))
        self.fails(r'cases\[S9-pooled\]: the train predicate .* can select the same rows')

    def test_the_six_registered_protocols_pass_unchanged(self):
        records = evidence.verify_protocols(ROOT)
        self.assertEqual(['experiment-apportionment-ties', 'experiment-checkpoint-cadence', 'experiment-council-handover',
                          'experiment-penguin-shift-ranking', 'experiment-randomized-response-participation',
                          'experiment-validator-return'], [r['study'] for r in records])
        for record in records:
            with self.subTest(record['path']):
                self.assertIsNotNone(record['registered_by'])
                blob = git(ROOT, 'rev-parse', f"{record['registered_by']}:{record['path']}")
                self.assertEqual(blob, git(ROOT, 'hash-object', record['path']))

    def test_non_json_constants_are_rejected(self):
        target = self.write()
        target.write_text(target.read_text().replace('"planned_cases": 10', '"planned_cases": NaN'))
        self.fails('NaN is not JSON')

    def test_a_declared_figure_asset_is_an_input_and_must_exist(self):
        study = 'experiment-figure-asset'
        folder = self.root / 'methodology' / study
        folder.mkdir(parents=True, exist_ok=True)
        claims = {'article_slug': None, 'figures': {'chart': {'data_table': 't', 'asset': 'images/experiments/chart.svg'}}}
        (folder / 'claims.json').write_text(json.dumps(claims))
        with self.assertRaisesRegex(ValueError, "figure 'chart' declares asset 'images/experiments/chart.svg', "
                                                "which is not a committed file"):
            evidence.input_files(self.root, (study,))
        asset = self.root / 'images/experiments/chart.svg'
        asset.parent.mkdir(parents=True)
        asset.write_text('<svg/>\n')
        before = evidence.input_files(self.root, (study,))
        self.assertEqual(evidence.digest(asset), before['images/experiments/chart.svg'])
        asset.write_text('<svg><title>changed</title></svg>\n')
        after = evidence.input_files(self.root, (study,))
        self.assertNotEqual(before['images/experiments/chart.svg'], after['images/experiments/chart.svg'])
        for bad in ('images//experiments/chart.svg', 'images/experiments/./chart.svg', 'images/chart.svg',
                    'images/experiments/../../_posts/x.md'):
            claims['figures']['chart']['asset'] = bad
            (folder / 'claims.json').write_text(json.dumps(claims))
            with self.assertRaisesRegex(ValueError, 'normalised path under images/experiments/'):
                evidence.input_files(self.root, (study,))
        no_article = {**claims, 'status': 'no_article', 'study': study}
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')
        with patch.object(evidence, 'schema_errors', return_value=[]):
            (folder / 'claims.json').write_text(json.dumps(no_article))
            with self.assertRaisesRegex(ValueError, 'a no_article study declares figures'):
                evidence.load_claims(self.root, study)
        del claims['figures']['chart']['asset']  # a figure without an asset adds nothing
        (folder / 'claims.json').write_text(json.dumps(claims))
        self.assertNotIn('images/experiments/chart.svg', evidence.input_files(self.root, (study,)))

    def test_only_the_validator_return_figure_asset_joins_the_real_inputs(self):
        spec = importlib.util.spec_from_file_location('run_experiments_registry', ROOT / 'scripts/run_experiments.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        inputs = evidence.input_files(ROOT, module.STUDIES)
        assets = sorted(path for path in inputs if path.startswith('images/'))
        self.assertEqual(['images/experiments/validator-return-thresholds.svg'], assets)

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


class BatchFiveBindingTests(unittest.TestCase):
    """A9 (#124): raft-prevote and penguin-islands are bound, which empties LEGACY_UNBOUND."""
    # (study, headline edit, expected failure, table cell edit)
    CASES = {
        'experiment-raft-prevote': (
            ('Four replays through', 'Five replays through'),
            r"\[subtitle\] field cases",
            ('| One committed write | On | 2 | A, term 2 |', '| One committed write | On | 2 | B, term 2 |')),
        'experiment-penguin-islands': (
            ("penguin-islands:extra-mistakes'>three additional mistakes", "penguin-islands:extra-mistakes'>four additional mistakes"),
            r"\[excerpt\] field reported\.two_round_extra_mistakes_2009",
            ('| 16 | 2 | 1,440 | 111/114 | 114/119 | 0.219 |', '| 16 | 2 | 1,440 | 111/114 | 115/119 | 0.219 |')),
    }

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')

    def load(self, study):
        (self.root / 'methodology' / study).mkdir()
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / study / name, self.root / 'methodology' / study)
        source = (ROOT / '_drafts' / f'{study}.md').read_text(encoding='utf-8')
        return source, self.root / '_drafts' / f'{study}.md'

    def check(self, study):
        result = json.loads((self.root / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, study, result)

    def test_legacy_set_is_empty(self):
        self.assertEqual(frozenset(), evidence.LEGACY_UNBOUND)

    def test_each_study_is_bound_and_mutations_fail(self):
        for study, (headline, pattern, cell) in self.CASES.items():
            with self.subTest(study=study):
                source, article = self.load(study)
                article.write_text(source, encoding='utf-8')
                coverage = self.check(study)
                self.assertEqual('bound', coverage['status'])
                self.assertNotIn(study, evidence.LEGACY_UNBOUND | evidence.PARTIAL)
                for old, new, expected in ((*headline, pattern), (*cell, 'differs from its binding')):
                    self.assertEqual(1, source.count(old), old)
                    article.write_text(source.replace(old, new), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, expected):
                        self.check(study)

    def test_raft_leader_cells_read_node_roles(self):
        source, article = self.load('experiment-raft-prevote')
        article.write_text(source, encoding='utf-8')
        rows = self.check('experiment-raft-prevote')['tables']['cases']['rows']
        self.assertEqual(['None, all in term 7', 'A, term 2', 'C, term 7', 'C, term 3'], [row[3] for row in rows])
        result_path = self.root / 'methodology/experiment-raft-prevote/result.json'
        result = json.loads(result_path.read_text())
        result['cases'][1]['after_first_election_exchange'][0]['role'] = 'StateFollower'
        result_path.write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError, 'no label for value StateFollower'):
            self.check('experiment-raft-prevote')

    def test_penguin_reported_counts_recount_from_folds(self):
        result = json.loads((ROOT / 'methodology/experiment-penguin-islands/result.json').read_text())
        full, two = result['folds'][1]['schedules'][0], result['folds'][1]['schedules'][-1]
        reported = result['reported']
        self.assertEqual(full['pooled']['correct'] - two['pooled']['correct'], reported['two_round_extra_mistakes_2009'])
        self.assertEqual(full['islands']['Dream']['correct'] - two['islands']['Dream']['correct'],
                         reported['two_round_extra_mistakes_2009_on_dream'])
        self.assertEqual(sum(full['islands']['Dream']['confusion_actual_by_predicted'][1]), reported['dream_chinstraps_2009'])
        by_island = reported['complete_rows_by_island_and_species']
        self.assertEqual(result['complete_rows'], sum(n for row in by_island.values() for n in row.values()))
        self.assertTrue(result['checks']['reported_counts_match_folds'])


class CloseTheGapTests(unittest.TestCase):
    """A10 (#124): the three partial studies are bound, both status sets are empty and every study is bound."""
    # (study, headline edit, expected failure, table cell edit)
    CASES = {
        'experiment-federated-sum-encoding': (
            ('How Four Positive Updates', 'How Five Positive Updates'),
            r"\[title\] field model\.clients",
            ('| 4 | 352 | 1 | 0 | 0 | 0 |', '| 4 | 352 | 2 | 0 | 0 | 0 |')),
        'experiment-dnssec-rollover-cache': (
            ("dns:early-long'>720 seconds", "dns:early-long'>730 seconds"),
            r"\[excerpt\] field per_record_bounds\.1\.retention_seconds_for_listed_records",
            ('| 420 s | 720 s | 0 | 90 query instants |', '| 420 s | 600 s | 0 | 90 query instants |')),
        'experiment-ffg-finality': (
            ('from eight to three', 'from eight to four'),
            r"\[subtitle\] field example_traces\.delayed_recovery\.4\.finalized",
            ('| 7 | 18 |', '| 7 | 19 |')),
    }

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')

    def load(self, study):
        (self.root / 'methodology' / study).mkdir()
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / study / name, self.root / 'methodology' / study)
        source = (ROOT / '_drafts' / f'{study}.md').read_text(encoding='utf-8')
        return source, self.root / '_drafts' / f'{study}.md'

    def check(self, study):
        result = json.loads((self.root / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, study, result)

    def registered(self):
        spec = importlib.util.spec_from_file_location('run_experiments_registry', ROOT / 'scripts/run_experiments.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.STUDIES

    def test_status_sets_are_empty(self):
        self.assertEqual((frozenset(), frozenset()), (evidence.LEGACY_UNBOUND, evidence.PARTIAL))

    def test_every_registered_study_is_bound(self):
        # Every study with an article is bound; a study registered without one (C7's validator-return) is
        # no_article. Nothing is legacy_unbound or partial. A10 bound the 16 studies with articles.
        studies = self.registered()
        self.assertGreaterEqual(len(studies), 16)
        statuses = {}
        for study in studies:
            result = json.loads((ROOT / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
            coverage = evidence.verify_article(ROOT, study, result)
            statuses[study] = coverage['status']
            if coverage['status'] == 'bound':
                self.assertTrue(coverage['primary'], study)
        expected = {study: 'no_article' if json.loads((ROOT / 'methodology' / study / 'claims.json').read_text())
                    ['article_slug'] is None else 'bound' for study in studies}
        self.assertEqual(expected, statuses)
        self.assertGreaterEqual(sum(status == 'bound' for status in statuses.values()), 16)

    def test_a_legacy_or_partial_study_fails(self):
        study = 'experiment-ffg-finality'
        source, article = self.load(study)
        article.write_text(source, encoding='utf-8')
        path = self.root / 'methodology' / study / 'claims.json'
        spec = json.loads(path.read_text(encoding='utf-8'))
        for status, claims, pattern in (('partial', spec['claims'], 'status partial is only allowed for \\[\\]'),
                                        ('legacy_unbound', {}, 'status legacy_unbound is only allowed for \\[\\]')):
            with self.subTest(status=status):
                path.write_text(json.dumps({**spec, 'status': status, 'primary': [], 'claims': claims}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, pattern):
                    self.check(study)

    def test_each_study_is_bound_and_mutations_fail(self):
        for study, (headline, pattern, cell) in self.CASES.items():
            with self.subTest(study=study):
                source, article = self.load(study)
                article.write_text(source, encoding='utf-8')
                coverage = self.check(study)
                self.assertEqual('bound', coverage['status'])
                for old, new, expected in ((*headline, pattern), (*cell, 'differs from its binding')):
                    self.assertEqual(1, source.count(old), old)
                    article.write_text(source.replace(old, new), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, expected):
                        self.check(study)

    def test_dnssec_reported_retention_recounts_from_cases(self):
        result = json.loads((ROOT / 'methodology/experiment-dnssec-rollover-cache/result.json').read_text())
        retention = result['reported']['retention_after_activation_seconds']
        self.assertEqual({c['plan'] for c in result['cases']}, set(retention))
        for case in result['cases']:
            self.assertEqual(retention[case['plan']], case['remove_second'] - case['activate_second'])
        self.assertTrue(result['checks']['reported_values_match_rows'])

    def test_encoding_reported_values_recount_from_the_opening_trace(self):
        result = json.loads((ROOT / 'methodology/experiment-federated-sum-encoding/result.json').read_text())
        trace = result['example_traces'][1]
        self.assertEqual((4, 4), (trace['scale'], trace['bits']))
        self.assertEqual({'opening_total_units': str(Fraction(sum(trace['readings_quarter_units']), 4)),
                          'opening_four_bit_decoded_units': str(Fraction(trace['decoded_ticks'], trace['scale']))},
                         result['reported'])
        self.assertEqual({'opening_total_units': '5/2', 'opening_four_bit_decoded_units': '-3/2'}, result['reported'])
        self.assertTrue(result['checks']['reported_values_match_traces'])


class StatusTests(unittest.TestCase):
    def needs(self, relevant=True, main=False, pilot=False):
        values = {'relevance': {'result': 'success', 'outputs': {'run': str(relevant).lower(), 'archive': str(main).lower(), 'pilot': str(pilot).lower()}}}
        for job in ['reproduce', 'rendered_claims', 'developer_scenarios', 'pilot_regression']:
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
        for job in ['relevance', 'reproduce', 'rendered_claims', 'developer_scenarios', 'pilot_regression']:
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

    def test_rendered_claims_is_required_when_relevant_and_skipped_otherwise(self):
        needs = self.needs()
        del needs['rendered_claims']
        with self.assertRaisesRegex(ValueError, 'rendered_claims: expected success, observed None'):
            ci.final_status(needs)
        needs = self.needs(False)
        needs['rendered_claims'] = {'result': 'success'}
        with self.assertRaisesRegex(ValueError, 'rendered_claims: expected skipped'):
            ci.final_status(needs)

    def test_every_experiment_script_is_relevant(self):
        for path in ['scripts/check_experiment_rendering.py', 'scripts/test_experiment_rendering.py',
                     'scripts/experiment_evidence.py', 'scripts/new_experiment_tool.py']:
            self.assertTrue(ci.relevant([path]), path)
        for path in ['scripts/experiments/x.py', 'scripts/build_feeds.rb', 'scripts/experiment_notes.md']:
            self.assertFalse(ci.relevant([path]), path)

    def test_only_the_archive_job_can_write_and_no_job_runs_on_pull_request_target(self):
        source = (ROOT / '.github/workflows/experiments.yml').read_text()
        self.assertNotIn('pull_request_target', source)
        import re
        jobs = re.split(r'\n  (?=[a-z_]+:\n)', source.split('\njobs:\n', 1)[1])
        writers = [job.split(':', 1)[0] for job in jobs if 'contents: write' in job]
        self.assertEqual(['archive'], writers)
        rendered = next(job for job in jobs if job.startswith('rendered_claims:'))
        for command in ('check_experiment_rendering.py stage', 'validate_frontmatter.rb', 'jekyll build',
                        'check_experiment_rendering.py check'):
            self.assertIn(command, rendered)
        for job in ('archive', 'evidence'):
            block = next(j for j in jobs if j.startswith(job + ':'))
            self.assertIn('rendered_claims', block.split('steps:')[0], job)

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

    def push(self, change):
        """What `experiment_ci.py relevance` decides for a push of one commit, in a throwaway repository."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'repo'

        def git(*args):
            return subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                                   '-c', 'commit.gpgsign=false', *args], cwd=root, check=True, capture_output=True,
                                  text=True).stdout.strip()

        def commit(message):
            git('add', '-A')
            git('commit', '-qm', message)
            return git('rev-parse', 'HEAD')

        (root / 'methodology/study').mkdir(parents=True)
        (root / 'methodology/study/notes.txt').write_text('notes on the study\n' * 20)
        (root / 'README.md').write_text('readme\n')
        git('init', '-q')
        before = commit('base')
        change(root, git)
        after = commit('change')
        event, output = Path(temporary.name) / 'event.json', Path(temporary.name) / 'output'
        event.write_text(json.dumps({'before': before, 'after': after}))
        env = {**os.environ, 'GITHUB_EVENT_NAME': 'push', 'GITHUB_EVENT_PATH': str(event),
               'GITHUB_OUTPUT': str(output)}
        env.pop('STUDY', None)
        run = subprocess.run(['python3', '-B', str(ROOT / 'scripts/experiment_ci.py'), 'relevance'], cwd=root,
                             env=env, check=True, capture_output=True, text=True)
        outputs = dict(line.split('=', 1) for line in output.read_text().splitlines())
        return outputs, json.loads(run.stdout)['changed_files']

    def test_push_of_a_move_out_of_a_science_tree_runs_and_archives(self):
        def move(root, git):
            (root / 'docs').mkdir()
            git('mv', 'methodology/study/notes.txt', 'docs/notes.txt')

        outputs, paths = self.push(move)
        # Rename detection would list only docs/notes.txt, which is not a science path.
        self.assertEqual(['docs/notes.txt', 'methodology/study/notes.txt'], sorted(paths))
        self.assertEqual({'run': 'true', 'pilot': 'false', 'archive': 'true'}, outputs)

    def test_push_of_a_non_ascii_science_path_runs_and_archives(self):
        outputs, paths = self.push(lambda root, git: (root / 'methodology/café.txt').write_text('x\n'))
        # Without -z git quotes the name, and the quoted string starts with '"' and matches no prefix.
        self.assertEqual(['methodology/café.txt'], paths)
        self.assertEqual({'run': 'true', 'pilot': 'false', 'archive': 'true'}, outputs)

    def test_push_of_a_name_that_is_not_utf8_is_listed_and_decided(self):
        def add(root, git):
            (root / 'methodology' / os.fsdecode(b'caf\xe9.txt')).write_text('x\n')

        outputs, paths = self.push(add)  # check=True: a strict decode would stop the relevance job
        # The stray byte is kept as a backslash escape: no surrogate that a later print could not encode.
        self.assertEqual(['methodology/caf\\xe9.txt'], paths)
        self.assertEqual({'run': 'true', 'pilot': 'false', 'archive': 'true'}, outputs)

    def test_push_of_an_unrelated_path_still_skips(self):
        def edit(root, git):
            (root / 'docs').mkdir()
            (root / 'docs/café.txt').write_text('x\n')
            (root / 'README.md').write_text('changed\n')

        outputs, paths = self.push(edit)
        self.assertEqual(['README.md', 'docs/café.txt'], sorted(paths))
        self.assertEqual({'run': 'false', 'pilot': 'false', 'archive': 'false'}, outputs)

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
        # A rejected push is archived again on the new tip (the script), never rebased or merged.
        self.assertIn('          bash scripts/archive_evidence_with_retry.sh _experiment-results main\n', archive_job)
        for command in ('pull --rebase', 'git rebase', 'git merge', 'git pull', 'git push', 'git commit'):
            self.assertNotIn(command, archive_job)
        script = (ROOT / 'scripts/archive_evidence_with_retry.sh').read_text()
        self.assertIn('python3 -B scripts/archive_experiment_evidence.py --skip-identical "$results"\n', script)
        commands = [line for line in script.splitlines() if not line.lstrip().startswith('#')]
        for command in ('rebase', 'merge', 'git pull', '--force'):
            self.assertEqual([], [line for line in commands if command in line], command)
        # Bash has read the whole file before the first checkout can replace it.
        self.assertTrue(script.endswith('\nmain "$@"; exit $?\n'))
        self.assertTrue(ci.relevant(['scripts/archive_evidence_with_retry.sh']))
        # The reproduce self-test keeps archiving without the flag.
        self.assertIn('python scripts/archive_experiment_evidence.py _experiment-results\n', source)

    def test_reproduce_runs_the_archive_tests_and_archive_needs_it(self):
        source = (ROOT / '.github/workflows/experiments.yml').read_text()
        reproduce = source.split('\n  reproduce:\n', 1)[1].split('\n  rendered_claims:\n', 1)[0]
        # Read as the unrun-test guard reads it (test_ci_lanes.py): only a unittest call of a step counts, so
        # the line cannot pass as a comment, an echo or an input of some other key.
        spec = importlib.util.spec_from_file_location('ci_lanes_tests', ROOT / 'scripts/test_ci_lanes.py')
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        commands = guard.run_commands('jobs:\n  reproduce:\n' + reproduce)
        self.assertIn("python -m unittest discover -s scripts -p 'test_publication_archive.py' -v", commands)
        names = sorted(path.name for path in (ROOT / 'scripts').glob('test_*.py'))
        self.assertIn('test_publication_archive.py', guard.selected_tests(commands, names))
        archive_job = source.split('\n  archive:\n', 1)[1].split('\n  evidence:\n', 1)[0]
        needs = re.search(r'^    needs: \[(.+)\]$', archive_job, re.M).group(1).split(', ')
        self.assertIn('reproduce', needs)
        for path in ('scripts/check_archive_ledger.py', 'scripts/test_publication_archive.py'):
            self.assertTrue(ci.relevant([path]), path)


class BatchThreeBindingTests(unittest.TestCase):
    """A7 (#124): merkle-inclusion, checkpoint-consistency and wrapped-key-lengths are bound."""
    # (study, headline edit, expected failure, table cell edit)
    CASES = {
        'experiment-merkle-inclusion': (
            ("merkle-inclusion:proofs'>6,304", "merkle-inclusion:proofs'>6,305"),
            r"\[excerpt\] field total_verified_paths",
            ('| 1,025 | 1 at one, 1,024 at eleven | 351.69 | 32,800 bytes |',
             '| 1,025 | 1 at one, 1,024 at eleven | 351.69 | 32,832 bytes |')),
        'experiment-checkpoint-consistency': (
            ('Its Consistency Proof Was 32 Bytes.', 'Its Consistency Proof Was 33 Bytes.'),
            r"\[title\] field routes\.0\.digest_bytes",
            ('| 64 → 65 → 128 | 2 | 9 | 288 |', '| 64 → 65 → 128 | 2 | 8 | 256 |')),
        'experiment-wrapped-key-lengths': (
            ('from the same 16-byte input', 'from the same 15-byte input'),
            r"\[subtitle\] field length_cases\.15\.input_bytes",
            ('| 9–16 | 24 | A 16-byte KW input also produces 24 bytes. |',
             '| 9–16 | 24 | A 16-byte KW input also produces 32 bytes. |')),
    }

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')

    def load(self, study):
        (self.root / 'methodology' / study).mkdir()
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / study / name, self.root / 'methodology' / study)
        source = (ROOT / '_drafts' / f'{study}.md').read_text(encoding='utf-8')
        return source, self.root / '_drafts' / f'{study}.md'

    def check(self, study):
        result = json.loads((self.root / 'methodology' / study / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, study, result)

    def test_each_study_is_bound_and_mutations_fail(self):
        for study, (headline, pattern, cell) in self.CASES.items():
            with self.subTest(study=study):
                source, article = self.load(study)
                article.write_text(source, encoding='utf-8')
                coverage = self.check(study)
                self.assertEqual('bound', coverage['status'])
                self.assertNotIn(study, evidence.LEGACY_UNBOUND | evidence.PARTIAL)
                for old, new, expected in ((*headline, pattern), (*cell, 'differs from its binding')):
                    self.assertEqual(1, source.count(old), old)
                    article.write_text(source.replace(old, new), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, expected):
                        self.check(study)

    def test_checkpoint_reported_totals_recount_from_histogram(self):
        result = json.loads((ROOT / 'methodology/experiment-checkpoint-consistency/result.json').read_text())
        extra = {int(cost): count for cost, count in result['extra_hashes_with_one_intermediate_histogram'].items()}
        sizes = result['model']['size_range_inclusive'][1]
        self.assertEqual({'three_size_itineraries': sizes * (sizes - 1) * (sizes - 2) // 6,
                          'itineraries_costing_the_same': extra[0],
                          'itineraries_costing_more': sum(count for cost, count in extra.items() if cost)},
                         result['reported'])
        self.assertTrue(result['checks']['reported_totals_match_histogram'])

    def test_merkle_table_reads_every_row_from_its_case(self):
        source, article = self.load('experiment-merkle-inclusion')
        article.write_text(source, encoding='utf-8')
        rows = self.check('experiment-merkle-inclusion')['tables']['sizes']['rows']
        self.assertEqual(['1,025', '1 at one, 1,024 at eleven', '351.69', '32,800 bytes'], rows[-1])
        self.assertEqual(['128', '128 at seven', '224.00', '4,096 bytes'], rows[1])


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

class ParticipationArticleTests(unittest.TestCase):
    """D9 (#133): the participation article is bound; its four registered mutations each fail the check."""
    STUDY = 'experiment-randomized-response-participation'

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ('_drafts', '_posts', 'methodology/schemas', f'methodology/{self.STUDY}'):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(SCHEMAS / 'claims.schema.json', self.root / 'methodology/schemas')
        for name in ('claims.json', 'result.json'):
            shutil.copy(ROOT / 'methodology' / self.STUDY / name, self.root / 'methodology' / self.STUDY)
        self.source = (ROOT / '_drafts' / f'{self.STUDY}.md').read_text(encoding='utf-8')
        self.article = self.root / '_drafts' / f'{self.STUDY}.md'
        self.article.write_text(self.source, encoding='utf-8')
        self.assertEqual(self.article, evidence.article_path(self.root, self.STUDY))
        self.claims = self.root / 'methodology' / self.STUDY / 'claims.json'

    def check(self):
        result = json.loads((self.root / 'methodology' / self.STUDY / 'result.json').read_text(), parse_float=Decimal)
        return evidence.verify_article(self.root, self.STUDY, result)

    def edit(self, old, new):
        self.assertEqual(1, self.source.count(old), old)
        self.article.write_text(self.source.replace(old, new), encoding='utf-8')

    def test_bound_with_every_table_and_primary_claim(self):
        coverage = self.check()
        self.assertEqual('bound', coverage['status'])
        self.assertEqual({'contrasts', 'sizing'}, set(coverage['tables']))
        used = {record['claim'] for record in coverage['records']}
        self.assertLessEqual(set(coverage['primary']), used)
        self.assertEqual({'excerpt-bias'}, {r['claim'] for r in coverage['records'] if r['region'] == 'excerpt'})

    def test_a_changed_excerpt_number_fails(self):
        self.edit("excerpt-bias'>+7.04 percentage points", "excerpt-bias'>+7.05 percentage points")
        with self.assertRaisesRegex(ValueError, r"\[excerpt\] field reported\.cells\.bias\.large-even-p14-02\.simulated"):
            self.check()

    def test_an_unbound_excerpt_number_fails(self):
        self.edit('answered far more often than the other', 'answered seven times as often as the other')
        with self.assertRaisesRegex(ValueError, r"\[excerpt\]: unbound number"):
            self.check()

    def test_a_stale_table_cell_fails(self):
        for old, new in (('| +7.03 | 6.6%, supported | unreachable |', '| +7.03 | 6.5%, supported | unreachable |'),
                         ('| +7.04 | +7.01 to +7.08 | supported |', '| +7.04 | +7.01 to +7.08 | inconclusive |')):
            with self.subTest(cell=new):
                self.edit(old, new)
                with self.assertRaisesRegex(ValueError, 'differs from its binding'):
                    self.check()

    def test_removed_claims_fail(self):
        self.claims.unlink()
        with self.assertRaisesRegex(ValueError, 'every registered study needs a claims.json'):
            self.check()

    def test_status_set_back_to_no_article_fails(self):
        spec = json.loads(self.claims.read_text(encoding='utf-8'))
        self.claims.write_text(json.dumps({**spec, 'status': 'no_article', 'article_slug': None}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'status no_article, but _drafts/experiment-randomized-response-participation.md '
                                                'exists; bind .* or delete the article to retire it'):
            self.check()
        self.article.unlink()
        self.assertEqual('no_article', self.check()['status'])

    def test_status_no_article_with_a_published_post_fails(self):
        spec = json.loads(self.claims.read_text(encoding='utf-8'))
        self.claims.write_text(json.dumps({**spec, 'status': 'no_article', 'article_slug': None}), encoding='utf-8')
        post = self.root / '_posts' / f'2026-12-09-{self.STUDY}.md'
        self.article.rename(post)
        self.assertEqual(post, evidence.article_path(self.root, self.STUDY))
        with self.assertRaisesRegex(ValueError, f'status no_article, but _posts/2026-12-09-{self.STUDY}.md exists'):
            self.check()
        post.unlink()
        self.assertEqual('no_article', self.check()['status'])

    def test_the_no_article_guard_ignores_posts_of_other_slugs(self):
        # Only "<date>-<study>.md" is this study's post; a slug that merely ends with the study name is not.
        spec = json.loads(self.claims.read_text(encoding='utf-8'))
        self.claims.write_text(json.dumps({**spec, 'status': 'no_article', 'article_slug': None}), encoding='utf-8')
        self.article.rename(self.root / '_posts' / f'2026-12-09-x{self.STUDY}.md')
        self.assertEqual('no_article', self.check()['status'])


if __name__ == '__main__':
    unittest.main()
