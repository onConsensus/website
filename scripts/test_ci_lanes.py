"""Tests for the pull-request lane router (scripts/ci_lanes.py) and its use by experiment_ci."""
import datetime
import fnmatch
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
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


# How the workflows run the Python tests ---------------------------------------------------------------------
def run_commands(text):
    """The shell lines of every step-level `run:` in a workflow, `\\` continuations joined.

    Only these can run a test. A test file named in `on.paths`, in a YAML comment, or under a `run:` key that
    is not a key of a step (an input under `with:`, a line of some other block scalar) is not run."""
    lines, commands = text.split('\n'), []
    steps = item = None  # the indent of the enclosing `steps:` key, and of the steps listed under it
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        indent = len(line) - len(stripped)
        if steps is not None and indent <= steps:
            steps = item = None
        if stripped == 'steps:':
            steps, item = indent, None
            continue
        if steps is not None and item is None and stripped.startswith('- '):
            item = indent
        match = re.match(r'(- )?run:(?: (.*))?$', stripped)
        block = None
        if match and item is not None and indent == (item if match.group(1) else item + 2):
            block = [(match.group(2) or '').strip()]
        if re.search(r'(?:^|[:-]) *[|>][+-]?$', stripped):  # a block scalar: a step's script, or text to skip
            key = indent + len(match.group(1) or '') if match else indent
            body = []
            while index < len(lines) and (not lines[index].strip()
                                          or len(lines[index]) - len(lines[index].lstrip()) > key):
                body.append(lines[index])
                index += 1
            block = body if block is not None else None
        if block is not None:
            script = '\n'.join(line for line in block if not line.lstrip().startswith('#'))
            commands += [' '.join(line.split()) for line in script.replace('\\\n', ' ').split('\n') if line.strip()]
    return commands


def unittest_arguments(command):
    """The argument lists of the `python -m unittest` calls one shell line makes.

    The line is split as the shell splits it, so a trailing comment is dropped and a quoted string stays one
    word: `echo "python -m unittest x"` calls nothing. A line the splitter cannot read calls nothing."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return []
    simple, calls = [[]], []
    for word in words:
        if set(word) <= set('();|&'):
            simple.append([])
        else:
            simple[-1].append(word)
    for words in simple:
        while words and re.fullmatch(r'[A-Za-z_]\w*=.*', words[0]):
            words = words[1:]
        if not words or not re.fullmatch(r'python(\d+(\.\d+)*)?', PurePosixPath(words[0]).name):
            continue
        for at in range(1, len(words) - 1):
            if words[at:at + 2] == ['-m', 'unittest']:
                calls.append(words[at + 2:])
            if not words[at].startswith('-') or words[at] == '-m':
                break
    return calls


UNITTEST_VALUES = {'s': 'start', 'p': 'pattern', 't': 'top', 'k': 'filter'}
UNITTEST_LONG_VALUES = {'--start-directory': 'start', '--pattern': 'pattern', '--top-level-directory': 'top',
                        '--durations': 'durations'}


def unittest_options(arguments):
    """(options that take a value, positional arguments) of a unittest command line, in any order and spelling."""
    options, positional = {}, []
    arguments = list(arguments)
    while arguments:
        argument = arguments.pop(0)
        if argument.startswith('--'):
            name, attached, value = argument.partition('=')
            known = [key for long, key in UNITTEST_LONG_VALUES.items() if len(name) > 2 and long.startswith(name)]
            if known:
                options[known[0]] = value if attached else arguments.pop(0) if arguments else ''
        elif argument.startswith('-') and len(argument) > 1:
            for at, letter in enumerate(argument[1:], 2):
                if letter in UNITTEST_VALUES:  # the rest of the word is the value, or else the next word is
                    options[UNITTEST_VALUES[letter]] = argument[at:] or (arguments.pop(0) if arguments else '')
                    break
        else:
            positional.append(argument)
    return options, positional


def selected_tests(commands, names):
    """The scripts/test_*.py files a list of shell lines runs through unittest.

    `discover` selects by its start directory and pattern. The default pattern, test*.py, applies only when
    the command gives no pattern at all: a pattern written in any other way must never read as 'every file'."""
    selected = set()
    for command in commands:
        for arguments in unittest_arguments(command):
            options, positional = unittest_options(arguments[1:] if arguments[:1] == ['discover'] else arguments)
            if arguments[:1] == ['discover']:
                start = options.get('start', positional[0] if positional else '.')
                pattern = options.get('pattern', positional[1] if len(positional) > 1 else 'test*.py')
                if PurePosixPath(start).parts == ('scripts',):
                    selected |= {name for name in names if fnmatch.fnmatch(name, pattern)}
                continue
            for target in positional:
                if PurePosixPath(target).parent.parts == ('scripts',):  # scripts/test_x.py
                    selected.add(PurePosixPath(target).name)
                parts = target.split('.')  # test_x, test_x.Class, scripts.test_x.Class.method
                selected |= {f'{part}.py' for at, part in enumerate(parts) if parts[:at] in ([], ['scripts'])}
    return selected & set(names)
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


# B. Science coverage on the real tree (base = HEAD) ----------------------------------------------------------
# The PR rule covers every evidence input and every path the science jobs read. It is deliberately NARROWER than
# experiment_ci.relevant() for one set of classes (NARROW): top-level drafts and posts with no research, date or
# feed reason, posts' .md.ots proofs, assets/ and js/. No evidence input and no rendered-claims check reads those,
# so on a pull request they skip science; the push to main still runs science through relevant().
class ScienceCoverageTests(unittest.TestCase):
    def science(self, paths):
        return lanes.science_on_pr(list(paths), ROOT, 'HEAD', ci.relevant)[1]

    def test_every_evidence_input_is_science(self):
        # So no evidence input can sit in a narrowed class (plain articles, .md.ots, assets/, js/).
        inputs = list(evidence.input_files(ROOT, studies()))
        self.assertTrue(inputs)
        reasons = self.science(inputs)
        self.assertEqual([], [p for p in inputs if p not in reasons])

    def test_constraint_four_paths_are_science(self):
        paths = ['methodology/README.md', 'scripts/new_experiment_x.py', 'scripts/experiment-tools/x.py',
                 'scripts/run_experiments.py', 'scripts/run_council_pilot.py', 'scripts/build_methodology.rb',
                 '_layouts/post.html', '_includes/methodology-appendix.html', '_includes/article-card.html',
                 '_config.yml', 'Gemfile', 'Gemfile.lock', '.github/workflows/experiments.yml',
                 '.github/workflows/bounded-dispatch.yml', 'scripts/case_ledger.py', 'scripts/intake_run_artifact.py',
                 'scripts/check_archive_ledger.py', 'scripts/test_publication_archive.py',
                 'scripts/archive_evidence_with_retry.sh']
        reasons = self.science(paths)
        self.assertEqual([], [p for p in paths if p not in reasons])

    def test_pr_rule_is_narrower_than_relevant_only_for_the_narrowed_classes(self):
        relevant = [p for p in tracked() if ci.relevant([p])]
        reasons = self.science(relevant)
        narrowed = sorted(p for p in relevant if p not in reasons)
        classes = {'article' if lanes.ARTICLE.fullmatch(p) else p.split('/')[0] if not p.endswith('.md.ots') else 'ots'
                   for p in narrowed}
        self.assertLessEqual(classes, {'article', 'ots', 'assets', 'js'})
        self.assertTrue({'assets', 'js'} <= classes, 'assets/ and js/ are expected to be narrowed on the real tree')

    def test_only_narrowable_classes_lose_science(self):
        relevant = [p for p in tracked() if ci.relevant([p])]
        reasons = self.science(relevant)
        narrowed = [p for p in relevant if p not in reasons]
        self.assertEqual([], [p for p in narrowed if not NARROW.fullmatch(p)])

    def test_study_figures_are_science(self):
        for path in ('images/experiments/validator-return-thresholds.svg',
                     'images/experiments/validator-return-thresholds-narrow.svg'):
            found, rules = lanes.classify(path)
            self.assertIn('science', found, path)
            self.assertIn('S03', rules, path)
            self.assertIn('editorial', found, path)  # still an image: images/** (E07)
            self.assertIn(path, self.science([path]))
            self.assertTrue(ci.relevant([path]), path)
        self.assertFalse(ci.relevant(['images/posts/x.svg']))

    def test_widened_relevance_and_status_pins(self):
        for path in ('_third_party/go-modules/x', '_authors/a.md', '_series/s.md', 'feed.xml', 'atom.xml', 'feed.json',
                     'search.json', 'podcast.xml', 'scripts/validate_frontmatter.rb', 'scripts/stage_go_modules.py',
                     'scripts/ci_lanes.py', 'scripts/test_ci_lanes.py', '_drafts/new-study.md',
                     'scripts/check_archive_ledger.py', 'scripts/test_publication_archive.py',
                     'scripts/archive_evidence_with_retry.sh'):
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

    STUDY_DATE = datetime.date(2026, 3, 1)

    def full_feed(self, near, old=0):
        """A study draft dated STUDY_DATE, NEAR posts dated after it and OLD posts dated well before it."""
        files = {'_drafts/alpha-article.md': article('Study', f'{self.STUDY_DATE} 00:00:00 +0000')}
        for n in range(near):
            day = self.STUDY_DATE + datetime.timedelta(days=1 + n)
            files[f'_posts/{day}-p{n}.md'] = article(f'P{n}', f'{day} 00:00:00 +0000')
        for n in range(old):
            day = datetime.date(2024, 1, 1) + datetime.timedelta(days=n)
            files[f'_posts/{day}-o{n}.md'] = article(f'O{n}', f'{day} 00:00:00 +0000')
        return self.repo(files=files)

    def entries(self, repo):
        return lanes.make_context(repo.root, repo.base, TODAY).feed_entries()

    def test_feed_pressure_sends_new_posts_and_front_matter_edits_near_the_studies_to_science(self):
        repo = self.full_feed(30)  # the study draft + 30 posts after it = 31; the 2026-01-01 post is older
        self.assertEqual(31, self.entries(repo))
        cases = {
            'new post after the study': ('_posts/2026-03-15-new.md', article('New', '2026-03-15 00:00:00 +0000')),
            'new post on the day before the study (time zones)': (
                '_posts/2026-02-28-eve.md', article('Eve', '2026-02-28 23:00:00 -0800')),
            're-dated into the range': (self.POST, article('Old', '2026-03-20 00:00:00 +0000')),
            'time of day moved': ('_posts/2026-03-02-p0.md', article('P0', '2026-03-02 23:00:00 +0000')),
            'embargo added': ('_posts/2026-03-03-p1.md', article('P1', '2026-03-03 00:00:00 +0000',
                                                               extra='embargo_until: 2027-01-01\n')),
            'unpublished': ('_posts/2026-03-04-p2.md', article('P2', '2026-03-04 00:00:00 +0000',
                                                             extra='published: false\n')),
        }
        for name, (path, text) in cases.items():
            with self.subTest(name):
                repo = self.full_feed(30)
                repo.write(path, text)
                self.assertIn('C02c', repo.reason(path) or '', name)

    def test_feed_pressure_ignores_posts_older_than_every_study(self):
        repo = self.full_feed(30)
        repo.write('_posts/2025-06-01-backdated.md', article('Back', '2025-06-01 00:00:00 +0000'))
        self.assertIsNone(repo.reason('_posts/2025-06-01-backdated.md'))
        repo.write(self.POST, article('Old', '2026-01-02 00:00:00 +0000'))  # re-dated, still older
        self.assertIsNone(repo.reason(self.POST))
        repo.write('_posts/2026-03-05-p3.md', article('P3', '2026-03-05 00:00:00 +0000', body='Edited.\n'))
        self.assertIsNone(repo.reason('_posts/2026-03-05-p3.md'))

    def test_many_old_posts_do_not_fill_the_feed(self):
        repo = self.full_feed(2, old=40)  # 43 posts, but only the study and 2 posts are on or after its date
        self.assertEqual(3, self.entries(repo))
        repo.write('_posts/2026-03-15-new.md', article('New', '2026-03-15 00:00:00 +0000'))
        self.assertIsNone(repo.reason('_posts/2026-03-15-new.md'))
        repo.write('_posts/2024-01-03-o2.md', article('O2', '2024-01-03 00:00:00 +0000', extra='published: false\n'))
        self.assertIsNone(repo.reason('_posts/2024-01-03-o2.md'))

    def test_feed_at_the_slice_is_not_full(self):
        repo = self.full_feed(28)  # with the new post: 1 + 28 + 1 = 30 entries, not more than 30
        repo.write('_posts/2026-04-30-new.md', article('New', '2026-04-30 00:00:00 +0000'))
        self.assertEqual(30, self.entries(repo))
        self.assertIsNone(repo.reason('_posts/2026-04-30-new.md'))
        repo.write('research/_posts/2026-03-10-nested.md', article('Nested', '2026-03-10'))
        self.assertEqual(31, self.entries(repo))  # nested posts are read by Jekyll and counted
        self.assertIn('C02c', repo.reason('_posts/2026-04-30-new.md'))

    def test_feed_window_uses_research_posts_and_fails_safe(self):
        repo = self.full_feed(0, old=31)
        repo.write('_posts/2024-01-01-notes-on-alpha-study.md', article('R', '2024-01-01'))  # a research post
        self.assertEqual(1 + 1 + 31 + 1, self.entries(repo))  # draft + research post + old posts + 2026 post
        repo.remove('_posts/2024-01-01-notes-on-alpha-study.md')
        repo.write('_drafts/alpha-article.md', article('Study', 'soon'))  # unknown study date: count every post
        self.assertEqual(1 + 31 + 1, self.entries(repo))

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

    def test_post_named_after_a_study_is_research(self):
        repo = self.repo()
        for path in ('_posts/2026-01-20-notes-on-alpha-study.md', '_posts/2026-01-20-follow-up-alpha-article.md'):
            repo.write(path, article('Notes', '2026-01-20'))
            self.assertIn('C01', repo.reason(path), path)
        repo.write('_posts/2026-01-20-alpha-study-notes.md', article('Notes', '2026-01-20'))
        self.assertIsNone(repo.reason('_posts/2026-01-20-alpha-study-notes.md'))

    def test_key_spellings_the_parser_skips_are_science(self):
        for line in ('"date": 2099-01-01', "'date': 2099-01-01", 'date : 2099-01-01', '"slug": alpha-study',
                     "'permalink': /feed/x/", '<<: *defaults'):
            with self.subTest(line):
                repo = self.repo()
                path = '_posts/2020-01-01-q.md'
                repo.write(path, f'---\ntitle: Q\n{line}\n---\n\nBody.\n')
                self.assertIn('C02b', repo.reason(path) or '', line)
        repo = self.repo()
        repo.write('_posts/2020-01-01-q.md', '---\n  title: Q\n  date: 2099-01-01\n---\n')
        self.assertIn('C02b', repo.reason('_posts/2020-01-01-q.md'))
        repo = self.repo(files={'_posts/2020-01-02-b.md': '---\ntitle: B\n"date": 2099-01-01\n---\n'})
        repo.write('_posts/2020-01-02-b.md', article('B', '2020-01-02'))
        self.assertIn('C02b: front matter at BASE', repo.reason('_posts/2020-01-02-b.md'))

    def test_nested_correction_dates_are_not_front_matter_dates(self):
        repo = self.repo()
        repo.write(self.POST, article('Old', '2026-01-01 00:00:00 +0000',
                                      extra='corrections:\n  - date: 2099-01-01\n    note: "x"\n'))
        self.assertIsNone(repo.reason(self.POST))

    def test_nested_posts_and_drafts_are_science(self):
        repo = self.repo()
        for path in ('research/_posts/2099-01-01-future.md', 'research/_posts/2020-01-01-old.html',
                     'a/b/_drafts/x.md'):
            repo.write(path, article('N', '2020-01-01'))
            self.assertRegex(repo.reason(path), r'^(C04|U00)', path)  # .html has no rule at all: U00
            self.assertTrue(ci.relevant([path]), path)
            self.assertTrue(repo.route(path)['lanes']['science'], path)
        fixture = 'tests/_research_editions/x/_posts/2020-01-01-f.md'  # Jekyll skips _-prefixed folders
        self.assertIsNone(repo.reason(fixture))
        self.assertFalse(ci.relevant([fixture]))
        self.assertEqual(ci.NESTED_ARTICLE.pattern, lanes.NESTED.pattern)

    def test_timestamp_proofs_and_other_post_files(self):
        repo = self.repo()
        self.assertIsNone(repo.reason('_posts/2026-01-01-old.md.ots'))
        self.assertIn('C04', repo.reason('_posts/x.html'))


class AssetTests(RepoCase):
    MAIN_SCSS = '---\n# Front matter so Jekyll runs the SCSS converter.\n---\n@import "main";\n'

    def test_static_stylesheets_scripts_and_fonts_are_not_science(self):
        repo = self.repo(files={'assets/css/main.scss': self.MAIN_SCSS, 'js/app.js': 'x();\n',
                                'assets/fonts/a.woff2': b'\x00wOF2', 'assets/katex/README.md': '# KaTeX\n'})
        repo.write('assets/css/main.scss', self.MAIN_SCSS + 'a { b: c; }\n')
        repo.write('js/app.js', 'y();\n')
        repo.write('js/new.js', '// a new script\n')
        repo.write('assets/katex/README.md', '# KaTeX 0.16\n')
        repo.remove('assets/fonts/a.woff2')
        for path in ('assets/css/main.scss', 'js/app.js', 'js/new.js', 'assets/katex/README.md', 'assets/fonts/a.woff2'):
            self.assertIsNone(repo.reason(path), path)

    def test_feed_suffixes_are_science(self):
        repo = self.repo(files={'assets/old.xml': '<x/>'})
        repo.write('js/feed.json', '{}')
        repo.write('assets/data/list.JSON', '[]')
        repo.remove('assets/old.xml')
        for path in ('js/feed.json', 'assets/data/list.JSON', 'assets/old.xml'):
            self.assertIn('C05', repo.reason(path), path)

    def test_front_matter_that_can_place_output_is_science(self):
        repo = self.repo(files={'assets/css/keyed.scss': '---\nlayout: null\n---\n',
                                'js/gone.js': '---\npermalink: /feed/alpha-article/\n---\n'})
        repo.write('assets/css/keyed.scss', 'a { b: c; }\n')  # keys only at BASE
        repo.remove('js/gone.js')  # deleted, keys at BASE
        repo.write('assets/x.scss', '---\nredirect_from: /feed/alpha-article/\n---\n')
        repo.write('assets/page.html', '---\n---\n<p>{{ site.posts.first.title }}</p>\n')
        repo.write('assets/notes.md', '---\n# only a comment\n---\n')
        repo.write('js/unclosed.js', '---\n# never closed\n')
        for path in ('assets/css/keyed.scss', 'js/gone.js', 'assets/x.scss', 'assets/page.html', 'assets/notes.md',
                     'js/unclosed.js'):
            self.assertIn('C05', repo.reason(path), path)
        repo.write('assets/plain.html', '<p>static</p>\n')
        self.assertIsNone(repo.reason('assets/plain.html'))

    def test_symlinks_and_failures_are_science(self):
        repo = self.repo()
        (repo.root / 'assets').mkdir()
        os.symlink('../_posts', repo.root / 'assets/linked')
        self.assertIn('C04', repo.reason('assets/linked'))
        repo.write('js/bad.js', b'---\n\xff\n')
        self.assertIn('C04', repo.reason('js/bad.js'))
        self.assertIn('C04', lanes.science_reason('js/x.js', None, ci.relevant))
        self.assertIn('C04', repo.reason('js/never-existed.js'))

    def test_the_rendering_check_ignores_every_narrowed_asset_suffix(self):
        # C05 is safe only while check_experiment_rendering reads no built file it leaves narrowed. Put an Atom
        # feed under every suffix now tracked in assets/ and js/: the check must read only the C05 suffixes.
        rendering = load('check_experiment_rendering')
        suffixes = {PurePosixPath(p).suffix.lower() for p in tracked() if lanes.ASSET.fullmatch(p)}
        self.assertTrue(suffixes)
        self.assertFalse(suffixes & set(lanes.ASSET_FEED_SUFFIXES))
        # Plus feed-like suffixes nothing tracks yet, so a checker that starts reading them fails here first.
        suffixes |= {'.rss', '.atom', '.rdf', '.html', '.htm', '.txt', '.md', '.yml'}
        atom = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>t</title></entry></feed>'
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            (site / 'assets').mkdir()
            for suffix in sorted(suffixes) + ['']:
                (site / 'assets' / f'probe{suffix}').write_text(atom)
                (site / 'assets' / f'feed{suffix}').write_text(atom)
            read = {path.relative_to(site).as_posix() for path, _ in rendering.feed_entries(site)}
            self.assertEqual(set(), read)
            (site / 'assets/probe.xml').write_text(atom)
            (site / 'assets/feed.json').write_text('{"items": []}')
            read = {path.relative_to(site).as_posix() for path, _ in rendering.feed_entries(site)}
            self.assertEqual({'assets/probe.xml', 'assets/feed.json'}, read)


    def test_the_rendering_check_walks_the_site_only_for_feeds(self):
        # Pages and search.json are read at fixed paths (site / 'feed' / slug, site / 'search.json'); the only
        # walks over the built site are the two feed globs. A new walk would widen what assets/ and js/ can
        # change, so it must come with a C05 update.
        source = (SCRIPTS / 'check_experiment_rendering.py').read_text(encoding='utf-8')
        walks = re.findall(r'\bsite\.(r?glob|walk|iterdir)\(\s*([^)]*)\)', source)
        self.assertEqual([('rglob', '"*.xml"'), ('rglob', '"*.json"')], walks)
        self.assertNotIn('os.walk', source)
        self.assertEqual(set(lanes.ASSET_FEED_SUFFIXES), {'.xml', '.json'})


class RouteTests(RepoCase):
    def test_unions_and_edges(self):
        repo = self.repo()
        repo.write('assets/x.css', 'a { b: c; }\n')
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
        # A push lists the same paths as a pull request: git's rename detection would hide the old side.
        self.assertEqual(both, plain)
        legacy = subprocess.check_output(['git', 'diff', '--name-only', repo.base, head, '--'], cwd=repo.root,
                                         text=True).splitlines()
        self.assertEqual(['_drafts/new-name.md'], legacy)

    def test_changed_paths_are_literal_names(self):
        repo = self.repo()
        odd = b'docs/caf\xe9.txt'
        repo.write('methodology/café.txt', 'x\n')
        repo.write('docs/a\nb.txt', 'x\n')
        (repo.root / 'docs').joinpath(os.fsdecode(odd[5:])).write_text('x\n')
        head = repo.commit('names git would quote')
        previous = os.getcwd()
        os.chdir(repo.root)
        try:
            paths = ci.changed_paths(repo.base, head)
        finally:
            os.chdir(previous)
        self.assertEqual(sorted(['docs/a\nb.txt', 'docs/caf\\xe9.txt', 'methodology/café.txt']), sorted(paths))
        for path in paths:
            path.encode('utf-8')  # printable anywhere: no surrogate from a name that is not UTF-8

    def run_route(self, repo, event_name, event, python=('-I',), **variables):
        events = repo.root / '.event.json'
        events.write_text(json.dumps(event))
        out, summary = repo.root / '.out', repo.root / '.summary'
        for file in (out, summary):
            file.unlink(missing_ok=True)
        env = {**os.environ, 'GITHUB_EVENT_NAME': event_name, 'GITHUB_EVENT_PATH': str(events),
               'GITHUB_OUTPUT': str(out), 'GITHUB_STEP_SUMMARY': str(summary), **variables}
        run = subprocess.run([sys.executable, *python, str(SCRIPTS / 'ci_lanes.py'), 'route'], cwd=repo.root, env=env,
                             check=True, capture_output=True, text=True)
        self.stdout = run.stdout
        return (dict(line.split('=', 1) for line in out.read_text().splitlines()),
                summary.read_text(encoding='utf-8'))

    def pull_request(self, repo, head, **options):
        event = {'pull_request': {'base': {'sha': repo.base}, 'head': {'sha': head}}}
        return self.run_route(repo, 'pull_request', event, **options)

    def test_a_non_ascii_name_is_routed_by_its_own_rule(self):
        repo = self.repo()
        repo.write('methodology/café.txt', 'x\n')
        outputs, summary = self.pull_request(repo, repo.commit('head'))
        # Not U00: git would quote the name, the quoted string matched no rule and every lane ran.
        self.assertEqual({'editorial': 'false', 'science': 'true', 'ui': 'false', 'release': 'false',
                          'infra': 'false'}, outputs)
        self.assertIn('| `methodology/café.txt` | S01 |', summary)
        self.assertNotIn('::warning', self.stdout)

    def test_the_summary_is_utf8_whatever_the_locale(self):
        repo = self.repo()
        repo.write('methodology/café.txt', 'x\n')
        # Not -I, which would ignore PYTHONUTF8: in the C locale a file opened without an encoding is ASCII,
        # and writing the name would stop the route job after the lane outputs were written.
        outputs, summary = self.pull_request(repo, repo.commit('head'), python=('-B',), LC_ALL='C', PYTHONUTF8='0',
                                             PYTHONCOERCECLOCALE='0')
        self.assertEqual('true', outputs['science'])
        self.assertIn('| `methodology/café.txt` | S01 |', summary)

    def test_a_line_break_in_a_name_cannot_forge_a_workflow_command(self):
        repo = self.repo()
        repo.write('docs/a\r\n::error file=README.md::injected, 100%', 'x\n')
        outputs, summary = self.pull_request(repo, repo.commit('head'))
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), outputs)
        # A carriage return ends a line as a line feed does (splitlines, and the runner's log reader).
        commands = [line for line in self.stdout.splitlines() if line.lstrip().startswith('::')]
        self.assertEqual(['::warning file=docs/a%0D%0A%3A%3Aerror file=README.md%3A%3Ainjected%2C 100%25::'
                          'docs/a%0D%0A::error file=README.md::injected, 100%25 matches no CI-lane rule; '
                          'every lane runs. Add a rule to scripts/ci_lanes.py.'], commands)
        self.assertEqual([], [line for line in summary.splitlines() if line.lstrip().startswith('::')])
        self.assertIn('| `docs/a\\r\\n::error file=README.md::injected, 100%` | U00 |', summary)

    def test_a_name_that_is_not_utf8_still_routes(self):
        repo = self.repo()
        (repo.root / 'docs').mkdir()
        (repo.root / 'docs' / os.fsdecode(b'caf\xe9.txt')).write_text('x\n')
        outputs, summary = self.pull_request(repo, repo.commit('head'))  # check=True: the route job exits 0
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), outputs)
        self.assertIn('| `docs/caf\\xe9.txt` | U00 |', summary)
        self.assertIn('::warning file=docs/caf\\xe9.txt::', self.stdout)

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
        outputs, summary = self.run_route(repo, 'push', {'before': repo.base, 'after': head})
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), outputs)
        self.assertIn('| science | path filter |', summary)
        self.assertIn('on a push, its path filter', summary)

    def test_unknown_paths_turn_every_lane_on_with_a_warning(self):
        repo = self.repo()
        repo.write('scripts/new_tool.py', 'print(1)\n')
        head = repo.commit('head')
        events = repo.root / '.event.json'
        events.write_text(json.dumps({'pull_request': {'base': {'sha': repo.base}, 'head': {'sha': head}}}))
        out = repo.root / '.out'
        env = {**os.environ, 'GITHUB_EVENT_NAME': 'pull_request', 'GITHUB_EVENT_PATH': str(events),
               'GITHUB_OUTPUT': str(out)}
        env.pop('GITHUB_STEP_SUMMARY', None)
        run = subprocess.run([sys.executable, '-I', str(SCRIPTS / 'ci_lanes.py'), 'route'], cwd=repo.root, env=env,
                             check=True, capture_output=True, text=True)
        self.assertIn('::warning file=scripts/new_tool.py::', run.stdout)
        self.assertEqual(dict.fromkeys(lanes.LANES, 'true'), dict(l.split('=', 1) for l in out.read_text().splitlines()))


# E. status() ------------------------------------------------------------------------------------------------
class StatusTests(unittest.TestCase):
    def needs(self, on=True, vale=None, frontmatter=None, result='success'):
        expected = 'success' if on else 'skipped'
        return {'lanes': {'result': result, 'outputs': {'editorial': str(on).lower()}},
                'vale': {'result': vale or expected}, 'frontmatter': {'result': frontmatter or expected}}

    def test_status(self):
        self.assertIn('checks passed', lanes.status(self.needs(True)))
        self.assertIn('explicitly skipped', lanes.status(self.needs(False)))
        bad = [self.needs(vale='success', on=False), self.needs(frontmatter='skipped', on=True),
               self.needs(vale='cancelled'), {'lanes': {'result': 'success'}}]
        missing = self.needs()
        missing['lanes']['outputs']['editorial'] = ''
        for needs in [*bad, missing]:
            with self.assertRaises(ValueError, msg=needs):
                lanes.status(needs)

    def test_a_failed_router_runs_the_checks_and_says_so(self):
        for vale in ('success', 'skipped'):
            with self.assertRaises(ValueError) as caught:
                lanes.status(self.needs(result='failure', vale=vale, frontmatter='success'))
            self.assertIn("'Route pull request lanes' job did not decide", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            lanes.status(self.needs(result='failure', vale='skipped', frontmatter='success'))
        self.assertIn('vale: expected success, observed skipped', str(caught.exception))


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

    TOP_LEVEL_WRITERS = {'audio.yml', 'broadsheet.yml', 'list-bundles.yml'}

    def test_every_job_has_a_time_limit(self):
        for path in sorted(WORKFLOWS.glob('*.yml')):
            missing = {name for name, job in self.jobs(path.name).items() if '\n    timeout-minutes: ' not in '\n' + job}
            self.assertEqual(set(), missing, path.name)

    def test_the_time_limits_leave_room_for_the_longest_measured_runs(self):
        # #284, P1. Longest successful job in seconds, from 300 deploy runs (7 to 23 December 2026) and 200 experiments
        # runs. rollback has one full run. The two served-site checks poll twice for up to 300 seconds each.
        longest = {'deploy.yml': {'decide': 9, 'build': 1177, 'verify': 106, 'publish': 346, 'postverify': 600,
                                  'rollback': 69, 'rollback_publish': 346, 'rollback_postverify': 600},
                   'experiments.yml': {'relevance': 35, 'evidence': 19}}
        for name, jobs in longest.items():
            for job, seconds in jobs.items():
                limit = re.search(r'^    timeout-minutes: (\d+)$', self.jobs(name)[job], re.M)
                self.assertGreaterEqual(int(limit.group(1)) * 60, 2 * seconds, (name, job))

    def test_every_action_is_pinned_to_a_commit(self):
        for path in sorted(WORKFLOWS.glob('*.yml')):
            for action in re.findall(r'^\s*(?:- )?uses: (.+)$', path.read_text(), re.M):
                self.assertRegex(action, r'^(\./\S+|[^@\s]+@[0-9a-f]{40} # \S+)$', path.name)

    def test_every_installed_tool_has_an_exact_version(self):
        exact = {'npm': r'^(@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+$', 'pip': r'^[\w.-]+==[\w.]+$'}
        checked = 0
        for path in sorted(WORKFLOWS.glob('*.yml')):
            source = re.sub(r'^\s*#.*$', '', path.read_text(), flags=re.M).replace('\\\n', ' ')
            for tool, arguments in re.findall(r'\b(npm|pip) (?:install|i) (.+)$', source, re.M):
                specs = [word for word in arguments.split('&&')[0].split() if not word.startswith('-')]
                self.assertTrue(specs, (path.name, arguments))
                for spec in specs:
                    self.assertRegex(spec, exact[tool], path.name)
                    checked += 1
            for arguments in re.findall(r'\bgem install (.+)$', source, re.M):
                self.assertRegex(arguments, r'--version "?\d+\.\d+\.\d+"?$', path.name)
            for spec in re.findall(r'\bgo install (\S+)', source):
                self.assertRegex(spec, r'@v\d+\.\d+\.\d+$', path.name)
        self.assertGreater(checked, 3)

    CI_TOOLS = ROOT / '.github/ci-tools'

    def test_the_node_tools_are_locked(self):
        # Two Playwright versions on purpose: a different bundled Chromium would redraw the committed baselines.
        expected = {'render': {'playwright': '1.65.2'},
                    'visual': {'pixelmatch': '5.3.0', 'playwright': '1.62.1', 'pngjs': '7.0.0'}}
        self.assertEqual(sorted(expected), sorted(p.parent.name for p in self.CI_TOOLS.glob('*/package.json')))
        for name, wanted in expected.items():
            with self.subTest(name):
                self.assertEqual(wanted, json.loads((self.CI_TOOLS / name / 'package.json').read_text())['dependencies'])
                packages = json.loads((self.CI_TOOLS / name / 'package-lock.json').read_text())['packages']
                self.assertEqual(wanted, packages.pop('')['dependencies'])
                for tool, version in wanted.items():
                    self.assertEqual(version, packages[f'node_modules/{tool}']['version'])
                for path, package in packages.items():
                    self.assertTrue(package['resolved'].startswith('https://registry.npmjs.org/'), path)
                    self.assertTrue(package['integrity'].startswith('sha512-'), path)

    def test_each_browser_job_installs_its_locked_set(self):
        installs = {}
        for path in sorted(WORKFLOWS.glob('*.yml')):
            for job, text in self.jobs(path.name).items():
                self.assertNotRegex('\n'.join(run_commands(text)), r'\bnpm (i|install|init)\b(?! -g wrangler@)', path.name)
                found = re.findall(r'bash \.github/ci-tools/install\.sh (\S+)', '\n'.join(run_commands(text)))
                if found:
                    installs[path.name, job] = found
        self.assertEqual({('broadsheet-vrt.yml', 'vrt'): ['visual'], ('broadsheet.yml', 'build'): ['render'],
                          ('deploy.yml', 'build'): ['render'], ('list-bundles.yml', 'build'): ['render'],
                          ('preview.yml', 'build'): ['render'], ('preview.yml', 'publication'): ['visual'],
                          ('preview.yml', 'visual-diff'): ['visual'], ('preview.yml', 'mobile'): ['visual'],
                          ('screenshot-baselines.yml', 'refresh'): ['visual']}, installs)

    def test_dependabot_leaves_study_inputs_alone(self):
        source = (ROOT / '.github/dependabot.yml').read_text()
        self.assertEqual(['github-actions'], re.findall(r'package-ecosystem: (\S+)', source))
        self.assertIn('    exclude-paths:\n      - .github/workflows/experiments.yml\n', source)

    def test_each_runtime_has_one_version(self):
        # The science jobs pin Node exactly for replays, and experiments.yml is a study input: its literals stay.
        ruby, node = ((ROOT / name).read_text().strip() for name in ('.ruby-version', '.node-version'))
        self.assertRegex(ruby, r'^\d+\.\d+$')
        literal = {'ruby': {}, 'node': {}, 'python': {}}
        for path in sorted(WORKFLOWS.glob('*.yml')):
            source = path.read_text()
            for runtime, version in re.findall(r'''\b(ruby|node|python)-version: ['"]?([^\s'"}]+)''', source):
                if (runtime, version) != ('ruby', '.ruby-version'):
                    literal[runtime].setdefault(path.name, set()).add(version)
            for name in re.findall(r'node-version-file: (\S+)', source):
                self.assertEqual('.node-version', name, path.name)
            for job, text in self.jobs(path.name).items():
                for action in re.findall(r'(?:setup-ruby|setup-node)@', text):
                    self.assertLess(text.index('actions/checkout@'), text.index(action), (path.name, job))
        self.assertEqual({'experiments.yml': {'3.2'}}, literal['ruby'])
        science = ('cold-replay.yml', 'experiments.yml', 'research-release.yml')
        self.assertEqual({name: {'24.22.3'} for name in science}, literal['node'])
        self.assertEqual(1, len(set().union(*literal['python'].values())))
        self.assertRegex(node, r'^\d+$')

    def test_the_baseline_writer_runs_only_on_a_requested_refresh(self):
        jobs = self.jobs('broadsheet-vrt.yml')
        self.assertIn("\n    if: ${{ github.event_name == 'workflow_dispatch' && "
                      "github.event.inputs.refresh_baselines == 'true' }}\n", jobs['refresh'].split('    steps:', 1)[0])
        self.assertIn('\n    needs: vrt\n', jobs['refresh'])
        self.assertNotIn('push_with_retry.sh', jobs['vrt'])
        self.assertIn('persist-credentials: false', jobs['vrt'])
        for run in ('node ', 'jekyll', 'install.sh'):
            self.assertNotIn(run, '\n'.join(run_commands(jobs['refresh'])))

    def test_tokens_write_only_where_they_must(self):
        def writes(text):
            return set(re.findall(r'^ +([\w-]+): write\b', text, re.M))
        top = {path.name: writes(path.read_text().split('\njobs:', 1)[0]) for path in WORKFLOWS.glob('*.yml')}
        self.assertEqual(self.TOP_LEVEL_WRITERS, {name for name, scopes in top.items() if scopes})
        for name, expected in (('preview.yml', {'deploy': {'pull-requests'},
                                                'visual-report': {'contents', 'pull-requests'}}),
                               ('broadsheet-vrt.yml', {'refresh': {'contents'}}),
                               ('editorial.yml', {'vale': {'pull-requests'}})):
            found = {job: writes(text) for job, text in self.jobs(name).items()}
            self.assertEqual(expected, {job: scopes for job, scopes in found.items() if scopes}, name)

    def test_workflow_lint_is_advisory_and_tests_itself(self):
        lint = (WORKFLOWS / 'workflow-lint.yml').read_text()
        self.assertLess(lint.index('tests/_workflow_lint/broken.yml >'), lint.index('actionlint -no-color -ignore'))
        self.assertIn('needs: missing', (ROOT / 'tests/_workflow_lint/broken.yml').read_text())

    def jobs(self, name):
        text = (WORKFLOWS / name).read_text().split('\njobs:\n', 1)[1]
        return dict(re.findall(r'^  ([\w-]+):\n((?:(?:    .*)?\n)*)', text, re.M))

    def test_router_checks_never_gate_the_editorial_jobs(self):
        jobs = self.jobs('editorial.yml')
        self.assertNotIn('unittest', jobs['lanes'])
        self.assertIn('unittest discover -s scripts -p \'test_ci_lanes.py\'', jobs['checks'])
        self.assertIn('test_publication_gate.WorkflowTests', jobs['checks'])
        fail_open = ("if: ${{ !cancelled() && (github.event_name != 'pull_request' || needs.lanes.result != 'success' "
                     "|| needs.lanes.outputs.editorial != 'false') }}")
        for job in ('vale', 'frontmatter'):
            self.assertIn('needs: lanes\n', jobs[job])
            self.assertIn(fail_open, jobs[job], job)
        self.assertIn('needs: [lanes, vale, frontmatter]', jobs['report'])

    def test_baseline_capture_cannot_be_suppressed(self):
        refresh = self.jobs('screenshot-baselines.yml')['refresh']
        for hidden in ('|| true', 'http.server', '2>/dev/null'):
            with self.subTest(hidden=hidden):
                self.assertNotIn(hidden, refresh)

    BASELINE_CAPTURE = 'SITE_DIR=_site OUT_DIR="$RUNNER_TEMP/baseline" MODE=capture node scripts/visual_diff.js'

    def test_baseline_capture_serves_the_built_site_and_fails_closed(self):
        commands = run_commands(self.jobs('screenshot-baselines.yml')['refresh'])
        self.assertIn('node scripts/visual_diff.js --self-test', commands)
        self.assertIn(self.BASELINE_CAPTURE, commands)

    def test_baseline_is_captured_before_it_is_pushed(self):
        commands = run_commands(self.jobs('screenshot-baselines.yml')['refresh'])
        self.assertIn(self.BASELINE_CAPTURE, commands)
        self.assertLess(commands.index(self.BASELINE_CAPTURE), commands.index('git push -f origin screenshot-baselines'))

    def test_baseline_checks_ignore_commented_commands(self):
        refresh = self.jobs('screenshot-baselines.yml')['refresh']
        for command in ('node scripts/visual_diff.js --self-test', self.BASELINE_CAPTURE):
            with self.subTest(command=command):
                commented = refresh.replace(f'          {command}\n', f'          # {command}\n')
                self.assertNotEqual(refresh, commented)
                self.assertNotIn(command, run_commands(commented))

    def test_the_local_layout_and_transfer_checks_run_on_pull_requests(self):
        # #280: they were local steps, and the mobile suite went stale unnoticed when an embargo lifted.
        mobile = self.jobs('preview.yml')['mobile']
        self.assertIn('\n    needs: build\n', mobile)
        self.assertNotRegex(mobile, r'\n    if:')
        self.assertIn('node tests/mobile/check_mobile.js', run_commands(mobile))
        self.assertIn('fetch-depth: 2', mobile)
        for path in ('_layouts', '_includes', '_sass', 'assets', 'js', 'tests/mobile'):
            self.assertRegex(mobile, rf' {path} ' if path != 'tests/mobile' else rf'\s{path} ', path)
        transfer = (WORKFLOWS / 'design-transfer.yml').read_text()
        self.assertIn('bash tests/handoff/check_transfer.sh', run_commands(transfer))
        self.assertIn('"scripts/design_transfer.rb"', transfer.split('\njobs:', 1)[0])

    def test_no_refusal_is_hidden_by_a_pipe_into_the_step_output(self):
        # A step's default shell has no pipefail: `refuse | tee -a "$GITHUB_OUTPUT"` passes (#282).
        for path in sorted(WORKFLOWS.glob('*.yml')):
            for step in path.read_text().split('\n      - '):
                if re.search(r'\| tee .*GITHUB_OUTPUT', step):
                    self.assertIn('pipefail', step.split('| tee', 1)[0], path.name)

    def test_visual_diff_self_test_runs_before_merge(self):
        head = (WORKFLOWS / 'preview.yml').read_text().split('\njobs:', 1)[0]
        self.assertRegex(head, r'\non:\n  pull_request:\n')
        publication = self.jobs('preview.yml')['publication']
        self.assertNotRegex(publication, r'\n    if:')
        self.assertIn('node scripts/visual_diff.js --self-test', run_commands(publication))

    VISUAL_COMPARE = ('SITE_DIR=_site OUT_DIR="$RUNNER_TEMP/visual" MODE=compare '
                      'BASELINE_DIR="$RUNNER_TEMP/baseline/screenshots" node scripts/visual_diff.js')

    def test_visual_diff_compares_the_built_site_without_the_deploy(self):
        job = self.jobs('preview.yml')['visual-diff']
        self.assertIn('\n    needs: build\n', job)
        self.assertNotRegex(job, r'\n    if:')
        for hidden in ('needs.deploy', 'PREVIEW_URL', '|| echo', '|| true', '2>/dev/null'):
            with self.subTest(hidden=hidden):
                self.assertNotIn(hidden, job)
        self.assertIn('\n    permissions:\n      contents: read\n', job)
        self.assertNotIn(': write', job)
        self.assertIn('          name: site\n          path: _site\n', job)
        commands = run_commands(job)
        self.assertIn('node scripts/visual_diff.js --self-test --compare', commands)
        self.assertIn(self.VISUAL_COMPARE, commands)

    def test_baselines_are_read_without_touching_the_checkout(self):
        commands = run_commands(self.jobs('preview.yml')['visual-diff'])
        fetch = 'git fetch --no-tags --depth=1 origin screenshot-baselines'
        archive = 'git archive FETCH_HEAD screenshots | tar -x -C "$RUNNER_TEMP/baseline"'
        self.assertIn('set -euo pipefail', commands)
        self.assertLess(commands.index(fetch), commands.index(archive))
        self.assertLess(commands.index(archive), commands.index(self.VISUAL_COMPARE))
        self.assertFalse([c for c in commands if 'git checkout' in c or '--work-tree' in c])

    def test_the_comparison_runs_once_and_the_report_renders_from_it(self):
        jobs = self.jobs('preview.yml')
        captures = [c for job in jobs.values() for c in run_commands(job)
                    if 'scripts/visual_diff.js' in c and '--self-test' not in c and '--render' not in c]
        self.assertEqual([self.VISUAL_COMPARE], captures)
        report = jobs['visual-report']
        self.assertIn('\n    needs: visual-diff\n', report)
        self.assertIn('node scripts/visual_diff.js --render "$RUNNER_TEMP/visual"', run_commands(report))
        self.assertIn('          name: visual-diff\n', report)

    def test_the_report_publishes_a_run_without_pixel_diffs(self):
        commands = run_commands(self.jobs('preview.yml')['visual-report'])
        mkdir = [i for i, c in enumerate(commands) if c.startswith('mkdir -p "$results/screenshots" "$results/diffs"')]
        copies = [i for i, c in enumerate(commands) if c.startswith('find "$results/')]
        self.assertEqual(1, len(mkdir))
        self.assertEqual(2, len(copies))
        self.assertLess(mkdir[0], min(copies))

    def test_only_the_same_repository_report_job_can_write(self):
        text = (WORKFLOWS / 'preview.yml').read_text()
        head = text.split('\njobs:', 1)[0]
        self.assertIn('\npermissions:\n  contents: read ', head)
        writers = sorted(name for name, job in self.jobs('preview.yml').items() if 'contents: write' in job)
        self.assertEqual(['visual-report'], writers)
        self.assertIn("if: ${{ github.event_name == 'pull_request' && "
                      "github.event.pull_request.head.repo.full_name == github.repository }}",
                      self.jobs('preview.yml')['visual-report'])

    def test_a_dispatch_from_another_branch_cannot_cancel_the_main_refresh(self):
        blocks = self.concurrency_blocks((WORKFLOWS / 'screenshot-baselines.yml').read_text())
        self.assertEqual(1, len(blocks))
        self.assertRegex(blocks[0], r'\n  group: screenshot-baselines-\$\{\{ github\.ref \}\}\n')

    def test_only_main_refreshes_the_baseline(self):
        steps = self.jobs('screenshot-baselines.yml')['refresh'].split('\n      - ')
        push = [step for step in steps if 'git push' in step]
        self.assertEqual(1, len(push))
        self.assertIn("\n        if: github.ref == 'refs/heads/main'\n", push[0])

    def test_a_render_that_produced_nothing_fails(self):
        # #283, J3: Jekyll copies committed PDFs into _site, so they must go before the render and be checked after.
        for name, folder in (('list-bundles.yml', 'lists'), ('broadsheet.yml', 'print')):
            with self.subTest(name):
                source = (WORKFLOWS / name).read_text()
                step = next(s for s in self.jobs(name)['build'].split('\n      - ') if 'node scripts/render_' in s)
                order = [f'rm -f {quote}_site/{folder}/' in step and step.index('rm -f')
                         for quote in ('', '"') if f'rm -f {quote}_site/{folder}/' in step]
                self.assertEqual(1, len(order))
                self.assertLess(order[0], step.index('node scripts/render_'))
                self.assertLess(step.index('node scripts/render_'), step.index("!= '%PDF'"))
                self.assertIn('exit 1', step)
                self.assertNotIn('skipping commit', source)
                self.assertNotIn('exit 0', source)

    def test_every_python_test_file_is_run_by_a_workflow(self):
        names = sorted(p.name for p in SCRIPTS.glob('test_*.py'))
        self.assertIn('test_publication_archive.py', names)
        commands = [command for path in sorted(WORKFLOWS.glob('*.yml'))
                    for command in run_commands(path.read_text())]
        unrun = [name for name in names if name not in selected_tests(commands, names)]
        self.assertEqual([], unrun, 'no workflow run: step selects these test files')

    def test_a_test_file_named_outside_a_run_step_is_not_counted(self):
        names = ['test_a.py', 'test_b.py', 'test_c.py', 'test_d.py', 'test_e.py', 'test_f.py']
        workflow = '\n'.join([
            'on:', '  pull_request:', '    paths:', "      - 'scripts/test_a.py'", 'jobs:', '  one:', '    steps:',
            "      # python -m unittest discover -s scripts -p 'test_a.py'",
            '      - name: python -m unittest scripts/test_a.py',
            '        run: |',
            "          # python -m unittest discover -s scripts -p 'test_a.py'",
            '          python -m unittest discover \\',
            "            -s scripts -p 'test_b*.py' -v",
            '',
            '          python3 -m unittest -v scripts/test_c.py',
            '          ls scripts/test_a.py',
            '      - run: python -m unittest test_d.SomeTests',
            "      - run: python -m unittest discover -s scripts/experiment-tools -p 'test_e.py'",
            '        env:',
            '          NOTE: python -m unittest scripts/test_f.py', ''])
        commands = run_commands(workflow)
        self.assertEqual({'test_b.py', 'test_c.py', 'test_d.py'}, selected_tests(commands, names))
        self.assertEqual(set(names), selected_tests(['python -m unittest discover -s scripts'], names))

    def step(self, *lines):
        return '\n'.join(['jobs:', '  one:', '    steps:', '      - name: a step', *lines, ''])

    def test_a_discover_pattern_is_read_however_it_is_written(self):
        # One selector the guard cannot read must not count as test*.py, which would pass every file.
        names = ['test_a.py', 'test_b.py', 'test_c.py']
        for arguments in ("-s scripts -p 'test_a.py' -v", '-s scripts -p "test_a.py" -v', '-s scripts -p test_a.py',
                          "-s scripts -v -p 'test_a.py'", "-s scripts -t . -p 'test_a.py'",
                          "-p 'test_a.py' -s scripts", "--start-directory scripts --pattern 'test_a.py'",
                          '--start-directory=scripts --pattern=test_a.py', '-vp test_a.py -s ./scripts/',
                          '-sscripts -ptest_a.py', "scripts 'test_a.py'", '-s scripts -k SomeTests -p test_a.py'):
            with self.subTest(arguments=arguments):
                commands = run_commands(self.step(f'        run: python -m unittest discover {arguments}'))
                self.assertEqual({'test_a.py'}, selected_tests(commands, names))
        for arguments, expected in (('-s scripts', set(names)), ('-v -s scripts -k SomeTests', set(names)),
                                    ("-s scripts -p 'test_[ab].py'", {'test_a.py', 'test_b.py'}),
                                    ('', set()), ('-p test_a.py', set()), ('-s scripts/tools', set()),
                                    ('-s scripts -p', set()), ("-s scripts -p 'test_a.py", set())):
            with self.subTest(arguments=arguments):
                commands = run_commands(self.step(f'        run: python -m unittest discover {arguments}'))
                self.assertEqual(expected, selected_tests(commands, names))

    def test_only_a_unittest_call_of_a_step_counts(self):
        names = ['test_a.py', 'test_b.py']
        for lines in (['        run: echo "python -m unittest scripts/test_a.py"'],
                      ['        run: echo python -m unittest scripts/test_a.py'],
                      ['        run: true  # python -m unittest scripts/test_a.py'],
                      ["        run: true  # python -m unittest discover -s scripts -p 'test_a.py'"],
                      ['        run: python scripts/tool.py -m unittest scripts/test_a.py'],
                      ['        uses: some/action@v1', '        with:',
                       '          run: python -m unittest scripts/test_a.py'],
                      ['        with:', '          run: |', '            python -m unittest scripts/test_a.py'],
                      ['        env:', '          NOTE: |', '            steps:',
                       '              - run: python -m unittest scripts/test_a.py'],
                      ['        run: python -m unittest tools/test_a.py other.test_a']):
            with self.subTest(lines=lines):
                self.assertEqual(set(), selected_tests(run_commands(self.step(*lines)), names))
        for lines in (['        run: python -m unittest scripts.test_a'],
                      ['        run: python3.12 -B -m unittest -v ./scripts/test_a.py'],
                      ['        run: python -m unittest test_a.SomeTests.test_one  # and a note'],
                      ['        run: cd . && PYTHONPATH=scripts python -m unittest test_a'],
                      ['        run: |', '          set -e', '          python -m unittest test_a | tee log']):
            with self.subTest(lines=lines):
                self.assertEqual({'test_a.py'}, selected_tests(run_commands(self.step(*lines)), names))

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
