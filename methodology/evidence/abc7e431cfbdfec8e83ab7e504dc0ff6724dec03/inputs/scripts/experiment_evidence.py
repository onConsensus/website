"""Article bindings, complete input manifests, and replay receipts (stdlib only)."""

import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import platform
import subprocess


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def command(args, cwd):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def lookup(data, path):
    value = data
    for key in path.split("."):
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def quantity(value):
    if isinstance(value, (list, dict)):
        return len(value)
    if type(value) is not int:
        raise ValueError("a count or denominator must be an integer or collection")
    return value


class Markers(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.markers = []
        self.active = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-result" in attrs:
            if self.active or tag != "span":
                raise ValueError("result markers must be unnested spans")
            self.active = [attrs["data-result"], ""]
        elif self.active:
            raise ValueError("result marker text cannot contain markup")

    def handle_data(self, data):
        if self.active:
            self.active[1] += data

    def handle_endtag(self, tag):
        if self.active and tag == "span":
            self.markers.append(tuple(self.active))
            self.active = None


def article_path(root, slug):
    candidates = [*root.glob(f"_drafts/{slug}.md"), *root.glob(f"_posts/*-{slug}.md")]
    if len(candidates) != 1:
        raise ValueError(f"{slug}: expected one draft or published article, found {len(candidates)}")
    return candidates[0]


def verify_article(root, study, result):
    spec_path = root / "methodology" / study / "claims.json"
    if not spec_path.exists():
        return []
    spec = json.loads(spec_path.read_text())
    article = article_path(root, spec["article_slug"])
    raw = article.read_text()
    front, body = raw.split("---", 2)[1:]
    # This contract deliberately supports a single-line quoted excerpt. Moving
    # or folding it must update this parser/test, rather than silently skipping it.
    excerpts = [line.split(":", 1)[1].strip() for line in front.splitlines() if line.startswith("excerpt:")]
    if len(excerpts) != 1:
        raise ValueError(f"{article}: expected one marked single-line excerpt")
    observed = {}
    for region, text in (("excerpt", excerpts[0]), ("body", body)):
        parser = Markers()
        parser.feed(text)
        if parser.active:
            raise ValueError(f"{article}: unclosed result marker in {region}")
        for ref, value in parser.markers:
            prefix, separator, name = ref.partition(":")
            if not separator or prefix != spec["prefix"] or name not in spec["claims"]:
                raise ValueError(f"{article}: broken result reference {ref!r} in {region}")
            observed.setdefault((name, region), []).append(value)
    verified = []
    for name, binding in spec["claims"].items():
        try:
            value = lookup(result, binding["field"])
            denominator = quantity(lookup(result, binding["denominator"])) if "denominator" in binding else None
            if binding.get("format") == "status":
                if type(value) is not bool:
                    raise ValueError("expected boolean verdict")
                expected = "Joint majority" if value else "Pending"
            elif binding.get("format") == "label":
                if not isinstance(value, str):
                    raise ValueError("expected label")
                expected = value
            elif denominator is not None:
                expected = f"{quantity(value)} of {denominator} {binding['unit']}"
            else:
                expected = f"{quantity(value)} {binding['unit']}"
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise ValueError(f"{article.relative_to(root)}: field {binding['field']}: broken reference: {error}") from error
        for region, count in binding["uses"].items():
            values = observed.pop((name, region), [])
            if len(values) != count or any(text != expected for text in values):
                raise ValueError(f"{article.relative_to(root)} [{region}] field {binding['field']}: "
                                 f"expected {count} × {expected!r}; observed {values!r}")
            verified.append({"article": str(article.relative_to(root)), "region": region,
                             "claim": name, "field": binding["field"], "value": value,
                             "denominator_field": binding.get("denominator"), "denominator": denominator,
                             "unit": binding.get("unit", "joint-quorum verdict"),
                             "expected": expected, "observed": values})
    if observed:
        raise ValueError(f"{article}: unexpected marker locations: {sorted(observed)}")
    return verified


def input_files(root, studies):
    paths = set()
    for study in studies:
        folder = root / "methodology" / study
        for file in folder.rglob("*"):
            if file.is_file() and "__pycache__" not in file.parts:
                paths.add(file.relative_to(root).as_posix())
        spec = folder / "claims.json"
        if spec.exists():
            paths.add(article_path(root, json.loads(spec.read_text())["article_slug"]).relative_to(root).as_posix())
    # Helpers and workflows are part of the method's dependency closure, not
    # machine-local caches or archived receipts (which would create a cycle).
    for pattern in ("scripts/*experiment*.py", "scripts/run_council_pilot.py", "scripts/experiment-tools/**/*", ".github/workflows/*experiment*.yml"):
        for file in root.glob(pattern):
            if file.is_file() and "__pycache__" not in file.parts:
                paths.add(file.relative_to(root).as_posix())
    for name in ("_includes/methodology-appendix.html", "_includes/article-card.html", "_layouts/post.html", "_config.yml", "Gemfile", "Gemfile.lock", "scripts/build_methodology.rb"):
        if (root / name).is_file():
            paths.add(name)
    if any((root / path).is_symlink() for path in paths):
        raise ValueError("study inputs must be regular files, not symlinks")
    return {path: digest(root / path) for path in sorted(paths)}


def runtime_receipt(root, studies):
    actual = {"python": platform.python_version()}
    if any((root / "methodology" / s / "go.mod").exists() for s in studies):
        actual["go"] = command(["go", "version"], root)
    if any(list((root / "methodology" / s).glob("*.mjs")) for s in studies):
        actual["node"] = command(["node", "--version"], root)
    modules = {}
    for study in studies:
        for mod in sorted((root / "methodology" / study).rglob("go.mod")):
            folder = mod.parent
            raw = command(["go", "list", "-mod=readonly", "-deps", "-f", "{{with .Module}}{{.Path}}|{{.Version}}|{{.Sum}}{{end}}", "."], folder)
            dependencies = []
            for line in sorted(set(raw.splitlines())):
                if not line.strip():
                    continue
                path, version, checksum = line.split("|")
                dependencies.append({"path": path, "version": version, "sum": checksum})
            modules[str(folder.relative_to(root))] = {"go_version": command(["go", "env", "GOVERSION"], folder), "modules": dependencies}
    return actual, modules


def make_receipt(root, studies, results):
    inputs = input_files(root, studies)
    runtimes, modules = runtime_receipt(root, studies)
    modified = command(["git", "status", "--porcelain", "--", *inputs], root)
    return {"schema_version": 2,
            "source_commit": command(["git", "rev-parse", "HEAD"], root),
            "source_modified": bool(modified), "runtimes": runtimes,
            "platform": platform.platform(), "machine": platform.machine(),
            "runner_image": {"os": os.environ.get("ImageOS"), "version": os.environ.get("ImageVersion")},
            "workflow_sha": os.environ.get("GITHUB_WORKFLOW_SHA"),
            "workflow_ref": os.environ.get("GITHUB_WORKFLOW_REF"),
            "workflow_sha256": digest(root / ".github/workflows/experiments.yml"),
            "event": os.environ.get("GITHUB_EVENT_NAME"), "run_id": os.environ.get("GITHUB_RUN_ID"),
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"), "inputs": inputs,
            "go_dependencies": modules, "results": results,
            "replay": "python3 scripts/run_experiments.py" + (f" --study {studies[0]}" if len(studies) == 1 else "")}
