"""Overlay the released toy edition onto a site checkout (B11, #125). Not research.

    python3 tests/_research_editions/gate-edition/apply.py WORKSPACE SOURCE [--embargo-until TIME] [--unapproved]
                                                              [--revision correction|withdrawal]

Builds the gate fixture (tests/_research_editions/fixtures/build_gate_fixture.py) in a temporary directory,
copies its edition manifest, evidence package, study folder and post into WORKSPACE, and its local release
source into SOURCE, for `edition_gate.py gate --source SOURCE`. `--unapproved` removes the release section, so
the post must be withheld. `--revision` adds a released v1.1 that supersedes v1.0; the gate-correction and
gate-withdrawal fixtures next to this folder pass it. deploy.yml runs these only for a `fixture:` dispatch with
`publish: false`, whose site is uploaded as `rehearsal-site` and never deployed.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'fixtures'))

import build_gate_fixture as fixture  # noqa: E402


def apply(workspace, source, embargo_until=None, unapproved=False, revision=None):
    workspace, source = Path(workspace), Path(source)
    with tempfile.TemporaryDirectory() as temporary:
        built = fixture.build(Path(temporary), embargo_until, revision)
        root = built['root']
        folders = sorted((root / f'methodology/editions/{fixture.STUDY}').iterdir())
        manifests = [json.loads((folder / 'edition.json').read_text()) for folder in folders]
        manifest = manifests[-1]  # v1.0, or the v1.1 that supersedes it
        package = manifest['edition']['source']['package']
        for relative in (*(folder.relative_to(root).as_posix() for folder in folders),
                         *(m['edition']['source']['package'] for m in manifests), f'methodology/{fixture.STUDY}'):
            target = workspace / relative
            if target.exists():
                raise SystemExit(f'{relative} already exists in {workspace}')
            shutil.copytree(root / relative, target)
        (workspace / fixture.POST).write_bytes((root / fixture.POST).read_bytes())
        if source.exists():
            raise SystemExit(f'{source} already exists')
        shutil.copytree(built['source'], source)
    if unapproved:
        path = workspace / fixture.build_fixture.FOLDER / 'edition.json'
        document = json.loads(path.read_text())
        document['release'] = None
        path.write_text(json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    return {'study': fixture.STUDY, 'post': fixture.POST, 'edition_digest': manifest['edition_digest'],
            'package': package}


def main(argv=None, revision=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('workspace')
    parser.add_argument('source')
    parser.add_argument('--embargo-until')
    parser.add_argument('--unapproved', action='store_true')
    parser.add_argument('--revision', choices=sorted(fixture.NOTICES), default=revision)
    arguments = parser.parse_args(argv)
    applied = apply(arguments.workspace, arguments.source, arguments.embargo_until, arguments.unapproved,
                    arguments.revision)
    print(json.dumps(applied, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
