---
title: "When an EPaxos Dependency Graph Is Ready to Execute"
subtitle: "An inventory example separates quorum agreement, dependency closure and recovery, with the original protocol distinguished from EPaxos*."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["epaxos", "dependency-graphs", "consensus", "recovery"]
excerpt: "An inventory example separates quorum agreement, dependency closure and recovery, with the original protocol distinguished from EPaxos*."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A replicated inventory service records a command as committed, yet the customer still cannot receive its result. That can be a legitimate state in a dependency-based replication protocol: the command's ordering information is agreed, but another command needed for execution remains unresolved. Investigating the delay requires following dependencies through the replicated state, rather than counting acknowledgements alone.

Egalitarian Paxos, or EPaxos, distributes coordination across commands instead of requiring one permanent leader. Its 2013 design agrees on commands and ordering attributes, then executes according to their dependency relationships.[^original] The distinction is useful, but the protocol's history also matters. Subsequent work found correctness problems in recovery. This article uses an original inventory example to explain execution and treats the corrected EPaxos* protocol as a separately specified algorithm.

## Four commands and one observable result

Suppose inventory starts at four units and an unrelated alert flag starts as false. The following commands are illustrative, not a measurement from a deployment. Mutations return a fixed acknowledgement; only the read returns an inventory value.

| Identifier | Command | Dependency identifiers in the agreed example |
|---|---|---|
| 11 | Set inventory to 10 | 12 |
| 12 | Add 3 to inventory | 11 |
| 13 | Set the unrelated alert flag to true | None |
| 14 | Read inventory | 11 and 12 |

Commands 11 and 12 do not commute. Executing 11 then 12 produces inventory 13; reversing them produces 10. Command 13 can move around either mutation without changing their results, given the explicitly separate state and fixed acknowledgements. A real application must include return values and side effects when making that assessment. Two operations that leave the same final database contents can still conflict if they return different answers depending on execution order.

The table describes a possible agreed graph, not a claim that every network schedule generates these edges. Commands 11 and 12 form a strongly connected component: following dependencies from either eventually returns to the starting command. Command 14 depends on that component; command 13 stands alone.

For this example, use EPaxos*'s dependency-closed committed subgraph, ordering its strongly connected components and then commands within each component by identifier.[^star] Original EPaxos instead uses sequence numbers inside components, with consistent tie-breaking.[^original] These execution conventions should not be mixed when implementing either protocol.

The component containing 11 and 12 therefore executes 11 first and 12 second under our chosen rule. The subsequent read returns 13. The flag update may execute before that component, between it and the read, or after the read. Its placement cannot change the read's answer under the stated application semantics.

This calculation makes an important verification target concrete. Replicas need agreement about each command's payload and dependencies, plus compatible execution rules. Giving the same payload identifier different dependency sets can change which operations become ready and how a later read is ordered.

## A committed command can remain outside the ready graph

Now inspect a replica where commands 11, 13 and 14 are committed, while 12 remains preaccepted. The ready subgraph contains only 13. Command 11 reaches unresolved command 12; command 14 reaches it as well. Executing the read immediately would expose a result before the required component is settled.

When 12 becomes committed, the inventory component and read become eligible. The replica can execute 11, 12 and then 14, skipping any already executed independent flag update. The intermediate state was not proof of a consensus failure. It was evidence of unfinished work on a reachable dependency.

For this service, a useful incident record would contain the blocked command, its transitive dependency identifiers, each dependency's phase, and the process currently attempting recovery. Reporting only the number of committed requests conceals the reason the customer is waiting. Conversely, measuring only successful completions can conceal a growing inventory of unresolved commands that will later affect tail latency.

This is a proposed diagnostic design for the example. It follows the observable distinction between agreement and application execution; it is not an assertion that an existing EPaxos implementation exports these metrics.

## Count the variant before counting the replicas

The original paper describes a basic variant and a fully optimized variant. With **n = 2f + 1**, the basic fast quorum has **2f** members. The optimized fast quorum has **f + floor((f + 1)/2)** members. Both counts **include the command coordinator**; the slow quorum has **f + 1** members.[^original]

| Replicas n | Crash bound f | Basic fast quorum | Optimized fast quorum | Slow quorum |
|---:|---:|---:|---:|---:|
| 3 | 1 | 2 | 2 | 2 |
| 5 | 2 | 4 | 3 | 3 |
| 7 | 3 | 6 | 5 | 4 |
| 9 | 4 | 8 | 6 | 5 |

For five replicas, saying “EPaxos needs four for the fast path” describes the basic variant. Saying “three, including the coordinator” describes the optimized quorum size. Neither number alone specifies the decision rule: the replies must satisfy that variant's attribute and recovery conditions. Matching payload bytes alone are insufficient.

The corrected, optimized EPaxos* analysis separates the overall crash tolerance **f** from **e**, the number of other process failures compatible with its defined fast execution condition. Its parameter bound is:[^star]

$$
n \geq \max\{2e+f-1,\;2f+1\}.
$$

For **n = 5, f = 2, e = 2**, the right side is max(5, 5), so the bound holds. The corresponding **n − e** fast quorum has three processes. For **n = 7, f = 3**, choosing **e = 2** satisfies max(6, 7); choosing **e = 3** would require at least eight processes. These substitutions show why **e** is a failure allowance, not the quorum size.

Fast execution requires timing and nonconflict assumptions. Choosing a fixed quorum in advance also makes that fast attempt vulnerable to a failure inside the chosen set.[^star] A reachable majority therefore does not promise that every contentious request finishes after one round trip.

## Recovery must preserve what may already have been decided

Pierre Sutra's counterexample identified a ballot-tracking error in the original specification and implementation. A replica's current ballot and the ballot in which it last voted serve different purposes. Conflating them during recovery can make replicas disagree about a command's dependencies and violate linearizability.[^counterexample]

Consider what the distinction means for an incident log. A process may promise to participate only in a newer ballot without having cast any new vote. Its promise is fresh; the evidence accompanying its previously accepted command is older. A recovery procedure that interprets the fresh promise as a fresh acceptance is ranking the wrong historical event. This explanation is a diagnostic interpretation of the documented flaw, not a new counterexample trace.

Sutra supplied an executable TLA+ counterexample artifact. Its README also cautions that adding a last-vote ballot variable does not itself establish correctness of the resulting algorithm.[^artifact] A locally plausible patch therefore needs analysis of the full recovery path, including interactions with optimized fast decisions.

EPaxos* replaces recovery and supplies correctness proofs. Version 3, dated 4 May 2026, also analyzes an original-EPaxos recovery deadlock. Its model permits crashes, assumes partial synchrony and states liveness for finitely many submitted commands; Byzantine replicas are outside that model.[^star] Those results concern the specified algorithm and do not certify every repository carrying the EPaxos name.

For the inventory service, the review question is precise: after a coordinator disappears, can recovery preserve any decision already possible from the recorded evidence, while eventually resolving command 12? Fault tolerance requires both parts. The numerical quorum table supplies useful arithmetic but cannot answer that question by itself.

## Measure the dependency wait as part of the operation

The NSDI 2021 *EPaxos Revisited* study found that workload and conflicts materially affected operation latency, and that the original evaluation did not capture their full impact.[^revisited] Its experimental results are not universal predictions for this inventory service.

A suitable evaluation here would separate time spent establishing agreement, waiting for dependencies, recovering missing decisions and executing application code. The workload should deliberately vary how often inventory mutations overlap, while keeping the independent alert updates as a comparison. Reports should identify the protocol version and count client-visible completions, including the requests that stall.

The decisive artifact is a reproducible execution trace: all replicas ultimately return 13 for the example read, despite admissible message delays and coordinator crashes, or the trace explains a specific violated assumption. That is a substantially stronger result than demonstrating that the system sometimes gathers a fast quorum.

[^original]: Iulian Moraru, David G. Andersen and Michael Kaminsky, [“There Is More Consensus in Egalitarian Parliaments”](https://www.cs.cmu.edu/~dga/papers/epaxos-sosp2013.pdf), SOSP 2013, §§4.3–4.4. The quorum sizes in the table use the paper's convention including the command leader. Its original correctness claims must be read alongside the later counterexamples below.
[^star]: Fedor Ryabinin, Alexey Gotsman and Pierre Sutra, [“Making Democracy Work: Fixing and Simplifying Egalitarian Paxos,” extended version 3](https://arxiv.org/html/2511.02743v3), 4 May 2026, §§2–6 and Appendix E. The OPODIS 2025 proceedings version was [published on 7 January 2026](https://doi.org/10.4230/LIPIcs.OPODIS.2025.22). This article uses the extended version's execution rule and optimized parameter bound.
[^counterexample]: Pierre Sutra, [“On the Correctness of Egalitarian Paxos,” arXiv version 2](https://arxiv.org/abs/1906.10917v2), 30 July 2019; published in *Information Processing Letters* 156, 105901, 2020, [DOI 10.1016/j.ipl.2019.105901](https://doi.org/10.1016/j.ipl.2019.105901).
[^artifact]: Pierre Sutra, [“On the Correctness of Egalitarian Paxos,” accompanying counterexample repository](https://github.com/otrack/on-epaxos-correctness), README and `tla+/CounterExample.cfg`, consulted 6 December 2026. The article discusses the artifact's documented scope; it does not report running its model checker or auditing a production implementation.
[^revisited]: Sarah Tollman, Seo Jin Park and John Ousterhout, [“EPaxos Revisited”](https://www.usenix.org/conference/nsdi21/presentation/tollman), NSDI 2021, pp. 613–632, abstract and evaluation methodology.
