---
title: "Understanding Forks and Finality"
subtitle: "How to read a consensus incident report, with documented Bitcoin and Ethereum examples."
author: guillaume-lauzier
date: 2026-04-08 09:00:00 +0000
section: development
tags: [postmortem, consensus, fork, node-ops]
excerpt: "Learn the difference between a competing head, a reorganization, a finality delay, and a safety failure—and what evidence an incident report needs to distinguish them."
featured_image: /images/posts/shadow-fork.svg
featured_caption: "An editorial illustration of diverging and reconverging branches; not a reconstruction of a reported incident."
block_height: 889205
license: CC-BY-SA-4.0
corrections:
  - date: 2026-12-03
    note: "Withdrew the unsupported March 3, 2026 incident timeline, operator-log attribution, Discord intervention, and claims of zero damage. Replaced them with an educational guide using identified historical primary sources and an explicitly fictional example. The original URL and earlier source remain available in repository history."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
---

{% include research-revision.html slug="postmortem-shadow-fork-of-march-third" %}

Two nodes showing different recent blocks does not, by itself, establish that a consensus protocol has failed. The useful questions are what each node had observed, which rules it applied, and whether the disagreement reached decisions the protocol promised to preserve.

This guide explains how to investigate those questions. Its historical examples are identified and sourced. Its teaching scenario is fictional. It does not substantiate the March 2026 incident described in the earlier version of this page.

## Start with the kind of disagreement

A node's **head** is the block it currently treats as the tip of its preferred chain. A **fork-choice rule** selects among eligible branches. A **reorganization**, or reorg, occurs when the node switches to a branch with a different recent history. These concepts describe a local view as well as network behavior, so one observer's log is not a complete network record.[^consensus]

Finality asks which history the protocol has committed to preserving under its stated assumptions. Different protocols answer that question differently. Bitcoin's accumulated-work rule and Ethereum's proof-of-stake checkpoint mechanism should not be compressed into a single universal confirmation rule.[^consensus]

| Observation | What it establishes | What it does not establish on its own |
| --- | --- | --- |
| Two recent heads | Two observed views differ | Conflicting finalized histories |
| A node changes branches | That node performed a reorg | A network-wide outage or a particular user loss |
| Finalization pauses | New finality decisions are delayed | Previously finalized blocks were reversed |
| Conflicting finalized decisions | A serious safety issue under the relevant model | Its cause, scope, or recovery procedure |
| A test network diverges from its source | A separate test environment follows different behavior | An unexpected production consensus split |

The table is an investigative guide, not a diagnosis. A report needs the protocol, versions, exact block identifiers, and observation points before its labels can be evaluated.

## Why a shadow fork is a different concept

In Ethereum development, a shadow fork is a testing technique that creates a separate environment from an existing network's state and activity. It lets developers exercise proposed changes under conditions closer to a populated network. Calling every unexpected competing branch a shadow fork obscures the difference between a planned test and a production incident.[^networks]

For example, the Ethereum Foundation's February 2023 interoperability recap describes a Shanghai/Capella mainnet shadow fork used during upgrade testing. Stress from withdrawal credential updates exposed processing problems and informed a queueing change. That is a documented test exercise, not evidence for the unsupported March 2026 narrative formerly on this page.[^interop]

When reading a report, first establish whether it concerns a production network, public testnet, private development network, or shadow-fork test. Then ask which changes were intentionally introduced and which outcomes were unexpected.

## A fictional reorg, step by step

Imagine a protocol that permits recent blocks to remain provisional until a separate finalization process completes. Two observers agree on finalized checkpoint F. They then receive different proposed children of a later block P. Branch A contains A1 and A2, while branch B contains B1 and B2.

| Step | Observer North | Observer South | Interpretation |
| --- | --- | --- | --- |
| Before the delay | Agrees on F and P | Agrees on F and P | Shared history |
| Messages arrive unevenly | Prefers A2 | Prefers B2 | Different provisional heads |
| Missing messages arrive | Switches to B2 | Keeps B2 | North reorganizes its recent view |
| Finalization resumes | Finalizes a descendant of B2 | Finalizes the same history | No conflicting finalized checkpoint in this example |

Suppose a payment appeared in A1 but is absent from B1 and B2. A wallet that described the payment as provisional can update its display. A merchant that delivered goods after seeing A1 may have a real operational problem even though this example contains no finalized-history reversal.

That is why “finality held” cannot establish “no one was affected.” The protocol's guarantee and an application's acceptance policy are different parts of the analysis. To evaluate impact, ask which applications acted, what state they observed, and which condition they treated as sufficient confirmation.

The hypothetical leaves unanswered why messages were delayed, whether the fork-choice implementation was correct, and how long users waited. Those are evidence-gathering tasks. They should not be filled in with a plausible story.

## Bitcoin's documented March 2013 split

Bitcoin Improvement Proposal (BIP) 50 records a real compatibility failure. On 11 March 2013, a block accepted by Bitcoin 0.8 was rejected by some older nodes because of Berkeley DB lock limits. Version 0.8 used a different database and did not encounter that limit. The implementations consequently disagreed about the acceptable chain.[^bip50]

The report describes mining pools downgrading to help restore a common chain, services suspending payments or deposits, and a double-spend experiment. Its action items address compatibility, alerts, and testing. These details make it possible to examine mechanism, response, and consequences without relying on anonymous reconstruction.[^bip50]

The general lesson is that an implementation detail can become consensus-critical when it changes which inputs nodes accept. A review that checks only an abstract algorithm can miss dependencies introduced by storage, parsing, resource limits, or recovery code.

The comparison concerns Bitcoin's implementation rules in 2013. Applying its lessons to a checkpoint-finality protocol requires examining that protocol's own rules and failure assumptions.

## Ethereum's May 2023 finality delays

Thomas Thiery's June 2023 research account examines Ethereum's 11–12 May finality incidents using measurements from instrumented nodes. It describes consensus-client processing of valid but old attestations consuming CPU and cache resources, interfering with validator duties. The result included delayed finalization.[^finality-study]

The Prysm client team reported finalization delays of four epochs on 11 May and nine on 12 May. At 32 slots per epoch and 12 seconds per slot, those counts correspond to 25 minutes 36 seconds and 57 minutes 36 seconds of protocol time. They describe how far finalization was delayed. A payment submitted partway through either interval has its own submission, inclusion and finalization times.[^prysm-report][^pos]

Thiery measured another clock. Across 15 instrumented nodes, he timed transactions from their first sighting in the nodes’ pending-transaction pools to their appearance in a block. The reported median rose from a normal 6.65 seconds to 12.4 seconds during the second incident, a difference of 5.75 seconds. A transaction sent privately, or observed only after it had already spent time in another node’s pool, has a different observation history. These measurements cannot establish how long every sender waited.[^finality-study]

A wallet can therefore show a payment inside a block while a service waiting for that block to finalize still holds the deposit. To compare reports from those two services, match the transaction and block identifiers, then ask each for the timestamp of the event its status actually denotes.[^finality-study]

Ethereum's documentation separately explains the role of stake-weighted checkpoint votes in finalization. If the required participation is missing, new finality decisions can stall even while some blocks continue to be produced. This is why a live block explorer and a stalled finality indicator can both be accurate.[^pos]

An operator should ask which resource pressure prevented which duty, what changed in the client, and which regression test or monitoring signal would catch it again. “The network recovered” does not answer those questions.

## What a trustworthy incident report should contain

Start with a **scope statement** identifying the network, client versions, affected services, start and end criteria, and known gaps. A precise-looking timeline without a clock source or observation method is still weak evidence.

Then connect each major event to an artifact such as a block root, trace, public issue, release, configuration diff, or appropriately redacted log. Separate the event time from the time an operator noticed it. Explain whether timestamps were synchronized and whether missing observations could change the sequence.

The mechanism should connect cause to effect. “CPU increased” is an observation. “Old-attestation processing exhausted resources needed for timely votes” is a causal explanation that needs support. Test the explanation against alternatives where practical, and distinguish a reproduced failure from an untested hypothesis.

Finally, describe the response and its authority. Was recovery automatic, an ordinary operator action, an emergency contract change, or a coordinated software upgrade? Identify what each action changed and whether it introduced a new risk. A social coordination channel is relevant evidence only when its role is documented.

## Build a timeline that preserves uncertainty

The following is an original investigation exercise. It extends the fictional North and South scenario above and describes no measured network event. Suppose the two observers record different provisional heads while agreeing on finalized checkpoint F. Their clock calibration records bound each timestamp's error by 80 milliseconds.

| Artifact | Recorded observation | Interval permitted by the assumed clock error |
| --- | --- | --- |
| North log, event N17 | Head A2 at 12:00:00.100 | 12:00:00.020–12:00:00.180 |
| South log, event S42 | Head B2 at 12:00:00.150 | 12:00:00.070–12:00:00.230 |
| Both finalized-state samples | Finalized checkpoint F | Each sample's own observation interval |

The intervals overlap. Sorting the printed timestamps does not establish that North changed heads before South. Nor does either row establish when the corresponding block was first proposed or seen elsewhere. A block's protocol timestamp, a node's receive time, and a collector's ingestion time describe different events.

Lamport's account of event ordering supplies another kind of evidence. Events within a process and a message's send-before-receive relationship establish a partial causal order. Unrelated observations need not have an established order.[^event-order]

In the exercise, a trace identifier can connect North's transmission of request R7 to South's receipt of that same request. This establishes the send-before-receive relation even if their printed times appear reversed. It cannot establish that every unrelated head update occurred in the same order. Keep those unresolved edges visible when drawing the timeline.

Next, record which claims each artifact supports. The common checkpoint samples establish agreement at those observation points. They cannot prove that no other participant ever finalized a conflicting checkpoint. To assess that broader claim, identify the certificates or votes required by the protocol, verify their authenticity and context, and explain the coverage of the collection process.

A useful report might conclude that the sampled nodes disagreed on provisional heads during a bounded observation window and that no conflicting finalization was found in the collected evidence. It should then name the missing sources that could change that conclusion. This gives the reader a result that can be checked without turning incomplete coverage into a universal claim.

## Measure the resource path to a missed duty

An elevated CPU graph is a starting point for a causal investigation. Google's monitoring guidance distinguishes internal measurements from tests of user-visible behavior and emphasizes latency, traffic, errors, and saturation. Applying those distinctions to consensus means measuring both the work consuming resources and the duties or client operations waiting behind it.[^monitoring]

For a controlled reproduction, define the input workload, client revision, configuration, hardware allocation, and starting state. Collect queue wait separately from execution time. Record message age, arrival rate, validation outcome, cache behavior, storage latency, and the time remaining before each relevant duty deadline. Retain enough identifiers to connect an incoming message to the processing it triggered.

Here is an illustrative CPU budget. Assume four fully available cores provide four CPU-seconds per second, ordinary work consumes three, and an added message stream demands another 1.8. The total demand is 4.8 CPU-seconds per second. In this simplified model, unfinished CPU work accumulates at 0.8 CPU-seconds per second unless scheduling, admission, or demand changes. These numbers are arithmetic inputs, not measurements of Ethereum or any client.

The budget suggests what to test. Hold the ordinary workload fixed and vary the added stream. Compare the resulting duty latency with a control run that receives the same number of inexpensive messages. If only the expensive processing path produces missed deadlines, that strengthens the proposed mechanism. If both runs fail, investigate bandwidth, queue policy, or the test harness before attributing the result to validation cost.

Also examine the observer. A saturated node can stop exporting metrics or delay log writes. A blank interval may mean missing telemetry, not zero activity. Use an independent request probe and preserve collector health information so gaps are visible.

Finish by stating the reproduction's boundaries. A single machine can establish that a code path causes a missed deadline under specified inputs. It does not establish how frequently those inputs occurred across a production network. Connect the controlled result to incident artifacts before claiming network-wide causality. The companion article on [consensus liveness](/feed/why-consensus-can-be-safe-yet-stop) explains why storage and processing delays belong in the progress model alongside network delay.

## Read impact and remediation separately

A good impact statement distinguishes delayed confirmation, unavailable services, reverted provisional transactions, conflicting commitments, and losses. Avoid translating “no observed loss in our sample” into “zero damage.” Negative findings are bounded by what was measured.

A remediation statement should identify an owner, a deliverable, and a way to check completion. Publishing a patch, deploying it, and confirming that the relevant failure no longer occurs are separate milestones. An incident can be contained before its underlying cause has been fully addressed.

Consider an incident where blocks kept arriving. That observation alone cannot establish that finality continued, because block production and finalization are distinct processes in protocols with explicit finality. Examine both signals and their definitions.

To continue, compare the [Bitcoin guide](/papers/bitcoin-a-peer-to-peer-electronic-cash-system/) with [Raft's commitment rules](/papers/in-search-of-an-understandable-consensus-algorithm/). The [disclosure background](/feed/coordination-disclosure-window#research-background) explains how reporting and remediation can be coordinated before sensitive technical details are published.

[^consensus]: Ethereum contributors, [Consensus mechanisms](https://ethereum.org/developers/docs/consensus-mechanisms/), definitions and distinction between fork choice and consensus components. Consulted 3 December 2026.
[^networks]: Ethereum contributors, [Networks](https://ethereum.org/developers/docs/networks/), including shadow forks. Consulted 3 December 2026.
[^interop]: Ethereum Foundation, [Edelweiss Interop Recap](https://blog.ethereum.org/2023/02/07/edelweiss-interop-recap), 7 February 2023.
[^bip50]: Gavin Andresen, [BIP 50: March 2013 Chain Fork Post-Mortem](https://bips.dev/50/), 20 March 2013. The report is explicitly placed in the public domain.
[^finality-study]: Thomas Thiery, [Cascading Network Effects on Ethereum's Finality](https://ethresear.ch/t/cascading-network-effects-on-ethereums-finality/15871), 13 June 2023. See the described node sample and measurement caveats before generalizing its observations.
[^pos]: Ethereum contributors, [Proof-of-stake](https://ethereum.org/developers/docs/consensus-mechanisms/pos/), especially finality and inactivity. Consulted 3 December 2026.
[^event-order]: Leslie Lamport, [Time, Clocks, and the Ordering of Events in a Distributed System](https://lamport.azurewebsites.net/pubs/time-clocks.pdf), *Communications of the ACM* 21(7), 1978, pp. 558–565. See “The Partial Ordering” for process order, message order, and concurrent events.
[^monitoring]: Rob Ewaschuk, [Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/), *Site Reliability Engineering*, chapter 6, 2016. See “Definitions” and “The Four Golden Signals.” The resource budget and reproduction design here are original teaching examples.
[^prysm-report]: Nishant Das and the Prysm team, [Ethereum mainnet finality postmortem](https://medium.com/offchainlabs/post-mortem-report-ethereum-mainnet-finality-05-11-2023-95e271dfd8b2), 18 May 2023, summary and impact. The duration conversions use Ethereum’s mainnet slot and epoch lengths. For the inclusion-time medians, see Figure 5 and the methods in Thiery’s analysis.
