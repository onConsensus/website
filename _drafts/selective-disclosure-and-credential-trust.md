---
title: "What a Selectively Disclosed Credential Still Reveals"
subtitle: "A shared workshop compares SD-JWT and BBS credentials while separating issuer authority, holder binding, status checks and identifying combinations of claims."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["selective-disclosure", "verifiable-credentials", "sd-jwt", "bbs", "privacy"]
excerpt: "A shared workshop needs proof of membership and training. Selective disclosure hides some fields, while repeated presentations and status checks can reveal more."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A cooperative operates several workshops. To reserve a particular machine, a member must have current membership, relevant training and eligibility under the cooperative’s adult-access policy. The booking service does not need the member’s address or complete date of birth. Its designers want a credential that proves enough for the reservation while disclosing little else.

The decision involves more than hiding fields. Someone must be authorized to issue each claim, the presenter must satisfy the chosen holder-binding policy, and the verifier must decide whether the credential remains current. Repeated presentations may also become linkable even when the member’s name is absent.

This article develops an original illustrative case. The cooperative, policy, population counts and proposed controls are invented. It reports no deployed credential system or measured privacy result.

## Specify the evidence before choosing its encoding

The W3C Verifiable Credentials Data Model v2.0 became a Recommendation on 15 May 2025. It describes issuers, holders and verifiers, while leaving the verifier’s choice of trusted issuers and permitted purposes outside its scope.[^model] An authentic assertion therefore still needs an acceptance policy.

For the cooperative, a membership office can certify membership. A workshop’s training officer can certify competence for that workshop’s machine. Neither role automatically has authority to certify every other condition. The booking service’s proposed trust register records which issuer keys are accepted for each claim and which policy version defines the claim’s meaning.

| Booking condition | Proposed issuer responsibility | What the verifier still decides |
| --- | --- | --- |
| Current membership | Membership office maintains the register | Whether status and validity evidence are sufficiently recent |
| Training for machine class B | Authorized training officer evaluates the participant | Whether the course and machine class match the reservation |
| Adult-access eligibility | Approved issuer evaluates the cooperative’s stated criterion | Whether that criterion is the one required here |
| Permission to reserve this slot | Booking service applies availability and allocation rules | Whether the requested transaction is authorized now |

This table prevents a common category error. A credential certifying training does not itself allocate a scarce machine slot. The service may verify every supplied claim and still refuse the reservation because another member already holds it.

The trust register should also support corrections. If the training office discovers an incorrectly issued certificate, there must be a defined path to withdraw it and a way for the affected member to challenge a mistaken withdrawal. A valid signature alone cannot adjudicate that dispute.

## Compare the mechanisms at their actual scope

RFC 9901, published in November 2025, defines selective disclosure for JWTs. The issuer signs claim digests; the holder reveals selected claims with their salts for verification. Salts must be independently generated, cryptographically random and adequately long. A predictable salt can expose low-entropy claim values to guessing.[^sdjwt]

In the workshop case, the issuer could make membership, training and an adult-eligibility assertion separately disclosable. The member then presents the claims needed by a particular service. An unrelated community event should not receive the machine-training claim simply because the wallet stores it.

The SD-JWT VC profile is a separate document. As of 6 December 2026, this article uses Internet-Draft `draft-ietf-oauth-sd-jwt-vc-28`, dated 30 November 2026. It defines credential processing and the `vct` type identifier, with ecosystem-specific rules needed to establish claim meanings. It remains a draft, rather than an already published RFC.[^profile]

W3C’s BBS cryptosuite follows another approach: the holder derives a proof of knowledge of an issuer signature while revealing selected signed statements. Different derived proof values can be unlinkable to one another and to the original signature. The version examined here is the Candidate Recommendation Draft of 10 September 2026, not a final W3C Recommendation.[^bbs]

These are different formats and processing systems. The cooperative should specify one complete profile for each accepted credential rather than assume that a generic “verifiable credential” label guarantees interchangeability. Interoperability testing must include issuer output, wallet presentation and verifier interpretation of the same claim.

## An age assertion is different from an arbitrary predicate

Suppose the issuer has signed a dedicated Boolean claim meaning “satisfies adult-access policy version 3.” Revealing that claim conveys the issuer’s determination without revealing the birthdate used to make it. The cooperative should define when the determination was made and how long it remains acceptable.

Now suppose the issuer signed only a birthdate. Hiding it does not prove a verifier-selected age comparison. These selective-disclosure operations reveal chosen signed content; an arbitrary inequality proof needs additional machinery or an issuer-provided assertion with the required meaning.[^sdjwt][^bbs]

For this case, the simplest proposed credential design has the issuer evaluate the agreed eligibility condition and sign the result. That decision transfers responsibility to the issuer’s evaluation procedure. A verifier still needs to know what evidence the issuer required and whether the policy changed.

A broad claim called `eligible` would be ambiguous. Eligibility for a public exhibition, unsupervised machine use and evening access may involve different rules. The cooperative should give the claim a precise meaning that the wallet can explain to the member. Otherwise, minimizing bytes may hide the ambiguity from the person consenting to disclosure.

## Count what the remaining claims reveal

Imagine 600 cooperative members. Of these, 120 hold the relevant training, eight of those trained members belong to a particular branch, and only one of those eight completed the course on a specified day. The following counts are stipulated for the example, not estimates from a real population.

| Cumulative information disclosed | Members consistent with the stipulated data |
| --- | ---: |
| Membership in the cooperative | 600 |
| Membership and class-B training | 120 |
| Those claims plus the branch | 8 |
| Those claims plus the exact completion date | 1 |

A cryptographically fresh proof cannot make that final combination describe more than one member in this example. These counts are not a formal anonymity guarantee: an observer may have additional information, and people need not be equally likely candidates.

The design implication is concrete. If booking requires only current class-B training, the verifier should ask whether the branch and exact completion date serve a necessary purpose. A credential schema that permits hiding them gives the wallet that option. A schema that makes them mandatory leaves the member unable to avoid their disclosure while using that credential.

BBS’s privacy discussion also identifies possible linkage from the number of signed messages, disclosed positions, globally identifying values and proof metadata.[^bbs] The cooperative’s review should therefore inspect complete presentations, including fixed fields and metadata, rather than comparing only the displayed claim names.

## Test repeated use and the holder’s key

Reused SD-JWTs expose the same issuer-signed component, allowing colluding issuers and verifiers to link presentations. RFC 9901 discusses batch issuance for reducing some reuse linkage, with distinct salts and key-binding keys for each credential.[^sdjwt]

For the cooperative, this means a pseudonymous booking and a named equipment-rental interaction can become connected if they use the same credential. Merely choosing different subsets of claims does not remove that common component. Wallet behavior across services therefore belongs in the privacy review.

Holder binding answers a different question. RFC 7800 defines how a JWT can identify a proof-of-possession key through a confirmation claim; proving control of that key requires the surrounding protocol.[^possession] In SD-JWT, the key-binding JWT incorporates the intended audience, a nonce and a digest binding the presentation.[^sdjwt]

The workshop should require a fresh, correctly verified presentation for the current booking context. Yet a successful key proof establishes control of the designated key. Whether the member personally controls that key, shares the wallet or has suffered a device compromise is a separate operational question.

Recovery deserves equal care. A member who loses a phone needs a documented replacement process. If support staff can reassign the credential to a new key after weak identity checks, stronger presentation cryptography cannot repair that recovery decision.

## Make status checks part of the privacy design

The cooperative also wants to stop accepting revoked training credentials. W3C’s Bitstring Status List v1.0, a Recommendation dated 15 May 2025, groups status information into a list. Its privacy considerations warn that status identifiers can enable correlation and discuss verifier caching as a way to reduce information revealed by fetch patterns.[^status]

For this case, a verifier fetching a shared list on a regular schedule reveals a different pattern from contacting the issuer about one particular credential immediately before every booking. The proposed system should document who receives those requests, what identifiers they contain and how long the responses remain acceptable.

Caching creates a policy tradeoff. A service using an older signed list may not yet know that a credential was revoked. Requiring fresher information can improve withdrawal responsiveness while increasing network dependence. The cooperative must choose a maximum acceptable age and specify what happens when fresh status evidence cannot be obtained.

The resulting acceptance decision combines several judgments: the issuer is authorized for the claim, the disclosed content meets the booking rule, the presentation satisfies holder-binding requirements, and status evidence is current enough. Selective disclosure helps limit the evidence transferred. The institution’s rules determine whether that evidence is sufficient and whether the member has a remedy when the system reaches the wrong conclusion.

[^model]: W3C Verifiable Credentials Working Group, [*Verifiable Credentials Data Model v2.0*](https://www.w3.org/TR/2025/REC-vc-data-model-2.0-20250515/), Recommendation, 15 May 2025, §§1.2, 3 and 5.1. The workshop’s issuer register and acceptance policy are original design proposals.
[^sdjwt]: Daniel Fett, Kristina Yasuda and Brian Campbell, [RFC 9901: Selective Disclosure for JSON Web Tokens](https://www.rfc-editor.org/rfc/rfc9901.html), November 2025, §§3–4, 7, 9.3, 9.5 and 10.1. Selective disclosure, key binding and unlinkability are separate properties.
[^profile]: Oliver Terbu, Daniel Fett and Brian Campbell, [*SD-JWT-based Verifiable Digital Credentials (SD-JWT VC)*, draft-ietf-oauth-sd-jwt-vc-28](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-sd-jwt-vc-28), 30 November 2026, §§1.2 and 2.2.2.1. Internet-Draft; work in progress as of this article’s date.
[^bbs]: W3C Verifiable Credentials Working Group, [*Data Integrity BBS Cryptosuites v1.0*](https://www.w3.org/TR/2026/CRD-vc-di-bbs-20260910/), Candidate Recommendation Draft, 10 September 2026, §§1, 3 and 6.2. Unlinkable proof values do not conceal identifying statements or all surrounding metadata.
[^possession]: Michael B. Jones, John Bradley and Hannes Tschofenig, [RFC 7800: Proof-of-Possession Key Semantics for JSON Web Tokens (JWTs)](https://www.rfc-editor.org/rfc/rfc7800.html), April 2016, §§3 and 5.
[^status]: W3C Verifiable Credentials Working Group, [*Bitstring Status List v1.0*](https://www.w3.org/TR/2025/REC-vc-bitstring-status-list-20250515/), Recommendation, 15 May 2025, §§2–3 and 6.1–6.4. This article deliberately references the v1.0 Recommendation rather than the later v1.1 Working Draft.
