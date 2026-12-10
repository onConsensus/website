"""Article bindings, complete input manifests, and replay receipts (stdlib only)."""

from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path, PurePosixPath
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
    errors, protocols, versions, primaries = [], [], {}, {}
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
            primaries.setdefault(study, {})[number] = protocol["primary_metric"]["claims"]
        errors += [f"{path}: {problem}" for problem in problems]
        versions.setdefault(study, []).append(number)
        protocols.append({"path": path, "study": study, "version": number, "sha256": digest(root / path),
                          "class": protocol.get("class")})
    for study, numbers in versions.items():
        if sorted(numbers) != list(range(1, len(numbers) + 1)):
            errors.append(f"methodology/{study}/protocol: versions {sorted(numbers)} must run 1, 2, 3 … without gaps")
    for study, numbers in sorted(versions.items()):
        errors += primary_claims_rule(root, study, max(numbers), primaries.get(study, {}))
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


def primary_claims_rule(root, study, latest, primaries):
    """Rule 8: the latest protocol's primary_metric.claims equals the primary list of the study's claims.json.

    Registered versions never change and a later version supersedes an earlier one, so only the highest
    version binds. A study without claims.json yet (a protocol registered before its harness) passes.
    The protocol is immutable, so a mismatch is fixed in claims.json or by registering the next version.
    """
    spec = root / f"methodology/{study}/claims.json"
    if latest not in primaries or not (spec.exists() or spec.is_symlink()):
        return []  # an invalid latest protocol is already reported; no claims.json yet passes
    where = f"methodology/{study}/claims.json"
    try:
        primary = json.loads(spec.read_text(encoding="utf-8"), parse_constant=reject_constant).get("primary")
    except (ValueError, AttributeError, OSError) as error:
        return [f"{where}: cannot read its primary list for rule 8: {error}"]
    expected = primaries[latest]
    if primary != expected:
        return [f"{where}: primary is {primary!r} but $.primary_metric.claims of protocol/v{latest}.json is "
                f"{expected!r}; they must be equal and in the same order (rule 8). A registered protocol is "
                f"immutable, so change claims.json to match, or add protocol v{latest + 1}.json"]
    return []


def reject_constant(name):
    raise ValueError(f"{name} is not JSON")


def predicates_overlap(train, held_out):
    """True if one row could satisfy both split predicates (each maps a column to the values it keeps).

    A row satisfies a predicate when its value is in the listed values for every column the predicate names, so the
    two sides select disjoint rows only if some column named by both keeps no common value.
    """
    shared = set(train) & set(held_out)
    return not any(not ({json.dumps(v) for v in train[c]} & {json.dumps(v) for v in held_out[c]}) for c in shared)


def expected_count_sums(expected):
    """Arithmetic a split's declared counts must satisfy, for the keys present: fit + validation = training rows,
    and every <part>_by_<class> breakdown sums to <part>_rows."""
    found = []
    if all(isinstance(expected.get(k), int) for k in ("training_rows", "fit_rows", "validation_rows")) and \
            expected["fit_rows"] + expected["validation_rows"] != expected["training_rows"]:
        found.append(f"fit_rows {expected['fit_rows']} + validation_rows {expected['validation_rows']} "
                     f"!= training_rows {expected['training_rows']}")
    for key, value in sorted(expected.items()):
        part, separator, _ = key.partition("_by_")
        total = expected.get(f"{part}_rows")
        if separator and isinstance(value, dict) and isinstance(total, int) and \
                all(isinstance(n, int) for n in value.values()) and sum(value.values()) != total:
            found.append(f"{key} sums to {sum(value.values())}, not {part}_rows {total}")
    return found


def split_rules(cases):
    """Data-free checks of cases that declare a train / held-out split in params (#133, #134 negative checks).

    A case's train and held_out predicates must not overlap. Every case of one split must declare the same
    predicates and the same expected counts, and those counts must add up. Whether the counts match the data is a
    recount, left to the study's own control and to scripts/experiment-tools/split_audit.py.
    """
    found, splits = [], {}
    for case in cases:
        params = case.get("params")
        if not isinstance(params, dict) or not all(isinstance(params.get(k), dict) for k in ("train", "held_out")):
            continue
        name = case.get("split", case["case_id"])
        where = f"$.inclusion.cases[{case['case_id']}]"
        malformed = [f"params.{side}.{column}" for side in ("train", "held_out")
                     for column, values in params[side].items() if not isinstance(values, list)]
        if malformed:
            found.append(f"{where}: {', '.join(malformed)} must list the values the split keeps, as a JSON array")
        elif predicates_overlap(params["train"], params["held_out"]):
            found.append(f"{where}: the train predicate {params['train']} and the held_out predicate "
                         f"{params['held_out']} can select the same rows")
        declared = {k: params.get(k) for k in ("train", "held_out", "expected")}
        first = splits.setdefault(name, (case["case_id"], declared))
        for key in ("train", "held_out", "expected"):
            if declared[key] != first[1][key]:
                found.append(f"{where}: params.{key} differs from case {first[0]} of the same split {name!r}")
        if isinstance(params.get("expected"), dict) and first[0] == case["case_id"]:
            found += [f"{where}: params.expected: {problem}" for problem in expected_count_sums(params["expected"])]
    return found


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
    seeds = protocol["seed_derivation"]
    if seeds is not None and not seeds["depends_on"]:
        problems.append("$.seed_derivation.depends_on is empty; name every input the seeds are derived from")
    problems += split_rules(inclusion.get("cases") or [])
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


# ---------------------------------------------------------------- claim contract v2 (#124)
# Studies allowed to stay unbound or partly bound. A10 emptied both sets: every
# registered study with an article is bound, and a new study must arrive bound.
# Neither status is allowed in _posts/.
LEGACY_UNBOUND = frozenset()
PARTIAL = frozenset()
DRAFT_NOTICE = "Experimental research draft"
REGIONS = ("title", "subtitle", "excerpt", "body")
MINUS = "−"

_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
          "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number_word(n):
    if not 0 <= n <= 99:
        raise ValueError(f"{n} has no word form; words cover 0 to 99")
    return _UNITS[n] if n < 20 else _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _UNITS[n % 10])


_WORDS = sorted({number_word(n) for n in range(100)} | {"hundred", "thousand", "million", "half", "third", "thirds",
                                                        "quarter", "quarters", "twice", "double", "doubled"},
                key=len, reverse=True)
# The token grammar of methodology/schemas/README.md: a digit token (optional
# sign, digits with optional thousands separators and decimals, optional % or
# ordinal suffix) or a number word.
NUMERAL = re.compile(
    r"(?<![\w.,])[+\-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?%?(?:st|nd|rd|th)?(?!\w)"
    r"|(?<![A-Za-z])(?:" + "|".join(_WORDS) + r")(?![A-Za-z])", re.IGNORECASE)
MARKER_SPAN = re.compile(r"<span\b[^>]*\bdata-result\s*=[^>]*>.*?</span>", re.DOTALL)
TABLE_ATTRIBUTE = re.compile(r"""^\{:[^}]*\bdata-result-table\s*=\s*(["'])([^"']+)\1[^}]*\}\s*$""")
FIGURE = re.compile(r"<figure\b[^>]*>", re.IGNORECASE)
FIGURE_ATTRIBUTE = re.compile(r"""\bdata-result-figure\s*=\s*(["'])([^"']+)\1""")
DELIMITER_ROW = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+$")


def numeral_tokens(text):
    return [match.group(0) for match in NUMERAL.finditer(text)]


def yaml_scalar(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return json.loads(raw)
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    return raw


def front_matter(raw):
    """Return (simple top-level keys, body) of a Jekyll article; tags become a list."""
    parts = raw.split("---", 2)
    if len(parts) < 3 or parts[0].strip():
        return {}, raw
    front, lines, last = {}, parts[1].splitlines(), None
    for line in lines:
        if re.match(r"^[A-Za-z_][\w-]*:", line):
            key, value = line.split(":", 1)
            last = key
            value = value.strip()
            if value.startswith("[") and value.endswith("]"):
                front[key] = [yaml_scalar(item) for item in value[1:-1].split(",") if item.strip()]
            else:
                front.setdefault(key + "#lines", 0)
                front[key + "#lines"] += 1
                front[key] = yaml_scalar(value) if value else []
        elif last and line.strip().startswith("- ") and isinstance(front.get(last), list):
            front[last].append(yaml_scalar(line.strip()[2:]))
    return front, parts[2]


def article_slug_of(path):
    return path.stem if path.parent.name == "_drafts" else re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", path.stem)


def research_signs(root, path, studies, raw=None):
    """The signs that make an article a research article (overview K2). Empty means it is not one."""
    raw = path.read_text(encoding="utf-8") if raw is None else raw
    front, _ = front_matter(raw)
    slug = article_slug_of(path)
    tags = front.get("tags") if isinstance(front.get("tags"), list) else []
    signs = {"slug prefix experiment-": slug.startswith("experiment-"), "tag experiments": "experiments" in tags,
             "data-result attribute": "data-result" in raw,
             "methodology result.json": (root / "methodology" / slug / "result.json").is_file(),
             "registered study": slug in studies,
             "methodology experiment.py": (root / "methodology" / slug / "experiment.py").is_file()}
    return sorted(sign for sign, present in signs.items() if present)


def is_research_article(root, path, studies):
    return bool(research_signs(Path(root), Path(path), studies))


def unregistered_research_articles(root, studies):
    """Every draft or post that looks like a research article but names no registered study."""
    problems = []
    for path in sorted([*root.glob("_drafts/*.md"), *root.glob("_posts/*.md")]):
        signs = research_signs(root, path, studies)
        if signs and article_slug_of(path) not in studies:
            problems.append(f"{path.relative_to(root)}: research article ({', '.join(signs)}) "
                            "with no registered study; add the study to STUDIES or remove the signs")
    return problems


def load_claims(root, study):
    path = root / "methodology" / study / "claims.json"
    if not path.is_file():
        raise ValueError(f"{path.relative_to(root)}: every registered study needs a claims.json "
                         "(a legacy_unbound stub if its article is not bound yet)")
    spec = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    schema = json.loads((root / "methodology/schemas/claims.schema.json").read_text())
    errors = schema_errors(spec, schema)
    if errors:
        raise ValueError(f"{path.relative_to(root)}: " + "; ".join(errors))
    if spec["study"] != study:
        raise ValueError(f"{path.relative_to(root)}: $.study is {spec['study']!r}, expected {study!r}")
    if spec["status"] != "no_article" and spec["article_slug"] != study:
        raise ValueError(f"{path.relative_to(root)}: $.article_slug must equal the study name {study!r}")
    if spec["status"] == "no_article" and spec.get("figures"):
        raise ValueError(f"{path.relative_to(root)}: a no_article study declares figures; a figure belongs to an "
                         "article")
    return spec


def exact_number(value):
    """A result value as an exact Fraction: integers, Decimals, 'a/b' or 'n' strings, or a collection's length."""
    if isinstance(value, bool):
        raise ValueError("expected a number, found a boolean")
    if isinstance(value, (list, dict)):
        return Fraction(len(value))
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal):
        return Fraction(value)
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]+(/[1-9][0-9]*)?", value):  # exact rational string, "0" included
        return Fraction(value)
    if isinstance(value, float):
        raise ValueError("read result.json with parse_float=decimal.Decimal so digits are exact")
    raise ValueError(f"expected a number, found {type(value).__name__}")


def whole(value, what):
    if value.denominator != 1:
        raise ValueError(f"{what} must be a whole number, found {value}")
    return value.numerator


def format_number(value, claim):
    rounding = claim.get("rounding", {"mode": "exact", "places": 0})
    places, mode = rounding["places"], rounding["mode"]
    scaled = value * 10 ** places
    if mode == "exact":
        if scaled.denominator != 1:
            raise ValueError(f"rounding mode exact would drop digits of {value} at {places} place(s)")
        n = scaled.numerator
    elif mode == "half_even":
        n = round(scaled)
    elif mode == "half_up":
        n = (1 if scaled >= 0 else -1) * math.floor(abs(scaled) + Fraction(1, 2))
    else:  # down: toward zero
        n = math.trunc(scaled)
    display = claim.get("display", {})
    if display.get("style") == "words":
        if places:
            raise ValueError("number words need 0 decimal places")
        text = number_word(abs(n)) if n >= 0 else None
        if text is None:
            raise ValueError("number words cover 0 to 99")
        return text
    digits = str(abs(n)).rjust(places + 1, "0")
    integer, fraction = (digits[:-places], digits[-places:]) if places else (digits, "")
    if display.get("grouping"):
        integer = f"{int(integer):,}"
    text = integer + ("." + fraction if fraction else "")
    if n < 0:
        text = MINUS + text
    elif n > 0 and display.get("sign") == "always":
        text = "+" + text
    return text


DEFAULT_TEMPLATES = {"count": "{value} {unit}", "ratio": "{value} of {denominator} {unit}",
                     "percent": "{value}% {unit}", "number": "{value} {unit}"}


def render_claim(claim, result):
    """Return (expected text, record fields) for one typed claim."""
    kind = claim["type"]
    value = lookup(result, claim["field"])
    denominator = None
    if kind in ("boolean", "label"):
        if kind == "boolean" and type(value) is not bool:
            raise ValueError("expected a boolean")
        if kind == "label" and (isinstance(value, bool) or not isinstance(value, (str, int))):
            raise ValueError("expected a label")
        key = json.dumps(value) if kind == "boolean" else str(value)
        labels = claim.get("labels")
        if labels is None:
            text = key  # an integer label renders as its digits
        elif key not in labels:
            raise ValueError(f"no label for value {key}")
        else:
            text = labels[key]
        return text, {"value": value, "denominator": None}
    number = exact_number(value)
    # A percent with no denominator field shows a fraction of one, such as a probability.
    if kind == "ratio" or (kind == "percent" and "denominator" in claim):
        denominator = exact_number(lookup(result, claim["denominator"]))
        if denominator == 0:
            raise ValueError("denominator is zero")
    if kind in ("count", "ratio"):
        whole(number, "a count")
    shown = number / (denominator or 1) * 100 if kind == "percent" else number
    tokens = {"value": format_number(shown, claim), "unit": claim.get("unit", "")}
    if kind == "ratio" or (kind == "percent" and denominator is not None and denominator.denominator == 1):
        # A percent may name its population ("50.62% of 281,371 ballots"); the count is shown whole.
        tokens["denominator"] = format_number(Fraction(whole(denominator, "a denominator")), {**claim, "rounding": {"mode": "exact", "places": 0}})
    template = claim.get("display", {}).get("template", DEFAULT_TEMPLATES[kind])
    unknown = set(re.findall(r"\{([^}]*)\}", template)) - set(tokens)
    if unknown:
        raise ValueError(f"template uses unknown token(s) {sorted(unknown)}")
    text = re.sub(r"\{(value|denominator|unit)\}", lambda m: tokens[m.group(1)], template)
    if claim.get("display", {}).get("capitalize"):
        text = text[:1].upper() + text[1:]
    plain = lambda q: q.numerator if q is not None and q.denominator == 1 else (None if q is None else str(q))
    return text, {"value": plain(number), "denominator": plain(denominator)}


def pipe_tables(body):
    """Pipe tables of a Markdown body with the attribute line that follows each, if any."""
    lines, tables, index = body.splitlines(), [], 0
    while index < len(lines):
        if not lines[index].lstrip().startswith("|"):
            index += 1
            continue
        start = index
        while index < len(lines) and lines[index].lstrip().startswith("|"):
            index += 1
        rows = [line.strip() for line in lines[start:index]]
        attribute = TABLE_ATTRIBUTE.match(lines[index].strip()) if index < len(lines) else None
        tables.append({"line": start + 1, "rows": rows, "name": attribute.group(2) if attribute else None})
    return tables


def table_cells(table):
    """Header and body cells of a pipe table in the supported subset, else ValueError."""
    rows = table["rows"]
    if len(rows) < 3 or not DELIMITER_ROW.match(rows[1].replace(" ", "")):
        raise ValueError("a bound table needs one header row, one delimiter row and at least one body row")
    cells = []
    for row in rows[:1] + rows[2:]:
        if "\\|" in row or re.search(r"`[^`]*\|[^`]*`", row) or not (row.startswith("|") and row.endswith("|")):
            raise ValueError("pipe tables must start and end each row with | and contain no escaped pipe or code with a pipe")
        cells.append([cell.strip() for cell in row[1:-1].split("|")])
    widths = {len(row) for row in cells} | {rows[1].count("|") - 1}
    if len(widths) != 1:
        raise ValueError("every row of a bound table needs the same number of cells")
    return cells[0], cells[1:]


def expected_cell(cell, rendered):
    parts = cell if isinstance(cell, list) else [cell]
    return "".join(part if isinstance(part, str) else rendered[part["claim"]] for part in parts)


def cell_claims(cell):
    return [part["claim"] for part in (cell if isinstance(cell, list) else [cell]) if isinstance(part, dict)]


def headline_leftovers(text, covered, context):
    """Numeral tokens in text that are neither inside a covered claim nor a declared context numeral."""
    remaining = text
    for expected in covered:
        remaining = remaining.replace(expected, " ", 1)
    tokens = [token.lower() for token in numeral_tokens(remaining)]
    declared = [entry["text"].lower() for entry in context]
    unexplained = []
    for token in tokens:
        if token in declared:
            declared.remove(token)
        else:
            unexplained.append(token)
    return unexplained, declared


def prose_numerals(body):
    """Count numeral tokens in body prose outside markers, code, tags, link targets and tables."""
    text = re.sub(r"^(```|~~~).*?^\1", " ", body, flags=re.DOTALL | re.MULTILINE)
    text = MARKER_SPAN.sub(" ", text)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith("|") and not line.lstrip().startswith("{:")
                     and not re.match(r"^\[\^?[^\]]+\]:\s*\S+$", line.strip()))
    return len(numeral_tokens(text))


def verify_article(root, study, result):
    """Check one study's article against its claims.json (contract v2) and return its coverage record."""
    root = Path(root)
    spec = load_claims(root, study)
    status = spec["status"]
    claims_path = f"methodology/{study}/claims.json"
    fail = lambda message: ValueError(f"{claims_path}: {message}")
    if status == "legacy_unbound" and study not in LEGACY_UNBOUND:
        raise fail(f"status legacy_unbound is only allowed for {sorted(LEGACY_UNBOUND)}")
    if status == "partial" and study not in PARTIAL:
        raise fail(f"status partial is only allowed for {sorted(PARTIAL)}")
    if status == "legacy_unbound" and spec["claims"]:
        raise fail("a legacy_unbound stub has an empty claims object")
    for table in spec.get("tables", {}).values():
        for cell in [*table["header"], *(c for row in table["rows"] for c in row)]:
            for name in cell_claims(cell):
                if name not in spec["claims"]:
                    raise fail(f"table cell names unknown claim {name!r}")
    for name in spec.get("context_tables", []):
        if name in spec.get("tables", {}):
            raise fail(f"table {name!r} is both bound and declared context")
    for name, figure in spec.get("figures", {}).items():
        if figure["data_table"] not in spec.get("tables", {}):
            raise fail(f"figure {name!r} names data table {figure['data_table']!r}, which is not a bound table")
    for name in spec["primary"]:
        claim = spec["claims"].get(name)
        if claim is None:
            raise fail(f"primary claim {name!r} is not defined")
        if "domain" not in claim:
            raise fail(f"primary claim {name!r} needs a domain")
        template = claim.get("display", {}).get("template", DEFAULT_TEMPLATES.get(claim["type"], ""))
        if claim["type"] in DEFAULT_TEMPLATES and "{unit}" not in template:
            raise fail(f"primary claim {name!r}: its displayed text must include the unit")
        if claim["type"] == "ratio" and "{denominator}" not in template:
            raise fail(f"primary claim {name!r}: its displayed text must include the denominator")
    coverage = {"study": study, "status": status, "article": None, "location": None, "primary": spec["primary"],
                "records": [], "tables": {}, "marker_tables": 0, "context_tables": spec.get("context_tables", []),
                "context_numerals": spec.get("context_numerals", {}), "unmarked_body_numerals": None}
    if status == "no_article":
        # A draft or post for the study must be bound: no_article must not silence the checks on its numbers.
        existing = sorted([*root.glob(f"_drafts/{study}.md"), *root.glob(f"_posts/*-{study}.md")])
        if existing:
            raise fail(f"status no_article, but {existing[0].relative_to(root).as_posix()} exists; "
                       "bind its numbers and set the status to bound, or delete the article to retire it")
        return coverage
    article = article_path(root, spec["article_slug"])
    relative = article.relative_to(root).as_posix()
    location = "post" if article.parent.name == "_posts" else "draft"
    coverage.update(article=relative, location=location)
    raw = article.read_text(encoding="utf-8")
    front, body = front_matter(raw)
    if front.get("slug") != spec["article_slug"]:
        raise ValueError(f"{relative}: front-matter slug {front.get('slug')!r} differs from the file name "
                         f"{spec['article_slug']!r}")
    if location == "post" and status != "bound":
        raise ValueError(f"{relative}: a published research article must be bound; {claims_path} says {status}")
    if location == "post" and DRAFT_NOTICE in raw:
        raise ValueError(f"{relative}: a published research article must not carry the {DRAFT_NOTICE!r} notice")
    if status in ("bound", "partial") and "experiments" not in (front.get("tags") or []):
        raise ValueError(f"{relative}: a {status} study article must carry the tag experiments")
    coverage["unmarked_body_numerals"] = prose_numerals(body)
    if status == "legacy_unbound":
        if "data-result" in raw:
            raise ValueError(f"{relative}: a legacy_unbound article may not carry result markers")
        return coverage
    regions = {}
    for key in ("title", "subtitle", "excerpt"):
        if front.get(key + "#lines", 0) > 1:
            raise ValueError(f"{relative}: expected one single-line {key}")
        regions[key] = front.get(key) if isinstance(front.get(key), str) else ""
    if not regions["excerpt"]:
        raise ValueError(f"{relative}: expected one marked single-line excerpt")
    for key in ("title", "subtitle"):
        if "<" in regions[key]:
            raise ValueError(f"{relative}: the {key} takes no markup; bound values there are matched as text")
    observed = {}
    for region in ("excerpt", "body"):
        parser = Markers()
        parser.feed(regions["excerpt"] if region == "excerpt" else body)
        if parser.active:
            raise ValueError(f"{relative}: unclosed result marker in {region}")
        for ref, value in parser.markers:
            prefix, separator, name = ref.partition(":")
            if not separator or prefix != spec["prefix"] or name not in spec["claims"]:
                raise ValueError(f"{relative}: broken result reference {ref!r} in {region}")
            observed.setdefault((name, region), []).append(value)
    rendered, covered = {}, {"title": [], "subtitle": [], "excerpt": []}
    for name, claim in spec["claims"].items():
        try:
            expected, fields = render_claim(claim, result)
        except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError) as error:
            raise ValueError(f"{relative}: field {claim['field']}: broken reference: {error}") from error
        rendered[name] = expected
        for region, count in claim["uses"].items():
            if region in ("title", "subtitle"):
                found = regions[region].count(expected)
                values = [expected] * found
                if found != count:
                    raise ValueError(f"{relative} [{region}] field {claim['field']}: expected {count} × {expected!r}; "
                                     f"found it {found} time(s) in {regions[region]!r}")
                covered[region] += [expected] * count
            else:
                values = observed.pop((name, region), [])
                if len(values) != count or any(text != expected for text in values):
                    raise ValueError(f"{relative} [{region}] field {claim['field']}: "
                                     f"expected {count} × {expected!r}; observed {values!r}")
            if count:
                coverage["records"].append({
                    "article": relative, "region": region, "claim": name, "type": claim["type"],
                    "field": claim["field"], "value": fields["value"], "denominator_field": claim.get("denominator"),
                    "denominator": fields["denominator"], "unit": claim.get("unit"), "expected": expected,
                    "observed": values})
    if observed:
        raise ValueError(f"{relative}: unexpected marker locations: {sorted(observed)}")
    # Tables: named tables are compared cell by cell; a bound article binds or declares every table.
    seen = set()
    for table in pipe_tables(body):
        name = table["name"]
        where = f"{relative}:{table['line'] + raw.count(chr(10), 0, raw.index(body))}"
        if name is not None:
            prefix, separator, key = name.partition(":")
            if not separator or prefix != spec["prefix"]:
                raise ValueError(f"{where}: table attribute {name!r} does not use the prefix {spec['prefix']!r}")
            if key in seen:
                raise ValueError(f"{where}: table {key!r} is marked twice")
            seen.add(key)
            if key in spec.get("context_tables", []):
                continue
            if key not in spec.get("tables", {}):
                raise ValueError(f"{where}: table {key!r} is neither bound nor declared context in {claims_path}")
            try:
                header, rows = table_cells(table)
            except ValueError as error:
                raise ValueError(f"{where}: {error}") from error
            bound = spec["tables"][key]
            want_header = [expected_cell(cell, rendered) for cell in bound["header"]]
            want_rows = [[expected_cell(cell, rendered) for cell in row] for row in bound["rows"]]
            if header != want_header or rows != want_rows:
                raise ValueError(f"{where}: table {key!r} differs from its binding; expected "
                                 f"{[want_header, *want_rows]!r}; found {[header, *rows]!r}")
            coverage["tables"][key] = {"header": want_header, "rows": want_rows}
        elif any("data-result" in row for row in table["rows"]):
            coverage["marker_tables"] += 1
        elif status == "bound":
            raise ValueError(f"{where}: every table in a bound article needs "
                             f"{{: data-result-table=\"{spec['prefix']}:name\"}} naming a bound or context table, "
                             "or result markers in its cells")
    for key in [*spec.get("tables", {}), *spec.get("context_tables", [])]:
        if key not in seen:
            raise ValueError(f"{relative}: table {key!r} of {claims_path} is not marked in the article")
    if status == "bound":
        for tag in FIGURE.findall(body):
            figure = FIGURE_ATTRIBUTE.search(tag)
            name = figure.group(2) if figure else None
            if name != "illustration" and name not in spec.get("figures", {}):
                raise ValueError(f"{relative}: every figure in a bound article needs data-result-figure naming a "
                                 "figure with a bound data table, or \"illustration\"")
        context = spec.get("context_numerals", {})
        excerpt_text = re.sub(r"<[^>]+>", " ", MARKER_SPAN.sub(" ", regions["excerpt"]))
        for region, text, inside in (("title", regions["title"], covered["title"]),
                                     ("subtitle", regions["subtitle"], covered["subtitle"]),
                                     ("excerpt", excerpt_text, [])):
            unexplained, unused = headline_leftovers(text, inside, context.get(region, []))
            if unexplained:
                raise ValueError(f"{relative} [{region}]: unbound number(s) {unexplained}; bind them as claims or "
                                 f"list them in context_numerals.{region} with a reason")
            if unused:
                raise ValueError(f"{relative} [{region}]: context_numerals.{region} lists {unused}, "
                                 "which the region does not contain")
    return coverage


def input_files(root, studies):
    paths = set()
    for study in studies:
        folder = root / "methodology" / study
        for file in folder.rglob("*"):
            if file.is_file() and "__pycache__" not in file.parts:
                paths.add(file.relative_to(root).as_posix())
        spec = folder / "claims.json"
        claims = json.loads(spec.read_text()) if spec.exists() else {}
        slug = claims.get("article_slug")
        if slug:  # null for a no_article study
            paths.add(article_path(root, slug).relative_to(root).as_posix())
        # A figure's committed asset (claims.json figures.<name>.asset) is an input, so the receipt pins its digest
        # and an edition records it. The schema already refuses absolute paths and '..' segments.
        for name, figure in sorted((claims.get("figures") or {}).items()):
            asset = figure.get("asset")
            if asset is None:
                continue
            # Under images/experiments/, which routes to science (ci_lanes S03) and which check_archive_ledger.py
            # materialises; and spelled once, so the receipt key is the path git and the package use.
            if (not asset.startswith("images/experiments/") or PurePosixPath(asset).as_posix() != asset
                    or ".." in PurePosixPath(asset).parts):
                raise ValueError(f"methodology/{study}/claims.json: figure {name!r} asset {asset!r} must be a "
                                 "normalised path under images/experiments/")
            if not (root / asset).is_file():
                raise ValueError(f"methodology/{study}/claims.json: figure {name!r} declares asset {asset!r}, "
                                 "which is not a committed file")
            paths.add(asset)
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
