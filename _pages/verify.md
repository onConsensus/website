---
title: Verify
permalink: /verify/
description: How to verify timestamps, sealed embargo commits, and reproducibility artefacts published by On Consensus.
---

# Verify

Where available, this site publishes source hashes, timestamp proofs,
on-chain references, sealed commitments, and reproducibility files. These
records support specific checks about files and their provenance. They do
not establish that an article's factual claims are true or that a method is
correct. Read the status attached to each record before relying on it.

## Records on file {#records}

Each published article's current source digest and proof status. The
digest identifies the complete Markdown source, including its frontmatter.
The source link points to the build revision when available, or to the default
branch otherwise. Hash the linked file and compare its digest with the record. The full method is under [Timestamps](#timestamps) below.

{% include verify-records.html %}

----

## Timestamps {#timestamps}

The timestamp builder covers Markdown files in `_posts/`. It records the
SHA-256 of the current source revision and, separately, the digest covered
by an available [OpenTimestamps][ots] proof. Papers, templates, images, and
separate research-context files are not automatically covered by a post's
source hash.

A proof is offered in an article footer only when its inspected digest
matches that source revision. Stamping depends on available tooling and
calendar services, and independent Bitcoin verification requires further
evidence. A published post therefore may not yet have a usable proof.

| Footer status | What has been established |
| --- | --- |
| Verified against Bitcoin | The proof matches the source, and the builder's Bitcoin verification succeeded. |
| Matching proof available | The proof's source digest matches; Bitcoin verification has not completed. This can reflect pending calendar confirmation or unavailable verification infrastructure. |
| Earlier revision's proof retained | The available proof covers different source bytes; it is not offered as a proof for the current revision. |
| Proof association could not be established | The proof is unreadable, unsupported, or its association cannot currently be checked. |
| Current revision awaits a proof | No usable proof for this revision is available. |
| Timestamp processing failed | A processing or archival error prevented the builder from offering a current proof. |

### Check the exact source and its proof

Replace `<file>` and `<slug>` below with the article's repository filename
and slug. The source is the complete Markdown file, including frontmatter.
The current repository branch can change, so compare the computed digest
with the footer and the proof before proceeding.

```sh
# Install the client once.
python3 -m pip install opentimestamps-client

# Download this revision's source and its matching proof.
curl -fL -o post.md 'https://raw.githubusercontent.com/onConsensus/website/main/_posts/<file>.md'
curl -fL -o post.md.ots 'https://onconsensus.com/timestamps/<slug>.ots'

# Inspect the binding without contacting Bitcoin or calendar servers.
sha256sum post.md
ots info post.md.ots

# If necessary, ask calendars for available proof upgrades.
ots upgrade post.md.ots

# Verify using a running, appropriately configured Bitcoin Core node.
ots verify post.md.ots -f post.md
```

The [official client documentation][ots-client] describes installation,
configuration, and verification; a pruned Bitcoin Core node is sufficient.
`ots info` reads the digest and proof structure but does not validate a
Bitcoin attestation. The client's `--no-bitcoin` option **disables** Bitcoin
verification; it is not an alternative verification method using a block
explorer. The [client implementation][ots-source] distinguishes that skipped
check from successful verification.

A successful verification supports the existence of the matching data by
the attestation's time bound. It does not identify an exact writing time,
author, factual accuracy, or agreement by people mentioned in the text.
Check the actual command result; the presence of a `.ots` filename or a
block number alone is insufficient.

### Revisions and historical proofs

Editing the source requires checking the proof association again. When the
builder can inspect a changed revision's old proofs, it archives them under
`timestamps/history/<slug>/<source-sha256>.ots` before replacement. Distinct
proof versions for the same source digest receive an additional proof-file
digest in their archive filename. An unreadable proof or failed archival
must not be silently overwritten.

Use the matching historical Markdown revision from the
[website repository][website-repo] when checking an archived proof. Its
source digest identifies the expected bytes; it is not a Git commit ID.
Without OpenTimestamps tooling, the builder retains existing files and uses
previously recorded associations conservatively. It does not turn an old
proof into evidence for newly edited text.

**Scope of the commitment.** A proof binds the source Markdown bytes, not
the rendered HTML, the layout, or linked files. Separate research notes can
therefore change without changing that post's digest. Preserve the original
source when verifying an earlier revision: a corrected article and its
older article are different artifacts, each needing its own association.

----

## On-chain references {#onchain}

Tx hashes, Ethereum addresses, ENS names, and explicit Bitcoin
block-height markers in our prose are auto-rewritten on the client
into multi-explorer link clusters: a primary explorer plus alternates
that surface on hover/focus, and a copy-to-clipboard button.

The explorer set is configured in `_config.yml :: onchain.explorers`;
adding a new one (e.g. another Bitcoin block explorer) is a single
line of YAML, no code edit. The full source of the rewriter is at
[`/js/onchain.js`][onchain-src] — about ninety lines, no
dependencies.

A worked example, with one of each kind:

- Tx hash: `0x90ab1f8e1b3d2a7e4c5f6a7b8c9d0e1f2a3b4c5d6e7f8091a2b3c4d5e6f7081a`
- Address: `0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045`
- ENS:     `vitalik.eth`
- Bitcoin block: <span data-onchain-block>887412</span>

Block heights in body copy are auto-linked when they appear in a
"block N" or "block #N" phrasing **and** the number falls inside the
live Bitcoin range — between block 700 000 (a 2021 floor, configurable
via `onchain_block_min`) and the tip height refreshed by CI from
mempool.space, plus a one-block lookahead. That keeps years, fees, and
percentages from being mistaken for blocks. Authors who want to surface
a height that doesn't fit the "block N" pattern can wrap it in a
`<span data-onchain-block>` (the byline already does this), and any
ancestor marked `data-onchain="off"` opts a section out entirely.

----

## Embargoes {#embargoes}

A post can declare `embargo_until: 2026-12-15T14:00:00Z` or an
`embargo_block` in its frontmatter. Before the declared gates pass, its
article page displays a sealed commitment instead of the article body:
title, author, source digest, byte length, and an intent statement. The next
successful deployment after the gates pass can reveal the body; reaching
the clock time alone does not redeploy a static site.

**This is display gating, not confidentiality.** Source files tracked in a
public GitHub repository can be read before the website reveals them.
Hiding rendered text, publishing a digest, or declaring an embargo does not
encrypt the source or make it private. A genuinely confidential release
would need a separate private handling process; this page describes only
the public commitment mechanism actually implemented here.

The seal record preserves its original source digest and provenance fields.
After release, compare the exact published Markdown with that original
record. A changed source is reported as a mismatch rather than silently
replacing the original commitment.

```sh
curl -fL -o post.md 'https://raw.githubusercontent.com/onConsensus/website/main/_posts/<file>.md'
sha256sum post.md
```

A matching digest supports the claim that these bytes match the committed
source, including its body and frontmatter. To establish that the
commitment was available before a deadline, also examine a previously
published record or successfully verified timestamp. A hash newly
presented after release cannot establish its own earlier publication.

If both `embargo_until` and `embargo_block` are set, both gates must pass.
An independently displayed research companion is a separate artifact: it
does not alter the sealed source and does not verify the sealed article's
reporting.

----

## Methodology / reproducibility {#methodology}

Posts that ship data, queries, or scripts carry a sibling
`methodology/<slug>/` directory in the repository. Every file in that
directory is hashed at build time and listed in the article's
"Reproduce this" appendix with its SHA-256.

To verify an artefact:

```sh
curl -O https://onconsensus.com/methodology/<slug>/<file>
sha256sum <file>   # must equal the hash printed in the appendix
```

A "Reproducibility: data + code" pill appears near the byline whenever
this appendix is present. Authors who supply such a directory are
making a particular promise — the [standards page][rep] spells out
what that promise is and where it ends.

[ots]: https://opentimestamps.org/
[onchain-src]: https://github.com/onConsensus/website/blob/main/js/onchain.js
[rep]: /standards/

[ots-client]: https://github.com/opentimestamps/opentimestamps-client
[ots-source]: https://github.com/opentimestamps/opentimestamps-client/blob/master/otsclient/cmds.py
[website-repo]: https://github.com/onConsensus/website
