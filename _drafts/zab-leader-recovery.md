---
title: "Which Writes Survive a ZooKeeper Leader Crash?"
subtitle: "Two writes reach different sets of disks. Follow the next ZooKeeper majority to see which write must survive and why a lost reply leaves the other uncertain."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: development
tags: [zookeeper, atomic-broadcast, crash-recovery]
excerpt: "Two writes reach different sets of disks. Follow the next ZooKeeper majority to see which write must survive and why a lost reply leaves the other uncertain."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A radio producer creates a schedule in ZooKeeper and gets a success response. She then marks the schedule ready for the transmitter. This time the connection drops before a reply arrives. The engineer restarting the service finds two log files that contain both updates, a third with only the schedule creation, and two that contain neither. Which version is the new leader allowed to serve?

The first update must survive. The second can have either fate, depending on which machines take part in recovery. Yet every replica that eventually serves the “ready” schedule must also have the schedule it refers to. ZooKeeper Atomic Broadcast, or Zab, was designed around this dependency. Its leaders can have several changes in flight at once. When leadership changes, they have to agree on the sequence of changes that gives the next write its meaning.[^zab]

## Why a primary needs a history

An ordered service can replicate commands and let every machine calculate the effects. ZooKeeper’s design puts part of that calculation at the primary. The primary processes an operation and proposes the resulting state change. It may already have used an earlier pending change when preparing a later one. In the radio example, it can prepare a change to the newly created schedule before every replica has heard of its creation. Delivering that second change on its own would leave a replica trying to update an object it has never seen.[^service]

Zab gives each change a transaction identifier, or *zxid*. For this example, write the identifier as a pair consisting of a leadership epoch and a counter within that epoch. The change that creates the schedule is (7, 41). The change that marks it ready is (7, 42). A follower records proposals in order on stable storage before acknowledging them. Acknowledging a proposal tells the leader something about the follower’s disk. Delivering the change to the application is a later event. The distinction makes it possible to keep several proposals moving at once.[^broadcast]

We will use five voting servers, A through E, a fixed membership, and ordinary majorities of three. All five start in the same established epoch. A is the leader. Servers follow the protocol, a disk retains an acknowledged record across a restart, and the network may delay messages. These assumptions describe crash recovery. A server that deliberately fabricates its history falls outside the example.[^system]

## The evidence left on five disks

A, B and C have durably accepted the creation of the schedule. A receives the required acknowledgments, commits the creation and replies to the producer. A and B subsequently record the ready flag, but A crashes before a third voter accepts it. D and E lag behind both transactions. Assume all five agree on the preceding history through (7, 40).

| Voter | Last part of its accepted log at the crash | Last zxid |
| --- | --- | --- |
| A, crashed | Create schedule, mark ready | (7, 42) |
| B | Create schedule, mark ready | (7, 42) |
| C | Create schedule | (7, 41) |
| D | Neither change | (7, 40) |
| E | Neither change | (7, 40) |

Now isolate B temporarily. C, D and E can elect C and establish a new epoch. C’s history ends with the creation. The other two catch up to that point, and a quorum acknowledges the new leader and its history. The new leader can prepare subsequent changes against a schedule whose ready flag has never been set. If B rejoins with its longer epoch-seven log, recovery can discard B’s extra entry and bring it into agreement. The former leader’s larger counter does not grant the old branch authority over an established later epoch.[^sync]

Run the same failure a second time, but let B, C and D form the recovery quorum while E is delayed. B brings both changes. With B as the eligible leader, the quorum can synchronize on that longer history. The ready flag then survives even though two servers alone could not have committed it before the crash. What gave the flag its standing was the later quorum’s adoption of that history. The producer’s desk displays the same connection error in both runs.[^phases]

There are exactly four ways to choose three of the four survivors. The groups BCD, BCE and BDE contain B and can adopt the ready flag. The remaining group, CDE, starts the new epoch with the creation alone. Every group has at least one of B or C, so every group has evidence of the creation. The fraction three out of four here is **a count of possible groups**. It gives no probability for which one an actual election will assemble. Timeouts, communication and which machines are available determine that.[^quorum]

## What the handover has to accomplish

The transaction that was on three disks is the easier one to account for. Two sets of three drawn from a population of five have at least one voter in common. Since the old accepting set was A, B and C, any new majority contains a member of that set. In this single-epoch example, all accepted logs are prefixes of the same old primary’s sequence. Selecting the most up-to-date eligible history from the new quorum must therefore preserve the creation.[^quorum]

A harder case is a replica returning with many entries from a much older primary. A rule that simply asks everyone for their longest log can give an obsolete branch a second life. The paper’s discovery phase ranks the relevant established epochs before using transaction positions within compatible histories. Its synchronization phase establishes the next primary with the selected starting history. Only then may that primary begin broadcasting new changes. Those rules carry the argument across multiple changes of leader.[^phases]

Apache’s Zab 1.0 description makes a useful implementation distinction. The abstract protocol can select a history from a member of the discovery quorum. The documented implementation tries to elect a candidate that already has the appropriate history, checks that against the responding peers, and can repeat the election if the check fails. During catch-up, a follower can receive missing transactions, truncate a divergent suffix, or install a snapshot. These are different ways to meet the same condition before service resumes. A follower showing fewer entries after catch-up can be exactly what correct recovery requires.[^sync]

## What the producer can learn after reconnecting

There are two questions at the station the next morning. “Did the cluster lose an acknowledged change?” can be answered from the promise attached to a successful write. “Did the request whose reply went missing take effect?” needs evidence about that particular request. Seeing a brief timeout settles neither question. Seeing the ready flag in one follower’s old transaction file establishes only that the follower recorded a proposal.[^client]

A concrete ZooKeeper recipe illustrates how applications handle the gap. A client creating a sequential node for a lock does not know the final node name until the service replies. If the server creates the node and then loses the reply, repeating the create blindly risks creating a second entry. Apache’s recipe puts a client-generated unique identifier in the requested name. On a recoverable error the client lists the parent’s children and looks for that identifier. The sequence suffix still serves the lock algorithm, while the identifier lets the client recognize its own earlier work.[^recipe]

The radio application could give a schedule revision its own stable identifier for the same reason. How it reads that identifier also matters. ZooKeeper’s documented ordinary reads can be served locally, so another client reading from a lagging server can briefly see an older value after a successful write. A monitoring screen that still shows the old schedule is a reason to ask which server supplied it and when. It is weak evidence for a claim that the agreed history changed.[^read]

The producer’s missing reply and the engineer’s two long logs are records of different events. Neither tells the whole story. The schedule creation survives every permitted recovery in the example. The ready flag survives precisely the illustrated recoveries that adopt the longer history. In both cases, when the transmitter finally sees “ready,” it can count on there being a schedule to transmit.

[^zab]: Flavio P. Junqueira, Benjamin C. Reed and Marco Serafini, [*Zab: High-performance broadcast for primary-backup systems*](https://www.cs.cornell.edu/courses/cs6452/2012sp/papers/zab-ieee.pdf), DSN 2011, introduction and sections III–IV. The station and disk histories are hypothetical.

[^service]: Patrick Hunt, Mahadev Konar, Flavio P. Junqueira and Benjamin Reed, [*ZooKeeper: Wait-free coordination for Internet-scale systems*](https://www.usenix.org/legacy/event/atc10/tech/full_papers/Hunt.pdf), USENIX ATC 2010, section 4.1, on preparing changes while earlier requests are pending.

[^broadcast]: [Zab paper, broadcast and durable acceptance, section IV](https://www.cs.cornell.edu/courses/cs6452/2012sp/papers/zab-ieee.pdf#page=6). Apache’s [Zab 1.0 description, phase 3](https://cwiki.apache.org/confluence/spaces/ZOOKEEPER/pages/24189846/Zab1.0) gives the corresponding proposal, acknowledgment and commit messages.

[^system]: [Zab paper, system model and assumptions, section II](https://www.cs.cornell.edu/courses/cs6452/2012sp/papers/zab-ieee.pdf#page=2).

[^sync]: Apache ZooKeeper, [Zab 1.0, “Establish an epoch” and “Sync with followers”](https://cwiki.apache.org/confluence/spaces/ZOOKEEPER/pages/24189846/Zab1.0). The document explains election checks and the roles of DIFF, TRUNC and SNAP.

[^phases]: [Zab paper, discovery and synchronization](https://www.cs.cornell.edu/courses/cs6452/2012sp/papers/zab-ieee.pdf#page=6), including the distinction between a prospective leader and an established primary.

[^quorum]: Apache ZooKeeper, [ZooKeeper Internals, quorums and atomic broadcast](https://zookeeper.apache.org/doc/r3.9.3/zookeeperInternals.html). The four survivor groups and their histories are enumerated from the table above.

[^client]: Apache ZooKeeper, [Programmer’s Guide, consistency guarantees and communication errors](https://zookeeper.apache.org/doc/r3.10.0/developer/programmers-guide/consistency-guarantees/).

[^recipe]: Apache ZooKeeper, [Recipes and Solutions, “Recoverable Errors and the GUID”](https://zookeeper.apache.org/doc/r3.8.5/recipes.html), in the lock recipe.

[^read]: Apache ZooKeeper, [ZooKeeper Internals, “Consistency Guarantees”](https://zookeeper.apache.org/doc/r3.9.3/zookeeperInternals.html), on linearizable writes and sequentially consistent reads.
