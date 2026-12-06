"""Tests for the staged Go module tree and its Go-free verifier (B1)."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile

import stage_go_modules as staging

ROOT = Path(__file__).resolve().parents[1]
RAFT = 'go.etcd.io/raft/v3'


class Copy:
    """A throwaway root holding every go.mod and go.sum and a copy of the staged tree."""

    def __init__(self, directory):
        self.root = Path(directory)
        for module in staging.module_directories(ROOT):
            for name in ('go.mod', 'go.sum'):
                if (ROOT / module / name).exists():
                    target = self.root / module / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / module / name, target)
        shutil.copytree(ROOT / '_third_party', self.root / '_third_party')

    def table(self):
        return json.loads((self.root / staging.TABLE).read_text())

    def entry(self, module):
        return next(m for m in self.table()['modules'] if m['module'] == module)

    def staged(self, relative):
        return self.root / staging.STAGED / relative


class VerifyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.copy = Copy(temporary.name)

    def assertFailsNaming(self, *fragments):
        with self.assertRaises(staging.StagingError) as failure:
            staging.verify(self.copy.root)
        for fragment in fragments:
            self.assertIn(fragment, str(failure.exception))
        return str(failure.exception)

    def test_repository_tree_verifies(self):
        staging.verify(ROOT)

    def test_python_hash_agrees_with_go_sum(self):
        # go.sum was written by the Go tool; the Python hash is independent of it.
        entry = self.copy.entry(RAFT)
        raw = self.copy.staged(entry['files']['zip']['path']).read_bytes()
        self.assertEqual('h1:5NtvbDVYpnfZWcIHgGRk9DyzkBIXOi8j+DDp1IcnUWQ=', staging.zip_hash(raw))
        go_mod = self.copy.staged(entry['files']['mod']['path']).read_bytes()
        self.assertEqual('h1:nLvLevg6+xrVtHUmVaTcTz603gQPHfh7kUAwV6YpfGo=', staging.mod_hash(go_mod))

    def test_one_flipped_byte_in_a_zip_names_the_module(self):
        path = self.copy.staged(self.copy.entry(RAFT)['files']['zip']['path'])
        raw = bytearray(path.read_bytes())
        raw[len(raw) // 2] ^= 0x01
        path.write_bytes(bytes(raw))
        self.assertFailsNaming(RAFT)

    def test_rewritten_zip_with_matching_table_still_fails_against_go_sum(self):
        entry = self.copy.entry(RAFT)
        path = self.copy.staged(entry['files']['zip']['path'])
        source = zipfile.ZipFile(path)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as rewritten:
            for info in source.infolist():
                data = source.read(info)
                if info.filename.endswith('/raft.go'):
                    data += b'\n// altered\n'
                rewritten.writestr(info, data)
        path.write_bytes(buffer.getvalue())
        table = self.copy.table()
        for module in table['modules']:
            if module['module'] == RAFT:
                module['files']['zip'].update(sha256=hashlib.sha256(buffer.getvalue()).hexdigest(), bytes=len(buffer.getvalue()))
                module['h1'] = staging.zip_hash(buffer.getvalue())
        (self.copy.root / staging.TABLE).write_text(json.dumps(table))
        self.assertFailsNaming(RAFT, 'go.sum')

    def test_removed_module_is_named_with_the_fix(self):
        self.copy.staged(self.copy.entry(RAFT)['files']['zip']['path']).unlink()
        self.assertFailsNaming(RAFT, 'missing')

    def test_module_absent_from_the_table_is_named_as_required(self):
        table = self.copy.table()
        removed = next(m for m in table['modules'] if m['module'] == RAFT)
        table['modules'].remove(removed)
        (self.copy.root / staging.TABLE).write_text(json.dumps(table))
        for record in removed['files'].values():
            self.copy.staged(record['path']).unlink()
        self.assertFailsNaming(f'{RAFT}@v3.6.0: required by', 'stage_go_modules.py stage')

    def test_go_sum_changed_without_restaging_fails(self):
        go_sum = self.copy.root / 'methodology/experiment-raft-prevote/go.sum'
        lines = go_sum.read_text().splitlines()
        go_sum.write_text('\n'.join(line.replace('h1:5NtvbDVY', 'h1:AAAAbDVY') if line.startswith(RAFT + ' v3.6.0 ') else line
                                    for line in lines) + '\n')
        self.assertFailsNaming(RAFT, 'methodology/experiment-raft-prevote/go.sum')

    def test_new_requirement_without_restaging_fails(self):
        go_mod = self.copy.root / 'methodology/experiment-raft-prevote/go.mod'
        go_mod.write_text(go_mod.read_text() + '\nrequire example.com/new v1.0.0\n')
        self.assertFailsNaming('example.com/new@v1.0.0: required by methodology/experiment-raft-prevote/go.mod')

    def test_unlisted_staged_file_fails(self):
        extra = self.copy.staged('example.com/extra/@v/v1.0.0.zip')
        extra.parent.mkdir(parents=True)
        extra.write_bytes(b'not listed')
        self.assertFailsNaming('example.com/extra/@v/v1.0.0.zip', 'not in')

    def test_unrecognised_licence_fails(self):
        table = self.copy.table()
        table['modules'][0]['spdx'] = 'UNKNOWN'
        (self.copy.root / staging.TABLE).write_text(json.dumps(table))
        self.assertFailsNaming('no recognised licence')


class ParsingTests(unittest.TestCase):
    def test_requirements_read_single_and_block_directives(self):
        with tempfile.TemporaryDirectory() as temporary:
            go_mod = Path(temporary) / 'go.mod'
            go_mod.write_text('module m\n\ngo 1.23.0\n\nrequire a.example/x v1.0.0\n\n'
                              'require (\n\tb.example/y v2.0.0 // indirect\n\tc.example/z v0.1.0\n)\n')
            self.assertEqual({'a.example/x': 'v1.0.0', 'b.example/y': 'v2.0.0', 'c.example/z': 'v0.1.0'},
                             staging.requirements(go_mod))

    def test_case_encoding_round_trips(self):
        self.assertEqual('github.com/!burnt!sushi/toml', staging.escape('github.com/BurntSushi/toml'))
        self.assertEqual('github.com/BurntSushi/toml', staging.unescape('github.com/!burnt!sushi/toml'))

    def test_licence_classification(self):
        self.assertEqual('MIT', staging.classify_licence('Permission is hereby granted, free of charge, to any person'))
        self.assertEqual('UNKNOWN', staging.classify_licence('All rights reserved.'))


if __name__ == '__main__':
    unittest.main()
