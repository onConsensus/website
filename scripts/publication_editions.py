"""Validate numbered newspaper editions and publish their GitHub Releases."""
import argparse
from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen


sys.path.insert(0, str(Path(__file__).resolve().parent))
from experiment_evidence import article_slug_of, front_matter  # noqa: E402


MANIFEST = "_data/publication_editions.json"


def run(*args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE).stdout


@lru_cache(maxsize=None)
def post_metadata(blob):
    front, _ = front_matter(run("git", "cat-file", "blob", blob))
    return front


@lru_cache(maxsize=None)
def snapshot_posts(commit):
    # Cache immutable blobs across editions so unchanged articles are read only once.
    records = run("git", "ls-tree", "-rz", "--full-tree", commit, "--", "_posts")
    snapshot_time = datetime.fromisoformat(run("git", "show", "-s", "--format=%cI", commit).strip())
    posts = {}
    for record in filter(None, records.split("\0")):
        metadata, path = record.split("\t", 1)
        path = Path(path)
        if path.suffix not in {".md", ".markdown", ".html"} or not re.match(r"^\d{4}-\d{2}-\d{2}-", path.name):
            continue
        front = post_metadata(metadata.split()[-1])
        if not front or str(front.get("published", "")).lower() == "false":
            continue
        slug = front.get("slug", article_slug_of(path))
        if not isinstance(slug, str):
            continue
        route = str(front.get("permalink", "/feed/:slug")).replace(":slug", slug).rstrip("/")
        match = re.fullmatch(r"/feed/([a-z0-9]+(?:-[a-z0-9]+)*)", route)
        if not match:
            continue
        public_slug = match[1]
        if public_slug in posts:
            raise ValueError(f"Duplicate article URL {route} in snapshot {commit}.")
        # Consult the served site's gates for embargoed or scheduled articles on publication.
        # The repository's fallback Bitcoin height is not the height used by the live site.
        try:
            date = datetime.fromisoformat(str(front.get("date", path.name[:10])))
            scheduled = (date if date.tzinfo else date.replace(tzinfo=timezone.utc)) > snapshot_time
        except ValueError:
            scheduled = True  # Defer Jekyll's other supported date formats to the served article index.
        gated = scheduled or bool(front.get("embargo_block") or front.get("embargo_until"))
        posts[public_slug] = (front.get("title"), gated)
    return posts


def validate(editions, previous, head="HEAD"):
    if not isinstance(editions, list) or not editions:
        raise ValueError("The publication manifest must be a nonempty array.")
    if editions[:len(previous)] != previous:
        raise ValueError("Published edition records are append-only.")
    for number, edition in enumerate(editions, start=12):
        if not isinstance(edition, dict) or set(edition) != {"number", "commit", "articles"}:
            raise ValueError(f"Invalid fields for edition {number}.")
        if type(edition["number"]) is not int or edition["number"] != number:
            raise ValueError(f"Expected edition {number} in consecutive order.")
        commit = edition["commit"]
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ValueError(f"Edition {number} needs a full commit SHA.")
        if subprocess.run(["git", "merge-base", "--is-ancestor", commit, head]).returncode != 0:
            raise ValueError(f"Edition {number} commit {commit} is missing or outside {head}.")
        if not isinstance(edition["articles"], list) or not edition["articles"]:
            raise ValueError(f"Edition {number} needs at least one article.")
        slugs = set()
        for article in edition["articles"]:
            if not isinstance(article, dict) or set(article) != {"title", "slug"}:
                raise ValueError(f"Invalid article fields in edition {number}.")
            title, slug = article["title"], article["slug"]
            if not isinstance(title, str) or not title or title != title.strip() or not title.isprintable():
                raise ValueError(f"Invalid article title in edition {number}.")
            if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in slugs:
                raise ValueError(f"Invalid or duplicate article slug {slug!r} in edition {number}.")
            slugs.add(slug)
        posts = snapshot_posts(commit)
        for article in edition["articles"]:
            slug = article["slug"]
            if slug not in posts or posts[slug][0] != article["title"]:
                raise ValueError(f"Edition {number}: no matching post title and URL for {slug!r} at {commit}.")


def release_notes(articles):
    count = len(articles)
    lines = [f"This edition contains {count} {'article' if count == 1 else 'articles'} from On Consensus.", ""]
    for article in articles:
        label = re.sub(r"([\\\[\]*_`<>])", r"\\\1", article["title"])
        lines.append(f"- [{label}](https://onconsensus.com/feed/{article['slug']})")
    return "\n".join([*lines, "", "[Browse the publication](https://onconsensus.com/)"])


def list_records(repository, resource):
    page = 1
    while True:
        records = json.loads(run("gh", "api", f"repos/{repository}/{resource}?per_page=100&page={page}"))
        yield from records
        if len(records) < 100:
            return
        page += 1


def check_release(record, title, notes):
    body = (record.get("body") or "").replace("\r\n", "\n").rstrip("\n")
    if record["name"] != title or body != notes or record["draft"] or record["prerelease"]:
        raise ValueError(f"{record['tag_name']} exists with conflicting release metadata; review it on GitHub.")


def public_articles():
    with urlopen("https://onconsensus.com/search.json", timeout=30) as response:
        records = json.load(response)
    return {record["url"] for record in records if record.get("type") == "article"}


def publish(editions, repository):
    tags = {r["name"]: r["commit"]["sha"] for r in list_records(repository, "tags")}
    releases = {r["tag_name"]: r for r in list_records(repository, "releases")}
    missing = []
    needs_visibility = set()
    for edition in editions:
        number = edition["number"]
        tag = f"edition-{number}"
        title = f"On Consensus — Edition {number}"
        notes = release_notes(edition["articles"])
        if tag in tags and tags[tag] != edition["commit"]:
            raise ValueError(f"{tag} points to {tags[tag]}, expected {edition['commit']}; refusing to move the tag.")
        if tag in releases:
            check_release(releases[tag], title, notes)
            if tag not in tags:
                raise ValueError(f"Release {tag} is missing its tag.")
            print(f"Verified {tag}.")
        else:
            missing.append((number, tag, edition["commit"], title, notes))
            posts = snapshot_posts(edition["commit"])
            needs_visibility.update("/feed/" + article["slug"] for article in edition["articles"]
                                    if posts[article["slug"]][1])
    if needs_visibility:
        held = needs_visibility - public_articles()
        if held:
            raise ValueError(f"Publication gates have not exposed these articles in the public index: {sorted(held)}")

    for number, tag, commit, title, notes in missing:
        if tag not in tags:
            run("gh", "api", "--method", "POST", f"repos/{repository}/git/refs",
                "-f", f"ref=refs/tags/{tag}", "-f", f"sha={commit}")
        # A concurrent/retried job cannot retarget an existing tag through this command.
        latest = number == editions[-1]["number"] and not any(
            int(key[8:]) > number for key in releases if re.fullmatch(r"edition-[1-9][0-9]*", key))
        run("gh", "release", "create", tag, "--repo", repository, "--verify-tag",
            "--latest=" + str(latest).lower(), "--title", title, "--notes", notes)
        check_release(json.loads(run("gh", "api", f"repos/{repository}/releases/tags/{tag}")), title, notes)
        print(f"Published and verified {tag}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Check that the manifest extends the version at this commit.")
    parser.add_argument("--ancestor-of", default="HEAD", help="Require snapshots to belong to this history.")
    parser.add_argument("--publish", metavar="OWNER/REPO", help="Reconcile each manifest record with GitHub.")
    args = parser.parse_args()
    previous = []
    if args.base and run("git", "ls-tree", args.base, "--", MANIFEST).strip():
        previous = json.loads(run("git", "show", f"{args.base}:{MANIFEST}"))
    editions = json.loads(Path(MANIFEST).read_text(encoding="utf-8"))
    validate(editions, previous, args.ancestor_of)
    print(f"Validated {len(editions)} numbered edition(s).")
    if args.publish:
        publish(editions, args.publish)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
