---
title: "When Leaderless Consensus Has to Wait"
subtitle: "EPaxos can order conflicting reservations through their dependencies. The warehouse example shows what fast commitment still leaves a customer waiting for."
author: guillaume-lauzier
date: 2026-12-05 00:00:01 +0000
section: research
tags: [epaxos, state-machine-replication, fast-paths]
excerpt: "EPaxos can order conflicting reservations through their dependencies. The warehouse example shows what fast commitment still leaves a customer waiting for."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-05
math: true
---

{% include research-revision.html slug="leaderless-dependencies" %}

Two regional offices submit orders to a replicated warehouse service. One reserves a camera, the other reserves a tripod. Both offices could receive the correct answer whichever reservation runs first. Tomorrow both offices may try to reserve the *same* camera. The service then owes each customer an answer consistent with one winner. How much ordering work should it do today for the collision that might happen tomorrow?

Egalitarian Paxos, usually called EPaxos, lets any replica coordinate a command. Its central idea is to agree on which commands must be ordered together. Commands that can safely exchange places give replicas some freedom in their local execution order. The original 2013 paper introduced this design. Subsequent work found problems in its recovery procedure, measured the cost of waiting on dependencies, and produced a revised protocol with a correctness proof. These developments answer three different engineering questions about the same attractive idea.[^original][^sutra][^revisited][^star]

## Specify what customers can observe

A deterministic state machine takes its current state and a command, then produces a new state and a response. Two commands **commute** if swapping them preserves the final state **and the response to each individual command** in every permitted starting state. Commutativity is a property of the command contract. A storage engine that looks only at the names of the columns being modified can miss a dependency in the response.[^semantics]

Suppose a command adds an amount to an unbounded integer counter and returns a fixed acknowledgment. Adding two and adding three commute. Both customers receive an acknowledgment and the final value increases by five. Now change only the response contract so each call returns the previous counter value. Starting at ten gives the following histories.

| Order of the requests | Previous value returned to the caller adding two | Previous value returned to the caller adding three | Final counter |
| --- | ---: | ---: | ---: |
| Add two, then add three | 10 | 12 | 15 |
| Add three, then add two | 13 | 10 | 15 |

The response to either customer identifies the order. A conflict detector has to classify these two commands as interfering even though an auditor comparing only the final database images would see identical counters. The warehouse contract has the same subtlety. A reservation of a camera and a reservation of a tripod commute in a model with independent stock and fixed receipts. If both return a global sequential receipt number, they now also touch observable shared state.

A conservative detector can classify more pairs as interfering than strictly necessary. This asks the ordering protocol to do extra work. A detector that misses a real conflict can let two replicas produce incompatible results. An application review can therefore start with a simple table of command pairs, the state they read or write, and their returned values. Include empty inventories, previously reserved items, and rejection responses. A single admissible starting state in which the results differ establishes a conflict.

## From a conflict to a dependency graph

The original EPaxos design uses per-command instances and agrees on execution attributes. EPaxos\*, the later revision used for the next example, has each command's coordinator propose a unique identifier, a payload, and the dependencies it already knows about. Other replicas can report additional conflicting commands they have seen. On the normal ballot, a sufficient fast quorum reporting the coordinator's original dependency set permits a fast commitment. Otherwise, after enough replies, the coordinator can take their union and seek agreement in a further exchange. The quorum and recovery rules of the chosen variant are part of this protocol.[^original][^star]

Two guarantees explain the point of that exchange. Replicas that commit the same command identifier must agree on its payload and dependency set. For two conflicting committed commands with real payloads, at least one must name the other as a dependency. The first rule gives the graph a common meaning. The second provides the ordering information required by the application.[^star]

Consider a hypothetical service with a single camera K available. Request 17 tries to reserve K for Noor. Request 29 tries to reserve K for Ivo. Request 43 updates the display title of an unrelated tripod and returns a fixed acknowledgment. Assume these operations have no other shared effects. Suppose the agreed dependencies for 17 include 29, those for 29 include 17, and 43 has no dependencies. The graph contains a cycle. A replica that waits for each individual predecessor to execute before examining the next will wait forever.

EPaxos\* instead examines a portion of the graph whose commands and transitive dependencies have all committed. Inside it, the replica groups mutually reachable commands into a **strongly connected component**. That puts 17 and 29 together. Once all prerequisite components have executed, the protocol executes this component's members in command-identifier order. With the numeric identifiers above, 17 claims the camera and 29 receives the unavailable response. Replicas may execute 43 on either side of the reservation pair. The order inside the cycle is specific to EPaxos\*. The original paper describes sequence numbers plus a tie-break for its execution variant.[^execution]

An individual commit therefore tells a customer less than a completed reservation. If the local replica knows that 17 committed, but still lacks the committed record for 29, it cannot yet determine the responses for their component. The time spent waiting for that record belongs in an application latency measurement.

## What the recovery result changed

The ability of any replica to initiate an operation removes a permanent coordinator for the entire log. Each individual command still has a coordinator. If that process stops halfway through, its replacement has to determine what other processes could already have decided about this command and its dependencies.

Pierre Sutra's analysis identified a safety issue in the original specification and implementation arising from how ballot information was tracked during recovery. The *current* ballot a process has joined and the ballot in which it *last voted* record different facts. Losing that distinction can lead replicas to disagree on a command's dependencies. A later paper by Fedor Ryabinin, Alexey Gotsman and Pierre Sutra also found a recovery liveness problem and gave EPaxos\* a different recovery procedure. Their proofs concern the specified revised algorithm. A service described simply as “based on EPaxos” needs its own account of which recovery rules it implements.[^sutra][^repair]

The revised paper specifies its progress claim in terms of finitely many submitted commands, under partial synchrony, reliable links, and a bound on crash failures. The finite-submission assumption matters for a busy service whose hot inventory item continuously attracts conflicting work. Its operators need evidence about that sustained workload in addition to a termination proof for executions where submissions eventually stop.[^semantics]

## Put the fast-path claim in numbers

Let $$n$$ count replicas and $$f$$ be the crash threshold for general resilience. Let $$e$$ be the number of initial crashes allowed in the paper's special synchronous runs when asking for fast execution of a conflict-free command. The paper defines precedence by execution at the submitting replica. If the replica submitting a second command has already executed the first, the first precedes it. Two commands can therefore count as concurrent even when their clients record different wall-clock submission times. For the fast guarantee, the command must commute with every command concurrent with it.[^semantics] In those runs, messages advance in rounds of duration $$\Delta$$ and local computation is instantaneous. Execution at the submitting replica must occur within $$2\Delta$$ of submission. This timing excludes a customer's network trip to that replica. The optimized protocol achieves the following bound, and the lower-bound theorem shows why fewer replicas cannot satisfy the same specification.[^bound]

$$
n \geq \max(2e+f-1,\;2f+1).
$$

With seven replicas and a goal of tolerating three crashes for general progress, $$2f+1=7$$. Setting $$e=2$$ gives $$2e+f-1=6$$, so seven replicas suffice for both requirements. Demanding fast execution even after three initial crashes gives $$2e+f-1=8$$. Seven are insufficient for that stronger guarantee. In either calculation, a command that races with another reservation of the same camera falls outside the stated conflict-free condition. These are thresholds in a mathematical model. Disk waits, admission queues and the return trip to a customer's office still contribute to a measured response time.

## Exercise in measuring customer wait times

Imagine 100 independent request observations. All are submitted at time zero for the purposes of this calculation. Ninety-six have committed by 20 milliseconds and return a result at 25 milliseconds. The remaining four also commit by 20 milliseconds, but each waits for a dependency and returns at 140 milliseconds. For simplicity, assume every commit occurs at exactly 20 milliseconds. What are the nearest-rank 99th percentiles for commit and response?

**Answer.** The 99th ordered commit observation is 20 milliseconds. The 99th ordered response observation is 140 milliseconds. A team that publishes only the first histogram can accurately describe every commit while giving customers the wrong expectation for the slowest reservations. In their empirical re-evaluation, Tollman, Park and Ousterhout measured workload-dependent execution delays in wide-area EPaxos and found materially worse tails in some experiments than a median commit figure suggested. Their measurements concern the implementation and workloads they studied.[^revisited]

For the warehouse, collect the latency from submission to commitment, from commitment to local execution, and from execution to the customer's reply. Record the operation pair and the overlap in demand for the same equipment alongside those times. A spike during a camera release could then be traced to competing reservations, a slow coordinating region, or a local queue. Those explanations call for different changes even when the dashboard initially shows the same delay.

[^original]: Iulian Moraru, David G. Andersen and Michael Kaminsky, [There Is More Consensus in Egalitarian Parliaments](https://www.cs.cmu.edu/~dga/papers/epaxos-sosp2013.pdf), SOSP 2013, §§4.1–4.4. The original design and its optimizations should be read alongside the later recovery research.
[^sutra]: Pierre Sutra, [On the Correctness of Egalitarian Paxos](https://arxiv.org/abs/1906.10917), *Information Processing Letters* 156 (2020), article 105901, especially the analysis of ballots and dependency agreement.
[^revisited]: Sarah Tollman, Seo Jin Park and John Ousterhout, [EPaxos Revisited](https://www.usenix.org/system/files/nsdi21-tollman.pdf), NSDI 2021, especially the evaluation and the execution-latency distributions. The 100-request exercise is an original illustration.
[^star]: Fedor Ryabinin, Alexey Gotsman and Pierre Sutra, [Making Democracy Work: Fixing and Simplifying Egalitarian Paxos](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.OPODIS.2025.22), OPODIS 2025, §§3.1–3.3, particularly Invariants 1 and 2 and Figures 1 and 3.
[^semantics]: Ryabinin, Gotsman and Sutra, [extended version, §2](https://arxiv.org/html/2511.02743v3#S2), version 3, May 2026, for the definition of commutativity, failure model, and SMR liveness condition. Leslie Lamport's [Generalized Consensus and Paxos](https://www.microsoft.com/en-us/research/publication/generalized-consensus-and-paxos/), 2005, develops the broader idea of ordering commands only as far as their semantics require.
[^execution]: Ryabinin, Gotsman and Sutra, [extended version, §3.1 and Figure 1](https://arxiv.org/html/2511.02743v3#S3.SS1), for the revised execution rule. Compare Moraru, Andersen and Kaminsky, SOSP 2013, §4.3 and its execution algorithm.
[^repair]: Ryabinin, Gotsman and Sutra, [extended version, §6](https://arxiv.org/html/2511.02743v3#S6) and appendices D and E, for the comparison, correctness proof, and finite-submission recovery issue.
[^bound]: Ryabinin, Gotsman and Sutra, [extended version, Definitions 1–3, Theorem 4 and §4](https://arxiv.org/html/2511.02743v3#S2), for the two-delay requirement, lower bound, and matching optimized construction.
