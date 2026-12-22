"""Check that the numbers a reader sees on rendered study pages and feeds equal the verified result (#124, A4).

  stage --out DIR       In a disposable checkout: move every registered study draft to _posts/ with its
                        embargo lifted, and write DIR/override.yml and DIR/expected.json (from verify_article).
  check SITE --expected DIR/expected.json
                        Compare the built SITE with the staged expectations (pull-request mode).
  check SITE --published
                        Compare a production _site with the receipt pinned by each released edition
                        (_data/research_editions.json); real clock, sealed pages accepted.
  --self-test           Run the unit tests in scripts/test_experiment_rendering.py.

Standard library only. The source checker (experiment_evidence.verify_article) decides what the article
must say; this script decides whether the built pages, feeds and search index show exactly that.
"""

import argparse
from collections import Counter
from decimal import Decimal
import html
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[1]
FEED_SLICE = 30
ATOM = "{http://www.w3.org/2005/Atom}"

# -I excludes the script directory from sys.path, as in run_experiments.py.
_spec = importlib.util.spec_from_file_location("experiment_evidence", ROOT / "scripts/experiment_evidence.py")
evidence = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evidence)


def studies(root):
    """The STUDIES tuple of run_experiments.py, read without executing it."""
    source = (root / "scripts/run_experiments.py").read_text(encoding="utf-8")
    block = re.search(r"^STUDIES = \((.*?)^\)", source, re.MULTILINE | re.DOTALL)
    if not block:
        raise ValueError("scripts/run_experiments.py: STUDIES tuple not found")
    return tuple(re.findall(r'"([^"]+)"', block.group(1)))


# ---------------------------------------------------------------------------------------------------------
# Expectations


def expectation(spec, coverage, title, subtitle):
    """What a rendered study page must show, from the source checker's coverage record."""
    regions = {region: Counter() for region in evidence.REGIONS}
    for record in coverage["records"]:
        # One record per claim and region; a claim used twice in the body has two observed copies.
        regions[record["region"]][(record["claim"], record["expected"])] += max(1, len(record.get("observed") or []))
    return {
        "study": coverage["study"], "slug": spec["article_slug"], "status": coverage["status"],
        "prefix": spec["prefix"], "title": title, "subtitle": subtitle,
        "records": {region: [[claim, text, count] for (claim, text), count in sorted(counts.items())]
                    for region, counts in regions.items()},
        "tables": coverage["tables"], "context_tables": sorted(spec.get("context_tables", [])),
        "figures": spec.get("figures", {}),
    }


def stage(root, out):
    """Move study drafts to _posts/ in this (disposable) checkout and write the expectations."""
    out.mkdir(parents=True, exist_ok=True)
    expected = []
    for study in studies(root):
        spec = evidence.load_claims(root, study)
        if spec["status"] == "no_article":
            continue
        result = json.loads((root / "methodology" / study / "result.json").read_text(encoding="utf-8"),
                            parse_float=Decimal)
        coverage = evidence.verify_article(root, study, result)
        if coverage["location"] == "draft":
            draft = root / "_drafts" / f"{spec['article_slug']}.md"
            raw = draft.read_text(encoding="utf-8")
            front, _ = evidence.front_matter(raw)
            date = str(front.get("date", "")).split(" ")[0]
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
                raise ValueError(f"{draft.relative_to(root)}: staging needs a front-matter date")
            post = root / "_posts" / f"{date}-{spec['article_slug']}.md"
            post.write_text(lift_embargo(raw), encoding="utf-8")
            draft.unlink()
        else:
            post = next((root / "_posts").glob(f"*-{spec['article_slug']}.md"))
            post.write_text(lift_embargo(post.read_text(encoding="utf-8")), encoding="utf-8")
        front, _ = evidence.front_matter(post.read_text(encoding="utf-8"))
        expected.append(expectation(spec, coverage, front.get("title", ""), front.get("subtitle")))
    (out / "expected.json").write_text(json.dumps({"mode": "staged", "articles": expected}, indent=2,
                                                  ensure_ascii=False) + "\n", encoding="utf-8")
    # Staged posts are dated today or earlier, but `future` keeps a date in the build's future renderable.
    (out / "override.yml").write_text("future: true\n", encoding="utf-8")
    return expected


def lift_embargo(raw):
    """Drop embargo gates from one staged article's front matter (the PR build renders every study)."""
    head, separator, body = raw.partition("\n---\n")
    head = "\n".join(line for line in head.split("\n") if not re.match(r"embargo_(until|block):", line))
    return head + separator + body


def published_expectations(root):
    """Expectations for released editions, from each edition's pinned evidence package.

    _data/research_editions.json maps a study to {"package": "methodology/evidence/<commit>"}. The package's
    receipt gives the verified records and tables, and its archived inputs give the claims.json they used.
    The release tools of #125 and #127 write this file; until then no edition is released. An entry whose
    status is not "released" (a rehearsal, a candidate) expects nothing, as in edition_gate.released_editions;
    an entry without a status counts as released.
    """
    index_path = root / "_data/research_editions.json"
    editions = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    expected = []
    for study, edition in sorted(editions.items()):
        if edition.get("status", "released") != "released":
            continue
        package = root / edition["package"].lstrip("/")
        receipt = json.loads((package / "receipt.json").read_text(encoding="utf-8"))
        entry = next(item for item in receipt["results"] if item["study"] == study)
        spec = json.loads((package / "inputs/methodology" / study / "claims.json").read_text(encoding="utf-8"))
        coverage = {**entry["claims"], "study": study, "records": entry["verified_article_values"]}
        expected.append(expectation(spec, coverage, None, None))
    return expected


# ---------------------------------------------------------------------------------------------------------
# A small, forgiving HTML tree (standard library only)

VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.children, self.parent = tag, dict(attrs), [], parent

    def text(self):
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)

    def iter(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.iter()

    def classes(self):
        return (self.attrs.get("class") or "").split()


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {}, None)
        self.current = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


def parse_html(text):
    builder = _TreeBuilder()
    builder.feed(text)
    builder.close()
    return builder.root


def norm(text):
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def strip_tags(text):
    return norm(parse_html(text or "").text())


def markers(tree):
    """Multiset of (data-result reference, displayed text) in a fragment."""
    return Counter((node.attrs["data-result"], norm(node.text())) for node in tree.iter() if "data-result" in node.attrs)


def table_matrix(table):
    """Header and body rows of a rendered table, as normalized cell text."""
    header, rows = [], []
    for row in (node for node in table.iter() if node.tag == "tr"):
        cells = [norm(cell.text()) for cell in row.children if isinstance(cell, Node) and cell.tag in ("th", "td")]
        in_head = any(ancestor.tag == "thead" for ancestor in _ancestors(row))
        if in_head and not header:
            header = cells
        else:
            rows.append(cells)
    return {"header": header, "rows": rows}


def _ancestors(node):
    node = node.parent
    while node is not None:
        yield node
        node = node.parent


# ---------------------------------------------------------------------------------------------------------
# Checks


class Report:
    def __init__(self):
        self.failures, self.notes = [], []

    def fail(self, where, message):
        self.failures.append(f"{where}: {message}")

    def note(self, where, message):
        self.notes.append(f"{where}: {message}")


def expected_markers(article):
    return Counter({(f"{article['prefix']}:{claim}", text): count for claim, text, count in article["records"]["body"]})


def check_fragment(report, where, fragment, article, figures=True):
    """Body markers, bound tables and figures of one rendered copy of the article body."""
    if article["status"] == "legacy_unbound":
        return
    found = markers(fragment)
    expected = expected_markers(article)
    if found != expected:
        missing, extra = expected - found, found - expected
        report.fail(where, "result markers differ from the verified source"
                    + (f"; missing {sorted(missing.elements())}" if missing else "")
                    + (f"; unexpected {sorted(extra.elements())}" if extra else ""))
    seen = Counter()
    for table in (node for node in fragment.iter() if node.tag == "table" and "data-result-table" in node.attrs):
        prefix, _, name = table.attrs["data-result-table"].partition(":")
        if prefix != article["prefix"]:
            report.fail(where, f"table {table.attrs['data-result-table']!r} uses another study's prefix")
            continue
        seen[name] += 1
        if name in article["context_tables"]:
            continue
        if name not in article["tables"]:
            report.fail(where, f"table {name!r} is not a bound or context table")
            continue
        rendered, bound = table_matrix(table), article["tables"][name]
        if rendered != {"header": bound["header"], "rows": bound["rows"]}:
            report.fail(where, f"table {name!r} differs from the verified cells: rendered {rendered}, expected {bound}")
    for name in article["tables"]:
        if seen[name] != 1:
            report.fail(where, f"bound table {name!r} rendered {seen[name]} time(s), expected once")
    if figures and article["status"] == "bound":
        ids = {node.attrs["id"]: node for node in fragment.iter() if "id" in node.attrs}
        for figure in (node for node in fragment.iter() if node.tag == "figure"):
            name = figure.attrs.get("data-result-figure")
            if name is None:
                report.fail(where, "a body figure has no data-result-figure (name a bound figure or 'illustration')")
            elif name == "illustration":
                continue
            elif name not in article["figures"]:
                report.fail(where, f"figure {name!r} is not declared in claims.json")
            else:
                target = f"{article['prefix']}:{article['figures'][name]['data_table']}"
                scopes = [figure] + [ids[i] for i in figure.attrs.get("aria-describedby", "").split() if i in ids]
                if not any(node.tag == "table" and node.attrs.get("data-result-table") == target
                           for scope in scopes for node in scope.iter()):
                    report.fail(where, f"figure {name!r} neither contains nor names its data table {target!r}")


def check_unnamed_tables(report, where, body, article):
    """Every table readers see in a bound article is named, or shows its numbers only inside result markers.

    The source checker reads tables as lines that start with a pipe. kramdown also renders a table with no
    leading pipes or inside a blockquote, and passes HTML tables through, so only the built page shows them all.
    """
    if article["status"] != "bound":
        return
    for table in (node for node in body.iter() if node.tag == "table" and "data-result-table" not in node.attrs):
        label = repr(norm(table.text())[:80])
        if not markers(table):
            report.fail(where, f"table {label} is neither bound nor declared context (no data-result-table)")
            continue
        loose = evidence.numeral_tokens(norm(unmarked_text(table)))
        if loose:
            report.fail(where, f"table {label} shows number(s) {loose} outside its result markers")


def unmarked_text(node):
    """Text of a fragment outside its result markers, with a space between nodes so cells stay apart."""
    return " ".join(child if isinstance(child, str) else unmarked_text(child) for child in node.children
                    if isinstance(child, str) or "data-result" not in child.attrs)


def contains_claims(report, where, text, records, region):
    for claim, expected, count in records:
        if text.count(expected) < count:
            report.fail(where, f"{region} claim {claim!r} shows {expected!r} {text.count(expected)} time(s), expected {count}")


def page_path(site, slug):
    for candidate in (site / "feed" / f"{slug}.html", site / "feed" / slug / "index.html"):
        if candidate.exists():
            return candidate
    return None


def check_page(report, site, article, staged):
    """Check one article page; return what feeds must agree with, or None."""
    where = f"/feed/{article['slug']}"
    path = page_path(site, article["slug"])
    if path is None:
        report.fail(where, "page was not built")
        return None
    tree = parse_html(path.read_text(encoding="utf-8"))
    nodes = list(tree.iter())
    article_node = next((n for n in nodes if n.tag == "article" and "article" in n.classes()), None)
    if article_node is None:
        report.fail(where, "no <article class=\"article\"> element")
        return None
    if "article--embargoed" in article_node.classes():
        if staged:
            report.fail(where, "page is sealed in the staged build; every embargo should have been lifted")
        else:
            report.note(where, "sealed: values not shown yet")
        return None
    first = lambda test: next((n for n in nodes if test(n)), None)
    h1 = first(lambda n: n.tag == "h1" and "article__title" in n.classes())
    title = norm(h1.text()) if h1 else ""
    if h1 is None:
        report.fail(where, "no h1.article__title")
    if staged and title != norm(article["title"]):
        report.fail(where, f"headline {title!r} differs from the source title {norm(article['title'])!r}")
    head_title = first(lambda n: n.tag == "title")
    if head_title is None or not norm(head_title.text()).startswith(title + " · "):
        report.fail(where, f"<title> does not start with the headline {title!r}")
    deck_node = first(lambda n: n.tag == "p" and "article__deck" in n.classes())
    deck = norm(deck_node.text()) if deck_node else None
    if staged and article["subtitle"] and deck != norm(article["subtitle"]):
        report.fail(where, f"deck {deck!r} differs from the source subtitle")
    meta = first(lambda n: n.tag == "meta" and n.attrs.get("name") == "description")
    description = norm(meta.attrs.get("content")) if meta else ""
    if article["status"] != "legacy_unbound":
        contains_claims(report, where + " h1", title, article["records"]["title"], "title")
        contains_claims(report, where + " <title>", norm(head_title.text()) if head_title else "",
                        article["records"]["title"], "title")
        contains_claims(report, where + " deck", deck or "", article["records"]["subtitle"], "subtitle")
        contains_claims(report, where + " meta description", description, article["records"]["excerpt"], "excerpt")
        for script in (n for n in nodes if n.tag == "script" and n.attrs.get("type") == "application/ld+json"):
            try:
                data = json.loads(script.text())
            except json.JSONDecodeError:
                report.fail(where, "JSON-LD does not parse")
                continue
            if isinstance(data, dict) and data.get("@type") in ("Article", "BlogPosting", "NewsArticle"):
                contains_claims(report, where + " JSON-LD", norm(data.get("description")),
                                article["records"]["excerpt"], "excerpt")
                if norm(data.get("headline")) != title:
                    report.fail(where, "JSON-LD headline differs from the page headline")
    body = first(lambda n: n.attrs.get("id") == "article-text")
    if body is None:
        report.fail(where, "no #article-text body")
        return None
    check_fragment(report, where + " body", body, article)
    if staged:  # a released edition is held to its package, not to a rule added after its approval
        check_unnamed_tables(report, where + " body", body, article)
    published = first(lambda n: n.tag == "meta" and n.attrs.get("property") == "article:published_time")
    return {"title": title, "deck": deck, "description": description, "markers": markers(body),
            "date": published.attrs.get("content", "")[:10] if published else article.get("date")}


def feed_entries(site):
    """Yield (feed path, entries) for every Atom, RSS and JSON feed in the site."""
    for path in sorted(site.rglob("*.xml")):
        try:
            root = ElementTree.parse(path).getroot()
        except ElementTree.ParseError:
            continue
        if root.tag == f"{ATOM}feed":
            entries = []
            for entry in root.findall(f"{ATOM}entry"):
                link = next((l.get("href") for l in entry.findall(f"{ATOM}link") if l.get("rel", "alternate") == "alternate"), "")
                entries.append({"url": link, "title": entry.findtext(f"{ATOM}title"), "summary": entry.findtext(f"{ATOM}summary"),
                                "content": entry.findtext(f"{ATOM}content"),
                                "date": (entry.findtext(f"{ATOM}published") or "")[:10]})
            yield path, entries
        elif root.tag == "rss":
            entries = [{"url": item.findtext("link"), "title": item.findtext("title"), "summary": item.findtext("description"),
                        "content": item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded"), "date": None}
                       for item in root.iter("item")]
            yield path, entries
    for path in sorted(site.rglob("*.json")):
        if path.name != "feed.json":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        yield path, [{"url": item.get("url"), "title": item.get("title"), "summary": item.get("summary"),
                      "content": item.get("content_html"), "date": (item.get("date_published") or "")[:10]}
                     for item in data.get("items", [])]


MAIN_FEEDS = ("feed.xml", "atom.xml", "feed.json")


def check_feeds(report, site, site_url, pages):
    """Every feed entry of a checked article agrees with its page; the main feeds list every recent article."""
    present = {slug: set() for slug in pages}
    for path, entries in feed_entries(site):
        relative = path.relative_to(site).as_posix()
        for entry in entries:
            slug = (entry["url"] or "").removeprefix(site_url).removeprefix("/feed/")
            if slug not in pages or entry["url"] != f"{site_url}/feed/{slug}":
                continue
            page, article = pages[slug]
            where = f"{relative} entry /feed/{slug}"
            present[slug].add(relative)
            if norm(entry["title"]) != page["title"]:
                report.fail(where, f"title {norm(entry['title'])!r} differs from the page headline {page['title']!r}")
            summary = norm(entry["summary"])
            if entry["summary"] is not None and summary not in {page["deck"], page["description"]}:
                report.fail(where, f"summary {summary!r} is neither the page deck nor its description")
            if entry["content"] is None:
                report.fail(where, "no content")
                continue
            fragment = parse_html(entry["content"])
            if article["status"] != "legacy_unbound" and markers(fragment) != page["markers"]:
                report.fail(where, "content markers differ from the page")
            check_fragment(report, where, fragment, article)
    for name in MAIN_FEEDS:
        path = site / name
        if not path.exists():
            report.fail(name, "feed was not built")
            continue
        entries = next(entries for feed, entries in feed_entries(site) if feed == path)
        dates = sorted(e["date"] for e in entries if e["date"])
        for slug, (page, _) in pages.items():
            if name in present[slug]:
                continue
            full = len(entries) >= FEED_SLICE
            if full and page["date"] and dates and page["date"] < dates[0]:
                report.note(f"{name} /feed/{slug}", "absent: aged out of the 30-entry feed")
            else:
                report.fail(f"{name} /feed/{slug}", "recent article is absent from the feed")


def check_search(report, site, pages):
    path = site / "search.json"
    if not path.exists():
        report.fail("search.json", "not built")
        return
    entries = {entry.get("url"): entry for entry in json.loads(path.read_text(encoding="utf-8"))}
    for slug, (page, _) in pages.items():
        where = f"search.json /feed/{slug}"
        entry = entries.get(f"/feed/{slug}")
        if entry is None:
            report.fail(where, "article is absent from the search index")
            continue
        if norm(entry.get("title")) != page["title"]:
            report.fail(where, "title differs from the page headline")
        excerpt = norm(entry.get("excerpt")).rstrip(".…").rstrip()
        if excerpt and not page["description"].startswith(excerpt.rstrip(".…")):
            report.fail(where, f"excerpt {excerpt!r} is not the start of the page description")


def site_url(root):
    match = re.search(r'^url:\s*"?([^"\s]+)"?', (root / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE)
    return match.group(1).rstrip("/") if match else ""


def check(site, articles, staged, root=ROOT):
    report, pages = Report(), {}
    for article in articles:
        page = check_page(report, site, article, staged)
        if page is not None:
            pages[article["slug"]] = (page, article)
            if article["status"] == "legacy_unbound":
                report.note(f"/feed/{article['slug']}", "legacy_unbound: built and listed; no values to compare")
    check_feeds(report, site, site_url(root), pages)
    check_search(report, site, pages)
    return report


def published_report(root, site):
    articles = published_expectations(root)
    released = {article["slug"] for article in articles}
    report = check(site, articles, staged=False, root=root)
    for study in studies(root):
        if study not in released and page_path(site, study) is not None:
            report.note(f"/feed/{study}", "no_released_edition")
    return report


def summary_markdown(report, articles):
    lines = ["### Rendered claims", "", "| Article | Status | Body markers | Bound tables |", "| --- | --- | --- | --- |"]
    for article in articles:
        lines.append(f"| `{article['slug']}` | {article['status']} | {sum(c for _, _, c in article['records']['body'])} | "
                     f"{len(article['tables'])} |")
    lines += ["", f"Failures: {len(report.failures)}", ""]
    lines += [f"- ❌ {line}" for line in report.failures] + [f"- {line}" for line in report.notes]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", nargs="?", choices=("stage", "check"))
    parser.add_argument("site", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, help="stage: where to write override.yml and expected.json")
    parser.add_argument("--expected", type=Path, help="check: expected.json written by stage")
    parser.add_argument("--published", action="store_true", help="check: compare released editions in a production _site")
    parser.add_argument("--summary", type=Path, help="check: append a Markdown report here (e.g. $GITHUB_STEP_SUMMARY)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        import unittest
        suite = unittest.defaultTestLoader.discover(str(ROOT / "scripts"), pattern="test_experiment_rendering.py")
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if args.mode == "stage":
        if not args.out:
            parser.error("stage needs --out")
        articles = stage(ROOT, args.out.resolve())
        print(f"Staged {len(articles)} study articles; expectations in {args.out / 'expected.json'}")
        return 0
    if args.mode != "check" or not args.site or args.published == bool(args.expected):
        parser.error("use: check SITE --expected FILE, or check SITE --published")
    if args.published:
        articles = published_expectations(ROOT)
        report = published_report(ROOT, args.site)
    else:
        articles = json.loads(args.expected.read_text(encoding="utf-8"))["articles"]
        report = check(args.site, articles, staged=True)
    text = summary_markdown(report, articles)
    print(text)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as handle:
            handle.write(text)
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
