---
title: "The Byzantine Generals Problem"
slug: the-byzantine-generals-problem
paper_authors: ["Leslie Lamport", "Robert Shostak", "Marshall Pease"]
venue: "ACM Transactions on Programming Languages and Systems 4(3), pp. 382–401"
year: 1982
paper_url: "https://lamport.azurewebsites.net/pubs/byz.pdf"
doi: "10.1145/357172.357176"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "A sender can give two peers conflicting instructions. What the peers can establish depends on whether they can prove to each other what the sender said."
key_results:
  - "All loyal lieutenants must agree, and when the commander is loyal they must follow its order."
  - "With the paper’s oral-message assumptions, tolerating one arbitrary fault requires at least four participants."
  - "Unforgeable, verifiable signatures change the fault threshold for this synchronous broadcast problem."
tags: [consensus, bft, distributed-systems]
---

{% include research-revision.html slug="the-byzantine-generals-problem" %}

## A discrepancy with two explanations

Imagine a commander and two lieutenants coordinating a release. The commander tells Ada to publish. Ben tells Ada that the commander ordered a delay. Ada knows who sent each message. She still faces two explanations. An honest commander may have told both lieutenants to publish, with Ben misreporting the exchange. Or an equivocating commander may have told Ada to publish and Ben to delay, with Ben reporting faithfully.

The two cases require different reasoning. When the commander is honest, each honest lieutenant must follow the original instruction. When the commander equivocates, the honest lieutenants must still settle on the same instruction. Section 2 combines indistinguishable local accounts to show why three participants cannot meet both obligations with one possible fault under the oral-message assumptions.[^generals]

## What a fourth participant changes

Give the commander three lieutenants. In the one-fault oral-message algorithm, each lieutenant receives its own order and hears what the other two received. Suppose the commander is the faulty participant and sends *publish*, *publish*, and *delay*. All three lieutenants relay honestly. Each assembles the same three values and takes the same majority. If the commander is honest, each honest lieutenant has both its direct instruction and a matching report from the other honest lieutenant even when the faulty one lies.

This reasoning relies on reliable delivery of sent messages, identification of the immediate sender, and detection of missing messages. That last assumption matters. Deciding that a participant omitted a message requires a timing model. The general recursive construction tolerates up to *f* faults among at least *3f + 1* participants.

## A forwardable signature changes the evidence

In the signed-message construction, Ada can forward the commander’s verifiable instruction to Ben. Both can recognize its origin. If the commander signs conflicting instructions, the protocol propagates that evidence and uses a common choice rule on the collected orders. An honest commander’s signature cannot be forged to add an order it never gave. In this synchronous broadcast model, the signed-message construction tolerates any number of traitors. The signature lets one lieutenant verify what the commander told another, and the timing assumptions give honest lieutenants time to relay the evidence.

Read sections 2–4 in order, paying attention to which person each receiver can authenticate. Then turn to [Practical Byzantine Fault Tolerance](/papers/practical-byzantine-fault-tolerance/) to see the additional work involved in ordering a continuing stream of client requests and changing leaders.

[^generals]: Leslie Lamport, Robert Shostak, and Marshall Pease, [original paper, especially assumptions A1–A4 and algorithms OM and SM](https://lamport.azurewebsites.net/pubs/byz.pdf), 1982.
