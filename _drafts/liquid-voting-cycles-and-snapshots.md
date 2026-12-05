---
title: "Where Delegated Votes Go When a Liquid Voting Graph Contains a Cycle"
subtitle: "An eight-member example traces voting weight, abstention, revocation and concentration before considering richer delegation algorithms."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: governance
tags: ["liquid-democracy", "delegation", "governance", "social-choice"]
excerpt: "An eight-member example traces voting weight, abstention, revocation and concentration before considering richer delegation algorithms."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A research cooperative lets members vote directly on equipment purchases or delegate their voting weight to someone they trust. One proposal appears to have nine votes in favor and five against. The proposal passes under a majority-of-cast-weight rule. Yet only fourteen of the cooperative's twenty eligible weight units reached a ballot. The remaining six matter if the constitution uses a different denominator.

Liquid voting makes representation a graph problem. A member's delegation can be forwarded through another member, potentially ending at a direct voter, an abstainer or a cycle. Research on ranked delegation investigates ways to select paths when members name several possible delegates.[^ranked] Before adopting such a rule, the cooperative needs an explicit account of where every unit of weight goes.

## Fix the rule before computing the result

The following weighted example is original and illustrative. The weights are an assumed constitutional allocation, not a recommendation for token voting or a claim about a deployed cooperative. Much of the cited research starts from unit-weight agents; its theorems should not automatically be transferred to every weighted extension.

For this first rule, each member either casts a direct yes/no ballot, delegates to exactly one member or explicitly abstains. A direct ballot overrides that member's default delegation. Delegations are transitive. A chain entering a cycle with no direct voter contributes no cast weight. Explicit abstention and unresolved delegation are reported separately.

| Member | Own eligible weight | Action at the snapshot | Destination |
|---|---:|---|---|
| A | 4 | Vote yes | A |
| B | 3 | Delegate to A | A |
| C | 2 | Delegate to B | A |
| D | 5 | Vote no | D |
| E | 1 | Delegate to F | Unresolved cycle |
| F | 2 | Delegate to E | Unresolved cycle |
| G | 2 | Delegate to F | Unresolved cycle |
| H | 1 | Abstain | Explicit abstention |

A receives **4 + 3 + 2 = 9** units. D casts five. E and F form a cycle, while G's path enters it, so **1 + 2 + 2 = 5** units remain unresolved. H abstains with one unit. The accounting identity is **9 + 5 + 5 + 1 = 20**.

Of the fourteen cast units, **9/14 = 64.29%** support the purchase. Cast participation is **14/20 = 70%**. A strict majority of cast weight approves it. An alternative constitution requiring strictly more than half of all twenty eligible units rejects it, because nine is not greater than ten. These are two different decision rules applied to the same recorded actions.

A user interface should therefore display the denominator alongside the percentage. “64.29% support” alone cannot tell a member whether the purchase met the actual approval rule. A separate participation quorum would add another condition that also needs a defined denominator and treatment of abstention.

## A cycle is an unresolved route, not multiplying influence

The E–F loop does not generate additional voting weight each time an algorithm traverses it. Repeatedly adding accumulated weight around the cycle would be an accounting bug. Each origin's eligible weight must enter exactly one category in the final report.

For this fixed, single-delegate graph, a traversal can mark nodes as unvisited, active or resolved. Reaching an active node detects a cycle. Memoizing each path's destination allows resolution in linear time in the number of members plus delegation edges; summing origin weights into the resolved categories preserves the total. This describes a suitable algorithm for the stated rule, not the complexity of every liquid-democracy mechanism.

There are policy alternatives. The cooperative could allow fallback delegates, require cycle participants to cast a ballot before the deadline, or leave the weight unresolved. Arbitrarily choosing the lowest-numbered cycle member as a representative would introduce a new rule that members did not authorize merely by naming one another.

Cycles also require a temporal interpretation. Brill and colleagues' IJCAI 2026 work models default delegations together with uncertain future participation. It explains how intentional cycles can arise in strategic behavior: a direct ballot by a participant can override a default delegation and provide an endpoint. This does not mean every realized election has a participating endpoint or that every cycle is harmless.[^cycles]

In our original snapshot, if F instead casts a direct yes ballot, E and G both reach F. F then represents five units, so total yes becomes fourteen, no remains five, and H still abstains. This is an alternative snapshot starting from the initial table; it is not an extra five votes added while retaining the unresolved five.

## Revocation changes the descendants too

Consider a different sequence of amendments to the initial table. First G revokes its delegation to F and delegates to D. Then B stops delegating and votes no. Each row below is a complete recomputation at a later cutoff.

| Snapshot | Yes | No | Unresolved | Abstained | Cast weight |
|---|---:|---:|---:|---:|---:|
| Initial table | 9 | 5 | 5 | 1 | 14 |
| G switches to D | 9 | 7 | 3 | 1 | 16 |
| B subsequently votes no | 4 | 12 | 3 | 1 | 16 |

G's change moves two units from unresolved weight to no. B's change has a larger effect than B's own three units: C still delegates to B, so C's two units follow B's new ballot. Five units move from A's yes total to B's no total. The last row's twelve no units comprise D's seven and B's five.

For this cooperative, the implementation should publish a snapshot identifier, eligibility allocation, issue identifier, ballot cutoff and rule version. A revocation received after the cutoff can affect a later decision without rewriting the already announced snapshot. If the organization wants a revocation window after an initial tally, that is a different procedure and needs its own finalization rule.

The practical failure to avoid is mixing times: using G's new edge, B's old delegated total and A's already accumulated weight in one tally. A ledger can record all amendments consistently while an application still combines them incorrectly. Reproducibility requires a single defined state and a deterministic resolution rule over that state.

## Measure representation separately from agreement

Initially A controls **9/14** of cast weight, even though A owns **4/20** of eligible weight. Delegation has concentrated effective representation at A. That is an explicit consequence of the graph; it does not establish that A's opinion is better informed or that B and C agree with every future decision.

One descriptive concentration measure is the sum of squared shares held by direct-voting endpoints. Initially it is **(9² + 5²)/14² = 106/196 ≈ 0.541**. In the separate scenario where F directly votes, the endpoint weights are nine, five and five, giving **131/361 ≈ 0.363**. Representation is less concentrated by this measure even though the total yes share rises.

The measure distinguishes concentration of representation from agreement on the purchase. It does not capture informal coordination, common ownership of identities or dependence on the same information source. Those would need additional evidence. Nor does a low concentration number by itself establish legitimacy: members might care more about the acceptability of delegation paths than the distribution of endpoints.

## More expressive ballots create more choices for the algorithm

Ranked delegates can rescue weight that would otherwise enter a dead end, provided an acceptable path exists. They also introduce a choice between paths. Preserving a member's first-choice edge may send the weight through a long chain; using a lower-ranked edge may reach a direct voter sooner. Brill and colleagues analyze such delegation rules through axioms and show trade-offs between desirable properties.[^ranked]

Utke and Schmidt-Kraepelin subsequently study fractional delegation rules, under which an origin's weight can be split among endpoints. Their NeurIPS 2023 result provides a polynomial-time method satisfying generalized anonymity, confluence and copy-robustness properties.[^fractional] Here anonymity concerns invariance under renaming agents. It does not mean ballot secrecy; copy-robustness does not establish resistance to fabricated identities.

For the cooperative, adopting fractional routing would change the meaning of “B represents C.” It would require clear explanations of shares, rounding and audit outputs. A mathematical property of the routing rule does not decide whether that representation model matches the members' intentions.

Even richer ballots can specify functions of several people's votes, such as following a majority of named colleagues. Tyrovolas, Constantinescu and Elkind analyze rules that select entries from ranked expressive ballots. Their complexity results distinguish tractable delegation classes from hard optimization problems; in particular, adding nontrivial Boolean functions can make their MinSum objective computationally hard.[^expressive] This is a different task from tracing the eight single-edge paths above.

The cooperative can evaluate that trade-off with concrete questions: can every member explain the route of their weight, can a second implementation reproduce the snapshot, and does the chosen rule finish within the decision window? The original twenty-unit example provides a compact acceptance case. Every amendment should preserve twenty accounted units, and every announced outcome should identify the rule that turned those units into a decision.

[^ranked]: Markus Brill, Théo Delemazure, Anne-Marie George, Martin Lackner and Ulrike Schmidt-Kraepelin, [“Liquid Democracy with Ranked Delegations”](https://cdn.aaai.org/ojs/20417/20417-13-24430-1-2-20220628.pdf), AAAI 2022, pp. 4884–4891, model and axiomatic analysis, [DOI 10.1609/aaai.v36i5.20417](https://doi.org/10.1609/aaai.v36i5.20417).
[^cycles]: Markus Brill, Rachael Colley, Anne-Marie George, Grzegorz Lisowski, Georgios Papasotiropoulos and Ulrike Schmidt-Kraepelin, [“Cycles in Liquid Democracy: A Game-Theoretic Justification”](https://www.ijcai.org/proceedings/2026/372), IJCAI 2026, pp. 3350–3358, introduction and default-delegation model, [DOI 10.24963/ijcai.2026/372](https://doi.org/10.24963/ijcai.2026/372).
[^fractional]: Markus Utke and Ulrike Schmidt-Kraepelin, [“Anonymous and Copy-Robust Delegations for Liquid Democracy”](https://proceedings.neurips.cc/paper_files/paper/2023/file/dbb5180957513805ebeea787b8c66ac9-Paper-Conference.pdf), NeurIPS 2023, §§3–7. Properties refer to the paper's formal fractional delegation model.
[^expressive]: Giannis Tyrovolas, Andrei Constantinescu and Edith Elkind, [“Unravelling Expressive Delegations: Complexity and Normative Analysis,” arXiv version 2](https://arxiv.org/abs/2312.11932v2), 8 May 2025; conference paper in AAAI 2024, 38(9), pp. 9918–9925. See the complexity classifications for MinSum and MinMax; these do not assert hardness of ordinary single-delegate graph traversal.
