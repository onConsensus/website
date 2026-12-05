---
title: "How Can Avalanche Validators Agree After Polling Different Peers?"
subtitle: "Count every four-peer poll, follow one validator’s change of mind, and see what a Snowman node can learn about competing blocks."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [avalanche, snowman, probabilistic-consensus]
excerpt: "Count every four-peer poll, follow one validator’s change of mind, and see what a Snowman node can learn about competing blocks."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Two validators are looking at the same fork. Each asks four peers which branch they prefer. The first hears three votes for the left branch. The second hears three for the right. Both polls succeeded. Has consensus failed?

There is a missing detail. Neither validator has accepted a block. Both have learned something about their neighbors’ *current preferences*, and those preferences can still change. Avalanche’s Snow protocols use precisely this distinction. A poll helps a node choose how to answer the next node that asks. Repeated polls eventually give it grounds to stop changing its mind. The interesting question is how a sequence of such local observations can support a claim about the histories accepted by two different machines.[^family]

## Count all 210 polls

Consider one observer with ten eligible peers. For this calculation every peer has one unit of weight, the observer draws four distinct peers uniformly, everyone replies, and preferences stay fixed until the poll ends. A poll favors a branch if at least three peers name it. Two votes on each side yield an inconclusive poll. These are small teaching parameters. The model follows the finite-population sampling calculation in the original Snow paper.[^sample]

Suppose six peers prefer left and four prefer right. There are 210 equally likely four-peer groups. To see exactly three left votes, choose three of the six left supporters in 20 ways and one of the four right supporters in four ways. That gives 80 groups. A further 15 groups consist entirely of left supporters. The observer therefore hears a left result in 95 of the 210 polls. To obtain a right result, choose three of the four right supporters and one of six left supporters, or choose all four right supporters. That gives 25 polls. The remaining 90 split evenly.

| Peers preferring left out of ten | Poll favors left | Poll favors right | Poll splits two–two |
| ---: | ---: | ---: | ---: |
| 5 | 55 | 55 | 100 |
| 6 | 95 | 25 | 90 |
| 7 | 140 | 7 | 63 |

Each entry counts groups, so each row sums to 210. Read the middle row from the perspective of a node that received a decisive answer. Conditional on *some* branch getting three votes, the chance the result is left is 95 out of 120, about 79 percent. Its chance of hearing a left result on the very next poll, including inconclusive polls, is only 95 out of 210, about 45 percent. A dashboard that silently discards split polls would give a different impression of how quickly the node can advance.

The middle row is small enough to reproduce directly. Give left supporters IDs 0 through 5 and right supporters IDs 6 through 9. This Python snippet counts the votes in each distinct four-person group.

```python
from itertools import combinations

counts = [0] * 5  # index is the number of left votes
for group in combinations(range(10), 4):
    left_votes = sum(peer < 6 for peer in group)
    counts[left_votes] += 1

print(sum(counts[3:]), sum(counts[:2]), counts[2])  # 95 25 90
```

Now let one right supporter switch to left before a fresh poll. The chance of a left result jumps to 140 out of 210. This is how a preference can reinforce itself. A node changes its answer after sampling peers. Other nodes sampling it later now encounter a different population. It is also why a snapshot taken at lunch cannot tell a reader the sequence of opinions the network went through that morning.

## What a node remembers

The paper develops three binary protocols to explain different uses of that feedback. Slush lets a successful sample change the node’s color and leaves the color in place on an inconclusive sample. Snowflake keeps track of successive successful polls for the same color. An inconclusive poll breaks the streak. Snowball also remembers how many polls have favored *each* color across the whole local history. The color with the strictly larger accumulated count can take over as the node’s preference. The run of consecutive results supplies a separate stopping rule.[^counters]

Give a Snowball node an initial preference for left and a stopping threshold of four consecutive successes. Suppose its first four results are left, left, right, right. The cumulative score is tied at two each, so the node still prefers left even though its two most recent polls favored right. A split fifth poll clears the current streak while preserving both scores. A right sixth poll raises right’s score to three. The node switches its preference to right. Its new streak stands at one. It can truthfully tell another node “right” while still lacking the evidence its own rule requires to decide.

Return to the original pair of observers. A three-out-of-four sample for left and a different three-out-of-four sample for right can coexist. There need be no shared signer between their successful groups. What matters for safety is the probability that two correct nodes eventually *accept* incompatible branches, taking account of the population’s path and of the rules for stopping. That is a different event from two nodes disagreeing on one poll.[^consistency]

## What changes when the choices are blocks?

The early Avalanche design grouped transactions into a directed acyclic graph and used votes for descendants to help resolve earlier transactions. Snowman orders blocks into a chain. That distinction matters when reading historical diagrams of the Avalanche network. The project identifies the C-Chain and P-Chain as Snowman chains and records the X-Chain’s transition from the graph engine to a linear chain in the April 2023 Cortina upgrade.[^chain]

Consider two children, L and R, of the same accepted block. Suppose L has two proposed successors, L1 and L2. Two replies favor L1, one favors L2 and one favors R. Each of the first three replies supports a chain containing L. In the four-reply illustration a threshold of three can therefore be reached for L even though neither successor was named three times. A client can agree on the earlier portion of a history while the choice farther along is still open. AvalancheGo’s Snowman code propagates votes through block ancestry.[^ancestry]

The implementation also gives a precise meaning to “sample four peers.” In AvalancheGo v1.13.0 the consensus engine requests a sample from its validator set. The sampler draws units of validator weight without replacement. Several selected units can belong to the same validator. Four sampled units can consequently correspond to fewer than four distinct machines. The ten-peer calculation above deliberately assigns one unit to each. That version’s default parameters were a sample of 20, a preference threshold of 15, a confidence threshold of 15 and a consecutive-success threshold of 20. A versioned default is useful for reading the code. Establishing a particular node’s settings requires its configuration.[^implementation]

A block proposer has yet another job. AvalancheGo’s Snowman++ proposer mechanism gives selected validators opportunities to issue a block and opens proposal more widely after sufficient delay. It reduces the number of competing proposals. A proposer’s signature identifies who issued the block under those rules. Learning that identity alone does not tell a reader that an observing validator finished its polls and accepted the block.[^proposer]

## The tempting multiplication

Freeze the six-left, four-right population in the table. Restore the entire population after each poll and make the next draw independently. The probability that the *next three polls at this observer* all favor right is the cube of 25/210, about 0.169 percent. That calculation says something exact about a deliberately stationary experiment. It says nothing yet about which block two correct validators will accept. The protocol lets each participant revise its preferences, observers start polling at different times, and a run of three can begin later than the next poll.

A proof has to say how messages are delivered, how participants are sampled, what faulty parties can do and over what horizon the bound applies. Buchwald and colleagues analyzed Snowman in a synchronous model with correct participants sampling in lockstep. They subsequently described a modified protocol for partial synchrony in which processes conduct sampling rounds at their own speeds. Amores-Sesar, Cachin and Schneider separately studied binary Snow protocols and identified a trade-off between their stopping conditions and the time to decision. Each analysis states the algorithm and setting to which its conclusion applies.[^models][^binary]

The two observers can now give a precise account of their disagreement. Their samples justified different provisional answers. To investigate incompatible *accepted* histories, the first things a reader would ask for are the last block each node actually accepted, their common ancestor, the software versions and the validator weights used during the interval. A list of early polling disagreements answers an easier question.

[^family]: Team Rocket, Maofan Yin, Kevin Sekniqi, Robbert van Renesse and Emin Gün Sirer, [*Scalable and Probabilistic Leaderless BFT Consensus through Metastability*](https://arxiv.org/abs/1906.08936), original Snow-family preprint. Section 3 develops the binary protocols.

[^sample]: The original paper’s [appendix A, hypergeometric sampling](https://arxiv.org/pdf/1906.08936#page=17) describes drawing without replacement. The ten-peer counts in this article enumerate all four-element subsets.

[^counters]: Team Rocket and colleagues, [section 3, figures 4–6](https://arxiv.org/pdf/1906.08936#page=4), gives the Slush, Snowflake and Snowball state updates. Figure 6 distinguishes the cumulative per-color score from the consecutive-success counter.

[^consistency]: Aaron Buchwald and colleagues, [*Frosty: Bringing strong liveness guarantees to the Snow family of consensus protocols*](https://arxiv.org/abs/2404.14250), distinguishes consistency of accepted histories from liveness.

[^chain]: Avalanche Builder Hub, [Consensus Protocols, Snowman and the historical Avalanche graph](https://build.avax.network/docs/nodes/architecture/consensus), identifies the Primary Network chains and dates X-Chain linearization. The [original paper, section 5](https://arxiv.org/pdf/1906.08936#page=7), describes the graph design.

[^ancestry]: AvalancheGo v1.13.0, [Snowman’s topological consensus implementation](https://github.com/ava-labs/avalanchego/blob/v1.13.0/snow/consensus/snowman/topological.go#L223-L244), describes carrying votes through the block tree.

[^implementation]: AvalancheGo v1.13.0, [consensus query and sample](https://github.com/ava-labs/avalanchego/blob/v1.13.0/snow/engine/snowman/engine.go#L877-L910), [validator-set sampling](https://github.com/ava-labs/avalanchego/blob/v1.13.0/snow/validators/set.go#L246-L275), [weighted sampler semantics](https://github.com/ava-labs/avalanchego/blob/v1.13.0/utils/sampler/weighted_without_replacement.go#L6-L12), and [default parameters](https://github.com/ava-labs/avalanchego/blob/v1.13.0/snow/consensus/snowball/parameters.go#L37-L65).

[^proposer]: AvalancheGo v1.13.0, [Snowman++ proposer VM](https://github.com/ava-labs/avalanchego/blob/v1.13.0/vms/proposervm/README.md), documents the proposer windows and block fields.

[^models]: Aaron Buchwald, Stephen Buttolph, Andrew Lewis-Pye and Kevin Sekniqi, [*Snowman for partial synchrony*](https://arxiv.org/abs/2501.15904), describes the modified protocol and the timing assumptions of the earlier proof.

[^binary]: Ignacio Amores-Sesar, Christian Cachin and Philipp Schneider, [*An analysis of avalanche consensus*](https://www.sciencedirect.com/science/article/pii/S0304397526003762), *Theoretical Computer Science* 1083 (2026), distinguishes the abstract binary analysis from the full blockchain protocol. An [open manuscript](https://arxiv.org/abs/2401.02811) is also available.
