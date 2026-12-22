---
title: "Which Key-Wrap Algorithm Made This 24-Byte Backup?"
subtitle: "Two standardized AES modes produce the same length from the same 16-byte input. A restore test shows what the inventory has to remember."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: [aes, key-management, interoperability, experiments]
slug: experiment-wrapped-key-lengths
excerpt: "An import routine sees <span data-result='wrapped-key-lengths:excerpt-bytes'>24 bytes</span> of wrapped key material. <span data-result='wrapped-key-lengths:excerpt-lengths'>Forty input lengths</span> and <span data-result='wrapped-key-lengths:excerpt-vectors'>three published test vectors</span> show which decisions it can make from those bytes and which belong in the backup format."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A team rehearsing a key-store migration finds a <span data-result="wrapped-key-lengths:intro-bytes">24-byte</span> value in an old inventory. The accompanying record says AES, identifies the wrapping key and gives the original length as <span data-result="wrapped-key-lengths:intro-input">16 bytes</span>. That sounds like enough information to write the importer. Yet two standard key-wrap algorithms, given that same wrapping key and the same <span data-result="wrapped-key-lengths:intro-same-input">16 input bytes</span>, both returned <span data-result="wrapped-key-lengths:intro-returned">24 bytes</span> in our experiment. Their ciphertexts differed. Which decoder should the importer call?

The team in this example is fictional. The ambiguity comes from two real formats. AES Key Wrap (KW) protects key material whose length is a multiple of eight bytes and at least sixteen bytes. AES Key Wrap with Padding (KWP) also handles shorter and unaligned values. They overlap at the lengths of widely used AES keys. The reader of an inventory therefore needs to know which wrapping convention the writer used. [^kw][^kwp]

## What forty restores revealed

We gave KWP one public fixture at each plaintext length from <span data-result="wrapped-key-lengths:shortest-input">one</span> through <span data-result="wrapped-key-lengths:longest-input">forty bytes</span>. Every fixture ended in a genuine zero byte, including the shortest fixture, whose entire payload was zero. We also gave KW the four eligible inputs of <span data-result="wrapped-key-lengths:kw-16">16</span>, <span data-result="wrapped-key-lengths:kw-24">24</span>, <span data-result="wrapped-key-lengths:kw-32">32</span> and <span data-result="wrapped-key-lengths:kw-40">40 bytes</span>. Both modes used the same public 192-bit key-encryption key. The program checked the exact recovered bytes for every round trip.

| Input bytes | KWP output bytes | What the length tells a reader |
| --- | ---: | --- |
| 1–8 | 16 | Eight possible input lengths share the smallest output size. |
| 9–16 | 24 | A 16-byte KW input also produces 24 bytes. |
| 17–24 | 32 | A 24-byte KW input also produces 32 bytes. |
| 25–32 | 40 | A 32-byte KW input also produces 40 bytes. |
| 33–40 | 48 | A 40-byte KW input also produces 48 bytes. |
{: data-result-table="wrapped-key-lengths:lengths"}

<span data-result="wrapped-key-lengths:padded-round-trips">All forty padded cases</span> recovered the final zero. All four unpadded cases did too. At each of the four shared input sizes, the two modes produced different bytes of identical length. An inventory can use length to flag some impossible records. RFC 5649 explains that attempting to unwrap a value with the other convention fails the integrity check. A format identifier lets the importer select the intended operation before asking the key store to perform it.[^ids] For the 24-byte backup at the start of this article, even knowing the original length leaves two candidates.

KWP can recover the difference between a zero belonging to the key and a zero added as padding because its internal initial value includes the original byte count. The unwrap procedure checks that count and the required padding before returning the indicated number of bytes. An application that trims trailing zeroes after a successful unwrap would discard genuine key material in every one of our <span data-result="wrapped-key-lengths:padded-fixtures">forty padded fixtures</span>. [^kwp]

## Why a round trip alone is weak evidence

A writer and reader built around the same mistaken convention can agree with one another. To check compatibility with an independently specified format, the program also used two published KWP examples and one published KW example. For each, it compared the encoder output with the published ciphertext and gave the published ciphertext directly to the decoder. All six comparisons passed. The seven-byte KWP example exercises the single-block case. The twenty-byte example exercises the longer construction. A test suite containing only ordinary sixteen- or thirty-two-byte AES keys would miss the first path. [^vectors]

For the migration team, the practical question is what to preserve when writing the next inventory. RFC 5649 lists distinct algorithm identifiers to padded and unpadded wrapping, including distinct identifiers for each wrapping-key size. A typed field carried through backup and restore can preserve that distinction. A compatibility fixture should include the selected identifier, the public example inputs, the exact expected ciphertext and the expected recovered bytes. Such a fixture can detect a format change even if a new library passes its own round-trip tests. [^ids]

The <span data-result="wrapped-key-lengths:forty-cases">forty cases</span> exercised a software API using public data. A hardware-backed restore also has to demonstrate that the destination accepts the intended key type and usage policy. A known-answer test settles the encoding question. A rehearsal with a disposable test key and the destination's actual import policy establishes whether the recovered object can perform the operation for which the team backed it up.

## Reproduce the result

The recorded run uses revision `2e9b9ed18411`. To repeat this study from that checkout, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-wrapped-key-lengths
```

[Study code](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-wrapped-key-lengths/measure.mjs) · [Recorded result data](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-wrapped-key-lengths/result.json) · [GitHub Actions run](https://github.com/onConsensus/website/actions/runs/47656333102)

[^kw]: J. Schaad and R. Housley, [RFC 3394, §§2–2.2, AES Key Wrap](https://www.rfc-editor.org/rfc/rfc3394.html#section-2). NIST [SP 800-38F](https://csrc.nist.gov/pubs/sp/800/38/f/final) defines the KW and KWP modes.
[^kwp]: R. Housley and M. Dworkin, [RFC 5649, §§3–4](https://www.rfc-editor.org/rfc/rfc5649.html#section-3), for the alternative initial value, length checks, padding and single-block case.
[^vectors]: [RFC 5649, §6](https://www.rfc-editor.org/rfc/rfc5649.html#section-6) publishes both KWP examples and [RFC 3394, §4.1](https://www.rfc-editor.org/rfc/rfc3394.html#section-4.1) supplies the KW example.
[^ids]: [RFC 5649, §5](https://www.rfc-editor.org/rfc/rfc5649.html#section-5) lists the padded and unpadded algorithm identifiers. [Section 7](https://www.rfc-editor.org/rfc/rfc5649.html#section-7) discusses rejection across the two formats.
