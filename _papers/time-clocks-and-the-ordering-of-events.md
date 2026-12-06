---
title: "Time, Clocks, and the Ordering of Events in a Distributed System"
slug: time-clocks-and-the-ordering-of-events
paper_authors: ["Leslie Lamport"]
venue: "Communications of the ACM 21(7), pp. 558–565"
year: 1978
paper_url: "https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/Time-Clocks-and-the-Ordering-of-Events-in-a-Distributed-System.pdf"
doi: "10.1145/359545.359563"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "When two machines disagree about time, a message can still establish which event came first. Lamport shows how much order we can reconstruct from that evidence."
key_results:
  - "The order of events on each process, together with message sends and receives, defines a partial order across processes."
  - "Logical clocks assign increasing numbers along a causal path. Independent events can also receive different numbers."
  - "A fixed rule for breaking ties extends the partial order into a total order for a distributed algorithm."
tags: [distributed-systems, consensus, logical-clocks]
---

{% include research-revision.html slug="time-clocks-and-the-ordering-of-events" %}

## Which events could have influenced each other?

A reader approves an article, and an editor publishes it after receiving the approval. The approval must precede publication even if the editor’s wall clock reads a minute earlier. Now add a photographer who uploads an image from another computer. Without a message connecting that upload to either editorial event, the system has no evidence about their causal relationship.

Lamport calls the relation *happened before*. It starts with events that a single process performs in sequence and with a message’s journey from send to receipt. It also extends along chains of these steps. Two events are concurrent in this model when neither can reach the other along such a chain. They can be far apart in wall-clock time.[^clock]

## Put numbers on the example

Give each process a counter starting at zero. In this example, it advances by one for each local event or send. On receipt, the process takes the larger of its own counter and the incoming timestamp, then adds one. This is one implementation of the paper’s clock rules.

| Process | Event | Logical clock |
| --- | --- | --- |
| Reader | Records approval | 1 |
| Reader | Sends approval to the editor | 2 |
| Editor | Receives the approval | 3 |
| Photographer | Uploads an image independently | 1 |

The reader’s approval at 1 can influence the editor’s receipt at 3. The photographer’s upload at 1 has the same numerical relation to 3, yet has no such path. Even with all four records in front of us, sorting by their numbers loses the distinction. A stable process identifier can break the tie between the two events at 1 so that everyone sorts the same records identically.

## From a sorted log to a working service

In the paper’s mutual-exclusion example, processes use timestamped requests to determine who may use a shared resource. A process also needs evidence from its peers before acting on the head of its queue. An earlier request could still be in transit. Sorting the requests already in hand leaves that possibility open. A stopped participant can hold up that algorithm.

Start in the original with the spacetime diagram and the *Clock Condition*. Then read the resource-request rules under *Ordering the Events Totally* and identify which rule requires communication after a request. [Paxos Made Simple](/papers/paxos-made-simple/) addresses the separate problem of preserving a choice while some participants crash.

[^clock]: Leslie Lamport, [original paper, pp. 558–562](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/Time-Clocks-and-the-Ordering-of-Events-in-a-Distributed-System.pdf), 1978. The closing sections treat physical clocks separately.
