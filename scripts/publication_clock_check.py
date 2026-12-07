#!/usr/bin/env python3
"""Fixed-clock embargo builds of the real site with fixture posts (B11, #125). Standard library plus Jekyll.

    python3 scripts/publication_clock_check.py [--keep DIRECTORY]

Copies the tracked files of this checkout into three throwaway workspaces, adds the released toy edition
(tests/_research_editions/gate-edition/) and an ordinary essay, both embargoed until 2027-01-01T12:00:00Z, and
builds each workspace the way deploy.yml does: edition gate in enforce mode, build_embargoes.rb, Jekyll with
a clock overlay, assert_embargo.rb at the same clock, research-editions.json and `edition_gate.py assert-site`.

  before      clock-before.yml (one second before): both posts show the seal, no body.
  after       clock-after.yml (one second after): both bodies are served, the edition verified.
  unapproved  clock-after.yml, release section removed: the edition post, its feed/<slug>.bib, its
              audio/<slug>.mp3 and its _data/audio.yml entry are absent; the essay is served.

Runs three full Jekyll builds (about a minute each). Needs `bundle` with the site's gems.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EMBARGO = '2027-01-01T12:00:00Z'
ESSAY = '_posts/2026-12-01-fixture-embargoed-essay.md'
ESSAY_SLUG = 'fixture-embargoed-essay'
CLOCKS = {'before': 'tests/_research_editions/clock-before.yml', 'after': 'tests/_research_editions/clock-after.yml'}
GIT = {'GIT_AUTHOR_NAME': 'Clock Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
       'GIT_COMMITTER_NAME': 'Clock Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
       'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}


class CheckFailed(Exception):
    pass


def run(args, cwd, **environment):
    outcome = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                             env={**os.environ, 'LC_ALL': 'C.UTF-8', **GIT, **environment})
    if outcome.returncode:
        raise CheckFailed(f'{" ".join(map(str, args[:4]))} failed:\n{outcome.stdout[-3000:]}{outcome.stderr[-3000:]}')
    return outcome.stdout


def clock_of(relative):
    return re.search(r'^time: (\S+)$', (ROOT / relative).read_text(), re.M).group(1)


def workspace(base, folder):
    tracked = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, check=True).stdout
    for name in filter(None, tracked.decode().split('\0')):
        source = ROOT / name
        if source.is_file() and not source.is_symlink():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    return folder


def build(label, base, unapproved=False):
    ws = base / label
    workspace(base, ws)
    source = base / f'{label}-source'
    sys.path.insert(0, str(ROOT / 'tests/_research_editions/gate-edition'))
    import apply as fixture  # noqa: E402
    applied = fixture.apply(ws, source, EMBARGO, unapproved)
    study = applied['study']
    (ws / ESSAY).write_text(f"---\ntitle: Fixture embargoed essay\nauthor: guillaume-lauzier\n"
                            f"embargo_until: '{EMBARGO}'\nexcerpt: Fixture essay under embargo.\n"
                            "sitemap: false\nnoindex: true\n---\n\n"
                            "Fixture essay body. Not research.\n")
    if unapproved:
        (ws / 'feed').mkdir(exist_ok=True)
        (ws / f'feed/{study}.bib').write_text('@misc{fixture}\n')
        (ws / f'audio/{study}.mp3').write_bytes(b'ID3fixture')
        with open(ws / '_data/audio.yml', 'a', encoding='utf-8') as audio:
            audio.write(f'{study}:\n  url: "/audio/{study}.mp3"\n  bytes: 10\n')
    run(['git', 'init', '-q', '-b', 'main'], ws)
    run(['git', 'add', '-A'], ws)
    run(['git', '-c', 'commit.gpgsign=false', 'commit', '-qm', f'clock fixture {label}'], ws)
    clock_file = CLOCKS['before' if label == 'before' else 'after']
    clock = clock_of(clock_file)
    state = base / f'{label}-gate.json'
    run([sys.executable, 'scripts/edition_gate.py', 'gate', '--mode', 'enforce', '--root', '.',
         '--source', str(source), '--served-url', 'none', '--state', str(state)], ws)
    gemfile = {'BUNDLE_GEMFILE': str(ROOT / 'Gemfile'), 'JEKYLL_ENV': 'production'}
    run(['bundle', 'exec', 'ruby', 'scripts/build_embargoes.rb'], ws, **gemfile)
    # deploy.yml generates the methodology file list too; the appendix (B13) renders only with it.
    run(['bundle', 'exec', 'ruby', 'scripts/build_methodology.rb'], ws, **gemfile)
    out = base / f'{label}-site'
    run(['bundle', 'exec', 'jekyll', 'build', '--quiet', '--config', f'_config.yml,{clock_file}',
         '--destination', str(out)], ws, **gemfile)
    run(['ruby', 'scripts/assert_embargo.rb', str(out)], ws, EMBARGO_NOW=clock)
    run([sys.executable, 'scripts/edition_gate.py', 'editions', '--commit', run(['git', 'rev-parse', 'HEAD'], ws).strip(),
         '--clock', clock, '--state', str(state), '--out', str(out / 'research-editions.json')], ws)
    run([sys.executable, 'scripts/edition_gate.py', 'assert-site', '--site', str(out), '--state', str(state)], ws)
    return ws, out, json.loads(state.read_text()), study


def page(out, slug):
    for candidate in (out / f'feed/{slug}.html', out / f'feed/{slug}/index.html'):
        if candidate.is_file():
            return candidate.read_text(encoding='utf-8')
    return None


def expect(condition, message, failures):
    print(('  ok    ' if condition else '  FAIL  ') + message)
    if not condition:
        failures.append(message)


def sealed(html):
    return html is not None and 'article--embargoed' in html and 'class="article__body"' not in html


def served(html):
    return html is not None and 'class="article__body"' in html and 'class="embargo-seal"' not in html


def appendix_matches_manifest(out, study, html):
    """B13 done-when: the page and its downloadable manifest show the same five digests."""
    version = json.loads((out / 'research-editions.json').read_text())['editions'][0]['version']
    served = out / f'methodology/editions/{study}/v{version}/edition.json'
    if html is None or not served.is_file():
        return [(f'edition page and {served.relative_to(out)} are served', False)]
    manifest = json.loads(served.read_text())
    edition, release = manifest['edition'], manifest['release']
    digests = {'article': edition['article']['sha256'], 'result': edition['analysis']['result']['sha256'],
               'package manifest': edition['source']['package_manifest_sha256'],
               'release asset': release['asset']['sha256'], 'edition': manifest['edition_digest']}
    checks = [(f'appendix shows the served manifest\'s {name} digest', f'<code>{value}</code>' in html)
              for name, value in digests.items()]
    for line in ('Machine replay:', 'Methods review:', 'Editorial approval:'):
        checks.append((f'appendix has its "{line}" line', line in html))
    checks.append(('appendix links the per-version manifest',
                   f'href="/methodology/editions/{study}/v{version}/edition.json"' in html))
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--keep', type=Path, help='build here and keep the workspaces')
    arguments = parser.parse_args(argv)
    temporary = None if arguments.keep else tempfile.TemporaryDirectory(prefix='clock-check-')
    base = arguments.keep or Path(temporary.name)
    base.mkdir(parents=True, exist_ok=True)
    failures = []
    try:
        for label in ('before', 'after', 'unapproved'):
            print(f'[{label}] building at {clock_of(CLOCKS["before" if label == "before" else "after"])}', flush=True)
            ws, out, state, study = build(label, base, unapproved=label == 'unapproved')
            edition, essay = page(out, study), page(out, ESSAY_SLUG)
            if label == 'before':
                expect(sealed(essay), 'ordinary embargoed essay shows the seal before the embargo', failures)
                expect(sealed(edition), 'approved embargoed edition shows the seal before the embargo', failures)
                expect([e['study'] for e in state['editions']] == [study], 'edition verified before the lift', failures)
            elif label == 'after':
                expect(served(essay), 'ordinary embargoed essay is served after the embargo', failures)
                expect(served(edition), 'approved embargoed edition is served after the embargo', failures)
                expect([e['study'] for e in state['editions']] == [study], 'edition verified at the lift', failures)
                expect(not any(e['main_ahead'] for e in state['editions']), 'main is not ahead', failures)
                for message, ok in appendix_matches_manifest(out, study, edition):
                    expect(ok, message, failures)
            else:
                expect(served(essay), 'essay is served while the edition is withheld', failures)
                expect(edition is None, 'unapproved edition page is absent', failures)
                expect(state['withheld'] == [study], 'the gate withheld the unapproved edition', failures)
                for path in (f'feed/{study}.bib', f'audio/{study}.mp3'):
                    expect(not (ws / path).exists() and not (out / path).exists(), f'{path} is removed', failures)
                expect(study not in (ws / '_data/audio.yml').read_text(), 'its _data/audio.yml entry is removed',
                       failures)
            print(f'[{label}] assert_embargo and assert-site passed', flush=True)
    except CheckFailed as error:
        print(f'::error title=Fixed-clock build::{error}')
        return 1
    finally:
        if temporary:
            temporary.cleanup()
    if failures:
        print(f'::error title=Fixed-clock build::{len(failures)} expectation(s) failed')
        return 1
    print('fixed-clock builds: all expectations met')
    return 0


if __name__ == '__main__':
    sys.exit(main())
