"""Every registered study is listed in methodology/README.md, and research PRs have their template (A12, #126)."""

import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / 'methodology/README.md'
TEMPLATE = ROOT / '.github/PULL_REQUEST_TEMPLATE/research.md'
CONTRIBUTING = ROOT / 'CONTRIBUTING.md'
# A study entry is a list item whose bold link points into the study folder: - **[Title](experiment-x/...)**.
ENTRY = re.compile(r'^- \*\*\[[^\]]+\]\((experiment-[a-z0-9]+(?:-[a-z0-9]+)*)/[^)]*\)\*\*', re.MULTILINE)

# -I excludes the script directory from sys.path, as in run_experiments.py.
spec = importlib.util.spec_from_file_location('run_experiments', ROOT / 'scripts/run_experiments.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def index_problems(text, studies):
    """Studies missing from the README's study list, listed twice, or listed but not registered."""
    listed = ENTRY.findall(text)
    problems = [f'{study} has no entry in methodology/README.md' for study in studies if study not in listed]
    problems += [f'{study} is listed {listed.count(study)} times' for study in sorted(set(listed))
                 if listed.count(study) > 1]
    problems += [f'{study} is listed but not in STUDIES' for study in sorted(set(listed) - set(studies))]
    return problems


class MethodologyIndexTests(unittest.TestCase):
    def test_every_registered_study_has_one_entry(self):
        self.assertGreaterEqual(len(runner.STUDIES), 17)
        self.assertEqual([], index_problems(README.read_text(encoding='utf-8'), runner.STUDIES))

    def test_removing_an_entry_fails(self):
        text = README.read_text(encoding='utf-8')
        for study in runner.STUDIES:
            with self.subTest(study):
                removed = '\n'.join(line for line in text.splitlines()
                                    if not (line.startswith('- **[') and f']({study}/' in line))
                self.assertEqual([f'{study} has no entry in methodology/README.md'],
                                 index_problems(removed, runner.STUDIES))

    def test_duplicate_and_unregistered_entries_fail(self):
        text = README.read_text(encoding='utf-8')
        entry = next(line for line in text.splitlines() if line.startswith('- **[') and '](experiment-' in line)
        self.assertEqual(1, len(index_problems(text + '\n' + entry + '\n', runner.STUDIES)))
        stray = '- **[Stray](experiment-not-registered/experiment.py)**. Not in STUDIES.'
        self.assertEqual(['experiment-not-registered is listed but not in STUDIES'],
                         index_problems(text + '\n' + stray + '\n', runner.STUDIES))


class ResearchTemplateTests(unittest.TestCase):
    def test_template_has_every_section(self):
        headings = re.findall(r'^## (.+)$', TEMPLATE.read_text(encoding='utf-8'), re.MULTILINE)
        self.assertEqual(['What & why', 'Study and protocol', 'Narrowest claim', 'Deviations from the protocol',
                          'Checks run', 'Evidence', 'Reported numbers, recounted by hand', 'Editorial sign-off'],
                         headings)

    def test_contributing_links_the_template_query(self):
        text = CONTRIBUTING.read_text(encoding='utf-8')
        self.assertIn('## Research pull requests', text)
        self.assertIn('?template=research.md', text)
        self.assertIn('(.github/PULL_REQUEST_TEMPLATE/research.md)', text)


if __name__ == '__main__':
    unittest.main()
