---
title: "A Signed Voice Message Changes the Sunday Shift. Who Authorized It?"
subtitle: "A speech detector, a signed audio file and a shift register give three answers about the same voicemail. Only one records permission to change the schedule."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: development
tags: [deepfake-detection, digital-signatures, media-provenance]
excerpt: "A speech detector, a signed audio file and a shift register give three answers about the same voicemail. Only one records permission to change the schedule."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A water utility gets a voicemail saying that a maintenance window has moved to Sunday. The message sounds like the shift supervisor. Its audio file comes with valid Content Credentials from the utility’s editing software. A neural network flags the same recording for possible synthesis. Which result should the operator trust?

Both results can be right. The utility might have used speech synthesis to produce an accessible version of an announcement and signed the exported file. It might also have signed an accurate recording of last month’s schedule. To change a shift, the operator needs evidence about who authorized *this* instruction and when it takes effect. The voice, the signature and the change record each bear on a different part of that decision.

## Follow the signature to the claim

In version 2.2 of the C2PA specification, a manifest can record assertions about an asset and the actions used to produce it. A signer signs a claim that references assertions. A hard binding uses cryptographic hashes to associate the manifest with the covered parts of the asset. A validator can check that binding and the claim signature, then evaluate the signing credential under its trust policy. Those checks allow an operator to say something fairly precise about a file, such as “the covered audio matches this manifest, signed using a credential our system trusts.”[^spec]

Read what the signer actually attested. A credential issued to an editing service can identify the service that exported a recording. The operator still needs evidence to identify a person speaking in it, determine whether that person had authority over the schedule, and establish when the decision was made. Even a signed assertion about the time of export answers a different question from the time an instruction takes effect. C2PA’s own guidance gives the reciprocal case as well. People can make genuine recordings using equipment or software that supplies no credentials.[^harms]

Absence and failure deserve different entries in an incident record. If an attachment arrives with no discoverable manifest, there is no signature result to report for it. If a manifest is present and its hard binding fails, the submitted file and the signed claim have failed a specific consistency check. A platform might have transformed the file in transit. Preserving the original attachment and asking the source for its original export lets an investigator distinguish more of these cases. Neither observation identifies a speaker.

## What the detector heard

The deepfake track in ASVspoof 2021 posed a narrower, measurable question. Could a system distinguish bona fide speech from synthesized or voice-converted speech, including audio subjected to compression? The organizers evaluated it separately from their speaker-verification tasks. An audio classifier can therefore do well on the deepfake track without identifying anyone in the recording.[^plan]

One entrant, T23, combined three neural networks. Its components processed time-frequency representations and a learned representation of the waveform. The system combined their output scores. In the organizers’ analysis, T23 achieved an equal error rate of **0.24% on the progress set and 15.64% on the final evaluation set**. Both values belong to the 2021 challenge and each summarizes performance on its own partition. The change matters to a utility receiving voice notes from equipment and transmission channels absent from its local evaluation.[^results]

At an equal-error operating point, the proportion of synthetic clips accepted as bona fide is approximately equal to the proportion of bona fide clips rejected as synthetic. Each proportion has its own denominator. A deployed help desk typically sets a threshold in advance. It may care much more about incorrectly accepting an instruction than about the cost of a callback. The benchmark’s equal error rate supplies neither the probability that Sunday’s message is synthetic nor the historical rate at which the utility changes its schedule.

## Four recordings on one desk

Consider a small, invented acceptance test. All four messages say the maintenance window has moved. A “flag” means the score crosses a review threshold fixed before the test. The authorized change register is maintained by the operations team. A matching entry confirms the change identifier, destination shift and effective date through a separate authenticated channel.

| Recording | Credential check | Detector | Matching change entry |
| --- | --- | --- | --- |
| A. Accessible announcement generated by the utility | Valid export signature | Flag | Yes |
| B. Unmodified human recording announcing last month’s shift | Valid export signature | Clear | No |
| C. Current human recording sent by a basic recorder | No manifest found | Clear | Yes |
| D. Unapproved synthetic message | No manifest found | Flag | No |

In these four cases the detector identifies both synthetic recordings. Following every message with a valid export signature would accept A and B. The shift would change once without an applicable record, and the legitimate request in C would be missed. Requiring a valid signature *and* a clear detector score would accept B alone. That stricter rule selects the one signed recording whose instruction is out of date. Counting this table is a test of the decision rule on four chosen cases. Estimating how often the rule would fail at an actual utility would require a representative sample.

The register gives the operator an immediate way to decide the scheduling question. The model score and manifest still have investigative value. For A, a signed record of synthesis could explain the model’s finding. For B, comparing the dates could settle how a genuine file caused confusion. For D, the absence of a matching change is sufficient to hold the instruction while the origin of the recording is investigated. The incident record can preserve all three results, the detector version and the policy used to validate credentials. A later reviewer can then tell whether the failure involved the sound, the file’s history or the authority to change a shift.

[^spec]: Coalition for Content Provenance and Authenticity, [C2PA Technical Specification, version 2.2](https://spec.c2pa.org/specifications/specifications/2.2/specs/C2PA_Specification), especially “Hard binding,” “Signing a Claim,” “Trust Model” and the validation procedure. The utility and its operating policy are illustrative.
[^harms]: C2PA, [Harms Modelling, version 2.2](https://spec.c2pa.org/specifications/specifications/2.2/security/Harms_Modelling.html), §6.2, on interpreting validated manifests and the absence of Content Credentials.
[^plan]: ASVspoof organizers, [ASVspoof 2021 Evaluation Plan](https://www.asvspoof.org/asvspoof2021/asvspoof2021_evaluation_plan.pdf), “Speech deepfake (DF) task” and the evaluation metrics.
[^results]: Xuechen Liu et al., [ASVspoof 2021: Towards Spoofed and Deepfake Speech Detection in the Wild](https://arxiv.org/pdf/2210.02437), IEEE/ACM Transactions on Audio, Speech, and Language Processing, 2023, Figure 11 and Table XVI, team T23. The four-recording acceptance test is independent of the challenge data.
