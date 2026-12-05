---
title: "Can a Threshold Signature Tell You Who Approved a Release?"
subtitle: "Two maintainers sign one release. Comparing FROST with The Update Framework shows what the signature reveals about their identities and what an auditor must find elsewhere."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [threshold-signatures, secret-sharing, frost]
excerpt: "Two maintainers sign one release. Comparing FROST with The Update Framework shows what the signature reveals about their identities and what an auditor must find elsewhere."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

An update arrives with a release manifest and a valid 64-byte signature. The project says any two of its three maintainers can authorize a release. A week later, someone asks which two approved this one. The person who downloaded the update still has the exact manifest, the signature and the project's public key. Those are enough to check the signature again. With a threshold scheme called FROST, the same three items leave the question of names open.[^verify]

That gap can be a design objective. A wallet owner may want outsiders to learn as little as possible about how custody is organized. A software project may promise its users a public record of individual approvals. Both can use the words *two of three*. To understand what each has promised, follow the evidence from the moment the keys are created to the moment somebody checks a release.

## Two ways to approve the same update

The Update Framework (TUF) gives a concrete example of a rule a client can enforce directly. Its signed metadata carries a list of signatures, each paired with a key identifier. Imagine a project's trusted root metadata assigns the targets role to keys A, B and C with a threshold of two. The client can accept the signature threshold on new targets metadata when it verifies signatures from A and C. A second signature from A earns no extra vote. The repository may have other checks, including version, expiry and snapshot consistency, which still apply.[^tuf]

Now give that role a single Ed25519 public key and set its TUF threshold to one. Behind the scenes, arrange for the private signing authority for that key to be divided among the three maintainers. When two successfully run the Ed25519-compatible FROST protocol, the update carries one ordinary Ed25519 signature. The TUF client is entitled to count exactly one authorized key. The rule about two maintainers is enforced upstream, where that key's signing power is held. Configuring the client to require two distinct keys would reject this single signature, however many people participated.[^format]

These are two legitimate readings of a *multisignature* policy, a term worth unpacking whenever it appears in a charter. In the first arrangement, a reader can identify two public keys from the archived update. Mapping those keys to people still depends on a trustworthy roster. In the second, even a perfectly maintained roster listing all three share holders cannot tell a reader which pair signed on Tuesday. The project's choice changes the evidence that will survive the release.

## How different pairs speak for one key

FROST uses an idea from Adi Shamir's work on secret sharing. A polynomial has a secret value at zero. Each participant receives its value at a different, public, nonzero position. A straight line gives a two-person threshold because any two of its points determine the line. The actual calculations take place in a finite field, where addition and multiplication wrap around a fixed prime.[^shamir]

Take a deliberately tiny field with prime 17. Choose the line `f(x) = 6 + 5x` and reduce each result modulo 17. The secret value at zero is 6. Participant 1 gets 11, participant 2 gets 16, and participant 3 gets 4, because 21 has remainder 4. Participant 1's value alone is also consistent with the line `9 + 2x`, which has a different secret at zero. A second point distinguishes those possibilities.

For participants 1 and 2, twice the first value minus the second gives the intercept. In numbers, `2 × 11 − 16 = 6`. For participants 2 and 3, three times the first value minus twice the second gives `3 × 16 − 2 × 4 = 40`, again 6 modulo 17. The weights change because the points sit at different positions. Each calculation cancels the slope while leaving one copy of the intercept. Try the remaining pair with weights 10 and 8. Their sum is 1 modulo 17 and their weighted positions add to 34, which is zero in this field. The resulting `10 × 11 + 8 × 4` gives the same remainder.

The arithmetic explains how different pairs can contribute to one public key. During a real signing session each participant applies a weight to its own secret contribution and mixes in fresh, private randomness. The coordinator receives signature shares. The public release can be signed without anyone collecting the long-lived private shares in one place. The field of 17 is for pencil-and-paper interpolation only.[^rounds]

## Run the verifier with the names removed

The original FROST paper by Chelsea Komlo and Ian Goldberg studied how to keep interactive signing efficient. RFC 9591 specifies the two-round protocol. First, each selected signer sends commitments to fresh secret values. Then the coordinator sends the message and the list of participating signers' commitments. Each signer calculates its signature share for that particular set and message. The coordinator combines the shares into a signature containing a group commitment and a response. The signing messages contain participant identifiers. The final signature has no field for them.[^paper][^rounds]

The RFC supplies an unusually good test of the difference. Appendix E.1 names participants 1 and 3 out of a possible three. Their test message is the four bytes spelling `test`. Copy the appendix's group public key, the message and its final 64-byte signature into an ordinary Ed25519 verifier. Verification succeeds. Change only the first byte so the message reads `Test` and the verifier rejects it. Both outcomes can be reproduced without giving the verifier the list of participants, the threshold or even the name FROST. The appendix tells us who participated in the example. An archived signature on its own offers fewer facts.[^vector]

Keeping the arrangement private can matter to wallet design. The draft Zcash ZIP 312, for example, calls for threshold signatures that verify under the existing Sapling or Orchard spend-authorization rules. It also specifies a variant that accommodates Zcash's public-key re-randomization. The draft illustrates how a wallet could change who must cooperate to spend while preserving what validators need to check. Its status and scope matter when reading it as evidence about a particular wallet.[^zcash]

## What an independent reviewer can establish

Start with the key ceremony. RFC 9591 describes an optional trusted dealer who initially knows the group secret, distributes shares and is trusted to delete the secret. A retained copy could authorize a message under the very same public key. Distributed key generation offers a different setup in which participants can establish shares without one dealer handling the complete secret. A release reviewer who receives a signature years later needs separate records to evaluate which setup took place, who controlled each share and how backups were held.[^setup]

Then consider the Friday when a maintainer is away. Two available, cooperative signers can sign in the three-person example. If a selected signer drops out after the first round, a new pair must work with commitments appropriate to its own session. The ability to choose a different pair does not itself guarantee that a coordinator will finish any particular session on time. The authors of ROAST studied that separate availability problem and developed a wrapper that schedules threshold signing sessions under explicit network and participant assumptions.[^roast]

Return to the question about Tuesday's release. A project promising named approval can ask each maintainer to attest separately to the digest of the precise release manifest, the role being exercised and the decision. It can retain those attestations with the roster valid on that date. These would be additional records, whose signatures and connection to the release a reviewer could check. A wallet promising private joint custody might deliberately keep that material out of public view. In either case, a successful group signature answers a valuable, narrower question. The release bytes match an authorization under the expected key. The story of who exercised that authority depends on what the institution chose to record.

[^verify]: [RFC 9591, sections 5 and 6.1](https://www.rfc-editor.org/rfc/rfc9591.html#section-5) describes verifying a group signature under one public key and identifies the Ed25519-compatible suite. [RFC 8032, section 5.1.7](https://www.rfc-editor.org/rfc/rfc8032.html#section-5.1.7) gives the Ed25519 verification inputs and signature length.
[^tuf]: [The Update Framework specification, section 5.6](https://theupdateframework.github.io/specification/latest/#update-targets) specifies the client's top-level targets checks, including how distinct verified keys count.
[^format]: [The Update Framework specification, section 4.2](https://theupdateframework.github.io/specification/latest/#file-formats-general-principles) describes signed metadata objects and their key identifiers. [RFC 9591, section 6.1](https://www.rfc-editor.org/rfc/rfc9591.html#section-6.1) specifies the compatible FROST suite.
[^shamir]: Adi Shamir, [*How to Share a Secret*](https://dspace.mit.edu/entities/publication/91c51bfc-5678-409c-80c5-44ce8fcdbadf), MIT Laboratory for Computer Science, 1979. [RFC 9591, appendix C.1](https://www.rfc-editor.org/rfc/rfc9591.html#appendix-C.1) gives the sharing and interpolation procedure.
[^rounds]: [RFC 9591, section 5](https://www.rfc-editor.org/rfc/rfc9591.html#section-5) describes the two rounds, signer identifiers, commitment lists and signature aggregation.
[^paper]: Chelsea Komlo and Ian Goldberg, [*FROST: Flexible Round-Optimized Schnorr Threshold Signatures*](https://eprint.iacr.org/2020/852), SAC 2020.
[^vector]: [RFC 9591, appendix E.1](https://www.rfc-editor.org/rfc/rfc9591.html#appendix-E.1) contains the participant list, public key, message and signature for the Ed25519 test vector. The four input bytes are hexadecimal `74 65 73 74`.
[^zcash]: [Zcash Improvement Proposal 312](https://zips.z.cash/zip-0312), a draft wallet specification, gives the rationale, compatibility requirements and threat model for re-randomized FROST.
[^setup]: [RFC 9591, appendix C](https://www.rfc-editor.org/rfc/rfc9591.html#appendix-C) specifies the optional dealer construction. [The FROST paper](https://eprint.iacr.org/2020/852) describes distributed setup.
[^roast]: Tim Ruffing and colleagues, [*ROAST: Robust Asynchronous Schnorr Threshold Signatures*](https://eprint.iacr.org/2022/550), ACM CCS 2022. [RFC 9591, section 7](https://www.rfc-editor.org/rfc/rfc9591.html#section-7) distinguishes FROST's signing security from robust completion.
