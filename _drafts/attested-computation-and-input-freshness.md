---
title: "When an Attested Program Decrypts the Wrong Version"
subtitle: "A factory consortium uses Nitro Enclaves to separate approved code, protected key delivery and the freshness of an encrypted input batch."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["confidential-computing", "remote-attestation", "input-freshness"]
excerpt: "A factory consortium traces attested KMS key delivery and a replayed input batch to explain what enclave measurements establish and what applications must verify."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Three factories want a shared defect count without exposing their individual reports to the operator of a cloud host. They approve an aggregation program, encrypt their reports and arrange for a protected execution environment to decrypt them. The first demonstration returns the right sum. The more revealing demonstration gives the same approved program yesterday’s encrypted reports.

This is an illustrative architecture review using AWS Nitro Enclaves and KMS documentation checked on 6 December 2026. It is not a deployed system or an AWS integration benchmark. The case separates three questions: which program receives a key, where that key becomes readable, and whether the program is processing the inputs authorized for this job.

## A measurement is evidence for a decision

The IETF’s RATS architecture distinguishes an attester that produces evidence, a verifier that evaluates it, and a relying party that makes a decision using the result. Appraisal policy determines what evidence is acceptable. Its freshness discussion also distinguishes recent evidence from an indefinitely valid claim about a system’s state.[^rats]

For the factories, that distinction makes the approval process concrete. Someone must decide which executable image may receive the decryption key. The evidence can identify that image. It does not independently establish that the executable calculates the intended statistic, handles malformed input safely or releases only the permitted output. Those claims require analysis of the application and its surrounding protocol.

Nitro Enclaves creates an isolated virtual machine with its own assigned compute and memory resources. The documented environment has no persistent storage, external networking or interactive login. Communication passes through local sockets to the parent instance, whose processes cannot directly access enclave memory under the platform’s isolation design.[^boundary]

The parent can therefore relay encrypted reports and encrypted key material without needing their plaintext. It remains in the delivery path. The factories should expect a hostile parent to delay requests, omit reports or terminate work. The proposal offers no guarantee that such a host will complete a job.

## Follow the data key into the enclave

In the proposed workflow, each factory encrypts its report locally using authenticated encryption and a data-encryption key. The stored package contains the encrypted report and the data key wrapped under a KMS key. This follows the envelope-encryption pattern in the Nitro KMS documentation.[^flow] Factories must authenticate the report context and keep cleartext out of the enclave image itself.

The approved enclave program generates a recipient key pair and retains the private key inside the enclave. It requests an attestation document carrying the public key. Nitro’s document format includes measured platform configuration registers, a timestamp and optional fields for a public key, user data and a nonce. The signed evidence is rooted in the Nitro attestation PKI.[^document]

The enclave’s KMS request travels through the parent. It includes the wrapped data key and the attestation document in `Recipient`. For an authorized `Decrypt` operation, KMS returns `CiphertextForRecipient`: the recovered data key encrypted to the attested recipient public key. The API specifies `RSAES_OAEP_SHA_256` as the supported recipient encryption algorithm, with the `Plaintext` response field null or empty when the recipient path is used.[^decrypt]

The enclave can use its retained private key to recover the data key and decrypt the report. This trace matters because an ordinary plaintext KMS response would give the relay a different opportunity to observe the key. An attested request is useful only when the permitted response is bound to the intended recipient and the approved code keeps the corresponding private material inside the protected boundary.

For a custom verifier, parsing a signed object is only the beginning. AWS documents certificate-chain and signature validation. It also leaves optional-field semantics to the agreed protocol.[^document] A factory must not assume that placing a job identifier in an arbitrary field causes KMS to enforce that application-specific meaning.

## Decide what the authorization policy accepts

Nitro’s measurement scheme distinguishes the enclave image, kernel and application components, parent-role and instance information, and the signing certificate. PCR0 identifies image contents; PCR8 identifies the image-signing certificate. A policy using the signer can intentionally admit multiple images signed by that authority. Debug mode and console attachment produce zero-valued PCR measurements.[^measurements]

For this case, assume the factories pin the approved image measurement and restrict the caller role. An alternate policy accepting a signing certificate could make upgrades easier, but it would transfer more discretion to whoever controls the signing process. The factories should record which of those approval scopes they chose.

KMS attestation condition keys constrain authorization for requests containing the required evidence. The surrounding permissions still matter: another policy or grant can create a separate decryption path, subject to applicable explicit denies. AWS’s guidance explicitly calls attention to the default key policy’s permission structure.[^policy] Adding one restrictive allow statement does not establish that every possible caller must satisfy it.

The following table is an application review model, not an observed AWS test. “Eligible” assumes the request also meets all other KMS authorization and API requirements.

| Request or input | Image-pinned key-release decision | Further application decision |
| --- | --- | --- |
| Approved image, expected input manifest | Eligible | Validate reports and permitted output |
| Modified image with another measurement | Fails the image condition | No report processing |
| Debug image with zero PCR values | Fails the expected production measurement | No report processing |
| Approved image, authentic old input batch | Can remain eligible | Reject the wrong manifest or version |
| Request without attestation | Fails the attestation-conditioned permission | Ensure no separate permission bypasses it |

The fourth row is the core of the case. Image approval and input freshness are different predicates.

## An authentic old batch produces a wrong current answer

Suppose the consortium has authorized reporting batch 12. Its three factory counts are 5, 8 and 4. The intended sum is 17. Batch 11 contains counts of 5, 3 and 4, producing 12. Both batches were legitimately encrypted, and both sets of authentication tags remain valid.

The parent supplies batch 11 to a newly started enclave running the approved image. The enclave obtains fresh attestation, receives the necessary keys through the protected path, verifies the report authentication tags and computes 12. Nothing in this trace requires forged ciphertext or a modified executable. The error is that the application accepted the wrong authorized dataset for the current request.

| Batch | Factory A | Factory B | Factory C | Sum |
| --- | --- | --- | --- | --- |
| 11, previously authorized | 5 | 3 | 4 | 12 |
| 12, requested now | 5 | 8 | 4 | 17 |

A timestamp in recent attestation does not resolve the ambiguity. It concerns the attestation evidence, while the reports can be older. Authenticating a report’s version also does not suffice if the program has no independent expectation of the version it should accept. It can faithfully authenticate the integer 11 and still answer a request for batch 12 incorrectly.

For this proposed application, the job authorization therefore needs to identify the expected input manifest, reporting version and output recipient. The enclave must authenticate that authorization and bind its result to it. The manifest needs to commit to the required report set, including factory identities, so that substituting or omitting a report changes the expected input.

These are design requirements rather than a new proven protocol. Their implementation needs a trusted way to obtain the current authorization and to resolve retries. If a restart loses all local state, the application cannot rely on a remembered version number that existed only in enclave memory. A separate authority or durable service may need to track which job is current and which results have been accepted. That service becomes part of the system’s trust analysis.

## The result can disclose what the host never saw

Assume the corrected application returns the authorized total of 17 only to the consortium. Factory A knows its own count, 5; factory B knows its own count, 8. If they share their information, they can calculate factory C’s count as 17 − 5 − 8 = 4. The computation can execute exactly as designed while the chosen result enables that deduction.

The factories must consequently agree whether this disclosure is acceptable. A different release policy could require a larger cohort, restrict repeated comparisons or introduce a separately analyzed statistical privacy mechanism. Enclave isolation does not select that policy. A minimum cohort by itself would also need analysis of overlapping queries and participant knowledge.

The approved program should make the result contract visible: accepted manifest, algorithm version, intended recipient and permitted statistic. Its error handling deserves the same attention. Returning an entire rejected record in a diagnostic message would create a plaintext channel outside the carefully traced key-delivery path.

## What the demonstration should establish

The consortium’s next demonstration should exercise distinct claims. A modified image should fail the chosen measurement policy. An approved image should recover key material only through its recipient key. An authentic old input should fail the current job authorization. A retry should preserve the result’s association with the same manifest. The published output should match the agreed disclosure policy.

This article verifies only the worked sums and the logical distinction between those acceptance conditions. It does not test a deployed KMS policy, establish resistance to platform vulnerabilities or certify the application code. Those require the actual configuration, software and evaluation evidence.

The useful security statement is nevertheless precise: approved code receives protected key material under a defined authorization policy, then separately validates the dataset and the release it is authorized to process. Each clause has a different failure case. Keeping them distinct gives the factories a way to investigate an incorrect answer without assuming that a valid attestation settled every question.

[^rats]: Henk Birkholz et al., [RFC 9334, *Remote ATtestation procedureS (RATS) Architecture*](https://www.rfc-editor.org/rfc/rfc9334.html), January 2023, §§3–4, 8.5 and 10. This is an informational architecture, not a specification of the factory application.
[^boundary]: Amazon Web Services, [*What is Nitro Enclaves?*](https://docs.aws.amazon.com/enclaves/latest/user/nitro-enclave.html), documentation checked 6 December 2026. See the opening description of isolation, local-socket connectivity, storage and networking constraints.
[^flow]: Amazon Web Services, [*Using cryptographic attestation with AWS KMS*](https://docs.aws.amazon.com/enclaves/latest/user/kms.html), checked 6 December 2026, especially the encrypted-data preparation and decryption flow. Factory reports, their authenticated context and the job authorization are illustrative application choices.
[^document]: Amazon Web Services, [*Verifying the root of trust*](https://docs.aws.amazon.com/enclaves/latest/user/verify-root.html), checked 6 December 2026, “The attestation document,” optional protocol fields and “Attestation document validation.” This page addresses custom validation for third-party key-management services.
[^decrypt]: Amazon Web Services, [*AWS KMS API Reference: Decrypt*](https://docs.aws.amazon.com/kms/latest/APIReference/API_Decrypt.html), checked 6 December 2026, `Recipient`, `CiphertextForRecipient` and `Plaintext`. The recipient wrapping algorithm is distinct from the algorithm that encrypted the original data or KMS ciphertext blob.
[^measurements]: Amazon Web Services, [*Cryptographic attestation*](https://docs.aws.amazon.com/enclaves/latest/user/set-up-attestation.html), checked 6 December 2026, the PCR table and the warning about `--debug-mode` and `--attach-console`.
[^policy]: Amazon Web Services, [*AWS KMS condition keys for attested platforms*](https://docs.aws.amazon.com/kms/latest/developerguide/conditions-attestation.html), [*Condition keys for Nitro Enclaves and Nitro Sandboxes*](https://docs.aws.amazon.com/kms/latest/developerguide/conditions-nitro-enclave.html) and [*Grants in AWS KMS*](https://docs.aws.amazon.com/kms/latest/developerguide/grants.html), checked 6 December 2026. These cover default-key-policy permissions, `ImageSha384`/PCR conditions and grants considered alongside policies. The acceptance table and rollback scenario are this article’s original engineering analysis.
