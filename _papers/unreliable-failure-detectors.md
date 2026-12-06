---
title: "Unreliable Failure Detectors for Reliable Distributed Systems"
slug: unreliable-failure-detectors
paper_authors: ["Tushar Deepak Chandra", "Sam Toueg"]
venue: "Journal of the ACM 43(2), pp. 225–267"
year: 1996
doi: "10.1145/226643.226647"
paper_url: "https://courses.csail.mit.edu/6.852/08/papers/CT96-JACM.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A machine can miss heartbeats and still be running. How accurate must the resulting suspicions become before five replicas can finish a decision?"
key_results:
  - "Completeness describes which crashes get reported. Accuracy describes which processes a detector may suspect by mistake."
  - "With a majority of processes correct, consensus can tolerate mistaken suspicions if the detector eventually provides sufficiently dependable information."
  - "The eventual guarantees constrain a whole execution. A process gets no announcement when those guarantees begin to hold."
tags: [consensus, failure-detectors, distributed-systems]
---

{% include research-revision.html %}

## Five replicas and a late heartbeat

Five replicas must agree on which edition of a catalog to release. Replica E crashes. Replica C keeps working, but some of its heartbeats arrive late. A monitor at A lists both C and E as suspected. From that one report, A cannot tell which replica will answer tomorrow. Chandra and Toueg ask what a consensus protocol can accomplish if such reports obey rules over time.[^classes]

Follow two rules used in the paper. *Strong completeness* means that, eventually, every correct replica permanently suspects each replica that crashed. In the example every surviving replica must eventually keep E on its list. *Eventual weak accuracy* means that, after some time, there is at least one correct replica that no correct replica ever suspects again. Suppose B is that replica. The rules still allow false reports about C to continue indefinitely. They also allow B to have appeared on every list earlier in the run.

## Why a suspicion is enough to move on

The algorithm in section 6.2 rotates the coordinator among the participants. Each round carries forward estimates of the decision and the rounds in which those estimates were adopted. In the five-replica example the coordinator gathers estimates from three replicas and proposes one with the highest reported round. A participant waiting for a coordinator it suspects can send a negative acknowledgment and advance through the protocol. A mistaken suspicion can spoil that round's chance to decide.[^rounds]

The earlier work still constrains later rounds. If three replicas have acknowledged a proposal, every subsequent collection of three estimates overlaps that group. The protocol's rules for updating estimates preserve the locked value across rounds. Once the detector gives the surviving replicas the promised accuracy about B, B can coordinate a successful round if a decision is still needed. The replicas have no way to certify in advance that this is the fortunate round.[^rounds]

## What a timeout can establish

A fixed timeout generates suspicions. In a network with unbounded delays, that fact alone gives no guarantee that any particular live replica will escape suspicion forever. Read the detector definitions alongside the [FLP impossibility result](/papers/impossibility-of-distributed-consensus/). The detector adds an assumption about the information available to the algorithm. The proof then identifies which mistakes that assumption still permits.

[^classes]: Tushar Deepak Chandra and Sam Toueg, [paper, sections 2.3–2.4](https://courses.csail.mit.edu/6.852/08/papers/CT96-JACM.pdf), 1996, on accuracy, completeness and the detector classes. The catalog example is illustrative.
[^rounds]: Chandra and Toueg, [section 6.2 and Figure 6](https://courses.csail.mit.edu/6.852/08/papers/CT96-JACM.pdf), on the rotating-coordinator algorithm with a majority of correct processes.
