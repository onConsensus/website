---
title: "Why Three Tendermint Prevotes Can Still Leave a Block Undecided"
subtitle: "Four honest validators, one delayed message and two rounds of voting show what can change after a validator has already precommitted nil."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [tendermint, cometbft, byzantine-agreement]
excerpt: "Four honest validators, one delayed message and two rounds of voting show what can change after a validator has already precommitted nil."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Three of four validators sign a vote for the same block. All four behave correctly. The round ends, and the block is still waiting for a decision. What could a careful observer have seen in those three signatures that a vote counter missed?

In Tendermint, the signature covers the kind of vote as well as the block identifier, height and round. A *prevote* records a validator's choice at one step. A *precommit* for a block records a later choice, after the validator has seen sufficient prevotes. Three matching signatures are enough in this four-validator example only if they are the right kind, from distinct validators, for the same height, round and block. To see why the first set matters even when it cannot finish the round, follow one of its signers into the next proposal.[^algorithm][^format]

## Four views of one round

Use Algorithm 1 from version 3 of Ethan Buchman, Jae Kwon and Zarko Milosevic's *The latest gossip on BFT consensus*. The example covers one height, with four validators called A, B, C and D. Each has one unit of voting power. The validators must choose a single block for this height. A new round gives the validators another attempt to decide it. It does not add a block to the chain. In a network with unequal weights, thresholds have to be calculated from the validator set's voting power.[^model]

In round zero, A proposes a valid block, X. A, B and C receive it in time and prevote for X. D's proposal timer expires first, so D prevotes *nil*, the explicit empty choice. A and B each see the three matching X prevotes. Both lock X at round zero and send a precommit for it. Meanwhile C has its own prevote, A's prevote and D's nil prevote. It knows how three validators voted, yet only two of those votes support X. D sees the same split. The prevote timers at C and D expire before either receives B's vote. They both precommit nil.[^timeouts]

| Validator | Round-zero prevote | Prevotes visible when it chooses a precommit | Round-zero precommit |
| --- | --- | --- | --- |
| A | X | A, B, C for X | X |
| B | X | A, B, C for X | X |
| C | X | A and C for X, D for nil | nil |
| D | nil | A and C for X, D for nil | nil |

Counting every signed message after the fact gives three prevotes for X and two precommits for X. Only the second count could have decided the block, and it fell one short. The nil votes announce what C and D did at that step. Neither amounts to an allegation that X failed validation. The signed votes identify each validator’s choice. To explain why C precommitted nil, an observer also needs its local message-arrival history.

## What the next proposer remembers

Now let B's missing prevote reach C while C is still in round zero, just after C has sent its nil precommit. That single delivery changes the next round. C now has the proposal and three prevotes for X. It records X as its *valid value* and zero as its *valid round*. C already used its precommit for round zero, so that vote stays nil. Its lock is still empty. A and B, which received the evidence earlier, have both a lock and a valid value.[^memory]

Those two pieces of memory answer different questions. A lock constrains what a validator may support on a later proposal. A valid value tells a future proposer which candidate it can bring forward with evidence. C acquired the second kind of information too late to acquire the first. If a program reduced both to a single “last block I approved” field, it could not describe C's state at this point.

Let the validators receive at least three round-zero precommits apiece, in this case a mixture of X and nil. Their precommit timers expire, bringing them into round one. The designated proposer this time is C. It sends X again and identifies round zero as its valid round. The proposal carries the round number. The signed prevotes that substantiate it can arrive separately through gossip.[^proposal]

A and B already hold the three relevant prevotes. They can check C's claim and support the same block they locked. C can check it from the votes it finally collected. D has the new proposal and still lacks B's round-zero prevote. Merely reading the number zero in C's proposal cannot give D the missing evidence. Deliver B's old vote before D's new proposal timer expires. D can now check the claim and prevote X in round one too. Once A, B and C receive three round-one prevotes for X, all three lock X at round one and precommit it. An observer following the state machine with the valid proposal and those three round-one precommits can finally decide.

Try removing D's last delivery from this execution. A, B and C still supply enough voting power for the decision. D's own prevote is optional for their progress. Its missing piece matters if we want to explain why *D* voted, a question the final three signatures cannot answer.

## When can a validator change its mind?

Suppose A, still locked on X from round zero, sees a fresh round-one proposal for a different valid block Y. If the proposer cites no earlier prevote quorum, A must prevote nil. If a later proposer cites an earlier round for Y, A needs the matching prevotes and must compare the cited round with its lock. Algorithm 1 permits a prevote for a different valid block when the evidence round is at least the locked round and strictly earlier than the proposal round. Two conflicting prevote quorums in the same round are impossible under the fault assumption. In practice, admissible evidence for a *different* block must therefore be newer than the lock. Casting that prevote alone does not move the lock. The change occurs when A observes the new round's qualifying proposal and prevotes while it can still precommit the block.[^locks]

Can such evidence for Y ever appear in our execution? A and B are correct and both locked X in round zero. Pick the earliest subsequent round in which Y could gather three prevotes. C and D have only two votes between them. At least one of A and B would have to support Y. To do so, it would already need evidence of a qualifying prevote quorum for Y after round zero. That contradicts the choice of the earliest round. The same reasoning applies to any competing block. In this particular history X is the only remaining possible decision, even though the round-zero messages never gave a client a commit.[^safety]

This distinction explains why a stalled height and a conflicting final decision are quite different observations. Timely delivery helps validators learn what others already signed and eventually finish a round. The paper's progress argument assumes eventual bounds on communication among correct processes, suitable timeouts, a suitable proposer and less than one-third faulty voting power. A timeout at a given validator does not certify that the rest have given up their locks.[^progress]

A reader of a CometBFT commit can inspect its height, round, block identifier and validator signatures. The encoding distinguishes a vote for the committed block, a nil vote and an absent signature. That record can establish which block obtained the required precommits under the trusted validator set. To explain why the decision took two rounds, the reader needs the unsuccessful round's votes and evidence of when particular validators received them. B's delayed prevote is exactly the kind of detail a final commit can leave out.[^record]

[^algorithm]: Buchman, Kwon and Milosevic, [*The latest gossip on BFT consensus*, Algorithm 1, lines 22–54](https://arxiv.org/pdf/1807.04938#page=6). The trace follows the paper's state machine throughout.
[^format]: The Tendermint Core [vote and canonical vote structures](https://docs.tendermint.com/master/spec/core/data_structures.html#vote) identify the signed message fields.
[^model]: [The paper's system model and consensus instance](https://arxiv.org/pdf/1807.04938#page=4), including the interpretation of thresholds in voting power, continued on page 5.
[^timeouts]: CometBFT's [consensus configuration guide](https://github.com/cometbft/cometbft/blob/main/docs/core/configuration.md) explains the proposal, prevote and precommit timers. The exact transitions used here are in Algorithm 1, lines 34–35, 47–48 and 57–67.
[^memory]: [Algorithm 1, lines 36–43, and the description of the two stored values](https://arxiv.org/pdf/1807.04938#page=6). The update to the valid value also runs when the validator has already entered the precommit step.
[^proposal]: [The proposer’s selection rule and gossip of the earlier votes](https://arxiv.org/pdf/1807.04938#page=7), with the proposal-receipt checks in Algorithm 1, lines 22–33.
[^locks]: [The paper's account of the lock comparison, including the equal-round case in footnote 9](https://arxiv.org/pdf/1807.04938#page=8).
[^safety]: [Lemmas 1–3 of the agreement proof](https://arxiv.org/pdf/1807.04938#page=9) give the general intersection and lock argument. The four-validator example specializes it to two correct locks.
[^progress]: [The good-round conditions, Lemma 5](https://arxiv.org/pdf/1807.04938#page=10), and Dwork, Lynch and Stockmeyer, [*Consensus in the Presence of Partial Synchrony*](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf), on the underlying timing model.
[^record]: CometBFT's [commit and CommitSig structures](https://github.com/cometbft/cometbft/blob/main/spec/core/data_structures.md#commit) and [architecture decision on recording commit signatures](https://github.com/cometbft/cometbft/blob/main/docs/references/architecture/tendermint-core/adr-025-commit.md).
