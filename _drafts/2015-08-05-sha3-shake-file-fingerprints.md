---
title: "Why Two 256-Bit Fingerprints Can Disagree"
subtitle: "Two archivists follow the SHA-3 standard and get different fingerprints for the same file. Three bytes reveal the choice their catalog left out."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
archive_date: "2015-08-05"
section: cryptography
tags: [sha-3, shake, hash-functions]
excerpt: "5 August 2015 retrospective. Two archivists follow the SHA-3 standard and get different fingerprints for the same file. Three bytes reveal the choice their catalog left out."
slug: 2015-08-05-sha3-shake-file-fingerprints
---

> **Archive retrospective for 5 August 2015.** Written on 5 December 2026 using sources available by the archive date. AI research draft for Guillaume Lauzier. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A digital archive receives a box of disks and a catalog that reserves 32 bytes for each file’s fingerprint. In August 2015, two archivists could have opened the newly released SHA-3 standard, chosen a function with “256” in its name, and filled that column with completely different values for the same disk image. Each could have followed the specification exactly. The catalog recorded the width but left out the function name.[^release][^fips]

On 5 August, the US National Institute of Standards and Technology announced FIPS 202. In 2007 it had opened a competition for a new hash algorithm. In 2012 it chose Keccak from five finalists. The agency still considered SHA-2 suitable for use in 2015. Adding a family built on a different design gave systems a second foundation without forcing anyone to relabel existing hashes. The final standard also gave protocol designers a new interface. Alongside four functions with fixed output lengths, it defined two that could return as many bits as the caller requested.[^competition][^release]

## Where the extra bytes come from

In a presentation at Eurocrypt in Istanbul in 2008, Guido Bertoni, Joan Daemen, Michaël Peeters and Gilles Van Assche drew a *sponge* as a state with two parts. One part meets the input and output. The other part participates in the internal transformation. The drawing explains how a finite state can accept a file of arbitrary size and then produce an output longer than that state.[^sponge]

Take SHA3-256. Its state has 1,600 bits. Of these, 1,088 bits, or 136 bytes, form the *rate*, the portion through which a block enters or leaves. The other 512 bits form the *capacity*. For each padded input block the function XORs the block into the rate portion and applies a 24-round permutation to the entire state. The capacity portion therefore changes as the file is processed. Once the final block has been absorbed, the function can read from the rate portion. SHA3-256 takes 32 bytes and is done.[^fips]

SHAKE256 uses the same state size, rate, capacity and permutation. It adds a different suffix to the message before padding. That convention, called *domain separation*, tells the two uses of the permutation apart even for identical incoming bytes. After absorbing the final block, SHAKE256 can return all 136 bytes available at that stage. If the caller asks for byte 137, it applies the permutation again and starts reading the next block of output. It can continue in the same way. The message has already been read in full.[^fips]

## Three bytes that settle a catalog dispute

Suppose the archivists test their readers on a file containing exactly the three bytes `61 62 63` in hexadecimal, the letters *abc* with no newline. The following table shows the first eight output bytes in hexadecimal. The experiment specifies the requested length separately so a reader can reproduce the complete outputs.

| Function and requested output | Input bytes | First eight output bytes |
| --- | --- | --- |
| SHA3-256, 32 bytes | `61 62 63` | `3a985da74fe225b2` |
| SHAKE256, 16 bytes | `61 62 63` | `483366601360a877` |
| SHAKE256, 32 bytes | `61 62 63` | `483366601360a877` |
| SHA3-256, 32 bytes | `61 62 63 0a` | `855e77bb9d8fc068` |

There are three different explanations to keep straight when reconciling these entries. The first two rows disagree because the functions encode their domains differently. Rows two and three agree because a SHAKE output is a stream for a given message. All sixteen bytes of the shorter result are the beginning of the longer one. The last row explains a more ordinary failure. An editor that saves a trailing line feed has created a four-byte file. Its fingerprint gives the archivist a way to detect that one-byte difference.[^fips]

This also matters if the catalog has a compact view and a full view. One can display a prefix of a longer identifier and document that choice. Two systems that request different lengths of SHAKE output for the same input will share that prefix by construction. A protocol that needs independent values for two distinct purposes must distinguish those purposes in its inputs. Simply asking for a different length leaves the shorter value wholly predictable from the longer one.

### The file that exactly fills a block

A second input catches an implementation mistake that *abc* cannot. Give SHA3-256 a file of 135 copies of the byte `61`. One byte remains in the 136-byte rate block. FIPS 202 packs the function suffix and final padding into that last byte, `86` in hex. For SHAKE256 the byte is `9f`. Now give each function 136 copies of `61`. The file fills the block exactly, so the entire padding goes into a second block. Its first byte is `06` for SHA3-256 or `1f` for SHAKE256, and its last byte is `80` in both cases.[^fips]

The first eight bytes of the SHA3-256 digest change from `8094bb53c44cfb1e` to `3fc5559f14db8e45`. An archivist can keep these two short input descriptions alongside the three-letter example. Together they check the choice of function, preservation of the file’s exact length, and handling of a full input block. The padding belongs to the hash computation. It never becomes part of the archived file.

## How long should a fingerprint be?

A collection that controls the format can make a deliberate choice about width. For a *d*-bit idealized output there are 2<sup>d</sup> possible values. Among *n* independently distributed fingerprints there are *n(n−1)/2* pairs that might match. At around 2<sup>d/2</sup> entries the chance of some matching pair becomes appreciable. This is a statement about finding any pair. Someone trying to match a particular preselected fingerprint faces a different problem.[^strength]

For 16 bytes of SHAKE256 output, the generic collision strength is therefore about 64 bits. Asking for 32 bytes brings that figure to 128 bits, and 64 bytes reaches the function’s 256-bit collision-strength ceiling. A catalog that prints only eight bytes, as the table does for legibility, displays 64 bits and offers about 32 bits of generic collision strength if those displayed values alone decide a match. A catalog can keep the full value for verification and show the abbreviation to help a reader find the entry.[^strength]

There is one last decision before a fingerprint belongs in a catalog. Who supplied the value against which the archive will compare its copy? Anyone can hash a disk image, including the person who supplied it. A separately authenticated catalog lets a second institution check the bytes against a trusted record. The catalog entry needs the function name, the output length and an unambiguous description of the bytes that were hashed. With those details, two archivists can disagree about where a disk came from while still settling whether they hold the same file.

[^release]: NIST, [*NIST Releases SHA-3 Cryptographic Hash Standard*](https://www.nist.gov/news-events/news/2015/08/nist-releases-sha-3-cryptographic-hash-standard), 5 August 2015. The [same-day notice of approval](https://csrc.nist.gov/news/2015/announcing-approval-federal-information-processin) also identifies the Federal Register announcement.
[^competition]: NIST, [*Third-Round Report of the SHA-3 Cryptographic Hash Algorithm Competition*](https://csrc.nist.gov/pubs/ir/7896/final), November 2012, and [announcement of Keccak’s selection](https://www.nist.gov/news-events/news/2012/10/nist-selects-winner-secure-hash-algorithm-sha-3-competition), 2 October 2012.
[^fips]: NIST, [*FIPS 202, SHA-3 Standard*](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.202.pdf), August 2015, §§3–6 and Appendix B. The table is an original calculation for the indicated input bytes.
[^sponge]: Guido Bertoni, Joan Daemen, Michaël Peeters and Gilles Van Assche, [*On the Indifferentiability of the Sponge Construction*](https://iacr.org/conferences/eurocrypt2008/sessions/GillesVanAssche_20080415.pdf), Eurocrypt, Istanbul, 2008, slides 4–7.
[^strength]: NIST, [*FIPS 202*](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.202.pdf), Appendix A, Table 4 and §A.2. The numerical examples apply its collision-strength bounds to the catalog’s possible display lengths.
