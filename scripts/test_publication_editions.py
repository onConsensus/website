"""Release invariants for the numbered publication."""
import copy
import json
import subprocess
import unittest
from unittest.mock import patch

import publication_editions as editions


class PublicationEditions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    def setUp(self):
        self.entry = {"number": 12, "commit": self.commit, "articles": [{"slug": "first", "title": "First"}]}
        self.following = dict(self.entry, number=13)
        self.posts = patch("publication_editions.snapshot_posts", return_value={"first": ("First", False)})
        self.snapshot = self.posts.start()
        self.addCleanup(self.posts.stop)
        self.tag = "edition-12"
        self.repository = "onConsensus/website"
        self.release = {"tag_name": self.tag, "name": "On Consensus — Edition 12",
                        "body": editions.release_notes(self.entry["articles"]), "draft": False, "prerelease": False}

    def test_new_and_appended_records(self):
        editions.validate([self.entry], [])
        editions.validate([self.entry, self.following], [self.entry])

    def test_invalid_manifest(self):
        for change in ({"number": 13}, {"number": 12.0}, {"articles": []},
                       {"articles": self.entry["articles"] * 2}, {"commit": "not-a-commit"},
                       {"articles": [{"title": "Bad\nheading", "slug": "bad"}]},
                       {"articles": [{"title": "External", "slug": "//elsewhere"}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                editions.validate([dict(self.entry, **change)], [])

    def test_cannot_edit_history_or_reference_unreachable_commit(self):
        for items in ([], [dict(self.entry, articles=[{"slug": "two", "title": "Two"}])]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                editions.validate(items, [self.entry])
        with patch("publication_editions.subprocess.run") as git:
            git.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, "outside HEAD"):
                editions.validate([self.entry], [])

    def test_pr_snapshot_ancestry_uses_the_base_and_rejects_pr_only_commit(self):
        base = "a" * 40
        with patch("publication_editions.subprocess.run") as git:
            git.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, "outside " + base):
                editions.validate([self.entry], [], head=base)
            git.assert_called_once_with(["git", "merge-base", "--is-ancestor", self.commit, base])

    def test_snapshot_checks_overrides_and_real_article_sources(self):
        blobs = {"1": b"---\ntitle: First\nslug: first\n---\nbody",
                 "2": b"---\ntitle: Other\n---\nbody",
                 "3": b"---\ntitle: Hidden\npublished: false\n---\nbody",
                 "4": b"---\ntitle: Held\nembargo_block: 999995\n---\nbody",
                 "5": b"---\ntitle: Scheduled\ndate: 2026-12-08T09:00:00Z\n---\nbody"}
        def git(*args):
            if args[1] == "show":
                return "2026-12-07T10:00:00+00:00"
            if args[1] == "ls-tree":
                return "".join(f"100644 blob {n}\t_posts/2026-12-01-{name}.md\0"
                               for n, name in [("1", "old-slug"), ("2", "other"), ("3", "hidden"),
                                               ("4", "held"), ("5", "scheduled")])
            return blobs[args[-1]].decode()
        self.posts.stop()
        editions.snapshot_posts.cache_clear()
        editions.post_metadata.cache_clear()
        self.addCleanup(editions.post_metadata.cache_clear)
        self.addCleanup(editions.snapshot_posts.cache_clear)
        with patch("publication_editions.run", side_effect=git):
            self.assertEqual(editions.snapshot_posts(self.commit),
                             {"first": ("First", False), "other": ("Other", False),
                              "held": ("Held", True), "scheduled": ("Scheduled", True)})
            with self.assertRaisesRegex(ValueError, "no matching post"):
                editions.validate([dict(self.entry, articles=[{"title": "Missing", "slug": "old-slug"}])], [])

    def test_missing_gated_release_needs_evidence_it_is_public(self):
        self.snapshot.return_value = {"first": ("First", True)}
        with self.simulate(), patch("publication_editions.public_articles", return_value=set()), self.assertRaisesRegex(ValueError, "Publication gates"):
            editions.publish([self.entry], self.repository)
        self.assertEqual(self.writes, [])
        with self.simulate(), patch("publication_editions.public_articles", return_value={"/feed/first"}) as index:
            editions.publish([self.entry], self.repository)
            editions.publish([self.entry], self.repository)
            index.assert_called_once()

    def test_canonical_notes(self):
        articles = [{"title": "Read [this]", "slug": "read-this"}, {"title": "Second", "slug": "second"}]
        self.assertEqual(editions.release_notes(articles), "This edition contains 2 articles from On Consensus.\n\n"
                         "- [Read \\[this\\]](https://onconsensus.com/feed/read-this)\n"
                         "- [Second](https://onconsensus.com/feed/second)\n\n"
                         "[Browse the publication](https://onconsensus.com/)")

    def simulate(self, tags=(), releases=(), fail_create=False):
        self.tags = {r["name"]: r["commit"]["sha"] for r in tags}
        self.releases = {r["tag_name"]: copy.deepcopy(r) for r in releases}
        self.writes = []

        def gh(*args):
            cmd = list(args)
            self.assertEqual(cmd[0], "gh")
            if len(cmd) == 3 and cmd[1] == "api":
                path = cmd[2].split(self.repository + "/")[1]
                if path.startswith("tags?"):
                    return json.dumps([{"name": k, "commit": {"sha": v}} for k, v in self.tags.items()])
                if path.startswith("releases?"):
                    return json.dumps(list(self.releases.values()))
                if path.startswith("releases/tags/"):
                    return json.dumps(self.releases[path.split("/")[-1]])
            self.writes.append(cmd)
            if cmd[1:4] == ["api", "--method", "POST"]:
                tag = cmd[-3].split("/")[-1]
                self.assertNotIn(tag, self.tags)
                self.tags[tag] = cmd[-1].removeprefix("sha=")
            elif cmd[1:3] == ["release", "create"]:
                if fail_create:
                    raise RuntimeError("temporary error")
                tag = cmd[3]
                self.assertIn(tag, self.tags)
                self.assertIn("--verify-tag", cmd)
                self.releases[tag] = {"tag_name": tag, "name": cmd[cmd.index("--title") + 1],
                                      "body": cmd[cmd.index("--notes") + 1], "draft": False, "prerelease": False}
            else:
                self.fail(f"Unexpected command {cmd}")
            return ""
        return patch("publication_editions.run", side_effect=gh)

    def test_publish_then_verify_and_ignore_other_releases(self):
        unrelated = dict(self.release, tag_name="edition/experiment/v1.0", name="Research")
        with self.simulate(releases=[unrelated]):
            editions.publish([self.entry, self.following], self.repository)
            self.assertEqual(len(self.writes), 4)
            self.assertIn("--latest=false", self.writes[1])
            self.assertIn("--latest=true", self.writes[3])
            self.writes.clear()
            editions.publish([self.entry, self.following], self.repository)
            self.assertEqual(self.writes, [])
            self.assertEqual(self.releases[unrelated["tag_name"]], unrelated)

    def test_existing_conflict_is_detected_before_creating_missing_editions(self):
        tag = {"name": "edition-13", "commit": {"sha": self.commit}}
        for release in [dict(self.release, tag_name="edition-13"),
                        dict(self.release, tag_name="edition-13", name="On Consensus — Edition 13", draft=True)]:
            with self.simulate([tag], [release]), self.assertRaisesRegex(ValueError, "conflicting release metadata"):
                editions.publish([self.entry, self.following], self.repository)
            self.assertEqual(self.writes, [])
        with self.simulate([dict(tag, commit={"sha": "1" * 40})]), self.assertRaisesRegex(ValueError, "refusing to move"):
            editions.publish([self.entry, self.following], self.repository)
        self.assertEqual(self.writes, [])

    def test_retry_after_tag_creation_and_skip_browser_line_endings(self):
        with self.simulate(fail_create=True), self.assertRaises(RuntimeError):
            editions.publish([self.entry], self.repository)
        self.assertEqual(self.tags, {self.tag: self.commit})
        tag = {"name": self.tag, "commit": {"sha": self.commit}}
        with self.simulate(tags=[tag]):
            editions.publish([self.entry], self.repository)
            self.assertEqual(len(self.writes), 1)
            self.releases[self.tag]["body"] = self.release["body"].replace("\n", "\r\n") + "\r\n"
            self.writes.clear()
            editions.publish([self.entry], self.repository)
            self.assertEqual(self.writes, [])
