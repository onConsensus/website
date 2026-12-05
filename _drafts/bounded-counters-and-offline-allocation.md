---
title: "Who Can Promise the Last Three Places While Offline?"
subtitle: "Three booking desks share ten workshop places. A bounded-counter case study follows the rights they can spend, transfer and accidentally duplicate during recovery."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["crdt", "escrow", "distributed-systems", "ledger-design"]
excerpt: "Three disconnected booking desks share ten places. The case traces escrow rights, safe merges and the recovery mistake that can duplicate authority."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A workshop has ten remaining places and three booking desks. The organizers want each desk to keep accepting reservations through a network outage. They also want a firm promise: the desks must never collectively allocate an eleventh place.

Giving every desk a cached value of ten does not satisfy that promise. Each might make locally reasonable reservations that become impossible to honor together. The useful quantity to distribute is each desk's authority to allocate places. This case study assigns five rights to desk A, three to B and two to C, then follows their movement through a small replicated ledger.

The scenario is an original design exercise. It assumes trusted software, durable state and one active writer per logical desk. It is not a report about a deployed booking service.

## Allocate permission before the disconnection

Escrow techniques reserve portions of a shared quantity so operations can proceed within established limits. Patrick O'Neil's 1986 work develops this approach for concurrent transactions, including transactions whose completion takes a long time. The reservation of capacity becomes part of the correctness argument.[^escrow]

Balegas and colleagues apply related reasoning to a bounded counter replicated across data centers. For a lower bound of zero, their construction records increments, decrements and transfers of decrement rights. Each replica spends only rights it knows it holds.[^bounded]

Use their matrix-and-vector representation for the desks. Let *R* have one row and column per desk. Its diagonal entry *R*ᵢᵢ records rights created at desk *i*; an off-diagonal entry *R*ᵢⱼ records cumulative rights transferred from *i* to *j*. Let *U*ᵢ count allocations already made by *i*. The remaining quantity and a desk's rights are:

$$
v=\sum_i R_{ii}-\sum_i U_i
$$

$$
r_i=R_{ii}+\sum_{j\ne i}R_{ji}
-\sum_{j\ne i}R_{ij}-U_i.
$$

Initially the diagonal is (5, 3, 2), all transfers are zero and *U* is (0, 0, 0). A reservation increases the allocating desk's *U* entry. A transfer increases one off-diagonal entry. Neither action reduces a stored component. All merges take the maximum of corresponding components. These are the paper's lower-bound rules, specialized to ten places.[^bounded]

Creating the initial diagonal entries is an authorized initialization step. The booking application must not expose unrestricted increments as a way to manufacture more workshop capacity. For this exercise, the initial ten rights are the only rights ever created.

## Follow the last three places

During the outage, A allocates four places and B allocates three. Their local rights fall to one and zero. C still has two. Joining these records gives *U* = (4, 3, 0) and a remaining total of three.

Now a party of three arrives at A. A cannot accept the whole party from its one remaining right, even if a recently received report says three places remain somewhere. Another desk holds the other two permissions. A can offer to wait, decline the request or apply a separately agreed partial-booking policy.

C agrees to transfer its two rights to A. It durably changes `R_CA` from zero to two before sending the new state. C's local authority immediately becomes zero. A's authority stays at one until it learns the transfer. That temporary gap is intentional: a delayed message must strand rights rather than make them spendable in two places.

| Stage | Rights A can use | Rights B can use | Rights C can use | Remaining after joining the records |
| --- | ---: | ---: | ---: | ---: |
| Initial allocation | 5 | 3 | 2 | 10 |
| A books four; B books three | 1 | 0 | 2 | 3 |
| C records transfer; A has not received it | 1 | 0 | 0 | 3 |
| A receives C's transfer | 3 | 0 | 0 | 3 |
| A books the party of three | 0 | 0 | 0 | 0 |

The last column is an auditor's calculation from the combined records. It is not a claim that every disconnected desk displays a fresh global count. At the end, *U* = (7, 3, 0), the diagonal still sums to ten and the total remaining is zero. Transfers changed who could allocate the places without changing how many places existed.

## Merge evidence, not repeated messages

Suppose C retransmits its transfer state three times. Every copy says that its cumulative transfer to A is two. Componentwise maximum still records two. Adding the received totals would incorrectly turn a retry into new permission.

In the state-based construction described by Shapiro and colleagues, updates advance through a partial order and merge computes the least upper bound in that same order. This gives merge associative, commutative and idempotent properties. Replicas receiving the same updates can therefore converge despite repeated or reordered state exchanges.[^crdt]

In this example, the properties can be checked directly. Taking the maximum of 0, 2 and 2 gives 2 in any order. Taking a maximum twice has the same effect as taking it once. Joining the four snapshots containing A's first bookings, B's bookings, C's transfer and A's final bookings in all 24 orders produces the same final state. An independent arithmetic check also verified that repeated delivery of the transfer did not change A's rights.

Retrying a booking command is a different operation. If A receives “reserve one place” twice and executes it twice, it can validly consume two rights. The CRDT does not identify those commands as one customer request. The proposed application therefore needs an idempotency record committed with the local allocation. A crash between changing the count and recording the request identifier would reopen the ambiguity. That local atomicity requirement belongs in the implementation design.

## A copied replica can spend copied authority

The single-writer assumption is easiest to understand by breaking it. Give logical desk B three rights, then copy its state to two devices that both continue operating as B. Each device allocates two places. Both individually record *U*ᵦ = 2 and believe they retain one right.

When their states merge, maximum(2, 2) is two. Four real reservations have been issued, while the replicated record accounts for only two. The numeric state can look perfectly well behaved even though the external promises are already inconsistent. This counterexample does not violate the algebra of maximum; it violates the assumption that B's component represents one serialized history.

Giving the copied devices different identities without redistributing rights is no repair. Copying the three rights into each new identity creates six permissions. A safe replacement must preserve a single allocation history or explicitly transfer rights while preventing the old writer from resuming. Restoring an old backup requires the same care: an obsolete record must not authorize spending rights that the original device already consumed or transferred.

Authenticated messages can establish which credential signed a state. They cannot, by themselves, prevent two devices holding that credential from exercising the same authority. In this proposed system, device identity, local serialization and durable recovery are part of the reservation guarantee.

Silence is also insufficient evidence that C's rights are free. If an administrator reassigns them while C is merely disconnected, C may return with valid-looking reservations already issued. Reclamation needs an enforceable way to stop the old writer, plus a reconciliation rule for reservations it made before that boundary. Until then, temporarily unavailable rights are the price of honoring earlier promises.

## State the invariant the algorithm actually protects

Bailis and colleagues formalize coordination avoidance through invariant confluence: states independently reached from a common valid ancestor, through histories preserving validity, must remain valid when merged. The specified operations, invariant and merge rule all matter. A convergent counter alone does not make unrestricted concurrent withdrawals safe against a lower bound.[^invariants]

The desks avoid that unrestricted operation. Each accepts only allocations covered by its own rights. The resulting design has a precise limitation: one desk can refuse a request while unused capacity remains elsewhere. If the organizers require every desk to sell the last place immediately during a partition, that requirement conflicts with this allocation of exclusive rights.

The counter also says nothing about which customer arrived first across disconnected desks. It protects a quantity under its failure assumptions. A global queue, cancellation policy, seat assignment and evidence that a particular customer received a reservation require additional state and rules. A cancelled booking must restore capacity exactly once if the application chooses to make that place available again.

For the workshop, a useful trial would interrupt communication during the transfer, replay transfer states, retry a booking, and restore a device checkpoint. Its acceptance record should connect each customer promise to a unique allocation and show who retained authority at every recovery step. The ten-place arithmetic is small enough to inspect. The operational question is whether the implementation preserves the same exclusive authority when devices and people intervene.

[^escrow]: Patrick E. O'Neil, [*The Escrow Transactional Method*](https://www.cs.umb.edu/~poneil/EscrowTM.pdf), ACM Transactions on Database Systems 11(4), December 1986, §§1–2. This is the historical transactional design, not a claim that the workshop implements its complete protocol.
[^bounded]: Valter Balegas et al., [*Extending Eventually Consistent Cloud Databases for Enforcing Numeric Invariants*](https://arxiv.org/pdf/1503.09052), 2015, §III and Figure 2. The ten-place ledger, transfer schedule and recovery counterexample here are original illustrations.
[^crdt]: Marc Shapiro, Nuno Preguiça, Carlos Baquero and Marek Zawirski, [*A Comprehensive Study of Convergent and Commutative Replicated Data Types*](https://perso.lip6.fr/Marc.Shapiro/papers/2011/Comprehensive-CRDTs-RR7506-2011-01.pdf), INRIA Research Report 7506, January 2011, §2.3. The discussion here concerns state-based convergence.
[^invariants]: Peter Bailis et al., [*Coordination Avoidance in Database Systems*](https://arxiv.org/pdf/1402.2237), extended version, 2014, §§3–4 and the counter analysis. Its conditions concern the specified invariant, operations and merge, not every possible application requirement.
