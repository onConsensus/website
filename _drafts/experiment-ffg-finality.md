---
title: "Two Thirds Voted. Which Ethereum Checkpoint Was Final?"
subtitle: "A one-validator delay changed the finalized epoch from eight to three even after both target-vote tallies caught up."
author: guillaume-lauzier
slug: experiment-ffg-finality
date: 2026-12-06 00:00:00 +0000
section: research
tags: [ethereum, consensus, finality, experiments]
excerpt: 'At the same epoch boundary, <span data-result="ffg:matched">54 schedules</span> reached two thirds on both target-vote tallies. They produced <span data-result="ffg:outcomes">5 different finalized epochs</span>.'
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A settlement service follows Ethereum’s finalized checkpoint. After a stretch of low participation, its node reports that two thirds of active stake voted for the previous target and two thirds voted for the current one. The current justified checkpoint has reached epoch 9. Can the service release a payment included in epoch 7 on that chain?

In one replay it could. The finalized checkpoint had reached epoch 8. In another, finality still stood at epoch 3. The only change between the two runs was when one validator’s vote for epoch 8 became available to the state transition. By the end of epoch 9, both tallies were identical. The difference lay in the checkpoint those votes had used as their source.

## One vote, two opportunities to count it

An Ethereum attestation names a source checkpoint and a target checkpoint. A node following a single chain processes target participation at the epoch boundary. It weighs eligible, unslashed participants against total active effective balance and considers targets from both the previous and current epochs. The threshold includes equality. A checkpoint can be justified when its target reaches two thirds. Finalizing an earlier checkpoint also depends on its relationship to the justified checkpoints around it.[^altair][^phase0]

We ran two functions from version 1.5.0 of the Ethereum consensus specification directly in Python. Their inputs came from a synthetic chain with <span data-result="ffg:validators">96 active, unslashed validators</span>, each with an effective balance of <span data-result="ffg:balance">32 ETH</span>. Sixty-four validators therefore supplied exactly 2,048 of 3,072 ETH. Holding the balances equal makes it possible to see the effect of moving a single vote. On a chain with varying balances, counting validators alone would give a different measure.

Each target epoch had one of three schedules. In the **early** schedule, <span data-result="ffg:early-count">64 validators</span> already had qualifying target flags at the first assessment. In **later**, <span data-result="ffg:later-count">63 had flags</span> then and the 64th gained its flag by the following assessment. In **short**, the count stayed at <span data-result="ffg:short-count">63 for both</span>. An attestation can be included in the following epoch, and the Deneb rules allow a matching target vote to receive the target flag in the extended inclusion window. The fixture supplies the flag sets directly. Its clock measures epoch boundaries, independently of wall-clock time or any particular inclusion slot.[^inclusion]

## Two histories behind the same numbers

All runs start after epoch 4 with checkpoint 4 justified and checkpoint 3 finalized. Both example schedules spend epochs 5, 6 and 7 just short of the threshold. Both reach it early for epoch 9. The table shows what happens as the epoch-8 vote arrives on different sides of its first boundary.

| Boundary just processed | Epoch-8 vote in first assessment | Epoch-8 vote in second assessment |
| --- | --- | --- |
| End of epoch 7 | Justified 4, finalized 3 | Justified 4, finalized 3 |
| End of epoch 8 | Justified 8, finalized 3 | Justified 4, finalized 3 |
| End of epoch 9 | Justified 9, finalized 8 | Justified 9, finalized 3 |
{: data-result-table="ffg:paths"}

On the first path, validators casting votes in epoch 9 could use checkpoint 8 as their justified source. Their votes linked 8 to its immediate successor, 9. The finality rule promoted 8. On the second path, epoch 9 began with 4 as the justified source. Processing the outstanding epoch-8 vote together with the epoch-9 votes recorded justified targets for both 8 and 9. The epoch-9 votes still had 4 as their source. Processing them supplied no link from 8 to 9. An application reading the finalized checkpoint would still see 3, even though the two newest justification bits were both set.[^phase0]

## What a monitor could infer

We enumerated all <span data-result="ffg:schedules">243 schedules</span> across five epochs. At the end of epoch 9, <span data-result="ffg:matched">54 schedules</span> reached exactly two thirds on **both** target tallies. Each justified checkpoint 9. They produced <span data-result="ffg:outcomes">5 different finalized epochs</span>.

| Finalized epoch after processing epoch 9 | Schedules with both tallies at two thirds |
| ---: | ---: |
| 3 | 3 |
| 4 | 4 |
| 5 | 2 |
| 7 | 18 |
| 8 | 27 |
{: data-result-table="ffg:finalized"}

A monitor that credited epoch 8 as finalized from those two tallies would have been correct in <span data-result="ffg:at-eight">27 of 54 schedules</span>. The denominator covers the chosen histories exactly once each. Estimating how often this happens on Ethereum would require observed inclusion timing and effective balances.

For a settlement integration, persist the finalized epoch **and root** reported for an identified state. Check that the payment’s block lies on the ancestry of that checkpoint. Show participation and current justification alongside the finalized value when diagnosing delays. The two histories above make a regression test: feed each to an indexer, stop at the end of epoch 9, and verify that the epoch-7 payment becomes eligible on only the first path.

## Replay a specific history

The [executable study](../methodology/experiment-ffg-finality/experiment.py) contains the pinned functions and a second calculation that records justified epochs and source-to-target links. The two methods agreed on every checkpoint and all four justification bits after each of <span data-result="ffg:transitions">1,215 transitions</span>. The [result file](../methodology/experiment-ffg-finality/result.json) includes <span data-result="ffg:traces">five complete traces</span>. To replay the delayed case from the repository root, use:

```sh
python3 methodology/experiment-ffg-finality/experiment.py --schedule short short short later early --output /tmp/ffg-trace.json
```

To verify the full study and its article figures, run `python3 scripts/run_experiments.py --study experiment-ffg-finality`. The fixture holds one canonical chain and its active balances fixed. It supplies synthetic block roots and assumes valid participation records. It exercises checkpoint processing. Competing chains, slashing, signature validation and the behavior of a live validator client would each require different evidence.

[^altair]: Ethereum consensus specifications, v1.5.0, [Altair target-participation processing](https://github.com/ethereum/consensus-specs/blob/v1.5.0/specs/altair/beacon-chain.md#justification-and-finalization).
[^phase0]: Ethereum consensus specifications, v1.5.0, [checkpoint history and finalization conditions](https://github.com/ethereum/consensus-specs/blob/v1.5.0/specs/phase0/beacon-chain.md#justification-and-finalization).
[^inclusion]: Danny Ryan, [EIP-7045, Increase max attestation inclusion slot](https://eips.ethereum.org/EIPS/eip-7045).
