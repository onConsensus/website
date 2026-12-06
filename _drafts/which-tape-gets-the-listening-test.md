---
title: "Which Tape Gets the Listening Test?"
subtitle: "A public test vector shows exactly how to verify a draw, down to the byte that selects one of eight recordings."
author: guillaume-lauzier
date: 2026-12-07 00:02:00 +0300
section: cryptography
tags: [verifiable-random-functions, randomness, verification]
excerpt: "Replay a cryptographic draw from RFC 9381, then examine the one question a correct proof leaves to the archive’s work records. Who chose the eight tapes?"
license: CC-BY-SA-4.0
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

Eight tapes have come back from digitization. The sound archive can pay someone to listen all the way through one of them. A file can open and play its first minute even when the recording cuts off halfway through the second side. The archive wants the public to know which job got the listening test and how it was chosen. Suppose the contractor posts a notice identifying tape D and attaches a cryptographic proof. What could a donor check at home?

There are two records worth asking for. One is the draw receipt, which gives a reader everything needed to calculate a letter. The other is the work sheet that assigned recordings to letters A through H. A visitor who has only the receipt can check some surprisingly fine details, down to whether the contractor treated two printed characters as one byte. The work sheet answers a question that no amount of checking that byte can settle.

## What goes into the verifier

A verifiable random function, or VRF, gives the holder of a secret key a reproducible output for a particular input. The key holder can also produce a proof. A reader runs the verification procedure for the named VRF system with the public key, the input bytes and the proof. If the check succeeds, the procedure returns the output bytes. This means the donor can recover the number used for selection even if the announcement leaves it out.[^verify]

The word *random* deserves some care. With a properly generated secret key, an outsider who has neither the proof nor the output for a fresh input should be unable to distinguish its output from random bytes under the scheme’s assumptions. The holder of the secret key can evaluate it as soon as the input is known. A second property, *uniqueness*, means that for a fixed key and input it should be computationally infeasible to produce acceptable proofs for two different outputs. A protocol that needs this guarantee even for a maliciously generated key must follow the RFC’s requirements for the chosen construction, including public-key validation where required.[^properties]

## A draw you can reproduce

RFC 9381 supplies a public test case small enough to use as a receipt. Take Example 17 in Appendix B.3 and its named suite, `ECVRF-EDWARDS25519-SHA512-TAI`. Copy the public key `PK`, the input `alpha` and the proof `pi` from that example. Join the wrapped hexadecimal lines in each field and decode each pair of digits as one byte. The input is the single byte `0x72`, the ASCII letter **r**. The example also publishes its secret key for implementers who want to test proof generation. A reader checking this receipt needs only the public fields.[^vector]

Replaying the RFC verification steps on those fields gives a 64-byte output beginning `eb444066` and ending `373a5031`. There is a simple cross-check on input handling. Supply the two ASCII characters **72** as the input and keep the original proof. This time verification fails. Both results can be checked with an implementation of the specified suite using its verification operation.[^verify][^vector]

For the archive’s illustrative rule, read the **first decoded output byte**, divide it by eight and use the remainder as an index into A through H, starting at zero. The first byte is hexadecimal `eb`, or 235. Eight goes into 235 twenty-nine times with three left over. Positions zero, one, two and three hold A, B, C and **D**. Each of the eight positions has exactly 32 possible first-byte values out of 256, so this conversion adds no bias to a uniform byte. In Python, if the verifier returns a byte string called `beta`, the selection is `"ABCDEFGH"[beta[0] % 8]`.

Suppose a second program reports F from the very same proof. Check what it divided. The first character of the printed hexadecimal output is **e**, whose ASCII value is 101. Divide 101 by eight and the remainder is five, the position of F. A reviewer can now locate the discrepancy after proof verification, in the few lines that read the result. The eight-tape interpretation and both letter calculations are illustrations. The RFC supplies the cryptographic vector.

## What made D the right recording?

Imagine two work sheets on the archive’s desk. One sorts transfers by accession number, which identifies a recording. The other sorts them by completion time, which identifies when the contractor finished the work. D can mean a different tape on each sheet. A donor could verify the proof and still need the dated inspection rule to decide which tape to ask for.

For a real inspection, the archive could identify the batch in its work orders, fix the ordering and the verification key, and record exactly how those records determine the draw input. The accession clerk could send the signed work sheet directly to the donor as part of the ordinary intake process. That independent record matters because the contractor can already know the result for any batch identifier in its possession. A date on the later draw announcement establishes when outsiders heard about D. It says little about when the contractor learned the letter. The one-byte input in the RFC serves as a test fixture. The published test key would give everyone advance knowledge of the result.

The donor can then ask the archive to play D and show the listening report against its accession number. If side two ends abruptly, there is a specific transfer to revisit. If it plays through, the archive has evidence about one inspected tape. Seven recordings are still waiting on the shelf.

[^verify]: RFC 9381, [section 2, VRF algorithms](https://www.rfc-editor.org/rfc/rfc9381.html#section-2) and [section 5.3, ECVRF verification](https://www.rfc-editor.org/rfc/rfc9381.html#section-5.3).

[^properties]: RFC 9381, [sections 3.1–3.4, uniqueness and pseudorandomness](https://www.rfc-editor.org/rfc/rfc9381.html#section-3.1) and [section 7.1.1, guarantees under malicious key generation](https://www.rfc-editor.org/rfc/rfc9381.html#section-7.1.1).

[^vector]: RFC 9381, [Appendix B.3, Example 17](https://www.rfc-editor.org/rfc/rfc9381.html#appendix-B.3) and [section 5.5, ciphersuite definitions](https://www.rfc-editor.org/rfc/rfc9381.html#section-5.5).
