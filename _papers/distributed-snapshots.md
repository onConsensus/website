---
title: "Distributed Snapshots: Determining Global States of Distributed Systems"
slug: distributed-snapshots
paper_authors: ["K. Mani Chandy", "Leslie Lamport"]
venue: "ACM Transactions on Computer Systems 3(1), pp. 63–75"
year: 1985
doi: "10.1145/214451.214456"
paper_url: "https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/Determining-Global-States-of-a-Distributed-System.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two workers can each report an empty queue while a job is traveling between them. Chandy and Lamport show how to include the missing channel state in a snapshot."
key_results:
  - "Markers let processes record a consistent global state while application messages continue to move."
  - "The recorded state includes both local process states and messages that cross the recording boundary."
  - "A legal reordering of the computation passes through the recorded state between the beginning and end of the snapshot."
tags: [distributed-systems, causal-order, snapshots]
---

{% include research-revision.html %}

## The job missing from two queues

Suppose workers A and B pass a single job ticket back and forth. A worker removes the ticket from its own queue as it sends the ticket to the other worker. A monitor asks each worker how many tickets it holds. Two answers of zero could mean the ticket disappeared. They could also mean the monitor overlooked the channel between them.

1. A starts a snapshot, records its empty queue, and sends a marker to B. A begins recording messages that arrive from B.
2. Before receiving A’s marker, B sends its ticket to A and empties its own queue. B then receives the marker, records its empty queue and sends a marker back.
3. A receives the ticket and subsequently B’s marker. A records the ticket as the state of the channel from B to A and closes that channel’s record.

The snapshot contains zero tickets at A, zero at B, and one traveling from B to A. A may already be doing the job by the time the snapshot is assembled. The ticket in the channel record explains where it belongs at the snapshot boundary.[^algorithm]

## Why the marker works

In the paper’s model, a channel delivers messages reliably in the order sent. B sent the ticket before recording its state, then sent its marker before sending further application messages on that channel. The order of arrival at A therefore supplies the boundary A needs. Without the ordering assumption, a marker could overtake the ticket in this example. A would close its record too early.

Section 4 asks whether the assembled snapshot ever occurred at a single instant. The proof permits independent events to exchange places. It finds a legal ordering that passes through the recorded state and still reaches the state at the end of the snapshot. [Lamport’s paper on event ordering](/papers/time-clocks-and-the-ordering-of-events/) gives the causal vocabulary for that argument.[^state]

## When an empty snapshot settles a question

Imagine a closed job system in which idle workers produce no new jobs on their own. If every worker is idle and every channel is empty, work has terminated. That property persists. Section 5 explains why a consistent snapshot can detect such a property. An intake service that accepts new jobs tomorrow needs a different definition of completion.[^state]

[^algorithm]: K. Mani Chandy and Leslie Lamport, [published paper, sections 3.2–3.3, marker rules and termination](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/Determining-Global-States-of-a-Distributed-System.pdf#page=8), 1985.
[^state]: Chandy and Lamport, [sections 4–5, recorded states and stable properties](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/Determining-Global-States-of-a-Distributed-System.pdf#page=9).
