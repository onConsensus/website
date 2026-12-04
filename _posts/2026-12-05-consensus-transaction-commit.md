---
title: "Who Can Decide a Transaction After the Coordinator Fails?"
subtitle: "A theater, a subscription service, and an order ledger have one sale in progress. Reconstruct the evidence that lets them commit or release the seat."
author: guillaume-lauzier
date: 2026-12-05 00:00:02 +0000
section: development
tags: [atomic-commit, transactions, paxos]
excerpt: "A theater, a subscription service, and an order ledger have one sale in progress. Reconstruct the evidence that lets them commit or release the seat."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: false
---

{% include research-revision.html slug="consensus-transaction-commit" %}

A theater sells its last seat. One database holds the reservation, a second deducts a ticket from a prepaid subscription, and a third records the order. All three belong to the same distributed transaction. The reservation database has saved its proposed change to disk and sent a message saying it is ready. The coordinator disappears. A new customer wants the seat.

Can the reservation database release it? The answer depends on a piece of evidence that can exist on another machine even if the reservation database never saw it. This is the point at which the diagrams of two-phase commit usually end and the recovery problem begins.[^commit-gray]

## What a prepared participant promises

Call the three databases resource managers and give the sale one transaction identifier, T81. Assume a fixed, known set of participants. Each can make its part of T81 durable, recover its records after a process crash, and follow the outcome it eventually learns. Messages can arrive late. Processes obey the protocol. This model covers lost contact with a coordinator and a restart with intact storage. It does not model a participant lying about its ability to honor a reservation.[^commit-gray]

A participant starts working. It can decline while it still has that choice. To prepare, it records enough information to finish its part in either direction. A successful prepare therefore gives up an option. The participant can no longer cancel on its own simply because holding the seat has become inconvenient. The transaction manager may already have used its promise.

Two safety requirements sharpen the distinction. A final outcome at a resource manager cannot change, and one manager cannot finish committed while another finishes aborted. Commit also requires willingness from every participant. These requirements alone permit a useless protocol that always aborts. Gray and Lamport add a progress condition that, in a sufficiently timely failure-free execution in which all participants prepare, the transaction eventually commits. Their separate nonblocking condition concerns reaching *some* outcome when a sufficiently large functioning part of the system remains connected long enough.[^commit-gray]

## Two histories behind the same silence

Consider ordinary two-phase commit with a single coordinator. Each resource manager records its prepared state before reporting readiness. The coordinator can commit after receiving all three reports. It records its decision durably before announcing it. The following histories are an original teaching example. The reservation database observes exactly the same events in its own column.[^commit-two]

| Event | History A | History B | Reservation database |
| --- | --- | --- | --- |
| Local prepare | Reservation becomes prepared | Reservation becomes prepared | Saves T81 and sends readiness |
| Other participants | Subscription and orders report ready | Orders declines the sale | Receives no final message |
| Coordinator decision | Records commit and informs orders | Records abort and informs orders | Receives no final message |
| Loss of contact | Coordinator and orders are unreachable | Coordinator and orders are unreachable | Still holds its prepared reservation |

An independent abort at the reservation database contradicts the committed outcome in A. An independent commit contradicts the aborted outcome in B. An hour of waiting produces the same pair of possibilities as a second of waiting. A response from a reachable participant that merely says “prepared” also fits both histories. An authoritative decision communicated by a participant that has already learned it would change the exercise. Recovering access to the coordinator’s durable record would change it as well.

This gives *blocking* a concrete meaning. The remaining process has the CPU time, disk, and local state needed to act. Each of its two terminal actions violates atomicity in one execution consistent with its evidence. A timeout is useful for starting a recovery procedure or contacting another source of evidence. Elapsed time does not supply the missing decision.[^commit-two]

PostgreSQL 18 makes the operational consequence visible. A prepared transaction can outlive the session that prepared it, retains its locks, and appears in `pg_prepared_xacts`. Old prepared transactions can also interfere with vacuum. The database exposes a transaction identifier and operations to finish the work. The external transaction manager is responsible for identifying the correct outcome. Looking up a long-lived row tells an operator where recovery is needed. Its age alone gives no authority to roll the transaction back.[^commit-postgres]

## Run consensus on the participants’ outcomes

Gray and Lamport’s Paxos Commit changes where the recovery evidence resides. For T81 there are three logical Paxos instances, one for each resource manager. Each instance chooses either *Prepared* or *Aborted*. They can share a set of acceptors and a leader. The global decision is a function of the three choices.[^commit-paxos]

| Evidence available for T81 | Global conclusion |
| --- | --- |
| All three instances chose Prepared | Commit |
| At least one instance chose Aborted | Abort |
| Two instances chose Prepared and the third remains unresolved | More evidence is needed |

The acceptors replicate three decisions about willingness. They do not vote on whether a ticket should be sold. Two willing databases still cannot cast the third database’s vote. The table gives the general decision rule. The paper also allows an early abort announcement when the resource manager itself explicitly proposes Aborted in its privileged initial ballot. A recovery leader’s later abort *proposal* does not carry that privilege.[^commit-paxos]

In ballot zero each resource manager is the designated initial proposer for its own instance. Only that resource manager can originate Prepared for the instance. In a higher ballot a recovery leader first collects promises and prior acceptances from a majority. It must carry forward the value of the highest-numbered acceptance reported by that majority, if one exists. If its choice is free, the Paxos Commit recovery rule proposes Aborted. The replacement leader can close a missing participant’s instance without inventing a promise on the participant’s behalf.[^commit-paxos]

## A three-acceptor recovery trace

Use three acceptors, X, Y and Z, so a majority consists of two. Suppose the reservation and orders instances have both chosen Prepared. For the subscription instance, X and Y accepted Prepared in ballot zero. Y then becomes inaccessible before a decision notice reaches the databases. Prepared is already chosen for the subscription instance because two acceptors accepted the same proposal. The client’s uncertainty does not reopen that choice.

A replacement leader starts ballot one and obtains promises from X and Z. X reports the ballot-zero acceptance. Z reports none. X’s response obliges the leader to propose Prepared for this instance. Suppose X and Z both accept in ballot one. The leader can now establish three Prepared choices and announce commit. The original majority and the recovery majority differed, but X carried the information that constrained recovery.[^commit-paxos]

Change one event. Only Y accepted subscription’s ballot-zero Prepared before becoming inaccessible. X and Z report no earlier acceptance when they promise ballot one. The leader is free to propose Aborted and can get it chosen by X and Z. Their promises prevent a delayed ballot-zero request from completing a competing majority. T81 now aborts even if the subscription database remembers preparing locally. That is consistent with the failure model and the initial promise to follow either global outcome.

Why does the trace require *promises* as well as a list of old votes? Imagine collecting X’s and Z’s “nothing accepted” reports without stopping them from accepting ballot zero afterward. A delayed message could change what was possible just after the inspection. A Paxos phase-one response combines information about the past with a restriction on the acceptor’s subsequent behavior. In the second history that restriction is what makes the recovery choice safe.[^commit-paxos]

## Costs and boundaries

The paper compares **message delays** on a critical path, **messages sent** in total, and **stable-storage write delays**. These measure different costs. Multiple acceptors can write in parallel. Reports about several participants can travel in a single physical message. Directly reporting acceptances to the processes that must learn them can remove a relay and increase fan-out. Under the paper’s stated optimizations, Paxos Commit can match the failure-free message delay and stable-storage write delay of two-phase commit while using more messages. That result is a comparison of the specified executions. It supplies no milliseconds figure for T81.[^commit-cost]

A three-acceptor installation still needs two acceptors that can communicate with a functioning leader long enough to finish recovery. A persistent partition may prevent this. Finishing an instance with Aborted also has a different business outcome from preserving a ticket sale. Measuring only how quickly a final answer appears can hide a system that aborts many transactions under stress.

A system may combine transaction coordination and consensus in another arrangement. In the original Spanner paper, non-coordinator participant leaders logged prepare records through their own Paxos groups, and the coordinator leader logged the transaction decision through its group. The implementation also acquired locks and chose a commit timestamp. That description gives a useful question for reading any database design. Which record does each replication group choose, and which other records must exist before the application can observe a committed sale?[^commit-spanner]

## Check your reasoning

A recovery leader hears that all three resource managers saved local prepare records. The subscription instance has three acceptors. Two report an earlier acceptance of Aborted in the same ballot. The customer asks whether the leader can use the three prepare records to complete the sale.

**Answer.** The two matching acceptances have already chosen Aborted for subscription. A per-participant consensus choice can differ from a local prepare record after recovery. The global transaction must abort. For an incident timeline, record separately when the participant prepared, when a majority accepted a value, when each participant learned the outcome, and when the client received a response. The four timestamps answer different questions about what was possible at the moment the seat became available again.

[^commit-gray]: Jim Gray and Leslie Lamport, *Consensus on Transaction Commit*, ACM Transactions on Database Systems 31(1), 2006, §2 and Figure 1. The specification distinguishes nontriviality from nonblocking progress. [Publication and author’s introduction](https://www.microsoft.com/en-us/research/publication/consensus-on-transaction-commit/).
[^commit-two]: Gray and Lamport, §§3.1–3.3, Figure 2, and §6.4. The protocol records state before sending messages that depend on it. Section 3.3 identifies the blocking execution. [Full paper](https://db.cs.berkeley.edu/cs286/papers/paxoscommit-tods2006.pdf#page=5).
[^commit-postgres]: PostgreSQL Global Development Group, PostgreSQL 18 manual, [PREPARE TRANSACTION, Description and Notes](https://www.postgresql.org/docs/18/sql-prepare-transaction.html) and [§67.4, Two-Phase Transactions](https://www.postgresql.org/docs/18/two-phase.html).
[^commit-paxos]: Gray and Lamport, §§4.1–4.2 and Appendix A.3. In the formal specification, inspect the resource manager’s initial action, the leader’s phase 2a rule, and the predicate used to derive the global decision. [Protocol and specification](https://db.cs.berkeley.edu/cs286/papers/paxoscommit-tods2006.pdf#page=10).
[^commit-cost]: Gray and Lamport, §§4.3 and 5, Figures 3–4. The comparison specifies the placement of processes and the message-flow variant. [Cost analysis](https://db.cs.berkeley.edu/cs286/papers/paxoscommit-tods2006.pdf#page=12).
[^commit-spanner]: James C. Corbett et al., *Spanner: Google’s Globally-Distributed Database*, OSDI 2012, §4.2.1, “Read-Write Transactions.” This is the architecture described in the paper. [USENIX edition](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf).
