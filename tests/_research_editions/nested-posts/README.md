# Nested-posts fixture (B5, #125). Not research.

A tiny Jekyll source for `scripts/test_publication_gate.py`. It holds one
essay, one post dated exactly at a fixture embargo time, and an evidence
package whose archived inputs contain a `_posts/` folder.

Jekyll reads nested `_posts/` folders as posts, so without the
`methodology/evidence/*/inputs` entry in `_config.yml`'s `exclude` the
archived copy would be published as a second article. The test builds the
fixture with and without that entry, and at clocks one second before and at
the post's time, to show that `time:` in an overlay config sets `site.time`.

The parent folder starts with an underscore, so the site's own build never
reads this fixture.
