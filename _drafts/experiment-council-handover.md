---
title: "The Council Voted Yes. Can the Ledger Change Validators?"
subtitle: "A signing-key rotation and a validator handover put two different majorities to the test in a seven-node consortium."
author: guillaume-lauzier
slug: experiment-council-handover
date: 2026-12-06 00:00:00 +0000
section: governance
tags: [governance, cryptography, consensus, experiments]
excerpt: "Joint-quorum readiness rose from <span data-result='council:retire'>2 of 5 maintenance cases</span> to <span data-result='council:retain'>5 of 5 maintenance cases</span> when E stayed online; each plan had <span data-result='council:incoming'>4 of 5 incoming voters</span> available."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Four of the five incoming validators are answering. The council has approved replacing two operators. Is it time to shut down the retiring machines? In our experiment the incoming dashboard showed <span data-result="council:incoming">4 of 5 incoming voters</span> in every maintenance test. In three of those tests, taking the second outgoing machine offline left the consortium short of the votes it still needed.

Our fictional consortium operates a shared archive. Five institutions, A through E, govern it. The motion would move the validator roster from A, B, C, D, E to A, B, C, F, G. Changing who may maintain the ledger requires two decisions. The council authorizes a specific motion. During the transition, the validator protocol requires a majority from each roster. A council delegate and a validator operated by the same institution hold separate credentials and sign for different purposes.

## When three signatures belong to two institutions

The charter gives each institution one vote and requires three institutions to approve a change. A is rotating its delegate's key. Both of A's credentials are admitted during the overlap, leaving six valid credentials for five council seats. The experiment signed a motion using real Ed25519 operations on public test keys. Its signed bytes name the network, source and destination epochs, both ordered rosters, charter version and purpose. Changing the destination epoch or the purpose made the original signatures fail verification. We also checked the implementation against a published Ed25519 test vector.[^eddsa]

There are twenty ways to choose three of those six credentials. Every bundle contains three valid signatures. Sixteen bundles represent three institutions. In the other four, A signs with both its retiring and replacement credentials and exactly one other institution signs. Those bundles fall one council seat short. This outcome needs no forged signature or dishonest delegate. A record assembled from two credential systems during a migration could contain both of A's legitimate approvals.

The verifier needs a trusted directory linking credentials to seats. The experiment fixes that directory as an input. A real system also needs evidence of which directory and charter were authoritative when the vote was counted. Fabric offers a useful parallel. Its documented example for admitting a third application-channel organization requires signatures satisfying the approval policies of both existing organizations. The Raft comparison below is a separate experiment.[^fabric]

## The maintenance decision the incoming roster missed

A joint Raft configuration requires a majority of both outgoing and incoming voters. With five on each side, that means three from each. A shared voter can contribute to both majorities. We enumerated all 128 subsets of the seven validators and passed their authenticated affirmative responses to the joint-quorum function in etcd's Raft library. A second calculation counted the two roster intersections directly. The two answers agreed in every case. Forty-six sets qualified on both sides, eighteen qualified only on the outgoing side, eighteen only on the incoming side, and forty-six on neither.[^raft][^code]

For a maintenance rehearsal we compared two schedules. In each, exactly one incoming validator was unavailable, in turn. In the first schedule D and E had both retired. In the second, only D had retired and E remained available through the joint phase.

| Incoming validator offline | Both D and E retired | D retired, E still online |
| --- | --- | --- |
| A | <span data-result="council:a-retire-old">2 of 5 outgoing voters</span>; <span data-result="council:a-retire-new">4 of 5 incoming voters</span>; <span data-result="council:a-retire-status">Pending</span>. | <span data-result="council:a-retain-old">3 of 5 outgoing voters</span>; <span data-result="council:a-retain-new">4 of 5 incoming voters</span>; <span data-result="council:a-retain-status">Joint majority</span>. |
| B | <span data-result="council:b-retire-old">2 of 5 outgoing voters</span>; <span data-result="council:b-retire-new">4 of 5 incoming voters</span>; <span data-result="council:b-retire-status">Pending</span>. | <span data-result="council:b-retain-old">3 of 5 outgoing voters</span>; <span data-result="council:b-retain-new">4 of 5 incoming voters</span>; <span data-result="council:b-retain-status">Joint majority</span>. |
| C | <span data-result="council:c-retire-old">2 of 5 outgoing voters</span>; <span data-result="council:c-retire-new">4 of 5 incoming voters</span>; <span data-result="council:c-retire-status">Pending</span>. | <span data-result="council:c-retain-old">3 of 5 outgoing voters</span>; <span data-result="council:c-retain-new">4 of 5 incoming voters</span>; <span data-result="council:c-retain-status">Joint majority</span>. |
| F | <span data-result="council:f-retire-old">3 of 5 outgoing voters</span>; <span data-result="council:f-retire-new">4 of 5 incoming voters</span>; <span data-result="council:f-retire-status">Joint majority</span>. | <span data-result="council:f-retain-old">4 of 5 outgoing voters</span>; <span data-result="council:f-retain-new">4 of 5 incoming voters</span>; <span data-result="council:f-retain-status">Joint majority</span>. |
| G | <span data-result="council:g-retire-old">3 of 5 outgoing voters</span>; <span data-result="council:g-retire-new">4 of 5 incoming voters</span>; <span data-result="council:g-retire-status">Joint majority</span>. | <span data-result="council:g-retain-old">4 of 5 outgoing voters</span>; <span data-result="council:g-retain-new">4 of 5 incoming voters</span>; <span data-result="council:g-retain-status">Joint majority</span>. |

Take C's maintenance window. A, B, F and G acknowledged the handover. Only A and B belonged to the outgoing roster. Keeping E online supplied the third outgoing response without changing the incoming count. Across the five paired cases the first retirement schedule qualified in <span data-result="council:retire">2 of 5 maintenance cases</span> and the second in <span data-result="council:retain">5 of 5 maintenance cases</span>. These are five deliberately selected maintenance choices. Estimating production availability would require observations of which operators go offline together.

## What an operator can record

For this change, a useful receipt has three lines. The first identifies the signed motion and the institutions whose distinct approvals satisfy the charter. The second records the outgoing and incoming counts against their named rosters. The third records the committed configuration from the running ledger. During C's maintenance window those lines could read “council approved”, “outgoing 2/5, incoming 4/5, waiting for an outgoing response”, and “last committed configuration at epoch 40”. An operator could then see what keeping E online would change.

The snapshot study exercises the actual quorum-counting library with all present replies affirmative. It does not run a leader election or append an entry to a live ledger; the in-process follow-up below exercises those state transitions under narrower declared assumptions. A qualifying reply set establishes that enough voters are represented in that snapshot. A committed log entry is the evidence for declaring the handover complete. The [companion article on membership changes](https://onconsensus.com/feed/changing-membership-without-losing-agreement) follows that part of the protocol.

## Follow the configuration into the applied state

The [in-process Raft pilot](../methodology/experiment-council-handover/pilot/README.md) starts from the same old voter configuration and incoming learners for each retirement policy. It establishes a stable leader before the maintenance window. The policies then receive the same seeded delivery order, with only the retirement of E varied. Public test signatures authenticate the council gate. An invalid bundle with two credentials for A is rejected before the harness submits a configuration proposal.

The pilot records persisted entries, delivered and dropped messages, committed indexes and each node's applied voter sets. It proposes an explicit joint configuration after the council gate, then proposes the final configuration only after the joint entry is committed and applied. Under its declared schedule, keeping E online lets the new configuration commit and apply in every specified maintenance case. Retiring E early leaves the cases involving an unavailable shared voter on the old committed membership at the declared logical-tick limit; they cannot commit the entry that would enter joint consensus. The trace names the first delivered-message or applied-state difference between policies. This is a check of state transitions in a specified stable-leader model, not a measurement of production recovery time. Leader failure, storage failure, arbitrary message loss and transport authentication remain outside that model.

The small fixed trace is checked on research PRs. Broader seed ranges require a manual workflow dispatch. The method's README gives the allowed ranges, stopping rule and command for replaying one case. No weekly schedule is enabled: the initial bounded runs confirm the declared cases without establishing an additional discrepancy that warrants recurring simulation.

## Reproduce the experiment

Use the following command from the repository root with Python and Go 1.23 or later. The [Go implementation](../methodology/experiment-council-handover/main.go) and [complete result](../methodology/experiment-council-handover/result.json) include the signed public fixtures, every credential bundle, all reply sets and each paired maintenance case.

```sh
python3 scripts/run_experiments.py --study experiment-council-handover
```

[^eddsa]: S. Josefsson and I. Liusvaara, [RFC 8032, §7.1, test 1](https://www.rfc-editor.org/rfc/rfc8032.html#section-7.1).
[^fabric]: Hyperledger Fabric, [channel modification policies](https://hyperledger-fabric.readthedocs.io/en/release-2.5/create_channel/channel_policies.html#channel-modification-policies) and [admitting Org3](https://hyperledger-fabric.readthedocs.io/en/release-2.5/channel_update_tutorial.html#sign-and-submit-the-config-update).
[^raft]: Diego Ongaro and John Ousterhout, [In Search of an Understandable Consensus Algorithm, §6](https://raft.github.io/raft.pdf#page=11).
[^code]: etcd Raft v3.6.0, [JointConfig.VoteResult](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0/quorum#JointConfig.VoteResult). The fixture supplies its own signature and governance layers.
