---
title: "Who Saw the Same Log?"
subtitle: "An unauthorized Google precertificate and Go’s module checksums show what an append-only log proves, and who has to notice when something is wrong."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [certificate-transparency, merkle-trees, witnesses]
excerpt: "An unauthorized Google precertificate and Go’s module checksums show what an append-only log proves, and who has to notice when something is wrong."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

On September 14, 2015, a certificate authority issued a precertificate for `google.com` and `www.google.com`. Google had never ordered it. The entry appeared in Certificate Transparency logs operated by Google and DigiCert, where Google discovered it. Google said its discussions with Symantec traced the issuance to an internal test at the Thawte-branded authority. Chrome’s team added the public key to its revocation metadata. At the time, Google reported no reason to believe users had been at risk.[^1]

The striking part is that a log did its job by accepting a record of something that should never have happened. It preserved what the issuer had done. Google could supply the other half of the story by checking what it had authorized. A month later, after Symantec had disclosed 23 test certificates affecting five organizations, Google reported that it had found further questionable entries and had shared them with other root store operators. Those operators could examine the evidence for themselves.[^2]

That case brings three questions into focus. Can a reader establish that a particular record was published? Can two readers tell whether they saw compatible histories? And who knows enough about the record to challenge it? Each question requires a different kind of evidence.

## The receipt comes before the proof

Under the Certificate Transparency protocol, a log can give a submitter a signed certificate timestamp, or SCT. The timestamp commits the log to incorporating the submission within its advertised *maximum merge delay*. A precertificate lets the issuer obtain this commitment before the final certificate is assembled. In the 2015 case, describing the evidence as a precertificate matters. Its appearance records an issuance step. Establishing that anyone completed a TLS connection using a resulting certificate would require different evidence.[^3]

To check incorporation, an auditor requests an *inclusion proof* against a signed tree head dated after the SCT timestamp plus the maximum merge delay. The proof establishes presence in that tree. A much later head alone cannot show exactly when the log added the entry. The tree head binds the operator to a root hash and a tree size. The proof supplies the hashes needed to connect one particular entry, at one particular position, to that root. A reader who trusts the log’s public key can check its signature and do the arithmetic locally. Anyone who receives the same materials can repeat the check.[^4]

## Five letters in an append-only log

Consider a small log containing four one-byte ASCII records in order, `A`, `B`, `C`, `D`. Use SHA-256 and the Certificate Transparency tree construction. To hash a leaf, prepend the byte `0x00` to the record. To combine two nodes, prepend `0x01` to their full binary digests, left child first, then hash the result. The two prefixes distinguish records from pairs of hashes. The values below show the first twelve hexadecimal characters for readability. Verification uses every byte.[^5]

| What the reader calculates | SHA-256 prefix |
| --- | --- |
| Parent of leaves A and B | `ed692f01f7f6` |
| Parent of leaves C and D | `d62c77efa9be` |
| Root for A, B, C, D | `5c8dc617d287` |
| Leaf for E | `6a8fd6b98e6e` |
| Root after appending E | `2bdbcd79bf92` |

Suppose a reader has the record `C` and the signed four-entry root. To check inclusion at position 2, counting from zero, she needs only the leaf hash for `D` and the combined hash for `A,B`. First she combines her computed leaf hash for `C` with `D` on its right. Then she combines `A,B` on the left with that result. The result matches the four-entry root. Interchanging `C` and `D` instead gives a root beginning `f6f00cb474fd`. The commitment covers order as well as membership.

Tomorrow the log signs a five-entry root. The reader has kept yesterday’s root. Here a *consistency proof* takes just one additional hash, the leaf hash of `E`. The first four entries form a complete left subtree, so combining the old root on the left with the new leaf hash on the right reproduces the five-entry root. This establishes that the first four positions survived intact. Other tree sizes can require several intermediate hashes. A client can verify this extension without learning what the newly appended entry means.[^6]

Readers can reproduce both roots using the standard Python library. The operations use the full child hashes at every level.

```python
from hashlib import sha256

def leaf(record):
    return sha256(b"\x00" + record).digest()

def parent(left, right):
    return sha256(b"\x01" + left + right).digest()

a, b, c, d, e = [leaf(bytes([value])) for value in b"ABCDE"]
four = parent(parent(a, b), parent(c, d))
five = parent(four, e)
print(four.hex()[:12], five.hex()[:12])  # 5c8dc617d287 2bdbcd79bf92
```

## The reader on the other side

Now suppose two readers each have a correctly signed head from the same log at size four. One head commits to the sequence ending in `C,D`, the other to the sequence ending in `D,C`. Both readers can obtain an inclusion proof for `C`. When they exchange heads, the different roots at the same size give them portable evidence that the operator signed incompatible accounts. If their heads have different sizes, different hashes are ordinary. The relevant question is whether the larger tree extends the smaller one. A server timing out when asked for that proof leaves the question open.[^7]

A witness gives readers another way to connect their observations. In the C2SP witness protocol, the witness checks the operator’s signature and the extension from the last checkpoint it cosigned. It saves the new checkpoint before returning a cosignature. Retaining that state is part of its job. A witness that forgets its last observation has lost the reference against which it was supposed to check the next one. The protocol describes a role that systems can adopt. Whether clients require witness signatures is a separate policy decision.[^8]

For a concrete policy, imagine that every client accepts the same four witness keys and requires signatures from any three of them. Any two sets of three share at least two witnesses. If at most one witness signs inconsistent histories, at least one member of that overlap will insist on a consistent extension. With that rule, clients can continue accepting new checkpoints when one witness goes offline, provided the remaining three cooperate. Two unavailable witnesses halt acceptance of new checkpoints. The identities behind the keys matter here. If one administrator can reset three witnesses or replace their keys in every client, counting three signatures overstates the independence the policy buys. This example assumes a fixed roster and threshold throughout.[^9]

## What Go asks of the same mathematics

The Go toolchain gives this distinction a practical test. Imagine two teams adding the same public module version to their software. Neither has recorded its checksum yet, and the teams obtain their downloads through different proxies. The Go checksum database publishes expected checksums for module versions. When the database applies and a needed checksum is missing locally, the Go command can look up the entry, establish its inclusion, check the signed tree against its remembered history, and compare the recorded sum with the downloaded contents. The module archive checksum covers the names and contents of files according to Go’s hashing rules. Repacking the same files with a different compression level preserves that sum.[^10]

That changes what the two teams can discover. If a proxy supplies altered source for the same version, the recorded checksum gives the client grounds to reject it. If the published version itself contains a defect, every team can agree on the checksum and inherit the same defect. A reviewer then has a precise object to investigate. The project that already committed the relevant hash in `go.sum` can check later downloads against its local copy. A private module excluded from the public database needs its own account of how that first trusted checksum reaches developers.[^11]

Go’s client documentation describes local history and proof checks. The four-witness rule above is a hypothetical policy. This distinction matters when evaluating a service that advertises an append-only log. Ask to see what a newly installed client accepts on its first day, what state it retains on its second, and which other observer would see a contradictory checkpoint. Those answers identify the parties on whom agreement actually depends.[^12]

A fourth question belongs to whoever will be paged. What will they compare a surprising entry *with*? For Go, a committed checksum can answer whether a dependency changed. For Google in September 2015, it took knowledge of which certificates the company had authorized. The public record gave other operators something they could inspect and preserve, even after the issuer revised its account. The organization’s own records gave someone a reason to look twice.

[^1]: [Google’s September incident report](https://security.googleblog.com/2015/09/improved-digital-certificate-security.html?hl=en)

[^2]: [Google’s October follow-up](https://security.googleblog.com/2015/10/sustaining-digital-certificate-security.html)

[^3]: [RFC 6962, section 3](https://www.rfc-editor.org/rfc/rfc6962.html#section-3) · [Certificate Transparency project’s account of the issuance sequence](https://certificate.transparency.dev/howctworks/)

[^4]: [RFC 6962, section 5.4](https://www.rfc-editor.org/rfc/rfc6962.html#section-5.4) · [RFC 9162, inclusion proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3)

[^5]: [RFC 9162, Merkle tree definition](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.1)

[^6]: [RFC 9162, consistency proofs](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.4)

[^7]: [RFC 9162, misbehaving logs](https://www.rfc-editor.org/rfc/rfc9162.html#section-11.3)

[^8]: [C2SP witness protocol](https://c2sp.org/tlog-witness@v1.1.0) · [C2SP cosignature semantics](https://c2sp.org/tlog-cosignature@v1.1.0)

[^9]: [C2SP’s trust policy format](https://c2sp.org/tlog-policy)

[^10]: [Go Modules Reference, authenticating modules](https://go.dev/ref/mod#authenticating) · [Go’s checksum database launch](https://go.dev/blog/module-mirror-launch)

[^11]: [Go Modules Reference, checksum database](https://go.dev/ref/mod#checksum-database) · [Original Go checksum database design](https://go.googlesource.com/proposal/+/master/design/25530-sumdb.md)

[^12]: [Russ Cox’s design analysis of transparent logs](https://research.swtch.com/tlog)
