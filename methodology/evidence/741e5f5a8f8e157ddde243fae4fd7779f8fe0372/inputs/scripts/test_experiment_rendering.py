"""Tests for the rendered-claims checker (#124, A4), on small hand-built _site trees."""

import copy
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_experiment_rendering", ROOT / "scripts/check_experiment_rendering.py")
rendering = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rendering)

URL = "https://example.org"
SLUG = "experiment-example"
ARTICLE = {
    "study": SLUG, "slug": SLUG, "status": "bound", "prefix": "ex",
    "title": "Retiring Early Held in 2 of 5 maintenance cases", "subtitle": "A seven-node model.",
    "records": {"title": [["ready-title", "2 of 5 maintenance cases", 1]], "subtitle": [],
                "excerpt": [["ready", "2 of 5 maintenance cases", 1]], "body": [["ready", "2 of 5 maintenance cases", 1]]},
    "tables": {"cases": {"header": ["Case", "Verdict"], "rows": [["C", "Pending"], ["F", "Joint majority"]]}},
    "context_tables": [], "figures": {}, "date": "2026-12-06",
}
BODY = ('<p>It held in <span data-result="ex:ready">2 of 5 maintenance cases</span>.</p>\n'
        '<div class="table-scroll"><table data-result-table="ex:cases"><thead><tr><th>Case</th><th>Verdict</th></tr></thead>'
        '<tbody><tr><td>C</td><td>Pending</td></tr><tr><td>F</td><td>Joint majority</td></tr></tbody></table></div>')
DESCRIPTION = "It held in 2 of 5 maintenance cases."


def page(title=ARTICLE["title"], deck=ARTICLE["subtitle"], body=BODY, description=DESCRIPTION, sealed=False, head_title=None):
    ld = json.dumps({"@type": "BlogPosting", "headline": title, "description": description})
    return f"""<!DOCTYPE html><html><head><title>{head_title or title} · Example</title>
<meta name="description" content="{description}"><meta property="article:published_time" content="2026-12-06T00:00:00+00:00">
<script type="application/ld+json">{ld}</script></head><body>
<article class="article{' article--embargoed' if sealed else ''}"><h1 class="article__title">{title}</h1>
<p class="article__deck">{deck}</p><div class="article__body" id="article-text">{body}</div></article></body></html>"""


def atom(entries):
    items = "".join(f"""<entry><title type="text">{title}</title><link rel="alternate" type="text/html" href="{URL}/feed/{slug}"/>
<published>{date}T00:00:00+00:00</published><summary type="text">{summary}</summary>
<content type="html"><![CDATA[{content}]]></content></entry>""" for slug, title, summary, content, date in entries)
    return f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom">{items}</feed>'


def json_feed(entries):
    return json.dumps({"items": [{"url": f"{URL}/feed/{slug}", "title": title, "summary": summary, "content_html": content,
                                  "date_published": f"{date}T00:00:00+00:00"} for slug, title, summary, content, date in entries]})


class RenderedClaimsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "_config.yml").write_text(f'url: "{URL}"\n')
        self.site = self.root / "_site"
        self.article = copy.deepcopy(ARTICLE)
        self.write()

    def write(self, html=None, entry=None, feeds=("feed.xml", "atom.xml", "feed.json"), search=True, filler=0):
        (self.site / "feed").mkdir(parents=True, exist_ok=True)
        (self.site / "feed" / f"{SLUG}.html").write_text(html or page())
        entries = ([] if entry is False else [entry or (SLUG, ARTICLE["title"], ARTICLE["subtitle"], BODY, "2026-12-06")])
        entries += [(f"other-{i}", f"Other {i}", "", "<p>x</p>", "2026-12-10") for i in range(filler)]
        for name in ("feed.xml", "atom.xml", "feed.json"):
            path = self.site / name
            if name not in feeds:
                path.unlink(missing_ok=True)
                continue
            path.write_text(json_feed(entries) if name.endswith(".json") else atom(entries))
        search_entries = [{"url": f"/feed/{SLUG}", "title": ARTICLE["title"], "excerpt": "It held in 2 of 5"}] if search else []
        (self.site / "search.json").write_text(json.dumps(search_entries))

    def failures(self, staged=True):
        return rendering.check(self.site, [self.article], staged=staged, root=self.root).failures

    def assertFails(self, fragment, staged=True):
        failures = self.failures(staged)
        self.assertTrue(any(fragment in failure for failure in failures), failures)

    def test_matching_site_passes(self):
        self.assertEqual([], self.failures())

    def test_page_marker_text_differs(self):
        self.write(html=page(body=BODY.replace(">2 of 5 maintenance", ">3 of 5 maintenance")))
        self.assertFails("body: result markers differ from the verified source")

    def test_marker_missing_from_html(self):
        self.write(html=page(body=BODY.replace('<span data-result="ex:ready">2 of 5 maintenance cases</span>',
                                               "2 of 5 maintenance cases")))
        self.assertFails("missing [('ex:ready', '2 of 5 maintenance cases')]")

    def test_marker_with_another_prefix(self):
        self.write(html=page(body=BODY + '<p><span data-result="other:x">7</span></p>'))
        self.assertFails("unexpected [('other:x', '7')]")

    def test_feed_content_differs_from_page(self):
        changed = BODY.replace(">2 of 5 maintenance", ">3 of 5 maintenance")
        self.write(entry=(SLUG, ARTICLE["title"], ARTICLE["subtitle"], changed, "2026-12-06"))
        self.assertFails("feed.xml entry /feed/experiment-example: content markers differ from the page")
        self.assertFails("feed.json entry /feed/experiment-example: content markers differ from the page")

    def test_feed_summary_lacks_subtitle_claim(self):
        self.article["records"]["subtitle"] = [["size", "seven-node", 1]]
        self.write(entry=(SLUG, ARTICLE["title"], "A model.", BODY, "2026-12-06"))
        self.assertFails("summary 'A model.' is neither the page deck nor its description")

    def test_table_cell_or_column_differs_in_html_only(self):
        self.write(html=page(body=BODY.replace("<td>Pending</td>", "<td>Joint majority</td>")))
        self.assertFails("table 'cases' differs from the verified cells")
        swapped = BODY.replace("<th>Case</th><th>Verdict</th>", "<th>Verdict</th><th>Case</th>")
        self.write(html=page(body=swapped))
        self.assertFails("table 'cases' differs from the verified cells")

    def test_a_table_the_source_checker_cannot_see_fails(self):
        plain = '<table><tbody><tr><td>X</td><td>999</td></tr></tbody></table>'
        for extra in (plain, f'<blockquote>{plain}</blockquote>'):
            self.write(html=page(body=BODY + extra), entry=(SLUG, ARTICLE["title"], ARTICLE["subtitle"], BODY + extra, "2026-12-06"))
            self.assertFails("table 'X999' is neither bound nor declared context")
            self.assertEqual([], self.failures(staged=False))  # an approved edition is held to its package
        self.article["status"] = "partial"
        self.assertEqual([], self.failures())

    def test_a_marker_table_shows_no_number_outside_its_markers(self):
        marked = '<span data-result="ex:ready">2 of 5 maintenance cases</span>'
        self.article["records"]["body"][0][2] = 2
        for cell, passes in (("A", True), ("3 of 5", False)):
            body = BODY + f"<table><tbody><tr><td>{cell}</td><td>{marked}</td></tr></tbody></table>"
            self.write(html=page(body=body), entry=(SLUG, ARTICLE["title"], ARTICLE["subtitle"], body, "2026-12-06"))
            if passes:
                self.assertEqual([], self.failures())
            else:
                self.assertFails("shows number(s) ['3', '5'] outside its result markers")

    def test_head_title_differs(self):
        self.write(html=page(head_title="Retiring Early Held in 3 of 5 maintenance cases"))
        self.assertFails("<title> does not start with the headline")

    def test_headline_differs_from_source(self):
        self.write(html=page(title="Retiring Early Held in 3 of 5 maintenance cases"))
        self.assertFails("differs from the source title")
        self.assertFails("title claim 'ready-title'")

    def test_excerpt_claim_missing_from_description(self):
        self.write(html=page(description="It held in most cases."))
        self.assertFails("meta description: excerpt claim 'ready'")

    def test_recent_article_absent_from_feed(self):
        self.write(entry=False)
        self.assertFails("feed.xml /feed/experiment-example: recent article is absent from the feed")

    def test_article_aged_out_of_a_full_feed_is_reported(self):
        self.write(entry=False, filler=rendering.FEED_SLICE)
        report = rendering.check(self.site, [self.article], staged=True, root=self.root)
        self.assertEqual([], report.failures)
        self.assertIn("feed.xml /feed/experiment-example: absent: aged out of the 30-entry feed", report.notes)

    def test_sealed_page_fails_when_staged_and_is_noted_when_published(self):
        self.write(html=page(sealed=True))
        self.assertFails("page is sealed in the staged build")
        report = rendering.check(self.site, [self.article], staged=False, root=self.root)
        self.assertIn("/feed/experiment-example: sealed: values not shown yet", report.notes)

    def test_search_entry(self):
        self.write(search=False)
        self.assertFails("article is absent from the search index")

    def test_figures(self):
        self.write(html=page(body=BODY + '<figure><img src="a.svg" alt=""></figure>'))
        self.assertFails("a body figure has no data-result-figure")
        self.write(html=page(body=BODY + '<figure data-result-figure="illustration"><img src="a.svg" alt=""></figure>'))
        self.assertEqual([], [f for f in self.failures() if "figure" in f])
        self.article["figures"] = {"wraps": {"data_table": "cases"}}
        self.write(html=page(body='<p>It held in <span data-result="ex:ready">2 of 5 maintenance cases</span>.</p>'
                             '<figure data-result-figure="wraps" aria-describedby="t"><img src="a.svg" alt=""></figure>'
                             + BODY.split("</p>\n", 1)[1].replace("<table ", '<table id="t" ')))
        self.assertEqual([], [f for f in self.failures() if "figure" in f])
        self.write(html=page(body=BODY + '<figure data-result-figure="wraps"><img src="a.svg" alt=""></figure>'))
        self.assertFails("figure 'wraps' neither contains nor names its data table 'ex:cases'")

    def test_legacy_article_needs_only_a_page_and_feed_entries(self):
        self.article.update(status="legacy_unbound", tables={},
                            records={"title": [], "subtitle": [], "excerpt": [], "body": []})
        self.write(html=page(body="<p>153 losses.</p>"), entry=(SLUG, ARTICLE["title"], ARTICLE["subtitle"], "<p>153 losses.</p>", "2026-12-06"))
        self.assertEqual([], self.failures())
        (self.site / "feed" / f"{SLUG}.html").unlink()
        self.assertFails("page was not built")


class StageAndPublishedTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ("_drafts", "_posts", "methodology/schemas", "scripts", "methodology/experiment-example"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(ROOT / "methodology/schemas/claims.schema.json", self.root / "methodology/schemas")
        (self.root / "scripts/run_experiments.py").write_text('STUDIES = (\n    "experiment-example",\n)\n')
        self.claims = {"schema_version": 2, "study": SLUG, "article_slug": SLUG, "prefix": "ex", "status": "bound",
                       "primary": ["ready"], "claims": {"ready": {
                           "type": "ratio", "field": "ready", "denominator": "pairs", "unit": "maintenance cases",
                           "uses": {"excerpt": 1, "body": 1}, "domain": "five cases"}},
                       "context_numerals": {"title": [], "subtitle": [], "excerpt": []}}
        (self.root / "methodology" / SLUG / "claims.json").write_text(json.dumps(self.claims))
        (self.root / "methodology" / SLUG / "result.json").write_text(json.dumps({"ready": 2, "pairs": 5}))
        (self.root / "_drafts" / f"{SLUG}.md").write_text(
            '---\ntitle: "Retiring Early"\nslug: experiment-example\ndate: 2026-12-06 00:00:00 +0000\n'
            'excerpt: "It held in <span data-result=\'ex:ready\'>2 of 5 maintenance cases</span>."\n'
            'embargo_until: 2099-01-01T00:00:00Z\nembargo_block: 999999\ntags: [experiments]\n---\n'
            '\nIt held in <span data-result="ex:ready">2 of 5 maintenance cases</span>.\n')

    def test_stage_moves_draft_lifts_embargo_and_writes_expectations(self):
        out = self.root / "stage"
        articles = rendering.stage(self.root, out)
        self.assertFalse((self.root / "_drafts" / f"{SLUG}.md").exists())
        post = (self.root / "_posts" / f"2026-12-06-{SLUG}.md").read_text()
        self.assertNotIn("embargo_", post)
        self.assertIn('<span data-result="ex:ready">2 of 5 maintenance cases</span>', post)
        self.assertEqual("future: true\n", (out / "override.yml").read_text())
        expected = json.loads((out / "expected.json").read_text())["articles"]
        self.assertEqual(articles, expected)
        self.assertEqual([["ready", "2 of 5 maintenance cases", 1]], expected[0]["records"]["body"])

    def test_a_claim_used_twice_expects_two_markers(self):
        self.claims["claims"]["ready"]["uses"] = {"excerpt": 1, "body": 2}
        (self.root / "methodology" / SLUG / "claims.json").write_text(json.dumps(self.claims))
        draft = self.root / "_drafts" / f"{SLUG}.md"
        draft.write_text(draft.read_text() + 'Again: <span data-result="ex:ready">2 of 5 maintenance cases</span>.\n')
        articles = rendering.stage(self.root, self.root / "stage")
        self.assertEqual([["ready", "2 of 5 maintenance cases", 2]], articles[0]["records"]["body"])

    def test_stage_refuses_an_article_that_fails_the_source_check(self):
        draft = self.root / "_drafts" / f"{SLUG}.md"
        draft.write_text(draft.read_text().replace(">2 of 5", ">3 of 5"))
        with self.assertRaisesRegex(ValueError, "expected 1 × '2 of 5 maintenance cases'"):
            rendering.stage(self.root, self.root / "stage")

    def test_published_mode_reads_the_pinned_package(self):
        package = self.root / "methodology/evidence/abc"
        (package / "inputs/methodology" / SLUG).mkdir(parents=True)
        (package / "inputs/methodology" / SLUG / "claims.json").write_text(json.dumps(self.claims))
        record = {"region": "body", "claim": "ready", "expected": "2 of 5 maintenance cases"}
        (package / "receipt.json").write_text(json.dumps({"results": [{
            "study": SLUG, "verified_article_values": [record],
            "claims": {"status": "bound", "primary": ["ready"], "tables": {}, "context_tables": []}}]}))
        (self.root / "_data").mkdir()
        (self.root / "_data/research_editions.json").write_text(json.dumps({SLUG: {"package": "/methodology/evidence/abc"}}))
        (self.root / "_config.yml").write_text(f'url: "{URL}"\n')
        site = self.root / "_site"
        (site / "feed").mkdir(parents=True)
        body = '<p>It held in <span data-result="ex:ready">3 of 5 maintenance cases</span>.</p>'
        (site / "feed" / f"{SLUG}.html").write_text(page(title="Retiring Early", body=body))
        for name in ("feed.xml", "atom.xml"):
            (site / name).write_text(atom([(SLUG, "Retiring Early", ARTICLE["subtitle"], body, "2026-12-06")]))
        (site / "feed.json").write_text(json_feed([(SLUG, "Retiring Early", ARTICLE["subtitle"], body, "2026-12-06")]))
        (site / "search.json").write_text(json.dumps([{"url": f"/feed/{SLUG}", "title": "Retiring Early"}]))
        report = rendering.published_report(self.root, site)
        self.assertTrue(any("result markers differ from the verified source" in f for f in report.failures), report.failures)
        (site / "feed" / f"{SLUG}.html").write_text(page(title="Retiring Early", body=body.replace(">3 of", ">2 of")))
        failures = rendering.published_report(self.root, site).failures
        # The page now agrees; each of the three feeds still says 3 of 5, against the page and the receipt.
        self.assertEqual(6, len(failures), failures)
        self.assertTrue(all(f.split(" ")[0] in ("feed.xml", "atom.xml", "feed.json") for f in failures), failures)

    def published_site_without_the_page(self, status):
        """A production site where the edition's article page was never built (it is still a draft)."""
        package = self.root / "methodology/evidence/abc"
        (package / "inputs/methodology" / SLUG).mkdir(parents=True)
        (package / "inputs/methodology" / SLUG / "claims.json").write_text(json.dumps(self.claims))
        record = {"region": "body", "claim": "ready", "expected": "2 of 5 maintenance cases"}
        (package / "receipt.json").write_text(json.dumps({"results": [{
            "study": SLUG, "verified_article_values": [record],
            "claims": {"status": "bound", "primary": ["ready"], "tables": {}, "context_tables": []}}]}))
        (self.root / "_data").mkdir()
        entry = {"package": "/methodology/evidence/abc", "version": "1.0", "status": status}
        (self.root / "_data/research_editions.json").write_text(json.dumps({SLUG: entry}))
        (self.root / "_config.yml").write_text(f'url: "{URL}"\n')
        site = self.root / "_site"
        (site / "feed").mkdir(parents=True)
        for name in ("feed.xml", "atom.xml"):
            (site / name).write_text(atom([]))
        (site / "feed.json").write_text(json_feed([]))
        (site / "search.json").write_text("[]")
        return site

    def test_published_mode_skips_a_rehearsal_edition_whose_page_is_absent(self):
        # A rehearsal (or candidate) edition is never released, so its draft article has no page to check.
        for status in ("rehearsal", "candidate"):
            with self.subTest(status):
                self.setUp()  # a fresh temporary root for each status
                site = self.published_site_without_the_page(status)
                self.assertEqual([], rendering.published_expectations(self.root))
                report = rendering.published_report(self.root, site)
                self.assertEqual(([], []), (report.failures, report.notes))

    def test_published_mode_still_fails_a_released_edition_whose_page_is_absent(self):
        site = self.published_site_without_the_page("released")
        self.assertEqual([f"/feed/{SLUG}: page was not built"], rendering.published_report(self.root, site).failures)

    def test_published_mode_without_editions_reports_no_released_edition(self):
        (self.root / "_config.yml").write_text(f'url: "{URL}"\n')
        site = self.root / "_site"
        (site / "feed").mkdir(parents=True)
        (site / "feed" / f"{SLUG}.html").write_text(page())
        for name in ("feed.xml", "atom.xml"):
            (site / name).write_text(atom([]))
        (site / "feed.json").write_text(json_feed([]))
        (site / "search.json").write_text("[]")
        report = rendering.published_report(self.root, site)
        self.assertEqual(([], [f"/feed/{SLUG}: no_released_edition"]), (report.failures, report.notes))


if __name__ == "__main__":
    unittest.main()
