---
title: "When Do 32 Zero Bytes Make a Valid Message?"
subtitle: "Two specifications announced three minutes apart give different answers about the same 32 bytes. The difference starts with what the receiver is checking."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
archive_date: "2023-12-22"
section: cryptography
tags: [ristretto255, prime-order-groups, oblivious-pseudorandom-functions]
excerpt: "22 December 2023 retrospective. Two specifications announced three minutes apart give different answers about the same 32 bytes. The difference starts with what the receiver is checking."
slug: 2023-12-22-ristretto255-identity
---

> **Archive retrospective for 22 December 2023.** Written on 5 December 2026 using sources available by the archive date. AI research draft for Guillaume Lauzier. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

At 18:05 UTC on 22 December 2023, the RFC Editor announced a specification for two mathematical groups, ristretto255 and decaf448. Three minutes later came a second announcement for a privacy protocol that could use either one. Read together, the documents pose an unusually concrete question. A client receives 32 zero bytes. Is that a valid message? The group specification accepts those bytes as the identity element of ristretto255. The privacy protocol requires its receiver to reject that element. Both decisions are correct, and an implementation needs to make them in that order.[^announcements][^oprf]

## Which points count as one element?

Many cryptographic proofs start by choosing a group with a prime number of elements. In such a group, pick any element except the identity and keep adding it to itself. Before returning to the identity, you will visit every element exactly once. That is a useful promise for a protocol built around secret scalar multiplication, the operation that adds a group element to itself a secret number of times.[^decaf]

The Edwards curve underlying ristretto255 has eight times as many points as the prime order a protocol wants. The factor eight is its *cofactor*. The corresponding factor for the curve underlying decaf448 is four. Both curves contain large prime-order subgroups. A designer could work with one of those subgroups and specify how to recognize its members. Mike Hamburg’s Decaf construction took another route. Several internal points can stand for one abstract group element. The rules for addition, comparison and encoding ensure that an application can work with that element consistently. Ristretto extends the approach to the cofactor-eight case.[^decaf][^group]

A small example shows what that buys. Start with the 28 integers from 0 to 27 and add them modulo 28. Treat two numbers as names for the same element when they have the same remainder after division by seven. This gives seven elements, each with four possible names. Suppose a handset adds the names 3 and 5, obtaining 8. A server chooses 10 and 19 as its names for the same inputs. Its sum is 29, which wraps to 1. Both devices put the canonical name 1 on the wire. The result holds for all 784 possible pairs of names because reducing modulo 28 changes a sum by a multiple of seven. This is a model of a quotient group. Real Ristretto encodings use different arithmetic.

## Two routes to the same 32 bytes

The distinction between two names and two elements also appears in the real formulas. Take the Edwards base point with coordinates `(x, y)`. The distinct point `(−x, −y)` represents the same ristretto255 generator. One of the specified equality tests compares the first point’s x-coordinate times the second point’s y-coordinate with the product the other way around. Here both products are `−xy`. A coordinate-by-coordinate comparison would give the wrong answer. Applying the published encoding formula separately to both points produces the same 32 bytes.[^encoding]

Appendix A of the RFC supplies the bytes for successive multiples of the generator. The table shows the first and last four bytes of each encoding for readability. The check used all 32 bytes in every comparison.[^vectors]

| Group element | First four bytes | Last four bytes |
| --- | --- | --- |
| Identity | `00000000` | `00000000` |
| Generator G | `e2f2ae0a` | `e08d2d76` |
| G + G | `6a493210` | `73a3b919` |
| G + G + G | `94741f5d` | `2a9d0259` |

There are two ways to reproduce the last line. Give a group library the published encoding of G, add G to itself, then add G again. Or ask the library to multiply its canonical generator by the scalar three. In a check using libsodium, both routes produced the full published encoding. Subtracting G from itself also returned 32 zero bytes. The specification gives decaf448 its own generator, its own arithmetic and 56-byte encodings. A peer therefore needs to know which group the protocol selected before it interprets incoming bytes.[^vectors][^group]

### What changes for decaf448?

A developer supporting the companion group can apply the same checks with a different set of fixtures. The decaf448 identity serializes to **56 zero bytes**. Its canonical generator is easy to recognize. Its encoding consists of 28 copies of the byte `66`, followed by 28 copies of `33`, in hexadecimal. Its double begins with `c898eb4f`. Appendix B publishes all 56 bytes of each vector. A test that sends the 32-byte ristretto255 identity to a decaf448 decoder must fail on length before it reaches any protocol-level identity check.[^decaf-vectors]

There is also a numerical boundary that length alone cannot test. Decaf448 represents a field element as a little-endian integer. Give its decoder the 56-byte representation of the field modulus, 2<sup>448</sup> − 2<sup>224</sup> − 1. The integer has the correct width but lies outside the permitted range. A decoder that simply reduced it modulo the field prime would convert it to zero and erase the distinction between this invalid encoding and the canonical identity. The specification checks the range before performing the group arithmetic.[^decaf-vectors]

Canonical encoding matters even when no one is trying to keep a group element secret. Imagine two implementations building a transcript of the same conversation. Each hashes the group elements in order along with the rest of the transcript. If they hash the internal coordinates above, their inputs differ even though the participants agreed on the mathematical value. Encoding the element first gives them identical input for that field. They still need to agree on the order of fields and how to distinguish one field from the next. The group settles one of those decisions for them.[^encoding]

## What the receiver still has to decide

Return to the client holding 32 zero bytes. The companion publication, RFC 9497, describes an oblivious pseudorandom function. A client blinds a value derived from its private input. A server applies its secret scalar, and the client removes the blinding to finish computing the function. This gives the client an output under the server’s key while hiding its input from the server. In the ristretto255 suite, the group decoder answers whether a string represents an element. The protocol then requires that a received element differ from the identity. Multiplying the identity by any scalar would simply return the identity.[^oprf]

That yields three distinct outcomes for a conformance test. The published generator is a valid, nonidentity group element. The all-zero string decodes successfully, then fails the protocol’s identity check. A string beginning with `01` followed by 31 zero bytes already fails ristretto255 decoding. The RFC includes that third case among its invalid encodings. A test suite accepting G and rejecting both other strings at a single undifferentiated entry point would leave the group decoder’s treatment of the identity untested. Tests for the group and tests for received protocol messages answer different questions.[^vectors][^oprf]

For anyone comparing two implementations of the December 2023 specifications, the most revealing check fits in one line. Subtract G from itself, serialize the answer, and hand those same bytes to the protocol’s message reader. A working implementation should produce a valid group element in the first operation and an input-validation error at the protocol boundary in the last. The group specification determines which mathematical value the bytes name. The protocol specification determines whether a participant can send it here.[^oprf]

[^announcements]: RFC Editor, December 22, 2023, [release announcement for RFC 9496](https://mailarchive.ietf.org/arch/msg/ietf-announce/KHfoVacemxs7ldZtkBnvkE7JcFQ/) and [release announcement for RFC 9497](https://mailarchive.ietf.org/arch/msg/ietf-announce/vAXxIAfzRyEePE9shqsvb5RV2Bw/). Both documents are Informational publications on the Internet Research Task Force stream.
[^decaf]: Mike Hamburg, [*Decaf: Eliminating Cofactors Through Point Compression*](https://eprint.iacr.org/2015/673), CRYPTO 2015. The integers modulo 28 are an original illustration of equivalence classes.
[^group]: Henry de Valence et al., [RFC 9496, §§1 and 3–6](https://www.rfc-editor.org/rfc/rfc9496.html#section-1), December 2023. The document specifies the group interface, group orders, encodings and treatment of internal representations.
[^encoding]: De Valence et al., [RFC 9496, §§4.3.2–4.3.3](https://www.rfc-editor.org/rfc/rfc9496.html#section-4.3.2). The two-representative calculation evaluates those formulas in the field of integers modulo 2<sup>255</sup> − 19.
[^vectors]: De Valence et al., [RFC 9496, Appendix A](https://www.rfc-editor.org/rfc/rfc9496.html#appendix-A), especially the generator multiples in A.1 and the invalid encodings in A.2. The article’s independent check used libsodium 1.0.18 for group operations on public inputs.
[^oprf]: Alex Davidson et al., [RFC 9497, §§2.1, 3.3 and 4.1](https://www.rfc-editor.org/rfc/rfc9497.html#section-4.1), December 2023. The ristretto255 suite uses SHA-512 and adds an identity check when deserializing a group element.
[^decaf-vectors]: RFC 9496, [§5.3.1, decaf448 decoding](https://www.rfc-editor.org/rfc/rfc9496.html#section-5.3.1) and [Appendix B, decaf448 test vectors](https://www.rfc-editor.org/rfc/rfc9496.html#appendix-B), December 2023.
