---
title: "Where the Missing Message Goes in a Distributed Snapshot"
subtitle: "A seven-credit transfer disappears between two accurate balance reports. Count the channel contents to recover the missing money."
author: guillaume-lauzier
date: 2026-12-05 00:00:03 +0000
section: development
tags: [distributed-snapshots, checkpointing, stream-processing]
excerpt: "A seven-credit transfer disappears between two accurate balance reports. Count the channel contents to recover the missing money."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: false
---

{% include research-revision.html slug="distributed-snapshots" %}

Two payment services start the day with 60 credits between them. During a transfer, an auditor collects both balances and finds only 53. Each service has reported its balance correctly. Before opening an incident, the auditor needs one more piece of evidence. Where was the transfer message when each service took its reading?

A distributed snapshot answers that question by recording a local state at each process and accounting for the messages that cross the chosen boundaries. The recorded states can come from different moments. K. Mani Chandy and Leslie Lamport showed how the participants can choose those moments while the application continues to run. Their result is especially useful when a collection of individually accurate readings admits an impossible explanation.[^snapshot-paper]

## Which events belong together?

Imagine the history of each service as a sequence of local events. A **cut** selects a prefix of each sequence. A cut is consistent if it includes the causal predecessors of every event it includes. In particular, a recorded receive requires a recorded send. Local event order, the edge from sending a message to receiving it, and the transitive consequences of those relationships define the causal order here.[^snapshot-clocks]

There are three legitimate cases for an application message. If its send and receive both precede the cut, the receiver's state already reflects it. If both follow the cut, it belongs to future work. If the send precedes the cut and the receive follows, it belongs to the recorded channel. The fourth combination, an included receive with an excluded send, makes the cut inconsistent. Adding messages to a channel cannot repair an effect whose cause is absent.

For the worked example, assume each transfer debits the sender and sends one identified message in a single modeled event. Receipt credits the destination in another. There are no deposits, withdrawals, failures, or duplicate deliveries. Each direction has its own reliable first-in, first-out (FIFO) channel. These assumptions make it possible to check the snapshot by adding the two recorded balances to the value of transfers recorded in transit.

## Follow seven credits across the cut

North starts with 42 credits and South with 18. South sends seven to North. While those credits are on the way, North starts snapshot 12. “Marker” below means a control message carrying the snapshot identifier. It has no monetary value.

| Step | Event | Evidence for snapshot 12 |
| --- | --- | --- |
| 1 | South debits seven and sends transfer T. Its balance becomes 11. | T travels on the South-to-North channel. |
| 2 | North records 42 and sends a marker to South. | North begins recording arrivals from South. |
| 3 | North receives T and credits seven. Its live balance becomes 49. | North preserves the original 42 and logs T as channel state. |
| 4 | South receives North's marker. It records 11, marks its incoming channel empty, and sends a marker to North. | South had already sent T before taking its local snapshot. |
| 5 | North receives South's marker and closes that channel's record. | South-to-North contains T. North-to-South is empty. |

The recorded total is **42 + 11 + 7 = 60**. Restoring that state would restore North to 42, South to 11, and one pending credit for North. Delivering T once brings North to 49. An exporter that saved just the process states would restore only 53. An exporter that combined North's post-receipt 49 with South's pre-send 18 would produce 67. In that second case the receive crossed into the selected history without its send.

Here the correct recorded balances happened to coexist while T was in flight. The general result allows more freedom. Suppose North changes an unrelated display flag after recording, then South changes its own display flag before recording. If the actual run performs those changes in that order, North's old flag and South's new flag never appear together in real time. Provided the changes are causally independent, they can be reordered in a legal execution. Chandy and Lamport prove that the recorded state is reachable from the start of recording and that the actual end state is reachable from it. That is enough to support causal reasoning without assigning the snapshot a wall-clock timestamp.[^snapshot-proof]

## Why the marker must travel with the data

After a process records its own state, it sends a marker on each outgoing channel before sending later application messages on that channel. A process receiving its first marker records its state immediately. It records the first marker's channel as empty because all application messages ahead of that marker have already arrived. For every other incoming channel, it keeps the application messages that arrive after local recording and before that channel's marker. Those are precisely the messages whose send and receive straddle the cut.[^snapshot-markers]

Moving the marker onto a priority control socket can break this argument. If South's marker overtakes T, North can close its record before the seven credits arrive. Its balance and channel snapshot now both omit the transfer. FIFO delivery *within* each socket is insufficient when the proof compares events transported on different sockets. A design that separates control traffic needs another way to establish which application records belong before the boundary, such as a verifiable sequence position and an accounting of the records up to it.

Completion has separate assumptions. Every participant must record eventually, either by initiating or by being reachable from an initiator. Every channel's marker must be processed. A stalled process can delay collection indefinitely. An operator who fills a missing channel record with an empty list has changed the evidence for the snapshot. An empty recorded channel and a missing report mean different things.[^snapshot-markers]

## What a reader can infer from a snapshot

Consider a finite batch of work with closed input. A worker can become active only by receiving a work message. Once every worker is idle and every work channel is empty, there is no modeled event that can restart processing. Completion is a **stable property** in this model. Observing it in a consistent snapshot establishes completion by the end of recording. If the snapshot still contains work, completion could have occurred while the snapshot reports were being collected. A new external producer or a timer that starts fresh work would change the property being tested.[^snapshot-proof]

The same word, *snapshot*, appears in Raft's log compaction. There the evidence is a state machine image at an applied log prefix, together with its last included index and term. That tells one replica how to resume its ordered state machine. In the transfer example, North and South could each store an accurate local log index and still omit T. To restore the application across two services, the transfer needs a recoverable representation somewhere, such as channel state or a durable message log with matching consumption positions.[^snapshot-raft]

## Why a stream processor may wait or save buffers

Consider an operator that adds amounts from two input streams. A barrier on each stream separates records belonging to checkpoint 12 from later records. In an **aligned checkpoint**, once the left barrier arrives the operator stops consuming later left records while it processes earlier right records up to the right barrier. If the next left record is +5 and an earlier right record is +2, the saved total includes the +2. The +5 is processed on the far side of the boundary. On an acyclic dataflow this arrangement can represent the checkpoint using operator states and replayable source positions. On a cycle, waiting on every input can leave operators waiting on each other. Carbone and colleagues give a separate algorithm that logs records on selected feedback edges.[^snapshot-abs]

The Flink 1.20 documentation describes another choice for a congested pipeline. An **unaligned checkpoint** permits a barrier to overtake buffered records and accounts for the overtaken data in persistent channel state. This can reduce time spent waiting for alignment while increasing checkpoint I/O. During recovery, operators restore the in-flight data as well as their saved state and source positions. Changing the ordering rule works because the checkpoint format changes with it.[^snapshot-flink]

## Exercise in restoring the receiving operator

An aligned checkpoint saves a running total of 81. The left source will resume at its **next unread** record, L31, worth +5. The right source will resume at its next unread record, R19, worth +2. There are no other records in this exercise. An engineer proposes editing the left position to L32 before restarting because monitoring shows that L31 ran once immediately after the checkpoint. What total would each recovery produce?

**Answer.** The documented positions produce 88 after both additions. Starting at L32 produces 83. The saved operator state is 81 and excludes L31, even if the failed execution later processed it. If L31 also sent an external notification, restoring the stream still has to deal with that external effect. A destination that atomically records a stable event ID with its effect can make a retry harmless. A sink transaction coordinated with checkpoint completion is another design. The number 88 tells us about internal state recovery. Determining what the recipient saw requires the delivery contract at the sink.[^snapshot-sink]

[^snapshot-paper]: K. Mani Chandy and Leslie Lamport, [“Distributed Snapshots: Determining Global States of Distributed Systems”](https://lamport.azurewebsites.net/pubs/chandy.pdf), *ACM Transactions on Computer Systems* 3(1), 1985, §§1–2. The paper defines global state over both processes and channels.
[^snapshot-clocks]: Leslie Lamport, [“Time, Clocks, and the Ordering of Events in a Distributed System”](https://lamport.azurewebsites.net/pubs/time-clocks.pdf), *Communications of the ACM* 21(7), 1978, “The Partial Ordering,” pp. 558–559.
[^snapshot-proof]: Chandy and Lamport, [§§4–5, Theorem 1 and stable-property detection](https://lamport.azurewebsites.net/pubs/chandy.pdf). These establish the reachability relationships that distinguish a causal observation from a simultaneous photograph.
[^snapshot-markers]: Chandy and Lamport, [§§3.1–3.3, marker rules and termination](https://lamport.azurewebsites.net/pubs/chandy.pdf). Section 3.3 gives the reachability and eventual marker-processing conditions.
[^snapshot-raft]: Diego Ongaro and John Ousterhout, [“In Search of an Understandable Consensus Algorithm,” extended version](https://raft.github.io/raft.pdf), §7, especially Figures 12–13.
[^snapshot-abs]: Paris Carbone, Gyula Fóra, Stephan Ewen, Seif Haridi, and Kostas Tzoumas, [“Lightweight Asynchronous Snapshots for Distributed Dataflows”](https://arxiv.org/abs/1506.08603), 2015, §§4.2–4.3 and Algorithms 1–2.
[^snapshot-flink]: Apache Flink, [“Stateful Stream Processing,” release 1.20](https://nightlies.apache.org/flink/flink-docs-release-1.20/docs/concepts/stateful-stream-processing/), especially “State Persistence,” “Barriers,” “Unaligned Checkpointing,” and “Unaligned Recovery.”
[^snapshot-sink]: Apache Flink, [“An Overview of End-to-End Exactly-Once Processing in Apache Flink (with Apache Kafka, too!)”](https://flink.apache.org/2018/02/28/an-overview-of-end-to-end-exactly-once-processing-in-apache-flink-with-apache-kafka-too/), 2018, discussion of checkpoint completion and external sink transactions.
