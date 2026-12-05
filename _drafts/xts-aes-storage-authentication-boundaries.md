---
title: "What Disk Encryption Leaves Unauthenticated"
subtitle: "A field recorder separates protection against a stolen disk, modified sectors and replayed archive records when choosing XTS-AES and authenticated encryption."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["xts-aes", "authenticated-encryption", "storage-security"]
excerpt: "A field recorder separates protection against a stolen disk, modified sectors and replayed archive records when choosing XTS-AES and authenticated encryption."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A field station records sensor measurements on a removable drive. Its engineers want to protect three things: the contents of a lost drive, the integrity of measurements after somebody modifies storage, and the freshness of records restored from an archive. Those requirements arrive together in a procurement document under the phrase “encrypted storage.” They require separate answers.

Consider an illustrative recorder that stores measurements in 4,096-byte units. XTS-AES can encrypt such a unit without making it larger. Authenticated encryption can also conceal its contents while allowing a reader to reject unauthorized changes, but the system must accommodate authentication information. Neither property, by itself, establishes that a correctly authenticated record is the newest authorized version. This case examines the format and trust decisions that follow from those distinctions; it is an architectural calculation, not a measurement of a deployed recorder.

## Start with the attacker’s access

NIST’s January 2010 SP 800-38E approves XTS-AES for confidentiality on storage devices and explicitly excludes data authentication. Its intended setting is storage organized into fixed-size data units, rather than a general transport protocol. The standard limits a data unit to 2²⁰ AES blocks.[^xts]

For the station, a stolen, powered-off drive is one threat. The useful question is whether an adversary who obtains the storage bytes can recover measurements without the necessary key material. A compromised running recorder is different: software with access to decrypted measurements can copy them before encryption. Increasing a cipher’s key length does not close that exposure. The recorder’s operational review therefore needs to identify when its keys are available and which processes receive plaintext.

XTS uses a tweak to distinguish a data unit and positions within it. Position-dependent encryption prevents treating every occurrence of the same plaintext block as an interchangeable encrypted block. The construction nevertheless provides no authentication tag that a reader can check before accepting a sector. Its two-key arrangement also makes names easy to misread: SP 800-38E identifies a 256-bit combined key for XTS-AES-128 and a 512-bit combined key for XTS-AES-256. Those combined lengths are not claims of 256-bit and 512-bit security, respectively.[^xts]

Suppose an intruder changes encrypted bytes and returns the drive. The reader may obtain damaged plaintext, but XTS alone supplies no cryptographic rejection signal. That observation does not imply that arbitrary desired plaintext edits are easy. The relevant failure is that the application cannot treat successful decryption as evidence of authorized contents.

An even cleaner example is restoration of an earlier sector at the same location under the same key and tweak. If the attacker retained that sector’s ciphertext, decryption can reproduce the earlier contents. Whether that old measurement is acceptable belongs to a version policy outside XTS. A conventional checksum may identify accidental corruption, but an attacker who can replace a complete old record can also restore its old checksum.

## Give archive records a verifiable envelope

Authenticated encryption with associated data, or AEAD, offers an interface that checks both encrypted payloads and additional unencrypted context. Authenticated decryption returns the plaintext or a failure result. RFC 5116 deliberately leaves replay handling and access-control decisions to the surrounding protocol.[^aead]

AES-GCM combines AES-based encryption with an authentication calculation; NIST’s specification includes requirements for unique initialization values and defines authentication failure. ChaCha20-Poly1305 combines a stream cipher with an authenticator; the IETF construction specifies a 256-bit key, a 96-bit nonce and a 128-bit tag. Both require correct management of per-key nonces.[^gcm][^chacha]

The station can use those interfaces to define an independently verifiable archive record. Its design review should compare complete formats, as this table does for the illustrative case:

| Property | XTS-AES storage unit | AES-GCM archive record | ChaCha20-Poly1305 archive record |
| --- | --- | --- | --- |
| Conceals the payload | Yes, within its storage security assumptions | Yes, within AEAD usage limits | Yes, within AEAD usage limits |
| Cryptographic rejection of unauthorized changes | No authentication tag in XTS | Yes, on failed tag verification | Yes, on failed tag verification |
| Binds a record identifier through an AAD interface | No | Yes | Yes |
| Extra bytes in this example | None from XTS | 12-byte nonce and 16-byte tag | 12-byte nonce and 16-byte tag |
| Establishes that a valid record is current | No | Requires external freshness state | Requires external freshness state |

The GCM column deliberately selects a full 16-byte tag and a 12-byte nonce. The table describes these record choices, rather than every configuration supported by every library. It also makes no performance ranking. The recorder’s processor, available acceleration, implementation and record workload determine the relevant measurements.

For this example, the AAD encoding contains a format version, instrument identifier, record number, revision number and plaintext length. Field boundaries must be unambiguous. A reader expecting instrument A’s record 12 must construct that expectation from its request and trusted context; merely accepting whatever identifiers arrive alongside the ciphertext weakens the intended binding. AAD remains visible, so a sensitive identifier may need a different representation or placement.

## Account for the bytes and the write operation

A 4,096-byte unit contains 256 AES blocks. In the proposed archive encoding, storing a 12-byte nonce and a 16-byte authentication tag alongside 4,096 encrypted payload bytes produces a 4,124-byte record. The added 28 bytes equal approximately 0.684% of the plaintext size.

For 1,048,576 records, the payload is exactly 4 GiB and the nonce-plus-tag storage is exactly 28 MiB. These are original arithmetic results for the stated layout. They exclude identifiers, indexes, padding, allocation overhead and replication. If the complete envelope must occupy a fixed 4,096-byte slot, this particular layout leaves 4,068 bytes for plaintext before any other headers.

That modest percentage can conceal a substantial engineering change. A sector interface expecting fixed-size writes cannot necessarily accept a larger envelope. Keeping authentication data in a separate area creates a coordination problem: the ciphertext, tag, nonce and referenced version must describe the same committed record after a power loss. The recorder’s design must specify how incomplete writes are recognized and recovered.

Consider two interrupted updates. In the first, new ciphertext reaches storage but the previous tag remains. Verification should fail, prompting recovery from a committed copy. In the second, the complete previous record is restored. Verification may succeed, requiring the freshness rule to decide whether to accept it. Treating both situations as “decryption errors” would hide the second failure entirely.

Nonce allocation also belongs in that recovery design. Reusing a record number after a crash does not automatically provide a fresh nonce. A counter-based scheme needs durable allocation and a rule for multiple writers. This article does not prescribe a new storage cryptosystem: the station should evaluate an established authenticated format and its crash behavior before adapting its own record layout.

## Decide what a valid old record means

Suppose revision 8 of a calibration record supersedes revision 7. Both versions have valid tags, because both were created by an authorized writer. If an attacker returns the complete revision-7 envelope, checking its tag and its internally supplied revision number establishes authenticity of the old object. It does not establish freshness.

The archive reader needs an independently protected expectation that revision 8 is current. For this case, the station could define an authoritative catalog whose committed entry selects the accepted revision. The threat review must then ask whether the adversary can roll back that catalog together with the data. Moving a version number into another file on the same untrusted drive does not answer the question. The trust anchor and recovery policy must survive the attack being considered.

The station may intentionally permit an operator to retrieve historical versions. That is a distinct operation with a visible version selection, rather than silent replacement of a current reading. Similarly, rejecting modified records protects integrity but cannot make deleted storage available. Redundancy and tested restoration remain separate requirements.

## Match the deployment to the promise

As checked on 6 December 2026, NIST lists SP 800-38E Revision 1 as an initial public draft, published on 3 September 2026. It updates the referenced IEEE specification to IEEE 1619-2025 and clarifies scope and usage requirements; its draft status should remain visible in a procurement or implementation record.[^revision]

For the recorder, the resulting architecture can use storage encryption to address drive disclosure, authenticated records to detect unauthorized modifications, and protected version state to enforce freshness. Acceptance tests should restore an old valid record, swap records between instruments, interrupt an update, and attempt to consume a record with a failed tag. Each test corresponds to a specific promise. A successful test of ordinary encryption and decryption establishes only that the two operations agree on an undamaged input.

[^xts]: Morris Dworkin, *Recommendation for Block Cipher Modes of Operation: The XTS-AES Mode for Confidentiality on Storage Devices*, NIST SP 800-38E, January 2010, §§3–5, particularly confidentiality without authentication, data-unit limits and combined key sizes. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38e.pdf
[^aead]: David McGrew, *An Interface and Algorithms for Authenticated Encryption*, RFC 5116, January 2008, §§1.2, 2.1–2.2 and 3.1–3.2; interface, associated data, replay scope and nonce persistence. https://www.rfc-editor.org/rfc/rfc5116.html
[^gcm]: Morris Dworkin, *Recommendation for Block Cipher Modes of Operation: Galois/Counter Mode (GCM) and GMAC*, NIST SP 800-38D, November 2007, §§5.2, 7.2, 8 and Appendix D; authenticated decryption, initialization-value uniqueness and replay. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38d.pdf
[^chacha]: Yoav Nir and Adam Langley, *ChaCha20 and Poly1305 for IETF Protocols*, RFC 8439, June 2018, §§2.8 and 4; AEAD inputs, authentication tag and security requirements. https://www.rfc-editor.org/rfc/rfc8439.html
[^revision]: Meltem Sönmez Turan and Eric Hibbard, *Recommendation for Block Cipher Modes of Operation: XTS-AES Mode for Confidentiality on Storage Devices*, NIST SP 800-38E Revision 1, initial public draft, 3 September 2026; publication status and revision announcement, consulted 6 December 2026. https://csrc.nist.gov/pubs/sp/800/38/e/r1/ipd
