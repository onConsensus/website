---
title: "Who Can Finish a Transaction After Its Coordinator Fails?"
subtitle: "A two-shard equipment reservation separates the permission to commit from the replicated evidence needed to recover a decision."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["atomic-commit", "consensus", "distributed-systems", "case-study"]
excerpt: "A two-shard reservation separates unanimous preparation, replicated decisions and recovery when the coordinator disappears before everyone learns the outcome."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A field research network needs a vehicle from one depot and a sensor pack from another. Its booking service must reserve both or neither. Three replicas agree that the vehicle reservation is valid. That majority cannot establish that a sensor pack exists, or authorize the second depot to promise one.

This original case separates two questions: **may the transaction commit, and who can recover its outcome?** The quantities, messages and failures below are illustrative. They are not observations from a deployed database or a complete implementation specification.

## Give each participant an explicit obligation

Transaction T involves exactly two resource managers: V for vehicles and S for sensors. Initially V has three available vehicles and S has two available packs. Committing T leaves two vehicles and one pack available; aborting T leaves three and two. The participant set is fixed before the commit protocol starts.

For this case, each resource manager uses durable storage and concurrency control to reserve its item provisionally. Processes can crash and recover; messages can be delayed or lost. The example assumes correct protocol execution and does not tolerate a depot lying about inventory or losing storage outside the declared durability model.

Two-phase commit separates a preparation round from a final decision. A participant that promises to commit must preserve enough state to fulfill that promise after recovery. The coordinator gathers the participants' votes, records its outcome durably and distributes it. Skeen's analysis explains why a participant can become blocked when its local state is compatible with different outcomes elsewhere.[^skeen]

| Evidence about T | What it establishes | What it leaves unresolved |
|---|---|---|
| V has prepared | V can honor its reservation | Whether S can honor its reservation |
| V and S have prepared | Both have made durable local promises | Which final decision was recorded |
| A recoverable commit decision | T must finish as committed | Whether every participant has learned it |
| Both participants have applied commit | Both local reservations are finalized | Whether the client received the reply |

The distinctions affect operations. A dashboard that counts a prepare reply as a completed booking can dispatch a vehicle before the sensor reservation has a final outcome. A dashboard that treats every missing reply as an abort can sell the same capacity twice.

## Follow the missing decision

V and S prepare T and send yes replies. Consider two possible histories that leave the participants with the same local evidence:

| History | What the coordinator receives | What it records before crashing |
|---|---|---|
| C | Both yes replies | Commit |
| A | V's reply; S's reply remains delayed | Abort after its preparation timeout |

In both histories, V and S still hold prepared reservations and have received no final decision. Asking one another whether they prepared does not reveal which coordinator record exists. A replacement cannot safely interpret the silence as permission to invent a fresh outcome while the old durable decision remains authoritative.

The timeout in history A occurs at the coordinator before it decides. It differs from a prepared participant independently cancelling after a timeout. The latter might contradict a commit already recorded or delivered elsewhere. Recovery needs evidence and a protocol for preserving the authoritative outcome, rather than a longer waiting period chosen by an operator.[^skeen]

If a participant has already learned a valid final outcome, an appropriate termination procedure may use that evidence. Blocking is a possible execution, not a claim that every coordinator crash forces every participant to wait for that exact machine to return.

PostgreSQL 19 makes the operational cost concrete: a prepared transaction is detached from its originating session, retains its state on disk and continues holding its locks. Its documentation warns that leaving transactions prepared can also obstruct storage reclamation. An external transaction manager is expected to track and resolve them.[^postgres]

For the depot service, an unresolved booking therefore needs an owner, transaction identifier, participant list and escalation path. “Restart the application” is insufficient if the reservations outlive the application process. Deleting a prepared record would erase the promise the recovery procedure relies on.

## Put the decision behind a recovery protocol

Consensus provides a way for replicas to agree on a value while preserving an already chosen value across leadership changes. Paxos uses intersecting acceptor majorities and recovery rules that constrain later proposals using earlier accepted values. The intersection alone is insufficient; the protocol must carry the relevant state forward.[^paxos]

Suppose the booking service stores a decision using acceptors A, B and C. Any two form a majority. The possible pairs are AB, AC and BC, and every pair intersects every other pair. If AB chose commit and A crashes, a recovery attempt using BC encounters B's accepted information. It cannot treat C's empty record as evidence that commit never happened.

This arithmetic checks the intersection of the three possible pairs. It does not prove an implementation correct. Durable writes, ballot handling, message validation, transaction identity and recovery ordering remain necessary.

A replicated coordinator can preserve a final commit-or-abort record. That does not let it replace missing participant preparation with a majority vote. The replicas repeat the decision procedure; they do not collectively own the sensor depot's stock.

Paxos Commit takes a more specific approach. Gray and Lamport use a separate Paxos instance for each resource manager's Prepared-or-Aborted outcome, sharing the acceptor set. The transaction commits only when every instance chooses Prepared. During recovery, a higher ballot may propose Aborted for an unresolved instance only when Paxos permits that choice; it cannot overwrite Prepared already chosen.[^commit]

For T, the decision rule is small enough to inspect directly:

| V's instance | S's instance | Transaction outcome |
|---|---|---|
| Prepared | Prepared | Commit |
| Prepared | Aborted | Abort |
| Aborted | Prepared | Abort |
| Aborted | Aborted | Abort |
| Prepared | Unresolved | Not yet determined from these results |

With three acceptors, **each** instance chooses a value once two acceptors accept it in the same ballot. They do not turn two of three resource managers into sufficient business approval. If a future booking adds a third participant for a specialist driver, that participant also needs a Prepared result before the expanded transaction can commit.

## Recovering an outcome is different from successful work

If S becomes unavailable before making a durable preparation proposal, the protocol may settle on abort. That is useful progress: V can release its provisional vehicle. It is not successful completion of the requested field trip.

Paxos safety tolerates arbitrarily delayed messages within its non-Byzantine model. Progress needs an effective leader and a sufficiently responsive majority for long enough; merely counting two powered-on machines does not establish that condition.[^paxos] Gray and Lamport similarly state Paxos Commit's progress assumptions in terms of an adequately functioning network of acceptors.[^commit]

Even a recoverable commit decision cannot instantly restore an unavailable sensor database. The system can know what S must do while S remains unable to do it. The booking service should distinguish a decided transaction, completed participant recovery and readiness to dispatch physical equipment.

Our proposed service returns a request identifier before processing and preserves it across client retries. A retry asks about the same booking instead of allocating a second pair of items. This is an application design choice for the case, requiring an enforced uniqueness rule and a defined retention period. The commit protocol alone does not give arbitrary client requests exactly-once execution.

## Atomic commit does not supply isolation

Suppose two supervisors can independently disable two emergency vehicles, provided at least one remains enabled. Each reads both vehicles as enabled; each disables a different one. If the database permits both transactions, each can commit atomically while their combined result violates the policy.

This is the shape of write skew analyzed by Berenson and colleagues: concurrent transactions can read related data and write different items, producing a constraint violation under snapshot isolation.[^isolation] Atomic commit answers whether each transaction takes effect. The isolation mechanism must address interference between transactions.

The depot service therefore needs an explicit protection for the emergency-vehicle invariant, such as an appropriate serializable transaction design. It also needs a coherent reading protocol when an observer reads across shards. Local commit application at different physical times does not, by itself, provide a consistent cross-shard snapshot.

## Read the implementation's actual commit condition

The 2019 description of CockroachDB's Parallel Commits provides a useful contrasting design. Its STAGING record identifies outstanding writes. A transaction is implicitly committed only when the required writes have succeeded with the appropriate transaction epoch and timestamp conditions. Recovery examines those writes; finding a STAGING record alone is insufficient. The described recovery also prevents missing writes from succeeding later when it resolves the transaction as aborted.[^parallel]

This illustrates why an architecture review needs the exact commit predicate and recovery procedure. “Uses Raft” or “uses Paxos” does not explain which records together establish transaction completion, how a replacement learns that fact, or how conflicting late work is excluded.

For the field research network, the review can begin with T. Interrupt execution after each durable promise and decision, then identify the evidence available to a replacement. Check whether every announced outcome is justified, whether delayed messages can contradict it, and whether retries allocate another booking. The three-vehicle, two-pack case makes those obligations visible before additional shards and optimizations obscure them.

[^skeen]: Dale Skeen, [“Nonblocking Commit Protocols”](https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/Ske81.pdf), *Proceedings of ACM SIGMOD 1981*, pp. 133–142, especially §1's two-phase protocol and §4's analysis of blocking states. [Publisher record](https://doi.org/10.1145/582318.582339).
[^postgres]: PostgreSQL Global Development Group, [PostgreSQL 19 documentation: “PREPARE TRANSACTION”](https://www.postgresql.org/docs/19/sql-prepare-transaction.html), “Description,” “Notes” and “Caution,” accessed 6 December 2026. The example is conceptual and is not a PostgreSQL transaction-manager implementation.
[^paxos]: Leslie Lamport, [“Paxos Made Simple”](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), 1 November 2001, §§2.1–2.4, covering safety assumptions, proposal selection, learning and progress.
[^commit]: Jim Gray and Leslie Lamport, [“Consensus on Transaction Commit”](https://arxiv.org/pdf/cs/0408036), MSR-TR-2003-96, revised 19 April 2004, arXiv version posted 14 August 2004, §§2 and 4.2–5. The article subsequently appeared in *ACM Transactions on Database Systems* 31(1), March 2006, pp. 133–160, [DOI: 10.1145/1132863.1132867](https://doi.org/10.1145/1132863.1132867). Section references here follow the cited preprint.
[^isolation]: Hal Berenson, Philip Bernstein, Jim Gray, Jim Melton, Elizabeth O'Neil and Patrick O'Neil, [“A Critique of ANSI SQL Isolation Levels”](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf), MSR-TR-95-51, June 1995; *Proceedings of ACM SIGMOD 1995*, pp. 1–10, §4, especially anomaly A5B and the comparison with snapshot isolation.
[^parallel]: Nathan VanBenschoten, [“Parallel Commits: An atomic commit protocol for globally distributed transactions”](https://www.cockroachlabs.com/blog/parallel-commits/), Cockroach Labs, 7 November 2019, “Changing the commit condition,” “Status recovery procedure” and “Theory and verification.” This is the author's description of the design prepared for CockroachDB 19.2, not a claim that every later release has identical implementation details.
