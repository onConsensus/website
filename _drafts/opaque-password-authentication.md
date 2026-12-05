---
title: "What Does OPAQUE Leave in a Stolen Password Database?"
subtitle: "A calibration portal traces a password through blinding, credential recovery and authenticated key exchange to assess what different breaches expose."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["opaque", "password-authentication", "oblivious-prf"]
excerpt: "A calibration portal traces a password through blinding, credential recovery and authenticated key exchange to assess what different breaches expose."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A scientific instrument maker gives each customer a portal for downloading calibration records. Its support team discovers that an error logger has been recording authentication requests. With a conventional password submission, those requests could contain the customer’s password after the server terminates TLS. The team is evaluating OPAQUE, an augmented password-authenticated key exchange. It wants the portal to verify a returning customer while giving the application fewer opportunities to acquire that customer’s reusable secret.

The distinction becomes concrete when investigating a breach. A recording of an exchange, a copy of the registration database and a capture of the running authentication service expose different material. The instrument maker needs an inventory of what each system handled before it can explain what was lost. OPAQUE gives that investigation a more precise starting point.[^original]

## Recover a credential through a blinded calculation

OPAQUE appeared in research by Stanislaw Jarecki, Hugo Krawczyk and Jiayu Xu at Eurocrypt 2018. The July 2025 specification, RFC 9807, defines a three-message login using an oblivious pseudorandom function, credential recovery and an authenticated Diffie–Hellman exchange. It is an informational publication of the Crypto Forum Research Group. Its specified OPRF uses the ordinary OPRF mode of RFC 9497.[^opaque]

The customer’s device turns the password into a group element and multiplies it by a fresh random scalar. The server evaluates that blinded element with its secret OPRF key. The device can remove the random factor and finalize the result. In schematic multiplicative notation, if the password maps to *P*, the random scalar is *r* and the server key is *k*, the exchange carries *Pʳ* and returns *Pʳᵏ*. Removing *r* recovers *Pᵏ*. Finalization hashes the prescribed encodings and input. Implementations also validate group elements and use the specified domain separation.[^oprf]

For the portal, the operational point is where the password remains. The device can reproduce the same finalized result on another visit, even though fresh blinding changes the value that crosses the network. The service performs the necessary keyed calculation without receiving the password as an application field. A server log can still contain the account identifier and timing, so the log remains a record of activity. The claimed improvement concerns the reusable secret in the authentication exchange.

During registration, the device uses the password-dependent result to create recovery material. The RFC’s envelope contains a nonce and authentication tag. The client derives its private authentication key when recovering that envelope. The server stores a registration record containing the envelope, a masking key and the client’s public key. Registration uses a channel that authenticates the server and protects confidentiality and integrity.[^recovery]

For the instrument maker, enrollment therefore has a durable consequence. A customer must bind its password-derived credential to the intended service at the first visit. A later login checks against that enrollment. If the portal changes the account identifier, server identity or credential configuration during an ordinary database migration, the engineering team must establish how existing clients will recover the same registered material.

## Three shared values in one login

A small symbolic trace explains how the recovered credential participates in a fresh session. Call the client’s long-lived private value *a* and the server’s *b*. Their public values are *A* = *gᵃ* and *B* = *gᵇ*. During this login the client chooses fresh *x* and the server fresh *y*, publishing *X* = *gˣ* and *Y* = *gʸ*.

| Contribution | Client computes | Server computes | Shared exponent |
| --- | --- | --- | --- |
| Two fresh contributions | *Yˣ* | *Xʸ* | *xy* |
| Fresh client and enrolled server | *Bˣ* | *Xᵇ* | *xb* |
| Enrolled client and fresh server | *Yᵃ* | *Aʸ* | *ay* |

Each row agrees because multiplication of the exponents commutes. Keeping the rows in the specified order gives both participants the same input to key derivation. RFC 9807 also binds the exchange transcript and configured identities, derives separate authentication keys, and checks the server and client message authentication codes before accepting the session.[^exchange]

Now suppose the customer mistypes the password. The client cannot recover the expected authenticated credential, so it cannot complete this trace as the enrolled client. Suppose instead that a past password is disclosed months after a legitimate session. The table identifies the fresh contribution that an investigator would also need to recover to reconstruct that session’s key. This illustrates why erasing transient *x* and *y* matters to forward secrecy. Keeping them in a diagnostic dump changes the incident being analyzed.

The arithmetic table establishes agreement between honest computations. A security argument also has to account for malicious messages, secret exposure, the group assumptions and the complete transcript. Those are part of the protocol analysis. The instrument maker can use the table to review which component owns each private value, and use the published protocol and test vectors to review what its implementation actually sends.

## Account for the material in a breach

Imagine that the incident team finds a copied database backup and separate evidence that the authentication service was accessed. Its first job is to determine whether the OPRF seed was also exposed. With the complete relevant server state, an adversary can test password guesses offline. The original research’s precomputation guarantee makes the timing of this exposure significant. Work on a generic password list before learning the secret mapping cannot simply be reused as an already completed lookup for every newly stolen record.[^original]

That changes how the team describes the customer’s position. It can identify whether the reusable password was present in captured requests, whether the material needed to test guesses escaped, and whether old session secrets were retained. A statement that “the passwords were protected by OPAQUE” would leave all three questions unresolved. The useful incident record names the copied objects, the key custody arrangement and the interval of access.

OPAQUE runs its password-stretching work on the client. Argon2id, one supported choice, makes memory part of that cost. RFC 9106 describes memory, passes and parallelism as explicit parameters and supplies recommended profiles and test vectors.[^argon]

Consider a hypothetical portal profile allocating 64 MiB for one active derivation. Four simultaneous derivations reserve 256 MiB for those working areas alone. The calculation excludes the browser, application and other allocations. Serializing those four attempts lowers peak derivation memory to 64 MiB while increasing the last attempt’s wait. These figures are a resource-planning example. A product decision requires measuring the selected profile on the slowest supported device, including what happens if the operating system kills the tab partway through login.

For a calibration customer, success still looks ordinary. The portal accepts the login and returns the authorized records. For the operator, the change is measurable in the data flow. The password stays with the client, registration creates a recoverable credential, and each accepted login establishes a fresh authenticated session. The supporting evidence belongs in the implementation’s message tests, enrollment migration plan, client measurements and record of secret handling.

[^original]: Stanislaw Jarecki, Hugo Krawczyk and Jiayu Xu, [*OPAQUE: An Asymmetric PAKE Protocol Secure Against Pre-Computation Attacks*](https://eprint.iacr.org/2018/163), Eurocrypt 2018 and revised full version. See the introduction and strong-aPAKE security model. The instrument maker is an illustrative case.
[^opaque]: Daniel Bourdrez et al., [RFC 9807, *The OPAQUE Augmented Password-Authenticated Key Exchange (aPAKE) Protocol*](https://www.rfc-editor.org/rfc/rfc9807.html), July 2025, §§1–3 and 7.
[^oprf]: Alex Davidson et al., [RFC 9497, *Oblivious Pseudorandom Functions Using Prime-Order Groups*](https://www.rfc-editor.org/rfc/rfc9497.html), December 2023, §§3.1 and 3.3.1. The algebra in this article abstracts the specified group encodings and finalization.
[^recovery]: Bourdrez et al., [RFC 9807, §§3.2, 4.1 and 5.1](https://www.rfc-editor.org/rfc/rfc9807.html#section-4.1), on enrollment, envelope recovery and the registration record.
[^exchange]: Bourdrez et al., [RFC 9807, §§6.4.2–6.4.4](https://www.rfc-editor.org/rfc/rfc9807.html#section-6.4.2), on the three DH inputs, transcript and key confirmation. Section 10 discusses compromise assumptions.
[^argon]: Alex Biryukov et al., [RFC 9106, *Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*](https://www.rfc-editor.org/rfc/rfc9106.html), September 2021, §§3.1 and 4. The four-login memory calculation is illustrative. OPAQUE’s client-side stretching trade-off is described in RFC 9807 §10.8.
