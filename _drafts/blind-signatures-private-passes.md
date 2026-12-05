---
title: "Can an Archive Verify a Pass Without Identifying Its Reader?"
subtitle: "Blind signatures and oblivious functions let an archive verify a one-use pass. A five-member pilot shows how the issuer’s choice of key can still identify a small group."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [blind-signatures, privacy-pass, anonymous-credentials]
excerpt: "Blind signatures and oblivious functions let an archive verify a one-use pass. A five-member pilot shows how the issuer’s choice of key can still identify a small group."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

The membership office of a photographic archive knows which readers have paid their dues. Its scanning desk needs to know whether a visitor is entitled to one free high-resolution scan. Ordinarily, asking once would let the same organization connect a reader’s name to their choice of photograph. Suppose the archive wants to keep those records apart. What could the reader carry from one desk to the other?

A signed slip bearing the reader’s name would settle eligibility and defeat the purpose. A slip carrying a random number would do little better if the membership office wrote that number beside the reader’s name. A *blind signature* gives the reader a third possibility. The office can approve an item it cannot recognize later, and the scanning desk can verify that approval. What the two desks record around the exchange determines how much that property is worth.[^blind]

## An issuer that never sees the finished pass

A real antecedent was the repeated web challenge faced by users sharing a network address. In their 2018 Privacy Pass paper, Alex Davidson and colleagues described how solving one challenge could earn a user tokens for subsequent requests. Someone who had already done the work could present evidence of it without presenting an account identifier on each visit. The original design used an oblivious pseudorandom function. The later IETF specifications describe both a privately verifiable form and a publicly verifiable blind-signature form.[^paper][^issuance]

For the archive, imagine the following arrangement. Once a quarter, the browser asks the membership office to attest that a named member can claim a pass. The office records that the allowance has been issued. An issuer, which trusts that office, approves a blinded request. The browser removes the blinding to obtain a token. Later, the scanning desk accepts the token under the issuer’s public key. The attester, issuer, client and origin in Privacy Pass are roles. An institution deciding whether to put the first, second and fourth roles under common management is making a consequential privacy decision.[^roles]

What does the browser actually hide? In the standardized blind-RSA variant, it constructs an input containing the token type, a fresh random nonce, the digest of the challenge and the issuer’s key identifier. The issuer receives a blinded encoding and enough information to select the applicable key. The browser finishes the signature locally. At redemption the scanning desk sees the token fields and can check which challenge they belong to. The full token has a place for a nonce and a signature. It has no field for a member number. A login cookie accompanying the same request could still identify the reader.[^token][^rsaissue]

## Two receipts for the same arithmetic

A small calculation shows where the connection between a signing request and a finished signature disappears. Work modulo 55. Take 3 as the public exponent and 27 as the private exponent. The value to sign is 12. This is a pencil-and-paper model of the blinding step. RFC 9474 specifies the encoding, randomness, key requirements and final verification that a real protocol uses.[^operations]

Start with a client that chooses the blinding factor 3. It multiplies 12 by the cube of 3 and reduces the result modulo 55, so the issuer receives 49. The issuer raises 49 to its private exponent and returns 14. To remove the original factor, the client multiplies 14 by 37, the inverse of 3 modulo 55. It obtains 23. Anyone holding the public key can now cube 23, reduce the result modulo 55, and recover 12.

Repeat that calculation with the same input and a different blinding factor. These are two alternative executions on paper. Real Privacy Pass clients choose a fresh random nonce for each token request.[^rsaissue]

| Client’s blinding factor | Request the issuer receives | Reply the issuer sends | Result after unblinding |
| ---: | ---: | ---: | ---: |
| 3 | 49 | 14 | 23 |
| 7 | 46 | 51 | 23 |

The second line works because 7 times 8 leaves a remainder of 1 modulo 55. Multiplying the reply, 51, by 8 gives 23 after reduction. The issuer has performed a recognizable signing operation in both cases. Yet neither the request nor the reply is the number that a reader will show at the scanning desk. Comparing the numbers for equality cannot tell the office which receipt to pull. The toy calculation illustrates the cancellation. The formal blindness guarantee concerns what an observer can distinguish across protocol executions with properly generated keys and randomness.[^blind]

## Who can check what?

The other issuance method in RFC 9578 uses a verifiable oblivious pseudorandom function, or VOPRF. A client with a hidden input obtains the value of a function keyed by the issuer. During issuance, the client verifies a proof that the issuer used the key corresponding to its advertised public key. Later, verifying the *redeemed token* requires the issuer’s private key or access to a service that performs that check. The word *verifiable* describes two different questions here. A library implementing the wrong interpretation would put an unexpected online service in the path of every scan.[^oprf][^issuance]

The format makes the difference measurable. For both token types in RFC 9578, the token type, nonce, challenge digest and key identifier occupy 98 bytes together. The VOPRF authenticator adds 48 bytes for a **146-byte** token. The blind-RSA authenticator adds 256 bytes for a **354-byte** token. These figures count the binary token before HTTP encoding. For the extra 208 bytes in this comparison, the archive gets a signature that its scanning desk can verify using a public key. Whether the reader has paid this quarter still depends on the membership office’s decision.[^length]

A second scan raises a separate issue. A signature that verified yesterday continues to satisfy the same mathematical check. For the hypothetical quarterly allowance, the scanning service needs a way to record which tokens it has accepted and coordinate that record across branches accepting the same token. The membership office can keep a record that a member collected their allowance while the scanning desk keeps a record that a nonce was spent. A member could still give an unused pass to another reader. The spent-nonce record enforces one redemption per pass. Establishing who presented it would require different evidence.[^redemption][^bearer]

## How many readers could it have been?

Suppose 120 members collected one token apiece on Monday and one of them redeemed a token on Tuesday. All 120 received the same issuer configuration and the same reusable challenge, and the desks retained no identifying network or session information. If all members were equally likely to have been the redeemer, a guess based on those facts alone would succeed with probability 1/120. Now suppose the archive piloted a new issuer key with just five of those members. The redemption carries that key’s identifier. A desk with the cohort roster can narrow its guess to one of five. Under the same equal-likelihood assumption its chance rises to 1/5, a twenty-fourfold difference. Every signature can verify correctly in both scenarios.[^sets]

The quarters, head counts and equal likelihoods are illustrative. A real archive might have one regular visitor who orders far more scans than anyone else. The point of counting is to make the privacy question testable. Which users actually received interchangeable configurations? When could each have collected a token? Which systems can put those answers beside a redemption timestamp? A hundred and twenty paid members provide a poor answer if only five could have presented the token that arrived.[^sets]

Apple described a related design for web servers at WWDC 2022. Its Private Access Tokens presentation separated device attestation from a site’s decision to accept an issuer’s signature and identified Fastly and Cloudflare as participating issuers at the time. That example and the archive answer different eligibility questions. A device satisfying an attestation policy and a person paying an annual subscription are different facts. The cryptographic signature authenticates an issuer’s decision. The meaning of that decision comes from the policy of the parties the verifier trusts.[^apple][^roles]

The archive can now give its members a precise account of the records it keeps. The office knows who collected a quarterly allowance. The scanning desk knows which photograph was ordered and that the pass was valid and unspent. The hard question for the director is whether someone with access to both records could put the reader’s name back beside the photograph. Answering it requires looking at the keys the pilot used, the timing of the two visits and the records the desks actually retained.

[^blind]: [RFC 9474, introduction and security considerations](https://www.rfc-editor.org/rfc/rfc9474.html#section-7). The protocol produces an RSA-PSS signature while concealing the message from the signer during issuance.

[^paper]: Alex Davidson, Ian Goldberg, Nick Sullivan, George Tankersley and Filippo Valsorda, [*Privacy Pass* (PoPETs 2018)](https://petsymposium.org/popets/2018/popets-2018-0026.php). The paper describes the original challenge-amortization application.

[^issuance]: [RFC 9578, sections 5 and 6](https://www.rfc-editor.org/rfc/rfc9578.html#section-5), specifies the private- and public-verification issuance methods.

[^roles]: [RFC 9576, architecture and trust model](https://www.rfc-editor.org/rfc/rfc9576.html#section-3), defines the roles and [section 4](https://www.rfc-editor.org/rfc/rfc9576.html#section-4) examines who operates them.

[^token]: [RFC 9577, section 2.2.1](https://www.rfc-editor.org/rfc/rfc9577.html#section-2.2.1), gives the binary token structure and field meanings.

[^rsaissue]: [RFC 9578, section 6.1](https://www.rfc-editor.org/rfc/rfc9578.html#section-6.1), describes the public-token request and fresh nonce. Finalization appears in section 6.3.

[^operations]: [RFC 9474, sections 4.2–4.5](https://www.rfc-editor.org/rfc/rfc9474.html#section-4.2), specifies blinding, signing, unblinding and verification.

[^oprf]: [RFC 9497, protocol overview](https://www.rfc-editor.org/rfc/rfc9497.html#section-3), and [RFC 9578, private-token verification](https://www.rfc-editor.org/rfc/rfc9578.html#section-5.4).

[^length]: [RFC 9578, sections 8.2.1 and 8.2.2](https://www.rfc-editor.org/rfc/rfc9578.html#section-8.2.1), gives the sizes of both authenticators and key identifiers.

[^redemption]: [RFC 9577, section 2.1.1](https://www.rfc-editor.org/rfc/rfc9577.html#section-2.1.1), explains how the redemption context determines which servers need common state.

[^sets]: [RFC 9576, section 6](https://www.rfc-editor.org/rfc/rfc9576.html#section-6), discusses the effects of issuer configurations and timing on anonymity sets.

[^apple]: Apple, [*Replace CAPTCHAs with Private Access Tokens*, WWDC 2022](https://developer.apple.com/videos/play/wwdc2022/10077/), demonstration and transcript.

[^bearer]: [RFC 9576, section 7](https://www.rfc-editor.org/rfc/rfc9576.html#section-7), discusses sharing tokens between clients.
