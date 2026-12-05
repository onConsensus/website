---
title: "Which Post-Quantum Signature Fits a Firmware Update?"
subtitle: "Follow a lattice signature and a hash-based signature from a signing station to a bootloader, where 96 bytes decide which update fits."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [post-quantum-cryptography, hash-based-signatures, lattice-cryptography]
excerpt: "Follow a lattice signature and a hash-based signature from a signing station to a bootloader, where 96 bytes decide which update fits."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A firmware team has reserved 16 KiB for a signed release manifest. An engineer looks up a post-quantum signature that takes 16,224 bytes. The reservation is 16,384 bytes. The signature fits. The release does not. In this example the manifest and its framing occupy another 256 bytes, leaving the package 96 bytes over the limit. A second signature scheme targeting the same NIST security category fits with room to spare.

Why would a release engineer ever choose the larger one? Its public key fits in 48 bytes. More importantly, the two schemes give different mathematical reasons to believe a stranger cannot sign the next release. In August 2024 NIST standardized both the Module-Lattice-Based Digital Signature Algorithm, ML-DSA, and the Stateless Hash-Based Digital Signature Algorithm, SLH-DSA. Following one hypothetical update from signing station to device makes the differences tangible.[^standards]

## The two things a device needs to know

Suppose a device ships with its vendor's release verification key already installed. A signed manifest identifies a firmware image by its digest, identifies the hardware class it belongs to and carries a sequence number. The device checks the signature over the manifest, checks the image against the digest and consults its local policy before installing. If version 17 and version 19 are both genuine, their signatures can both verify. A device already running the later release needs the sequence policy to decide which manifest it will accept. The IETF’s firmware-update architecture treats these as separate decisions.[^firmware]

A digital signature answers one question in that sequence. Given a particular public key and message, does this signature verify? The factory’s choice of trusted vendor key gives the successful check its authority. Anyone with the public key can perform it. A post-quantum design seeks to preserve the difficulty of producing a fresh valid signature without the signing key even if an adversary acquires a large quantum computer. The signed bytes can remain perfectly readable throughout.[^standards]

## What the bootloader verifies

ML-DSA descends from Dilithium. Its public key includes a seed for generating a public matrix and a compressed value derived from small secret polynomials. A signature relates a fresh mathematical commitment to the particular message. The signer hashes the commitment together with a representative of the message to derive a challenge. It responds using its secret. The verifier uses the response, a short hint and the public key to reconstruct the relevant commitment information and recompute the challenge. The signer sometimes discards a candidate response and starts again so that the released values satisfy the scheme’s bounds.[^lattice]

Two assumptions matter here. One concerns recovering hidden values from systems of noisy polynomial equations. The other, called SelfTargetMSIS, concerns finding a short relation subject to a hash-derived target in a module lattice. The standard uses both in its account of security. They explain why two people who agree on how the verifier works might still want a second family of signatures available. Their confidence in the long-term difficulty of a particular mathematical problem can differ.[^assumptions]

SLH-DSA descends from SPHINCS+. The public key contains a seed and the root of a hierarchy of hash trees. To sign, the algorithm derives a digest from the message, a per-signature randomizer and public-key material. Some digest bits select a signing location. Others determine which secret values are revealed along with their authentication paths in a construction called FORS. The verifier uses those values and paths to recover a FORS public key. A succession of one-time signatures and tree paths then connects that key to the public root. The scheme’s assurance rests on properties of the hash constructions throughout this process.[^hashes]

A hash-based signer can also be *stateful*. NIST’s separate recommendation for LMS and XMSS requires a signer to manage which one-time keys it has already used. Restoring a signing appliance from yesterday’s backup therefore raises a question about whether its saved signing state is current. SLH-DSA derives its signing location from the digest, without requiring an advancing leaf counter that must survive each restart. Both kinds of appliance still need to protect their secret keys. The distinction concerns which additional state a correct signer must preserve between signatures.[^state]

## Account for the 16,224 bytes

Here are three parameter sets that all target NIST category 3. Its comparison point is the resources required for exhaustive key search against AES-192. A category is a way to compare security claims under stated models. It cannot predict the date at which any particular device will need a replacement key. The following sizes are for raw public keys and signatures.[^sizes]

| Parameter set | Public key | One signature | Signature plus 256-byte manifest and framing |
| --- | ---: | ---: | ---: |
| ML-DSA-65 | 1,952 B | 3,309 B | 3,565 B |
| SLH-DSA-SHA2-192s | 48 B | 16,224 B | 16,480 B |
| SLH-DSA-SHA2-192f | 48 B | 35,664 B | 35,920 B |

A signing test reproduced the table’s middle column. OpenSSL 3.5.9’s default provider signed a 256-byte file filled with zeroes under a fresh key for each parameter set. The three detached signatures occupied 3,309, 16,224 and 35,664 bytes. Each verified against the original file. Changing the first byte from zero to one made all three verifications fail. This test measures signature length and checks message binding on one implementation. The 256-byte file stands in for an encoded manifest.

The difference between the last two rows lies inside the trees. In the small-signature variant, one hash value occupies 24 bytes. The signature begins with a 24-byte randomizer. FORS contributes 17 groups, each containing one secret value and fourteen path values, for 6,120 bytes. The seven layers above FORS contribute seven one-time signatures of 51 values each, or 8,568 bytes. Their authentication paths account for a further 63 values, or 1,512 bytes. Add those four entries and the total is exactly 16,224. A verifier can start from a tiny public key because the signer sends the authentication material with each message.[^breakdown]

The `f` suffix denotes a design that favors signature-generation speed. At this parameter set the hierarchy uses 22 layers, and the signature carries the corresponding additional one-time signatures. A team that signs one release and sends it to thousands of devices pays for those bytes on each delivery. Signing speed matters differently to a service that must authorize a continuous stream of distinct messages. Labels such as “fast” give a design objective. Actual latency, peak memory and energy depend on the implementation and hardware.[^sizes]

## Send one release to 100,000 devices

Assume each device already has the appropriate key, receives the manifest once over its own link, and downloads the same binary firmware under all three choices. Compare only the manifest packages in the table. The 192s choice adds 12,915 bytes per recipient over ML-DSA-65. Across 100,000 deliveries that is 1,291,500,000 additional bytes, or 1.2915 GB in decimal units. If one regional gateway downloads one copy and serves 1,000 devices, its upstream link pays the difference once. The downstream devices still each consume the larger package. Retransmissions, certificates, textual encoding and transport headers would change the relevant totals.

The same numbers reveal an asymmetry at the factory. Choosing the 192s variant saves 1,904 bytes in each device’s provisioned verification key. That space can matter in a small immutable key store. It cannot be used to enlarge a separate 16 KiB staging partition after the device ships. If the format designer can cut the assumed 256 bytes to 160 bytes, the smaller hash-based package fits exactly. If those bytes carry required authorization and version information, deleting them would change what the device can decide about an otherwise valid release.

There is a final boundary between a standardized algorithm and an update an installed device can consume. The IETF specifies how ML-DSA and SLH-DSA appear in X.509 certificates, including algorithm identifiers and signature encodings. Those profiles make certificates interoperable when both ends implement them. A bootloader reading a vendor-specific manifest still needs an agreed encoding, trusted key and policy for that format.[^profiles] For the firmware team, the decisive test is a complete release processed by the oldest device it intends to support. That one test brings together the mathematical assumption, the storage boundary and the authority to decide what runs next.

[^standards]: NIST, [FIPS 204, Module-Lattice-Based Digital Signature Standard](https://csrc.nist.gov/pubs/fips/204/final) and [FIPS 205, Stateless Hash-Based Digital Signature Standard](https://csrc.nist.gov/pubs/fips/205/final), August 2024. NIST maintains its potential ML-DSA errata alongside the standard.

[^firmware]: IETF, [RFC 9019, firmware update architecture, Table 1](https://www.rfc-editor.org/rfc/rfc9019.html#table-1), and [RFC 9124, manifest information model, section 3.2](https://www.rfc-editor.org/rfc/rfc9124.html#section-3.2).

[^lattice]: NIST, [FIPS 204, sections 3.3 and 6, signing and verification](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf#page=33).

[^assumptions]: NIST, [FIPS 204, section 3.2, computational assumptions](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf#page=19).

[^hashes]: Bernstein and colleagues, [The SPHINCS+ Signature Framework](https://eprint.iacr.org/2019/1086), and NIST, [FIPS 205, section 3, overview of SLH-DSA](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf#page=17).

[^state]: NIST, [SP 800-208, Recommendation for Stateful Hash-Based Signature Schemes](https://csrc.nist.gov/pubs/sp/800/208/final) and [FIPS 205, section 9, SLH-DSA functions](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf#page=43).

[^sizes]: NIST, [post-quantum security categories](https://csrc.nist.gov/projects/post-quantum-cryptography/faqs) and [FIPS 205, section 11 and Table 2](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf#page=53). IETF, [RFC 9881, Table 2, ML-DSA parameters](https://www.rfc-editor.org/rfc/rfc9881.html#table-2).

[^breakdown]: NIST, [FIPS 205, section 9.2 and Figure 17, signature data format](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf#page=44). The byte totals use the 192s parameter values in Table 2.

[^profiles]: IETF, [RFC 9881, section 3, ML-DSA signatures in PKIX](https://www.rfc-editor.org/rfc/rfc9881.html#section-3) and [RFC 9909, section 4, SLH-DSA signatures](https://www.rfc-editor.org/rfc/rfc9909.html#section-4).
