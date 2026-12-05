---
title: "Quadratic Voting Needs an Identity and Budget Rule"
subtitle: "A consortium ballot shows how squared vote costs allocate scarce credits, why identity splitting changes the tally, and where governance policy must complete the algorithm."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: governance
tags: ["quadratic-voting", "sybil-resistance", "governance-algorithms"]
math: true
excerpt: "A consortium ballot shows how squared vote costs allocate scarce credits, why identity splitting changes the tally, and where governance policy must complete the algorithm."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A software consortium wants members to express how strongly they care about several governance proposals. A conventional yes-or-no ballot gives a member one unit of support on every question. The consortium is considering a different rule: give each eligible member a limited credit budget, then charge progressively more for additional votes on the same question.

Quadratic voting supplies a precise cost function for that experiment. The cost of a vote allocation grows with the square of its magnitude. An implementation still needs rules for eligibility, credit issuance, ballot acceptance and execution. This article constructs an illustrative four-proposal ballot and tests its arithmetic against identity splitting. The example is an original design exercise, not a report of a real consortium or evidence that the proposed rule improves collective welfare.

## Price concentration of influence

Lalley and Weyl’s 2018 paper explains the central mechanism: quadratic pricing makes marginal cost rise linearly with the number of votes. A voter can concentrate influence on an issue by spending more credits, while forgoing influence elsewhere or later. The relationship between vote purchases and social welfare depends on assumptions about preferences, the value of credits and the chance of affecting an outcome.[^qv]

For this ballot, assume that each verified member receives 100 nontransferable credits. The four proposals are separate binary decisions. A positive integer expresses support, a negative integer expresses opposition, and zero means no vote on that proposal. Unspent credits expire at the ballot’s close. These are rules chosen for the case, not universal requirements of every system called quadratic voting.

For a member’s votes on the four proposals, the acceptance condition is:

$$
v_1^2+v_2^2+v_3^2+v_4^2\leq100,\qquad v_i\in\mathbb{Z}.
$$

Suppose a member selects the following allocation:

| Proposal in the illustrative ballot | Signed votes | Credit cost | Cost of one more vote in the same direction |
| --- | ---: | ---: | ---: |
| A: fund a reproducibility service | +6 | 36 | 13 |
| B: require a monthly release | −5 | 25 | 11 |
| C: extend the archive retention period | +3 | 9 | 7 |
| D: commission an access review | +4 | 16 | 9 |
| **Total** | **Not combined across proposals** | **86** | — |

The member has 14 credits left. Increasing support for A from six votes to seven costs 49 minus 36, or 13 credits, leaving one. Increasing support for C from three to four costs seven credits, leaving seven; a further increase from four to five would require nine more. Buying one additional vote on every proposal would cost 40 credits and exceed the remaining budget.

These differences follow from the exact integer increment: the next vote after magnitude *n* costs 2*n* + 1. The interface should show that incremental cost, the complete ballot cost and the remaining budget. Showing only the square-root conversion from credits to votes makes it harder for a member to understand a proposed edit.

The ballot does not reveal a numerical measurement of the member’s actual welfare. It reveals an allocation made under the stated rules. Expiring credits, unfamiliarity with the mechanism, expectations about turnout and strategic coordination can all affect that choice. A rigorous evaluation would need to measure behavior and outcomes rather than infer preference intensity directly from this table.

## Keep the theorem attached to its assumptions

The asymptotic efficiency result in Lalley and Weyl’s January 2019 analysis concerns a specified model: a binary collective choice, private values sampled from a distribution with stated regularity conditions, costly votes and equilibrium behavior as the population becomes large. Those assumptions do useful analytical work. They do not establish that every small committee with a fixed allocation of expiring credits chooses the best policy.[^equilibrium]

For the consortium, the difference is practical. The four decisions may interact: a mandatory release schedule could increase the value of the reproducibility service. Members may also have different information about implementation costs. Before interpreting a result, the organizers need to decide whether the questions are sufficiently separable, whether mutually incompatible outcomes are possible, and how members receive the same supporting evidence.

The cost function cannot resolve those decisions. If the ballot author bundles several policies into A while splitting another policy into three separate questions, members encounter different opportunities to spread their credits. Proposal formation is therefore part of the mechanism being evaluated. The consortium should publish the question set and amendment deadline before members make binding allocations.

## Test what one participant can call an identity

Douceur’s original Sybil-attack paper identifies the underlying difficulty: one entity can present multiple identities to a distributed system. A digital signature can establish control of a particular key without establishing that each signing key belongs to a different eligible person.[^sybil]

The quadratic cost makes this distinction economically significant. First consider a variant where credits are derived from holdings that one person can distribute among accounts. Hold that person’s total budget at 100 credits. One account can buy ten positive votes on one question. Four accounts with 25 credits each can buy five votes apiece, producing 20 votes for the same aggregate expenditure.

For nonnegative vote allocations across *k* accounts and a total squared-cost budget *B*, the bound is:

$$
\sum_{j=1}^{k}v_j\leq\sqrt{k\sum_{j=1}^{k}v_j^2}\leq\sqrt{kB}.
$$

This is an original application of the Cauchy–Schwarz inequality to the example. Equality is attainable here: four equal allocations of five votes cost 100 credits and produce 20 votes. With different integer budgets, rounding can prevent exact equality.

The consortium’s proposed issuance rule creates a second, distinct risk if eligibility checking fails. If each purported member receives a fresh 100-credit allowance, four identities controlled by one person receive 400 credits and can produce 40 votes on one proposal. The first calculation reallocates an unchanged budget; the second improperly multiplies the budget.

| One controller’s access | Aggregate credits | Maximum positive votes on one question |
| --- | ---: | ---: |
| One account | 100 | 10 |
| Four accounts splitting the same holdings-based budget | 100 | 20 |
| Four false memberships, each issued a full allowance | 400 | 40 |

The holdings-based variant is included to test a different issuance design; the consortium’s intended nontransferability rule would prohibit that redistribution. The second scenario tests whether its membership process actually enforces one allowance per eligible member. Keeping these cases separate prevents a misleading claim that all identity attacks require newly issued credits.

## Check the implementation’s meaning of “quadratic”

Names alone do not fix tally semantics. Snapshot’s first-party documentation describes a quadratic voting type that allows allocating voting power across choices, aggregates square-root contributions and squares those aggregates before normalization. It also explicitly warns that splitting holdings across wallets can create an incentive for Sybil behavior. That documented calculation differs from simply summing the signed integer votes in this article’s fixed-credit case.[^snapshot]

Quadratic funding is another related but different mechanism. Buterin, Hitzig and Weyl define a funding rule based on the square of the sum of square roots of contributions, with a subsidy or matching mechanism providing the additional allocation. Selecting a policy by buying votes and allocating matching funds to projects have different inputs, constraints and outputs.[^funding]

The consortium should therefore specify the accepted ballot data and tally formula before choosing a user interface or vendor. A configuration called “quadratic” could implement a different credit source, allow only positive allocations, or produce normalized funding shares. A faithful implementation of that configuration may still implement the wrong governance rule for this case.

## Complete the rule before accepting ballots

The consortium’s membership process must define eligibility, appeals, duplicate registrations and the point at which the eligible set becomes fixed. An administrator able to create additional eligible accounts has direct influence over the outcome. Publishing a tally algorithm without examining that authority leaves the most consequential input outside the review.

Each accepted member also needs exactly one active allocation for this ballot. If edits are permitted, a replacement ballot must supersede the earlier allocation under a deterministic rule. Counting both submissions would multiply influence without even requiring a second identity. The signed or otherwise authenticated submission should bind the proposal set, ballot identifier and rule version so that an old allocation cannot be interpreted as consent to a changed question.

After voting closes, the system sums votes separately for each proposal. The consortium still must define quorum, tie handling, the treatment of withdrawn proposals and who may execute an accepted result. A positive net vote does not identify an authorized transaction or guarantee that funding exists. Those rules should be available before voting begins.

Unique membership also leaves collusion and coercion unresolved. Several legitimate members can coordinate, and a member can be pressured about how to spend credits. Choosing public ballots helps independent tally inspection but may increase observability of individual choices; choosing a private ballot requires a different verification design. Neither decision follows automatically from squaring a vote count.

The proposed mechanism is ready for evaluation when a reviewer can reproduce its budget checks, follow every accepted ballot to an eligible member or valid eligibility proof, and determine the authorized consequence of each result. The arithmetic is compact. The governance promise depends on the rules surrounding it.

[^qv]: Steven P. Lalley and E. Glen Weyl, “Quadratic Voting: How Mechanism Design Can Radicalize Democracy,” *AEA Papers and Proceedings* 108, May 2018, pp. 33–37, especially §I, the price-theoretic model and assumptions concerning voice credits and pivotality. https://www.aeaweb.org/articles?id=10.1257/pandp.20181002. Author paper hosted by the AEA: https://www.aeaweb.org/conference/2018/preliminary/paper/kaE8ZsHz.
[^equilibrium]: Steven P. Lalley and E. Glen Weyl, *Nash Equilibria for Quadratic Voting*, January 2019 author manuscript, abstract and §1; binary-choice model, value-distribution assumptions and large-population result. https://www.stat.uchicago.edu/~lalley/Papers/QV.pdf
[^sybil]: John R. Douceur, “The Sybil Attack,” *First International Workshop on Peer-to-Peer Systems*, 2002, §§1–2; distinction between entities and identities. https://www.microsoft.com/en-us/research/wp-content/uploads/2002/01/IPTPS2002.pdf
[^snapshot]: Snapshot Labs, *Snapshot Documentation*, `user-guides/spaces/space-handbook/anti-whale.md`, “Voting types,” subsection “Quadratic voting,” pinned to repository commit `1354a32a94cfa3b0613c2e8fc7e8c5725985fecf` of 27 February 2026, consulted 6 December 2026; aggregation description and warning about multiple wallets. The manuscript does not reproduce that page’s numerical example. https://github.com/snapshot-labs/snapshot-docs/blob/1354a32a94cfa3b0613c2e8fc7e8c5725985fecf/user-guides/spaces/space-handbook/anti-whale.md
[^funding]: Vitalik Buterin, Zoe Hitzig and E. Glen Weyl, *A Flexible Design for Funding Public Goods*, arXiv:1809.06421v2, revised 16 August 2020; abstract and definition of the quadratic funding mechanism. Journal version: *Management Science* 65(11), 2019, pp. 5171–5187. https://arxiv.org/abs/1809.06421v2
