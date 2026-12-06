"""Article bindings, complete input manifests, and replay receipts (stdlib only)."""

from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import platform
import re
import subprocess


# JSON Schema subset understood by validate(). Schemas under methodology/schemas
# may use only these keywords and annotations, so CI needs no third-party package
# and replay stays offline. Rules that relate two fields or two files are code.
SCHEMA_KEYWORDS = frozenset({"type", "required", "properties", "additionalProperties", "enum", "const",
                             "pattern", "items", "minItems", "minLength", "minimum", "oneOf"})
SCHEMA_ANNOTATIONS = frozenset({"$schema", "$id", "$comment", "title", "description"})


def json_type(value):
    if value is None:
        return "null"
    for kind, types in (("boolean", bool), ("integer", int), ("number", float), ("string", str),
                        ("array", list), ("object", dict)):
        if isinstance(value, types):
            return kind
    raise ValueError(f"not a JSON value: {type(value).__name__}")


def json_equal(left, right):
    # Python treats True == 1 and 1 == 1.0; JSON Schema does not.
    return json_type(left) == json_type(right) and json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def schema_errors(instance, schema, path="$"):
    """Return messages naming the JSON path of every violation of schema by instance."""
    unknown = set(schema) - SCHEMA_KEYWORDS - SCHEMA_ANNOTATIONS
    if unknown:
        raise ValueError(f"schema at {path} uses unsupported keyword(s) {sorted(unknown)}")
    kind = json_type(instance)
    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if kind not in allowed and not (kind == "integer" and "number" in allowed):
            return [f"{path}: expected {' or '.join(allowed)}, found {kind}"]
    errors = []
    if "const" in schema and not json_equal(instance, schema["const"]):
        errors.append(f"{path}: expected {json.dumps(schema['const'])}, found {json.dumps(instance)}")
    if "enum" in schema and not any(json_equal(instance, option) for option in schema["enum"]):
        errors.append(f"{path}: {json.dumps(instance)} is not one of {json.dumps(schema['enum'])}")
    if kind == "string":
        if len(instance) < schema.get("minLength", 0):
            errors.append(f"{path}: shorter than {schema['minLength']} character(s)")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: {json.dumps(instance)} does not match {schema['pattern']}")
    if kind in ("integer", "number") and "minimum" in schema and instance < schema["minimum"]:
        errors.append(f"{path}: {instance} is less than {schema['minimum']}")
    if kind == "array":
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{path}: fewer than {schema['minItems']} item(s)")
        if "items" in schema:
            for index, item in enumerate(instance):
                errors += schema_errors(item, schema["items"], f"{path}[{index}]")
    if kind == "object":
        properties = schema.get("properties", {})
        errors += [f"{path}: missing required key {key!r}" for key in schema.get("required", []) if key not in instance]
        for key, value in instance.items():
            if key in properties:
                errors += schema_errors(value, properties[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unknown key {key!r}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors += schema_errors(value, schema["additionalProperties"], f"{path}.{key}")
    if "oneOf" in schema:
        outcomes = [schema_errors(instance, option, path) for option in schema["oneOf"]]
        matched = sum(not outcome for outcome in outcomes)
        if matched == 0:
            # Explain with the alternative selected by its const/enum discriminators
            # (for example "type": "ratio"), else with the one closest to matching.
            ranked = sorted(zip(outcomes, schema["oneOf"]), key=lambda pair: (discriminated_out(instance, pair[1]), len(pair[0])))
            if not (errors and discriminated_out(instance, ranked[0][1])):
                errors += ranked[0][0]
        elif matched > 1:
            errors.append(f"{path}: matches {matched} alternatives of a oneOf, expected exactly one")
    return errors


def discriminated_out(instance, option):
    """True when instance has another JSON type than option, or fails a const or enum it places on a key."""
    allowed = option.get("type", [])
    if allowed and json_type(instance) not in (allowed if isinstance(allowed, list) else [allowed]):
        return True
    if not isinstance(instance, dict):
        return False
    return any(key in instance and ("const" in rule or "enum" in rule)
               and schema_errors(instance[key], {k: rule[k] for k in ("const", "enum") if k in rule})
               for key, rule in option.get("properties", {}).items())


def check_schema(schema, path="$"):
    """Fail if a schema uses a keyword validate() does not implement, anywhere in its tree."""
    unknown = set(schema) - SCHEMA_KEYWORDS - SCHEMA_ANNOTATIONS
    if unknown:
        raise ValueError(f"schema at {path} uses unsupported keyword(s) {sorted(unknown)}")
    children = [(f"{path}.properties.{key}", value) for key, value in schema.get("properties", {}).items()]
    children += [(f"{path}.oneOf[{index}]", value) for index, value in enumerate(schema.get("oneOf", []))]
    for keyword in ("items", "additionalProperties"):
        if isinstance(schema.get(keyword), dict):
            children.append((f"{path}.{keyword}", schema[keyword]))
    for child_path, child in children:
        check_schema(child, child_path)


def validate(instance, schema):
    errors = schema_errors(instance, schema)
    if errors:
        raise ValueError("; ".join(errors))


PROTOCOL_PATH = re.compile(r"methodology/([a-z0-9]+(?:-[a-z0-9]+)*)/protocol/v([1-9][0-9]*)\.json")


def registered_protocols(root):
    """Map each protocol path to (commit, blob) of the commit that first added it on main's first-parent line.

    Main is origin/main when the checkout has it (pull requests, CI), else HEAD
    (main itself, a replay checkout). Commits that exist only on a pull-request
    branch never register anything, so fix-ups before merging are harmless.
    """
    has_main = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/remotes/origin/main^{commit}"],
                              cwd=root, capture_output=True).returncode == 0
    raw = command(["git", "log", "--first-parent", "--diff-merges=first-parent", "--reverse", "--raw", "--no-abbrev",
                   "--no-renames", "--format=commit %H", "origin/main" if has_main else "HEAD",
                   "--", ":(glob)methodology/*/protocol/v*.json"], root)
    registered, commit = {}, None
    for line in raw.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif line.startswith(":"):
            meta, path = line.split("\t", 1)
            if meta.split()[4].startswith("A") and path not in registered:
                registered[path] = (commit, meta.split()[3])
    return registered


def verify_protocols(root):
    """Validate every methodology/<study>/protocol/v<N>.json, registered or not, and refuse edits after registration.

    Returns one record per protocol file. Raises ValueError listing every problem.
    """
    root = Path(root)
    schema = json.loads((root / "methodology/schemas/protocol.schema.json").read_text())
    paths = sorted(p.relative_to(root).as_posix() for p in root.glob("methodology/*/protocol/**/*") if p.is_file())
    errors, protocols, versions = [], [], {}
    for path in paths:
        match = PROTOCOL_PATH.fullmatch(path)
        if not match:
            errors.append(f"{path}: a protocol file must be named methodology/<study>/protocol/v<N>.json")
            continue
        if (root / path).is_symlink():
            errors.append(f"{path}: a protocol must be a regular file")
            continue
        study, number = match.group(1), int(match.group(2))
        try:
            protocol = json.loads((root / path).read_text(encoding="utf-8"), parse_constant=reject_constant)
        except ValueError as error:
            errors.append(f"{path}: not valid JSON: {error}")
            continue
        problems = schema_errors(protocol, schema)
        if not problems:
            problems = protocol_rules(root, path, study, number, protocol)
        errors += [f"{path}: {problem}" for problem in problems]
        versions.setdefault(study, []).append(number)
        protocols.append({"path": path, "study": study, "version": number, "sha256": digest(root / path),
                          "class": protocol.get("class")})
    for study, numbers in versions.items():
        if sorted(numbers) != list(range(1, len(numbers) + 1)):
            errors.append(f"methodology/{study}/protocol: versions {sorted(numbers)} must run 1, 2, 3 … without gaps")
    # Runs even with no protocol file left, so deleting every one still fails.
    registered = registered_protocols(root)
    current = dict(zip(paths, command(["git", "hash-object", "--", *paths], root).split())) if paths else {}
    for path, (commit, blob) in sorted(registered.items()):
        if path in current and current[path] != blob:
            errors.append(f"{path}: changed after it was registered on main by {commit}; "
                          "a registered protocol is immutable, so add the next version instead")
        elif path not in current and subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"],
                                                    cwd=root, capture_output=True).returncode == 0:
            errors.append(f"{path}: deleted after it was registered on main by {commit}")
    for record in protocols:
        record["registered_by"] = registered.get(record["path"], (None,))[0]
    if errors:
        raise ValueError("protocol check failed:\n  " + "\n  ".join(errors))
    return protocols


def reject_constant(name):
    raise ValueError(f"{name} is not JSON")


def protocol_rules(root, path, study, number, protocol):
    """Rules of methodology/schemas/README.md that one protocol file and its predecessor decide."""
    problems = []
    if protocol["study"] != study:
        problems.append(f"$.study is {protocol['study']!r} but the file is in methodology/{study}/")
    if protocol["version"] != number:
        problems.append(f"$.version is {protocol['version']} but the file is v{number}.json")
    previous = root / f"methodology/{study}/protocol/v{number - 1}.json"
    supersedes = protocol["supersedes"]
    if number == 1 and supersedes is not None:
        problems.append("$.supersedes must be null in version 1")
    elif number > 1 and supersedes is None:
        problems.append(f"$.supersedes must name v{number - 1}.json")
    elif number > 1:
        if supersedes["version"] != number - 1:
            problems.append(f"$.supersedes.version must be {number - 1}")
        if previous.is_file() and supersedes["sha256"] != digest(previous):
            problems.append(f"$.supersedes.sha256 is not the SHA-256 of v{number - 1}.json")
    inclusion = protocol["inclusion"]
    if inclusion["kind"] == "fixed_cases" and len(inclusion["cases"]) != inclusion["planned_cases"]:
        problems.append(f"$.inclusion.cases lists {len(inclusion['cases'])} cases; planned_cases is {inclusion['planned_cases']}")
    if inclusion["kind"] == "sample" and protocol["seed_derivation"] is None:
        problems.append("$.seed_derivation is required when $.inclusion.kind is \"sample\"")
    for label, ids in (("$.inclusion.cases[].case_id", [case["case_id"] for case in inclusion.get("cases", [])]),
                       ("$.inclusion.holdout.reserved_ids", (inclusion["holdout"] or {}).get("reserved_ids", [])),
                       ("$.exclusions[].id", [exclusion["id"] for exclusion in protocol["exclusions"]])):
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        if duplicates:
            problems.append(f"{label} repeats {duplicates}")
    if (protocol["class"] == "confirmatory" and "data_exposure" not in protocol
            and any((root / item["path"]).exists() for item in protocol["inputs"])):
        problems.append("$.data_exposure is required: this confirmatory protocol's inputs already exist in the repository")
    return problems


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
    for pattern in ("scripts/*experiment*.py", "scripts/run_council_pilot.py", "scripts/experiment-tools/**/*",
                    ".github/workflows/*experiment*.yml", "methodology/schemas/**/*",
                    # Every folder's protocols, also of studies not yet in STUDIES: a
                    # protocol registered before its code is archived from that merge on.
                    "methodology/*/protocol/v*.json"):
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


def make_receipt(root, studies, results, started_at=None, completed_at=None):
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
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
            # When and by whom, recorded by the job; never inside results, which
            # archive() compares for equality when a revision is archived twice.
            "started_at": started_at, "completed_at": completed_at,
            "actor": os.environ.get("GITHUB_ACTOR"), "triggering_actor": os.environ.get("GITHUB_TRIGGERING_ACTOR"),
            "inputs": inputs,
            "go_dependencies": modules, "results": results,
            "replay": "python3 scripts/run_experiments.py" + (f" --study {studies[0]}" if len(studies) == 1 else "")}
