---
title: "Why a Smaller Paxos Write Quorum Makes Failover Harder"
subtitle: "Follow one accepted value through a change of leader, then compare two outages that remove the same number of machines."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [paxos, quorum-systems, fault-tolerance]
excerpt: "Follow one accepted value through a change of leader, then compare two outages that remove the same number of machines."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: true
---

{% include research-revision.html slug="flexible-paxos" %}

Eight machines keep a replicated log. The engineer on call sees five healthy machines, including the leader. New entries continue to appear. She restarts the leader for maintenance and the log stops advancing. The restarted machine rejoins the other four, but the cluster still waits. What did the restart change?

In this hypothetical deployment, the established leader needs three acceptors to choose an entry. A replacement leader must contact six acceptors to establish a new ballot. Five responders can satisfy the first rule and cannot satisfy the second. Calling this an “eight-node cluster that tolerates failures” leaves out precisely the information the engineer needed. Flexible Paxos gives us a way to derive those two numbers and to determine what their difference costs.[^fp]

## Follow one value through a change of ballot

Consider one log slot. A proposal has a ballot number and a value. Ballots are unique and ordered. The proposer for a ballot sends at most one value for that slot. Acceptors follow the protocol, can crash, and preserve the required records across restarts. The membership and quorum rules are fixed throughout this example. These assumptions matter because a machine that forgets a promise can appear responsive while invalidating the reasoning behind a decision.[^lamport]

A new proposer begins **phase one** by asking acceptors to promise that they will reject older ballots. Their replies also report the last ballot and value they accepted for the slot, if any. From a permitted group of replies, the proposer takes the value attached to the highest reported accepted ballot. If all report an empty slot, it can pick a fresh value. In **phase two**, it sends its proposal to acceptors. The value becomes chosen once a permitted phase-two group accepts it. The leader might crash before learning that this happened. Recovery still has to preserve the choice.[^lamport]

Imagine that A, B and C accept a command to assign work item 91 to the west queue at ballot 14. That triple is a permitted phase-two group. None of the three sees the other two acknowledgments. The leader crashes before notifying any learner. At ballot 15 the new proposer receives six promises from C, D, E, F, G and H. C reports the west-queue command. The other five report no acceptance. The proposer must carry the command into ballot 15 even though its six replies contain no proof that ballot 14 ever finished.

C has two jobs in this example. Its acceptance carries information forward when ballot 14 got there first. Its promise to ballot 15 blocks its own later participation in ballot 14 when the prepare got there first. Since every allowed phase-two triple meets the six responders, a lower ballot that still needs to assemble a triple cannot collect a fresh, independent decision around all six promises. If some responders report higher intervening ballots, the value-selection rule uses the highest report. The proof proceeds by ballot order to show how an earlier choice is preserved across those intervening ballots.[^proof]

## Derive the thresholds

Suppose any group of at least $$q_1$$ acceptors may finish phase one and any group of at least $$q_2$$ may finish phase two, all drawn from the same $$N$$ acceptors. The smallest possible intersection has size $$\max(0,q_1+q_2-N)$$. One way to see this is to select the first group and place as many members of the second as possible among the $$N-q_1$$ outsiders. The second group must put at least one member inside the first exactly when

$$
q_1+q_2>N.
$$

For eight acceptors, six plus three gives a minimum intersection of one. By comparison, two groups of five overlap by at least two. The extra witness can be useful for other purposes. The crash-fault agreement argument for this version of Paxos needs one. Two phase-two groups may even be disjoint. Within one ballot the proposer supplies the same value for a slot to both groups. Across ballots the new phase-one group provides the necessary link.[^fp]

| Allowed thresholds with eight acceptors | Reachable acceptors needed for a fresh ballot | Reachable acceptors needed for an established ballot |
| --- | ---: | ---: |
| Majority in both phases | 5 | 5 |
| Smaller phase two at the same phase-one size | 5 | 4 |
| More work when changing leader | 6 | 3 |

Each column describes the ability to assemble a group from the proposer's location. The last column assumes a leader that already completed phase one for the relevant slots and has not been preempted. A path to every required responder, durable acceptance and enough time free of competing ballots also matter. A node reported healthy from a monitoring server can still be unreachable from the proposer. Conversely, starting a new ballot can interrupt a working leader even if the new candidate never collects enough promises to finish.

For a quick boundary check, change the last row to five and three. Select A, B and C as the acceptance group. D, E, F, G and H now form a permitted phase-one group that missed all three. A new proposer could receive five empty replies despite an earlier chosen value. The missing intersection is a property of the rule itself. The fact that two particular groups happened to overlap in last week's operations supplies no guarantee for tomorrow's choices.[^revised]

## Place the machines before trusting a latency estimate

Suppose the eight hypothetical durable acknowledgment times from the leader are 2, 4, 8, 11, 26, 39, 61 and 82 milliseconds. Each interval begins when the leader sends the requests and ends when a particular reply returns after persistence. Assume it sends to all eight at once. A phase-two threshold of five is satisfied at 26 milliseconds. A threshold of three is satisfied at 8 milliseconds. The calculation simply selects the fifth or the third completion from one illustrative trace.

There are two immediate limits. First, responding to the client can require further work, especially if the request needs the state machine's output and earlier slots have not been applied. Second, sending to all eight keeps the outbound message count at eight. A leader that sends only to its three preferred machines might reduce traffic, but then a slow member of that set matters until it tries an alternative. Any performance comparison should specify the send policy as carefully as the acknowledgment threshold. Quoracle's researchers distinguish a quorum system from its strategy for selecting quorums, and show how heterogeneous machines and workload mix enter the performance model.[^quoracle]

Now place the three fastest acceptors in one building. If that building loses power, five acceptors survive elsewhere. A surviving leader with an established ballot might still choose further entries with those five. A replacement that must start a fresh ballot needs six. In particular, if the failed building held all three witnesses to an earlier choice, the survivors cannot safely infer what the missing machines accepted. This is a good reason to model an outage by *which acceptors remain mutually reachable*, as well as by how many processes have crashed. Raising the number of machines within one failure domain can make a stable-leader latency chart more attractive while leaving the desired failover unavailable.

A maintenance plan can make the distinction testable. For each proposed outage, mark the machines the current leader can reach, then repeat the exercise from a realistic successor. First ask whether the current ballot can choose another command. Next ask whether the successor can complete a new ballot and recover earlier slots. Finally, ask how long the application will wait for any missing earlier prefix before reporting a usable result. Recording one aggregate “cluster up” signal would combine three different observations.

## An exercise with six machines and structured quorums

Consider a different fixed deployment with six acceptors arranged in two rows. The top row is A, B, C. The bottom row is D, E, F. A phase-one quorum is either complete row. A phase-two quorum is any complete vertical pair, so the choices are AD, BE and CF. Every row meets every pair exactly once. Here a three-member group and a two-member group suffice even though their sizes sum to less than six. The membership restrictions supply the intersection.[^grid]

If A and E disappear together, can the current leader choose a new value? Can a successor complete phase one? Now replace that outage with the loss of A and B.

**Answer.** After losing A and E, the vertical pair CF survives. Neither row is complete. The current leader can complete phase two if it still holds its ballot, while a successor cannot complete phase one. After losing A and B, CF still survives and the bottom row DEF is complete. Both phases have a possible quorum. The failure count stayed at two. Only the location of the unavailable machines changed. This is the check to perform on a real design while its network layout and maintenance schedule are still on the table.

[^fp]: Heidi Howard, Dahlia Malkhi and Alexander Spiegelman, [Flexible Paxos: Quorum Intersection Revisited](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.OPODIS.2016.25), OPODIS 2016, §§2–4.2. The phase definitions and simple quorum families are from the paper. The eight-machine trace and numbers are illustrative.
[^lamport]: Leslie Lamport, [Paxos Made Simple](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), 2001, §§2.2–2.5 and 3, on promises, value selection, durable state, and applying the algorithm to replicated logs.
[^proof]: Howard, Malkhi and Spiegelman, [§5, proof of safety](https://drops.dagstuhl.de/storage/00lipics/lipics-vol070-opodis2016/LIPIcs.OPODIS.2016.25/LIPIcs.OPODIS.2016.25.pdf), and Heidi Howard, [Distributed Consensus Revised](https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-935.pdf), §4.1.2, for the intersection step in the safety argument.
[^revised]: Heidi Howard and Richard Mortier, [Relaxed Paxos: Quorum Intersection Revisited (Again)](https://doi.org/10.1145/3517209.3524040), PaPoC 2022, abstract and introduction. Their further weakening uses evidence from earlier rounds. The threshold exercise here concerns ordinary fixed-family Flexible Paxos.
[^quoracle]: Michael Whittaker, Aleksey Charapko, Joseph M. Hellerstein, Heidi Howard and Ion Stoica, [Read-Write Quorum Systems Made Practical](https://mwhittaker.github.io/publications/quoracle.pdf), PaPoC 2021, §§2.2–3. Its performance vocabulary applies to quorum selection. Application reads in Paxos have separate correctness requirements.
[^grid]: Howard, Malkhi and Spiegelman, [Flexible Paxos](https://doi.org/10.4230/LIPIcs.OPODIS.2016.25), §4.3, for structured grid quorums. The paired outage cases above are worked examples.
