---
title: "Why a Deleted Item Comes Back After Two Offline Edits"
subtitle: "Trace two versions of a packing list to see what their counters reveal, how a merge can undo a deletion, and where dotted version vectors help."
author: guillaume-lauzier
date: 2026-12-07 00:03:00 +0300
last_modified_at: 2026-12-07
section: development
tags: [replication, distributed-systems, version-vectors, causal-order]
excerpt: "Two people edit a packing list offline. Follow their version counters to see how a deleted tripod reappears and which merge rule keeps it off the list."
license: CC-BY-SA-4.0
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

A field crew shares a packing list. Before a trip, Noor takes the tripod off the list because the venue will supply one. Across town, Eli adds a spare battery to a copy that still includes the tripod. Both devices save successfully. When the crew next opens the list, the tripod is back. Which save failed?

Both saves can survive intact and still produce that result. In their 2007 Dynamo paper, Amazon's engineers described a similar consequence for shopping carts. Their application preserved additions when it reconciled different versions of a cart, and a customer could see a removed item reappear. The example below uses an invented packing list and two offline devices to work through how that can happen.[^dynamo]

## What each editor had seen

Suppose the list tracks writes by two devices, A and B, each with a persistent identity and a counter for this list. Write the version as a pair in the order (A, B). A component of two means the version includes that device's first two writes. Before either edit, both devices have seen A's first write and no writes from B. They store the same list at version `(1,0)`.

| Action | Version | Items on that device |
| --- | --- | --- |
| Both devices start from the shared copy | `(1,0)` | Cable, tripod |
| Noor removes the tripod on A | `(2,0)` | Cable |
| Eli adds the battery on B | `(1,1)` | Battery, cable, tripod |

To check whether a version includes another's history, compare corresponding counters. The first version precedes the second if every counter in the first is less than or equal to its counterpart and at least one is smaller. Both edited versions include the starting version. Comparing the edits with each other gives a different result. A's counter is higher in Noor's version, while B's is higher in Eli's. The histories are *concurrent*. Eli might have pressed Save an hour after Noor. The comparison tells us his edit was based on a copy that had never received hers. The [guide to Lamport’s happened-before relation](https://onconsensus.com/papers/time-clocks-and-the-ordering-of-events/) works through that distinction using messages between processes.

## What goes back in the bag

Imagine the application combines the two lists by taking every item that appears in either copy. The result is battery, cable and tripod. The crew gets its spare battery and carries an unnecessary tripod. Another possible rule is a three-way merge using the shared starting list. Against that base, only Noor changed the tripod's membership, and only Eli changed the battery's. Applying those independent changes yields battery and cable. This rule needs the base, or equivalent records of the changes. The two counter pairs tell us that edits branched, but contain no item names or operations.

Either result can be saved with the same causal history. Suppose A has now read both versions, reconciles them, and records a fresh write. The component-wise maximum of the inputs is `(2,1)`. After A increments its own counter, the saved result is `(3,1)`. An old copy of Eli's `(1,1)` arriving tomorrow is already covered. Someone debugging the reappearing tripod needs the application's merge rule alongside the vectors to explain what the crew actually saw.

## Two edits can arrive at one server

The arithmetic changes subtly when devices carry the context they read but servers assign the version identifiers. Suppose two clients both read a list whose history includes writes 1 through 8 from server S. Their requests arrive at S in sequence. It gives the first new write identifier 9 and the second identifier 10. Client two still edited the copy from write 8. Recording its version simply as “through 10” would silently include write 9 in the history of an edit that never saw it.

A *dotted version vector* keeps the context a client observed and the identifier of its new write together. In this example the first history is “through 8, plus 9”. The second is “through 8, plus 10”. The second can express the gap at 9. The server can therefore retain both values for reconciliation even though it issued their identifiers one after the other. Preguiça and colleagues develop this representation for replicated key-value stores in which servers register updates on behalf of clients.[^dots]

## A test for the promise made to the crew

Run the table twice, delivering the edits in opposite orders. For a product that promises to preserve independent item changes, both runs should end with battery and cable. Then redeliver Eli's old copy after the reconciled version has been saved. The tripod should stay off the list. Finally, have Eli read the reconciled list and deliberately add the tripod. That edit should succeed. A rule that suppresses every future appearance of a deleted item would pass the duplicate-delivery test and still fail the person packing the bag.

These expectations assume the devices preserve their counters, transmit the context they actually read and retain enough history to compare versions. Restoring a device from backup and reusing an identifier for a different write breaks that arithmetic. The Dynamo authors also describe a limit on clock size that discards older entries and can make ancestry harder to determine.[^dynamo] A product promising that a deliberate re-addition will survive needs to test what happens after a device has been offline long enough to encounter that limit.

[^dynamo]: Giuseppe DeCandia and colleagues, [*Dynamo: Amazon’s Highly Available Key-value Store*, full paper](https://assets.amazon.science/ac/1d/eb50c4064c538c8ac440ce6a1d91/dynamo-amazons-highly-available-key-value-store.pdf#page=6), SOSP 2007. Section 4.4 describes shopping-cart reconciliation, version ancestry, and clock truncation. Figure 3 follows concurrent writes and a subsequent reconciliation through different storage nodes.

[^dots]: Nuno Preguiça, Carlos Baquero, Paulo Sérgio Almeida, Victor Fonte and Ricardo Gonçalves, [*Dotted Version Vectors: Efficient Causality Tracking for Distributed Key-Value Stores*, full paper](https://gsd.di.uminho.pt/members/vff/dotted-version-vectors-2012.pdf). Section IV and Figure 4 define the dot and causal context. Section V describes how a replica registers a new update using the context supplied by its client.
