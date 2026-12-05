---
title: "What Can a Private Join Reveal About One Customer?"
subtitle: "A two-organization case study separates encrypted matching from the information revealed by counts, sums and repeated queries."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["private-set-intersection", "privacy", "case-study"]
excerpt: "A two-organization case study separates encrypted matching from the information revealed by counts, sums and repeated queries."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

An equipment-repair cooperative and a parts supplier want to study how their customer populations overlap. Neither wants to hand over its customer list. Private set intersection, or PSI, offers a way to compute an agreed result while limiting what the protocol reveals about the inputs. The difficult decision is what that result should contain.

The cooperative wants a count and total repair units associated with shared customers. Its director assumes that withholding the matching identifiers makes the result anonymous. A four-customer calculation shows why that conclusion needs a separate argument. The organizations, identifiers and quantities in this case are invented; no deployment or performance measurement is claimed.

## Specify the output before choosing a protocol

Call the cooperative's set A and the supplier's B. An ordinary one-sided PSI gives one recipient the intersection. A cardinality variant gives its size. An intersection-sum variant adds a sum of values attached to matching records. Those are different functionalities with different authorized disclosures.[^pjc]

| Requested result | What the recipient directly learns | Question for the cooperative |
| --- | --- | --- |
| Matching identifiers | Which of its customers also appear in B | Is individual membership an authorized use? |
| Intersection cardinality | How many of its submitted identifiers appear in B | Can related requests isolate one identifier? |
| Cardinality and associated sum | The number of matches and a total over those matches | Can known values identify the matching subset? |
| Matching labels | Additional records associated with matches | Are those records needed for the stated purpose? |

Metadata belongs in the specification too: set-size bounds, message lengths, counterpart identities and timing may remain visible. A security statement should name the recipient of each output; it should not imply that all participants see the same information.

PSI also differs from private information retrieval. Here the relationship between two input sets determines a joint result. Whether that result is a customer list, count or total changes the information released even when the underlying cryptography works correctly.

## A sum identifies two customers

Suppose A contains four identifiers with associated repair units: `a:10`, `b:20`, `c:40`, and `d:80`. The supplier holds `{b, d, e}`. An intersection-sum computation returns cardinality two and total 100 to the cooperative.

The cooperative already knows its own values. It can enumerate the six possible pairs:

| Candidate pair | Sum of repair units |
| --- | ---: |
| a, b | 30 |
| a, c | 50 |
| a, d | 90 |
| b, c | 60 |
| b, d | 100 |
| c, d | 120 |

Only `{b, d}` produces 100. The permitted output therefore identifies both matches. No ciphertext was decrypted improperly, and no message was altered. The protocol can meet its stated security definition while this application fails its director's anonymity expectation.

The values are deliberately small enough to audit by hand. Real values need not all produce unique sums for inference to matter: outside knowledge can eliminate candidate subsets. Conversely, this example does not prove that every aggregate identifies its contributors. It demonstrates a concrete condition under which releasing a sum adds identifying information beyond the count.

A minimum intersection of two would accept this result. Raising the threshold changes which queries pass, but does not by itself establish a general bound on what a sum reveals. Guo and colleagues' USENIX Security 2022 study investigates membership inference from disclosed intersection sizes and shows why correlations between candidate membership and other features deserve attention.[^bias]

## Equal-sized requests can still isolate a person

Keep the supplier's set fixed. After the first calculation, the cooperative knows that b and d are members. Consider two later input sets: `{b, d, z}` and `{b, d, e}`, where z is a guaranteed nonmember from a reserved dummy namespace.

The cardinalities returned are two and three. Both requests contain three items, and both meet a hypothetical minimum intersection of two. Their difference identifies e as a member. Equal input lengths and a minimum aggregate size did not prevent the inference.

More generally, replacing a known nonmember with a candidate and comparing counts tests that candidate, provided the rest of the input and the supplier's data remain unchanged. Data changes introduce ambiguity, so the organization must define the snapshot or period to which a result applies.

This is an application of authorized outputs, not an exploit against a cryptographic implementation. Query history matters across sessions and accounts. Restricting each API key separately is ineffective if one organization can acquire many keys under the same publication policy.

## Inspect the implemented security model

Google's Private Join and Compute provides an implementation of intersection size and sum. Its documented model is honest-but-curious: parties follow the protocol while trying to infer information from what they observe. Its README explicitly warns that inputs are not authenticated as real records and that outputs can support inference; suggested application mitigations are not implemented automatically.[^pjc]

In its pinned C++ implementation, the client encrypts identifiers with a commutative elliptic-curve cipher and associated values with Paillier. The parties re-encrypt identifiers so matching encrypted representations can be compared. The server adds encrypted values for matches; the client decrypts the sum. The server also computes the intersection size. This trace explains the division of work, not a proof of security against arbitrary deviations.[^code]

Microsoft APSI offers another first-party implementation, aimed at asymmetric set sizes. It combines an oblivious pseudorandom function with BFV homomorphic encryption and supports ordinary or labeled matching. Its inspected documentation requires an authenticated transport; the example ZeroMQ channel supplies neither authentication nor encryption. Deployments serving labels or match tags also need encrypted transport. The documented threat model treats the sender's item set as non-secret and describes recovery through repeated chosen queries, so it does not supply the cooperative's desired guarantee that both customer lists remain private. OPRF request length reveals the exact query count unless padded, and the library does not enforce per-peer query limits.[^apsi]

These implementation choices should follow the needed result. Adopting a library that returns matching records would widen the cooperative's disclosure if it only needed an aggregate. A developer should verify protocol mode, dependency versions, transport and leakage against a pinned revision. This article inspects documentation and source; it does not certify either implementation for the proposed service.

## Bind inputs across executions

Malicious security permits an adversary to deviate from protocol messages while still limiting disclosure according to the specified functionality and assumptions. It does not inherently certify that a customer is real, that a value is truthful, or that inputs remain consistent over successive executions. Those requirements must enter the construction or surrounding system explicitly.

Cerulli, De Cristofaro and Soriente's 2018 RePSI models a reactive functionality whose state persists between runs. Its input-controlling construction bounds the number of distinct client inputs used across executions. The paper works in an augmented semi-honest model and expressly does not claim full malicious security.[^repsi]

Goel and colleagues' 2026 PICS instead adds commitments and consistency proofs to VOLE-based PSI. Its construction forces the receiver to use its exact committed set. The sender has a weaker guarantee: it cannot inject new elements, but can use a subset of its commitment. The malicious-security theorem is stated in the paper's VOLE-hybrid model. The authors also emphasize that consistency does not establish the validity of the initial committed data.[^pics]

For the cooperative, this distinction affects governance. A commitment to an improperly assembled candidate list faithfully preserves an improper list. Nor can the consortium assume that sender omission is impossible under the weaker consistency guarantee. Its admission process must decide which snapshot may be committed, who authorizes changes and what an omitted record means for the published statistic.

## Build a policy for the actual disclosure

The cooperative should first define canonical identifiers and set semantics. Duplicate entries must not silently become extra contributions to a supposed set total. Both parties need the same normalization rules and a versioned interpretation of the attached units. These are requirements of this case's statistic, regardless of the chosen implementation.

Padding should address a stated size leak. An agreed bucket can obscure an exact count, but changing buckets over time still reveals a range. Dummy items need a domain distinct from genuine customer identifiers and a rule that prevents cross-party dummy matches. Padding changes metadata exposure; it does not remove the count-differencing inference above.

The consortium's release policy should cover authenticated organizations, permitted input snapshots, query history and intended outputs together. If it needs an inference bound rather than exact aggregates, it can evaluate differential privacy inside the protected computation, with contribution limits and composition accounting. Adding noise only after one party has already received the exact result does not protect against that party.

The decisive acceptance test is therefore a disclosure exercise. Give reviewers the proposed outputs and plausible auxiliary information, including prior releases. Ask what they can infer about one person. In this case, the answer includes individual membership from both a unique pair-sum and two related counts. That evidence gives the consortium a concrete reason to redesign its query policy before choosing a faster matching engine.

[^pjc]: Google, *Private Join and Compute*, README at commit `950c5e4c88d7effe85147beb7856152f7c53394b` (March 9, 2026), introductory functionality and “Caveats,” especially “Security Model,” “Maliciously Chosen Inputs,” and “Leakage from Intersection-Sum with Cardinality”: <https://github.com/google/private-join-and-compute/blob/950c5e4c88d7effe85147beb7856152f7c53394b/README.md>. Inspected December 6, 2026. The four-customer and repeated-query examples in this article are original calculations.

[^bias]: Xiaojie Guo, Ye Han, Zheli Liu, Ding Wang, Yan Jia and Jin Li, “Birds of a Feather Flock Together: How Set Bias Helps to Deanonymize You via Revealed Intersection Sizes,” *31st USENIX Security Symposium*, August 2022, pp. 1487–1504, abstract and stated membership-inference problem: <https://www.usenix.org/conference/usenixsecurity22/presentation/guo>. No experimental results from that paper are reproduced here.

[^code]: Google, *Private Join and Compute*, pinned March 9, 2026 implementation, `PrivateIntersectionSumProtocolClientImpl::ReEncryptSet` and `DecryptSum`: <https://github.com/google/private-join-and-compute/blob/950c5e4c88d7effe85147beb7856152f7c53394b/private_join_and_compute/client_impl.cc>; `PrivateIntersectionSumProtocolServerImpl::ComputeIntersection`: <https://github.com/google/private-join-and-compute/blob/950c5e4c88d7effe85147beb7856152f7c53394b/private_join_and_compute/server_impl.cc>.

[^apsi]: Microsoft, *APSI: C++ library for Asymmetric PSI*, README at commit `3f13fe6843e121da13adc66a250296bc96340cb0` (October 21, 2026), “Introduction,” “Homomorphic Encryption,” “OPRF,” “Trust Model,” and “What a Peer Can Learn”: <https://github.com/microsoft/APSI/blob/3f13fe6843e121da13adc66a250296bc96340cb0/README.md>. Inspected December 6, 2026; references the inspected source state, not an independently tested package installation.

[^repsi]: Andrea Cerulli, Emiliano De Cristofaro and Claudio Soriente, “Nothing Refreshes Like a RePSI: Reactive Private Set Intersection,” *ACNS 2018*, pp. 280–300; full version, §1.1 and §§3–5: <https://discovery.ucl.ac.uk/id/eprint/10046872/1/paper.pdf>; publication record: <https://doi.org/10.1007/978-3-319-93387-0_15>.

[^pics]: Aarushi Goel, Peihan Miao, Phuoc Van Long Pham and Satvinder Singh, “PICS: Private Intersection over Committed (and reusable) Sets,” *35th USENIX Security Symposium*, August 2026, §§1.1–1.2, §4.2 Theorem 1, and “Ethical Considerations”: <https://www.usenix.org/system/files/conference/usenixsecurity26/sec26_prepub_goel.pdf>; conference record: <https://www.usenix.org/conference/usenixsecurity26/presentation/goel>. The paper's sender-side subset allowance is material to the interpretation here.
