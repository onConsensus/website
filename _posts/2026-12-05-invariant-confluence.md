---
title: "Which Writes Need Agreement?"
subtitle: "Two box offices sell eleven tickets for ten seats. Change the allocation of selling rights and trace which sales can safely proceed during a partition."
author: guillaume-lauzier
date: 2026-12-05 00:00:04 +0000
section: development
tags: [invariant-confluence, escrow, transactions]
excerpt: "Two box offices sell eleven tickets for ten seats. Change the allocation of selling rights and trace which sales can safely proceed during a partition."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: false
---

{% include research-revision.html slug="invariant-confluence" %}

A theater has one ticket left for a screening. The Istanbul and Montréal box offices lose contact. Each sees the same inventory and each has a customer ready to pay. If either office can issue a binding ticket for that last place, one decision depends on what the other office does. Now change the task. Each office may issue a receipt number drawn from its own range. Neither office needs to know how many receipts the other has issued.

Both operations create records for the same screening. The difference lies in what a successful operation promises. **Invariant confluence** gives a way to decide which promises survive independent writes. It starts with a question a product team can answer on paper. If two replicas begin with the same valid state, each takes locally valid actions, and both sets of accepted actions are later incorporated, does the result still obey the rule?[^confluence-theorem]

## State the promise before choosing the protocol

For the ticket example, represent a confirmed sale by an immutable record containing a distinct booking ID and ticket quantity. Replicas exchange records and merge by set union. A sale acknowledged to a customer must survive merge. Start with an empty set and capacity 10. The invariant is that the sum of all confirmed ticket quantities is at most 10.

Istanbul confirms a booking for six tickets. Independently, Montréal confirms another for five. Each replica checks its own total against the limit and each is locally valid. The merged set contains two distinct bookings totaling eleven. Both offices could have run the same code correctly. Each lacked a fact that could change its decision. This pair of branches, together with their common empty ancestor, is a counterexample.

Convergence alone is easy here. Set union makes equal sets out of the same collection of updates regardless of message order, and merging the same set twice changes nothing. These algebraic properties are valuable in replicated data types. They establish convergence to the set containing eleven tickets. A deterministic rule that erases the later sale would satisfy the numerical bound at the price of breaking the promise made to an acknowledged customer.[^confluence-crdt]

To evaluate a design, specify its initial state, its permitted transactions and their responses, its merge rule, and the predicate every reachable state must satisfy. A check on one row can miss a rule that spans records. A test that merely waits for replicas to become equal can miss it too.

## What the theorem covers

Bailis and colleagues consider pairs of valid states reached by transactions and merges from a common ancestor. The ancestor matters because the two histories must be possible branches of the same execution. If **every** such pair merges to a valid state, the transactions are invariant confluent for that invariant and merge operation. One counterexample disproves it. Many successful executions cannot establish the universal claim.[^confluence-theorem]

The paper's theorem ties that condition to four properties in its model. Each replica stays valid, after writes cease and communication resumes, replicas eventually agree on the versions of items they both store, transaction progress does not depend on other concurrent transactions, and transactions satisfy the paper's availability definition. A transaction with access to a version of every item it needs eventually returns, and it must commit unless the transaction itself requests an abort or would violate its local invariant. A server that simply rejects all sales would not qualify. The theorem provides a criterion for a specified set of operations. A stronger promise such as reading the freshest completed sale from any region requires its own justification.[^confluence-availability]

Consider two offices offering one seat each when ten remain. Each transaction first checks whether a booking exists anywhere, then creates its own booking and returns the result of its check. During a partition both may report that the booking list was empty. Their two tickets respect the capacity limit. In every serial execution, however, the second check must see the first booking. The capacity proof leaves that promise about the two responses unresolved.

There are two ways to investigate a failing design. Try weakening the response to a tentative booking, with eventual confirmation that customers understand. Or preserve binding confirmation and change how the system represents authority to sell. Both are product decisions. Only the second can keep the original customer promise on a successful sale.

## Uniqueness depends on who chooses the name

Suppose two different customers each request the public handle `balcony`. From an empty directory, each disconnected replica can locally create one valid ownership record. Set union produces two owners. Keeping the record with the smaller customer ID eventually yields one visible owner, but one customer previously received a promise the service has revoked.

Now suppose customers request *any* fresh identifier and the service selects it. Give each office a distinct permanent prefix and a locally serialized, durable sequence. The first two local issues can both use numeric suffix 1 because their full identifiers, such as `IST-1` and `MTL-1`, differ. A proof can partition cases. IDs issued by different offices have different prefixes. IDs issued by the same office have different sequence numbers. Merging distinct records preserves uniqueness. That proof assumes a prefix has one active issuing authority, counters survive restarts, and prefixes are never recycled with an overlapping sequence. Restoring a stale allocator backup under a still-active prefix would violate the assumptions.[^confluence-uniqueness]

A team can therefore put internal booking IDs on a local path and route claims on a particular public name to its designated authority. The two identifiers can live in the same database. Their user-visible meanings justify different protocols.

## Divide the right to sell

Return to the capacity of ten. Allocate six rights to Istanbul and four to Montréal. A sale of quantity three must consume three locally available rights. Each office durably serializes its own spending, and each right is available at only one office. This is the escrow principle. O'Neil developed escrow transactions for independently reservable changes to aggregate quantities. Balegas and colleagues later give a replicated bounded counter that distributes such rights and transfers them between replicas.[^confluence-escrow][^confluence-bounded]

| Event | Istanbul rights | Montréal rights | Confirmed tickets |
| --- | ---: | ---: | ---: |
| Allocate rights | 6 | 4 | 0 |
| Istanbul sells four | 2 | 4 | 4 |
| Montréal sells three | 2 | 1 | 7 |
| Montréal asks to sell two during the partition | 2 | 1 | 7 |
| After reconnection, Istanbul transfers one right and Montréal learns of it | 1 | 2 | 7 |
| Montréal sells two | 1 | 0 | 9 |

At the fourth row the theater still has three places for sale. Montréal can account for only one of them. A two-ticket order must wait, be routed to an office with enough rights, or be declined under the announced allocation policy. The service can safely continue selling within its local budget during a partition. It cannot also promise that every region will fulfill every order that would fit in the worldwide remainder.

A transfer changes who may spend, while a sale changes how much capacity remains. For each office, calculate available rights as its initial allocation plus transfers received, minus transfers sent and tickets issued. In the complete accounting, summing across offices cancels every transfer. Available rights plus issued tickets still total ten. A sender durably relinquishes its authority before the recipient can spend it. While the transfer is propagating, the recipient may know about fewer usable rights than the complete accounting assigns to it.

Consider sending the same transfer record twice. In the bounded-counter design, the sender owns a cumulative total for each destination and increments it when transferring rights. Replicas merge those totals by taking the greater recorded value for each entry. Receiving “Istanbul has transferred one in total to Montréal” twice conveys one right. If a receiver instead credited every repeated message as fresh capacity, a routine retry could manufacture tickets. The single active writer for an office's accounting and recovery of its durable state are essential to this reasoning.[^confluence-bounded]

## Which failure does the customer notice?

An idempotent merge handles repeated replica state. A customer retry is a separate operation. Suppose a four-ticket sale is recorded, its response is lost, and the same customer resubmits at another office. If both attempts acquire different booking IDs, both may consume real rights. The capacity guarantee can hold while the customer receives two reservations. A specification that promises one booking per request also needs a stable request identity, an authority for resolving that identity, and a durable result stored atomically with the original effect. RIFL's completion records illustrate the recovery requirement. Merely accepting an “idempotency key” at two disconnected writers leaves the ownership question open.[^confluence-retry]

Add refunds and another assumption changes. If two offices independently refund the same ticket and both mint a new sale right, the refund operation can defeat the initial capacity proof. Model a cancellation by a particular booking identity and specify who can release its rights exactly once. Then run the common-ancestor test again for duplicated cancellations, concurrent refunds, and delayed transfer records. A proof for sales alone gives no answer for the newly added operations.

## Exercise in selling the final two places

A ferry has already issued eight of ten tickets. Each of two disconnected terminals holds one remaining right. A couple at terminal A wants a single confirmation covering two passengers. Can A safely issue it? Would the answer change if terminal B's dashboard had shown zero customers an instant before the link failed?

**Answer.** A owns one right and needs two. B's quiet dashboard cannot move the second right. B may have sold it after the last observation, and a customer may arrive there while A is serving the couple. A binding local confirmation needs a transfer or an allocation that gave A both rights before the partition. The terminal can offer one ticket if the customers explicitly accept a split purchase. That is a different operation from an all-or-nothing two-person reservation. The distinction is visible at the ticket counter, and it is the distinction the database must preserve.

[^confluence-theorem]: Peter Bailis et al., [“Coordination Avoidance in Database Systems”](https://www.vldb.org/pvldb/vol8/p185-bailis.pdf), *PVLDB* 8(3), §§4.1–4.3, Definition 6, Figure 4, and Theorem 1. These give the common-ancestor criterion and its assumptions.
[^confluence-crdt]: Marc Shapiro, Nuno Preguiça, Carlos Baquero, and Marek Zawirski, [“Conflict-Free Replicated Data Types”](https://www.lip6.fr/Marc.Shapiro/papers/2011/CRDTs_SSS-2011.pdf), SSS 2011, discussion of state-based replication and join-semilattice merge.
[^confluence-availability]: Bailis et al., [§3, Definitions 2–5](https://www.vldb.org/pvldb/vol8/p185-bailis.pdf), for the meanings of transactional availability, convergence, global validity, and coordination freedom.
[^confluence-uniqueness]: Bailis et al., [§5.1 and Table 2](https://www.vldb.org/pvldb/vol8/p185-bailis.pdf), distinguishing a caller-specified unique value from allocation of any unique value.
[^confluence-escrow]: Patrick E. O'Neil, [“The Escrow Transactional Method”](https://www.cs.umb.edu/~poneil/EscrowTM.pdf), *ACM Transactions on Database Systems* 11(4), 1986, §§1.4 and 2.
[^confluence-bounded]: Valter Balegas et al., [“Extending Eventually Consistent Cloud Databases for Enforcing Numeric Invariants”](https://www.dpss.inesc-id.pt/~rodrigo/srds15.pdf), SRDS 2015, §§II–III, especially the rights computation, transfer precondition, and componentwise merge.
[^confluence-retry]: Collin Lee et al., [“Implementing Linearizability at Large Scale and Low Latency”](https://seojinpark.net/projects/rifl/), SOSP 2015, discussion of request identities, durable completion records, and retry rendezvous.
