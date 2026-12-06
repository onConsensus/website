---
title: "How Ethereum Could Have Two Last Proof-of-Work Blocks"
subtitle: "The Merge specified which blocks could end mining on a branch. Choosing the history that survived required a second rule."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2022-08-24"
section: research
tags: ["ethereum","consensus","protocol-upgrades"]
excerpt: "24 August 2022 retrospective. Two branches cross a toy difficulty threshold. A rehearsal of the Merge separates an eligible terminal block, the selected head and finality."
slug: 2022-08-24-ethereum-two-terminal-blocks
---

> **Archive retrospective for 24 August 2022.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Imagine two operators comparing block hashes during a rehearsal of Ethereum’s Merge. Both have verified a last proof-of-work block. The hashes differ. Must one operator have misconfigured its node? The August 2022 specification explicitly allowed multiple blocks to qualify. The operators need to know a parent’s accumulated difficulty, the head nominated by the new consensus mechanism and whether that mechanism has finalized a block.

On 24 August 2022, the Ethereum Foundation’s Protocol Support Team published its mainnet plan. Bellatrix would prepare the Beacon Chain at epoch 144896. Paris would switch the execution chain over when its accumulated proof-of-work difficulty reached 58,750,000,000,000,000,000,000. The announcement estimated 10–20 September for the second event. The epoch was scheduled. The date of the threshold crossing depended on mining. Twelve days earlier, consensus researcher Danny Ryan had described the difficulty target as tentative while client teams checked their estimates.[^announcement][^planning]

## A condition evaluated on a branch

A node checks two inequalities. A candidate proof-of-work block must have total difficulty at least equal to the threshold. Its parent must have total difficulty strictly below the threshold. Looking only at the candidate would allow every later mined descendant to qualify. Looking only at its height would tell the node how many ancestors there were while discarding how much difficulty the branch had accumulated. The 18 August version of EIP-3675 describes the rule and the change in fork choice that gives it meaning.[^spec]

Difficulty here is an accounting measure accumulated along one ancestry. Two siblings share their parent’s total and add their own contributions separately. Adding the contributions of both siblings would describe work seen on the network, but no block in either branch would have that total. A node must follow the parent hashes to answer the question the protocol asks.

## A worked rehearsal

Suppose the threshold in an invented rehearsal is 1,000 scaled units. A valid common parent P has total difficulty 990. Two valid sibling blocks, A and B, arrive on different sides of a temporary network split. Ignore any emergency override and assume the machines use the same configuration. For clarity the figures below are invented accumulated totals, with ordinary block validity taken as given.

| Candidate | Parent total | Candidate total | Result of the terminal test |
| --- | ---: | ---: | --- |
| A, a mined child of P | 990 | 1,003 | Qualifies on its branch |
| B, another mined child of P | 990 | 1,005 | Qualifies on its branch |
| C, a proposed mined child of A | 1,003 | 1,016 | Its parent already crossed, so C fails |

The first operator sees A and can recognize it as terminal using its local evidence. The second operator can do the same for B. The larger total on B does not tell either operator what Ethereum’s proof-of-stake consensus will finalize. When the execution client receives the new fork-choice update, it follows the head specified by the consensus mechanism under the transition rules. If both competing terminal blocks meet the conditions, the design permits a reorganization between their branches before the first finalized block is received. Seeing A first therefore gives the first operator a valid observation about A and an insufficient basis to declare B impossible.[^fork]

Now suppose the first machine temporarily loses its connection to its consensus client. Its mining peers continue to relay C. An execution client following EIP-3675 must decline to import a mined descendant of a terminal proof-of-work block. That rule can leave the machine waiting when the operator would prefer to see progress. Continuing down the old chain would let an application act on a balance belonging to a history the upgraded network has already ceased extending by mining.[^fork]

## What an operator could record on 24 August

A useful rehearsal log would have three rows with separate timestamps. In the first, the execution client reports the hash and total difficulty of a qualifying parent-child boundary. In the second, the coupled clients report the head after the consensus update. In the third, the consensus layer has finalized a post-transition block. These observations answer different operational questions about configuration, communication between clients and the strength of the evidence an application holds. In the mainnet announcement, the team described completion in terms of the Beacon Chain finalizing the first post-threshold block and identified the new finalized block tag as a way for applications to observe progress.[^announcement]

The distinction matters precisely when the signals disagree. In the rehearsal, a service that sees a qualifying terminal block but no consensus update has reason to inspect its client connection. A service seeing two qualifying hashes has reason to inspect their ancestry and the selected head. Only the second situation even involves a fork. Treating both conditions as “the Merge is complete” would discard the information needed to diagnose either one.

[^announcement]: Ethereum Foundation Protocol Support Team, [announcement of the mainnet Merge](https://blog.ethereum.org/2022/08/24/mainnet-merge-announcement), 24 August 2022, original timing and upgrade specifications. The announcement page also contains later client advisories.
[^planning]: Danny Ryan, [Finalized no. 36](https://blog.ethereum.org/2022/08/12/finalized-no-36), Ethereum Foundation, 12 August 2022, proposed epoch, tentative difficulty value and timing uncertainty.
[^spec]: Mikhail Kalinin, Danny Ryan and Vitalik Buterin, [EIP-3675, revision of 18 August 2022](https://github.com/ethereum/EIPs/blob/56a5b09881d8136545e4e9f16579fa75d62b7e6a/EIPS/eip-3675.md#definitions), definitions and transition block conditions. The numerical mainnet setting used here comes from the 24 August announcement.
[^fork]: Kalinin, Ryan and Buterin, [EIP-3675, security considerations in the same August revision](https://github.com/ethereum/EIPs/blob/56a5b09881d8136545e4e9f16579fa75d62b7e6a/EIPS/eip-3675.md#ability-to-jump-between-terminal-pow-blocks), reorganization across eligible terminal blocks and the rule for mined descendants.
