---
title: "How a DAG Becomes an Ordered Log"
subtitle: "Seven validators receive an auction bid and a cancellation. Trace how Bullshark selects an anchor and turns a partial order into an execution sequence."
author: guillaume-lauzier
date: 2026-12-05 00:00:05 +0000
section: research
tags: [dag-consensus, bft, ordering]
excerpt: "Seven validators receive an auction bid and a cancellation. Trace how Bullshark selects an anchor and turns a partial order into an execution sequence."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: false
---

{% include research-revision.html slug="dag-consensus" %}

Two validators have both received a bid and a cancellation. One saw the bid first, the other saw the cancellation first. Each has the bytes needed to execute both operations. Their applications can still disagree about the auction unless both execute the same sequence.

A *directed acyclic graph* (DAG) gives the validators a way to record what each proposal had already seen. A vertex represents a proposal. An edge points backward to an earlier proposal that it references. Following edges reveals the proposal’s causal history. The bid and the cancellation may sit on different branches, with no path between them. How do honest validators turn that partial order into the same sequence while messages are still arriving? Narwhal, Tusk, and Bullshark give different pieces of an answer.[^dag-narwhal][^dag-simple]

## What a certificate makes available

In the core Narwhal design a committee has fixed membership for the execution. Write its size as 3f + 1, with at most f Byzantine validators. Byzantine participants may fail to follow the protocol. Cryptographic signatures authenticate their claims. Each round has at most one certified block per author. A block names its author and round, carries transaction data, and refers to certificates from at least 2f + 1 different authors in the preceding round, except at genesis.[^dag-narwhal]

A correct validator checks a proposed block, stores it, and acknowledges the digest, round, and creator. A block availability certificate collects 2f + 1 distinct acknowledgments. For seven validators and f = 2, that is five acknowledgments. At least three signers are correct and stored the block under the protocol’s rules. Two conflicting five-signature certificates for the same author and round would share at least three signers. Since at most two signers can be Byzantine, at least one correct signer would have had to acknowledge both versions, contrary to the signing rule.[^dag-narwhal]

Notice what the client can infer if both the bid and cancellation already have such certificates. The data can be retrieved under the protocol’s availability assumptions. The certificates also rule out two certified versions of either author’s block in that round. Both certificates can be valid in precisely the same execution, however. Neither records a sequence number that settles which auction command takes effect first.

Narwhal’s more developed implementation splits bulk data transmission across workers while a primary coordinates metadata. This lets an ordering protocol deal in compact references. If a participant has the reference but lacks the payload, acquiring the payload still costs bandwidth and time. Retention and garbage collection also affect how old data is served. In particular, a statement about retrieval within the protocol cannot establish an archival promise to an arbitrary reader years later.[^dag-storage]

## Which anchor receives enough support?

The following original trace uses **the standalone, partially synchronous Bullshark algorithm**. The short paper’s pseudocode tests even-numbered rounds, so use round 10 for an anchor, 11 for its votes, and 12 for the decision witness. An *anchor* is the vertex of the designated validator in the relevant round. A round-11 vertex supports the round-10 anchor if it references that anchor. A new round-12 vertex lets a validator apply the direct commit test to its parents in round 11.[^dag-simple]

Name the seven validators A through G. A produces anchor X in round 10. Assume all vertices mentioned below have passed the protocol’s admission rules. Each round-11 vertex has at least five distinct round-10 parents. Three of those round-11 vertices, from B, D, and F, include X. The other four omit it. This omission is feasible because there are six other round-10 authors available in this example.

| Round-12 vertex | Authors of its round-11 parents | Parents supporting X | Result of the direct test for X |
| --- | --- | ---: | --- |
| P | A, B, C, D, F | 3 | The threshold f + 1 is met |
| Q | A, C, E, F, G | 1 | This witness is insufficient |

Suppose one observer first processes P and another first processes Q. The first can order X using the direct rule. The second has evidence of a path to X through F, but this particular witness has only one supporting parent. The second observer can wait for further evidence. Receiving Q first gives it no justification to decide that X must be skipped forever.[^dag-simple]

The counts five and three have separate jobs. Five distinct parents are required to admit either P or Q. Three qualifying parents within a witness establish direct support for the designated anchor from two rounds earlier. The members counted in each test, the round they belong to, and the statement they support all matter. Replacing either count with a general instruction to “wait for a quorum” loses the information needed to implement the rule.

## Why later vertices remember X

There are seven possible authors of round-11 vertices. Any set of five distinct parents intersects the set {B, D, F}. The smallest intersection has size 5 + 3 − 7 = 1. That is why even the unfavorable parent set of Q still has a path to X. In this calculation the overlapping author need not be honest. The graph already gives each admitted vertex a unique identity and immutable outgoing references. A Byzantine author cannot present one certified F vertex to P’s observer and a different certified F vertex to Q’s observer under the assumptions above.[^dag-simple]

Every admitted round-12 vertex therefore reaches X. Each later vertex reaches at least one round-12 vertex by repeatedly following parents, so X remains in its causal history. For an observer dealing with the next designated anchor, this reachability lets it preserve an earlier decision that another observer may already have made. Operationally, the observer first needs the relevant ancestor closure. Treating a locally missing parent as proof that no path exists would invalidate this reasoning. The DAG abstraction requires an honest party that admits a vertex to have its causal history.[^dag-simple]

The full ordering procedure does more than take every anchor visible from the latest one. When a directly committed anchor is found, the observer examines earlier designated rounds in descending order. On finding a reachable earlier anchor, it adds that anchor and uses **that earlier anchor** as the starting point for the next reachability check. It then emits the selected anchors in forward order and deterministically orders their previously undelivered histories. In their formal study LiDO-DAG, Qiu and colleagues show a small graph where an earlier anchor that is reachable from the newest one is absent from the selected *anchor list*. Its vertex may still appear when an ordered anchor’s history is delivered. Tests that look only for inclusion of blocks would miss the distinction.[^dag-verification]

## What makes these systems progress?

A sequence of certified rounds can grow while transactions wait to be ordered. In the standalone Bullshark design, a designated leader arriving just after the fastest five proposals might repeatedly miss the parent sets that matter. The protocol therefore controls *when* validators construct vertices, in addition to checking the minimum parent count. In the short paper, parties can wait for the designated even-round anchor or a timeout. In the voting round they can wait for sufficient supporting or non-supporting vertices or a timeout. The eventual timing assumption lets honest leaders acquire support once communication is timely enough. Before that point, honest parties still follow the same safety checks.[^dag-timing]

Tusk uses a different route to progress. Validators contribute randomness to a shared coin. A wave covers proposal, support, and retrospective leader selection, with the last round overlapping the beginning of the next wave in the optimized construction. The support edges are already present when the coin identifies the candidate. Its guarantee is probabilistic under its asynchronous delivery and coin assumptions. An elapsed wall-clock duration for any specific auction order requires additional information about the workload and network. The full Bullshark paper also has a version with randomized fallback. The deterministic seven-validator trace above exercises only the standalone partially synchronous version.[^dag-tusk][^dag-full]

For an evaluation, record four events for the same transaction identifier. When did a correct worker first receive its payload? When was its containing block certified? When did an honest observer order the vertex that carries it? When did the application execute the transaction and report the result? If certification continues during an interval with no ordered vertices, graph growth is visible and client finality is delayed. A backlog that instead appears between order and execution points to a different part of the system. These are proposed measurement boundaries, and no latency measurements are assumed in the trace.

## Check your reasoning

Change the example so only B and D in round 11 support X. Can a round-12 vertex satisfy the five-parent admission threshold yet have **no** path to X? What would that imply about the direct commit test, and what might still happen to X?

**Answer.** The other five authors are A, C, E, F, and G. A round-12 vertex using exactly those five parents has no path to X because each parent omits X and every edge goes back exactly one round. With only B and D supporting it, no round-12 witness can show the three votes required for a direct commit of X. But a different later anchor might reach X through B or D and cause X to be selected indirectly under the backward ordering rule. Two votes settle neither the outcome of that later traversal nor the auction’s application result. To answer the client, continue the trace through a committed anchor’s ordered history and then through the auction’s execution rules.

[^dag-narwhal]: George Danezis, Lefteris Kokoris-Kogias, Alberto Sonnino, and Alexander Spiegelman, *Narwhal and Tusk: A DAG-based Mempool and Efficient BFT Consensus*, EuroSys 2022, §3.1, Figure 2, and §3.2. These sections describe admission, signed acknowledgments, certificate uniqueness, and the interface to ordering. [Authors’ paper, v4](https://arxiv.org/pdf/2105.11827).
[^dag-storage]: Danezis et al., §§3.3 and 4, especially the worker architecture and retrieval protocol. [Implementation and garbage collection](https://arxiv.org/pdf/2105.11827).
[^dag-simple]: Alexander Spiegelman, Neil Giridharan, Alberto Sonnino, and Lefteris Kokoris-Kogias, *Bullshark: The Partially Synchronous Version*, §§2.1–2.2, Algorithms 1–2 and Figures 4–5. Algorithm 2 lines 8–14 apply the direct test to the parents of a new even-round vertex. [Co-author’s copy](https://sonnino.com/papers/bullshark-simple.pdf).
[^dag-verification]: Longfei Qiu, Jingqi Xiao, Ji-Yong Shin, and Zhong Shao, *LiDO-DAG: A Framework for Verifying Safety and Liveness of DAG-Based Consensus Protocols*, PLDI 2025, §§2.2–2.3 and Figure 2. The authors distinguish the committed anchors, the selected anchor sequence, and its expansion into the consensus log. [Research paper](https://flint.cs.yale.edu/flint/publications/lido-dag.pdf).
[^dag-timing]: Spiegelman et al., *Bullshark: The Partially Synchronous Version*, §2.3, “Advancing rounds.” The round-construction procedure complements the ordering pseudocode. [Round timing](https://sonnino.com/papers/bullshark-simple.pdf).
[^dag-tusk]: Danezis et al., *Narwhal and Tusk*, §5, Figure 5, and §§5.1–5.2. The coin-based wave construction and its safety and liveness arguments apply to Tusk. [Tusk protocol](https://arxiv.org/pdf/2105.11827).
[^dag-full]: Spiegelman et al., *Bullshark: DAG BFT Protocols Made Practical*, CCS 2022, introduction and Appendices A and C.2. The full paper distinguishes the asynchronous protocol with fallback from its standalone deterministic variant. [Published paper](https://doi.org/10.1145/3548606.3559361).
