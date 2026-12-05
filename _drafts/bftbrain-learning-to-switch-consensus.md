---
title: "Who Decides When Replicas Switch Consensus Protocols?"
subtitle: "BFTBrain learns which of six protocols to run. Its four-hour experiment and a switching-cost calculation explain when a faster protocol earns back the cost of changing."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [reinforcement-learning, consensus, byzantine-fault-tolerance]
excerpt: "BFTBrain learns which of six protocols to run. Its four-hour experiment and a switching-cost calculation explain when a faster protocol earns back the cost of changing."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A purchase order has just committed on thirteen replicas. The next order will run under a different consensus protocol. An auditor who knows the old protocol can check how the first order became final. To check the second, she needs to know who chose the new protocol and which history it inherited. A throughput prediction can explain the choice. Only the replicas can establish where that choice takes effect.

Chenyuan Wu and colleagues built a system that makes this division of work explicit. BFTBrain lets a learning agent choose among PBFT, Zyzzyva, CheapBFT, Prime, SBFT and HotStuff-2, six leader-based consensus protocols. Each protocol runs for an epoch containing a fixed amount of work. The learner can choose again for the next epoch. The prototype starts with PBFT.[^bftbrain]

## What the learner can observe

Imagine timing the gap between two successive proposals from a leader. A longer gap could mean a machine has fallen behind. It could also mean the protocol batches its work differently. BFTBrain faces this ambiguity with Prime, whose ordering mechanism can produce longer intervals even in ordinary operation. An agent that treats every longer interval as evidence of trouble risks repeatedly selecting the wrong protocol on healthy machines.[^bftbrain]

The researchers track which protocol produced an observation. They train a random forest for each ordered pair of present and candidate protocols. With six choices, that gives 36 pairs. When Prime is running, the agent can compare six predictions conditioned on having observed Prime. Each completed epoch supplies a measured reward for the protocol that actually ran. Trying a different protocol can therefore answer a question that another hour on the current one would leave open.[^bftbrain]

This is a *contextual bandit*. Context includes measurements such as request size and proposal intervals. The action is the protocol choice. The reward in the published experiments is throughput. Because a choice also changes how the next observation should be interpreted, the authors explicitly qualify the usual theoretical bounds on how quickly a bandit learns. A service whose contractual promise concerns the slowest one percent of requests would also need latency measurements to evaluate that promise.[^bftbrain]

## Who can authorize the change?

A validator takes instructions from its own learning agent. Across machines, the agents run a separate instance of Byzantine consensus to agree on the reports they will use. In the implementation described in Appendix C, a full set contains measurements from *2f + 1* distinct agents. With thirteen machines and a fault budget *f* of four, that means nine reports and at least five honest contributors. Taking the median separately for each measurement puts each resulting value within the honest range for that measurement. It can still be an imperfect description of a cluster whose honest machines see different conditions.[^bftbrain]

Correct agents begin with the same random seed and apply the same training procedure to the same agreed observations. Each derives the same choice locally. If the coordination protocol commits a set with too few reports, the agents retain the current protocol and initiate a change of leader. One monitor having a convincing measurement is insufficient to redirect the other validators.[^bftbrain]

At the transition, an honest replica needs both its next protocol choice and evidence that the outgoing epoch has completed. The same cluster carries its committed application state forward. A complication arises in speculative protocols such as Zyzzyva, where a client may know that its request committed before a replica knows. BFTBrain makes the last request in such an epoch a no-op and requires evidence of its commitment through the slower path. This gives replicas an observable boundary without changing the application’s data.[^bftbrain][^abstract]

The safety argument assumes correct constituent protocols and a correct handoff. CheapBFT, for instance, assumes a trusted component. The authors emulated its timing for their benchmark. Progress also relies on a network assumption. BFTBrain uses authenticated links and assumes that after an unknown stabilization time, messages between correct nodes arrive within a known bound. A learner observing excellent throughput cannot establish when that time has arrived or guarantee when a pending order will finish.[^bftbrain][^dls]

## How much work will outlast the switch?

Suppose a service has queued requests and expects present conditions to last until it clears them. The current protocol processes 1,000 requests per second. A second would process 1,500 but takes 0.4 seconds to take over, during which neither processes requests. These are hypothetical rates and costs. For a backlog of *N* requests, staying takes *N*/1,000 seconds. Switching takes 0.4 + *N*/1,500 seconds.

| Backlog | Stay | Switch once |
| ---: | ---: | ---: |
| 900 requests | 0.90 s | 1.00 s |
| 1,200 requests | 1.20 s | 1.20 s |
| 12,000 requests | 12.00 s | 8.40 s |

The faster protocol saves one second per 3,000 requests while processing the queue. It needs 1,200 requests to recover the assumed transition cost. Even with an accurate ranking, a scheduler must estimate how much work will arrive before conditions change again. This arithmetic assumes a single switch, a ready queue and constant rates. It illustrates the question without estimating BFTBrain’s overhead.

In the paper’s four-hour CloudLab experiment, thirteen replicas cycled through six workload and fault settings at thirty-minute intervals. BFTBrain committed 18% more requests than HotStuff-2, the best fixed protocol over the whole run, and 119% more than PBFT, the worst fixed protocol. It committed 14% more than the authors’ implementation of ADAPT on that same schedule. These comparisons use the total committed requests over four hours, so they include the cost of the learner’s early choices.[^bftbrain]

For the auditor, a defensible account of the second purchase order starts with the reports that informed the choice, the outgoing epoch’s committed state and the rule that admits the first order into the new epoch. For the service owner, the evidence is the number of orders completed over the entire workload, including the time spent finding a better protocol. BFTBrain makes both questions answerable, with different evidence for each.

[^bftbrain]: Chenyuan Wu, Haoyun Qin, Mohammad Javad Amiri, Boon Thau Loo, Dahlia Malkhi and Ryan Marcus, [*BFTBrain: Adaptive BFT Consensus with Reinforcement Learning*](https://www.usenix.org/system/files/nsdi25-wu-chenyuan.pdf), NSDI 2025. See §§3–5 for learning and coordination, §7.3 and Figure 2 for the four-hour experiment, and Appendices B–C for switching and correctness.
[^abstract]: Pierre-Louis Aublin, Rachid Guerraoui, Nikola Knežević, Vivien Quéma and Marko Vukolić, [*The Next 700 BFT Protocols*](https://research.ibm.com/publications/the-next-700-bft-protocols), ACM Transactions on Computer Systems, 2015.
[^dls]: Cynthia Dwork, Nancy Lynch and Larry Stockmeyer, [*Consensus in the Presence of Partial Synchrony*](https://courses.csail.mit.edu/6.897/fall04/papers/Dwork/consensus-in-ps.pdf), Journal of the ACM, 1988.
