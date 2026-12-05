---
title: "When Does an Available Transaction Gain a Place in the Ledger?"
subtitle: "A freight authorization passes through Narwhal certificates and Tusk rounds. A four-validator example traces the evidence needed to place it in history."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["narwhal", "tusk", "dag-consensus"]
excerpt: "A freight authorization passes through Narwhal certificates and Tusk rounds. A four-validator example traces the evidence needed to place it in history."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Four freight companies share a ledger. A carrier submits a pickup authorization. Before the system has settled its position, the warehouse submits a cancellation. A dashboard says that both messages are “available.” The driver still needs to know whether the pickup may proceed.

Narwhal and Tusk make that intermediate state worth examining. Narwhal creates a graph of certified blocks. Tusk interprets that graph to decide an order. The approach lets validators distribute transaction data while agreement catches up. For the freight companies, an audit needs to follow the authorization from a stored message to a decided instruction.

## A certificate for the bytes

Use a deliberately small example with four equally weighted validators, A through D, at most one of which may behave arbitrarily. The membership and public keys are fixed. Correct validators retain the certified data and can eventually exchange messages. These assumptions give the example its fault budget.

Narwhal requires three acknowledgments for a block in this configuration. A correct signer first checks and stores the block. A new block references at least three certified blocks from the preceding round. Tusk groups rounds into overlapping three-round waves and uses shared randomness to select an earlier leader. Direct commitment requires two second-round blocks referring to that leader.[^narwhal]

Suppose the pickup authorization is inside A’s first-round block, A1. Its certificate bears acknowledgments from A, B and D. Even if D is the faulty participant, two correct validators have stored the block. If A temporarily becomes unreachable, B can still supply it. A recipient checks the retrieved bytes against the certified digest.

That certificate identifies a retrievable block under the assumed storage and communication behavior. It gives the warehouse a reason to keep investigating after A disappears. It supplies no relative position between the authorization and a cancellation in C1. Both can have valid certificates. At this stage the two messages are competing inputs to the ledger.

## What a later block remembers

Let the second-round blocks contain the following parent references. The letters identify validators, and the digits identify rounds. This graph is an original illustration using the four-validator rules.

| Second-round block | Certified first-round parents | Contains A1 in its history |
| --- | --- | --- |
| A2 | A1, B1, C1 | Yes |
| B2 | A1, B1, D1 | Yes |
| C2 | B1, C1, D1 | No |
| D2 | B1, C1, D1 | No |

A1 has exactly two second-round supporters. Every third-round block must reference three of the four possible second-round blocks. Any choice of three includes A2 or B2. Consequently every such third-round block has a path back to A1. This is a checkable property of the graph. Enumerating the four possible choices of three parents verifies it directly.

Now suppose the shared coin selects A1 as the wave’s leader. A validator that has the required wave information and both supporting blocks can commit it. A slower validator may initially know A2, C2 and D2. It sees only one direct supporter and can wait for more evidence. Its inability to commit immediately is compatible with another correct validator having committed.

The later paths explain why a lagging observer can recover the same history. Tusk also has a rule for walking backward through earlier elected leaders when a later leader commits, so that locally skipped leaders can receive their proper positions. The rule matters when validators have learned different portions of the graph.[^narwhal]

The cancellation inside C1 creates an additional ordering question. C1 and A1 occupy the same round, so neither has a causal path to the other. Committing A1 releases it and its causal past, which excludes C1. The cancellation gains a position through a later committed history. A deterministic traversal orders blocks released together, and the application processes their transactions in that agreed sequence. Drawing A1 to the left of C1 on a diagram would have no authority. A debugging tool should show the decided sequence number beside each freight instruction.

## The graph is a record of communication

DAG-Rider, the earlier research on which Tusk builds, formalizes a useful distinction between reliable broadcast and atomic broadcast. Reliable broadcast controls which message a participant can contribute at a given position. Atomic broadcast adds a common delivery order. Its network model permits unbounded delivery delays while requiring messages between correct participants eventually to arrive. Its randomized progress argument uses a shared coin with explicit agreement and unpredictability properties.[^dagrider]

Apply that model to the freight desk. A very slow response from B does not establish that B discarded A1. The driver cannot convert an expectation about progress into a five-second departure guarantee. An operations team can nevertheless measure the delay it actually experiences and set a business deadline. If the pickup decision has not arrived by that deadline, the driver needs a defined waiting procedure.

The case also separates causal history from physical time. A parent link means one protocol object incorporates evidence about another. A pickup event photographed at 10:00 could arrive after a cancellation entered at 10:01 because the driver had poor connectivity. The ledger can order their submissions consistently. Deciding whether the cancellation applies retroactively requires an application rule about event time, authority and acceptable evidence.

## Read the experiment at the point it stops

The EuroSys 2022 study reports roughly 160,000 transactions per second for Tusk at about three seconds of latency in its wide-area benchmark. The measurements used 512-byte transactions and AWS machines. The authors explicitly leave an execution engine capable of matching the ordering rate to subsequent work.[^benchmark]

For the freight service, a capacity test would therefore need its actual instructions. A pickup may require checking a signature, reading the current consignment record and checking whether an authorization has already been consumed. One batch can contain many updates to the same busy warehouse. The rate at which the agreement layer orders those bytes leaves the application with a separate processing budget.

Suppose, purely for planning, that ordering sustains 100,000 instructions per second but the freight database applies 40,000. At a steady arrival rate of 60,000, the application backlog grows by 20,000 every second. After one minute it has accumulated 1.2 million unapplied instructions. Increasing dissemination capacity would leave that queue growing at the same rate. The measurement that matters to the driver ends when the pickup decision becomes usable.

The authors’ public implementation includes benchmark machinery and identifies itself as research software. Its repository records that it was designed for experiments and modification, which gives a reader a practical starting point for examining the reported measurements.[^code]

For a disputed pickup, the useful record contains the submitted bytes, their availability certificate, the graph evidence that led to their position, and the application result at that position. An operator can then locate the delay or disagreement precisely enough to decide whether the driver should wait, retrieve missing data, or investigate the warehouse’s authorization policy.

[^narwhal]: George Danezis, Lefteris Kokoris-Kogias, Alberto Sonnino and Alexander Spiegelman, [*Narwhal and Tusk: A DAG-based Mempool and Efficient BFT Consensus*](https://arxiv.org/pdf/2105.11827), EuroSys 2022, §§3.1 and 5, particularly the direct and recursive commitment rules. The freight example and its parent sets are illustrative.
[^dagrider]: Idit Keidar, Eleftherios Kokoris-Kogias, Oded Naor and Alexander Spiegelman, [*All You Need is DAG*](https://arxiv.org/pdf/2102.08325), PODC 2021, §§2–5, for the communication model, broadcast definitions and shared-coin assumptions.
[^benchmark]: Danezis et al., [*Narwhal and Tusk*](https://arxiv.org/pdf/2105.11827), §§7–8. The 60,000-arrival backlog example is an independent calculation with invented rates.
[^code]: The authors’ [Narwhal and Tusk implementation](https://github.com/facebookresearch/narwhal), repository overview and benchmark documentation.
