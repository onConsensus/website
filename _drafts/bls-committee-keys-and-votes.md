---
title: "When Can Three BLS Votes Come from Two Keys?"
subtitle: "An archive committee tests aggregate signatures, proof of possession and the enrollment rules that turn public keys into voting authority."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["bls-signatures", "aggregate-signatures", "committee-identity"]
excerpt: "An archive committee tests aggregate signatures, proof of possession and the enrollment rules that turn public keys into voting authority."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Four independent archives maintain a shared catalog of preserved scientific datasets. Their proposed rule accepts a catalog checkpoint after three archives approve it. Each archive has a signing key. A coordinator collects their votes, combines the signatures and distributes a compact certificate with the checkpoint.

BLS aggregate signatures fit this bandwidth problem. But during an enrollment rehearsal, the East and West archives discover that a provisioning image copied the same key into both installations. Each installation produces valid signatures. Each public key has a valid proof of possession. A certificate naming North, East and West still passes its cryptographic equation.

This is a constructed case study. It asks what the committee must establish before interpreting a successful verification as three independent approvals. The answer starts with the inputs to aggregation and reaches back to the registry that assigned those inputs their authority.

## What the aggregate equation preserves

Boneh, Lynn and Shacham developed BLS signatures using bilinear pairings. In additive notation, let *P* generate the public-key group, let *x* be a private scalar and let *H(m)* map a message into the signature group. The public key is *X = xP*. The signature is *σ = xH(m)*. A pairing checks the relation `e(σ, P) = e(H(m), X)`. The two curve groups have the same prime order, while the pairing produces an element of a third group. Security requires appropriate computational Diffie–Hellman assumptions and unpredictable private keys. The original analysis models the hash as a random oracle.[^bls]

Adding signature points produces an aggregate. For a common message, the corresponding public points also add. If three members sign, the signature becomes `(x₁ + x₂ + x₃)H(m)` and the public key becomes `(x₁ + x₂ + x₃)P`. Bilinearity explains why the resulting equation agrees. For different messages, verification instead combines the appropriate pairing term for each message and public key. Boneh, Gentry, Lynn and Shacham formalized aggregate signatures and their security conditions.[^aggregate]

The archives should notice what these calculations retain. They preserve the contribution of every listed key, including repeated contributions. The group operation has no concept of a legal organization, an independently administered machine or a committee seat. Those concepts enter through the verifier’s supplied list.

This also explains the certificate’s remaining metadata. A recipient needs the message and the public keys to which it applies. A bitmap can identify positions in a previously authenticated roster. The compact signature cannot replace that roster. A recipient who interprets the same bitmap against a different ordering would be testing a different authorization claim.

## Choose the registration assumption with the scheme

This article pins `draft-irtf-cfrg-bls-signature-07`, published on 6 July 2026, as work in progress. Its three schemes address rogue public keys differently.[^draft]

| Scheme in revision 07 | Requirement relevant to the archive vote |
| --- | --- |
| Basic | Aggregate verification requires distinct input messages |
| Message augmentation | Each signer hashes its encoded public key together with the message |
| Proof of possession | Every key must have a successfully verified proof before the signature APIs use it |

Basic aggregation rejects repeated checkpoint messages. `FastAggregateVerify` handles a common message when the caller has verified every key’s possession proof. `KeyValidate` checks decoding, subgroup membership and a non-identity key.[^draft]

A rogue-key problem arises when someone chooses a public point in relation to another participant’s key so that an aggregate equation can be satisfied without the intended cooperation. Passing a curve-membership check alone does not establish control of the associated private scalar. Ristenpart and Yilek studied how registration proofs can secure multiparty signature schemes, and why the proof’s construction matters.[^registration]

For the archives, that research rules out treating “we received a public key” as completed enrollment. They need the selected scheme’s actual registration procedure. They also need a record tying the resulting key to the archive authorized to use it.

## Run the duplicated-key rehearsal

Write the four public keys as `7P`, `11P`, `11P` and `19P` for North, East, West and South. The numbers are deliberately public bookkeeping coefficients. They are much too small to represent secure private keys. The calculation demonstrates multiplicity without implementing a pairing or claiming a security experiment.

North, East and West approve message *m*. Their three signatures sum to `7H(m) + 11H(m) + 11H(m) = 29H(m)`. The verifier selects their roster entries and obtains `29P`. The pairing equation is consistent. Nevertheless, only two distinct private values were needed to produce the listed contributions. Once the East signature exists, its identical contribution can be counted again for West.

For a second arithmetic check, reduce coefficients modulo 101 and substitute the public scalar 13 for the message point. The three scalar products are 91, 42 and 42. Their sum is 74 modulo 101, matching `13 × 29`. Selecting the two distinct coefficients instead gives `13 × (7 + 11) = 32` modulo 101. Repetition changes the aggregate exactly as the roster requested.

That substitute calculation checks addition and multiplication only. A real hash-to-curve operation returns a group point whose discrete logarithm is unavailable. RFC 9380 specifies concrete encodings and domain separation, including suites for BLS12-381. Replacing that operation with a publicly known scalar times a generator would not preserve the signature scheme’s security.[^hash]

Now examine the enrollment proofs. Revision 07 constructs a proof using a separate hash of the encoded public key, with domain separation from ordinary signing. Its inputs contain no archive name or fresh enrollment challenge.[^draft] Thus the public proof attached to East’s key can accompany the same key in West’s record. The two successful proof checks cannot establish that independent organizations control different secrets.

The registration mistake is visible before any vote. Comparing canonical public-key encodings reveals the duplicate. In this hypothetical committee, the charter assigns one independently held key to each archive, so enrollment must reject that assignment. West receives a newly generated key, and the committee authenticates a replacement roster.

If West’s illustrative coefficient becomes 17, the selected total becomes 35. The scalar check becomes `13 × 35 = 51` modulo 101. The old aggregate value 74 no longer matches. Repairing the roster changes the verification input, so an old certificate cannot simply be relabeled as a certificate from the repaired committee.

## Bind the vote to the committee that counted it

The archives can now state an acceptance procedure precise enough to review. Resolve the roster for the checkpoint’s committee epoch. Decode the signer bitmap against that roster. Reject invalid positions and repeated indices. Compute the selected voting weight once per authorized entry. Enforce the threshold and verify the signature using those exact public keys.

Repeated indices and duplicate enrolled keys require different checks. A set of indices prevents a certificate from listing East’s position twice. It does not catch East and West occupying different positions with the same key. Enrollment must enforce whatever uniqueness the charter requires. Conversely, distinct keys do not prove independent ownership. One administrator can generate several valid pairs and their proofs.

The signed bytes should make the decision unambiguous. For this committee, a structured message can include the catalog identifier, committee epoch, checkpoint height, approval type and dataset digest. Every participant and verifier must encode those fields identically. If the roster is itself content addressed, incorporating its digest makes the intended membership snapshot explicit.

This is an application design derived from the case, rather than an additional BLS primitive. It prevents the committee from relying on context that a transported signature does not carry. A signature over a bare dataset digest could otherwise leave the recipient uncertain whether it approved publication, preservation or a later operation using the same digest.

## Keep the evidence proportional to the claim

A successful certificate gives the archives compact evidence under registered keys. It does not establish that the dataset is scientifically correct, that each archive examined it carefully or that the operators remain independent after enrollment. The committee’s review and membership processes supply those claims.

Operational records can make the boundary inspectable. Preserve the authenticated roster, key-registration evidence, governing threshold and exact checkpoint message alongside the aggregate. Define how key rotation affects future epochs. Treat revocation as a change in which keys are authorized at a specified point, so historical certificates can still be evaluated against the rules that applied to them.

The duplicated-key rehearsal gives this review a concrete test. A system that rejects the faulty roster before signing has enforced the committee’s stated independence rule at the place it can observe the error. A system that accepts three valid mathematical contributions has established less. Both may perform the pairing correctly. The registry determines whether those contributions deserve three votes.

[^bls]: Dan Boneh, Ben Lynn and Hovav Shacham, [*Short Signatures from the Weil Pairing*](https://hovav.net/ucsd/dist/sigs.pdf), full version of the ASIACRYPT 2001 paper, published in *Journal of Cryptology* 17(4), 2004. Sections 2–3 give the bilinear groups, signature relation and computational assumptions.
[^aggregate]: Dan Boneh, Craig Gentry, Ben Lynn and Hovav Shacham, [*Aggregate and Verifiably Encrypted Signatures from Bilinear Maps*](https://crypto.stanford.edu/~dabo/pubs/papers/aggreg.pdf), EUROCRYPT 2003, sections 2–3. Aggregation is public, and verification takes the corresponding messages and public keys.
[^draft]: Dan Boneh and colleagues, [*BLS Signatures*, revision 07](https://datatracker.ietf.org/doc/html/draft-irtf-cfrg-bls-signature-07), 6 July 2026, work in progress. Sections 2.5 and 3 specify validation, schemes, possession proofs and fast verification.
[^registration]: Thomas Ristenpart and Scott Yilek, [*The Power of Proofs-of-Possession: Securing Multiparty Signatures against Rogue-Key Attacks*](https://rist.tech.cornell.edu/papers/pkreg.pdf), full version of the EUROCRYPT 2007 paper, especially sections 3–4. Its registered-key model distinguishes possession protocols from merely assuming that every registrant knows a secret key.
[^hash]: Armando Faz-Hernandez and colleagues, [RFC 9380, *Hashing to Elliptic Curves*](https://www.rfc-editor.org/rfc/rfc9380.html), August 2023, sections 2–3 and 8.8. The scalar substitution in this article is an arithmetic illustration, not an implementation of these encodings.
