---
title: "Catching Up on a Transparency Log: Chaining Through Every Checkpoint Never Beat a Direct Proof"
subtitle: "In a synthetic RFC 9162 log, verifying each published checkpoint on the way never needed fewer proof hashes than a single direct consistency proof. Power-of-two publication periods were cheaper than their neighbours, except at the smallest scale."
author: guillaume-lauzier
slug: experiment-checkpoint-cadence
date: 2026-12-09 00:00:00 +0000
section: cryptography
tags: [merkle-trees, transparency-logs, experiments]
excerpt: "Catching up on a synthetic 1,025-entry log, a client verified every published checkpoint or a single direct proof. In <span data-result='checkpoint-cadence:cheaper-than-direct'>0 of 7,215 periodic routes</span> did the chain need fewer proof hashes. Periods that are powers of two beat their neighbours, except the smallest."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<!--
D6 draft for #132. The prose in this file was drafted by a Claude session on
9 December 2026 for the author to accept, rewrite or discard; it is not the
author's text. Every result number sits in a data-result span or a bound table
and is checked against methodology/experiment-checkpoint-cadence/result.json by
verify_article: edit the claims.json binding, never the number.
AWAITING THE OWNER'S D4 REVIEW (owed on #132): the narrowest sentence, the
alignment statement and the label on V. Each is marked in the text below.
-->

A witness, a monitor or a software updater wakes up holding a checkpoint it verified earlier: the log's size and root at that moment. The log has grown since. Before it trusts the new checkpoint, the client asks for a consistency proof, a short list of subtree hashes showing that the new tree extends the old one without rewriting it.[^consistency] If the log published checkpoints along the way, the client has a choice. It can verify one proof from its old size straight to the newest one, or verify a proof to every checkpoint in between, so that it can say it saw each of them.

An [earlier study](https://onconsensus.com/experiment-checkpoint-consistency/) answered this for one journey, from 64 entries to 128, and for one intermediate stop at sizes up to 128. This one asks it over a registered grid, fixed in a [protocol](https://github.com/onConsensus/website/blob/26c8f22c8f8c434b8c15a0d313bec67072cd56f8/methodology/experiment-checkpoint-cadence/protocol/v1.json) before any code existed: how much does each publication cadence cost a client that verifies every checkpoint, and is a power-of-two cadence cheaper than its neighbours?

## The grid

We built one synthetic log of 1,025 entries the way RFC 9162 specifies, with SHA-256.[^definition] A client's journey, a trace, starts at a size a and ends at a larger size b, both taken from the sizes at or next to a power of two, from 1 to 1,025. That gives <span data-result="checkpoint-cadence:pairs">406 pairs of start and end sizes</span>. Each trace is served under 27 policies: one direct proof, or a proof to every checkpoint published at a period of k entries, for 26 periods from 1 (every update) to 513. In all, the grid holds <span data-result="checkpoint-cadence:routes">10,962 routes</span>. Of the periodic ones, <span data-result="checkpoint-cadence:degenerate">3,341 periodic routes</span> have no published checkpoint strictly inside the trace, so they are the direct proof under another name. The remaining routes are the informative ones, and the longest needs <span data-result="checkpoint-cadence:longest-route">1,024 proofs</span>.

Every one of the <span data-result="checkpoint-cadence:distinct-hops">3,641 distinct proofs</span> on these routes was checked by two verifiers that had to agree case by case: the upstream Go `transparency-dev/merkle` verifier, which also rejects a proof of the wrong length, and a separate Python implementation of the RFC steps.[^verifier] Both also rejected each negative fixture: a truncated proof, an extra node, two nodes swapped, a wrong old or new root, and a history whose first entry had been replaced.

We count H, the proof hashes a client receives, at 32 bytes each, and C, the checkpoints it verifies. Checkpoint metadata, signatures, transport and latency are not counted; C lets a reader add metadata at any size.

## Registered narrowest claim

> **Awaiting the owner's review.** Protocol v1 fixed the sentence below before any code existed. The owner's review of it, owed on #132 since D4, has not happened yet. Two wordings differ from the registered text. The protocol says "received X_k hash bytes"; `result.json` reports proof hashes, so the sentence points to the hash totals in the table and gives the byte rate. The protocol also counts "pairs of start and end sizes"; the sentence calls each pair a trace, as the rest of this article does.

In a synthetic 1,025-entry log built as RFC 9162 specifies, over the <span data-result="checkpoint-cadence:traces">406 traces</span> whose start and end sizes are at or next to a power of two, a client that verified every checkpoint published every k entries received the proof-hash totals in the table below, at 32 bytes per hash, against <span data-result="checkpoint-cadence:direct-total">2,800 proof hashes</span> for one direct proof per trace; <span data-result="checkpoint-cadence:cheaper-than-direct">0 of 7,215 periodic routes</span> needed fewer hashes than the direct proof. The sentence excludes latency, signatures, metadata bytes, cryptographic strength and clients at other sizes.

## No cadence beat the direct proof

The first registered hypothesis, H1, was that no informative periodic route needs fewer hashes than the direct proof of its trace. It holds. Of the informative routes, <span data-result="checkpoint-cadence:equal-to-direct">507 routes</span> cost exactly as much as the direct proof and <span data-result="checkpoint-cadence:more-than-direct">6,708 routes</span> cost more. This is the null result the protocol anticipated: on these traces, verifying the checkpoints on the way never saved proof hashes, so a client that only needs the latest state should ask for one direct proof.

Part of this grid was already scored. The earlier study had computed every proof length for sizes up to 128, and <span data-result="checkpoint-cadence:retrospective">171 traces</span> here lie in that range. Leaving them out changes nothing: <span data-result="checkpoint-cadence:cheaper-wr">0 of 5,282 informative routes</span> were cheaper, and <span data-result="checkpoint-cadence:equal-wr">309 tied</span>.

The cost of auditing every step is large at short periods. Verifying every update took <span data-result="checkpoint-cadence:every-update-total">711,232 proof hashes</span> across the grid, against the direct total above. At the other end, a period of 512 entries cost exactly the direct total, <span data-result="checkpoint-cadence:p512-total">2,800 hashes</span>. Since none of its <span data-result="checkpoint-cadence:body-p512-informative">99 informative routes</span> was cheaper than direct and the totals are equal, each of them tied: on these traces a stop at 512 or 1,024 entries never costs an extra hash.

| Publication period (entries) | Proof hashes, 406 traces | Proof hashes, 235 traces with b > 128 | Checkpoints verified | Hash invocations V (one implementation) | Informative traces | Of which start on a multiple of k |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 711,232 | 681,660 | 123,244 | 1,055,560 | 386 | 386 |
| 2 | 325,384 | 312,078 | 61,888 | 467,932 | 385 | 133 |
| 3 | 269,184 | 257,154 | 41,358 | 383,924 | 376 | 108 |
| 4 | 147,340 | 141,468 | 31,093 | 204,040 | 379 | 106 |
| 5 | 171,534 | 163,531 | 24,978 | 240,686 | 369 | 57 |
| 7 | 127,639 | 121,456 | 17,974 | 177,445 | 367 | 36 |
| 8 | 66,190 | 63,516 | 15,694 | 87,628 | 366 | 82 |
| 9 | 102,089 | 96,785 | 14,030 | 140,703 | 354 | 33 |
| 15 | 65,400 | 61,961 | 8,598 | 89,504 | 349 | 24 |
| 16 | 29,677 | 28,286 | 7,984 | 37,273 | 344 | 61 |
| 17 | 59,425 | 56,261 | 7,652 | 80,401 | 330 | 21 |
| 31 | 34,449 | 32,243 | 4,335 | 46,820 | 322 | 15 |
| 32 | 13,576 | 12,626 | 4,123 | 16,096 | 313 | 43 |
| 33 | 33,165 | 31,360 | 4,055 | 43,433 | 297 | 12 |
| 63 | 19,130 | 17,650 | 2,342 | 27,198 | 286 | 12 |
| 64 | 6,718 | 5,868 | 2,191 | 7,570 | 273 | 28 |
| 65 | 18,184 | 17,078 | 2,134 | 21,844 | 255 | 9 |
| 127 | 11,250 | 10,264 | 1,361 | 16,349 | 241 | 9 |
| 128 | 3,982 | 3,132 | 1,228 | 4,384 | 224 | 16 |
| 129 | 10,018 | 9,168 | 1,165 | 11,242 | 204 | 6 |
| 255 | 7,039 | 6,189 | 860 | 10,087 | 187 | 6 |
| 256 | 3,031 | 2,181 | 754 | 3,355 | 166 | 7 |
| 257 | 5,734 | 4,884 | 694 | 6,214 | 144 | 3 |
| 511 | 4,730 | 3,880 | 599 | 6,405 | 124 | 3 |
| 512 | 2,800 | 1,950 | 529 | 3,124 | 99 | 1 |
| 513 | 3,625 | 2,775 | 481 | 3,949 | 75 | 0 |
| Direct proof | 2,800 | 1,950 | 406 | 3,124 | — | — |
{: data-result-table="checkpoint-cadence:periods"}

The column for traces with b > 128 leaves out the retrospective traces. "Informative traces" counts the traces on which the period publishes at least one checkpoint strictly between start and end.

## Power-of-two periods, and why the starts matter

The second hypothesis, H2, compares each power of two 2<sup>j</sup> with its neighbours 2<sup>j</sup> − 1 and 2<sup>j</sup> + 1, summed over the traces on which all three periods are informative, for j from 1 to 9. It holds for j = 2 to 9 and fails for j = 1, where period 3 was cheaper than period 2. The verdicts do not change without the retrospective traces.

> **Awaiting the owner's review: the alignment statement.** The protocol registered this caveat on the trace set; the owner has not yet reviewed its wording.

For j = 3 to 8, the trace set favours the power-of-two period. A client whose start size is itself a published checkpoint skips a partial first proof, and every power of two in the size set from 2<sup>j</sup> up is a multiple of 2<sup>j</sup>, so period 2<sup>j</sup> collects those starts. For these j, period 2<sup>j</sup> has more multiples in the set than either neighbour, and each neighbour has at most three. Seven sizes in the set are multiples of 16; two each are multiples of 15 and of 17. The pattern does not hold at j = 1, where period 1 aligns every start; at j = 2, where period 3 has as many multiples in the set as period 4 and more informative traces that start on one of its checkpoints; or at j = 9, where period 511 has more such traces than period 512. Period 16 has <span data-result="checkpoint-cadence:body-p16-aligned">61 of 344 informative traces</span> starting on one of its checkpoints, against <span data-result="checkpoint-cadence:body-p15-aligned">24 of 349</span> for period 15 and <span data-result="checkpoint-cadence:body-p17-aligned">21 of 330</span> for period 17. So every H2 comparison is repeated within two strata: starts on a multiple of 2<sup>j</sup>, the middle period, and other starts. The verdicts are the same in both, with the number of traces in parentheses. A further split, by starts on a multiple of any of the three periods, also leaves the verdicts unchanged; at j = 1 every start is a multiple of period 1, so that split has an empty side with no verdict. These results do not carry over to clients that start at other sizes.

| j | Periods | Traces | Hash totals | Verdict | Without b ≤ 128 | Start on a multiple of the middle period | Other starts |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| 1 | 1, 2, 3 | 375 | 711,080 / 325,235 / 269,032 | fails | fails | fails (133) | fails (242) |
| 2 | 3, 4, 5 | 367 | 268,989 / 147,169 / 171,355 | holds | holds | holds (106) | holds (261) |
| 3 | 7, 8, 9 | 352 | 127,358 / 65,969 / 101,858 | holds | holds | holds (82) | holds (270) |
| 4 | 15, 16, 17 | 328 | 64,973 / 29,355 / 59,091 | holds | holds | holds (61) | holds (267) |
| 5 | 31, 32, 33 | 295 | 33,798 / 13,087 / 32,662 | holds | holds | holds (43) | holds (252) |
| 6 | 63, 64, 65 | 253 | 18,162 / 5,981 / 17,431 | holds | holds | holds (28) | holds (225) |
| 7 | 127, 128, 129 | 202 | 9,857 / 2,901 / 8,919 | holds | holds | holds (16) | holds (186) |
| 8 | 255, 256, 257 | 142 | 5,098 / 1,495 / 4,178 | holds | holds | holds (7) | holds (135) |
| 9 | 511, 512, 513 | 73 | 2,103 / 683 / 1,486 | holds | holds | holds (1) | holds (72) |
{: data-result-table="checkpoint-cadence:h2"}

Hash totals are given for 2<sup>j</sup> − 1, 2<sup>j</sup> and 2<sup>j</sup> + 1, in that order.

## When fewer hashes cost more checkpoints

A finer period verifies more checkpoints. If it also needs fewer proof hashes, the cheaper cadence in total bytes depends on how much each checkpoint costs to fetch and check: its signature, size and root. The protocol defines a break-even metadata size M\* for that trade-off. Below it, the finer period costs fewer total bytes. We computed it on the per-period totals, an added quantity that the protocol does not define. Only the pairs in the table below trade off this way on totals, and in every one the finer period is a power of two. In every other pair of policies, on totals, the coarser policy needs no more hashes and no more checkpoints. Per trace, more pairs trade off; `result.json` counts them.

| Finer period | Coarser period | Break-even metadata per checkpoint (bytes), 406 traces | Same, 235 traces with b > 128 |
| --- | --- | ---: | ---: |
| every 4 | every 5 | 126.6 | 121.8 |
| every 8 | every 9 | 690.4 | 659.2 |
| every 16 | every 17 | 2,867.3 | 2,815.1 |
| every 16 | every 31 | 41.8 | 36.2 |
| every 16 | every 33 | 28.4 | 26.6 |
| every 32 | every 33 | 9,218.4 | 11,989.8 |
| every 32 | every 63 | 99.8 | 93.5 |
| every 32 | every 65 | 74.1 | 76.2 |
| every 64 | every 65 | 6,437.1 | 8,152.7 |
| every 64 | every 127 | 174.7 | 175.4 |
| every 64 | every 129 | 102.9 | 107.6 |
| every 64 | every 255 | 7.7 | 8.0 |
| every 128 | every 129 | 3,065.9 | 3,065.9 |
| every 128 | every 255 | 265.8 | 265.8 |
| every 128 | every 257 | 105.0 | 105.0 |
| every 128 | every 511 | 38.1 | 38.1 |
| every 256 | every 257 | 1,441.6 | 1,441.6 |
| every 256 | every 511 | 350.8 | 350.8 |
| every 256 | every 513 | 69.6 | 69.6 |
| every 512 | every 513 | 550.0 | 550.0 |
{: data-result-table="checkpoint-cadence:break_even"}

In this grid, against a coarser period with a much larger spacing, the finer power-of-two period wins only below thresholds that run from under ten bytes to a few hundred bytes of metadata per checkpoint. Against its immediate neighbour, the thresholds run from about a hundred to around ten thousand bytes. Whether a deployed checkpoint format falls below a given threshold is outside this study, which does not measure metadata. The per-trace outcomes, counted the way the protocol defines them, are in `result.json`.

## Hash invocations

> **Awaiting the owner's review: the label on V.** The protocol labels V as counted by one implementation; the owner has not yet reviewed the hand-worked counts that anchor it.

The table's V column counts the hash invocations a verifier makes while following the RFC 9162 verification steps.[^verify] It has one implementation only, the study's own Python verifier, so it is not independently confirmed. It is bounded per proof by a control and anchored by three proofs counted by hand before any code existed. Direct proofs took <span data-result="checkpoint-cadence:body-direct-v">3,124 hash invocations</span> across the grid.

## Limits

This is a synthetic 1,025-entry log, and the traces start and end only at sizes at or next to a power of two. Each trace has the same weight, which is a modelling choice, not observed demand. Bytes count proof hashes only; checkpoint metadata, signatures, transport and latency are excluded, and nothing here measures cryptographic strength. Clients that cache subtree hashes or fetch tiles can pay less than any route here.[^tiles]

## Reproduce the measurement

From the repository root, with Python and Go installed:

```sh
python3 scripts/run_experiments.py --study experiment-checkpoint-cadence
python3 scripts/experiment-tools/checkpoint_route.py --start 65 --end 1025 --period 64
```

The second command prints H, C and V for one trace under direct, periodic and every-update delivery, and needs only Python. The fixture `scripts/experiment-tools/consistency-vectors.json` holds <span data-result="checkpoint-cadence:fixtures">16 accept and reject cases</span> with hex-encoded roots and proofs, for testing a consistency verifier in another language.

[^definition]: Ben Laurie, Eran Messeri and Rob Stradling, [RFC 9162 §2.1.1, Definition of the Merkle Tree](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.1).
[^consistency]: [RFC 9162 §2.1.4, Merkle Consistency Proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.4).
[^verify]: [RFC 9162 §2.1.4.2, Verifying Consistency between Two Tree Heads](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.4.2).
[^verifier]: Transparency Dev, [VerifyConsistency, merkle v0.0.2](https://pkg.go.dev/github.com/transparency-dev/merkle@v0.0.2/proof#VerifyConsistency).
[^tiles]: Jay Hou, [Tile-Based Transparency Logs](https://transparency.dev/articles/tile-based-logs/).
