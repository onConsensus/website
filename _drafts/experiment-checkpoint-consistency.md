---
title: "A Log Doubled. Its Consistency Proof Was 32 Bytes."
subtitle: "Between the same two checkpoints, verifying each individual append took 10,208 digest bytes. A returning client can ask a smaller question."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: [merkle-trees, transparency-logs, experiments]
excerpt: "A client last saw a release log at <span data-result='checkpoint-consistency:excerpt-old'>64 entries</span> and returned at <span data-result='checkpoint-consistency:excerpt-new'>128</span>. An upstream verifier accepted a single <span data-result='checkpoint-consistency:excerpt-bytes'>32-byte</span> digest as evidence that the original history survived. The cost changed when the client also wanted evidence for intermediate checkpoints."
slug: experiment-checkpoint-consistency
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A software updater wakes up with a saved checkpoint for <span data-result="checkpoint-consistency:old-releases">64 releases</span>. The publisher now advertises <span data-result="checkpoint-consistency:new-size">128</span>. Before replacing its saved checkpoint, the updater wants to know whether the first 64 entries still have exactly the contents and order it accepted before it went offline. <span data-result="checkpoint-consistency:one-digest">One SHA-256 digest</span> supplies all the additional Merkle evidence in this case. The updater already has the old root and receives the new root separately.

Now give the updater a second obligation. Suppose its audit policy requires evidence for the log after **every** intervening release. Fetching a separate consistency proof at each step through the same <span data-result="checkpoint-consistency:appends">64 appends</span> took <span data-result="checkpoint-consistency:every-step-digests">319 digests</span>, or **<span data-result="checkpoint-consistency:every-step-body-bytes">10,208 bytes</span>**, in our experiment. Both clients finish at the same root. The second can say which intermediate states it checked. That distinction matters when designing an audit client that promises to report what it has actually seen.

## Where the 32 bytes come from

We built a synthetic release log using the tree construction in Certificate Transparency v2. A leaf holds the hash of a tagged entry. An internal node holds the hash of a different tag followed by its two child hashes. For any tree with more than one entry, the left subtree takes the largest power of two strictly below the tree size. At 128 entries this split puts 64 entries on each side.[^definition]

The updater's saved root already commits to the left half. The proof supplies the root of the right half. The updater combines the two in order and compares the result with the advertised 128-entry root. Under the hash function's collision-resistance assumption, a match binds the earlier ordered prefix to the larger tree. Individual inclusion proofs would answer a different question about a particular release at a particular position.[^consistency]

| Checkpoints checked in order | Separate proofs | Digests sent across all proofs | Digest bytes |
| --- | ---: | ---: | ---: |
| 64 → 128 | 1 | 1 | 32 |
| 64 → 96 → 128 | 2 | 4 | 128 |
| 64 → 65 → 128 | 2 | 9 | 288 |
| Every size from 64 through 128 | 64 | 319 | 10,208 |
{: data-result-table="checkpoint-consistency:routes"}

Even two stops on the same journey can have different costs. At size 96 the old 64-entry subtree abuts a complete 32-entry subtree. At size 65 the old 64-entry subtree abuts a single leaf. Each first hop takes <span data-result="checkpoint-consistency:first-hop">one digest</span>. To extend the size-96 checkpoint to 128, the verifier needs <span data-result="checkpoint-consistency:from-96">three digests</span>. To extend the size-65 checkpoint to 128, it needs <span data-result="checkpoint-consistency:from-65">eight</span>. The number of entries added on each hop alone does not determine how much of the earlier tree can be reused as one node.

The experiment counts 32 bytes for each transmitted digest. Each proof is fetched separately and the verifier carries forward the accepted root. We did not count any root, signature, tree size, HTTP header or other framing. A client that retains subtree hashes or fetches reusable tiles can have a different network bill. Our entries are invented release labels. The computation uses a Certificate Transparency tree shape without contacting a certificate log.[^tiles]

## Does an intermediate checkpoint ever make the path cheaper?

We checked every pair of distinct, increasing sizes from 1 through 128. A Python implementation generated all **<span data-result="checkpoint-consistency:pairs">8,128</span>** consistency paths. A separate Go process passed each path, both sizes and both roots to the published `transparency-dev/merkle` verifier. <span data-result="checkpoint-consistency:pairs-verified">All 8,128 verified</span>. As a structural control, three paths ending at seven entries had exactly the same ordered subtree ranges as the worked examples in RFC 9162.[^example][^verifier]

We could then compare every itinerary with one intermediate stop against a direct proof for its endpoints. Across **<span data-result="checkpoint-consistency:itineraries">341,376</span>** triples of sizes, **<span data-result="checkpoint-consistency:same-cost">10,026</span>** cost the same either way. The remaining **<span data-result="checkpoint-consistency:more-cost">331,350</span>** used more digests with the intermediate stop. A small tie occurs on the route 1 → 2 → 4. The two separate steps use one digest apiece, while 1 → 4 takes two in a single proof. These are exhaustive counts for this finite size range and transport model. A histogram in the result file records the extra cost of each three-checkpoint itinerary in aggregate.

## What to save before the client disconnects

Two fixtures illustrate why it matters which checkpoint the client trusts. We changed the first release label and generated a valid proof from size 3 to size 7 on the amended log. Presented with the **original** three-entry root, the verifier rejected it. Presented with the three-entry root of the **amended** history, the same proof and final root verified. The difference was entirely in the value saved by the client. We also checked that the verifier rejected an extra proof node, a truncated proof and two unequal roots at the same size.

For a returning updater, retain the log identity, tree size and authenticated root across restarts. Authenticate the candidate checkpoint under the log's key and compare it to the saved checkpoint. Advance the saved state only after the consistency check succeeds. If policy calls for inspecting certificates or release records individually, fetch those entries as well. If auditors must detect readers receiving different histories, give them a way to compare their authenticated checkpoints. The proof above concerns the two roots presented to one client. Signing, cross-client comparison and inspection of entries are separate protocol steps.[^audit]

## Reproduce the measurement

Run the following from the repository root with Python and Go installed. The module and its checksum are pinned. The result contains the <span data-result="checkpoint-consistency:route-totals">four route totals</span>, both histograms and <span data-result="checkpoint-consistency:fixtures">nine portable fixtures</span> with hex-encoded roots, proof nodes and expected verdicts. The negative cases can exercise a verifier written in another language.

```sh
python3 scripts/run_experiments.py --study experiment-checkpoint-consistency
```

[^definition]: Ben Laurie, Eran Messeri and Rob Stradling, [RFC 9162 §2.1.1, Definition of the Merkle Tree](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.1).
[^consistency]: [RFC 9162 §2.1.4, Merkle Consistency Proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.4).
[^tiles]: Jay Hou, [Tile-Based Transparency Logs](https://transparency.dev/articles/tile-based-logs/), on serving reusable immutable tiles.
[^example]: [RFC 9162 §2.1.5, Example](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.5), including the 3-to-7, 4-to-7 and 6-to-7 paths.
[^verifier]: Transparency Dev, [VerifyConsistency, merkle v0.0.2](https://pkg.go.dev/github.com/transparency-dev/merkle@v0.0.2/proof#VerifyConsistency).
[^audit]: [RFC 9162 §8.2, Monitor](https://www.rfc-editor.org/rfc/rfc9162.html#section-8.2), and [§11.3, Misbehaving Logs](https://www.rfc-editor.org/rfc/rfc9162.html#section-11.3).
