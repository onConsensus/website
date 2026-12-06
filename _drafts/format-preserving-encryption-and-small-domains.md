---
title: "Why an Eight-Digit Identifier Can Hide a Five-Digit Domain"
subtitle: "A museum collection system tests FF1 against fixed prefixes, check digits, equality leakage and the difference between encryption and authentication."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["format-preserving-encryption", "ff1", "encryption", "data-privacy"]
excerpt: "A museum wants encrypted identifiers that still fit eight digits. Counting prefixes and check digits exposes the smaller domain that its design must protect."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A museum consortium shares maintenance records through an old system that accepts only eight decimal digits for an object identifier. The first two digits identify a collection. The last is a public check digit. The five digits between them identify the object within that collection.

The consortium wants to conceal object identities from an external analytics service while keeping the existing field and validation rules. Format-preserving encryption appears attractive because its output can look like the input. But the relevant domain is determined by which values are actually encrypted, not by the number of characters visible on the screen.

This is an original illustrative case. The museum, format, query rate and operational choices are invented. The arithmetic counts possible values; it is not a cryptanalytic experiment or a security certification.

## Define what the format permits

Format-preserving encryption treats an allowed message space as the domain of an invertible transformation. Bellare, Ristenpart, Rogaway and Stegers formalized security for such constructions, including the role of a tweak in selecting the transformation.[^fpe] The application must specify that message space precisely.

Here, the consortium requires the collection prefix to remain readable and the check digit to remain valid. For a fixed collection, every five-digit object number determines exactly one valid identifier. Recomputing a public checksum adds no independent secret choice.

The original space therefore contains 100,000 possible private values, including leading-zero strings. Treating the visible identifier as eight unconstrained digits would count 100,000,000 possibilities and overstate this particular domain by a factor of 1,000.

| Encrypted decimal positions, independently variable | Possible strings | Maximum entropy under a uniform distribution |
| --- | ---: | ---: |
| Four | 10,000 | 13.29 bits |
| Five | 100,000 | 16.61 bits |
| Six | 1,000,000 | 19.93 bits |
| Eight | 100,000,000 | 26.58 bits |

These original calculations use:

$$
\begin{aligned}
N &= 10^d,\\
H_{\max} &= d\log_2 10.
\end{aligned}
$$

The entropy column describes the greatest uncertainty of a uniformly distributed value in that space. It is not the AES key length, a security-strength rating or an assertion that an offline attacker can recover every value in that many operations. Real object numbers may be sequential, and auxiliary records may make some values much more likely than others.

This distinction already changes the engineering discussion. A proposal to “use AES-256 on the eight digits” has not specified which domain the mode operates on or what information the surrounding format exposes.

## Read the current FF1 requirements carefully

NIST SP 800-38G, published in March 2016 and updated on 4 August 2016, specifies FF1 and FF3. FF1 encrypts a numeral string into another string of the same length and radix; encryption and decryption also take a tweak.[^nist2016]

The revision examined on 6 December 2026 is **SP 800-38G Revision 1, Second Public Draft**, dated 3 February 2025. It specifies FF1, removes FF3, requires a domain of at least one million values, disallows floating-point arithmetic in FF1 implementations and restricts the underlying AES operation to the forward cipher function. It is a draft, not a replacement final publication.[^draft]

Under that draft’s domain requirement, the museum’s five-digit private component is too small. The fact that a library accepts the input does not establish that the chosen parameters meet the proposed requirement. Nor does a check digit turn five independently chosen decimal digits into six.

Encrypting all eight digits over the full decimal space changes the problem: the output need not retain the collection prefix or satisfy the museum’s checksum rule. Those are requirements of this application, not properties guaranteed by preserving length and radix.

The consortium must therefore decide which compatibility requirement can change. Expanding the private field, replacing the legacy interface, using a separately protected mapping service or encrypting the record outside that interface are different designs. Each needs its own analysis. Padding a small set into a larger representation does not make the underlying distribution uniformly uncertain over the larger space.

## Distinguish enumeration from breaking the cipher

Suppose, solely for this calculation, an adversary can submit every possible five-digit input to the same encryption service under the target key and tweak. There are 100,000 inputs. At a stipulated 100 accepted queries per second, a complete lookup table takes 1,000 seconds: 16 minutes and 40 seconds, excluding overhead.

For a six-digit domain at the same rate, the corresponding total is 10,000 seconds, or 2 hours, 46 minutes and 40 seconds. The additional digit multiplies this enumeration cost by ten. It does not make unrestricted access to a matching encryption oracle harmless.

Those conditions are essential. An attacker holding only a stolen ciphertext file and no suitable oracle does not automatically receive this capability. The calculation is about exposure of a complete deterministic mapping through an overly permissive service; it neither searches the AES key space nor demonstrates a practical attack against every FF1 deployment.

Published cryptanalysis addresses further questions. Hoang, Tessaro and Trieu study message-recovery attacks against format-preserving constructions, including known-plaintext and multi-target settings, and show why small domains affect concrete security.[^small] Their results depend on constructions, parameters and available observations. The museum’s simple enumeration exercise should not be presented as a reproduction of those attacks.

For the proposed service, an authorization review should identify which callers can request transformations, which fields and contexts they can choose, and whether a testing endpoint accidentally shares production keys. A restriction that exists only in the analytics interface is insufficient if another endpoint supplies the same mapping without those restrictions.

## Choose a tweak with an explicit purpose

A tweak need not be secret. For a fixed key and tweak, FF1 is deterministic, and the matching tweak is required for decryption. NIST discusses varying tweaks to reduce repeated exposure of the same transformation.[^nist2016]

In this case, using one fixed tweak would allow repeated object numbers within the same protected domain to produce matching ciphertexts. That may support the analytics service’s desired joins, but it also exposes equality. The project cannot claim to hide which rows concern the same object while deliberately preserving that relationship.

A collection-specific tweak can separate the transformations used by different collections. A record-specific tweak changes the join behavior again: records concerning the same object need not carry the same ciphertext. The recipient then needs some other approved method to connect records if longitudinal analysis is still required.

The consortium should write this choice as a data-release decision. Does the recipient need to count repairs per object, compare collections, or merely summarize repair types? Giving it a stable pseudonym for every object may disclose more history than the final aggregate requires.

Tweak variation also needs reliable storage and interpretation. A moved record must retain the context required to decrypt it. A missing or mismatched tweak should not lead the application to accept an unintended decoded identifier as authoritative. An extra public input changes the selected transformation; it does not enlarge the number of possible five-digit plaintexts under one fixed context.

## Preserve integrity separately from shape

Consider an attacker who replaces one ciphertext field with another syntactically valid value. A permutation over the full chosen domain maps every such value back to some plaintext. Format validity therefore cannot itself establish who produced the ciphertext or whether it belongs in that row.

A public check digit does not solve this problem. In the museum’s invented format, anyone who knows the rule can recompute it after changing the other digits. Passing that check establishes consistency with the public formatting rule, not authenticity.

Authenticated encryption supplies an explicit integrity-verification interface: decryption can return failure when the ciphertext or associated data does not verify. RFC 5116 describes associated data as information authenticated along with the ciphertext without being encrypted.[^aead] Adding such protection requires space and a defined record structure beyond the museum’s unchanged eight-digit field.

For the proposed replacement interface, the consortium could authenticate the collection identifier, record identifier and schema version alongside the protected value. That is a design requirement, not a complete protocol specification. Its review must also address replay: an old, valid record can remain cryptographically authentic after the current record changes. Detecting that substitution requires an accepted version or other freshness state.

## Decide what the recipient should learn

NISTIR 8053 distinguishes pseudonymization from broader de-identification and discusses how additional attributes can support linkage.[^privacy] Replacing an object identifier with a reversible encrypted identifier does not erase information elsewhere in a maintenance record.

In the museum case, a rare restoration date and a publicly announced exhibition may reveal which object a row concerns. A strong encryption scheme for the identifier does not conceal those facts. The consortium should review the release as a whole, including descriptive text, timestamps and stable row relationships.

The practical outcome of this case is a rejected parameter proposal and a clearer design choice. The original five-digit private component does not meet the examined FF1 revision’s minimum domain. An unchanged public checksum provides no cryptographic authenticity. Preserving stable identifiers enables useful joins while retaining linkability. The consortium can now decide which legacy constraints to change and which information the analytics task actually requires, with those consequences visible before selecting an implementation.

[^fpe]: Mihir Bellare, Thomas Ristenpart, Phillip Rogaway and Till Stegers, [“Format-Preserving Encryption”](https://eprint.iacr.org/2009/251.pdf), SAC 2009, §§1–3. The museum’s identifier grammar and all numerical examples are original illustrations.
[^nist2016]: Morris Dworkin, [NIST SP 800-38G: *Recommendation for Block Cipher Modes of Operation: Methods for Format-Preserving Encryption*](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-38G.pdf), March 2016, updated 4 August 2016, §§4–5 and Appendix C. The [publication record](https://csrc.nist.gov/pubs/sp/800/38/g/upd1/final) identifies the final version and update date.
[^draft]: Morris Dworkin and Nicky Mouha, [NIST SP 800-38G Revision 1, Second Public Draft](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-38Gr1.2pd.pdf), 3 February 2025, §4 and Appendix G; see the [publication announcement and status](https://csrc.nist.gov/pubs/sp/800/38/g/r1/2pd). The article distinguishes this draft’s requirements from the 2016 final publication.
[^small]: Viet Tung Hoang, Stefano Tessaro and Ni Trieu, [“The Curse of Small Domains: New Attacks on Format-Preserving Encryption”](https://eprint.iacr.org/2018/556.pdf), CRYPTO 2018, abstract and §§1–4. The oracle enumeration in this article is not the paper’s cryptanalytic method.
[^aead]: David McGrew, [RFC 5116: An Interface and Algorithms for Authenticated Encryption](https://www.rfc-editor.org/rfc/rfc5116.html), January 2008, §§2.1–2.2 and 3. Associated-data authentication does not independently establish freshness.
[^privacy]: Simson L. Garfinkel, [NISTIR 8053: *De-Identification of Personal Information*](https://nvlpubs.nist.gov/nistpubs/ir/2015/NIST.IR.8053.pdf), October 2015, §§3.2–3.3, pp. 16–19. This article draws the general linkage distinction and makes no legal classification of the hypothetical records.
