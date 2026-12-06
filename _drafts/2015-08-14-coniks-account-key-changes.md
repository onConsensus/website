---
title: "Who Recognizes the Wrong Key in a Signed Directory?"
subtitle: "CONIKS gave a messaging account owner and an independent auditor different ways to challenge a key change."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2015-08-14"
section: cryptography
tags: [key-transparency, cryptography, messaging]
excerpt: "14 August 2015 retrospective. A directory changes a translator’s key while she is offline. The evidence depends on whether her contacts and her own device saw the same directory."
slug: 2015-08-14-coniks-account-key-changes
---

> **Archive retrospective for 14 August 2015.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A publisher sends a confidential manuscript to a translator. Its messaging software asks the translator’s provider which public key belongs to her account. A signature from that provider settles who gave the answer. If the provider itself substituted a key, the publisher still encrypts the manuscript for the wrong recipient. The translator has one piece of evidence the publisher lacks. She knows which keys she enrolled.

At the 2015 USENIX Security Symposium, Marcela Melara and colleagues designed CONIKS around that asymmetry. The account owner’s software could inspect its own directory entry. Other parties could check whether the provider showed different versions of its directory to different people. The designers drew on Certificate Transparency, which had described publicly auditable certificate logs in 2013. Publishing a downloadable list of all accounts in a messaging service, however, would also give strangers a convenient membership directory.[^coniks][^ct]

## A receipt for one account

CONIKS divides the provider’s history into intervals called epochs. At each epoch the provider signs a compact commitment to its directory, the signed tree root. It links the new record to the preceding one. A lookup returns enough evidence to verify the account entry against that epoch’s root. The provider assigns positions using a verifiable function keyed by the provider. A client can check the position for a requested name while the positions themselves resist enumeration by outsiders.[^coniks]

A publisher who keeps the reply can therefore ask a precise question later. Did this provider commit to this account binding in this epoch? Checking the proof requires only a path in the directory tree. The account holder, meanwhile, can compare the recorded binding and policy with what her own devices recognize. If the provider signed two distinct roots for the same epoch, an auditor that obtains both has portable evidence of inconsistent views.[^checks]

## An hour in a translator’s inbox

Consider an illustrative service that signs a new root hourly. At 09:00 the translator verifies her usual key, K1, and goes offline. At 10:00 the provider lists K2. At 11:00 it lists K1 again. At 12:00 she reconnects. The publisher looked her up at 10:15 and sent a manuscript using K2. Assume that the client can retrieve the intervening history and that the translator never requested a key change.

A check of the current key at noon gives a reassuring answer. Checking the three successive epochs since 09:00 gives a different record. The 10:00 entry shows the substituted key. The 11:00 entry shows the restoration. If every client received that same history, an independent auditor comparing roots sees perfect agreement. The translator’s knowledge of what she authorized gives meaning to a perfectly consistent record. Her discovery comes one hour and forty-five minutes after the send. It can inform a response, but it cannot recall the publisher’s message.

Now change one assumption. At 10:00 only the publisher received a root containing K2. The translator and an independent auditor received a root containing K1. Her inspection of her own history finds the expected key throughout. The publisher’s copy of the signed root and the auditor’s copy now contradict each other. This evidence depends on the two views reaching someone who can compare them. If the publisher can reach only services that repeat its own view, the contradiction can remain hidden. A clock and a signature alone produce no deadline by which anyone must notice.[^checks]

## The recovery decision

The paper offers accounts a choice. Under its default key-change policy, the provider can accept an unsigned change request, which permits recovery after the old signing key is lost. Strict key changes require authorization with the existing key. Before sending at 10:15, a publisher verifying a strict account’s change would need the corresponding authorization. Someone who lost that last key would face the same requirement. Recovery policy thus determines what evidence a correspondent can demand in the moment.[^change]

For the hypothetical publisher, a useful incident record would preserve the epoch, signed root, binding proof and any key-change authorization. A later investigation could then distinguish a disputed recovery from two contradictory directory histories. It would still need the translator’s evidence to decide who requested an unsigned reset. The most valuable feature of the 2015 design is how precisely it assigns those questions to the people able to answer them.

[^coniks]: Marcela S. Melara, Aaron Blankstein, Joseph Bonneau, Edward W. Felten and Michael J. Freedman, [*CONIKS: Bringing Key Transparency to End Users*](https://www.usenix.org/conference/usenixsecurity15/technical-sessions/presentation/melara), USENIX Security, 12–14 August 2015, §§2–4.1.
[^ct]: Ben Laurie, Adam Langley and Emilia Kasper, [*Certificate Transparency*](https://www.rfc-editor.org/rfc/rfc6962.html), RFC 6962, June 2013, §§1–2 and 5.
[^checks]: Melara et al., [conference paper](https://www.usenix.org/system/files/conference/usenixsecurity15/sec15-paper-melara.pdf#page=7), §§4.1–4.2 and Appendix B, on checking a binding, catching up after missed epochs and comparing views.
[^change]: Melara et al., [§4.3.2, “Key Change”](https://www.usenix.org/system/files/conference/usenixsecurity15/sec15-paper-melara.pdf#page=9), on unsigned recovery and authenticated changes.
