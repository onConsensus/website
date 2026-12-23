"""Route a pull request's changed paths to CI lanes: editorial, science, ui, release and infra.

Lanes apply to pull_request events only; every other event turns every lane on. The editorial
workflow gates Vale and Frontmatter on the editorial lane. The science lane is decided by
experiment_ci.pr_relevant(), which calls science_on_pr() below, so 'Scientific experiments >
relevance' makes the binding decision with this code. ui, release and infra are labels.

Standard library only. Siblings are loaded by path, so this runs under `python3 -I`.
`python3 scripts/ci_lanes.py explain PATH... [--base REV]` is a local dry run.
"""
import argparse
import ast
from dataclasses import dataclass, field
import datetime
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LANES = ('editorial', 'science', 'ui', 'release', 'infra')
ALL = frozenset(LANES)
E, S, U, R, I = LANES
ZERO = '0' * 40
SUMMARY_ROWS = 500


def glob_regex(pattern):
    """`*` matches within one segment, `**` at any depth, `{a,b}` is alternation."""
    out = re.escape(pattern).replace(r'\*\*', '.*').replace(r'\*', '[^/]*')
    return re.compile(out.replace(r'\{', '(?:').replace(r'\}', ')').replace(',', '|'))


# (id, globs, lanes, why). Lanes are the union of every matching rule; a path no rule matches is U00 (ALL).
RULES = tuple((rule, tuple(glob_regex(g) for g in globs), frozenset(lanes), why) for rule, globs, lanes, why in (
    ('A01', ['.github/workflows/**', 'scripts/ci_lanes.py', 'scripts/test_ci_lanes.py', '_config.yml', 'Gemfile',
             'Gemfile.lock', '.gitattributes', '.github/ci-tools/**', '.ruby-version', '.node-version'], ALL, 'router, workflow and site-config edits run every lane'),
    ('E01', ['**.md', '**.markdown'], {E}, 'Vale lints every markdown file'),
    ('E02', ['_drafts/**'], {E}, 'drafts are not built; science only through the content rules'),
    ('E03', ['_posts/**'], {E, U}, 'posts; science only through the content rules'),
    ('E04', ['_papers/**', '_lists/**', '_pages/**'], {E, U}, 'validated collections'),
    ('E05', ['_authors/**', '_series/**'], {E, U, S}, 'cross-referenced by staged research drafts'),
    ('E06', ['_data/**'], {E, U, S}, 'schemas, sections and site.data read by post.html'),
    ('E07', ['glossary/**', 'feed/**', 'tags/**', 'lists/**', 'series/**', 'sections/**', 'authors/**',
             'corrections/**', 'print/**', 'audio/**', 'podcast/**', 'timestamps/**', 'signatures/**',
             'attached_assets/**', 'images/**'], {E, U}, 'generated pages and featured images'),
    ('E08', ['.vale.ini', '.github/vale/**', 'scripts/{validate_frontmatter.rb,test_validator.rb,pre-commit,'
             'build_audio.rb,test_audio.rb,build_timestamps.rb,test_timestamps.rb}'], {E}, 'Frontmatter job inputs'),
    ('S01', ['methodology/**'], {S}, 'studies and their evidence'),
    ('S02', ['scripts/experiment-tools/**', 'scripts/*experiment*.py', 'scripts/{run_experiments.py,'
             'run_council_pilot.py,build_methodology.rb,case_ledger.py,test_case_ledger.py,intake_run_artifact.py,'
             'test_intake_run_artifact.py,stage_go_modules.py,archive_evidence_with_retry.sh}', '_third_party/**'], {S},
     'experiment code'),
    ('S03', ['images/experiments/**'], {S}, 'study figures drawn from a result; their tests run in science'),
    ('U01', ['_layouts/**', '_includes/**'], {U, S}, 'templates; post.html and article includes are evidence inputs'),
    ('U02', ['_sass/**', 'assets/**', 'js/**', 'admin/**', 'screenshots/**', 'tests/mobile/**',
             'tests/broadsheet/**', 'tests/handoff/**', '{index.html,404.html,feed.xml,atom.xml,feed.json,'
             'search.json,podcast.xml,robots.txt,favicon.ico}'], {U}, 'website UI'),
    ('U03', ['scripts/{build_changelog.rb,build_changelog.sh,build_citations.rb,build_embargoes.rb,build_feeds.rb,'
             'build_list_bundles.rb,build_permaids.rb,check_permaids_immutable.rb,test_permaids_immutable.rb,test_epub_math.rb,'
             'check_editions.rb,test_editions.rb,build_podcast.rb,build_podcast_artwork.rb,build_print.rb,'
             'design_transfer.rb,render_epub_math.js,render_list_bundles.js,render_print.js,diff_broadsheet.js,'
             'visual_diff.js}'], {U}, 'site build generators'),
    ('R01', ['scripts/{assert_embargo.rb,merge_freeze.rb,edition_gate.py,edition_release.py,publication_clock_check.py,'
             'collect_run_record.py,cold_replay.py,audit_release_settings.sh,check_archive_ledger.py,'
             'publication_editions.py}', 'scripts/test_publication_*.py', 'tests/_research_editions/**',
             '.github/research-desk/**', 'methodology/editions/**', '_data/research_editions.json',
             '_data/embargoes*.yml', 'CNAME', '.well-known/**', '.devcontainer/**'], {R}, 'release track'),
    ('I01', ['.github/ISSUE_TEMPLATE/**', '.github/PULL_REQUEST_TEMPLATE.md', '.github/dependabot.yml', 'LICENSE*', '.replit', 'replit.nix',
             '.gitignore', '.devcontainer/**', '_third_party/**', 'tests/_workflow_lint/**', 'scripts/{install-hooks.sh,post-merge.sh,'
             'push_with_retry.sh,stage_go_modules.py}'], {I}, 'repository plumbing'),
))

ARTICLE = re.compile(r'(?:_drafts|_posts)/[^/]+\.md')
POST = re.compile(r'_posts/[^/]+\.md')
# A _posts/ or _drafts/ folder below the root that Jekyll reads: no folder above it starts with _, # or ~.
# Kept equal to experiment_ci.NESTED_ARTICLE (a test checks this).
NESTED = re.compile(r'(?:[^/_#~][^/]*/)+_(?:posts|drafts)/.+')
NARROW_OFF = re.compile(r'_posts/[^/]+\.md\.ots|assets/.*|js/.*')
# C05: an assets/ or js/ path skips science on a pull request only while its built file cannot be one that
# check_experiment_rendering.py reads: article pages, search.json, every *.xml feed and every feed.json.
# A static file keeps its path under _site/, so only its suffix matters. A file with front matter is a
# Jekyll page: its keys (permalink, redirect_from, layout ...) and Liquid can put output anywhere, so only
# an empty block (blank or comment lines) on a stylesheet or script stays narrowed, as on assets/css/main.scss.
ASSET = re.compile(r'(?:assets|js)/.+')
ASSET_FEED_SUFFIXES = ('.xml', '.json')
ASSET_PAGE_SUFFIXES = ('.scss', '.sass', '.css', '.js')
YAML_HEADER = re.compile(rb'---\s*\r?\n')  # Jekyll's Utils.has_yaml_header?
DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

CHECKS = {
    E: "'Vale prose linter' and 'Frontmatter validator' (this workflow)",
    S: "Scientific experiments: reproduce, 'Check rendered article values', 'Check developer scenarios and "
       "implementation fixtures', 'Check fixed Raft application trace' (decided by its relevance job)",
    U: "label: 'Jekyll build + htmlproofer', 'Build site' and 'Check publication layouts' run on every PR; "
       "broadsheet-vrt runs on its own paths",
    R: 'label: publication-gate and research-release run on their own paths',
    I: "'Lane router checks' (this workflow): the router's tests and 'Check workflow names and deploy triggers'",
}


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_cache = {}


def sibling(name):
    if name not in _cache:
        _cache[name] = load(name)
    return _cache[name]


def feed_slice():
    try:
        return int(sibling('check_experiment_rendering').FEED_SLICE)
    except Exception:
        return 30


def classify(path):
    lanes, rules = set(), []
    for rule, globs, rule_lanes, _ in RULES:
        if any(g.fullmatch(path) for g in globs):
            lanes |= rule_lanes
            rules.append(rule)
    return (ALL, ['U00']) if not rules else (frozenset(lanes), rules)


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, capture_output=True, check=True).stdout


def base_entry(root, base, path):
    """(mode, bytes or None) of PATH at BASE, or None when BASE has no such path."""
    out = git(root, 'ls-tree', '-z', base, '--', path)
    if not out:
        return None
    meta, _, _ = out.rstrip(b'\0').partition(b'\t')
    mode, kind, sha = meta.decode().split()
    return mode, (git(root, 'cat-file', 'blob', sha) if kind == 'blob' else None)


def base_has(root, base, path):
    return bool(git(root, 'ls-tree', base, '--', path))


def studies_at(root, rev=None):
    """STUDIES of scripts/run_experiments.py, parsed with ast, from the working tree or from REV."""
    source = (Path(root) / 'scripts/run_experiments.py').read_text(encoding='utf-8') if rev is None else \
        git(root, 'show', f'{rev}:scripts/run_experiments.py').decode('utf-8')
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'STUDIES' for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    raise ValueError('scripts/run_experiments.py defines no STUDIES')


def claim_slugs(root):
    slugs = set()
    for spec in sorted(Path(root).glob('methodology/*/claims.json')):
        slug = json.loads(spec.read_text(encoding='utf-8')).get('article_slug')
        if slug:
            slugs.add(slug)
    return slugs


def front_block(raw):
    parts = raw.split('---', 2)
    return parts[1] if len(parts) == 3 and not parts[0].strip() else ''


STRUCTURAL = '(structure)'


def odd_keys(raw, keys=('date', 'slug', 'permalink')):
    """Keys among KEYS that the front matter spells in a form experiment_evidence.front_matter skips.

    Its key pattern is `^[A-Za-z_][\\w-]*:`, but YAML (and so Jekyll) also reads `"date":`, `'date':` and
    `date :`. Front matter that starts indented, or uses a merge key, anchor, tag or flow or complex syntax at
    the top level, returns STRUCTURAL: any key may hide there.
    """
    found, first = set(), True
    for line in front_block(raw).splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if first and line[0].isspace():
            return {STRUCTURAL}
        first = False
        if line[0].isspace():
            continue  # a nested value: corrections and other lists carry their own `date:` keys
        if line.startswith(('{', '[', '?', '<<', '&', '*', '!', '%')):
            return {STRUCTURAL}
        match = re.match(r'''^(["']?)([^"']*?)\1\s*:''', line)
        if match and match.group(2).strip() in keys and not line.startswith(f'{match.group(2).strip()}:'):
            found.add(match.group(2).strip())
    return found


def article_date(path, raw):
    """The front-matter date, else the filename date; None when it cannot be parsed."""
    if odd_keys(raw, ('date',)):
        return None
    front, _ = sibling('experiment_evidence').front_matter(raw)
    if 'date' in front:
        text = front['date'] if isinstance(front['date'], str) else ''
    else:
        text = PurePosixPath(path).name
    match = DATE.match(text.strip())
    try:
        return datetime.date.fromisoformat(match.group(0)) if match else None
    except ValueError:
        return None


@dataclass
class Context:
    root: Path
    base: str
    today: datetime.date
    studies: frozenset
    claims: frozenset
    _feed_full: object = field(default=None, repr=False)
    _posts: object = field(default=None, repr=False)
    _window: object = field(default=None, repr=False)

    @property
    def study_slugs(self):
        return self.studies | self.claims

    def is_research_post(self, path):
        """True when the science code's glob `_posts/*-{slug}.md` finds PATH for a study or claims slug."""
        stem = PurePosixPath(path).stem
        return any(stem == slug or stem.endswith(f'-{slug}') for slug in self.study_slugs)

    def posts(self):
        """{relative path: date or None} of every post Jekyll reads at HEAD, nested `_posts/` folders included."""
        if self._posts is None:
            self._posts = {}
            for path in jekyll_post_files(self.root):
                raw = (self.root / path).read_bytes().decode('utf-8', errors='replace')
                self._posts[path] = article_date(path, raw)
        return self._posts

    def window(self):
        """One day before the oldest research entry's date; None (count everything) when any is unknown.

        Research entries are the study drafts the staged build moves to _posts/ and the research posts. The
        day of margin covers time zones: dates are compared by their written day.
        """
        if self._window is None:
            dates = [article_date(d.name, d.read_bytes().decode('utf-8', errors='replace'))
                     for d in sorted(self.root.glob('_drafts/*.md')) if d.stem in self.study_slugs]
            dates += [d for p, d in self.posts().items() if self.is_research_post(p)]
            known = dates and None not in dates
            self._window = (min(dates) - datetime.timedelta(days=1)) if known else False
        return self._window or None

    def in_window(self, date):
        window = self.window()
        return window is None or date is None or date >= window

    def feed_entries(self):
        """Entries the staged build can put ahead of the oldest study in the main feeds.

        Every study draft (staged as a post) plus every HEAD post dated on or after window(). Embargoed and
        unpublished posts are counted too, so this is an upper bound on the visible posts.
        """
        drafts = [d for d in self.root.glob('_drafts/*.md') if d.stem in self.study_slugs]
        return len(drafts) + sum(1 for date in self.posts().values() if self.in_window(date))

    def feed_full(self):
        """More entries than the feeds' 30-entry slice: a study can then drop out (check_feeds fails)."""
        if self._feed_full is None:
            self._feed_full = self.feed_entries() > feed_slice()
        return self._feed_full


PRUNE = frozenset({'node_modules', 'vendor', 'attached_assets'})


def jekyll_post_files(root):
    """Paths of files with a YAML header in any `_posts/` folder Jekyll reads (an upper bound)."""
    found = []
    for folder, dirs, files in os.walk(root):
        rel = Path(folder).relative_to(root)
        if '_posts' in rel.parts:
            for name in files:
                with open(Path(folder) / name, 'rb') as handle:
                    if re.match(rb'---[ \t]*\r?\n', handle.read(8)):
                        found.append((rel / name).as_posix())
            continue
        if rel.parts[:2] == ('methodology', 'evidence') and len(rel.parts) == 3:
            dirs[:] = [d for d in dirs if d != 'inputs']  # excluded in _config.yml
        dirs[:] = sorted(d for d in dirs if d == '_posts' or not (d[0] in '._#~' or d in PRUNE))
    return sorted(found)


def make_context(root, base, today=None):
    root = Path(root)
    studies = set(studies_at(root)) | set(studies_at(root, base))
    return Context(root, base, today or datetime.datetime.now(datetime.timezone.utc).date(),
                   frozenset(studies), frozenset(claim_slugs(root)))


def article_science(path, ctx):
    """C01 (research article), C02 (post that can change the staged build) and C04 (fail-safe): a reason or None."""
    try:
        return _article_science(path, ctx)
    except Exception as error:  # C04: any failure runs science
        return f'C04: content check failed ({error!r})'


def _article_science(path, ctx):
    ev = sibling('experiment_evidence')
    head = ctx.root / path
    if head.is_symlink() or not head.is_file():
        return 'C04: missing at HEAD (deleted or renamed), a symlink or not a regular file'
    head_raw = head.read_bytes().decode('utf-8')
    entry = base_entry(ctx.root, ctx.base, path)
    if entry is not None and (entry[0] not in ('100644', '100755') or entry[1] is None):
        return 'C04: not a regular file at BASE'
    base_raw = entry[1].decode('utf-8') if entry else None
    slug = ev.article_slug_of(head)
    for side, raw in (('HEAD', head_raw), ('BASE', base_raw)):
        if raw is None:
            continue
        signs = ev.research_signs(ctx.root, head, ctx.studies, raw=raw)
        if signs:
            return f'C01: research signs at {side}: {", ".join(signs)}'
        if 'experiments' in front_block(raw):
            return f"C01: front matter at {side} mentions 'experiments'"
    if (ctx.root / 'methodology' / slug).exists() or base_has(ctx.root, ctx.base, f'methodology/{slug}'):
        return f'C01: methodology/{slug}/ exists'
    if slug in ctx.claims:
        return f'C01: {slug} is a claims.json article_slug'
    if not POST.fullmatch(path):
        return None
    if ctx.is_research_post(path):
        return 'C01: the science code\'s glob _posts/*-<study>.md finds this post for a study'
    # C02: a plain post goes to science only when it can change what rendered_claims checks.
    for side, raw in (('HEAD', head_raw), ('BASE', base_raw)):
        odd = sorted(odd_keys(raw)) if raw is not None else []
        if odd:
            return f"C02b: front matter at {side} spells {', '.join(odd)} in a form the router does not parse"
    date = article_date(path, head_raw)
    if date is None:
        return 'C02b: the date cannot be parsed'
    if date >= ctx.today - datetime.timedelta(days=1):
        return f'C02a: dated {date}, on or after today - 1 day (rendered_claims builds with future: true)'
    new = base_raw is None
    if new or front_block(head_raw) != front_block(base_raw):
        # Date, time, embargo_until, embargo_block and published all decide feed membership and order.
        touches = ctx.in_window(date) or (not new and ctx.in_window(article_date(path, base_raw)))
        if touches and ctx.feed_full():
            return (f"C02c: {'new post' if new else 'front matter changed'} near the studies while the staged "
                    f"main feeds hold more than {feed_slice()} entries")
    head_front, _ = ev.front_matter(head_raw)
    if new:
        for key in ('slug', 'permalink'):
            value = head_front.get(key)
            if isinstance(value, str) and value and _permalink_slug(value) in ctx.study_slugs:
                return f'C02d: new post with {key} {value!r} naming a study'
    else:
        base_front, _ = ev.front_matter(base_raw)
        for key in ('slug', 'permalink'):
            if head_front.get(key) != base_front.get(key):
                return f'C02d: front-matter {key} changed'
    return None


def _permalink_slug(value):
    parts = [p for p in value.strip().split('/') if p]
    return parts[-1] if parts else value.strip()


def asset_science(path, root, base):
    """C05 (an assets/ or js/ file the rendered-claims check could read) and C04 (fail-safe): a reason or None."""
    try:
        return _asset_science(path, Path(root), base)
    except Exception as error:  # C04: any failure runs science
        return f'C04: asset check failed ({error!r})'


def _asset_science(path, root, base):
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in ASSET_FEED_SUFFIXES:
        return f'C05: a {suffix} file; the rendered-claims check reads every built .xml feed and feed.json'
    head = root / path
    if head.is_symlink() or (os.path.lexists(head) and not head.is_file()):
        return 'C04: a symlink or not a regular file at HEAD'
    entry = base_entry(root, base, path)
    if entry is not None and (entry[0] not in ('100644', '100755') or entry[1] is None):
        return 'C04: not a regular file at BASE'
    if entry is None and not os.path.lexists(head):
        return 'C04: missing at both HEAD and BASE'
    for side, raw in (('HEAD', head.read_bytes() if head.is_file() else None), ('BASE', entry and entry[1])):
        if raw is None or not YAML_HEADER.match(raw):
            continue
        if suffix not in ASSET_PAGE_SUFFIXES:
            return f'C05: front matter at {side} makes this {suffix or "suffix-less"} file a Jekyll page'
        if not empty_front_matter(raw):
            return f'C05: front matter at {side} sets keys, which can place or fill output outside {path}'
    return None


def empty_front_matter(raw):
    """True when the YAML block after the first line holds only blank and comment lines and is closed."""
    for line in raw.decode('utf-8').splitlines()[1:]:
        if line.rstrip() in ('---', '...'):
            return True
        if line.strip() and not line.lstrip().startswith('#'):
            return False
    return False


def science_reason(path, ctx, relevant, root=None, base=None):
    lanes, rules = classify(path)
    if 'A01' in rules or rules == ['U00']:
        return f"{rules[0]}: every lane"
    if ARTICLE.fullmatch(path):
        return article_science(path, ctx) if ctx else 'C04: content rules unavailable'
    if NESTED.fullmatch(path):
        return 'C04: a nested _posts/ or _drafts/ folder (Jekyll reads it; the content rules cover the root only)'
    if NARROW_OFF.fullmatch(path):
        if not ASSET.fullmatch(path):
            return None
        return asset_science(path, root, base) if root is not None else 'C04: asset rules unavailable'
    if path.startswith(('_drafts/', '_posts/')):
        return 'C04: not a top-level .md article'
    if relevant([path]) or S in lanes:
        return 'experiment_ci.relevant'
    return None


def science_on_pr(paths, root, base, relevant, today=None):
    """Pull requests only. (run science?, {path: reason}) for every path that needs science."""
    try:
        ctx = make_context(root, base, today) if any(ARTICLE.fullmatch(p) for p in paths) else None
    except Exception as error:
        print(f'content rules unavailable ({error!r}); every article path runs science', file=sys.stderr)
        ctx = None
    reasons = {}
    for path in paths:
        reason = science_reason(path, ctx, relevant, root, base)
        if reason:
            reasons[path] = reason
    return bool(reasons), reasons


def featured_targets(root):
    """C03: every featured_image path (leading '/' stripped) in posts, authors, series, lists and papers."""
    targets = set()
    for folder in ('_posts', '_authors', '_series', '_lists', '_papers'):
        for file in sorted(Path(root).glob(f'{folder}/**/*')):
            if not file.is_file() or file.is_symlink():
                continue
            try:
                block = front_block(file.read_text(encoding='utf-8'))
            except (UnicodeDecodeError, OSError):
                continue
            for value in re.findall(r'^featured_image:\s*(.+?)\s*$', block, re.M):
                targets.add(value.strip('"\'').lstrip('/'))
    return targets


def route_lanes(paths, root, base, event, relevant, today=None):
    """Lane decisions and a per-path record. Every non-PR event turns every lane on."""
    if event != 'pull_request':
        return {'event': event, 'lanes': {lane: True for lane in LANES}, 'paths': {},
                'note': 'not a pull request: every lane here runs. ' + NON_PR_SCIENCE}
    run, reasons = science_on_pr(paths, root, base, relevant, today)
    featured = featured_targets(root) if paths else set()
    on = {lane: False for lane in LANES}
    record = {}
    for path in paths:
        lanes, rules = classify(path)
        lanes = set(lanes) - {S}
        if path in featured:
            lanes.add(E)
            rules = [*rules, 'C03']
        if path in reasons:
            lanes.add(S)
        for lane in lanes:
            on[lane] = True
        record[path] = {'lanes': [lane for lane in LANES if lane in lanes], 'rules': rules,
                        'science_reason': reasons.get(path)}
    on[S] = run
    if not paths:
        on[E] = True
    return {'event': event, 'lanes': on, 'paths': record}


def status(needs, lane='editorial', gated=('vale', 'frontmatter')):
    """The lane's verdict. The gated jobs skip only on a routed 'false'; a failed router runs them (fail-open)."""
    route = needs.get('lanes', {})
    result, on = route.get('result'), route.get('outputs', {}).get(lane)
    routed = result == 'success' and on in ('true', 'false')
    expected = 'skipped' if routed and on == 'false' else 'success'
    problems = [] if routed else [f"the 'Route pull request lanes' job did not decide (result {result}, "
                                  f"{lane} output {on!r}); {', '.join(gated)} ran anyway"]
    for job in gated:
        if (actual := needs.get(job, {}).get('result')) != expected:
            problems.append(f'{job}: expected {expected}, observed {actual}')
    if problems:
        raise ValueError('; '.join(problems))
    return f'{lane} lane: ' + ('checks passed.' if on == 'true' else 'not needed by this change; checks explicitly skipped.')


def _cell(text):
    return str(text).replace('|', '\\|').replace('\r', '\\r').replace('\n', '\\n')


def _command_data(text):
    """Escape the message of a workflow command, so a changed path cannot start a command of its own."""
    return str(text).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


def _command_property(text):
    return _command_data(text).replace(':', '%3A').replace(',', '%2C')


NON_PR_SCIENCE = ("Science is decided by 'Scientific experiments › relevance': on a push, its path filter "
                  "(experiment_ci.relevant); on a manual run or a pull request with no base, every science job.")


def summary_markdown(decision):
    lines = ['### CI lanes', '', '| Lane | On | Checks |', '|---|---|---|']
    for lane in LANES:
        on = 'yes' if decision['lanes'][lane] else 'no'
        if lane == S and decision['event'] == 'push':
            on = 'path filter'
        lines.append(f"| {lane} | {on} | {CHECKS[lane]} |")
    binding = ("'Scientific experiments › relevance' makes the binding science decision with the same code "
               "(experiment_ci.pr_relevant). " if decision['event'] == 'pull_request' else '')
    lines += ['', binding + "Path-filtered workflows (publication-gate, research-release, cold-replay, "
              "publication-editions, timestamps, broadsheet-vrt) still run on their own `on.paths`.", '']
    if decision.get('note'):
        lines.append(decision['note'])
    paths = decision['paths']
    if paths:
        lines += [f'<details><summary>{len(paths)} changed paths</summary>', '',
                  '| Path | Rules | Lanes | Science reason |', '|---|---|---|---|']
        for path, item in list(paths.items())[:SUMMARY_ROWS]:
            lines.append(f"| `{_cell(path)}` | {', '.join(item['rules'])} | {', '.join(item['lanes'])} | "
                         f"{_cell(item['science_reason'] or '')} |")
        if len(paths) > SUMMARY_ROWS:
            lines.append(f'| … {len(paths) - SUMMARY_ROWS} more paths in the job log | | | |')
        lines += ['', '</details>']
    return '\n'.join(lines) + '\n'


def warn_unknown(decision):
    for path, item in decision['paths'].items():
        if item['rules'][:1] == ['U00']:
            print(f'::warning file={_command_property(path)}::{_command_data(path)} matches no CI-lane rule; '
                  'every lane runs. Add a rule to scripts/ci_lanes.py.')


def route(root='.'):
    event_name = os.environ.get('GITHUB_EVENT_NAME', '')
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    ci = sibling('experiment_ci')
    paths, base = [], None
    if event_name == 'pull_request':
        base, head = event['pull_request']['base']['sha'], event['pull_request']['head']['sha']
        if base == ZERO:
            event_name = 'pull_request (zero base)'
        else:
            paths = ci.changed_paths(base, head, no_renames=True)
    decision = route_lanes(paths, Path(root), base, event_name, ci.relevant)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write(''.join(f'{lane}={str(decision["lanes"][lane]).lower()}\n' for lane in LANES))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            summary.write(summary_markdown(decision))
    warn_unknown(decision)
    print(json.dumps({'changed_files': paths, **decision}, indent=2))


def explain(paths, base='HEAD', root=HERE.parent):
    decision = route_lanes(paths, Path(root), base, 'pull_request', sibling('experiment_ci').relevant)
    print('lanes: ' + ' '.join(f"{lane}={'on' if on else 'off'}" for lane, on in decision['lanes'].items()))
    for path, item in decision['paths'].items():
        print(f"  {path}\n    rules: {', '.join(item['rules'])}; lanes: {', '.join(item['lanes']) or '-'}; "
              f"science: {item['science_reason'] or 'no'}")
    warn_unknown(decision)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=('route', 'status', 'explain'))
    parser.add_argument('paths', nargs='*', help='explain: repository-relative paths')
    parser.add_argument('--base', default='HEAD', help='explain: the base revision (default HEAD)')
    parser.add_argument('--lane', default='editorial', help='status: the lane to report')
    args = parser.parse_args(argv)
    if args.mode == 'route':
        route()
    elif args.mode == 'explain':
        explain(args.paths, args.base)
    else:
        try:
            print(status(json.loads(os.environ['NEEDS_JSON']), args.lane))
        except (ValueError, KeyError, json.JSONDecodeError) as error:
            print(f'::error::{args.lane} lane: {error}')
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
