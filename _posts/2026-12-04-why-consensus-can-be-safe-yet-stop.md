---
title: "Why consensus can be safe yet stop"
subtitle: "What FLP, partial synchrony, failure detectors, and randomization actually promise."
author: guillaume-lauzier
date: 2026-12-04 08:00:00 +0000
section: research
tags: [consensus, liveness, distributed-systems, protocol-review]
excerpt: "A protocol can preserve every decision it has made while being unable to make the next one. Read the quantifiers behind that guarantee, then work through partitions, stabilization, failure detectors, and randomized progress."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-04
math: true
---

{% include research-revision.html slug="why-consensus-can-be-safe-yet-stop" %}

A service receives a request, accepts a connection, and continues sending heartbeats. No new decision appears. An engineer reports that consensus remains safe. A user reports that the service is unavailable. Both descriptions can be accurate.

To evaluate the situation, identify the promise attached to each verb. *Preserve* asks whether the system can contradict a decision already made. *Decide* asks whether the system eventually reaches an outcome. *Respond within two seconds* adds a deadline and a measurement boundary. Combining those claims into one word, such as “reliable,” hides the assumptions that make each claim meaningful.

This article treats crash failures unless a section explicitly says otherwise. A crashed process stops taking steps. Participants that forge messages, erase persistent promises, or execute a different protocol require a different model.

## Put the quantifiers on the page

Let $$E$$ be the set of executions permitted by a model and $$P$$ its fixed set of participants. Uniform agreement for one crash-tolerant consensus instance states

$$
\forall e\in E,\quad
\forall p,q\in P,\quad
\operatorname{decide}_e(p,v)\land\operatorname{decide}_e(q,w)
\Rightarrow v=w.
$$

The statement covers every permitted execution and every pair of processes that decide, including processes that later crash. A weaker agreement condition covers only correct processes, those that never crash in the execution. State which version a protocol claims. Validity is a separate condition restricting the decision value, for example requiring it to be a proposed value. Agreement alone would permit an unhelpful protocol that always returns the same constant.

Termination has a different shape. Every correct participant must eventually decide in every execution satisfying the progress assumptions. If $$E_L\subseteq E$$ contains those executions, the claim is

$$
\forall e\in E_L,\quad
\forall p\in\operatorname{Correct}(e),\quad
\exists t<\infty\;\operatorname{Decided}_e(p,t).
$$

The order matters. Each execution may have its own finite decision time. This formula supplies no single deadline that works for all executions.

Alpern and Schneider formalize the underlying distinction using execution prefixes. A safety violation has a finite witness that future steps cannot repair. A pure liveness condition cannot be refuted by a finite prefix alone, because some continuation could still satisfy it.[^liveness]

For the uniform agreement formula, two conflicting decisions form a finite witness. Ten minutes without a decision do not establish permanent nontermination. Ten minutes can nevertheless violate a separate two-second response objective. A practical incident report needs both kinds of judgment.

## What FLP rules out

Fischer, Lynch, and Paterson consider deterministic consensus in a fully asynchronous message-passing model with the possibility of one crash. Their admissible executions allow at most one process to stop and require messages sent to nonfaulty processes eventually to arrive. They prove that every protocol satisfying their agreement and nontriviality conditions has an admissible execution in which no decision occurs.[^flp]

The quantifier is existential over executions. The result does not predict that every run stalls or attach a probability to the troublesome run. It rules out a guarantee of termination over *all* admissible runs under those assumptions. Its proof keeps the system able to reach either decision by scheduling steps carefully, while still honoring eventual delivery.[^flp]

A timer does not, by itself, remove this uncertainty. Imagine B waiting for A. One possible history contains a crashed A. Another contains a healthy A whose messages have been delayed longer than B's timer. Up to the timeout, B can have the same observations in both histories. Changing the timeout from one second to ten seconds moves the indistinguishable prefix. To establish stronger knowledge, the model must supply something stronger than elapsed time alone.

This is a useful review question for a new protocol. When its proof says that a timed-out participant “has failed,” ask which assumption excludes the delayed-but-correct history. An implementation may safely *suspect* A and start another attempt while preserving promises from earlier attempts. Treating suspicion as permission to discard those promises needs its own argument.

## A majority can exist while progress stalls

Lamport's Paxos account separates its agreement reasoning from progress. Section 2.4 describes proposers repeatedly overtaking one another with higher proposal numbers. A distinguished proposer that can communicate with a majority supplies a route to progress, subject to the stated conditions.[^paxos]

Consider an original teaching case with five voters, A through E, and a protocol requiring three responses for its relevant quorum step. All five hold compatible durable state. The following observations are possible without any conflicting decision.

| Interval | Communication available | What the example allows |
| --- | --- | --- |
| First | A and B communicate, C, D, and E communicate | The three-node side can attempt progress |
| Second | C, D, and E reconnect, but candidates repeatedly interrupt one another | A majority is reachable, yet attempts may fail |
| Third | One candidate remains effective long enough to complete the protocol | A new decision can be reached |

In the second interval, counting reachable voters answers only one question. It says little about whether they exchange the required messages in a useful order, preserve an effective leader, or process the requests before another attempt supersedes them.

Suppose an operator “fixes” the first interval by allowing A and B to decide using two votes while C, D, and E still use three. The sets {A, B} and {C, D, E} are disjoint. The usual overlap argument between the two decision groups is gone. Any safe emergency rule would need an additional mechanism that excludes incompatible authority, such as a correctly coordinated configuration transition. The arithmetic alone cannot supply it.

This example identifies three separate investigations. Check whether enough participants can communicate, whether the protocol can finish its sequence of steps, and whether a proposed recovery changes the set of decisions considered valid. A remedy for the second problem can create the third.

## Partial synchrony adds an eventual condition

Dwork, Lynch, and Stockmeyer study two important forms of partial synchrony. In one, timing bounds exist but are unknown to the algorithm. In another, known bounds begin holding after an unknown global stabilization time, usually written GST. Their discussion separates safety under arbitrary timing from termination once the needed timing conditions hold.[^dls]

GST is a property of an execution. It is not a broadcast that tells every process the network has recovered. Nor does a low recent latency percentile prove that all future relevant communication will respect a bound. A proof can quantify over a stabilization time that operators cannot identify while the execution is running.[^dls]

For a hypothetical progress argument, assume a useful leader needs three sequential exchanges after stabilization, each bounded by $$d$$, and that all processing costs are already included in $$d$$. The resulting bound is $$3d$$ only after that leader begins those exchanges. With $$d=80$$ milliseconds, this component is 240 milliseconds. Leader selection, catch-up, and queued work need separate terms if the proof has not included them.

If the stabilization time is unknown and unbounded, adding a finite post-stabilization term does not produce a deadline measured from the original client invocation. This distinction prevents a common leap from “eventually terminates” to “always finishes quickly.”

For a continuously running service, also ask whether the useful interval lasts long enough to drain the backlog. An isolated consensus instance may decide during one favorable period while a stream of later requests continues accumulating. A throughput assumption and an admission policy are needed to analyze that queue.

## Failure detectors specify the information a proof uses

Chandra and Toueg describe failure detectors through completeness and accuracy properties. Completeness concerns eventually suspecting crashed processes. Accuracy restricts suspicions about correct ones. Their results include consensus algorithms that tolerate continuing mistakes, provided the detector satisfies the relevant eventual conditions and the required number of processes remains correct.[^detectors]

The eventual-leader abstraction $$\Omega$$ makes one useful condition especially clear. Eventually, all correct processes permanently name the same correct process. Before then, their outputs may differ and change. Chandra, Hadzilacos, and Toueg establish the associated weakest-detector result for their asynchronous crash model with a majority of correct processes.[^weakest]

“Weakest” here compares information through algorithmic reductions in a specified model. It does not mean that a particular heartbeat timeout is the cheapest implementation or that a chosen process is trustworthy against Byzantine behavior.

An implementation review can treat this abstraction as an interface. Record what consumes the detector's output. If a false suspicion triggers a new election, examine the persistent rules that protect earlier decisions. If it authorizes deletion of old state, examine why that destructive action is safe when the suspicion is wrong. The same detector output can feed operations with very different proof obligations.

For testing, create a trace in which healthy nodes are repeatedly suspected, then a trace in which suspicions settle. The first explores invariant preservation during instability. The second checks whether the implementation can use the promised stable opportunity. Neither finite test proves the eventual property for every execution, but each can expose a concrete violation of the intended design.

## Randomization changes the termination guarantee

Ben-Or gives randomized asynchronous agreement protocols. For the crash-failure protocol, a strict majority must remain correct, and the scheduler must satisfy the paper's fairness requirements. Agreement is preserved across the allowed executions, while termination occurs with probability one over the random choices for every allowed scheduler. The scheduler can adapt to past execution, so its permitted knowledge is part of the model.[^benor]

Probability one does not supply a deterministic finite deadline. It also does not make independent random elections a complete asynchronous-consensus proof. The agreement rules, fault threshold, delivery assumptions, and scheduler restrictions still need to be specified.

Here is a separate probability exercise, not a performance claim about Ben-Or's protocol. Suppose each fresh attempt succeeds with conditional probability at least $$p=1/4$$, even after any unsuccessful history. Then

$$
\Pr[\text{first }k\text{ attempts all fail}]
\leq (3/4)^k.
$$

After four attempts the upper bound is $$81/256$$, or 31.640625%. The probability of eventual failure tends to zero as $$k$$ grows, although every finite number of attempts retains a positive failure bound. Independence is sufficient for the equality case, but the stated conditional lower bound is enough for this inequality.

The exercise has no elapsed-time conclusion. If an attempt can take arbitrarily long, a bound on the number of attempts gives no fixed bound in seconds. A latency claim needs both a success argument and a model for how long the attempts take.

## Turn a theorem into a reviewable service claim

A useful protocol review can fit its central claims into a compact table.

| Claim | Assumptions to identify | Evidence to seek |
| --- | --- | --- |
| Decisions remain compatible | Fault model, persistence, quorum rules, membership | Invariant or proof plus implementation traceability |
| A decision eventually appears | Delivery, scheduling, leader or detector condition | Termination argument and recovery tests |
| A request finishes within a target | Workload, queueing, hardware, observation point | Measured latency distribution with error accounting |
| A recovery preserves accepted work | Definition of acceptance and recovery authority | Request histories across the transition |

Try a final exercise. A seven-voter service uses groups of four. Four nodes remain connected, but a storage pause prevents one of them from acknowledging durable writes. Is progress established by the network graph?

No. The graph shows a potential group of four. The required acknowledgments still depend on storage and processing. The operator should examine which step is waiting and whether the theorem's progress assumptions cover that pause. Lowering the threshold would change the safety argument without repairing the unavailable storage.

The [Paxos annotation](/papers/paxos-made-simple/) and [Raft annotation](/papers/in-search-of-an-understandable-consensus-algorithm/) give concrete protocols to inspect with this method. [Making reads correct in a replicated system](/feed/making-reads-correct-in-a-replicated-system) follows the next boundary, where a safe sequence of decisions must become a correct response to a client. For an observed finality delay, use the [fork and finality investigation guide](/feed/postmortem-shadow-fork-of-march-third) to distinguish what the evidence establishes from what the model predicts.

[^liveness]: Bowen Alpern and Fred B. Schneider, [Defining Liveness](https://www.cs.cornell.edu/fbs/publications/DefLiveness.pdf), *Information Processing Letters* 21, 1985, pp. 181–185. Sections 2–3 define safety and liveness through finite prefixes and possible extensions.
[^flp]: Michael J. Fischer, Nancy A. Lynch, and Michael S. Paterson, [Impossibility of Distributed Consensus with One Faulty Process](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf), *JACM* 32(2), 1985, pp. 374–382. Section 2 gives the admissibility and correctness definitions. Section 3 states Theorem 1 and constructs the nondeciding execution.
[^paxos]: Leslie Lamport, [Paxos Made Simple](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), 2001. Sections 2.2 and 2.4 distinguish the value-preservation rules from conditions enabling progress.
[^dls]: Cynthia Dwork, Nancy Lynch, and Larry Stockmeyer, [Consensus in the Presence of Partial Synchrony](https://courses.csail.mit.edu/6.897/fall04/papers/Dwork/consensus-in-ps.pdf), *JACM* 35(2), 1988, pp. 288–323. Section 1.2 defines the two timing models and explains the safety/termination separation. Section 2 fixes the formal model.
[^detectors]: Tushar Deepak Chandra and Sam Toueg, [Unreliable Failure Detectors for Reliable Distributed Systems](https://www.cs.toronto.edu/~christoff/files/UnreliableFailureDetectorsForReliableDistributedSystems.pdf), *JACM* 43(2), 1996, pp. 225–267. Sections 2 and 6 define detector properties and develop consensus using them.
[^weakest]: Tushar Deepak Chandra, Vassos Hadzilacos, and Sam Toueg, [The Weakest Failure Detector for Solving Consensus](https://cs.nyu.edu/~apanda/classes/sp25/papers/chandra95the.pdf), *JACM* 43(4), 1996, pp. 685–722. Section 5 defines the eventual common correct-process output. Sections 6–7 establish and interpret the reduction result.
[^benor]: Michael Ben-Or, [Another Advantage of Free Choice](https://homepage.cs.uiowa.edu/~ghosh/BenOr.pdf), *PODC*, 1983, pp. 27–30. Section 2 specifies the scheduler and fairness. Section 3 and Theorem 1 concern crash failures. The separate Byzantine protocol has different resilience requirements.
