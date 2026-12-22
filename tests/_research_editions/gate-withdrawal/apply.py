"""Overlay the toy edition with a released v1.1 withdrawal onto a site checkout (R10 of B15, #127). Not research.

    python3 tests/_research_editions/gate-withdrawal/apply.py WORKSPACE SOURCE

The gate-edition fixture with `--revision withdrawal`: v1.1 supersedes v1.0, and its article shows the retraction banner.
deploy.yml runs it for a `fixture: gate-withdrawal` dispatch with `publish: false`; it is never deployed.
"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('gate_edition_apply',
                                              Path(__file__).resolve().parents[1] / 'gate-edition/apply.py')
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)

if __name__ == '__main__':
    overlay.main(revision='withdrawal')
