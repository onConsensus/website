---
title: "How Much Does Sharing a Rack Change a Paxos Quorum?"
subtitle: "Five acceptors each have the same chance of being reachable. Putting them in three shared failure domains more than doubles the probability that a leader can carry on while its replacement would lack a quorum."
author: guillaume-lauzier
slug: experiment-quorum-availability
date: 2026-12-06 00:00:00 +0000
section: research
tags: [flexible-paxos, failure-domains, experiments]
excerpt: "An exact enumeration compares independent acceptors with <span data-result='quorum-availability:excerpt-racks'>three racks</span>. Under the same marginal availability, a <span data-result='quorum-availability:excerpt-write'>two-acceptor</span> write quorum can outlive a <span data-result='quorum-availability:excerpt-recovery'>four-acceptor</span> recovery quorum in <span data-result='quorum-availability:excerpt-independent'>8.1%</span> or <span data-result='quorum-availability:excerpt-racks-only'>18% of modeled snapshots</span>."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Five acceptors each appear reachable in nine out of ten snapshots. That figure alone tells an operator surprisingly little about a proposed change to the write quorum. Two machines might disappear together whenever their rack loses power. An operator also needs to know whether the leader can continue in its existing ballot or must start a new one. In our experiment, changing only which machines failed together raised the probability of having enough acceptors for an established leader, but too few for a replacement to complete phase 1, from **<span data-result="quorum-availability:body-independent">8.1%</span> to <span data-result="quorum-availability:body-racks">18%</span>**.

## What we varied

In Paxos, a proposer starting a new ballot first gathers promises and learns about earlier accepted proposals. The second phase asks acceptors to accept a value consistent with that history. Flexible Paxos allows the two phases to use different quorum sizes, provided every allowed phase-1 quorum intersects every allowed phase-2 quorum. The protocol’s other rules, including how a proposer uses earlier accepted values, still apply.[^paxos][^flexible]

We compared majority quorums of <span data-result="quorum-availability:majority-size">three</span> for both phases with a policy requiring <span data-result="quorum-availability:flexible-phase1">four acceptors</span> for phase 1 and <span data-result="quorum-availability:flexible-phase2">two</span> for phase 2. Any acceptor could participate in either phase. For each policy, we measured the probability that enough acceptors were reachable for each phase, and the probability that only the second threshold was met.

In the first model, five acceptors fail independently. In the second, two racks hold two acceptors apiece and a third holds one. An available rack brings all its acceptors online. An unavailable rack takes them all offline. Racks fail independently of other racks. We set the probability of each independent unit being reachable to <span data-result="quorum-availability:up-probability">0.9</span> in both models. Each acceptor therefore has the same marginal availability, and both models have 4.5 reachable acceptors on average. We chose 0.9 to expose the differences in a small example. It is an experimental input.

## Forty possible snapshots

The program visited all <span data-result="quorum-availability:independent-states">32 independent-acceptor states</span> and all <span data-result="quorum-availability:rack-states">eight rack states</span>. It weighted each state by the probability of its particular combination of available and unavailable units. The percentages below use the resulting exact fractions.

| Failure model | Phase 1 / phase 2 | Phase 1 reachable | Phase 2 reachable | Only phase 2 reachable |
| --- | ---: | ---: | ---: | ---: |
| Independent acceptors | 3 / 3 | 99.144% | 99.144% | 0% |
| Independent acceptors | 4 / 2 | 91.854% | 99.954% | 8.100% |
| Three shared racks | 3 / 3 | 97.200% | 97.200% | 0% |
| Three shared racks | 4 / 2 | 81.000% | 99.000% | 18.000% |
{: data-result-table="quorum-availability:probabilities"}

The last row can be checked by hand. Four acceptors are reachable precisely when both two-machine racks are up, which has probability 0.9 squared, or <span data-result="quorum-availability:rack-phase1">81%</span>. Two acceptors are reachable whenever at least one of those racks is up, which has <span data-result="quorum-availability:rack-phase2">probability 99%</span>. Exactly one large rack survives in <span data-result="quorum-availability:rack-only">18% of snapshots</span>. In those states, the singleton can change the count from two to three without settling the four-acceptor question.

Compared with 3 / 3 in that same rack layout, 4 / 2 gains 1.8 percentage points for phase 2 and loses 16.2 points for phase 1. A single number for overall availability would need another assumption about when leaders change. If rack failures also trigger elections, a recovery attempt sees a different distribution of healthy machines from a randomly chosen snapshot.

## What the checks establish

The program checked the independent results against the binomial distribution and the rack results against closed-form probabilities. It also enumerated the minimum-size phase-1 and phase-2 quorum pairs. <span data-result="quorum-availability:flexible-pairs">All 50 pairs</span> for 4 / 2 intersected. A deliberate 3 / 2 control produced <span data-result="quorum-availability:control-disjoint">ten disjoint pairs</span>. That control checks that the program can detect the configuration error.

This is a model of acceptor reachability from a functioning proposer at one instant. It assumes crash-stop behavior during an attempt, stable membership, a fixed network view and usable durable acceptor state. It does not execute the Paxos message protocol or measure election duration, competing ballots, packet loss, application latency or downtime. A deployment estimate would need observations that capture which acceptors disappear together and which of those episodes require a new ballot. The alternating roles of the two large racks explain precisely why a dashboard with only five individual uptime percentages cannot supply that estimate.

## Reproduce the result

[GitHub Actions run 47640405048](https://github.com/onConsensus/website/actions/runs/47640405048/job/146053246375) ran the study with Python 3.12.12 on Ubuntu 24.04. <span data-result="quorum-availability:checks">All 10 checks</span> passed. The output matched the committed result byte for byte. To repeat it from revision `307b147bc20e`, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-quorum-availability
```

[Study code](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-quorum-availability/experiment.py) · [Result data](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-quorum-availability/result.json) · [Full experiment guide](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/README.md)

[^paxos]: Leslie Lamport, [*Paxos Made Simple*](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf), November 2001, §§2.2–2.4, on choosing a value, learning it and making progress.
[^flexible]: Heidi Howard, Dahlia Malkhi and Alexander Spiegelman, [*Flexible Paxos: Quorum Intersection Revisited*](https://doi.org/10.4230/LIPIcs.OPODIS.2016.25), OPODIS 2016, proceedings published in 2017, §§3–4, on cross-phase intersection and quorum size.
