---
title: "Four Replicas Stored the Change. Why Was the Ledger Still Waiting?"
subtitle: "A seven-node Raft experiment follows a signed membership change from council approval through log storage, commitment and application."
author: guillaume-lauzier
slug: experiment-raft-handover-trace
date: 2026-12-06 00:00:00 +0000
section: development
tags: [governance, cryptography, consensus, experiments]
excerpt: "<span data-result='raft-handover-trace:stored-excerpt'>Four incoming validators</span> stored the same membership entry in every trial. During <span data-result='raft-handover-trace:waiting'>three maintenance windows</span>, <span data-result='raft-handover-trace:stored-all'>all four</span> still reported the preceding configuration as applied. One outgoing voter accounted for the difference."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

At the end of a maintenance window, replicas A, B, F and G each held the proposed membership change at log index 4. The council had signed it. All four machines were answering. Asked for the last committed entry, every one of them still returned 3. The difference between those two numbers determines whether the archive consortium can finish retiring its old validators.

An earlier [council-handover experiment](https://github.com/onConsensus/website/tree/57fb61965aed78ea22f7fde8e71047a8113a3eb7/methodology/experiment-council-handover) counted the responders available to the old and new rosters. This time we passed the proposal through seven instances of the etcd Raft state machine. That makes it possible to ask where the entry landed, whether the leader committed it, and which replica had actually applied the new membership when the operator looked.[^raft]

## Two decisions and one log

The consortium begins with five voting institutions, A through E. F and G already hold copies of the log as learners. A motion authorizes replacing D and E with F and G. The controller verifies Ed25519 signatures on a message that names the network, charter, two membership epochs and both rosters. It then counts distinct institutions against a three-seat threshold. The experiment reuses the public keys, signatures and trusted seat assignments from the earlier study.[^eddsa]

We tested the controller with an awkward but legitimate combination. A had two recognized signing keys during a rotation. Three signatures from A's two keys and B's key all verified. They represented two institutions. The controller submitted no membership proposal, and all seven replicas stayed at the original configuration. In each of the ten maintenance runs, approvals from A, B and C admitted the same motion. This authorization rule belongs to the consortium application. Raft receives the membership proposal after the rule passes.

In every admitted run, we first let all seven replicas apply a joint configuration at index 3. A, B, C, F and G now belong to the incoming roster. A, B, C, D and E still belong to the outgoing roster. A voter shared by the two lists can count toward both majorities. The leader then proposes a second configuration entry at index 4 to leave the joint phase. In the library version used here, the application processes committed configuration entries through `ApplyConfChange`. The observation records the resulting voter lists on each node.[^joint][^apply]

## The entry that four copies could not commit

We scheduled maintenance for A, B, C, F and G in turn. Each time, D went offline. In one run E went offline with D. In its paired run E continued serving. We chose a leader that would stay online in both runs, kept the message-delivery rules fixed, and observed the group after four logical heartbeat ticks. The table reports the leader's committed index and the identities of incoming members that had applied the final configuration.

| Incoming voter in maintenance | D and E offline | D offline, E serving |
| --- | --- | --- |
| A | Index 3. None had applied the exit. | Index 4. B, C, F and G had applied it. |
| B | Index 3. None had applied the exit. | Index 4. A, C, F and G had applied it. |
| C | Index 3. None had applied the exit. | Index 4. A, B, F and G had applied it. |
| F | Index 4. A, B, C and G had applied it. | Index 4. A, B, C and G had applied it. |
| G | Index 4. A, B, C and F had applied it. | Index 4. A, B, C and F had applied it. |
{: data-result-table="raft-handover-trace:outcomes"}

In C's maintenance window, every online incoming member had already stored index 4 by the time the first exchange of messages finished. With both retiring validators offline, only A and B could acknowledge it for the outgoing five. Keeping E available supplied the third outgoing acknowledgement. That allowed the leader to advance its commit index, and A, B, F and G all applied the new configuration. C, still offline, continued to show index 3 in its local state. A query to a particular replica therefore needs to identify the observer along with its configuration.

F's window explains why the same shutdown plan sometimes worked. With D, E and F offline, A, B and C could still contribute three acknowledgements to the outgoing roster. G supplied the fourth available incoming voter. Both policies completed. Across the five specified maintenance choices, retiring both outgoing machines completed the transition in <span data-result="raft-handover-trace:retire">two of five maintenance choices</span>. Retaining E completed it in <span data-result="raft-handover-trace:retain">five of five maintenance choices</span>. These counts describe the named cases. Turning them into an availability estimate would require evidence about how often the different outages occur together.

## What happened when E returned

For the <span data-result="raft-handover-trace:waiting-body">three waiting cases</span>, we brought E back with its state intact and allowed four further ticks. The maintenance member and D remained offline. The original index-4 entry then committed, and every online incoming member applied it. The client submitted the exit proposal once in each run. Restoring the missing voter let the existing proposal finish.

For a membership controller, this gives a practical acceptance test. Supply a valid three-seat authorization, put C into maintenance and take D and E offline after index 3. The status view should record that the motion passed and four incoming replicas stored its exit entry. Alongside those observations it should display the leader's committed index of 3 and the outgoing voters in its applied configuration. When E returns, the same view should show commitment and local application at index 4. An alert based only on the number of incoming replicas that received the entry would miss the entire waiting interval.

## Reproduce and interpret the trace

The repository runner uses Python and Go 1.23 or later. The Go module pins etcd Raft v3.6.0. The JSON identifies the leader, presented credentials, visible voter lists and all three log indices at each checkpoint. Nodes with identical observations share a row. The Python wrapper independently counts eligible majorities from roster membership and checks the observed commit and application outcomes against that calculation.

```sh
python3 scripts/run_experiments.py --study experiment-raft-handover-trace
```

This is an in-process experiment with in-memory storage, caught-up learners, no leader loss and a deterministic delivery order between online peers. A tick advances the model clock. The run measures logical progress and exercises no production disk, network, signature service or wall-clock timeout. The public etcd server operations guide describes sequential membership changes. This study exercises the underlying library's explicit joint-change API, a distinction that matters if adapting the experiment to a service runbook.[^service]

[^raft]: Diego Ongaro and John Ousterhout, [In Search of an Understandable Consensus Algorithm, §6](https://raft.github.io/raft.pdf#page=10). The experiment uses the membership-application semantics of the pinned library.
[^eddsa]: Simon Josefsson and Ilari Liusvaara, [RFC 8032, §5.1.7, Ed25519 verification](https://www.rfc-editor.org/rfc/rfc8032.html#section-5.1.7).
[^joint]: etcd Raft v3.6.0, [ConfChangeV2 and explicit transitions](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0/raftpb#ConfChangeV2).
[^apply]: etcd Raft v3.6.0, [storage, committed entries and application](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0#hdr-Usage_with_Synchronous_Storage_Writes) and [RawNode.ApplyConfChange](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0#RawNode.ApplyConfChange).
[^service]: etcd v3.6 operations guide, [runtime reconfiguration](https://etcd.io/docs/v3.6/op-guide/runtime-configuration/#cluster-reconfiguration-operations).
