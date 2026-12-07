"""Tests for the pull-request lane router (scripts/ci_lanes.py) and its use by experiment_ci."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
WORKFLOWS = ROOT / '.github/workflows'


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(name, path or SCRIPTS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lanes = load('ci_lanes')
ci = load('experiment_ci')
evidence = load('experiment_evidence')
TODAY = datetime.date(2026, 6, 15)
NARROW = re.compile(r'(?:_drafts|_posts)/[^/]+\.md|_posts/[^/]+\.md\.ots|assets/.*|js/.*')
GIT = ['git', '-c', 'user.name=ci-lanes-test', '-c', 'user.email=ci-lanes@example.invalid',
       '-c', 'commit.gpgsign=false', '-c', 'init.defaultBranch=main']


def tracked():
    return subprocess.check_output(['git', 'ls-files'], cwd=ROOT, text=True).splitlines()


def studies():
    return lanes.studies_at(ROOT)


def article(title='Plain', date=None, extra='', body='Body text.\n'):
    front = f'title: "{title}"\n' + (f'date: {date}\n' if date else '') + extra
    return f'---\n{front}---\n\n{body}'


class Repo:
    """A throwaway git repository: write the BASE tree, commit it, then edit the working tree as HEAD."""

    def __init__(self, files=None, studies=('alpha-study',)):
        self.temp = tempfile.TemporaryDirectory(prefix='ci-lanes-')
        self.root = Path(self.temp.name)
        self.git('init', '-q')
        self.write('scripts/run_experiments.py', 'STUDIES = (\n' + ''.join(f'    "{s}",\n' for s in studies) + ')\n')
        self.write('methodology/alpha-study/claims.json', json.dumps({'article_slug': 'alpha-article'}))
        self.write('_drafts/plain.md', article())
        self.write('_posts/2026-01-01-old.md', article('Old', '2026-01-01 00:00:00 +0000'))
        for path, text in (files or {}).items():
            self.write(path, text)
        self.base = self.commit('base')

    def git(self, *args):
        return subprocess.run([*GIT, *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        (target.write_bytes if isinstance(text, bytes) else target.write_text)(text)

    def remove(self, path):
        target = self.root / path
        shutil.rmtree(target) if target.is_dir() and not target.is_symlink() else target.unlink()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '--allow-empty', '-m', message)
        return self.git('rev-parse', 'HEAD').strip()

    def science(self, *paths, today=TODAY):
        return lanes.science_on_pr(list(paths), self.root, self.base, ci.relevant, today)

    def reason(self, path, today=TODAY):
        return self.science(path, today=today)[1].get(path)

    def route(self, *paths, event='pull_request'):
        return lanes.route_lanes(list(paths), self.root, self.base, event, ci.relevant, TODAY)

    def close(self):
        self.temp.cleanup()


class RepoCase(unittest.TestCase):
    def repo(self, **kwargs):
        repo = Repo(**kwargs)
        self.addCleanup(repo.close)
        return repo


# A. Rules ---------------------------------------------------------------------------------------------------
class RuleTests(unittest.TestCase):
    def test_every_tracked_path_matches_a_rule(self):
        unknown = [p for p in tracked() if lanes.classify(p)[1] == ['U00']]
        self.assertEqual([], unknown, 'add a rule to scripts/ci_lanes.py for these paths')

    def test_table_cases(self):
        cases = {'_drafts/x.md': {'editorial'}, '_sass/_x.scss': {'ui'}, 'assets/css/main.scss': {'ui'},
                 'README.md': {'editorial'}, '.github/workflows/build-check.yml': set(lanes.ALL),
                 'scripts/ci_lanes.py': set(lanes.ALL), '_config.yml': set(lanes.ALL),
                 'newdir/x.txt': set(lanes.ALL), 'scripts/new_tool.py': set(lanes.ALL)}
        for path, expected in cases.items():
            self.assertEqual(expected, set(lanes.classify(path)[0]), path)
        self.assertLessEqual({'ui', 'science'}, set(lanes.classify('_layouts/post.html')[0]))
        for path in ('newdir/x.txt', 'scripts/new_tool.py'):
            self.assertEqual(['U00'], lanes.classify(path)[1], path)

    def test_generated_paths_are_editorial(self):
        for path in ('glossary/x/feed.json', 'feed/x.bib', 'feed/x.ris', 'feed/x.hayagriva.yaml', 'tags/x/index.html',
                     'lists/x.pdf', '_data/permaids.yml', '_data/timestamps.yml', '_data/timestamps-meta.yml'):
            found, rules = lanes.classify(path)
            self.assertIn('editorial', found, path)
            self.assertNotEqual(['U00'], rules, path)

    def test_frontmatter_job_inputs_are_editorial(self):
        for path in ('scripts/build_audio.rb', 'scripts/test_audio.rb', 'scripts/build_timestamps.rb',
                     'scripts/test_timestamps.rb', 'scripts/test_validator.rb', 'scripts/validate_frontmatter.rb',
                     '.github/vale/styles/OnConsensus/HypeWords.yml', '_data/schemas.yml', '_data/sections.yml',
                     'images/x.png'):
            self.assertIn('editorial', lanes.classify(path)[0], path)

    def test_glob_syntax(self):
        self.assertTrue(lanes.glob_regex('a/*.md').fullmatch('a/x.md'))
        self.assertFalse(lanes.glob_regex('a/*.md').fullmatch('a/b/x.md'))
        self.assertTrue(lanes.glob_regex('a/**').fullmatch('a/b/c'))
        self.assertTrue(lanes.glob_regex('{x,y}.txt').fullmatch('y.txt'))
        self.assertFalse(lanes.glob_regex('{x,y}.txt').fullmatch('z.txt'))


# B. Science superset on the real tree (base = HEAD) ----------------------------------------------------------
class SupersetTests(unittest.TestCase):
    def science(self, paths):
        return lanes.science_on_pr(list(paths), ROOT, 'HEAD', ci.relevant)[1]

    def test_every_evidence_input_is_science(self):
        inputs = list(evidence.input_files(ROOT, studies()))
        self.assertTrue(inputs)
        reasons = self.science(inputs)
        self.assertEqual([], [p for p in inputs if p not in reasons])

    def test_constraint_four_paths_are_science(self):
        paths = ['methodology/README.md', 'scripts/new_experiment_x.py', 'scripts/experiment-tools/x.py',
                 'scripts/run_experiments.py', 'scripts/run_council_pilot.py', 'scripts/build_methodology.rb',
                 '_layouts/post.html', '_includes/methodology-appendix.html', '_includes/article-card.html',
                 '_config.yml', 'Gemfile', 'Gemfile.lock', '.github/workflows/experiments.yml',
                 '.github/workflows/bounded-dispatch.yml', 'scripts/case_ledger.py', 'scripts/intake_run_artifact.py']
        reasons = self.science(paths)
        self.assertEqual([], [p for p in paths if p not in reasons])

    def test_only_narrowable_classes_lose_science(self):
        relevant = [p for p in tracked() if ci.relevant([p])]
        reasons = self.science(relevant)
        narrowed = [p for p in relevant if p not in reasons]
        self.assertEqual([], [p for p in narrowed if not NARROW.fullmatch(p)])

    def test_widened_relevance_and_status_pins(self):
        for path in ('_third_party/go-modules/x', '_authors/a.md', '_series/s.md', 'feed.xml', 'atom.xml', 'feed.json',
                     'search.json', 'podcast.xml', 'scripts/validate_frontmatter.rb', 'scripts/stage_go_modules.py',
                     'scripts/ci_lanes.py', 'scripts/test_ci_lanes.py', '_drafts/new-study.md'):
            self.assertTrue(ci.relevant([path]), path)
        for path in ('README.md', 'scripts/build_feeds.rb', 'scripts/experiments/x.py', 'scripts/experiment_notes.md'):
            self.assertFalse(ci.relevant([path]), path)


# C. Content rules -----------------------------------------------------------------------------------------------
class DraftTests(RepoCase):
    def test_plain_draft_edit_is_not_science(self):
        repo = self.repo()
        repo.write('_drafts/plain.md', article(body='New words.\n'))
        self.assertEqual((False, {}), repo.science('_drafts/plain.md'))

    def test_research_signs_make_a_draft_science(self):
        cases = {
            'data-result': ('_drafts/plain.md', article(body='<span data-result="x">1</span>\n')),
            'block tag': ('_drafts/plain.md', article(extra='tags:\n  - experiments\n')),
            'flow tag': ('_drafts/plain.md', article(extra='tags: [a, experiments]\n')),
            'front substring': ('_drafts/plain.md', article(extra='description: "Notes on experiments"\n')),
            'experiment slug': ('_drafts/experiment-new.md', article()),
            'study at HEAD': ('_drafts/alpha-study.md', article()),
            'claims slug': ('_drafts/alpha-article.md', article()),
        }
        for name, (path, text) in cases.items():
            with self.subTest(name):
                repo = self.repo()
                repo.write(path, text)
                self.assertIsNotNone(repo.reason(path), name)

    def test_study_or_methodology_only_at_base_or_head(self):
        repo = self.repo(files={'_drafts/beta-study.md': article(), '_drafts/delta.md': article(),
                                '_drafts/gamma.md': article(), 'methodology/delta/notes.txt': 'x'},
                         studies=('alpha-study', 'beta-study'))
        repo.write('scripts/run_experiments.py', 'STUDIES = (\n    "alpha-study",\n)\n')
        repo.remove('methodology/delta')
        repo.write('methodology/gamma/notes.txt', 'x')
        for path in ('_drafts/beta-study.md', '_drafts/delta.md', '_drafts/gamma.md'):
            repo.write(path, article(body='Edited.\n'))
            self.assertIsNotNone(repo.reason(path), path)

    def test_signs_only_in_the_base_blob(self):
        repo = self.repo(files={'_drafts/was.md': article(body='<span data-result="x">1</span>\n')})
        repo.write('_drafts/was.md', article(body='Plain now.\n'))
        self.assertIn('BASE', repo.reason('_drafts/was.md'))

    def test_fail_safe_paths(self):
        repo = self.repo(files={'_drafts/gone.md': article(), '_drafts/old-name.md': article()})
        repo.remove('_drafts/gone.md')
        self.assertIn('C04', repo.reason('_drafts/gone.md'))
        repo.git('mv', '_drafts/old-name.md', '_drafts/new-name.md')
        repo.commit('rename')
        renamed = lanes.science_on_pr(self.diff(repo), repo.root, repo.base, ci.relevant, TODAY)[1]
        self.assertIn('C04', renamed['_drafts/old-name.md'])
        repo.write('_drafts/sub/x.md', article())
        repo.write('_drafts/x.markdown', article())
        repo.write('_drafts/bytes.md', b'---\ntitle: caf\xe9\n---\n')
        repo.write('_drafts/escape.md', '---\ntitle: "a \\q"\n---\n')
        (repo.root / '_drafts/link.md').symlink_to('plain.md')
        for path in ('_drafts/sub/x.md', '_drafts/x.markdown', '_drafts/bytes.md', '_drafts/escape.md',
                     '_drafts/link.md'):
            self.assertIn('C04', repo.reason(path), path)

    def diff(self, repo):
        previous = os.getcwd()
        os.chdir(repo.root)
        try:
            return ci.changed_paths(repo.base, 'HEAD', no_renames=True)
        finally:
            os.chdir(previous)


class PostTests(RepoCase):
    POST = '_posts/2026-01-01-old.md'

    def test_body_only_edit_of_a_past_post_is_not_science(self):
        repo = self.repo()
        repo.write(self.POST, article('Old', '2026-01-01 00:00:00 +0000', body='Edited.\n'))
        self.assertIsNone(repo.reason(self.POST))

    def test_other_front_matter_edits_are_not_science(self):
        repo = self.repo()
        repo.write(self.POST, article('Renamed', '2026-01-01 00:00:00 +0000', extra='layout: post\n'))
        self.assertIsNone(repo.reason(self.POST))

    def test_new_post_in_a_feed_with_room_is_not_science(self):
        repo = self.repo()
        repo.write('_posts/2026-02-01-new.md', article('New', '2026-02-01 00:00:00 +0000'))
        self.assertIsNone(repo.reason('_posts/2026-02-01-new.md'))

    def test_recent_or_future_dates_are_science(self):
        repo = self.repo()
        recent = f'_posts/{TODAY - datetime.timedelta(days=1)}-recent.md'
        repo.write(recent, article('Recent'))
        self.assertIn('C02a', repo.reason(recent))
        repo.write(self.POST, article('Old', '2027-01-01 00:00:00 +0000'))
        self.assertIn('C02a', repo.reason(self.POST))
        older = f'_posts/{TODAY - datetime.timedelta(days=2)}-older.md'
        repo.write(older, article('Older'))
        self.assertIsNone(repo.reason(older))

    def test_unparseable_dates_are_science(self):
        repo = self.repo()
        repo.write(self.POST, article('Old', 'soon'))
        self.assertIn('C02b', repo.reason(self.POST))
        repo.write('_posts/undated.md', article('Undated'))
        self.assertIn('C02b', repo.reason('_posts/undated.md'))
        repo.write('_posts/2026-02-30-bad.md', article('Bad'))
        self.assertIn('C02b', repo.reason('_posts/2026-02-30-bad.md'))

    def full_feed(self, extra_posts):
        files = {f'_posts/2025-01-{day:02d}-p{day}.md': article(f'P{day}', f'2025-01-{day:02d} 00:00:00 +0000')
                 for day in range(1, extra_posts + 1)}
        files['_drafts/alpha-article.md'] = article('Study', '2026-03-01 00:00:00 +0000')
        return self.repo(files=files)

    def test_feed_pressure_sends_new_and_redated_posts_to_science(self):
        repo = self.full_feed(29)  # 29 + the base post + one research draft = 31 entries at BASE
        self.assertEqual(31, lanes.make_context(repo.root, repo.base, TODAY).feed_entries())
        repo.write('_posts/2026-02-01-new.md', article('New', '2026-02-01 00:00:00 +0000'))
        self.assertIn('C02c', repo.reason('_posts/2026-02-01-new.md'))
        repo.write(self.POST, article('Old', '2026-01-02 00:00:00 +0000'))
        self.assertIn('C02c', repo.reason(self.POST))
        repo.write('_posts/2025-01-03-p3.md', article('P3', '2025-01-03 00:00:00 +0000', body='Edited.\n'))
        self.assertIsNone(repo.reason('_posts/2025-01-03-p3.md'))

    def test_feed_at_the_slice_is_not_full(self):
        repo = self.full_feed(27)  # with the new post: 27 + 1 + 1 + 1 = 30 entries, not more than 30
        repo.write('_posts/2026-02-01-new.md', article('New', '2026-02-01 00:00:00 +0000'))
        self.assertEqual(30, lanes.make_context(repo.root, repo.base, TODAY).feed_entries())
        self.assertIsNone(repo.reason('_posts/2026-02-01-new.md'))

    def test_feed_slice_comes_from_the_rendering_check(self):
        self.assertEqual(load('check_experiment_rendering').FEED_SLICE, lanes.feed_slice())

    def test_slug_and_permalink_changes(self):
        repo = self.repo()
        repo.write(self.POST, article('Old', '2026-01-01 00:00:00 +0000', extra='slug: other\n'))
        self.assertIn('C02d', repo.reason(self.POST))
        repo.write(self.POST, article('Old', '2026-01-01 00:00:00 +0000', extra='permalink: /x/\n'))
        self.assertIn('C02d', repo.reason(self.POST))
        repo.write('_posts/2026-02-01-a.md', article('A', '2026-02-01', extra='permalink: /feed/alpha-article/\n'))
        self.assertIn('C02d', repo.reason('_posts/2026-02-01-a.md'))
        repo.write('_posts/2026-02-02-b.md', article('B', '2026-02-02', extra='slug: alpha-study\n'))
        self.assertIn('C02d', repo.reason('_posts/2026-02-02-b.md'))
        repo.write('_posts/2026-02-03-c.md', article('C', '2026-02-03', extra='slug: unrelated\n'))
        self.assertIsNone(repo.reason('_posts/2026-02-03-c.md'))

    def test_timestamp_proofs_and_other_post_files(self):
        repo = self.repo()
        self.assertIsNone(repo.reason('_posts/2026-01-01-old.md.ots'))
        self.assertIn('C04', repo.reason('_posts/x.html'))


class RouteTests(RepoCase):
    def test_unions_and_edges(self):
        repo = self.repo()
        self.assertTrue(repo.science('_drafts/plain.md', '_data/x.yml')[0])
        self.assertFalse(repo.science('_drafts/plain.md', 'assets/x.css')[0])
        empty = repo.route()
        self.assertFalse(empty['lanes']['science'])
        self.assertTrue(empty['lanes']['editorial'])
        for event in ('push', 'workflow_dispatch'):
            self.assertEqual(dict.fromkeys(lanes.LANES, True), repo.route('README.md', event=event)['lanes'])

    def test_featured_image_turns_editorial_on(self):
        repo = self.repo(files={'_posts/2026-01-05-f.md': article(
            'F', '2026-01-05', extra='featured_image: "/assets/img/feature.png"\n')})
        self.assertFalse(repo.route('assets/img/other.png')['lanes']['editorial'])
        decision = repo.route('assets/img/feature.png')
        self.assertTrue(decision['lanes']['editorial'])
        self.assertIn('C03', decision['paths']['assets/img/feature.png']['rules'])

    def test_changed_paths_lists_both_sides_of_a_rename(self):
        repo = self.repo(files={'_drafts/old-name.md': article()})
        repo.git('mv', '_drafts/old-name.md', '_drafts/new-name.md')
        head = repo.commit('rename')
        previous = os.getcwd()
        os.chdir(repo.root)
        try:
            both = ci.changed_paths(repo.base, head, no_renames=True)
            plain = ci.changed_paths(repo.base, head)
        finally:
            os.chdir(previous)
        self.assertEqual(['_drafts/new-name.md', '_drafts/old-name.md'], sorted(both))
        legacy = subprocess.check_output(['git', 'diff', '--name-only', repo.base, head, '--'], cwd=repo.root,
                                         text=True).splitlines()
        self.assertEqual(legacy, plain)

    def run_route(self, repo, event_name, event):
        events = repo.root / '.event.json'
        events.write_text(json.dumps(event))
        out, summary = repo.root / '.out', repo.root / '.summary'
        env = {**os.environ, 'GITHUB_EVENT_NAME': event_name, 'GITHUB_EVENT_PATH': str(events),
               'GITHUB_OUTPUT': str(out), 'GITHUB_STEP_SUMMARY': str(summary)}
        subprocess.run([sys.executable, '-I', str(SCRIPTS / 'ci_lanes.py'), 'route'], cwd=repo.root, env=env,
                       check=True, capture_output=True, text=True)
        return dict(line.split('=', 1) for line in out.read_text().splitlines()), summary.read_text()

    def test_route_writes_every_lane(self):
        repo = self.repo()
        repo.write('_sass/_x.scss', 'a {}\n')
        head = repo.commit('head')
        outputs, summary = self.run_route(repo, 'pull_request',
                                          {'pull_request': {'base': {'sha': repo.base}, 'head': {'sha': head}}})
        self.assertEqual({'editorial': 'false', 'science': 'false', 'ui': 'true', 'release': 'false',
                          'infra': 'false'}, outputs)
        self.assertIn('_sass/_x.scss', summary)
        outputs, _ = self.run_route(repo, 'pull_request',
                                    {'pull_request': {'base': {'sha': '0' * 40}, 'head': {'sha': head}}})
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), outputs)
        outputs, _ = self.run_route(repo, 'push', {'before': repo.base, 'after': head})
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), outputs)


# E. status() ------------------------------------------------------------------------------------------------
class StatusTests(unittest.TestCase):
    def needs(self, on=True, vale=None, frontmatter=None, result='success'):
        expected = 'success' if on else 'skipped'
        return {'lanes': {'result': result, 'outputs': {'editorial': str(on).lower()}},
                'vale': {'result': vale or expected}, 'frontmatter': {'result': frontmatter or expected}}

    def test_status(self):
        self.assertIn('checks passed', lanes.status(self.needs(True)))
        self.assertIn('explicitly skipped', lanes.status(self.needs(False)))
        bad = [self.needs(result='failure'), self.needs(vale='success', on=False),
               self.needs(frontmatter='skipped', on=True), self.needs(vale='cancelled'), {'lanes': {'result': 'success'}}]
        missing = self.needs()
        missing['lanes']['outputs']['editorial'] = ''
        for needs in [*bad, missing]:
            with self.assertRaises(ValueError, msg=needs):
                lanes.status(needs)


# F. Guards --------------------------------------------------------------------------------------------------
class GuardTests(unittest.TestCase):
    def test_always_reporting_workflows_have_no_path_filter(self):
        for name in ('experiments.yml', 'editorial.yml', 'build-check.yml', 'preview.yml'):
            head = (WORKFLOWS / name).read_text().split('\njobs:', 1)[0]
            self.assertNotRegex(head, r'\n\s+paths(-ignore)?:', name)

    def test_required_job_names_exist(self):
        names = set()
        for path in WORKFLOWS.glob('*.yml'):
            names |= set(re.findall(r'^    name: (.+)$', path.read_text(), re.M))
        for name in ('Scientific evidence', 'Manually bounded council handover pilot', 'Jekyll build + htmlproofer',
                     'Vale prose linter', 'Frontmatter validator', 'Build site', 'Editorial lane'):
            self.assertIn(name, names)

    def test_only_one_experiment_workflow(self):
        self.assertEqual(['experiments.yml'], sorted(p.name for p in WORKFLOWS.glob('*experiment*.yml')))

    def test_router_is_not_an_evidence_input(self):
        inputs = evidence.input_files(ROOT, studies())
        for path in ('scripts/ci_lanes.py', 'scripts/test_ci_lanes.py'):
            self.assertIsNone(ci.EXPERIMENT_SCRIPT.fullmatch(path), path)
            self.assertNotIn(path, inputs)

    def concurrency_blocks(self, text):
        blocks = []
        for match in re.finditer(r'^( *)concurrency:(.*)$', text, re.M):
            indent, block = len(match.group(1)), [match.group(2)]
            for line in text[match.end():].split('\n')[1:]:
                if line.strip() and len(line) - len(line.lstrip()) <= indent:
                    break
                block.append(line)
            blocks.append('\n'.join(block))
        return blocks

    def test_reserved_concurrency_groups(self):
        for group, owner in (('pages-deploy', 'deploy.yml'), ('archive-scientific-evidence-main', 'experiments.yml')):
            users = sorted(p.name for p in WORKFLOWS.glob('*.yml')
                           if any(group in block for block in self.concurrency_blocks(p.read_text())))
            self.assertEqual([owner], users, group)

    def test_ledger_loads_experiment_ci_alone(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / 'experiment_ci.py'
            shutil.copy(SCRIPTS / 'experiment_ci.py', copy)
            alone = load('experiment_ci_alone', copy)
            self.assertTrue(alone.relevant(['methodology/x']))
            self.assertFalse(alone.relevant(['README.md']))
            self.assertTrue(alone.pr_relevant(['README.md'], 'HEAD'))

    def test_studies_parse_like_the_rendering_check(self):
        self.assertTrue(studies())
        self.assertEqual(load('check_experiment_rendering').studies(ROOT), studies())
        self.assertEqual(studies(), lanes.studies_at(ROOT, 'HEAD'))


if __name__ == '__main__':
    unittest.main()
