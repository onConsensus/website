---
title: "How Long Must a Retiring Validator Stay Online?"
subtitle: "An etcd Raft model of a validator handover checks, for every planned schedule, when taking the outgoing voter offline early still lets the exit be applied in time."
author: guillaume-lauzier
slug: experiment-validator-return
date: 2026-12-07 00:00:00 +0000
section: development
tags: [governance, consensus, experiments]
excerpt: "Taking outgoing validator E offline at once left the exit from joint consensus unapplied at logical tick 24 in <span data-result='validator-return:ret-unapplied-excerpt'>120 of 500 schedule pairs</span>. Keeping E online applied it in every pair. The difference appeared only when a voter shared by both rosters was also in maintenance."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<!--
C10a draft for #130. The prose in this file was drafted by a Claude session on
8 December 2026 for the author to accept, rewrite or discard; it is not the
author's text. Every result number sits in a data-result span or a bound table
and is checked against methodology/experiment-validator-return/result.json by
verify_article: edit the claims.json binding, never the number.
Two parts of the registered narrowest sentence are reworded (see the note in
that section); the owner decides whether the wording deviations stand.
The threshold figure is drawn by scripts/experiment-tools/validator_return_figure.py
from result.json; rerun it with --check after any change to the result.
The hop-by-hop paragraph in the threshold section rests on
.github/research-desk/owner-reviews/check_validator_return_hops.py, which
re-creates the runs and compares their digests with result.json.
-->

A council has signed off on replacing validators D and E with F and G. The joint configuration is applied, D is already gone, and one more member is about to go down for scheduled maintenance. The operator wants to retire E now, before the exit from joint consensus has been applied. Does the handover still finish in time? If E is taken offline, how soon must it come back?

An earlier [trace of the same handover](https://github.com/onConsensus/website/tree/0517e22b26fad380998ef2ef622c9a781b975615/methodology/experiment-raft-handover-trace) followed one maintenance window at a time. This study asks the operator's question over a whole grid of schedules, fixed in a [registered protocol](https://github.com/onConsensus/website/blob/0517e22b26fad380998ef2ef622c9a781b975615/methodology/experiment-validator-return/protocol/v1.json) before any code existed. The grid crosses five maintenance choices, E's return tick (1 to 24, or never) and a uniform message delay of 0 to 3 logical ticks. Each schedule pairs a run with E taken offline at once against a run with E kept serving. The keep runs do not depend on E's return tick, so one keep run serves the 25 pairs that share a maintenance member and a delay. Both runs of a pair start from the same state.

## Two rosters, one exit

The model runs seven instances of the etcd Raft v3.6.0 state machine. All seven first apply a joint configuration: voters A to E form the outgoing roster, and A, B, C, F and G the incoming one. To leave the joint phase, the leader proposes a second configuration entry. It commits only when a majority of each roster has stored it, and A, B and C count toward both majorities.[^raft][^joint] At tick 0, D and the maintenance member go offline for the run. We count the exit as applied once the leader has committed it and at least three incoming voters, the leader among them, have applied the new voter list.[^apply]

## Registered narrowest claim

Protocol v1 fixed this sentence before the code was frozen. Its values are bound to the canonical grid in `result.json`. Two parts are reworded, as wording deviations for the owner to accept or reject. First, the registered sentence gives Y, the pairs in which the exit was still unapplied at tick 24 with E online. In this grid no pair was left unapplied with E online, but `result.json` reports that arm only as applied pairs (`keep_censored` lists keep runs, not pairs), so the clause states the applied pairs instead. Second, the registered closing "X, Y and Z count cells of a chosen grid" becomes "These counts are cells of a chosen grid", since Y no longer appears.

In an in-process model of one seven-node handover on etcd Raft v3.6.0 (voters ABCDE to ABCFG, D offline, one further member in maintenance, every message delayed by the same 0 to 3 logical ticks), taking outgoing validator E offline at once left the exit from joint consensus unapplied at logical tick 24 in <span data-result="validator-return:ret-unapplied">120 of the 500 enumerated schedule pairs</span>, while keeping E online applied it by then in <span data-result="validator-return:keep_applied_by_tick_24">500 of 500 schedule pairs</span> (<span data-result="validator-return:keep-runs">20 distinct runs</span>). The policies differed in <span data-result="validator-return:discordant_pairs">120 pairs</span>, all with a shared voter in maintenance and E back later than tick r\*(d). The same outcomes held in <span data-result="validator-return:heldout_agreeing_pairs">1,000 further pairs</span> on two delivery orders fixed only after the code was frozen. These counts are cells of a chosen grid. They are not frequencies, and they do not measure wall-clock availability.

## Primary results

With E taken offline at once, the exit was applied by logical tick 24 in <span data-result="validator-return:ret_applied_by_tick_24">380 of 500 schedule pairs</span>. With E kept online, it was applied in <span data-result="validator-return:keep_applied_by_tick_24">500 of 500 schedule pairs</span>.

| Policy for outgoing validator E | Exit applied by logical tick 24 | Pairs in which only this policy applied it |
| --- | --- | --- |
| Taken offline at once | 380 of 500 schedule pairs | 0 pairs |
| Kept online | 500 of 500 schedule pairs | 120 pairs |
{: data-result-table="validator-return:arms"}

The difference runs in one direction only. Keeping E online never cost the handover a pair, and taking E offline never rescued one. When the maintenance member was F or G, the two policies agreed in every pair: <span data-result="validator-return:h1-verdict">H1 holds</span>. With D, E and an incoming-only voter offline, A, B and C still form a majority of the outgoing roster, so E's absence does not matter. When the maintenance member was A, B or C, only two outgoing voters remained online. The exit could then commit only after E came back.

Within this grid, taking E offline at once prevented application by tick 24 only when a shared voter was in maintenance and E was not back by r\*(d). With a shared voter in maintenance and E back by r\*(d), the exit was still applied in time. Of the 300 pairs with A, B or C in maintenance, the <span data-result="validator-return:discordant-late">120 discordant pairs</span> are exactly the ones where E was not back by r\*(d), including those where E never returned. Keeping E online applied the exit in every pair: <span data-result="validator-return:h3-verdict">H3 holds</span>. These are statements about this seven-node model and its logical ticks. The protocol leaves other cluster sizes and rosters, and any measure of availability in operation, outside the claim.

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
  <picture>
    <source media="(max-width: 599px)" srcset="{{ '/images/experiments/validator-return-thresholds-narrow.svg' | relative_url }}" width="320" height="300">
    <img src="{{ '/images/experiments/validator-return-thresholds.svg' | relative_url }}" width="560" height="330" alt="Bar chart of r*(d), the latest return tick of E at which the exit was still applied by logical tick 24, one bar per message delay, falling in equal steps as the delay grows. The values are those of the table above, the same for A, B and C.">
  </picture>
  <figcaption>The latest return tick of E that still let the exit be applied by logical tick 24, at each message delay, with a voter shared by both rosters in maintenance. A, B and C give the same threshold at every delay, so one bar shows all three. A return at or below the bar was applied in time. Values from the table above.</figcaption>
</figure>

The registered shape held: <span data-result="validator-return:h2-verdict">H2 holds</span>. For each delay there is a single threshold, shared by A, B and C. The exit was applied in time when E returned at or before that tick, and never when it returned later. Longer delays left E less time: the threshold fell with every added tick of message delay.

The step has a plain cause in this model. Every message takes *d* ticks. Once E is back and has received a heartbeat, six deliveries follow one another before the exit is applied: E's answer to the heartbeat, an append without entries, E's reply to it, the append carrying the exit entry, E's acknowledgement, and the leader's notice that the entry is committed. The exit was therefore applied 6*d* ticks after E's return, which makes r\*(d) equal to 24 − 6*d*. We found this order in every run with a shared voter in maintenance and E back after the leader's first append to it had been dropped. The runs were re-created from the committed harness and matched the recorded digests. Runs that reached tick 24 first follow the same order up to that tick.

The values were not unexpected. The #130 planning comment of 6 December 2026, written from the library source before registration and without any run, expected thresholds near 24, 18 to 20, 12 to 16 and 6 to 12 for delays 0 to 3. That expectation was not a registered hypothesis. The measured thresholds match 24 at no delay, and fall at the lower end of each range for delays 1 to 3.

The recorded traces show where the arms part. In pair `g-A-r07-d3` (A in maintenance, E back at tick 7, a delay of 3), the first event that differs is the leader's append carrying the exit entry to E. It was delivered when E stayed online and dropped when E was offline. From then on E's log, and with it the outgoing majority, lagged behind the keep run's. Every discordant pair's first divergent event and first diverging stored or applied index is in `reported.discordant_pairs`. The transition map in `reported.transition_map` has one row for each return tick and delay. It lists the maintenance members (shared, and incoming-only) whose ret runs applied the exit by tick 24, with each run's first applied tick.

## Cells observed before registration

The protocol requires the article to mark what earlier work had already seen. Two rows of the transition map, delay 0 with E back at tick 5 and delay 0 with E never back, correspond to the ten fixed cases of the [earlier trace](https://github.com/onConsensus/website/tree/0517e22b26fad380998ef2ef622c9a781b975615/methodology/experiment-raft-handover-trace). Three of the discordant pairs, `g-A-rnv-d0`, `g-B-rnv-d0` and `g-C-rnv-d0`, sit in those rows. The council-handover pilot's seed 0 reference and hosted run 47663300311 cut availability before the joint entry. Hosted run 47662885144 started in the joint configuration and proposed only the exit, with E never returning and no delay, so it is the closest relative of the delay 0, never-back cells. Both hosted runs used delivery seeds 1 to 3, not the canonical order. The council-handover study's 128 validator reply sets are also listed. Every other cell was first run by this study's harness, written after registration. With no delay, the exit was applied at exactly the first tick at which both majorities were available: <span data-result="validator-return:h0-verdict">H0 holds</span>.

## Held-out delivery orders

The registered confirmation ran the same grid on two delivery orders, blocks h1 and h2, whose seeds derive from the freeze commit `d922461`. It was dispatched once, after the owner's go-ahead, as run 47952445659; its record is in `methodology/experiment-validator-return/confirmation/47952445659/`. <span data-result="validator-return:heldout-agreeing-ratio">1,000 of 1,000 held-out schedule pairs</span> had the same outcome as their canonical pair: <span data-result="validator-return:h4-verdict">H4 holds</span>.

The confirmation is a robustness check of the grid result. It varies only the order in which simultaneous messages are delivered, on two orders fixed only after the code was frozen. On both, every pair's applied or unapplied outcome matched its canonical twin. It does not test uneven or per-link delays, message loss, leader changes or other cluster shapes. Those would need a study of their own.

## Reproduce

```sh
python3 scripts/run_experiments.py --study experiment-validator-return
```

The study folder's README explains how to replay a single case, and how its status-view fixture shows what a controller should report at each tick of the chosen fixture pair.

This is an in-process model with in-memory storage and a logical clock. A tick advances the model, not wall-clock time. Every message in a run is delayed by the same number of ticks, the leader never changes (the election timeout is far beyond the 24-tick horizon), and only one member besides D is in maintenance. A second absent shared voter is outside the claim. The counts describe the cells of this grid. They are not rates of anything in operation, and they say nothing about how often such outages occur together.

[^raft]: Diego Ongaro and John Ousterhout, [In Search of an Understandable Consensus Algorithm, §6](https://raft.github.io/raft.pdf#page=10). The experiment uses the membership-application semantics of the pinned library.
[^joint]: etcd Raft v3.6.0, [ConfChangeV2 and explicit transitions](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0/raftpb#ConfChangeV2).
[^apply]: etcd Raft v3.6.0, [storage, committed entries and application](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0#hdr-Usage_with_Synchronous_Storage_Writes) and [RawNode.ApplyConfChange](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0#RawNode.ApplyConfChange).
