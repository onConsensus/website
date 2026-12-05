---
title: "Which Messages Survive a Key Exposure? Inside the Double Ratchet"
subtitle: "A delayed room number and a timely reply show which keys Signal’s classical Double Ratchet can forget, which it must keep, and when each direction recovers."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [double-ratchet, forward-secrecy, secure-messaging]
excerpt: "A delayed room number and a timely reply show which keys Signal’s classical Double Ratchet can forget, which it must keep, and when each direction recovers."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Alice sends Bob a change of meeting time and then a room number. Bob gets the time, sends a reply, and receives a third message from Alice before the room number turns up. By then both phones have changed the keys they use to send. How can Bob still read the missing message? And if someone briefly learned Alice’s session state between those messages, which part of the conversation would still be private?

The classical Double Ratchet gives different answers for individual messages in the same chat. A phone can forget a key immediately after using it, keep another specifically for a delayed message, and establish a third after an exposure ends. The delivery order determines which of those things has happened. Signal’s specification gives us enough detail to follow one exchange on paper.[^design]

## Two ways to change a key

Start after Alice and Bob have established a shared secret and Alice has Bob’s initial ratchet public key. Each device maintains a root key and, as the exchange gets under way, separate chains for sending and receiving. Alice’s sending chain and Bob’s receiving chain produce matching keys for Alice’s messages. Bob’s messages use the other direction’s chain.[^design]

Sending once takes one step along a chain. A key derivation function turns its current secret into two outputs. One is the key for this message. The other is the secret for the next step. The sender can discard the old chain secret and the message key after encryption. Given only the new chain secret, recovering the old message key is computationally infeasible. Someone who learns the current chain secret *can*, however, calculate successive keys along that same chain. A thousand sends by Alice while Bob is offline can therefore have very different security consequences from a short two-way exchange.[^design]

A Diffie–Hellman (DH) exchange supplies the missing ingredient. When Alice receives a new ratchet public key from Bob, she combines it with her current private key. She mixes the result into the root key to derive the chain for reading Bob’s messages. Then she generates a fresh private key and performs a second DH calculation with Bob’s public key. That result updates the root again and starts her next sending chain. Alice can now introduce a secret that did not exist when her earlier state was exposed.[^steps]

## The room number arrives last

In this example, `A0` and `A1` label Alice’s successive ratchet public keys. `B1` labels the key Bob creates after receiving Alice’s first message. The basic header carries the sender’s current public key, the length of the sender’s previous chain (`PN`), and a zero-based index within the current chain (`N`). A message numbered zero can therefore appear several times in one conversation. The public key tells Bob which chain it belongs to.[^receive]

| Event | Header (key, PN, N) | What the recipient does |
| --- | --- | --- |
| Alice sends “Meet at ten.” | `A0, 0, 0` | Bob reads it. He has consumed index 0 on Alice’s first chain and generates his new ratchet key, B1. |
| Alice sends “Room 204.” | `A0, 0, 1` | Delivery is delayed. Bob has seen one of the two messages Alice has sent on A0. |
| Bob replies “I can make ten.” | `B1, 0, 0` | Alice reads the reply. She generates A1 and starts a new sending chain. |
| Alice sends “Bring the drawings.” | `A1, 2, 0` | Bob sees that A0 ended after two messages. He sets aside the key for A0 index 1, changes chains, and reads this message immediately. |
| The room number arrives. | `A0, 0, 1` | Bob uses the saved key for A0 index 1 and deletes it after successful authentication. His receiving chain stays on A1. |

The `2` in Alice’s new header earns its place. Bob knows he has read one A0 message. Without the old chain’s length, the new chain’s index of zero tells him nothing about the missing room number. With that length he can save exactly one message key and discard the old chain secret. Two people can consequently have different local histories at the same moment, yet agree on the key for each message that arrives within the protocol’s limits.[^receive]

Saving that key has a price. If the room number is permanently lost, its retained key remains sensitive until Bob’s client expires it. Someone who learns Bob’s session state during that interval may be able to read a recorded copy of that particular ciphertext. Signal specifies a limit on how far a recipient will skip and recommends bounding and expiring the saved keys. A sufficiently late delivery can become unreadable. A 2019 analysis by Alwen, Coretti, and Dodis treats the ability to decrypt an arriving message immediately, despite earlier gaps, as a distinct property worth analyzing alongside secrecy.[^retention][^immediate]

## Which direction recovers first?

Return to the moment just after Alice sends the room number. Suppose her session state is exposed once. Bob’s device remains private, Alice’s device subsequently generates good fresh randomness, and the observer can only watch genuine traffic from then on. Assuming effective erasure, Alice’s remaining chain secret does not reconstruct the two message keys she already used. This is **forward secrecy**. A readable conversation history on her phone would be a separate copy of the information. Erasing a transport key cannot erase that copy.[^recovery]

Bob’s first reply uses B1, which is new to Alice. Yet the private key she uses to read that reply is still the one corresponding to A0. That private key and her then-current root key were both in the exposed state. Bob’s first reply therefore **does not yet recover confidentiality** against that observer. The decisive change comes in the second half of Alice’s ratchet step. Her new A1 private key and Bob’s B1 private key both remain secret. Under the classical DH assumption, the observer cannot calculate the resulting shared secret from the two public keys. Alice’s request to bring the drawings is the first recovered outgoing message in this trace.[^steps][^recovery]

When Bob processes the drawings request, he derives the matching receiving chain and creates a fresh sending chain of his own. A subsequent reply on that chain can regain confidentiality in the other direction. This is **post-compromise security** under the stated conditions. A timer, a count of sent messages, or the mere appearance of a different public key would put the recovery boundary in the wrong place. Continued access to either endpoint, predictable future keys, or active impersonation changes the premises. Formal work by Cohn-Gordon and colleagues models the classical exchange in stages, which lets a security claim refer to a particular message key and exposure history.[^recovery][^analysis]

## What else would an observer learn?

The basic header is authenticated along with the ciphertext, so Bob can reject a changed counter, but its fields are visible at the ratchet layer. Signal specifies an encrypted-header variant that can conceal these clues to session membership and ordering. Network timing and the information a service uses to route a message are separate questions. Signal’s sealed-sender design, for example, addresses what the *delivery service* learns about the sender.[^headers]

There is also a boundary between starting a conversation and keeping it secure for months. Signal’s PQXDH establishes an initial shared secret with a post-quantum component. The classical ratchet traced here still relies on elliptic-curve DH for recovery during the conversation. Signal’s Triple Ratchet combines per-message material from that classical ratchet and a Sparse Post-Quantum Ratchet. This ongoing contribution supplies the post-quantum ingredient that protects recovery in the hybrid design.[^quantum]

The room number, the first reply, and the drawings request now sit together in Bob’s chat history. Reading the room number took one old key that Bob had kept. The first reply still depended on Alice’s exposed private key. Protecting the drawings request took a secret established after the exposure. Bob can read all three in any order his interface allows, but their keys place them at distinct moments in the conversation.

[^design]: Trevor Perrin, Moxie Marlinspike, and Rolfe Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), revision 4, November 4, 2025, §§2.1–2.4 and 3.3.

[^steps]: Perrin, Marlinspike, and Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§2.3 and 3.5, especially the order of the two root updates in DHRatchet.

[^receive]: Perrin, Marlinspike, and Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§2.6 and 3.1–3.5. The delivery schedule and public-key labels in the table are illustrative.

[^retention]: Perrin, Marlinspike, and Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§3.1, 3.5, and 8.4.

[^immediate]: Joël Alwen, Sandro Coretti, and Yevgeniy Dodis, [*The Double Ratchet: Security Notions, Proofs, and Modularization for the Signal Protocol*](https://www.iacr.org/archive/eurocrypt2019/114760365/114760365.pdf), EUROCRYPT 2019.

[^recovery]: Perrin, Marlinspike, and Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§3.5 and 8.1–8.2, on erasure, the ratchet transition, and the passive observer after exposure.

[^analysis]: Katriel Cohn-Gordon, Cas Cremers, Benjamin Dowling, Luke Garratt, and Douglas Stebila, [*A Formal Security Analysis of the Signal Messaging Protocol*](https://www.douglas.stebila.ca/research/papers/JC-CCDGS20/), *Journal of Cryptology* 33 (2020), 1914–1983.

[^headers]: Perrin, Marlinspike, and Schmidt, [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§3.4–4.1. See also Signal’s [sealed-sender design note](https://signal.org/blog/sealed-sender/), October 29, 2018.

[^quantum]: Ehren Kret and Rolfe Schmidt, [*The PQXDH Key Agreement Protocol*](https://signal.org/docs/specifications/pqxdh/), revision 3, updated January 23, 2024. See also [*The Double Ratchet Algorithm*](https://signal.org/docs/specifications/doubleratchet/), §§5–6 and 8.11, and Graeme Connell and Rolfe Schmidt, [*Signal Protocol and Post-Quantum Ratchets*](https://signal.org/blog/spqr/), October 2, 2025.
