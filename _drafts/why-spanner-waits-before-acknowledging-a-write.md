---
title: "Why Spanner Waits Before Acknowledging a Write"
subtitle: "Two editors coordinate by phone. How can a database put their writes in the right order when it never heard the call?"
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [spanner, distributed-clocks, external-consistency]
excerpt: "Two editors coordinate by phone. How can a database put their writes in the right order when it never heard the call?"
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A picture editor in Paris approves a photograph for the front page. When the database confirms the approval, she calls the production desk in Montréal. A producer there marks the edition ready for press. The two transactions update different records. Neither application sends the database a record of the phone call. Yet an archive search that shows the edition ready while the photograph still awaits approval would give the newsroom good reason to distrust its records.

There are several perfectly good serial orders for two writes to unrelated records. Only one fits what the editors saw. In Spanner’s default, serializable isolation mode, a transaction that finishes before another begins must precede it in the database’s serial history. This constraint, called *external consistency*, matters most in examples like the newsroom, where neither a shared row nor an application message tells the database which write came first.[^1]

## What a clock can promise

Imagine asking two computers for the time. One answers “between 98 and 104 milliseconds,” the other “between 101 and 107.” Even if both are honest and accurate about their uncertainty, their answers alone leave the order of the readings open. If the second computer instead reports a lower bound of 105, the intervals establish an order. Whatever instant the first reading represented has already passed by the second reading.

TrueTime gives Spanner an interface for making that distinction. A call to `TT.now()` returns an interval containing the actual time of the call. In the original Spanner design, machines polled time references backed by GPS and atomic clocks, and allowed the uncertainty bound to grow between synchronizations. The clocks could drift. The database needed the interval to keep covering real time through that drift. A wider, accurate interval costs time during a commit. An interval that excludes real time invalidates the ordering argument.[^2]

To see how Spanner uses the interval, follow the coordinator processing a write. After receiving the commit request, it chooses a timestamp at least as large as the upper bound it sampled. Earlier assignments and other participants’ prepare timestamps can impose further constraints. Before a client can observe the commit, the coordinator checks that a fresh clock reading has a **lower** bound strictly greater than the assigned timestamp. This second step is *commit wait*.[^3]

## The millisecond that changes the answer

Here is an invented trace of the newsroom’s two writes. The times are milliseconds from a common origin. The first column gives an observer’s hypothetical knowledge of real time. The coordinators get only the intervals in the third column. Assume the approval’s other commit requirements have finished by time 107.

| Real time | Event | Clock interval | What the coordinator can conclude |
| --- | --- | --- | --- |
| 101 | Paris chooses the approval timestamp | [98, 104] | Timestamp 105 satisfies the sampled upper bound. |
| 107 | Paris checks whether it can acknowledge | [105, 109] | The lower bound equals 105. The check still fails. |
| 109 | Paris checks again | [106, 112] | Every possible current time exceeds 105. Paris can acknowledge. |
| 5,111 | Montréal begins the edition update, after hearing from Paris | — | The two transactions did not overlap. |
| 5,113 | Montréal chooses the readiness timestamp | [5109, 5116] | Timestamp 5,117 is eligible, assuming no higher constraint. |

The interesting row is 107. An observer with access to real time knows the timestamp is already in the past. The coordinator has no evidence that rules out the endpoint 105. At 109 it does. When Montréal later chooses its timestamp, its upper bound must reach at least the actual time of its reading. Consequently its timestamp must exceed the first transaction’s. Montréal can draw that conclusion without contacting Paris to compare timestamps. Its own commit must still meet the same visibility rule.[^4]

The argument for the two writes fits on one line. **Paris’s commit timestamp < Paris’s acknowledgment time < Montréal’s start time ≤ Montréal’s commit timestamp.** Commit wait establishes the first inequality. The phone call establishes the second. Sampling the upper bound after the second transaction began establishes the third. This rule leaves the order of overlapping transactions open whenever other constraints permit either order.

Now query the newsroom archive at timestamp 110 once both writes are complete. The approval at 105 belongs in that snapshot. The readiness mark at 5,117 does not. Suppose a particular replica can establish that its data is complete only through 103. Even a perfect clock reading today would tell it nothing about a missing update with yesterday’s timestamp. To serve the snapshot from that replica, its *safe time*, the timestamp through which its state is complete, must advance to at least 110.[^5]

## Which part of the delay reaches the client?

Consider two versions of the same commit. In both, the coordinator can establish that the chosen timestamp is in the past eight milliseconds after selecting it. In one version, the required acknowledgments from replicas arrive after twelve milliseconds. In the other, they arrive after three. If the two conditions progress in parallel, the earliest time both hold is twelve milliseconds in the first version and eight in the second. The extra delay attributable to the clock check on that part of the path is zero and five milliseconds, respectively. These are illustrative numbers. Neither includes client transit, lock contention or work completed before timestamp selection.[^6]

That distinction matters when reading the 2012 paper. Its authors reported a typical uncertainty half-width ranging from roughly one to seven milliseconds between polls in the deployment they described. Half-width is a property of a clock reading. Residual commit wait is a property of a transaction’s execution. Treating seven milliseconds as a write-latency budget confuses the two, even for the historical deployment. In managed Spanner today, the documented write path also depends on the data touched. A write spanning multiple splits uses two-phase commit, while one targeting a single split can bypass that coordination step.[^7]

## What a hybrid logical clock would learn from the phone call

Leslie Lamport defined a relation between events using local execution order, messages and the chains these form. A logical clock can assign a later number to every event reached along such a chain. Two numbers printed in increasing order, however, cannot tell an observer whether one event caused the other. Two independent processes can generate ordered numbers just as easily.[^8]

Kulkarni and colleagues’ hybrid logical clock (HLC) gives an event a pair of numbers. The first tracks the largest physical-clock value the process has learned, including values in incoming timestamps. The second orders events that share that first value. Suppose a server whose physical clock reads 108 receives a message stamped `(112, 0)`, and its own previous HLC has a first component below 112. It can stamp the receipt `(112, 1)`. The recipient has enough information to preserve the send-before-receive order immediately.[^9]

Return to the phone call, in a separate example with independent local clocks. Suppose Paris’s HLC stamps the approval `(112, 0)`. The editor tells Montréal the good news by voice. Its database server has heard nothing from Paris, its previous HLC is below 108, and its local physical clock now reads 108. The HLC rules permit it to stamp the edition update `(108, 0)`. Those timestamps reverse the order both editors witnessed. Had the second request carried Paris’s timestamp into Montréal’s HLC update, the information available there would have been different. A database using HLCs can add transaction protocols to enforce stronger guarantees. The HLC comparison on its own accounts only for the event order conveyed to the clock.[^10]

The question to ask of a timestamped archive is what entitled the system to acknowledge each write. Was an observation carried forward in a message? Did a replica prove it had caught up? Did a coordinator establish that a chosen time had passed before calling a transaction complete? In the newsroom, an entire phone call sits outside the database’s view. Spanner can nevertheless preserve the sequence the editors saw because the first acknowledgment places a bound on the actual time at which the second transaction could have begun.

[^1]: [Google Cloud’s external consistency documentation](https://docs.cloud.google.com/spanner/docs/true-time-external-consistency)

[^2]: [Corbett and colleagues, OSDI 2012, section 3](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf#page=5)

[^3]: [Spanner, timestamp rules, section 4.1.2](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf#page=7) · [Read-write transaction implementation, section 4.2.1](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf#page=8)

[^4]: [Google’s worked description of timestamp selection and commit wait](https://cloud.google.com/blog/products/databases/strict-serializability-and-external-consistency-in-spanner)

[^5]: [Spanner, section 4.1.3](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf#page=7)

[^6]: [Google’s explanation of the overlap with Paxos replication](https://cloud.google.com/blog/products/databases/strict-serializability-and-external-consistency-in-spanner)

[^7]: [Original deployment measurements, section 3](https://www.usenix.org/system/files/conference/osdi12/osdi12-final-16.pdf#page=5) · [Google Cloud’s guide to Spanner reads and writes](https://docs.cloud.google.com/spanner/docs/whitepapers/life-of-reads-and-writes)

[^8]: [Lamport, *Time, Clocks, and the Ordering of Events in a Distributed System*](https://lamport.azurewebsites.net/pubs/time-clocks.pdf)

[^9]: [Kulkarni and colleagues, figure 5](https://cse.buffalo.edu/tech-reports/2014-04.pdf#page=5)

[^10]: [HLC paper, sections 1 and 3](https://cse.buffalo.edu/tech-reports/2014-04.pdf)
