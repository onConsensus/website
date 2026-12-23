#!/usr/bin/env python3
"""List what the owner has to approve for every registered study's claims (#124), and test that the binding holds.

The studies come from scripts/run_experiments.py, so a new study appears here by itself. For each one:

- every primary claim, with its text, result field, denominator and domain sentence;
- every table cell in a bound table that is typed text with a digit in it, not a value read from the result;
- a second rendering of each number, by arithmetic written here and not by the checker's own code;
- five faults that must each be refused: a changed value, a missing claims.json, a swapped slug, an unmarked table and
  a stale number in the article.

An AI session wrote this. Its output prepares a review; it is not one.
Run from the repository root: python3 -I .github/research-desk/owner-reviews/audit_claims.py [--write FILE]
"""
import argparse
import copy
import json
import re
import shutil
import sys
import tempfile
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
import experiment_evidence as evidence  # noqa: E402
import run_experiments  # noqa: E402


def field(result, path):
    for part in path.split('.'):
        result = result[int(part)] if isinstance(result, list) else result[part]
    return result


def number(value):
    return Fraction(len(value) if isinstance(value, (list, dict)) else value)


def second_number(claim, result):
    """The number a claim shows, computed here: (value as Fraction, denominator or None)."""
    value, below = (number(field(result, claim[key])) if key in claim else None for key in ('field', 'denominator'))
    if claim['type'] == 'percent':
        value = value / (below or 1) * 100
    return value, below


WORDS = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
         'seventeen eighteen nineteen twenty').split()


def shows(text, value, unit):
    """True or False: text holds value at the precision the text itself uses. None: it has no number to compare."""
    text = text.replace(unit, ' ') if unit else text
    for word in re.findall(r'[a-z]+', text.lower()):
        if word in WORDS and WORDS.index(word) == value:
            return True
    for token in re.findall(r'[-+\u2212]?\d[\d,]*(?:\.\d+)?', text):
        plain = token.replace(',', '').replace('\u2212', '-')
        places = len(plain.partition('.')[2])
        exact = Decimal(value.numerator) / Decimal(value.denominator)
        for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN):
            if Decimal(plain) == exact.quantize(Decimal(1).scaleb(-places), rounding=mode):
                return True
    return False if re.search(r'\d', text) else None


def faults(study, spec, result):
    """Apply each fault to a copy and return the names of those that were NOT refused."""
    missed = []
    article = evidence.article_path(ROOT, spec['article_slug'])
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        (root / 'methodology' / study).mkdir(parents=True)
        copied = root / article.relative_to(ROOT)
        copied.parent.mkdir()
        shutil.copytree(ROOT / 'methodology/schemas', root / 'methodology/schemas')
        claims = root / 'methodology' / study / 'claims.json'

        def refused(name, change):
            shutil.copy(ROOT / 'methodology' / study / 'claims.json', claims)
            shutil.copy(article, copied)
            tried = copy.deepcopy(result)
            change(tried)
            try:
                evidence.verify_article(root, study, tried)
            except (ValueError, OSError):
                return
            missed.append(name)

        def change_value(tried):
            path = spec['claims'][spec['primary'][0]]['field'].split('.')
            holder = field(tried, '.'.join(path[:-1])) if path[:-1] else tried
            key = int(path[-1]) if isinstance(holder, list) else path[-1]
            old = holder[key]
            holder[key] = (not old) if isinstance(old, bool) else old + 1 if isinstance(old, (int, Decimal)) else 'x'

        def edit(pattern, new):
            text = copied.read_text(encoding='utf-8')
            changed = re.sub(pattern, new, text, count=1, flags=re.S)
            assert changed != text, (study, pattern)
            copied.write_text(changed, encoding='utf-8')

        refused('changed value', change_value)
        refused('missing claims.json', lambda _: claims.unlink())
        refused('swapped slug', lambda _: edit(r'\nslug: \S+', '\nslug: another-article'))
        refused('stale number in the article', lambda _: edit(r'(<span data-result=[^>]*>)', r'\g<1>9'))
        if spec.get('tables'):
            refused('unmarked table', lambda _: edit(r'\n\{:[^\n]*data-result-table=[^\n]*', ''))
        try:
            shutil.copy(ROOT / 'methodology' / study / 'claims.json', claims)
            shutil.copy(article, copied)
            evidence.verify_article(root, study, result)
        except ValueError as error:
            missed.append(f'the unchanged copy fails: {error}')
    return missed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    out, problems, rows = [], [], []
    for study in run_experiments.STUDIES:
        folder = ROOT / 'methodology' / study
        spec = json.loads((folder / 'claims.json').read_text(encoding='utf-8'))
        result = json.loads((folder / 'result.json').read_text(encoding='utf-8'), parse_float=Decimal)
        coverage = evidence.verify_article(ROOT, study, result)
        numeric = words = 0
        texts = {}
        for name, claim in spec['claims'].items():
            # A no_article study may define claims over a run that has not happened (#131's sweep).
            texts[name] = evidence.render_claim(claim, result)[0] if spec['status'] == 'bound' else ''
            if claim['type'] in ('count', 'ratio', 'percent', 'number') and texts[name]:
                value, below = second_number(claim, result)
                verdicts = [shows(texts[name], value, claim.get('unit'))] + ([shows(texts[name], below, claim.get('unit'))]
                                                               if claim['type'] == 'ratio' else [])
                numeric += 1
                words += None in verdicts
                if False in verdicts:
                    problems.append(f'{study}: {name} shows {texts[name]!r}, computed {float(value)}')
        typed = [cell for table in spec.get('tables', {}).values() for row in table['rows'] for cell in row[1:]
                 if isinstance(cell, str) and re.search(r'\d', cell)]
        missed = faults(study, spec, result) if spec['status'] == 'bound' else None
        problems += [f'{study}: not refused: {name}' for name in missed or []]
        rows.append(f'| `{study}` | {spec["status"]} | {len(spec["primary"])} of {len(spec["claims"])} | '
                    f'{len(spec.get("tables", {}))} | {len(typed)} | {coverage["unmarked_body_numerals"] or "none"} | '
                    f'{numeric - words} equal, {words} for the reader | {"n/a" if missed is None else "all refused" if not missed else missed} |')
        out += ['', f'### {study}', '']
        if spec['status'] != 'bound':
            out += ['No article is bound yet. The claims below are definitions.', '']
        for name in spec['primary']:
            claim = spec['claims'][name]
            source = f'`{claim["field"]}`' + (f' over `{claim["denominator"]}`' if 'denominator' in claim else '')
            out.append(f'- [ ] **{texts[name] or name}** ({source}). Domain: {claim["domain"]}.')
        if typed:
            shown = list(dict.fromkeys(typed))
            out.append(f'- [ ] Typed cells: {"; ".join(f"`{c}`" for c in shown[:12])}'
                       + (f'; and {len(shown) - 12} more' if len(shown) > 12 else '') + '.')
    head = ['# Claims to approve, by study (#124)', '',
            'Generated by `audit_claims.py` on 23 December 2026. **Prepared, not reviewed.** Tick an item only after',
            'reading the claim, its denominator and its domain sentence against the result file. "For the reader" counts',
            'claims whose text has no number a script can compare.', '',
            f'{len(rows)} registered studies.', '',
            '| Study | Status | Primary claims | Bound tables | Typed cells with a digit | Unmarked body numerals | '
            'Second rendering | Faults |', '| --- | --- | ---: | ---: | ---: | ---: | --- | --- |', *rows]
    text = '\n'.join([*head, *out]) + '\n'
    if args.write:
        args.write.write_text(text, encoding='utf-8')
    else:
        print(text)
    print(f'{len(rows)} studies, {len(problems)} problem(s)', *problems, sep='\n', file=sys.stderr)
    return bool(problems)


if __name__ == '__main__':
    sys.exit(main())
