---
title: "What Survives a Repeated Nonce?"
subtitle: "A weather station restores yesterday’s counter. Four encrypted records show which repeats are visible and why the archive needs its own record of arrivals."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
archive_date: "2019-04-18"
section: cryptography
tags: [authenticated-encryption, aes-gcm-siv, nonces]
excerpt: "18 April 2019 retrospective. A weather station restores yesterday’s counter. Four encrypted records show which repeats are visible and why the archive needs its own record of arrivals."
slug: 2019-04-18-aes-gcm-siv-repeated-nonce
---

> **Archive retrospective for 18 April 2019.** Written on 5 December 2026 using sources available by the archive date. AI research draft for Guillaume Lauzier. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A weather station loses power halfway through writing its morning observations. When it restarts, the instruments recover, the encryption key is still on disk, and the counter used to label outgoing records has rolled back by one. The next transmission uses yesterday’s key and a nonce the station has already used. The archive may store both records for decades. What can someone comparing those records learn?

On 18 April 2019, the RFC Editor announced RFC 8452. Its authors, Shay Gueron, Adam Langley and Yehuda Lindell, specified two authenticated encryption algorithms designed for accidents like this one. Both take a 96-bit nonce, a public value normally chosen afresh for each encryption under a key. One uses AES-128 and the other AES-256. The station’s counter is an illustrative source of nonces. The difficult question is what survives when the source repeats itself.[^announcement][^aead]

## Why a reset matters

A record has two audiences. The person running the archive needs the observation. A router may need the station identifier to deliver it. Authenticated encryption with associated data lets the sender encrypt the first field and authenticate the second while leaving it readable. The recipient supplies the same associated data when opening the record. A successful check establishes that the data and encrypted contents belong together under the shared key. Anyone who holds that key can produce an authentic record, so a shared key across a fleet does little to identify which station originated one.[^interface]

With conventional AES-GCM, nonce uniqueness under each key is part of the security contract. A repeated nonce can undermine both confidentiality and authenticity. A counter that increases in memory is only as reliable as its recovery procedure. A fresh encryption key changes the scope of the uniqueness requirement. Restoring a snapshot that contains both the old counter and the old key restores exactly the combination a designer wanted to avoid.[^gcm]

AES-GCM-SIV takes its name from a *synthetic initialization vector*. An earlier SIV design had already specified how to derive an encryption starting value from the data being protected. The 2019 construction derives two working keys from the master key and nonce. One authenticates the record’s inputs using the polynomial hash POLYVAL. The other is an AES key. The algorithm hashes the associated data, plaintext and their encoded lengths, mixes in the nonce, and encrypts the resulting block to create a tag. That tag also determines the starting counter for encrypting the plaintext. Changing the observation can therefore change the starting counter even when the external nonce stays the same.[^siv][^construction]

## Four records with one nonce

The first check is small enough to compare byte for byte. In the AES-128 test vectors, take a key consisting of byte 01 followed by fifteen zero bytes and a nonce of byte 03 followed by eleven zero bytes. Encrypt eight plaintext bytes, 01 followed by seven zeros, with empty associated data. The eight encrypted bytes are `b5d839330ac7b786`. Appending the sixteen-byte tag gives a 24-byte result. An empty observation also yields a sixteen-byte tag. Those two published cases provide independent reference points for the following original example.[^vectors]

Keep that public test key and nonce. Encode each five-letter status and station label below as ASCII. The table prints all five encrypted payload bytes, before the tag, which keeps the rows easy to compare. The reported equality checks cover the complete 21-byte result, including its tag.

| Record | Status | Associated data | Encrypted payload |
| --- | --- | --- | --- |
| 1 | READY | station-03 | `a54bf844f0` |
| 2 | READY | station-03 | `a54bf844f0` |
| 3 | PAUSE | station-03 | `bc51800819` |
| 4 | READY | station-04 | `2594da151b` |

The first two complete records match exactly. Of the six possible pairs in this table, that is the only match. The third record changes the observation while keeping its length. The fourth keeps the observation and changes the authenticated label. A receiver presented with the first record and the fourth record’s label gets an authentication failure. A receiver presented with the first record twice can authenticate it twice. Recording which observations have already arrived is a job for the archive.

If a public station log identifies record 1 as its READY report, a reader of the encrypted archive can recognize record 2 as another copy of those same inputs under the same key and nonce. A reader who lacks that outside information can still recognize a repeat. A pair of unequal records leaves more possibilities open. The different encrypted payload in row 4 came from the same status as row 1. This distinction matters to a station that transmits only a handful of possible states. The timing and frequency of repeats can be informative in their own right.[^limits]

## Paying for the second pass

The sender needs the complete observation to calculate the tag before it can encrypt the first payload byte. For a five-letter status, two passes are cheap. For a continuous instrument feed, the station needs a boundary at which it can finish one record and start the next. Smaller records limit buffering, but each costs another sixteen-byte tag. If the archive must detect missing or reordered chunks, its record format must also give the recipient a way to verify the sequence and recognize a completed observation. The receiver must withhold decrypted bytes from its consumer until authentication succeeds.[^construction][^limits]

Consider a one-mebibyte observation. One record adds a 16-byte tag. Splitting it into 256 records of 4,096 bytes adds 4,096 bytes of tags, or 4,080 more bytes than the single record. These counts exclude nonces, headers and the station label. In return, the receiver can verify the first 4,096-byte portion before the last portion arrives. It still needs the promised total length or an authenticated end marker to distinguish a complete observation from an incomplete sequence of individually valid records.[^construction]

The RFC also puts numbers on its use of the word *resistant*. One example in §9 assumes fewer than 64 bytes of associated data per message, a maximum of 256 uses of any given nonce with one key, and no more than 2²⁹ messages of at most 1 GiB each under that key. The example bounds the encryption distinguishing advantage at 2⁻³². That quantity describes a formal confidentiality experiment. It gives no estimate of how often the station will reboot or how likely its software is to recognize a repeated report.[^limits]

Changing the nonce policy changes the arithmetic. Suppose the station chooses independent uniform 96-bit nonces for 2³² records under one key. There are *n(n − 1)/2* pairs for *n* records. Each pair matches with probability 2⁻⁹⁶, giving an expected number of matching pairs just under 2⁻³³. A restored counter can repeat immediately regardless of that calculation. The RFC gives security bounds parameterized by traffic volume, message length and nonce repetition. Its authors recommend fresh nonces and discourage a fixed value. For the station operator, the useful property is that a restart has a comprehensible privacy cost. The archive can accept an authentic observation after recovery while still having to account for the equality, length and timing visible in its records.[^limits]

[^announcement]: RFC Editor, [announcement of RFC 8452](https://mailarchive.ietf.org/arch/msg/ietf-announce/jSEf2I_5jYgyJSni8ZIty_kLLxI), 18 April 2019 at 00:02 UTC. The document is an Informational RFC on the Internet Research Task Force stream.
[^aead]: S. Gueron, A. Langley and Y. Lindell, [RFC 8452, §§1 and 6](https://www.rfc-editor.org/rfc/rfc8452.html#section-6), April 2019.
[^interface]: D. McGrew, [RFC 5116, §2, the AEAD interface](https://www.rfc-editor.org/rfc/rfc5116.html#section-2), January 2008.
[^gcm]: D. McGrew, [RFC 5116, §§3.1 and 5.1.1](https://www.rfc-editor.org/rfc/rfc5116.html#section-5.1.1), on nonce allocation and reuse in AES-GCM.
[^siv]: D. Harkins, [RFC 5297, §§1.3 and 3](https://www.rfc-editor.org/rfc/rfc5297.html#section-1.3), October 2008, on the earlier SIV construction.
[^construction]: Gueron, Langley and Lindell, [RFC 8452, §§3–5](https://www.rfc-editor.org/rfc/rfc8452.html#section-4), and their [*AES-GCM-SIV: Specification and Analysis*](https://eprint.iacr.org/2017/168), first published in 2017.
[^vectors]: Gueron, Langley and Lindell, [RFC 8452, Appendix C.1](https://www.rfc-editor.org/rfc/rfc8452.html#appendix-C.1). The station records are independent illustrative calculations.
[^limits]: Gueron, Langley and Lindell, [RFC 8452, §9](https://www.rfc-editor.org/rfc/rfc8452.html#section-9), on verification before release, nonce choices and usage bounds.
