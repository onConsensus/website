---
title: "Consensus in the Presence of Partial Synchrony"
slug: consensus-in-the-presence-of-partial-synchrony
paper_authors: ["Cynthia Dwork", "Nancy Lynch", "Larry Stockmeyer"]
venue: "Journal of the ACM 35(2), pp. 288–323"
year: 1988
paper_url: "https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf"
doi: "10.1145/42282.42283"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "What must a network eventually do for replicas to reach agreement? Two precise interpretations of partial synchrony put different limits on what a timeout can tell us."
key_results:
  - "A delay bound can hold throughout an execution while its value is unknown to the protocol."
  - "Alternatively, the bound can be known in advance and take effect only after an unknown stabilization time."
  - "The minimum group size depends on both the timing assumptions and the failures the protocol must tolerate."
tags: [consensus, fault-tolerance, distributed-systems]
---

{% include research-revision.html slug="consensus-in-the-presence-of-partial-synchrony" %}

## Read the same timer in two networks

A replica has waited 100 milliseconds for a peer. In one network, every message between correct processes arrives within some fixed time, but the designer has never learned the bound. It might be 400 milliseconds. A response that misses the 100-millisecond timer can still be perfectly ordinary. Progress is possible if the protocol can eventually allow enough time.

In the second network, the designer knows a 100-millisecond delivery bound will hold after communication stabilizes. Earlier delays can be arbitrarily long. Nobody receives a trusted notification that stabilization has happened. A timely exchange at noon therefore cannot certify that all subsequent exchanges will be timely. The two models attach uncertainty to different quantities, the bound itself and the time at which it begins to hold.[^models]

## Why an old decision must survive the bad interval

Imagine that two release coordinators record different final values at noon. Even if the network behaves perfectly from 12:01 onward, the conflicting decisions already exist. Any *finite* interval of bad communication could be followed by stabilization. The safety rules must therefore preserve agreement throughout those intervals. The promise of eventual good communication can support a proof that the protocol ultimately finishes.

This is the reason to ask two questions about a timeout in an actual protocol. What actions may a replica take when the timeout fires? Which earlier decisions must those actions preserve? Starting a new round can be safe if its rules carry forward the necessary evidence.

## Use Table I by row and column

Take the column for partially synchronous communication and synchronous processors in Table I. Under its fail-stop model, tolerating one faulty processor requires at least three processors. In the authenticated Byzantine row of that same column, it requires at least four. A crashed member can withhold participation. A Byzantine member can also tell different peers incompatible stories under its own identity. Both results depend on the column’s timing model and the paper’s validity conditions. Changing either calls for reading the relevant cell and qualifications again.[^bounds]

Read sections 1.1–1.4 to identify which part of the system has a timing bound, then compare the model in [FLP](/papers/impossibility-of-distributed-consensus/). Then open [HotStuff](/papers/hotstuff/) (section 3 of the original paper). When does its delay bound start holding, and what lets a correct leader advance sooner?

[^models]: Cynthia Dwork, Nancy Lynch, and Larry Stockmeyer, [original journal paper, introduction and section 1.1](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf), 1988.
[^bounds]: Dwork, Lynch, and Stockmeyer, [Table I and the discussion on pp. 290–292](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf#page=4).
