---
title: "How to Read One Record Without Revealing Which One"
subtitle: "Two copies of a tram timetable hide which stop a rider looks up. Apple’s caller ID service shows what else a private lookup has to protect."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [private-information-retrieval, learning-with-errors, privacy]
excerpt: "Two copies of a tram timetable hide which stop a rider looks up. Apple’s caller ID service shows what else a private lookup has to protect."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A tram rider looks up the next departure from a stop outside a clinic. The timetable is public. The stop the rider chose, and the pattern made by looking it up every Tuesday, may be personal. Encrypting the connection protects the request on its way to the timetable service. The service still receives the stop identifier. Private information retrieval (PIR) asks whether the service can return the right entry while keeping that identifier secret even from the computer doing the lookup.[^pir-original]

Downloading the timetable and searching it on the phone accomplishes exactly that. For a small timetable it also works offline, making it a serious baseline. The question gets more interesting when the database grows or changes frequently. Can the phone download less, and what must the service do in exchange?

## Two replicas and four status bytes

Suppose two independently operated servers each hold the same four stop records. Each record is one byte of status flags. The phone wants the third stop, Cedar. It draws a fresh, uniformly random four-bit mask, which happens to be `1101`, and sends it to server A. To prepare the mask for server B it flips only the third bit, giving `1111`. Read both masks from left to right, starting with Lake. Each server returns the bitwise exclusive OR (XOR) of the records selected by its mask. XOR adds each bit position modulo two, so two copies of the same byte cancel.

| Stop in database order | Stored byte | Selected by A | Selected by B |
| --- | --- | --- | --- |
| Lake | `00101101` | 1 | 1 |
| Market | `01010011` | 1 | 1 |
| Cedar | `10100110` | 0 | 1 |
| Port | `01111001` | 1 | 1 |
| XOR reply | | `00000111` | `10100001` |

XOR the two replies and the result is `10100110`, Cedar’s status byte. Lake, Market and Port each contributed twice. Cedar would also survive if its bit had started at 1 in A’s mask and flipped to 0 in B’s. That gives a correctness argument for every possible mask and target.

Why can B safely receive `1111`, a request for every row? For *each* possible target, exactly one of the 16 equally likely starting masks would produce that message. The probability of observing it is therefore 1/16 regardless of the stop. The same reasoning holds for any message at B, and A receives the uniform starting mask itself. Knowing the protocol, timetable and returned XOR gives either server no more evidence about the target than it had before the lookup. Even unlimited computing power leaves those probabilities identical.[^pir-original]

The privacy argument specifies how much of the conversation one party sees. Anyone with both masks can XOR them to obtain `0010`, identifying Cedar. Two nominally separate servers feeding complete query logs into the same monitoring service would give that service both halves. The correctness argument has a different dependency. If only B updates Lake’s status while the phone makes this lookup, the old and new Lake bytes fail to cancel. Agreeing on a common database version matters even when Cedar’s own record has stayed the same.

## What the phone and the servers pay

For *n* records of *b* bits each, this layout sends two *n*-bit masks and receives two *b*-bit replies. That is 24 bits in our example, versus 32 to send the whole table, excluding protocol headers. For one-bit records the same layout would send more than the entire database. Each server also processes about half the records on average, so the amount of work grows with the database.

Rearranging one million one-bit records into a 1,000-by-1,000 grid changes the bill. The phone masks its desired *column* using two 1,000-bit queries. Each server applies its mask to every row separately and returns 1,000 parity bits. Combining the replies yields the desired column, from which the phone reads the desired row locally. Total traffic is 4,000 bits, and the row number never leaves the phone. This example also reveals a second design question. The client gets 999 other bits in that column. Ordinary PIR promises privacy for the reader’s choice. An operator selling access to individual records would need an additional guarantee about what the reader can learn.[^pir-original]

## A single server can do the arithmetic

In the classic single-server model with perfect privacy, arbitrary data and no advance download, the communication required to retrieve one bit scales with the entire database. In 1997, Eyal Kushilevitz and Rafail Ostrovsky obtained sublinear communication by changing the security assumption. Under the quadratic residuosity assumption, a computationally bounded server cannot reliably distinguish the queries for two candidate positions. That result established that one database operator can suffice. It left open the practical question of how much computation a lookup consumes.[^pir-single]

SimplePIR, a research system presented in 2023, gives that question concrete numbers. It arranges the database as a matrix. To select a column, the phone encodes a vector with a single 1 in that column and conceals it using fresh randomness and a small error term. The server multiplies the entire database matrix by the concealed vector. With its secret and a previously downloaded, database-dependent *hint*, the phone can cancel the masking term and round to recover the desired entry. Privacy relies on the learning-with-errors assumption. The multiplication still touches the database for each lookup.[^pir-simple]

For the paper’s roughly 1 GB database of one-bit entries, SimplePIR required a 121 MB hint and 242 KB of combined traffic per subsequent lookup. Its companion design, DoublePIR, reduced the hint to 16 MB and increased the traffic per lookup to 345 KB. Those figures come from the authors’ evaluation. A phone making one lookup per database version bears the hint cost almost entirely for that lookup. A phone making a thousand lookups against the same version spreads the hint over all thousand. Updates affect that accounting because part of the preprocessing depends on the database contents.[^pir-cost]

## What a caller-ID service has to hide

Apple’s Live Caller ID Lookup gives these distinctions a practical setting. The device can ask a provider about an incoming number to retrieve identity or blocking information. Apple documents three separate mechanisms. Keyword PIR conceals the number from the provider. Oblivious HTTP relays conceal the client’s IP address from that provider. Privacy Pass lets the provider authorize a query without attaching the user’s account identity to it. The word *keyword* matters here. Callers have phone numbers, so an application needs a private way to look up that key in its database. Sending the number to an ordinary index service to discover its row would already disclose it.[^pir-apple]

A timetable service faces the same kinds of decisions. A public endpoint for each tram line tells the operator which line the rider selected, even if PIR hides the stop within that line. A publisher can sign the stop identifier, status and validity period together, allowing the phone to check the issuer, spot a substituted stop and reject expired information. The mathematics of the two XOR replies establishes one precise fact about observability. Whether a rider can use the timetable privately also depends on where the request goes, what travels alongside it, and which database version supplies the answer.

[^pir-original]: Benny Chor, Oded Goldreich, Eyal Kushilevitz and Madhu Sudan, [*Private Information Retrieval*](https://www.wisdom.weizmann.ac.il/~/oded/p_pir.html), FOCS 1995 and JACM 1998. The replicated-database model and single-database lower bound motivate the examples. Stop names, byte values and the grid calculation are illustrative.
[^pir-single]: Eyal Kushilevitz and Rafail Ostrovsky, [*Replication Is Not Needed*](https://web.cs.ucla.edu/~rafail/PUBLIC/34.pdf), FOCS 1997, abstract and §1.1.
[^pir-simple]: Alexandra Henzinger, Matthew M. Hong, Henry Corrigan-Gibbs, Sarah Meiklejohn and Vinod Vaikuntanathan, [*One Server for the Price of Two*](https://www.usenix.org/system/files/usenixsecurity23-henzinger.pdf), USENIX Security 2023, §4 and Figure 2.
[^pir-cost]: Henzinger and colleagues, [USENIX Security 2023 paper](https://www.usenix.org/system/files/usenixsecurity23-henzinger.pdf), §3.2, Remark 3.1 on updates, and §8.1, Table 8 on offline and online traffic.
[^pir-apple]: Apple Developer Documentation, [*Understanding how Live Caller ID Lookup preserves privacy*](https://developer.apple.com/documentation/identitylookup/understanding-how-live-caller-id-lookup-preserves-privacy), sections on IP addresses, anonymous authentication and incoming numbers.
