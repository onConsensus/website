---
title: "Impossibility of Distributed Consensus with One Faulty Process"
slug: impossibility-of-distributed-consensus
paper_authors: ["Michael J. Fischer", "Nancy A. Lynch", "Michael S. Paterson"]
venue: "Journal of the ACM 32(2), pp. 374–382"
year: 1985
paper_url: "https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf"
doi: "10.1145/3149.214121"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "Allow even one possible crash, and every deterministic consensus protocol has a schedule of message deliveries under which the replicas can wait forever."
key_results:
  - "In a fully asynchronous model, a deterministic protocol cannot guarantee both nontrivial agreement and termination in every admissible execution with one possible crash."
  - "The proof schedules steps so that either decision stays possible, while giving each process turns and eventually delivering its messages."
  - "A particular execution can decide quickly. The impossibility concerns the guarantee across all allowed executions."
tags: [consensus, distributed-systems, fault-tolerance]
---

{% include research-revision.html slug="impossibility-of-distributed-consensus" %}

## When is a silent replica late?

Three replicas must choose one of two proposed release dates. One stops replying. Waiting for every reply can stall the release forever if that replica has crashed. Declaring it dead after ten seconds creates a different problem. A healthy replica delayed for eleven seconds produces the same observations through the deadline. A timeout can trigger another attempt. It cannot prove which event occurred.

This example explains why a simple failure test is inadequate. A proof about *every* deterministic protocol has to do more. A protocol could exchange many messages, retry, change leaders, or decide on the strength of a quorum. The authors show that even such a protocol can have an execution with no decision under their model.[^flp]

## Keep both outcomes within reach

A *configuration* is a snapshot of all process states and messages still in flight. Imagine pausing the three replicas and saving that snapshot twice. If one permissible continuation can yield Monday and another can yield Tuesday, the configuration is *bivalent*. Once only one decision is reachable, it is *univalent*. Bivalence describes the futures that are still possible from a single snapshot, even if the processes themselves cannot tell which futures those are.

The proof first finds a bivalent starting configuration. The critical step then considers one pending event, such as the delivery of a particular message. Other steps can be arranged so that the event eventually occurs and the resulting configuration is still bivalent. Repeating this construction gives every process turns and delivers messages while continually preserving both possible outcomes. The run never needs a permanent partition. The *possibility* that one participant could crash is already built into what the protocol must tolerate.

## Reading a stalled service in light of FLP

A run that completes in a millisecond fits the theorem perfectly. Measuring a million successful runs tells us about the tested workloads. Proving guaranteed termination demands an argument that covers every schedule admitted by the model. A practical design can narrow that set by specifying when communication becomes timely enough for a leader to make progress.

Read section 2 of the journal paper for the definitions of an admissible run and a deciding run. In section 3, track the change from “there exists a bivalent start” in Lemma 2 to “this event can still occur” in Lemma 3. [Consensus in the Presence of Partial Synchrony](/papers/consensus-in-the-presence-of-partial-synchrony/) formalizes the timing assumption used in many practical answers to FLP. [Paxos Made Simple](/papers/paxos-made-simple/) shows how overlapping quorums protect earlier choices during repeated attempts.

[^flp]: Michael J. Fischer, Nancy A. Lynch, and Michael S. Paterson, [original journal paper, sections 2–3](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf), 1985.
