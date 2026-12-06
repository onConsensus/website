---
title: "Linearizability: A Correctness Condition for Concurrent Objects"
slug: linearizability
paper_authors: ["Maurice P. Herlihy", "Jeannette M. Wing"]
venue: "ACM Transactions on Programming Languages and Systems 12(3), pp. 463–492"
year: 1990
doi: "10.1145/78969.78972"
paper_url: "https://www.cs.cmu.edu/~wing/publications/HerlihyWing90.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two reads can each overlap the same update and still give an impossible pair of answers. A history of calls and replies makes the contradiction visible."
key_results:
  - "A linearizable history admits a legal sequential ordering that preserves the precedence of calls whose execution intervals do not overlap."
  - "An unfinished call may already have taken effect. The definition allows a history to be extended with responses to some pending calls."
  - "Linearizability is local. Checking the history of each object suffices to establish the property for the collection of objects."
tags: [linearizability, consistency, distributed-systems]
---

{% include research-revision.html %}

## Two reads during one increment

A shared counter starts at 20. A writer calls `increment` once. While the writer waits for its reply, another client reads the counter twice. The second read starts after the first reply arrives. The writer then receives confirmation. There are no other operations on the counter.

| First read | Second read | Where could the increment take effect? |
| ---: | ---: | --- |
| 20 | 20 | After both reads, before the writer receives confirmation |
| 20 | 21 | Between the reads |
| 21 | 21 | Before both reads, after the writer calls `increment` |
| 21 | 20 | No position fits both answers |

Either read considered alone could return 20 or 21. Together, the last pair would require a counter with a single increment to go backwards. The reader’s own sequence of calls establishes the order of the reads. A test can capture that evidence without comparing timestamps from different machines.

## What the history has to explain

Herlihy and Wing start with an object's ordinary, sequential behavior. An increment increases the counter by one, and a read returns its current value. For a concurrent history, try arranging the operations in a single sequence that produces every observed response. Place each operation somewhere between its call and its reply. A response observed before another call begins fixes their relative order. For this example, every valid row in the table has such an explanation.[^definition]

Section 2.2 also handles calls whose responses have yet to arrive. Suppose the writer disconnects, and the next reader sees 21. The missing acknowledgment leaves room for the increment to have taken effect. A retry mechanism must separately decide whether a repeated request represents the same increment.

## Where the object boundary matters

Section 3.1 proves that the test composes across objects. Two individually linearizable counters can nevertheless expose an intermediate balance when an application moves a credit by decrementing one and then incrementing the other. The application issued two operations and a reader can run between them. A specification that promises an indivisible transfer must define that larger operation.[^locality]

Read section 2.2 with the table in hand, then try the reverse question in [Gilbert and Lynch’s partition example](/papers/brewers-conjecture/). Which response could a replica promise when it cannot hear about earlier writes?

[^definition]: Maurice P. Herlihy and Jeannette M. Wing, [published paper, section 2.2, pp. 468–470](https://www.cs.cmu.edu/~wing/publications/HerlihyWing90.pdf#page=6), 1990.
[^locality]: Herlihy and Wing, [section 3.1, Theorem 1](https://www.cs.cmu.edu/~wing/publications/HerlihyWing90.pdf#page=8).
