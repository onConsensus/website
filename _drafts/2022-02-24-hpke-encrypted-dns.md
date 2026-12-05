---
title: "Who Gets to Read an Encrypted DNS Question?"
subtitle: "A 77-byte example from the HPKE specification explains how a proxy can carry a library lookup while only the chosen resolver can read the question."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
archive_date: "2022-02-24"
section: cryptography
tags: [public-key-encryption, hpke, dns-privacy]
excerpt: "24 February 2022 retrospective. A 77-byte example from the HPKE specification explains how a proxy can carry a library lookup while only the chosen resolver can read the question."
slug: 2022-02-24-hpke-encrypted-dns
---

> **Archive retrospective for 24 February 2022.** Written on 5 December 2026 using sources available by the archive date. AI research draft for Guillaume Lauzier. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A reader in a café wants the address of a library’s online catalog. A Domain Name System (DNS) resolver can answer that question without knowing who is asking. Yet when the reader’s device sends it a DNS query directly over HTTPS, the service ordinarily sees both the catalog’s domain name and the IP address at the other end of the connection. Encrypting the trip to the service still leaves those two facts together at its destination.[^doh]

On 24 February 2022, the RFC Editor announced *Hybrid Public Key Encryption* (HPKE) as RFC 9180, an Informational document from the Internet Research Task Force. It gave applications a common way to seal a message for a recipient whose public key they already know. A January proposal for Oblivious DNS over HTTPS had a particularly good use for it. The reader could send the library question through a proxy that could forward the request without being able to read it.[^announce][^odoh]

## What the proxy carries

Give the DNS service a key pair. The service publishes its public key through a configuration the reader’s device can authenticate and keeps the private key. The device generates a fresh key pair of its own. With X25519, the device can combine its fresh private key with the service’s public key to obtain the same secret that the service can calculate using its private key and the device’s fresh public key. In this particular HPKE suite the fresh public key occupies 32 bytes. It can travel in the clear through the proxy.[^x25519][^setup]

The two sides now need a key for encrypting a message. HPKE feeds the key-agreement result and the public values into a key derivation process. Further derivation binds the encryption context to the selected algorithms, its operating mode and an application-supplied description of its purpose. The client and service arrive independently at an encryption key and a starting value for the per-message nonce. A nonce is a value that must be distinct across encryptions under the same key. Ordinary message encryption can now proceed with a symmetric algorithm such as AES-GCM.[^hkdf][^setup]

The algorithms do different amounts of work. For a one-message request, the device performs the public-key setup once and uses the resulting symmetric key to encrypt the whole query. A longer plaintext increases the amount of symmetric encryption. The 32-byte public contribution for this suite stays the same size. That division of labor is what *hybrid* meant in the title of the 2022 document.[^setup]

## A 77-byte envelope you can account for

Appendix A of the RFC provides a test case small enough to measure. Its first example pairs X25519 with HKDF-SHA256 and AES-128-GCM in Base mode. The published plaintext is a 29-byte passage from Keats. The authors supply fixed test inputs so that two implementations can derive exactly the same bytes. Here is the budget for a sender transmitting the first encapsulation together with the first ciphertext.[^vector]

| Part of the test message | Bytes | How the recipient uses it |
| --- | ---: | --- |
| Sender’s fresh public key | 32 | Reconstructs the shared secret with the recipient’s private key |
| Encrypted passage | 29 | Recovers the original bytes after authentication succeeds |
| GCM authentication tag | 16 | Checks the encrypted passage and its associated data |
| **Total** | **77** | Excludes application framing and transport overhead |

The context has a 12-byte starting nonce. Both parties derive it, so adding another 12 bytes to the table would count information the receiver already has. For sequence number zero, its final byte is hexadecimal `7d`. At sequence number one, combining the starting nonce with the counter by exclusive OR changes that byte to `7c`. The test encrypts the same passage again with the new nonce and corresponding associated data. The first ciphertext begins with hexadecimal `f938558b` and the second with `af2d7e9a`.[^vector]

One check brings the distinction between encryption and authentication into focus. Give the receiver the correct first ciphertext and the extra label `Count-0`, as in the published vector. It recovers all 29 bytes. Give it precisely that ciphertext and supply `Count-1` instead, leaving the key and nonce alone. Verification fails. That label is *associated data*. An application can carry it openly and still detect an alteration. Recomputing the test suite from the published seeds reproduces all 257 encryptions in its machine-readable Base-mode example.[^vector][^aead]

## Who sees the library lookup?

In the January 2022 Oblivious DNS draft, the proxy receives the reader’s connection and a request it can route to the selected target. The target opens the encrypted query and sees the library domain. The source address it sees on the incoming connection belongs to the proxy. The draft forbids the proxy from forwarding identifying client headers, a detail with an obvious purpose here. A header containing the reader’s IP address would put both facts back into the target’s log.[^odoh]

Base mode suits a service that accepts questions from the public. Anyone who obtains the target’s authentic public key can prepare a correctly encrypted question. Successful verification tells the target that the ciphertext and its associated data belong together. A service that wanted to identify a named patron would need separate evidence. Conversely, the reader has to obtain the right target key in the first place. A mathematically valid exchange establishes a secret with the holder of the corresponding private key, whoever that holder is.[^setup]

An answer has to get back through the proxy, too. HPKE’s encryption context sends messages in one direction. The January draft therefore uses an additional secret exported from that context to derive a response key and nonce, incorporating the original padded query and fresh bytes from the target. The proxy can deliver the answer over the reader’s existing connection while the reader can authenticate and decrypt it. Cloudflare had announced support for an earlier version of the proposal in December 2020, well before the publication of RFC 9180.[^odoh][^deployment]

### What changes when the resolver rotates its key?

Imagine that the resolver uses public key A on Monday and replaces it with B on Tuesday. The reader generated a fresh ephemeral key for Monday’s lookup. That makes each encapsulation fresh, but the resolver’s end of the exchange still used the long-lived private key A. In HPKE Base mode the confidentiality of Monday’s recorded request depends on the continued secrecy of A. Tuesday’s rotation protects requests addressed to B from exposure of A. Whether Monday’s traffic remains confidential also depends on what became of old copies of A, including backups. The RFC calls this property *forward secrecy with respect to recipient compromise* and explicitly excludes it from Base mode’s guarantees.[^hpke-forward]

The routing and retention questions now have different answers. Operating an independent proxy separates the source address from the readable query while traffic is being delivered. A key-retention policy determines which past requests could still be opened after a later loss of a resolver secret. An audit of the library reader’s privacy needs evidence about both practices.

What has the library reader gained? The target can resolve a domain without receiving the original source address from an independent, properly configured proxy. If the two operators combine their observations, that separation can disappear. The 77-byte exercise establishes exactly which bytes a recipient can authenticate and open. The privacy of the person asking the question depends on the route those bytes follow and who controls the two stops along it.[^odoh]

[^doh]: Paul Hoffman and Patrick McManus, [*DNS Queries over HTTPS*, RFC 8484](https://www.rfc-editor.org/rfc/rfc8484.html#section-8), October 2018, on privacy at the transport and DNS layers.
[^announce]: RFC Editor, [publication announcement for RFC 9180](https://mailarchive.ietf.org/arch/msg/ietf-announce/h6iGSK1_iA7BFBWwePjIOkqBWB4/), 24 February 2022, 23:01 UTC.
[^odoh]: Eric Kinnear, Patrick McManus, Tommy Pauly, Tanya Verma and Christopher A. Wood, [*Oblivious DNS Over HTTPS*, draft 09](https://www.ietf.org/archive/id/draft-pauly-dprive-oblivious-doh-09.html), 6 January 2022, §§4, 6–8 and 11–12. The library lookup is illustrative.
[^x25519]: Adam Langley, Mike Hamburg and Sean Turner, [*Elliptic Curves for Security*, RFC 7748, §6.1](https://www.rfc-editor.org/rfc/rfc7748.html#section-6.1), January 2016.
[^setup]: Richard Barnes, Karthikeyan Bhargavan, Benjamin Lipp and Christopher A. Wood, [*Hybrid Public Key Encryption*, RFC 9180](https://www.rfc-editor.org/rfc/rfc9180.html), February 2022, §§4–6 and 9.
[^hkdf]: Hugo Krawczyk and Pasi Eronen, [*HMAC-based Extract-and-Expand Key Derivation Function*, RFC 5869, §§2–3](https://www.rfc-editor.org/rfc/rfc5869.html#section-2), May 2010.
[^vector]: RFC 9180, [Appendix A.1.1, Base Setup Information and Encryptions](https://www.rfc-editor.org/rfc/rfc9180.html#appendix-A.1.1), and the authors’ [test vectors at the revision cited in the RFC](https://github.com/cfrg/draft-irtf-cfrg-hpke/blob/5f503c564da00b0687b3de75f1dfbdfc4079ad31/test-vectors.json). The byte budget counts the encapsulation and authenticated ciphertext once each.
[^aead]: David McGrew, [*An Interface and Algorithms for Authenticated Encryption*, RFC 5116, §§2 and 5.1](https://www.rfc-editor.org/rfc/rfc5116.html#section-2), January 2008.
[^deployment]: Tanya Verma and Sudheesh Singanamalla, [*Improving DNS Privacy with Oblivious DoH in 1.1.1.1*](https://blog.cloudflare.com/oblivious-dns/), 8 December 2020.
[^hpke-forward]: RFC 9180, [§§9.1.1 and 9.7.4, recipient compromise and forward secrecy](https://www.rfc-editor.org/rfc/rfc9180.html#section-9.7.4), February 2022. The two-day key schedule is illustrative.
