---
title: "Changing Membership Without Losing Agreement"
subtitle: "A worked guide to joint quorums, learner promotion, configuration epochs, and recovery during a cluster transition."
author: guillaume-lauzier
date: 2026-12-04 08:20:00 +0000
last_modified_at: 2026-12-04
section: development
tags: [consensus, raft, membership, reconfiguration, recovery]
excerpt: "Replacing replicas changes the meaning of a majority. Follow a five-voter transition to see why overlapping membership is insufficient, how joint consensus works, and which recovery evidence operators need."
license: CC-BY-SA-4.0
math: true
---

{% include research-revision.html slug="changing-membership-without-losing-agreement" %}

A replicated service has to replace machines eventually. Disks fail, hosts move, and capacity requirements change. Yet replacing a voter changes the rule that decides whose agreement counts. A migration can preserve every database byte and still break agreement if two groups acquire independent authority over the next operation.

The useful question is therefore precise. Which configuration authorizes a decision at each stage, and what prevents an earlier configuration from making an incompatible decision? This guide develops that question through an invented five-voter cluster. The numbers and failure sequences are teaching examples, rather than measurements of a deployed service.

The example follows the joint-consensus mechanism in the extended Raft paper. It assumes crash failures, correct protocol execution, and persistent protocol state. Byzantine replicas require a different argument. Start with the [Raft reading guide](/papers/in-search-of-an-understandable-consensus-algorithm/) if leader terms and replicated logs are unfamiliar.[^raft]

## A configuration defines whose votes count

Write the original configuration as `A, B, C, D, E`. Each member has one vote, so a majority contains three members. The replacement configuration is `C, D, E, F, G`, also with a majority of three. A, B, F, and G are machine identities. They are not interchangeable labels for whichever processes happen to answer a health check.

Three questions should accompany any membership record. Which identities are authorized? Which threshold applies? Which history makes this configuration authoritative? An inventory of reachable servers answers only the first question imperfectly. Reachability can change while the decision rule must remain well defined.

It also helps to distinguish a leader change from a membership change. The service can elect a different leader while retaining exactly the same voters. Conversely, it can change voters without immediately moving leadership. Treating both operations as a generic failover conceals which authority is being replaced.

## Why replacing a list creates a dangerous interval

Consider an intentionally unsafe migration procedure. Operators copy the application state to F and G, distribute a new membership file, and let each server use whichever file it last received. There is no agreed transition record and no rule preventing the old group from continuing.

Now isolate `A, B, C` from `D, E, F, G`. On one side, A obtains approvals from A, B, and C using the old list. On the other, G obtains approvals from E, F, and G using the new list. Both sides see three approvals out of five. They can accept different commands for the same next position if the invented procedure treats those approvals as sufficient.

The two configurations share C, D, and E, which sounds reassuring. Their particular approving sets share nobody. Membership overlap and quorum overlap are different quantities.

| Quantity in the example | Members | Size |
| --- | --- | --- |
| Old configuration | A, B, C, D, E | 5 |
| New configuration | C, D, E, F, G | 5 |
| Shared membership | C, D, E | 3 |
| One old majority | A, B, C | 3 |
| One new majority | E, F, G | 3 |
| Intersection of those two majorities | None | 0 |

This is a counterexample to the invented replacement procedure. It does not require a malicious server or a corrupted disk. Each participant can faithfully follow its local file. The error lies in allowing incompatible local files to define concurrent decision authority.

Within one five-member set, two majorities overlap by at least `3 + 3 − 5 = 1` member. That calculation cannot be reused across different populations by silently keeping the denominator five.

## Joint consensus requires two majority tests

Raft's joint configuration requires a majority of the old voters **and** a majority of the new voters for elections and commitment. Replication covers their union. The transition is recorded in the log, followed by a record containing only the new configuration.[^raft]

Let S be the set of distinct voters that acknowledge the relevant entry. For our example, its joint quorum condition is

$$
|S\cap\{A,B,C,D,E\}|\geq3
\quad\text{and}\quad
|S\cap\{C,D,E,F,G\}|\geq3.
$$

A shared member contributes to both tests through the same acknowledgment. It has not acquired a second identity or sent a second independent vote. Counting each intersection separately is simply how the condition is evaluated.

| Responding set | Old votes | New votes | Joint quorum? |
| --- | --- | --- | --- |
| A, B, C | 3 | 1 | No |
| E, F, G | 1 | 3 | No |
| A, B, F, G | 2 | 2 | No |
| A, C, E, F | 3 | 3 | Yes |
| C, D, E | 3 | 3 | Yes |
| A, B, C, F, G | 3 | 3 | Yes |

The fourth row demonstrates a useful joint quorum of four machines. The fifth demonstrates one of three. There is no equivalent rule saying that any fixed number of the seven machines suffices. In particular, a majority of the union would accept A, B, F, G, which fails both required tests.

Every joint quorum intersects every old majority through its old majority component. The corresponding statement holds for new majorities. These intersections provide witnesses through which prior protocol obligations can survive. The election and log rules still have to preserve and enforce what those witnesses know.

## Put the transition in the history it governs

In the paper's algorithm, a server uses the latest configuration in its log even before that entry commits. The joint entry commits under the joint rule. Only then can the leader append the new-only configuration, which commits under the new rule. Removed members can be shut down afterward.[^raft]

That ordering answers an operational question a deployment script cannot settle by itself. Seeing a new membership file on all currently reachable hosts does not establish that the transition committed. A host might disappear after acknowledging a configuration record. Another might have stored an entry that a later leader replaces.

For a review, construct a small transition record with the previous configuration, proposed configuration, log position, commitment evidence, and the state each server has actually installed. Give separate names to “requested,” “replicated,” and “committed.” These are proposed review fields, rather than an additional Raft wire format.

Suppose A fails after the joint record is stored on A, C, E, and F. The responder table shows that those acknowledgments meet the joint count. Whether an implementation actually committed that record also depends on the protocol's term and log conditions. An operator should recover the recorded state and let the election procedure determine the successor. Recreating the old configuration from a deployment template would throw away exactly the evidence that matters.

For practical APIs, follow their documented sequence. The etcd v3.5 runtime guide requires an available majority before reconfiguration and sequential membership changes. It also describes checks intended to reject changes that would leave too few started members. That operational interface is not a specification for arbitrary batch replacement using the example above.[^runtime]

## Learners separate copying data from obtaining authority

Adding an empty voter can increase the required quorum before the new machine is useful. A three-voter cluster with one unavailable member has two working voters. Adding a fourth voter raises a simple majority to three. If the new machine cannot communicate, the original two are now insufficient.

The etcd learner design introduces a non-voting member that receives replicated data and can later be promoted. Its documented promotion checks require sufficient synchronization with the leader. The design also recognizes that replication to joining members can burden the leader. Those claims describe the cited versioned documentation.[^learner]

For our five-voter migration, F and G should have a defined preparation phase. Record how far their durable state lags behind the leader, whether snapshot installation completed, and whether they can continue consuming new entries under the ordinary workload. “The initial copy finished” is a weak admission criterion if the incoming write rate immediately creates an expanding backlog.

Here is a simple capacity thought experiment. Suppose a learner can persist 8 MB of log data per second while the leader creates 10 MB per second. Ignoring overhead and bursts, the gap grows by 2 MB per second. Waiting longer cannot make it catch up. The procedure needs more replication capacity, less incoming work, or another explicitly planned intervention.

Promotion should be a recognizable protocol event with an observable outcome. A booted process, a copied snapshot, and a voting member represent three different states of readiness.

## Epochs make a transition interpretable

An epoch identifies a period of configuration authority. Its exact meaning belongs to the protocol. In *Viewstamped Replication Revisited*, messages carry epoch numbers, reconfiguration is ordered by the old group, and new replicas become active after acquiring the preceding history. Its transition pauses new requests while responsibility moves between groups.[^vr]

Consider a delayed message from B arriving after B has been removed. A receiver needs enough context to determine whether the message is an old replication acknowledgment, evidence needed for recovery, or an attempted action outside B's current authority. A network address alone cannot answer that question.

For a proposed system, ask how configuration context is bound to messages and durable records. Ask what survives a restart, how a new client discovers the authorized group, and how an obsolete process learns it has been retired. An epoch counter without rules for accepting it merely attaches a number to the ambiguity.

There are also architectures that assign reconfiguration to a separate service. Vertical Paxos uses an auxiliary configuration master, which can itself be implemented through replicated agreement.[^vertical] A reviewer should include that service in the failure analysis. Moving authority into another component changes where the argument must be checked.

## Recover the required quorum before changing the rule

Return to the joint configuration and suppose only A, B, F, and G remain reachable. Four of seven machines are running, but there are only two old voters and two new voters. The table predicts a halt. If C returns with intact protocol state and communication is restored, the set A, B, C, F, G meets both quorum requirements. This restores the quorum arithmetic needed for progress, subject to the remaining election and replication conditions.

Replacing the rule with “two votes are enough” would introduce a new safety claim. The absent C, D, and E might still be communicating elsewhere. Operational frustration does not establish that their earlier authority or durable decisions disappeared.

When ordinary quorum recovery is impossible, disaster recovery needs its own documented procedure. The etcd v3.5 recovery guide describes snapshot restoration as creating a new logical cluster, with replaced member and cluster identities.[^recovery] A successful restore therefore needs a separate account of which snapshot was used, which later writes may be absent, how clients were redirected, and how the old cluster was prevented from continuing as the same service.

These questions are especially important when several teams operate different parts of the system. Each team needs the same evidence for when a replacement group became authoritative and when old processes could safely be retired.

## Work through two final checks

**Could C, D, and E approve a joint transition while A, B, F, and G are unavailable?** They satisfy both three-voter majority tests. A correct answer must still require the appropriate logs, terms, leader, and communication. The table establishes eligibility by membership alone.

**Does catching up F authorize it to vote?** No. Synchronization makes F a better candidate for promotion. Voting authority comes from the configuration procedure. Treating local readiness as permission would let a joining machine change the electorate by itself.

For a design review, write one execution in which the leader fails before the transition, one during it, and one after it. At each decision, name the configuration, enumerate a valid quorum, and identify the state carried into recovery. The [guide to reading protocol claims](/feed/against-the-protocol-as-literature) explains how to turn missing steps into review questions. The [quorum-certificate guide](/feed/what-a-quorum-certificate-proves) develops the corresponding evidence problem when voters may behave dishonestly.

[^raft]: Diego Ongaro and John Ousterhout, [In Search of an Understandable Consensus Algorithm, extended version](https://raft.github.io/raft.pdf), 2014, §6 and Figures 10–11. The example here follows joint consensus and does not prescribe every Raft library's membership API.
[^runtime]: etcd, [Runtime reconfiguration, v3.5](https://etcd.io/docs/v3.5/op-guide/runtime-configuration/), “Cluster reconfiguration operations” and “Strict reconfiguration check mode.” Consulted 4 December 2026.
[^learner]: etcd, [etcd learner design, v3.5](https://etcd.io/docs/v3.5/learning/design-learner/), “Raft Learner,” “Features in v3.4,” and the implementation appendix. Consulted 4 December 2026. Proposed future features are separate from the described implementation.
[^vr]: Barbara Liskov and James Cowling, [Viewstamped Replication Revisited](https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/vr-revisited.pdf), 2012, §§7.1–7.5 and §8.3. [MIT publication record](https://dspace.mit.edu/entities/publication/80846d94-fcd3-40e6-87fb-8d91fe99a5d1).
[^vertical]: Leslie Lamport, Dahlia Malkhi, and Lidong Zhou, [Vertical Paxos and Primary-Backup Replication](https://www.microsoft.com/en-us/research/wp-content/uploads/2009/08/LMZ-cameraready.pdf), 2009, §1, on the auxiliary configuration master.
[^recovery]: etcd, [Disaster recovery, v3.5](https://etcd.io/docs/v3.5/op-guide/recovery/), “Restoring from snapshot.” Consulted 4 December 2026.
