---
title: "Data Availability and Light Clients"
subtitle: "What a small sample can establish, how its probability is calculated, and which trust assumptions survive."
author: guillaume-lauzier
date: 2026-12-04 08:40:00 +0000
section: cryptography
tags: [data-availability, light-clients, erasure-coding, rollups, sampling]
excerpt: "Understand availability sampling, exact failure probabilities, retention, and the checkpoints that let light clients interpret what they verify."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-04
math: true
---

{% include research-revision.html slug="data-availability-and-light-clients" %}

Imagine a wallet that receives a valid proof of a rollup's latest state
transition. The proof verifies, but the wallet cannot download the
transactions or reconstruct its account's updated state. Another service
offers the missing information, although using it would make that service a
dependency for recovery. What has the proof established, and what remains
unresolved?

Answering requires three separate claims about execution, access to data,
and the history the wallet should follow. A light client can save substantial
work by checking compact evidence. Its security description must identify
which evidence it checks, what it assumes about the network, and where its
initial view of the chain came from.

The numerical examples below describe a deliberately simplified coding
scheme. They are calculations for that model, rather than measurements of a
running network.

## Three claims with different evidence

| Claim | Evidence a client might check | Assumptions that need attention |
| --- | --- | --- |
| Execution validity | A proof, or execution of the relevant program | Sound proof system, correct constraints, authenticated inputs |
| Data availability | Authenticated samples and a reconstruction protocol | Correct encoding, reachable honest participants, sufficient dissemination |
| Finality | Consensus certificates or protocol-specific chain evidence | Fault threshold, authentication, chain selection and bootstrap rules |

A validity proof establishes the relation encoded by its verifier. If a
rollup's relation binds the old state, transaction commitment, and new state,
the proof can connect those objects without delivering the transactions to
every verifier. A commitment lets someone check a supplied object against an
identifier. It does not supply the object when its holder refuses to answer.

The LazyLedger paper makes this separation explicit in its architecture.
Its consensus layer orders data and checks availability, while interested
clients execute application transactions. Consequently, accepting data at
that layer does not certify that each application considers its contents
valid.[^lazyledger]

A client relying on fraud proofs also needs an honest participant able to
check execution and deliver evidence of invalidity within the relevant
acceptance rules. Withheld inputs can prevent that participant from
constructing the evidence. Sampling supports this path only when its
network and reconstruction assumptions hold.[^fraud-da]

Finality concerns the accepted history. In the historical Casper FFG model,
conflicting finalized checkpoints imply that at least one third of validator
weight violated a slashing condition, under the paper's assumptions. This is
an accountable safety result about votes and checkpoints.[^casper] It does
not turn a commitment into downloadable bytes.

These distinctions also expose an integration requirement. Suppose the
wallet samples data committed under root A but verifies a state proof about
root B. Both checks could succeed individually while failing to establish
the desired claim about one batch. The application must bind the proof, data
commitment, and accepted header to the same protocol objects.

## Why redundancy changes sampling

Sampling raw transactions has a weakness. If one indispensable fragment is
missing from a million fragments, a small random sample will probably miss
the omission.

For a simplified alternative, encode $$K$$ original shares into $$N$$
shares using a correctly constructed code for which any $$K$$ distinct
shares suffice for reconstruction. A withholding adversary must then leave
fewer than $$K$$ available. Withholding one share is tolerable whenever the
remaining shares still reach that threshold.

The construction must authenticate samples and enforce correct encoding.
Otherwise a producer could commit to inconsistent fragments that do not
decode as promised. Al-Bassam, Sonnino, and Buterin study erasure coding,
authenticated sampling, and fraud proofs for incorrectly encoded data,
including the network assumptions required for their light-client
guarantees.[^fraud-da]

Different constructions have different sampling units and recovery rules.
EIP-7594 describes PeerDAS using a one-dimensional extension of each blob,
cells authenticated against KZG commitments, and columns spanning the blobs.
Its specified matrix can be reconstructed from at least half the columns.
Nodes discover peers, maintain custody responsibilities, and sample through
the network.[^peerdas] The small model below shares the half-reconstruction
idea, but its uniform sampling procedure is an analytical simplification.
They should not be substituted for PeerDAS's complete security argument.

Before using a published sampling probability, identify the sampled object.
Sixteen bytes, sixteen cells, and sixteen columns across many blobs have
different bandwidth costs and may provide different coverage. Record whether
the client verifies every response and whether repeated indices count
toward its sample target.

## Calculate the probability for the sampling procedure

Assume there are $$N$$ authenticated shares and exactly $$M$$ are unavailable
throughout the sampling window. A client selects $$s$$ distinct indices
uniformly at random, without replacement. It accepts the local availability
check only if every requested share arrives correctly.

There are $$\binom{N}{s}$$ possible sample sets. Of these,
$$\binom{N-M}{s}$$ contain only available shares. Therefore the chance of
missing the fixed unavailable set is

$$
P_{\mathrm{miss}}
=\frac{\binom{N-M}{s}}{\binom{N}{s}}
=\prod_{i=0}^{s-1}\frac{N-M-i}{N-i}.
$$

The probability is zero when $$s>N-M$$. The product assumes that sample
selection is independent of the adversary's fixed choice of unavailable
indices.

If draws are independent **with replacement**, the expression instead is

$$
P_{\mathrm{miss}}=\left(1-\frac{M}{N}\right)^s.
$$

That formula also gives a conservative upper bound for the distinct-sample
procedure above. After each successful distinct sample, the remaining pool
contains a slightly higher fraction of unavailable shares. Repeating an
already answered request provides no such improvement.

Consider a hypothetical $$N=128$$, $$K=64$$ code. To prevent reconstruction,
the adversary must withhold at least $$65$$ shares, leaving at most $$63$$.
For that boundary case, direct evaluation gives the following rounded values.

| Requested shares | Distinct uniform samples | Independent draws with replacement |
| --- | --- | --- |
| 8 | $$2.71\times10^{-3}$$ | $$3.44\times10^{-3}$$ |
| 16 | $$3.93\times10^{-6}$$ | $$1.19\times10^{-5}$$ |
| 24 | $$2.60\times10^{-9}$$ | $$4.08\times10^{-8}$$ |

For sixteen distinct requests, the miss probability is approximately one
in 255,000 under these assumptions. This number describes a particular local
test against a fixed unavailable set. A complete client failure probability
also depends on authentication, encoding checks, networking, and the way
sampling results affect acceptance.

The model makes a useful prediction. Increasing the sample count improves
detection, but counting duplicates as new coverage overstates that
improvement. It also suggests a concrete measurement to publish alongside a
client benchmark, namely the number of distinct authenticated indices
obtained before its deadline.

## A successful sample needs a network interpretation

The probability calculation assumes that availability is a stable property
of each index during the test. A responsive adversary creates a harder
problem. It may answer selected requests while refusing to release enough
distinct shares for the wider network to reconstruct.

The original fraud-and-availability paper explicitly analyzes selective
share disclosure. Its guarantees depend on the network model, including
honest parties that redistribute data and protection against isolation.
It distinguishes linkable requests from a stronger model that conceals which
requests belong to one client.[^fraud-da]

Consider four hypothetical clients that each obtain sixteen valid shares.
If all four obtained the same sixteen indices, their combined collection
still contains sixteen shares. Even sixty-four total responses would fall
short of the example's recovery threshold. A reconstruction argument must
count distinct shares accessible to cooperating participants.

Similarly, ten peers reached through one hostile gateway may offer little
independence. A test should examine peer diversity and failure domains
alongside the number of connections. Authentication prevents a peer from
substituting arbitrary bytes for a committed share under the relevant
cryptographic assumptions. It does not force that peer to reply or forward
the share elsewhere.

A timeout is evidence that a local request failed within a chosen window.
Congestion, isolation, a crashed peer, and deliberate withholding can produce
that observation. An application needs a response policy, perhaps retrying
through other peers or delaying acceptance. It should avoid translating one
unanswered request into a stronger public accusation than the evidence
supports.

## Availability and retention use different clocks

Suppose a batch is reconstructible when produced and remains accessible for
twenty days. A user returns after six months, when every participant has
discarded its copy. The initial availability claim could have been correct.
The returning user nevertheless lacks the historical data needed for its
chosen recovery procedure.

EIP-4844 specifies a bounded minimum period for serving blob sidecars rather
than permanent storage by every consensus node. Its rationale requires data
to remain available long enough for honest actors to construct the rollup
state.[^blobs] Applications therefore need a retention plan consistent with
their own recovery and dispute requirements.

For the hypothetical wallet, write down how far behind a user may fall,
which authenticated snapshots are sufficient, and who retains the data needed
to advance from each snapshot. Then test restoration from a fresh device
using those documented inputs. Record the oldest recoverable state and
every service whose disappearance prevents restoration.

An archive can address this problem, but an archive's promise introduces its
own operational dependency. Several copies under independent control improve
the recovery options. Their usefulness still depends on correct content,
discoverability, affordable retrieval, and a way to check the recovered
history against trusted commitments.

## A light client must establish where to begin

A new client has no local history against which to judge its first server's
answer. Downloading a correctly authenticated object establishes consistency
with its root. Selecting the appropriate root is another task.

Ethereum's Altair light-client synchronization specification initializes its
store from a supplied trusted block root. It checks the bootstrap header
against that root and verifies a branch authenticating the current sync
committee. Subsequent updates check committee evidence and other protocol
conditions.[^light-sync] This illustrates why a light-client description
should identify the starting trust anchor as well as the ongoing checks.

Ethereum's weak-subjectivity guide separately explains the use of a recent
checkpoint when synchronizing and the significance of checkpoint age.
The acceptable period depends on the protocol's state and assumptions.[^weak]
The two documents describe related trust boundaries, rather than identical
procedures that every wallet necessarily implements.

A practical review can ask where the checkpoint comes from, how freshness is
established, what happens when sources disagree, and whether the client
fails visibly when its assumptions are unmet. It should also distinguish
checking consensus updates from checking application execution or sampling
application data. A product may implement one, several, or none of those
checks despite using the broad label “light client.”

## Check your understanding

**A proof verifies, but no one supplies the batch. Is that contradictory?**
No. Verification may establish a state transition while recovery data remains
unavailable. Check exactly which inputs and commitments the proof binds.

**Can sixteen successful samples use either probability formula?**
The formula follows the selection procedure. Uniform distinct indices use
the finite-population expression. Independent draws that permit repeats use
the power expression.

**Does a good sampling result guarantee retrieval next year?**
No. Long-term retrieval needs a separate retention and recovery arrangement.

**Does an authentic header choose the correct chain by itself?**
No. The client also needs its chain-selection and bootstrap assumptions.

Continue with [Folding Schemes Without Romance](/feed/folding-schemes-without-romance)
for the statement verified by a proof, and [the PBFT reading guide](/papers/practical-byzantine-fault-tolerance/)
for the assumptions behind authenticated agreement.

## Sources and scope

The protocol documents below were consulted on 4 December 2026. References
to EIPs describe their specifications. The sampling table is an original
calculation using the explicitly hypothetical parameters above.

[^lazyledger]: Mustafa Al-Bassam, [*LazyLedger*](https://arxiv.org/abs/1905.09274v4), 2019, especially the architecture separating data ordering and availability from application execution.
[^casper]: Vitalik Buterin and Virgil Griffith, [*Casper the Friendly Finality Gadget*](https://arxiv.org/abs/1710.09437v4), 2019 revision, section 2.1. The historical paper supplies the accountable-safety example, rather than a complete specification of contemporary Ethereum.
[^fraud-da]: Mustafa Al-Bassam, Alberto Sonnino, and Vitalik Buterin, [*Fraud and Data Availability Proofs*](https://arxiv.org/abs/1809.09044v5), 2019 revision, sections 3 and 5. Network assumptions, coding checks, sampling, and selective disclosure.
[^peerdas]: Ethereum Improvement Proposal authors, [EIP-7594, *PeerDAS*](https://eips.ethereum.org/EIPS/eip-7594), specification and security considerations. The page was marked Final when consulted.
[^blobs]: Ethereum Improvement Proposal authors, [EIP-4844, *Shard Blob Transactions*](https://eips.ethereum.org/EIPS/eip-4844), serving-window parameter, rollup rationale, and security considerations.
[^light-sync]: Ethereum consensus specifications, [*Altair light-client synchronization protocol*](https://github.com/ethereum/consensus-specs/blob/master/specs/altair/light-client/sync-protocol.md), initialization and update validation.
[^weak]: Ethereum consensus specifications, [*Weak Subjectivity Guide*](https://github.com/ethereum/consensus-specs/blob/master/specs/phase0/weak-subjectivity.md), checkpoint, period, and synchronization sections. The guide identifies itself as a work in progress.
