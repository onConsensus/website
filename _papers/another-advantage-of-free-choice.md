---
title: "Another Advantage of Free Choice: Completely Asynchronous Agreement Protocols (Extended Abstract)"
slug: another-advantage-of-free-choice
paper_authors: ["Michael Ben-Or"]
venue: "Second Annual ACM Symposium on Principles of Distributed Computing (PODC ’83), pp. 27–30"
year: 1983
paper_url: "https://homepage.cs.uiowa.edu/~ghosh/BenOr.pdf"
doi: "10.1145/800221.806707"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Why would replicas ever flip coins to reach agreement? Ben-Or gives randomness a limited job when the messages in a round leave the outcome open."
key_results:
  - "In the crash-failure protocol, agreement is preserved and the correct processes eventually decide with probability one when a majority keeps running and messages to correct processes are eventually delivered."
  - "The timing model gives no fixed deadline by which a decision must occur."
  - "The paper also gives a separate protocol for Byzantine failures with a stronger bound on the number of faulty processes."
tags: [consensus, randomization, distributed-systems]
---

{% include research-revision.html %}

## A round that can go either way

Three replicas must choose between two release dates, represented by zero and one. Each can keep working after one of its peers crashes. Waiting for all three messages would defeat that purpose, so in the crash-failure protocol each replica can move on after hearing from two participants, counting itself. A round is a label on the messages. Replicas can reach the same round at different times.[^benor]

Imagine a run in which all three are healthy. A and C start with zero, and B starts with one. A receives its own proposal and B’s. C receives its own and B’s. B receives its own and A’s. Each sees a split pair. None has the strict majority required to endorse a value in the next phase. All three send an undecided message.

Once each receives two undecided messages, each independently flips a fair coin for its next proposal. Of the eight equally likely triples of results, two put all three replicas on the same value. So in this particular situation there is a one-in-four chance that the next round starts in unanimous agreement. In that case any pair reports the same value, giving the running replicas the evidence to decide. The one-in-four calculation applies to this delivery pattern and these three flips. It does not estimate how long an arbitrary execution will last.[^benor]

## Why a coin flip is safe here

A flip chooses another *proposal*. A replica records a *decision* only after it receives the required endorsements. Those endorsements carry information into later rounds. A lagging replica cannot use a fresh coin flip as permission to overturn an established decision. Randomness gives a run a way out of repeated indecision while the message rules protect the value that gets chosen.[^proof]

Read Theorem 1 beside [the FLP impossibility result](/papers/impossibility-of-distributed-consensus/). FLP concerns deterministic protocols and every admissible execution. Ben-Or gives a probability-one termination guarantee, allowing arbitrarily long waits. Section 4 considers participants that can send conflicting messages as well as stop. The bound for that construction is fewer than one faulty process in five. The majority bound used in the three-replica example belongs to the crash model.[^benor]

[^benor]: Michael Ben-Or, [original conference paper](https://homepage.cs.uiowa.edu/~ghosh/BenOr.pdf), especially Protocol A and Theorem 1 in section 3 and Protocol B in section 4. The three-replica schedule is illustrative.
[^proof]: Marcos K. Aguilera and Sam Toueg, [full correctness proof for the crash-failure algorithm](https://cs.nyu.edu/~apanda/classes/sp26/papers/aguilera-toueg10.pdf), including the case of a strong scheduler and fewer than half the processes crashing.
