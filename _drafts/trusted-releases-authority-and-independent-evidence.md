---
title: "Who Is Allowed to Turn a Reviewed Change into a Trusted Release?"
subtitle: "A software release case separates source approval, build provenance, reproducibility and distribution authority, then follows an unauthorized artifact through the gaps."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["trust-architecture", "software-supply-chain", "provenance", "release-governance"]
excerpt: "A software release case separates source approval, build provenance, reproducibility and distribution authority, then follows an unauthorized artifact through the gaps."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A research network distributes a data-collection agent to partner universities. Reviewers approve a source change, the build service produces a signed attestation, and a package appears in the stable channel. Those events look reassuring individually. They establish a trusted release only if the organization has defined and enforced the relationships between them.

Consider an illustrative release in which the approved source revision is *C*, the approved build recipe is *W*, and the recognized builder is *B*. A contributor can request experimental builds but cannot approve a production release. A separate publishing credential can upload packages. The case asks what happens when those powers are combined incorrectly. It is an original architectural exercise, not an account of an incident or a measured deployment.

## Identify who may make each claim

The network needs several decisions: which changes reflect its intent, which transformations are permitted, which artifact may be distributed, and which evidence a university accepts. A single “trusted” flag loses these distinctions.

SLSA version 1.2 separates Source and Build tracks. Its Source requirements describe how organizations establish the process for revisions and how source-control systems enforce and attest to that process. A source revision is a specific snapshot; a named reference can move. Review evidence therefore needs an exact revision and the applicable policy, rather than an informal claim that somebody reviewed “main.”[^source]

The following responsibilities are proposed for the network. They are policy choices for the case, not a claim that this table automatically satisfies a certification level.

| Responsibility | Authority needed | Evidence and boundary |
| --- | --- | --- |
| Authors and reviewers | Propose changes and record substantive approval | Approval identifies revision and review scope; authors cannot manufacture another reviewer’s approval |
| Source-control administrators | Maintain repository access and protection rules | Privileged changes are attributable and reviewed separately |
| Builder operators | Execute approved recipes in isolated environments | Build jobs cannot rewrite the builder’s control-plane records |
| Provenance issuer | Attest to observed build inputs and outputs | Attestation binds output digest to builder and build description |
| Registry operator | Store and serve artifacts and metadata | Upload permission alone cannot authorize a stable release |
| Release custodians | Authorize specific artifacts for a channel | Authorization binds digest, channel and policy version |
| Consumer administrators | Configure and enforce acceptance policy | Verifier trusts designated authorities, not every available signature |
| Recovery custodians | Replace compromised authorities and withdraw releases | Recovery follows a separately protected, documented procedure |

Separation must survive administration. Different service accounts provide little independence if one unrestricted administrator can replace all their keys and erase their records. The network should examine who can change these assignments, who receives notice, and which evidence remains outside that person’s control.

## Trace a release that is signed but unauthorized

Assume the builder is honest. Its service intentionally supports experimental work, including unreviewed revision *D*. The publishing credential is compromised. The attacker can request an experimental build and upload its result, but cannot change the source approval for *C*.

An auditable failure trace is:

1. The review record approves *C* under policy 7. It does not approve *D*.
2. Builder *B* runs recipe *W* on *D*, producing artifact *Z*. Its authentic provenance correctly identifies *D* and the digest of *Z*.
3. The compromised publisher places *Z* under the stable release label.
4. A consumer checks the provenance signature and artifact digest, then accepts *Z*. It never compares the source revision or channel authorization with the release policy.

No signature was forged. The failed relationship is between a permitted build and an authorized release. SLSA’s verification guidance recommends checking expectations about the builder, source and build parameters in addition to an attestation’s signature and its relationship to the artifact.[^verify]

For this case, the consumer’s acceptance decision should reject *Z* because its source is *D*. It should also require release authorization for the exact artifact digest and channel. A registry label such as `stable` is a locator that an operator can change; it is not independently sufficient authorization.

The review record must cover build-affecting changes too. Approving application files while ignoring a modified recipe, dependency selection or packaging instruction can authorize a different transformation than reviewers intended. This is a question about the scope of approval, not something a signature algorithm can decide.

## Protect the witness from the work it observes

A build job often executes instructions contributed by the project. Giving those instructions unrestricted access to the provenance-signing credential would let the job write its own account of what happened. SLSA Build L3 requires the authentication secret to remain inaccessible to user-defined build steps and requires provenance fields to be generated or verified in the trusted control plane, subject to specified exceptions. It also requires isolation between builds.[^builder]

For the network, the builder and provenance issuer may be parts of one service. They need a meaningful boundary between the project’s executable build instructions and the service’s evidence-generation authority. Merely moving a signing command to the final line of the same privileged script does not create that boundary.

The original in-toto research offers a complementary model: an owner specifies authorized steps and actors in a layout, and actors provide signed records of their inputs and outputs. Verification checks the authorized steps and artifact relationships against that layout.[^intoto]

Applied to this case, such a policy can express the expected flow from approved source through building and packaging. It still depends on the owner choosing appropriate rules and on the relevant actors telling the truth. A perfectly verified execution of an inadequate release policy remains inadequate.

## Ask for independent evidence when the builder may lie

Now strengthen the attacker: the builder’s trusted control plane is compromised. It can issue authentic-looking provenance claiming that an altered artifact came from *C*. The previous check against *D* cannot resolve this new scenario, because the evidence itself may be false.

Reproducible Builds defines reproducibility relative to specified source, build instructions and relevant environment: another party must be able to reconstruct identical specified artifacts. Dependencies, configuration and other environment inputs belong in that definition.[^rebuild]

The network can require an independently administered rebuilder to reconstruct the release and compare artifact digests. A mismatch blocks promotion and triggers investigation. The comparison must cover the deployed object or a precisely defined intermediate object; adding packaging or signatures afterward creates another transformation that needs evidence.

Agreement strengthens the case that the artifact corresponds to the shared inputs. It does not establish that those inputs are benign. Two builders can reproduce the same vulnerable source or share a compromised toolchain. Conversely, a mismatch might result from timestamps or an incompletely specified environment. The result needs investigation rather than an automatic accusation of malicious activity.

Independence is an organizational claim as well as a technical one. Two jobs running under the same administrator and image supply may share the failure being investigated. The release record should state which controls and dependencies the second build actually separates.

## Make distribution and recovery explicit

The Update Framework addresses another part of the architecture: authenticated update metadata and resistance to attacks on its distribution. Specification 1.0.37, dated 8 October 2026, separates root, targets, snapshot and timestamp responsibilities. Root metadata assigns keys and signature thresholds; target metadata identifies authorized files; version and expiry checks constrain rollback and stale metadata under the protocol’s assumptions. Clients first need an authentic trusted-root copy delivered through a separate, trusted bootstrap process; subsequent root rotation starts from that initial authority.[^tuf]

For the network, adopting a protected update mechanism does not remove the need to decide who may authorize targets. That authority should receive a specific artifact and verification record. A registry operator may distribute those objects without receiving the authority to substitute another release.

Recovery also has limits. Revoking a compromised publishing credential does not undo a package already executed by a university. Clients that remain offline cannot instantly learn a new policy. Custodians need to identify affected versions, communicate the remedy, and distinguish replacing credentials from restoring potentially compromised machines. A freshness failure should produce a defined operational response rather than an improvised instruction to disable verification.

## Govern the exception before the emergency

Suppose an urgent release is needed while the independent rebuilder is unavailable. The network should have already decided whether an exception is permitted, who can grant it, and which recipients may accept it. Otherwise, operational pressure will silently rewrite the ordinary acceptance rule.

One illustrative policy requires two distinct release custodians to approve a temporary exception. The record names the artifact digest, omitted check, justification, expiry and follow-up owner. Repeated approval by the same identity counts once. This is a governance design choice, not a mathematical guarantee that two people make a good decision.

The exception should be visible to consumer policy and should leave the ordinary verification record intact. Afterward, the owners review whether the omitted evidence was obtained and whether the exception needs to change future procedures. Calling an exception a normal success would erase information needed by later investigators.

A useful release record connects the approved revision, recipe, builder, output digest, independent checks and distribution authorization. It also identifies who may alter that policy. Cryptography makes some of those statements verifiable; accountable people and institutions determine which statements are sufficient to entrust the software with a real system.

[^source]: SLSA, *Source: Requirements for producing source*, approved specification version 1.2, consulted 6 December 2026; “Objective,” “Definitions,” “Source Roles” and “Requirements.” [https://slsa.dev/spec/v1.2/source-requirements](https://slsa.dev/spec/v1.2/source-requirements).
[^verify]: SLSA, *Build: Verifying artifacts*, approved specification version 1.2, consulted 6 December 2026; “Step 1: Check SLSA Build level,” “Step 2: Check expectations” and “Architecture options.” [https://slsa.dev/spec/v1.2/verifying-artifacts](https://slsa.dev/spec/v1.2/verifying-artifacts).
[^builder]: SLSA, *Build: Requirements for producing artifacts*, approved specification version 1.2, consulted 6 December 2026; “Provenance is Unforgeable” and “Isolation strength.” [https://slsa.dev/spec/v1.2/build-requirements](https://slsa.dev/spec/v1.2/build-requirements).
[^intoto]: Santiago Torres-Arias, Hammad Afzali, Trishank Karthik Kuppusamy, Reza Curtmola and Justin Cappos, “in-toto: Providing farm-to-table guarantees for bits and bytes,” *28th USENIX Security Symposium*, August 2019, §§3–4, particularly roles, layouts, link metadata and verification. [https://www.usenix.org/system/files/sec19-torres-arias.pdf](https://www.usenix.org/system/files/sec19-torres-arias.pdf).
[^rebuild]: Reproducible Builds, *Definitions*, “When is a build reproducible?” and “Explanations,” official documentation consulted 6 December 2026. [https://reproducible-builds.org/docs/definition/](https://reproducible-builds.org/docs/definition/).
[^tuf]: The Update Framework, *The Update Framework Specification*, version 1.0.37, last modified 8 October 2026, §§2.1, 4.3–4.6, 5 and 6.1; roles, metadata, client verification and key migration. Version and status checked 6 December 2026. [https://theupdateframework.github.io/specification/latest/index.html](https://theupdateframework.github.io/specification/latest/index.html).
