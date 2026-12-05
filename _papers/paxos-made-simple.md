---
title: "Paxos Made Simple"
slug: paxos-made-simple
paper_authors: ["Leslie Lamport"]
venue: "ACM SIGACT News 32(4), pp. 51–58"
year: 2001
paper_url: "https://lamport.azurewebsites.net/pubs/paxos-simple.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-05
deck: "How promises, proposal numbers, and overlapping quorums let a group preserve one decision through crashes and delayed messages."
key_results:
  - "Paxos separates **safety**—preserving a decision—from **liveness**—eventually reaching one."
  - "A new proposal must respect evidence from earlier proposals; a majority alone is not a complete safety argument."
  - "Single-value agreement becomes useful for services when combined with an ordered log, recovery, and a stable leader."
tags: [consensus, paxos, classical, replication]
math: true
corrections:
  - date: 2026-12-05
    note: "Corrected the scope of a prepare promise in the reading guide. A higher-numbered prepare quorum can finish before an older proposal becomes chosen. Earlier acceptances still count, and an acceptor outside the new quorum can subsequently accept the older proposal. The new proposer must adopt the value of the highest-numbered accepted proposal reported in its prepare responses. The prior wording is quoted beside the correction."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
---

{% include research-revision.html slug="paxos-made-simple" %}

## What problem are we solving?

Imagine three servers managing the last available seat on a train. Two customers request it at almost the same time. Copying requests to every server is insufficient: servers can receive them in different orders. We need a rule that prevents the system from confirming the seat to both customers.

The **state machine approach** runs the same deterministic program on several servers, starting from the same state and processing the same ordered commands. Deterministic means identical inputs produce identical results. Consensus supplies agreement about that order; application rules decide whether a reservation succeeds.[^state-machine]

Lamport first reduces this to one position in the order: choose one proposed value. Keeping that smaller problem in view makes the paper easier to follow. A **log slot** is a numbered position for a command; a **ballot**, or proposal number, identifies an attempt to decide it. Many ballots may concern the same slot.[^moderately]

## Vocabulary before the protocol

| Term | Meaning |
| --- | --- |
| Proposer | Suggests a value and coordinates an attempt to choose it. |
| Acceptor | Records promises and accepted proposals. |
| Learner | Finds out which value was chosen. |
| Quorum | A set of participants large enough to satisfy the protocol's decision rule. |
| Accepted | One acceptor recorded a proposal. |
| Chosen | A proposal obtained the required quorum of acceptances. |

These are roles; one server can perform several. In the basic majority version, a chosen value must remain the value of every later successful proposal for that slot.[^simple]

Paxos assumes processes follow the protocol until they stop, and that required state survives recovery. It permits unreliable communication but does not defend against participants inventing votes or deliberately misreporting their records. Adding machines without defining who is an acceptor does not increase the legitimate voting population.[^practical]

## The two phases

1. **Prepare and promise.** A proposer selects a unique, higher proposal number. Acceptors that can promise not to accept lower-numbered proposals return their highest previously accepted proposal, if any.
2. **Propose and accept.** After enough promises, the proposer uses the value of the highest-numbered accepted proposal reported. If none was reported, it may select a new value. Acceptors accept unless a newer promise prevents it. A majority of acceptances chooses the value.[^simple]

> **Earlier wording, superseded 5 December 2026.** “The promise prevents an older attempt from completing behind the new proposer's back; the adoption rule preserves decisions that may already exist.”

A promise governs the acceptor that sends it. That acceptor must refuse any *newly arriving* request to accept a lower-numbered proposal. Its earlier acceptances still count. Phase 1 therefore asks the acceptor to report its highest accepted proposal as well as promise future behavior.[^simple]

## Worked example: a new proposer inherits an answer

Use three acceptors, A, B, and C. A quorum contains two. For one slot, let `blue` and `red` stand for competing commands. The following is an illustrative execution of the proposal-adoption rule.[^practical]

| Step | A | B | C |
| --- | --- | --- | --- |
| Proposal 7 is accepted | `(7, blue)` | `(7, blue)` | No accepted proposal |
| A becomes unreachable | Unreachable | `(7, blue)` | No accepted proposal |
| Proposal 8 prepares with B and C | — | Reports `(7, blue)` | Reports none |
| Proposer sends phase 2 requests for ballot 8 | — | Sent `(8, blue)` | Sent `(8, blue)` |

At the first step, two acceptors have accepted the same proposal, so `blue` is chosen. The proposer might crash before telling a learner. That changes who knows the answer, not whether a decision occurred.

A replacement contacting B and C cannot choose `red` merely because C has no record. B supplies evidence of `blue`, and the highest accepted proposal reported by this quorum is 7. Proposal 8 therefore carries `blue`. Sending the requests does not guarantee that either one arrives.

To check the arithmetic yourself, list the possible majorities: `{A,B}`, `{A,C}`, and `{B,C}`. Every pair overlaps. Then ask what would happen if the shared acceptor could forget its history or report a fabricated value. The overlap would still exist, but its protective purpose would disappear. This is why quorum intersection, durable protocol state, and the proposal rules belong in one argument.

### Can proposal 7 become chosen after phase 1 of proposal 8?

Yes. Keep the same three acceptors and change the delivery order. Proposal 7 prepares with A and C and sends both a request to accept `blue`. A accepts. The request to C is still in transit. Proposal 8 now completes its prepare phase with A and B. A reports `(7, blue)` and B reports nothing, so proposal 8 must carry `blue`. At this instant only A has accepted proposal 7.[^delayed]

The delayed request next reaches C. C has promised only at number 7 and may still accept it. A and C now form a majority for proposal 7, even though proposal 8 has finished preparing. If A and B then accept proposal 8, both proposal numbers reach a majority and both carry the same value. No participant broke a promise. The order of deliveries explains why adopting a previously accepted value is essential even when the new proposer lacks evidence that a majority has chosen it.[^delayed]

## Safety does not promise uninterrupted progress

**Safety** means conflicting decisions never occur under the model. **Liveness** means a decision eventually happens. The FLP result shows why a deterministic protocol cannot guarantee termination in every fully asynchronous execution when even one process may crash. A delayed message can be indistinguishable from a failed process; an unfortunate schedule can keep the system undecided.[^flp]

That does not mean useful consensus is impossible or that every execution stalls. It tells us to identify the extra conditions used for progress. In practice, a sufficiently stable proposer and enough reachable acceptors allow work to complete; repeated competing proposals can keep preempting one another. The multi-decree treatment develops these leader and progress mechanisms explicitly.[^moderately]

For a five-acceptor majority system, three responses form a quorum. Two unavailable acceptors still leave three. Three unavailable acceptors leave only two, so new decisions cannot normally proceed. Notice the distinction: insufficient responses explain a pause; they do not, by themselves, produce contradictory decisions. Permanently losing the records that the algorithm relies upon is a different failure.

## From one decision to a service

A service needs a sequence of commands, not one election. Multi-Paxos applies agreement across log slots and lets a stable leader reuse established leadership rather than repeat all setup work for every command. Replicas may learn decisions at different times; they must execute commands in the agreed order.[^moderately]

For the train example, suppose slot 20 contains “reserve for Ada” and slot 21 contains “reserve for Ben.” All replicas can process both commands consistently: the first succeeds, and the second returns “unavailable.” Agreement on commands does not imply every request must succeed. This is a useful way to separate the replication mechanism from the business rule.

The engineering boundary matters. *Paxos Made Live* describes how lost or corrupted persistent state can cause a recovering replica to contradict an earlier promise. Its implementation treats such a replica as non-voting while rebuilding safely. It also makes clear that an algorithm description leaves substantial recovery and operational work to a system implementation.[^live]

Before using a library, ask how it persists promises, restores snapshots, catches up a lagging replica, and changes membership. A new configuration must inherit the old configuration's decisions. Simply replacing the list of addresses is not a reconfiguration protocol.[^practical]

## A later decision can leave an earlier gap

A replicated log can contain a chosen command after a slot whose answer a replica has not learned. Lamport discusses this in section 3, including recovery that fills an unconstrained gap through consensus. Execution still follows the command sequence.[^simple]

Here is a separate hypothetical exercise. A warehouse has one available item after slot 60. Slot 61 is unresolved from the recovering replica's perspective. Slot 62 is known to contain `sell 2`, whose application rule accepts a sale only when enough inventory exists. Two possible histories explain why the replica must wait.

| Possible answer for slot 61 | Stock before slot 62 | Result of `sell 2` | Stock afterward |
| --- | ---: | --- | ---: |
| `add 3` | 4 | Accepted | 2 |
| A command that leaves inventory unchanged | 1 | Rejected | 1 |

The chosen command at slot 62 is identical in both rows. Its result depends on earlier application state. A server that executes it immediately against its local count of one has guessed the missing history. Another server could later learn `add 3`, execute the agreed order, and return a different outcome without either server having observed two chosen values for the same slot. The application integration, rather than the slot-agreement rule, caused the inconsistency.

The gap also needs a precise description. “I do not know what slot 61 contains” does not establish that nobody chose a value there. A recovering leader must gather the protocol's evidence. If its prepare phase constrains the value, it carries that value forward. If the completed prepare phase permits a fresh value, it may propose a command that changes nothing. That command must itself be chosen. Writing a local placeholder into the database does not establish agreement.

For example, suppose an earlier leader obtained a quorum of acceptances for `add 3` but disappeared before distributing the result. The replacement's job includes recovering that evidence. A user interface displaying an empty slot should therefore mean “unknown here” until the protocol justifies a stronger conclusion. This distinction is useful in operational tools, where a blank cell can otherwise look deceptively like permission to overwrite history.

To investigate an implementation, keep three observations separate. Record which slots the replica has evidence are chosen, the largest consecutive prefix the replica knows, and the last slot the application has executed. In the example, the first observation can include 62 while the other two remain at 60. These observations are compatible.

A focused recovery test would delay slot 61 while allowing the decision for 62 to arrive, then restart the leader and restore the missing evidence. The expected result is one agreed execution of the ordered commands. The test should check the inventory and the customer's response, because merely comparing the final logs would miss an early, incorrect reply. This is a proposed exercise, not a report of a test performed for this guide.

Continue with [correct reads and client histories](/feed/making-reads-correct-in-a-replicated-system) to connect the internal log to what a user can observe.

## What later research changes

Majorities are a convenient quorum construction, not the only possible one. *Flexible Paxos* shows that the critical intersection requirement is across the two phases. It permits different quorum sizes for leadership establishment and steady-state acceptance. A smaller acceptance quorum can make normal operation easier while making leadership replacement harder.[^flexible]

That tradeoff gives a practical reading question: which operation must remain available after the failures you expect—continuing under an established leader, or choosing a replacement? “How many failures does it tolerate?” is incomplete without specifying the phase and the failure model.

## Check your understanding

**One acceptor accepted a command. Is it chosen?** No. An individual acceptance does not demonstrate a quorum.

**A new proposer has a higher number. Can it replace an already chosen value?** No. Higher numbers coordinate attempts; the adoption rule carries the chosen value forward.

**A timeout occurred. Does that prove another server failed?** No. It is evidence of missing timely communication, not proof of a crash. Distinguishing delay from failure is central to the progress problem.[^flp]

## Reading route

Read Lamport's sections 2.1–2.2 for the single-value argument, then section 3 for the state-machine sketch. Work through the example above before attempting the invariants in *Paxos Made Moderately Complex*. For another presentation of replicated logs, continue to [Raft](/papers/in-search-of-an-understandable-consensus-algorithm/). To change the failure model from crashes to dishonest participants, read [PBFT](/papers/practical-byzantine-fault-tolerance/).

[^simple]: Leslie Lamport, [*Paxos Made Simple*](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), 2001, sections 2–3.
[^state-machine]: Fred B. Schneider, [*Implementing Fault-Tolerant Services Using the State Machine Approach: A Tutorial*](https://www.cs.cornell.edu/fbs/publications/SMSurvey.pdf), 1990.
[^moderately]: Robbert van Renesse, [*Paxos Made Moderately Complex*, author-hosted draft](https://www.cs.cornell.edu/home/rvr/Paxos/paxos.pdf). The [2015 ACM Computing Surveys version](https://doi.org/10.1145/2673577) is coauthored with Deniz Altinbuken; the linked draft is an earlier presentation.
[^practical]: David Mazières, [*Paxos Made Practical*](https://www.scs.stanford.edu/~dm/home/papers/paxos.pdf), 2007, proposal protocol, state-machine replication, and group membership.
[^flp]: Michael J. Fischer, Nancy A. Lynch, and Michael S. Paterson, [*Impossibility of Distributed Consensus with One Faulty Process*](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf), 1985.
[^live]: Tushar D. Chandra, Robert Griesemer, and Joshua Redstone, [*Paxos Made Live—An Engineering Perspective*](https://research.google.com/archive/paxos_made_live.pdf), 2007, especially the recovery and disk-corruption discussion.
[^flexible]: Heidi Howard, Dahlia Malkhi, and Alexander Spiegelman, [*Flexible Paxos: Quorum Intersection Revisited*](https://arxiv.org/abs/1608.06696), 2016.

[^delayed]: Leslie Lamport, [*Paxos Made Simple*, §2.2, phase 1(b) and phase 2(a–b)](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf#page=8). The three-acceptor trace applies the rules to one log slot and uses uniquely numbered proposals.
