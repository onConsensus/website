---
title: "When HoneyBadgerBFT Opens an Encrypted Batch"
subtitle: "Seven archives agree on encrypted registration batches. A checked example follows broadcast, binary agreement and decryption to distinguish inclusion from chronological fairness."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["honeybadgerbft", "asynchronous-consensus", "threshold-encryption"]
excerpt: "Seven archives agree on encrypted registration batches. A checked example follows broadcast, binary agreement and decryption to distinguish inclusion from chronological fairness."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Seven archives share a document-registration ledger. They want the same permanent sequence of requests even when two operators behave maliciously and network delays vary unpredictably. They also want an adversary to have difficulty excluding a particular request by inspecting the proposed batches. HoneyBadgerBFT addresses that second problem by agreeing on encrypted proposals before opening them.

The 2016 construction assumes designated participants, at most *f* static Byzantine faults with *N ≥ 3f + 1*, authenticated reliable channels, eventual delivery between correct nodes and an initial cryptographic setup. It uses randomized agreement. The model permits unbounded communication delays, so even a terminating instantiation has no fixed deadline in seconds.[^honeybadger]

For an original worked example, use archives A through G, with F and G faulty. Thus *N = 7* and *f = 2*. Public keys and shares have already been established correctly. Requests are uniquely identified strings, and the application separately checks signatures and registration rules. This example studies protocol behavior rather than the performance of a deployed archival system.

## Distribute a proposal without trusting its sender

Each archive proposes one encrypted batch for an epoch. Reliable broadcast gives that particular sender a consistent contribution: correct recipients cannot deliver different bytes, and delivery by one correct recipient entails eventual delivery by the others. A faulty sender may prevent its broadcast from completing. The common-subset construction must therefore make progress without waiting for every sender.

HoneyBadger’s broadcast uses erasure coding and Merkle commitments, building on the work of Christian Cachin and Stefano Tessaro. Coding spreads a message into fragments, while commitments and reconstruction checks prevent recipients from accepting incompatible encodings.[^dispersal]

In the seven-archive instance, three valid fragments suffice to reconstruct a ciphertext. The broadcast protocol still needs more evidence than merely possessing three fragments. Its thresholds are five matching valid echoes before initiating the readiness step, three matching readiness messages to relay readiness, and five readiness messages plus sufficient fragments to deliver. The reconstructed encoding must match its committed root.[^broadcast]

Suppose A already has three fragments for C’s proposal, but only four readiness messages. It can reconstruct bytes while remaining unable to declare broadcast delivery. If a fifth readiness message arrives, the delivery condition can be satisfied. The application should preserve this distinction in its logs. “Bytes downloaded” and “broadcast delivered” describe different protocol events.

There are thirty-five possible three-member fragment sets. Their ability to reconstruct depends on verified, consistent fragments from distinct positions. Three copies of one fragment supply only one position. A malformed coding choice cannot be repaired by counting the same authenticated sender repeatedly.

## Agree on which broadcasts count

An asynchronous common subset, or ACS, coordinates seven broadcasts with seven instances of binary agreement. Each agreement instance decides whether its corresponding proposal belongs in the epoch. A node inputs one after that broadcast delivers locally. Only after at least five agreement instances have decided one does it input zero to any remaining instances that lack an input. It then waits for all seven decisions and every broadcast selected by a one.[^acs]

The timing of those zero inputs matters. If every archive simply chose its first five broadcasts and voted zero for the others, different arrival orders could leave mixed inputs in every binary instance. Binary-agreement validity alone would then permit an empty selection. The staged rule first secures five positive decisions, then enables the remaining instances to finish.

A zero input is also different from a zero decision. A can input zero for D while other correct archives input one. If that binary instance decides one, A must wait for D’s broadcast. Treating A’s local zero as permission to skip D would produce a different batch from the one agreed by the group.

Binary agreement uses a common coin to help participants converge. In 2018, Andrew Miller acknowledged Ethan MacBrough’s finding that the original construction required a stronger coin than it supplied. An adversarial schedule could prevent termination with one Byzantine node. The proposed correction adds a confirmation phase.

That addition alone does not establish implementation liveness. On 4 December 2026, Miller reported that the `e8bcbc0` Python version could still stall because its AUX and CONF thresholds counted Byzantine senders more than once. The proposed patch counts distinct senders. The accompanying tests address that reported defect, while the paper’s construction and proof remained unupdated. This article’s progress claims therefore require an independently justified agreement instantiation.[^agreement]

For the case below, the final seven-bit decision vector is one for A, B, C, F and G, and zero for D and E. Five selected proposals necessarily include at least three from correct archives. The protocol has agreed on the same identities and ciphertexts, even though each archive may finish learning that result at a different time.

## Open five proposals and count their actual contents

Choose a toy batch parameter of 28. Each correct archive has the same 28 pending requests at the front of its queue and samples four for its proposal. The following table is one possible realization. F and G choose their four requests in advance. They do not inspect A’s ciphertext to discover its sample.

| Archive | Requests inside its encrypted proposal | ACS decision |
| --- | --- | ---: |
| A | r01, r02, r03, r04 | 1 |
| B | r03, r04, r05, r06 | 1 |
| C | r05, r06, r07, r08 | 1 |
| D | r09, r10, r11, r12 | 0 |
| E | r13, r14, r15, r16 | 0 |
| F | r01, r02, r03, r04 | 1 |
| G | r01, r02, r03, r04 | 1 |

Decryption uses three valid shares from distinct participants. F and G possess only two secret shares, so those shares alone cannot reveal another archive’s encrypted selection. Correct archives release decryption shares after their own ACS instance returns. Ciphertext validation, share validation and combination are separate operations in the reference cryptographic implementation.[^encryption]

Suppose A is the first correct archive to finish ACS. It releases shares for the five selected ciphertexts. F and G can combine their own shares with A’s newly released share. They may therefore learn the selected plaintexts before E finishes ACS. The agreed selection is already fixed when A returns, so this head start does not let them replace C’s selected ciphertext with D’s omitted one.

Their ability to withhold shares also does not force correct nodes to depend on them. Five correct archives remain, providing ten possible all-correct three-member decryption groups. Across all thirty-five possible triples, every triple includes at least one correct participant. Exactly five triples combine both faulty participants with one correct participant. Those five explain why the first honest share is the important release boundary.

Once the five proposals are decrypted, there are twenty request occurrences but only eight distinct requests, r01 through r08. Twelve occurrences repeat an already represented request, a duplication rate of 60%. The final batch removes repeats and applies a common deterministic ordering. Its size is eight, despite the nominal parameter of 28 and the twenty positions inside included proposals.

For a separate probability calculation, fix A, B and C as the included honest proposers independently of their samples. Draw each archive’s four-element sample independently and uniformly without replacement from the same 28 requests. A particular request is missed by one sample with probability 24/28, or 6/7. It is present in at least one of those three samples with probability **1 − (6/7)³ = 127/343**, approximately **37.03%**. Their expected union has about **10.37** distinct requests. This is a toy probability model, separate from the table’s checked realization. Conditioning on a real adversarial execution requires the protocol’s security argument.

## Decide which fairness claim the archives need

Request r09 appears in D’s proposal but misses this epoch. Its omission is compatible with agreement. Every correct archive can record the same eight requests while r09 continues waiting. The paper's censorship-resilience property requires eventual inclusion when a request reaches enough correct nodes. This composition-level claim depends on a correct agreement instantiation as well as the stated network and cryptographic model. It does not require each pending request to appear in the next batch.[^honeybadger]

Nor does a common deterministic order establish which request was first in physical time. If the archives need priority by a submission deadline, they need an application rule and evidence for that deadline. Sorting the agreed strings gives replicas a shared execution sequence, while leaving the meaning of priority to the service.

Encryption has a similarly specific purpose here. A proposer already knows its own sample, and a submitted request may be known to several operators. The hidden object is which random selection an honest proposer encrypted. Treating these batches as a private document repository would require additional confidentiality controls at submission, storage and access.

An audit of this example can inspect seven broadcast results, the seven agreed bits, five selected ciphertexts, valid decryption shares, eight distinct output identifiers and the remaining queue. The local arithmetic checks establish the counts and sample probabilities. They do not execute a Byzantine agreement implementation or establish its cryptographic security. The later Python reference project explicitly describes itself as a prototype that is not approved for production use.[^prototype]

The archives can consequently report a precise result: these eight requests acquired the same decided sequence everywhere, the proposal selection was fixed before honest decryption shares were released, and omitted requests remain subject to the continuing protocol. A promise about equal waiting times or chronological priority would need separate support.

[^honeybadger]: Andrew Miller, Yu Xia, Kyle Croman, Elaine Shi and Dawn Song, [*The Honey Badger of BFT Protocols*](https://opencryptology.org/2016/199.pdf), CCS 2016, §§4.1–4.5 and Figure 1. This is a mirror of the [authors’ IACR paper](https://eprint.iacr.org/2016/199). The paper defines its fault, network, setup, batching and censorship-resilience model. All archival requests and batch arithmetic here are illustrative.
[^dispersal]: Christian Cachin and Stefano Tessaro, [*Asynchronous Verifiable Information Dispersal*](https://people.csail.mit.edu/tessaro/papers/dds.pdf), full version dated November 2004, §§3.5–3.6 and Appendix A, for hash-tree verification, consistent dispersal and the reliable-broadcast construction used as background by HoneyBadgerBFT.
[^broadcast]: The authors’ [broadcast reference implementation](https://github.com/amiller/HoneyBadgerBFT/blob/78b66448a00c2ab0645d7a70a62f687e62ae27f4/core/includeTransaction.py), `multiSigBr`, including its coding thresholds and reconstructed Merkle-root check. Compare Figure 2 of the CCS paper. For seven nodes and two faults, reconstruction requires three fragments, the echo threshold is five, readiness relay requires three, and delivery requires five readiness messages.
[^acs]: The authors’ [common-subset reference implementation](https://github.com/amiller/HoneyBadgerBFT/blob/78b66448a00c2ab0645d7a70a62f687e62ae27f4/core/bkr_acs.py), especially `acs`, its broadcast callbacks and decision listeners. Compare Figure 4 of the CCS paper. The cited repository snapshot is a research artifact, not a claim about current production software.
[^agreement]: Andrew Miller, [*Bug in ABA protocol’s use of Common Coin*, issue 59](https://github.com/amiller/HoneyBadgerBFT/issues/59), original report dated 2 April 2018, and [4 December 2026 implementation correction](https://github.com/amiller/HoneyBadgerBFT/issues/59#issuecomment-7427335934). The latter identifies commit `e8bcbc081dfb5d1e7298039d47bbebf7048b8e62`. The original [binary-agreement reference code](https://github.com/amiller/HoneyBadgerBFT/blob/78b66448a00c2ab0645d7a70a62f687e62ae27f4/core/broadcasts.py) predates these repairs. No repaired implementation was executed here.
[^encryption]: The authors’ [threshold-encryption reference code](https://github.com/amiller/HoneyBadgerBFT/blob/78b66448a00c2ab0645d7a70a62f687e62ae27f4/threshenc/tpke.py), particularly `verify_ciphertext`, `verify_share`, `combine_shares` and `dealer`. The release rule is Figure 1 of the CCS paper. The coalition counts assume correctly generated shares and enforcement of that release rule.
[^prototype]: HoneyBadgerBFT maintainers, [*HoneyBadgerBFT-Python*](https://github.com/initc3/HoneyBadgerBFT-Python), repository description and development status. Its stated prototype limitation is separate from the 2016 paper’s conditional protocol results.
