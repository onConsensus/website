---
title: "Why the 1,025th Log Entry Needs Only One Sibling Hash"
subtitle: "Adding one record to a 1,024-entry log raises the cost of checking every older record. A verifier can check the new entry with one sibling digest."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: [merkle-trees, transparency-logs, experiments]
excerpt: "Across <span data-result='merkle-inclusion:sizes'>73 tree sizes</span>, a deterministic experiment verified <span data-result='merkle-inclusion:proofs'>6,304 single-record inclusion proofs</span>. Crossing from <span data-result='merkle-inclusion:excerpt-before'>1,024 entries</span> to <span data-result='merkle-inclusion:excerpt-after'>1,025</span> exposes a difference that the average proof length conceals."
slug: experiment-merkle-inclusion
---

> **Experimental research draft for Guillaume Lauzier.** Prepared on 6 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A release archive has 1,024 entries and a reader has one release record. To check that record against the archive’s root, the reader needs <span data-result="merkle-inclusion:ten-digests">ten additional SHA-256 digests</span>. The next morning the archive adds one entry. Checking any of yesterday’s releases against the new root now takes <span data-result="merkle-inclusion:eleven-digests">eleven digests</span>. Checking this morning’s release takes <span data-result="merkle-inclusion:just-one">just one</span>. The size of the log went up by less than a tenth of one percent. The reader’s choice of release now changes the proof size by a factor of eleven.

The experiment uses the binary Merkle tree defined in RFC 9162, the IETF’s experimental Certificate Transparency version 2 specification. The release archive is an invented workload. At each of <span data-result="merkle-inclusion:body-sizes">73 selected sizes</span>, the program constructs a tree and generates a proof for **every** leaf. The sizes include every integer from 1 through 64 and the sizes immediately below, at and above 128, 256 and 1,024. Across them, <span data-result="merkle-inclusion:body-proofs">6,304 proofs verified</span>. Each observation measures the extra sibling digests needed to check one record against a root already held by the reader.[^tree][^proof]

## Why one extra record changes both paths

For a tree with several records, the RFC takes the largest power of two strictly smaller than the size. That many entries form the left subtree. The rest form the right subtree. An inclusion proof supplies the missing sibling digest at each step on the way from a particular leaf to the root. The verifier uses the leaf index and tree size to decide how to combine them.[^tree][^proof]

At 1,024 leaves, <span data-result="merkle-inclusion:ten-pairings">ten pairings</span> connect each record to the root. At 1,025, the first 1,024 records still form yesterday’s perfect subtree. An old record now needs its ten original siblings plus the digest of the new record. For the record just appended, the entire old subtree supplies a single sibling. Its root is enough to check the new pairing. If a reader had cached yesterday’s root, it might already possess the value the proof would otherwise transmit.

| Log entries | Leaves at each proof length | Mean sibling bytes per lookup | Complete digest roster |
| ---: | --- | ---: | ---: |
| 127 | 1 at six digests, 126 at seven | 223.75 | 4,064 bytes |
| 128 | 128 at seven | 224.00 | 4,096 bytes |
| 129 | 1 at one, 128 at eight | 254.26 | 4,128 bytes |
| 1,023 | 1 at nine, 1,022 at ten | 319.97 | 32,736 bytes |
| 1,024 | 1,024 at ten | 320.00 | 32,768 bytes |
| 1,025 | 1 at one, 1,024 at eleven | 351.69 | 32,800 bytes |
{: data-result-table="merkle-inclusion:sizes"}

The roster comparison transmits one digest for each entry in order. That lets the reader check the supplied record at its claimed position and rebuild the root from the full list. Since the reader can hash its own record, a more economical roster would omit that digest and save 32 bytes. These figures count digest payload only. A deployed response also carries identifying information and encoding, and the reader needs a way to obtain and authenticate the root.[^format]

## Which average would a reader experience?

The table gives every position the same weight. A release service might see a different mix. Suppose that, at 1,025 leaves, nine of every ten requests concern the newest entry and one concerns an older release. For that invented traffic pattern, nine proofs of 32 bytes plus one of 352 use 640 bytes altogether, or 64 bytes per lookup. The same tree averaged <span data-result="merkle-inclusion:uniform-mean">351.69 bytes</span> when every leaf was queried once. A measurement of customers’ actual lookup positions would determine which figure better describes the service.

Two calculations check the experiment. One builds a root recursively at the RFC’s split points. Another starts from the full ordered digest roster, pairs neighbors and promotes an unpaired final node to the next level. Both give the same root at each tested size. A separate, iterative verifier then consumes each record and proof. For every size it also rejects a substituted record and a proof with one extra sibling.[^verify]

The result establishes a relation between a record, an index, a size and a particular root. An archive claiming it preserved yesterday’s entire history would need evidence connecting the two roots, such as a consistency proof. Two readers concerned that they received different signed histories would also need a way to compare what each saw. Those questions require more evidence than the 32 bytes that sufficed to check the newest record.[^consistency]

## Reproduce the result

[GitHub Actions run 47640964469](https://github.com/onConsensus/website/actions/runs/47640964469/job/146055022703) ran all <span data-result="merkle-inclusion:run-proofs">6,304 proof verifications</span> with Python 3.12.12 on Ubuntu 24.04. <span data-result="merkle-inclusion:checks">All five checks</span> passed. The result file matched the committed data byte for byte. To reproduce it from revision `be54e56840a8`, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-merkle-inclusion
```

[Study code](https://github.com/onConsensus/website/blob/be54e56840a893fa6501166b59987b8cdacbb52f/methodology/experiment-merkle-inclusion/experiment.py) · [Result data](https://github.com/onConsensus/website/blob/be54e56840a893fa6501166b59987b8cdacbb52f/methodology/experiment-merkle-inclusion/result.json) · [Full experiment guide](https://github.com/onConsensus/website/blob/be54e56840a893fa6501166b59987b8cdacbb52f/methodology/README.md)

[^tree]: Ben Laurie, Eran Messeri and Rob Stradling, [RFC 9162, §2.1.1, Definition of the Merkle Tree](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.1), December 2021. The split rule defines the shape for arbitrary sizes.
[^proof]: [RFC 9162, §§2.1.3–2.1.3.1](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3), on the sequence of siblings in a single-record proof.
[^format]: [RFC 9162, §4.12, Merkle Inclusion Proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-4.12) and [§4.10, Signed Tree Head](https://www.rfc-editor.org/rfc/rfc9162.html#section-4.10).
[^verify]: [RFC 9162, §2.1.3.2](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3.2), index-driven proof verification.
[^consistency]: [RFC 9162, §2.1.4, Merkle Consistency Proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.4), on matching earlier entries across tree sizes.
