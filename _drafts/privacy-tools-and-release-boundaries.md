---
title: "Which Privacy Tool Fits the Data You Need to Release?"
subtitle: "A research organization compares Tink, OpenDP, OpenFHE, MP-SPDZ, Nitro Enclaves and Presidio by the information each workflow must expose."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["privacy-engineering", "data-protection", "privacy-tools"]
excerpt: "A practical comparison of six privacy tools follows encrypted files, public statistics, joint calculations and redacted text through their release boundaries."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A research organization wants to protect four kinds of information: customer support transcripts, a public reliability dashboard, a supplier comparison and confidential inputs processed in the cloud. Its procurement spreadsheet has one column headed “privacy solution.” That column hides the decisions the organization actually needs to make. A system that encrypts a transcript for an authorized analyst and a system that publishes a noisy statistic authorize very different disclosures.

This article develops an illustrative selection exercise, using project documentation checked on 6 December 2026. The six candidates are a practical shortlist across different mechanisms. They are not a market ranking, and the exercise contains no performance measurements. The central question is what information may leave each computation, to whom, and under which assumptions.

## Start with the authorized result

For the support workflow, the intended result is a transcript with sensitive spans removed. For the dashboard, it is a statistical release that limits the influence of an individual contributor. For the supplier comparison, it is a negotiated aggregate over separately held inputs. For cloud processing, it is a result produced by approved code while the host operator remains outside the plaintext boundary.

These requirements produce the following initial mapping. The last column identifies work that still belongs to the application team.

| Intended job | Candidate | Where readable information appears | Decision still required |
| --- | --- | --- | --- |
| Store and exchange protected records | Tink | At authorized encryption and decryption endpoints | Key custody and recipient authorization |
| Publish statistics with a defined privacy loss | OpenDP | At the data curator and in the released statistic | Privacy unit, contribution limits and accounting |
| Evaluate a function over ciphertext | OpenFHE | At input owners and permitted decryptors | Numerical model, output disclosure and active attacks |
| Compute jointly over separate inputs | MP-SPDZ | At input owners and designated output parties | Corruption model, collusion threshold and abort behavior |
| Run approved code away from the parent host | AWS Nitro Enclaves | Inside the enclave and at authorized result recipients | Attestation policy, code review and input freshness |
| Detect and transform sensitive text | Presidio | In the analysis pipeline and its transformed output | Detection errors and identifying context |

The rows are grounded in the primary documentation discussed below. They also reveal possible combinations. The organization can encrypt raw inputs, run a protected calculation, and restrict the eventual release. Choosing several mechanisms only helps when their interfaces preserve the intended boundary.

## Tink: protect the record and its context

Tink provides authenticated encryption with associated data, or AEAD. The plaintext receives confidentiality and integrity protection under the primitive’s security conditions; associated data is authenticated but remains visible. Its envelope-encryption design can wrap a data-encryption key with a key-management service. The documented envelope primitive involves a KMS call for each encryption or decryption.[^tink]

For the organization, a record’s customer and purpose identifiers could be authenticated context, provided the recipient independently knows which context it expects. A copied ciphertext should not become valid for a different customer simply because the application accepted an attacker’s accompanying label. The team also needs an explicit response to revoked access: which keys and cached plaintext remain available to a former analyst?

The selection test therefore includes cross-customer substitution and a key-rotation rehearsal. Encryption is a strong fit for the stored transcript. It does not satisfy a separate requirement that an authorized analyst learn only a summary, because the analyst’s legitimate decryption produces the transcript itself.

## OpenDP: control a statistical release

OpenDP expresses privacy-aware computations through a framework of transformations, measurements and privacy accounting. Its documentation describes a comparatively low-level interface and an independent review process for algorithms and implementations.[^opendp] A project still has to choose the data relationship it intends to protect and construct the computation accordingly.

For the reliability dashboard, the organization proposes protecting one customer’s full contribution during the reporting period. That choice differs from protecting one support ticket: a customer submitting fifty tickets should not accidentally receive the protection intended for a single ticket. The release plan must state how contributions are bounded, how repeated queries consume the agreed budget, and who sees the input before the mechanism runs.

A useful acceptance artifact is a ledger of permitted releases with their accounting parameters. The organization should evaluate whether the resulting uncertainty still supports the dashboard’s decisions. It should not select a privacy parameter merely because another organization used the same number for a different dataset and purpose.

## OpenFHE: specify the arithmetic and decryption interface

OpenFHE implements BFV and BGV for integer arithmetic and CKKS for approximate real-number computation, alongside other capabilities.[^openfhe] These are different numerical contracts. In the supplier exercise, exact bounded counts and an approximate regression score require different choices about encoding, ranges and acceptable error.

The project’s security notes also matter at the output boundary. They discuss the adversarial model, CKKS decryption exposure, and extra packed-slot information that may remain after operations such as `EvalSum`.[^fhe-security] An application cannot infer that every decrypted slot is an authorized statistic merely because its intended sum occupies one slot.

The organization’s pilot should specify exactly which values a decryptor receives, including auxiliary slots and error responses. It should reject a design in which an untrusted evaluator can submit arbitrary ciphertexts to an unrestricted decryption endpoint. This is a protocol-design question as well as a library choice. An encrypted computation can conceal inputs from the evaluator while its permitted outputs still reveal information to a recipient.

## MP-SPDZ: choose the adversary before the protocol

MP-SPDZ supports comparison of multiparty-computation protocols across security models, including passive or active corruption and honest or dishonest majorities. Its documentation explicitly cautions that implementation of those protocols does not mean the framework has undergone the review expected for critical production code.[^mpspdz]

For the supplier comparison, the organization must first decide whether suppliers may deviate from the computation and how many may collude. Those decisions determine which protocol families deserve evaluation. A fast result under a passive-adversary assumption is not evidence that a malicious participant cannot manipulate a different deployment.

The output contract also needs scrutiny. Suppose three suppliers authorize the sum of their defect counts. A coalition that knows two inputs can subtract them from the sum to learn the third. That deduction follows from the chosen result. Cryptographic protection of the computation does not erase it. Likewise, securely calculating with a submitted count does not establish that the supplier measured the count honestly. The pilot needs both an output policy and a separate account of input provenance.

## Nitro Enclaves: identify the code allowed to decrypt

AWS Nitro Enclaves isolates an execution environment from its parent EC2 instance. The documented environment has no external network access or persistent storage, and attestation can support KMS authorization based on enclave measurements.[^nitro] This is a candidate when the organization wants ordinary application logic to handle plaintext inside a constrained execution boundary.

The procurement decision shifts toward the approved image, its dependencies, the attestation policy and the result channel. A measurement identifies a build; it does not establish that the build implements the right disclosure rule. The organization should ask what happens when the parent supplies an old but authentic encrypted input, withholds a record or repeatedly restarts a job. Its result service needs a way to associate the returned calculation with the authorized input manifest and reporting period.

This candidate may reduce the parent operator’s access to plaintext. It also adds reliance on the enclave platform and the approved application. The team must evaluate that trust arrangement explicitly instead of treating an attestation document as a general certificate of correctness.

## Presidio: measure what the detector misses

Presidio provides customizable detection and transformation of sensitive information. Its current FAQ identifies it as an independent community project under Data Privacy Stack, following its origins at Microsoft. The same FAQ warns that automated detection cannot guarantee discovery of every sensitive item.[^presidio]

Consider an invented evaluation set containing 200 labeled sensitive spans. A proposed detector flags 188 spans: 176 correctly and 12 incorrectly. It misses 24 sensitive spans. Its recall is 176 / 200, or 88%; its precision is 176 / 188, approximately 93.62%. These are illustrative arithmetic, not measured Presidio results.

| Evaluation quantity | Illustrative result | Meaning for this test set |
| --- | --- | --- |
| Correctly detected sensitive spans | 176 | Eligible for the configured transformation |
| Missed sensitive spans | 24 | Can remain in the released text |
| Incorrectly flagged spans | 12 | Can remove useful nonsensitive content |
| Recall | 88% | Detection coverage across labeled sensitive spans |
| Precision | 93.62% | Fraction of flagged spans that were sensitive |

Even perfect removal of the labeled spans would not prove that the remaining narrative is anonymous. A rare incident, job description or combination of contextual details may identify a person without matching the detector’s entity labels. The organization should evaluate realistic languages, document formats and uncommon identifiers, then decide which transcripts require review or should never leave the protected system.

## Make the pilot answer a release question

The organization can now replace its single procurement column with a small set of concrete experiments. Tink receives a record-access and key-lifecycle test. OpenDP receives a bounded statistical-release plan. OpenFHE receives a numerical and decryption-interface specification. MP-SPDZ receives a corruption model and agreed output function. Nitro receives an approved-build and input-freshness case. Presidio receives a labeled detection evaluation and contextual review.

For each experiment, the team should pin the software version, preserve the configuration and record both the intended recipient and what that recipient can infer. Latency, memory, communication and operational effort can then be measured for that particular task. Those measurements become comparable only after the required protection is held constant.

The resulting architecture may use several of the candidates. Its justification should remain readable without their brand names: which actor sees the raw input, which actor can change it, which actor learns the result, and why that result is acceptable. That explanation is the durable part of a privacy-tool decision.

[^tink]: Tink maintainers, [*Authenticated Encryption with Associated Data (AEAD)*](https://developers.google.com/tink/aead) and [*Client-side encryption with Tink*](https://developers.google.com/tink/client-side-encryption), documentation checked 6 December 2026. See the AEAD security properties and the KMS envelope-encryption approach.
[^opendp]: OpenDP contributors, [*OpenDP documentation: Welcome*](https://docs.opendp.org/en/stable/) and [*API User Guide*](https://docs.opendp.org/en/stable/api/user-guide/index.html), stable documentation checked 6 December 2026. See the conceptual framework, review process and composition interfaces. The organization and proposed release plan are illustrative.
[^openfhe]: OpenFHE contributors, [*OpenFHE documentation*](https://openfhe-development.readthedocs.io/en/latest/), version 1.6.1, checked 6 December 2026. See the BFV, BGV and CKKS scheme overview.
[^fhe-security]: OpenFHE contributors, [*Security Notes for Homomorphic Encryption*](https://openfhe-development.readthedocs.io/en/latest/sphinx_rsts/intro/security.html), documentation for version 1.6.1, checked 6 December 2026. See the adversarial-model discussion, CKKS notes and `EvalSum`/`EvalInnerProduct` output-slot cautions.
[^mpspdz]: Marcel Keller and MP-SPDZ contributors, [*Getting Started*](https://mp-spdz.readthedocs.io/en/latest/readme.html), documentation checked 6 December 2026, especially “Preface,” “Protocols” and the security-model table. See also Keller, [*MP-SPDZ: A Versatile Framework for Multi-Party Computation*](https://doi.org/10.1145/3372297.3417872), ACM CCS 2020.
[^nitro]: Amazon Web Services, [*What is Nitro Enclaves?*](https://docs.aws.amazon.com/enclaves/latest/user/nitro-enclave.html) and [*Using cryptographic attestation with AWS KMS*](https://docs.aws.amazon.com/enclaves/latest/user/kms.html), documentation checked 6 December 2026. The proposed input-manifest review is this article’s engineering analysis.
[^presidio]: Presidio contributors, [*Frequently Asked Questions*](https://presidio.dataprivacystack.org/faq/), checked 6 December 2026, especially project maintenance, automated-detection limitations and the analyzer/anonymizer components. The 200-span evaluation and its results are invented to explain precision and recall.
