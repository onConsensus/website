---
title: "TO WRITE: When Does the Outgoing Validator Need to Stay?"
subtitle: "TO WRITE: an etcd Raft model of a validator handover, every planned schedule accounted for."
author: guillaume-lauzier
slug: experiment-validator-return
date: 2026-12-07 00:00:00 +0000
section: development
tags: [governance, consensus, experiments]
excerpt: "TO WRITE. Taking outgoing validator E offline at once left the exit from joint consensus unapplied at logical tick 24 in <span data-result='validator-return:ret-unapplied-excerpt'>120 of 500 schedule pairs</span>."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<!--
C10a scaffold for #130. This file is a skeleton, not an edition: the analytical
prose is Guillaume's to write. Every number in a data-result span or a bound
table is checked against methodology/experiment-validator-return/result.json by
verify_article; edit the claims.json binding, never the number. Slots:
  TO WRITE      prose for the author
  TO FILL       a value that does not exist yet (see the note in each slot)
  TO DRAW       a figure whose data table is already bound
The held-out clause is bound to reported.confirmation.agreeing_pairs from the
C9 confirm run (run 47952445659); H4 held, so it takes the registered first variant.
-->

## TO WRITE: opening

## Registered narrowest claim

Protocol v1 (`methodology/experiment-validator-return/protocol/v1.json`) fixed this sentence before the code was frozen. The values below are bound to the canonical grid in `result.json`.

In an in-process model of one seven-node handover on etcd Raft v3.6.0 (voters ABCDE to ABCFG, D offline, one further member in maintenance, every message delayed by the same 0 to 3 logical ticks), taking outgoing validator E offline at once left the exit from joint consensus unapplied at logical tick 24 in <span data-result="validator-return:ret-unapplied">120 of the 500 enumerated schedule pairs</span>, against **[TO FILL: Y]** of 500 when E stayed online (<span data-result="validator-return:keep-runs">20 distinct runs</span>). The policies differed in <span data-result="validator-return:discordant_pairs">120 pairs</span>, all with a shared voter in maintenance and E back later than tick r\*(d). The same outcomes held in <span data-result="validator-return:heldout_agreeing_pairs">1,000 further pairs</span> on two delivery orders fixed only after the code was frozen. X, Y and Z count cells of a chosen grid. They are not frequencies, and they do not measure wall-clock availability.

<!--
[TO FILL: Y] has no exact result field yet. reported.grid.keep_censored counts
keep runs (20 shared runs), not pairs, so binding it here would change the
denominator. The primary claim below states the same arm as applied pairs.
-->

## Primary results

With E taken offline at once, the exit was applied by logical tick 24 in <span data-result="validator-return:ret_applied_by_tick_24">380 of 500 schedule pairs</span>. With E kept online, it was applied in <span data-result="validator-return:keep_applied_by_tick_24">500 of 500 schedule pairs</span>.

| Policy for outgoing validator E | Exit applied by logical tick 24 | Pairs in which only this policy applied it |
| --- | --- | --- |
| Taken offline at once | 380 of 500 schedule pairs | 0 pairs |
| Kept online | 500 of 500 schedule pairs | 120 pairs |
{: data-result-table="validator-return:arms"}

TO WRITE: what the arms table means for an operator.

## Return-tick threshold by message delay

Each cell is r\*(d): the latest return tick of E at which the exit was still applied by logical tick 24 with E taken offline at once, for maintenance on a voter shared by both rosters.

| Message delay (logical ticks) | A in maintenance | B in maintenance | C in maintenance |
| --- | --- | --- | --- |
| 0 | 24 | 24 | 24 |
| 1 | 18 | 18 | 18 |
| 2 | 12 | 12 | 12 |
| 3 | 6 | 6 | 6 |
{: #validator-return-thresholds data-result-table="validator-return:thresholds"}

<figure data-result-figure="thresholds" aria-describedby="validator-return-thresholds">
  <figcaption>TO DRAW: r*(d) against message delay, one series per shared voter, from the bound thresholds table above.</figcaption>
</figure>

TO WRITE: the transition map (`reported.transition_map`, 100 rows) and the first divergent event of the discordant pairs (`reported.discordant_pairs`) are in `result.json` if the edition needs them; neither is bound yet.

## Held-out delivery orders

The registered confirmation ran the same grid on two delivery orders, blocks h1 and h2, whose seeds derive from the freeze commit `d922461`. It was dispatched once, after the owner's go-ahead, as run 47952445659; its record is in `methodology/experiment-validator-return/confirmation/47952445659/`. <span data-result="validator-return:heldout-agreeing-ratio">1,000 of 1,000 held-out schedule pairs</span> had the same outcome as their canonical pair: <span data-result="validator-return:h4-verdict">H4 holds</span>.

TO WRITE: what the confirmation does and does not add (it is a robustness check of the grid result, owner decision 8).

## Reproduce

```sh
python3 scripts/run_experiments.py --study experiment-validator-return
```

TO WRITE: limits of the model (in-process, in-memory storage, logical ticks, one uniform delay per run).
