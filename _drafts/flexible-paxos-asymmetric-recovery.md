---
title: "When Flexible Paxos Needs Four Replicas to Recover"
subtitle: "A laboratory scheduler accepts writes through pairs of replicas. A failed leader reveals why its recovery path requires four, with every quorum intersection checked."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["flexible-paxos", "quorums", "leader-recovery"]
excerpt: "A laboratory scheduler accepts writes through pairs of replicas. A failed leader reveals why its recovery path requires four, with every quorum intersection checked."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A laboratory records reservations for an expensive beamline on five replicas. During a network outage, its leader continues accepting reservations with help from one other replica. Later, three machines are communicating again, yet a replacement leader cannot finish recovery. The dashboard’s replica count has improved while the service has stopped.

Flexible Paxos makes this combination possible. Heidi Howard, Dahlia Malkhi and Alexander Spiegelman showed that Paxos can use different quorum families for its two phases. Every recovery quorum must intersect every replication quorum. Quorums within the same phase need not intersect. With unrestricted quorums of fixed sizes, the condition is *q₁ + q₂ > N*.[^flexible]

For the laboratory, choose *N = 5*, *q₁ = 4* and *q₂ = 2*. These numbers describe a deliberate operational trade-off. The following incident is an original worked example, not a reported deployment or a reproduction of the paper’s benchmark.

## Count the sets before changing the service

Call the acceptors A, B, C, D and E. An acceptor is the role that durably records protocol promises and accepted proposals. Replicas can also host the leader and application. Assume fixed membership, unique increasing ballot numbers, correct software, durable state across restarts and failures that stop or delay processes. This example does not tolerate dishonest replicas inventing votes or discarding their promises.

In phase one, a prospective leader obtains promises for a ballot and reports of previously accepted proposals. It must carry forward the value attached to the highest accepted ballot reported for a log position. If none is reported, it may propose a new value. Phase two obtains durable acceptances. Acceptor promises prevent an older ballot from being accepted after a newer promise.[^rules]

There are exactly five minimal recovery quorums: ABCD, ABCE, ABDE, ACDE and BCDE. There are ten minimal write quorums: AB, AC, AD, AE, BC, BD, BE, CD, CE and DE. Larger responding sets also contain a sufficient quorum.

The table enumerates all fifty combinations. Each cell names the replicas common to that write pair and recovery set. Thus “AB” means both A and B participate in both sets.

| Write pair | ABCD | ABCE | ABDE | ACDE | BCDE |
| --- | --- | --- | --- | --- | --- |
| AB | AB | AB | AB | A | B |
| AC | AC | AC | A | AC | C |
| AD | AD | A | AD | AD | D |
| AE | A | AE | AE | AE | E |
| BC | BC | BC | B | C | BC |
| BD | BD | B | BD | D | BD |
| BE | B | BE | BE | E | BE |
| CD | CD | C | D | CD | CD |
| CE | C | CE | E | CE | CE |
| DE | D | E | DE | DE | DE |

None of the cells is empty. Twenty contain one replica and thirty contain two. A short enumeration of the five four-element subsets and ten two-element subsets verifies those totals. The simpler argument is that a recovery set excludes only one replica, so it cannot exclude both members of a write pair.

The write pairs themselves have fifteen disjoint unordered pairings. AB and CD are one example. Their disjointness is permitted because a later ballot obtains the necessary connection through phase one. Within one ballot, the leader must issue only one value for each position. Allowing it to send competing values to AB and CD would break the protocol even though the cross-phase table remains correct. The authors’ specification represents quorum intersection and proposal rules separately.[^model]

## Follow a reservation through an interrupted reply

Replica A hosts the leader at ballot 41. It has completed phase one with ABCD. No acceptor reported an earlier proposal for log position 204, so A proposes the command “assign run 782 to team Orion.” A and B persist that command at ballot 41. This pair is a complete phase-two quorum, so the command is chosen.

Now suppose C, D and E become unreachable. A and B can still form a write quorum. Provided A remains the established leader and neither acceptor has promised a higher ballot, it can continue recording commands at positions covered by its completed preparation. The laboratory may temporarily operate with only two responsive machines.

That statement depends on protocol history. Starting two freshly installed machines would not establish a leader. Nor can the operator erase a promise to make an old leader usable again. A health display needs to distinguish a running prepared ballot from an attempt to establish a replacement.

Next A stops before the client receives its reservation reply. C and D recover, while E remains unreachable. B, C and D can communicate. B reports the reservation at position 204, but only three acceptors are available. They cannot complete the configured four-member recovery quorum.

The client’s timeout leaves its request unresolved from its own perspective. It does not reverse the two durable acceptances. B’s surviving record is important evidence, although a single report does not establish whether the earlier leader collected a complete quorum. Recovery must handle both possibilities: a proposal might have reached only B, or it might have been chosen by AB immediately before A disappeared.

Finally E returns. The candidate can collect phase-one responses for ballot 42 from BCDE. B reports the ballot-41 reservation. In this trace the other three report no accepted value at position 204. The candidate therefore proposes the same reservation at ballot 42. C and D accept it, forming a new write quorum disjoint from AB.

The old and new write pairs share no member, but B links the old pair to the new recovery set. The reservation survives. A client retry should retain an application request identifier so that resolving the uncertain response does not turn into an additional reservation request at another position.

## What the stopped recovery protects

An operator might propose lowering the recovery requirement to three during the outage. Enumerate that alternative. There are ten three-member recovery sets, and each has a disjoint two-member complement. ABC misses DE entirely. Those ten missing intersections are exactly the evidence the original design required recovery to obtain.

To see the consequence, imagine DE had chosen a reservation at an earlier ballot. ABC has never accepted it. A new candidate querying only ABC could see empty reports and propose a conflicting command, which AB then accepts. Both commands would have sufficient write pairs. The emergency change has removed the connection between an earlier decision and the replacement leader.

With the four-member rule intact, losing both holders of a chosen value leaves at most three other acceptors. Recovery stops before those empty reports can authorize a replacement value. Recovering durable state, restoring communication or executing a separately justified reconfiguration procedure requires operational work. A shorter quorum count does not supply the missing evidence.

Safety therefore concerns the permanence of a chosen command under the model. Liveness concerns whether the protocol can reach another decision. Even with sufficient responsive acceptors, competing candidates can repeatedly preempt one another. Progress needs a leader that can finish its exchanges without continuing interference, along with delivery of the necessary messages.[^progress]

## Measure the phase the laboratory actually uses

Consider an invented response-time vector of 2, 4, 18, 23 and 41 milliseconds. Each number measures time from a leader’s request to a durable acceptor reply, with no failures or competing ballots. Sending to all five and waiting for the required count gives 4 milliseconds for a two-member write quorum and 23 milliseconds for four-member preparation. A three-member quorum would wait 18 milliseconds in either phase.

These order statistics explain why a stable leader could benefit from the asymmetric choice. They exclude client communication, application execution, queueing and time spent detecting a failed leader. They also assume that the measured replies arrive independently of additional bottlenecks. Counting fewer replies establishes no universal throughput multiplier.

For maintenance planning, four responsive acceptors provide one possible minimal recovery set and six write pairs. Three provide three write pairs and no recovery set. Two provide one write pair and no recovery set. The latter states are useful only while an appropriate prepared leader remains usable.

The laboratory should consequently test failure sequences, not just isolated replica failures: prepare a leader, lose three acceptors, accept a reservation, interrupt its reply, restore two acceptors and attempt replacement. The record to inspect includes ballot numbers, durable promises, accepted values and the exact responding sets. That trace explains both why the reservation remains protected and why a service with three healthy machines may still need to wait.

[^flexible]: Heidi Howard, Dahlia Malkhi and Alexander Spiegelman, [*Flexible Paxos: Quorum Intersection Revisited*](https://drops.dagstuhl.de/storage/00lipics/lipics-vol070-opodis2016/LIPIcs.OPODIS.2016.25/LIPIcs.OPODIS.2016.25.pdf), OPODIS 2016, published in LIPIcs 70 in 2017, §§3–5, particularly §4.1 on simple quorums. The five-replica incident, complete intersection table and response-time vector are original illustrations.
[^rules]: Leslie Lamport, [*Paxos Made Simple*](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), 2001, §§2.1–2.2 and 2.5, for the crash/restart model, durable state and value-selection rule. This article changes the quorum families using Flexible Paxos while retaining those proposal and promise obligations.
[^model]: The authors’ [Flexible Paxos TLA+ specification](https://github.com/fpaxos/fpaxos-tlaplus/blob/main/FPaxos.tla), especially `QuorumAssumption`, `Phase2a`, `Phase2b` and `Safety`. The local arithmetic check enumerates sets and checks the illustrative trace. It does not model-check an implementation.
[^progress]: Lamport, [*Paxos Made Simple*](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), §2.4, on competing proposers and the distinguished proposer needed for progress. See also Howard et al., §3, for the different availability requirements during a stable ballot and leader replacement.
