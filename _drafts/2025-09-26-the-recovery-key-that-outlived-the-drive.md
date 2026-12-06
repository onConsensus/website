---
title: "The Recovery Key That Outlived the Drive"
subtitle: "A storage team retires an encrypted volume. Its recovery records determine how much of the volume can still be read."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2025-09-26"
section: cryptography
tags: [cryptographic-erasure, key-management, storage]
excerpt: "26 September 2025 retrospective. A worked example follows three generations of data keys through an archive retirement and separates command success from a defensible sanitization record."
slug: 2025-09-26-the-recovery-key-that-outlived-the-drive
---

> **Archive retrospective for 26 September 2025.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A technician is ready to return a leased storage appliance. Its volumes contained encrypted records. A tool reports that the active wrapping key has been erased. The disaster recovery team, meanwhile, keeps a successful test from six months earlier showing that it could restore the old volumes after losing access to the appliance. Both teams can have accurate records. Before the appliance leaves custody, someone has to explain what the recovery team was able to restore, and with which keys.

On 26 September 2025, the US National Institute of Standards and Technology issued the second revision of its *Guidelines for Media Sanitization*. The guide describes cryptographic erase as a way to make access to encrypted data infeasible through sanitization of the keys needed to read it. Revision 2 gives particular attention to keys outside the storage device, the quality of the cryptographic implementation, and the evidence used to accept a completed sanitization operation. Those details matter whenever the organization that operates storage depends on another organization to keep its recovery copies.[^publication][^erase]

## What is the target of an erase?

A data-encryption key protects the bytes on storage. A wrapping key can protect copies of that data key, allowing an organization to keep the encrypted copy alongside the data. A working system may also hold a data key directly in memory while it serves reads. These are different objects with different lifetimes. An inventory entry labelled “storage key” is too vague to show which one the appliance removed.[^erase]

Recovery is a deliberate system feature. NIST's key management guidance describes circumstances in which organizations back up or archive decryption keys to maintain access for as long as they need the information. In an availability exercise, an independent copy is evidence that the design worked. In a retirement exercise, the same copy can preserve access to the ciphertext. The dates on both records matter because a recovery plan written for an earlier key generation can remain effective after the production key changes.[^backup]

## Worked case: three generations in one volume

Assume a fictional archive stores 24 equally sized encrypted segments on one volume. Key A protects the first twelve segments, key B the next eight, and key C the last four. All sensitive bytes were encrypted from their first write after provisioning. Each segment uses exactly one of these keys. All three data keys have copies wrapped by the production key W. A separately controlled recovery system also holds A and B in a form it can restore independently of W. The exercise assumes the inventory is complete, that no one retained extra plaintext, and that no unwrapped live data keys remain after retirement.

| Generation | Segments | Recovery system can supply the data key after W is sanitized |
| --- | ---: | --- |
| A | 12 | Yes |
| B | 8 | Yes |
| C | 4 | No route in this inventory |

Suppose every copy of W is successfully sanitized. The normal service loses its route to all 24 segments. The recovery team can still supply keys for twenty of them, or five sixths of the volume by byte count under the equal-size assumption. The remaining four have no identified recovery path. That is a conditional statement about the inventory. It supplies no direct evidence of the cryptographic module's behavior, and it cannot justify releasing the whole volume while twenty segments remain readable.

A policy might require retaining A and B until an agreed date so that a different, authorized copy can still be read. In that situation, erasing those shared key generations simply to return one appliance could make retained records inaccessible. For this case, the media owner has to keep custody or select a suitable sanitization technique for the retiring medium that preserves the recovery obligation elsewhere. The choice begins with the records that must remain recoverable and the medium whose custody is about to change. Counting completed key operations answers neither question.[^erase]

## What the acceptance record has to say

NIST distinguishes verification of the operation from validation of its adequacy. An operator can verify the command result, device identity and reported errors. A reviewer can then decide whether those facts, together with the history of encryption and external keys, support the intended disposition. The operator in this example can record a successful operation on W and the reviewer can still decline to release the volume. The discrepancy identifies an unresolved recovery path rather than a defective command.[^assurance]

The earlier history of the medium also matters. If it held sensitive plaintext before encryption was enabled and after its last suitable sanitization, that plaintext has no dependence on A, B, C or W. Resolving every key reference would leave a different question about those prior writes. The guide makes that history a condition of relying on cryptographic erase. For this archive, a release record needs a named medium, a period of encryption coverage, the relevant key generations, and a disposition for the recovery exceptions. A count of erased keys becomes meaningful once it can be traced back to the data being released.[^erase]

[^publication]: NIST, [SP 800-88 Revision 2 publication record](https://csrc.nist.gov/pubs/sp/800/88/r2/final), document history entry for the final release on 26 September 2025.
[^erase]: Ramaswamy Chandramouli and Eric A. Hibbard, [*Guidelines for Media Sanitization*, NIST SP 800-88 Rev. 2](https://doi.org/10.6028/NIST.SP.800-88r2), September 2025, §§3.2.1–3.2.5 on applicability, wrapped or external keys, implementation quality and traceability.
[^backup]: Elaine Barker, [*Recommendation for Key Management: Part 1 – General*, NIST SP 800-57 Part 1 Rev. 5](https://doi.org/10.6028/NIST.SP.800-57pt1r5), May 2020, §§8.2.2 and 8.3.1 and Appendix B.3.4 on recovery, archiving and symmetric data-encryption keys.
[^assurance]: NIST, [SP 800-88 Rev. 2, §§4.5–4.6 and Appendix C](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-88r2.pdf#page=33), September 2025, on verification, validation, documentation and the sample certificate.
