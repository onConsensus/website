---
title: "The Token Count Is Right. Did the Snapshot Ever Exist?"
subtitle: "A token that travels out and back leaves two impossible checkpoints looking perfectly balanced."
author: guillaume-lauzier
slug: round-trip-snapshot
date: 2026-12-07 00:00:00 +0300
section: development
tags: [development, research, experiments]
excerpt: "A token that travels out and back leaves two impossible checkpoints looking perfectly balanced."
---

> Research draft for Guillaume Lauzier, prepared with AI assistance. A human-written edition and independent review are required under the [editorial standards](https://onconsensus.com/standards/#ai) before publication.

A worker owns the only permit to run a job. It sends the permit to a second worker, which uses it and sends it back. At the end, the ownership dashboard looks exactly as it did at the beginning. Now take the first worker’s backup from before the trip and the second worker’s backup from after it. The dashboard still shows one permit. The second worker’s log says it finished a job for which the first worker has yet to send permission.

The distinction matters when deciding whether two backups belong in the same recovery set. A balance is a property of the values in the files. Consistency is a property of the histories those files include.

## Nine ways to splice two logs

Call the workers A and B. A starts with the permit. The entire execution consists of four ordered events. A sends the outward message, B receives it, B sends the return, A receives it. Each send removes the permit from the sender until delivery. Each worker can save a log prefix containing zero, one or two of its own events. Choose a row for A and a column for B. The cells name the permit’s location for a consistent pair and the unsupported receipt for an inconsistent one.

| A prefix | B before receipt | B after receipt | B after return send |
|---|---|---|---|
| Before outward send | A | Unsupported outward receipt | Unsupported outward receipt |
| After outward send | Outward channel | B | Return channel |
| After return receipt | Unsupported return receipt | Unsupported return receipt | A |

Read the top right cell. A holds one permit and B holds none. B’s prefix includes the outward receipt, while A’s prefix omits the corresponding send. The bottom left cell has the same balances and the reverse problem. These are the two impossible pairs that pass a check for exactly one locally held permit. The middle row shows the cost of tightening that check. At either end of the row, the local total is zero and the missing permit is legitimately in transit. Of the nine pairs, the local check accepts five and the history check accepts five. They disagree on four identities. A test that compares only the number of accepted checkpoints would report perfect agreement.

## A receipt needs a predecessor

For each message, ask whether its send and receipt fall inside the selected prefixes. A receipt inside requires its send inside. A send inside with its receipt outside contributes a message to the recorded channel. This is the distinction behind [Chandy and Lamport’s distributed snapshot](https://lamport.azurewebsites.net/pubs/chandy.pdf). Their marker protocol records channel state on FIFO channels. Our enumeration inspects a completed trace with known message identities. It tests the criterion that an implementation should satisfy, without implementing the marker protocol.

A useful recovery test keeps the two balanced but impossible pairs as rejection fixtures and the two in-flight pairs as acceptance fixtures. Require the checker to name the unsupported message on rejection and the pending message on acceptance. If the backup format stores only balances, the first and last states are indistinguishable from the two misleading splices. The missing information has to be captured during recording.

The five legitimate cuts here are precisely the five prefixes of one causal chain. With concurrent independent events, a consistent cut can correspond to a different valid ordering than the one in a wall-clock log. The counts describe this fixture alone. They give no estimate of backup failure frequency.

## Reproduce the count

The [enumeration and cross-check](https://github.com/onConsensus/website/blob/b7900695fdd970279ec15c2b0fabd7b6aa93c61b/scripts/experiment-tools/test_round_trip_snapshot.py) use the Python standard library. From the repository root in a Codespace, run `python3 -m unittest discover -s scripts/experiment-tools -p test_round_trip_snapshot.py`. The test checks the underlying counts. An editor should compare the displayed table against the fixture before release. This is an exploratory worked example.
