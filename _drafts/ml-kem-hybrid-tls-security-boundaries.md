---
title: "What a Hybrid ML-KEM Handshake Protects"
subtitle: "A document-transfer service separates shared-secret establishment, authentication and forward secrecy, then accounts for the bytes in X25519MLKEM768."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["ml-kem", "post-quantum-cryptography", "tls", "hybrid-key-establishment"]
excerpt: "A document-transfer service separates shared-secret establishment, authentication and forward secrecy, then accounts for the bytes in X25519MLKEM768."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A research consortium transfers confidential design documents between its laboratories. It expects some documents to remain sensitive long after their transmission. Its security team therefore considers an adversary who records encrypted traffic today and later gains a stronger cryptanalytic capability. The team also has an immediate requirement: a laboratory must authenticate the service receiving its documents.

Hybrid key establishment addresses part of that problem. It combines a traditional exchange with a post-quantum mechanism when establishing session secrets. Authentication, record encryption, endpoint protection and the lifetime of secret material remain explicit parts of the design. This illustrative case follows those boundaries and calculates key-share sizes. It does not report a production deployment, a benchmark or an experimental security result.

## Give the mechanism the right job

FIPS 203, published on 13 August 2024, specifies the Module-Lattice-Based Key-Encapsulation Mechanism, ML-KEM. Its interface has three operations: generate an encapsulation/decapsulation key pair, encapsulate to produce a shared secret and ciphertext, and decapsulate to recover the secret. The intended security rests on computational assumptions associated with module lattices, rather than a proof that future cryptanalysis is impossible.[^fips]

For the consortium, a KEM ciphertext is therefore part of establishing secret material. It is not an encrypted design document, and a successful decapsulation is not proof of the sender’s organizational identity. Application data subsequently uses a symmetric encryption scheme under derived keys. NIST SP 800-227 treats authentication, channel integrity, device security and appropriate use of the resulting secret as additional application requirements.[^kemuse]

An identity failure illustrates the distinction. If a client accepts a substituted public key without authenticating its owner, it can establish a strong secret with the attacker. Making that KEM harder to break does not repair the client’s decision about whom it trusts. The service’s review must follow the connection from the expected hostname and credential policy through the completed handshake to the application receiving the upload.

That also gives operations staff a better incident question. “Was ML-KEM enabled?” is insufficient if a reverse proxy terminated the protected connection and forwarded documents elsewhere. The relevant inventory identifies every termination point, which peer each leg authenticated, and where plaintext became accessible.

## Specify the complete protocol

By 6 December 2026, the relevant TLS specifications include RFC 9954, *Hybrid Key Exchange in TLS 1.3*, published in July 2026, and RFC 10024, published in August 2026. The latter defines X25519MLKEM768, SecP256r1MLKEM768 and SecP384r1MLKEM1024. Implementation records should identify the negotiated standardized group rather than treating every historical “Kyber” experiment as interchangeable.[^hybrid][^groups]

In X25519MLKEM768, the client supplies an ML-KEM-768 encapsulation key and an ephemeral X25519 share. The server encapsulates to that key and supplies its own ephemeral share. The client decapsulates, and both participants compute the ECDHE contribution. The specified concatenation order places the ML-KEM material first despite the group’s name. RFC 10024 also requires encapsulation-key, ciphertext-length and ECDHE validity checks.[^groups]

RFC 9954 puts the fixed-length combined secret into the TLS key schedule. Its security goal is preservation of secrecy when at least one constituent remains secure, under the combiner’s assumptions. That goal depends on the actual construction and its encoding; arbitrary concatenation in a new protocol does not inherit the same analysis.[^hybrid]

For the service, this means configuring an established implementation of the specified exchange. A log entry naming the negotiated group can support an audit, while a packet containing an advertised group only shows that an endpoint offered it. A migration experiment should distinguish offers, successful negotiation, compatibility retries and rejected connections. Those events answer different questions about how much traffic receives the intended protection.

## Bind the exchange to the intended peer

The current TLS 1.3 specification, RFC 9846, separates certificate authentication from key establishment. In a certificate-authenticated handshake, CertificateVerify signs a context-bound handshake transcript; Finished authenticates the transcript with derived secret material and provides key confirmation. The transcript and key schedule bind the relevant negotiation and key-share messages into the completed exchange.[^tls]

Suppose an attacker edits the client’s offered group list or substitutes the server’s share. A correctly implemented authenticated handshake cannot simply ignore the disagreement and still accept the original authenticated transcript. The service should exercise rejection paths in its interoperability testing, while avoiding any policy that silently disables authentication to get a connection working.

Negotiating a hybrid group does not itself replace a classical certificate signature with a post-quantum signature. For the consortium’s recording adversary, the question is whether captured key-establishment material can later yield past session keys. For an adversary able to impersonate the service during a future live connection, the question includes the authentication algorithms and trust configuration available at that time. These are different attack timelines, so the migration inventory should track both the exchange and the credential chain.

The same distinction applies to authorization. A correctly authenticated laboratory can still submit a document to the wrong project if the service’s access policy is incorrect. TLS supplies evidence about the channel; the application must decide which actions that peer may perform.

## Calculate the additional share bytes

FIPS 203’s ML-KEM-768 sizes are 1,184 bytes for the encapsulation key, 1,088 for the ciphertext and 32 for the shared secret. RFC 10024 combines these with 32-byte X25519 shares. The following original arithmetic counts only the raw client and server `key_exchange` fields, assuming one offered share and one selected share.[^fips][^groups]

| Quantity | X25519 exchange | X25519MLKEM768 exchange |
| --- | ---: | ---: |
| Client key-share material | 32 bytes | 1,184 + 32 = 1,216 bytes |
| Server key-share material | 32 bytes | 1,088 + 32 = 1,120 bytes |
| Two shares combined | 64 bytes | 2,336 bytes |
| Increase over X25519 alone | — | 2,272 bytes |

For 1,000 full exchanges matching these assumptions, the added share material is 2,272,000 bytes. This excludes TLS framing, other extensions, certificates, signatures, transport headers, retransmissions and retries. It is neither the total connection cost nor a prediction of latency.

The service can use this number to choose a useful experiment. Its test matrix should include the actual access networks and middleboxes used by the laboratories, a complete handshake with the real certificate chain, and both connection establishment and bulk transfer. A larger initial flight can affect packetization; the resulting delay depends on the network and implementation. A byte count alone cannot quantify that effect.

The combined 64-byte input secret likewise should not be advertised as “512-bit security.” It records the encoding of two contributions. The relevant security claim concerns which assumptions must fail to recover a usable session secret, together with the strength of the derivation and record-protection algorithms.

## Make forward secrecy an operational property

The consortium wants a later loss of a long-term authentication key to leave earlier sessions confidential. That requires a protocol and implementation that do not allow the captured transcript plus that long-term key to reconstruct the session secrets. Fresh ephemeral contributions and prompt destruction of their private state matter. SP 800-227 requires an ephemeral KEM key pair to serve one key-establishment execution and to be destroyed as soon as possible after use.[^kemuse]

For this service, retaining a process dump containing a decapsulation key, ECDHE private scalar or traffic secret changes the incident substantially. “Ephemeral” describes intended use, not an automatic guarantee that every diagnostic copy disappears. The operational design should identify secret-bearing dumps, tracing facilities, swap and support bundles, then verify the implementation’s lifecycle under its actual deployment settings.

Resumption also deserves its own record. A resumed connection and any 0-RTT data follow a different secret timeline from a fresh hybrid exchange. RFC 9846 identifies weaker forward-secrecy and replay properties for early data. The consortium’s upload policy can require the completed handshake before sending operations whose repetition would have effects, and evaluate resumption separately rather than inferring its properties from a previous group selection.[^tls]

## Keep the implementation evidence current

NIST’s FIPS 203 publication page includes a planning note dated 17 November 2025 identifying an issue for correction in a future update and linking an errata spreadsheet. The notice is a reason to record the exact implementation, standard version and applicable corrections; it is not evidence by itself of a break of ML-KEM.[^errata]

Before accepting the migration, the consortium should retain evidence of its negotiated groups, credential checks, malformed-input rejection, ephemeral-secret handling and measured handshake behavior. A compromised shared random-number generator can undermine both contributions; RFC 10024 explicitly identifies that common failure.[^groups] The final security statement should name the protected channel, the attacker’s access and the secret lifetime. That gives future incident responders something testable when a document, a credential or a server is compromised.

[^fips]: National Institute of Standards and Technology, *Module-Lattice-Based Key-Encapsulation Mechanism Standard*, FIPS 203, 13 August 2024, §§2, 7 and 8, especially Table 3 for byte sizes. https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.203.pdf
[^kemuse]: Gorjan Alagic et al., *Recommendations for Key-Encapsulation Mechanisms*, NIST SP 800-227, September 2025, §§4.1–4.4 and 4.6.3; authentication, ephemeral-key use, key confirmation and composite-scheme limitations. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-227.pdf
[^hybrid]: Douglas Stebila, Scott Fluhrer and Shay Gueron, *Hybrid Key Exchange in TLS 1.3*, RFC 9954, July 2026, §§3.3 and 6; key schedule, fixed-length encoding and combiner assumptions. https://www.rfc-editor.org/rfc/rfc9954.html
[^groups]: Kris Kwiatkowski, Panos Kampanakis, Bas Westerbaan and Douglas Stebila, *Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3*, RFC 10024, August 2026, §§4, 6 and 7.4; shares, validation, randomness and obsolete pre-standard groups. https://www.rfc-editor.org/rfc/rfc10024.html
[^tls]: Eric Rescorla, *The Transport Layer Security (TLS) Protocol Version 1.3*, RFC 9846, July 2026, §§2.3, 4.5.2–4.5.3, 7 and 8; transcript authentication, key confirmation, derivation and 0-RTT limitations. https://www.rfc-editor.org/rfc/rfc9846.html
[^errata]: National Institute of Standards and Technology, FIPS 203 publication page, planning note of 17 November 2025 and linked “Errata (potential updates)” resource; publication status consulted 6 December 2026. https://csrc.nist.gov/pubs/fips/203/final. The linked update register is https://csrc.nist.gov/files/pubs/fips/203/final/docs/fips-203-potential-updates.xlsx.
