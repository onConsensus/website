---
title: "Which Old Signatures Survive a Key Exposure?"
subtitle: "A signing key leaked at 09:37. A receipt says 09:12. The answer depends on which secret still existed and what the receipt actually contains."
author: guillaume-lauzier
date: 2026-12-07 00:10:00 +0300
section: cryptography
tags: [digital-signatures, forward-security, key-management, timestamping]
excerpt: "A fifteen-minute signing period, an old backup and a disputed receipt show exactly which records a forward-secure signature can preserve."
license: CC-BY-SA-4.0
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

At 09:37 UTC a scientific instrument's operator discovers that someone else has obtained its current signing state. A laboratory presents a signed receipt for a calibration file. The time printed on the receipt is 09:12. The operator wants to keep the morning's usable measurements without accepting a correction someone could have issued after the exposure. What evidence would justify that decision?

For an ordinary signature, typing “09:12” into the message and signing it authenticates those characters along with the rest of the text. Whoever holds the secret key can choose them. Mihir Bellare and Sara Miner formalized a stronger arrangement in 1999. Verifiers keep one public key. The signer advances its private state through numbered periods and erases the state it leaves behind. With the right construction, exposure in one period leaves signatures on *new messages for earlier periods* computationally out of reach. The receipt's cryptographic period is the first thing the laboratory should read.[^model]

## What changed at 09:30?

Suppose the instrument assigns fifteen minutes to each signing period. Its published schedule gives period 40 the interval from 09:00 up to 09:15, period 41 the next quarter hour, and period 42 the interval starting at 09:30. For this illustration assume updates happened on schedule, all earlier signing states were erased, and the first exposure occurred at 09:37 in period 42. The instrument's receipts bind an instrument identifier, a file digest and a claimed collection time. Its signature scheme also authenticates the signing period.[^model]

| Evidence presented after the exposure | What the laboratory can establish under those assumptions |
| --- | --- |
| A valid signature for period 40 over the receipt marked 09:12 | Exposure of the period-42 state does not enable a fresh signature on a previously unsigned period-40 receipt. |
| A valid signature for period 42 over a receipt also marked 09:12 | Someone holding the exposed state could have signed this receipt. The printed collection time cannot settle who signed it. |
| A valid signature for period 42 over a receipt independently witnessed at 09:33 | If the witness authenticated the complete signed receipt and its time was accurate to one minute, the signature existed by 09:34, before the assumed exposure. |
| A different file presented with the first receipt | The laboratory can hash the file and compare it with the signed digest. The earlier period gives no reason to accept a mismatch. |

Bellare and Miner's security experiment allows an adversary to ask for signatures on chosen messages before receiving the exposed state. To succeed it must produce a valid signature on a message that it never submitted for signing *in the earlier period it now claims*. Re-presenting the laboratory's genuine receipt years later does not win that experiment. Neither does showing that the instrument originally signed incorrect calibration data. Forward security preserves a distinction between authorized old message bytes and newly fabricated ones. The instrument operator still has to explain what its instruments measured.[^experiment]

## How one public key can outlive several secrets

The 1999 construction gives a concrete answer to an apparent puzzle. If yesterday's key is gone, how can a verifier keep using the same public key? In Bellare and Miner's construction each private component advances by squaring modulo a composite integer. The corresponding public component lies a fixed number of squarings from the initial secret. As the private component advances one step, the number of remaining steps to the public component falls by one.[^construction]

Here is one coordinate of a deliberately tiny example. Take the modulus 209, an initial value of 2 and a three-period horizon. The published coordinate is reached after four squarings of the initial value. The first signing period starts after the first squaring.

| Signing period | Private coordinate | Squarings left to the public coordinate | Result modulo 209 |
| ---: | ---: | ---: | ---: |
| 1 | 4 | 3 | 119 |
| 2 | 16 | 2 | 119 |
| 3 | 47 | 1 | 119 |

Check the last two steps by hand. Squaring 16 gives 256, which leaves remainder 47 on division by 209. Squaring 47 gives 2,209, which leaves remainder 119. Each verifier has the same endpoint. The verification equation uses the period to choose the remaining exponent, and the signing challenge includes the period and the message. Copying the period number into a new label cannot move the signing response to that earlier period.[^construction]

This small calculation illustrates correctness. It offers no secrecy, since 209 is visibly 11 times 19. The paper's actual scheme uses multiple secret coordinates, fresh signing randomness and a modulus whose factors are unavailable after setup. Its security argument assumes that factoring the relevant large moduli is hard and models the challenge hash as a random oracle. Merely updating some secret value, or incrementing the counter in front of a conventional signing key, would require its own security argument. The crucial condition is that the *entire* state exposed in period 42 is insufficient to create a fresh signature valid for period 40.[^construction]

## The backup changes the answer

Return to the laboratory. Suppose investigators later find that the exposed machine also had access to a restorable backup of its period-40 secret. The table's first row depended on erasure. Its conclusion cannot be drawn from a period-42 incident report that leaves out the backup. An earlier snapshot capable of reproducing that secret raises the same problem, even if the live device had advanced correctly. A backup containing only public verification keys and signed receipts has a different evidentiary role. It helps recover the records without preserving an old signing capability.[^model][^praos]

The instant staff discover a leak also matters less than the earliest state they have reason to believe was exposed. If the first exposure could have occurred in period 41, a receipt from period 41 loses the protection it appeared to have under the original account. Under ordinary key evolution, a holder of the current private state can advance it just as the signer does. Waiting for the next quarter hour therefore supplies no recovery from a continuing exposure. Establishing a fresh trust relationship for future records and preserving confidence in older records are separate parts of the investigation.[^model]

Period length determines how much evidence is lost to uncertainty *within* one period. If a receipt and the exposure both belong to period 42, the signature alone cannot say which came first. The laboratory can narrow this ambiguity by advancing the state more frequently, at the cost of more updates and erasures. A fixed horizon also introduces a planning cost. One quarter-hour step around the clock consumes 96 periods per day, or 35,040 in a 365-day year. Malkin, Micciancio and Miner developed generic constructions that let the signer start without fixing the lifetime period count in advance. Choosing a horizon and deciding how confidently the instrument can erase or replace state every fifteen minutes are distinct design decisions.[^horizon]

## Who supplies the clock?

The instrument can run ahead, pause or restart late. A period number authenticated by the signature establishes a position in the instrument's key evolution. To equate period 40 with a UTC interval, the laboratory needs evidence that the device followed its published schedule. The independent witness in the third row answers a narrower question without having to reconstruct that schedule. For example, an RFC 3161 time-stamping authority could issue a token for the digest of the *complete signed receipt*. Subject to the authority's clock accuracy, key and policy, that token supplies an independent upper bound on when those bytes existed. A token covering only the calibration file says nothing about whether the instrument had signed it by then.[^time]

A consensus protocol has a related reason to care about old signing rights. In *Ouroboros Praos*, David, Gaži, Kiayias and Russell formalize key-evolving signatures in a model that permits an adversary to corrupt a participant after it has acted. Secure erasure allows a participant to leave past signing rights behind as the protocol advances. The protocol also needs a rule for who may produce a block, assumptions about message delivery, and a bound on adversarial stake. An individual signature cannot settle the choice between two competing chain histories. The paper assigns the signature a precise job inside that larger argument.[^praos]

For the laboratory, preserving a trustworthy morning record comes down to three items it can examine independently. The signature identifies the period and the bytes that were signed. The incident record identifies the earliest exposed state, including any recoverable copies. A time witness can establish when a particular signed receipt already existed. If the operator can substantiate the first two, the period-40 receipt can survive a period-42 exposure. To establish whether the instrument actually made its observation at 09:12, the laboratory must return to the measurement record.

[^model]: Mihir Bellare and Sara K. Miner, [*A Forward-Secure Digital Signature Scheme*](https://cseweb.ucsd.edu/~mihir/papers/fsig.pdf), CRYPTO 1999, sections 1–2. The laboratory, times and receipts are hypothetical.
[^experiment]: Bellare and Miner, [section 2 and the forgery experiment in Figure 2](https://cseweb.ucsd.edu/~mihir/papers/fsig.pdf), especially the conditions on the exposed period, claimed period and earlier signing queries.
[^construction]: Bellare and Miner, [construction in section 4.1, Figure 2, and security theorem in section 4.2](https://cseweb.ucsd.edu/~mihir/papers/fsig.pdf). The three-period example illustrates the squaring identity for one coordinate.
[^horizon]: Tal Malkin, Daniele Micciancio and Sara Miner, [*Efficient Generic Forward-Secure Signatures with an Unbounded Number of Time Periods*](https://cseweb.ucsd.edu/~daniele/papers/MMM.html), EUROCRYPT 2002. The authors give generic composition methods and analyze their storage and time tradeoffs.
[^time]: C. Adams, P. Cain, D. Pinkas and R. Zuccherato, [RFC 3161, sections 2.1 and 2.4.2](https://www.rfc-editor.org/rfc/rfc3161.html#section-2.4.2), 2001, on the time authority, the message imprint, generation time and accuracy.
[^praos]: Bernardo David, Peter Gaži, Aggelos Kiayias and Alexander Russell, [*Ouroboros Praos*](https://eprint.iacr.org/2017/573.pdf), EUROCRYPT 2018, full version, discussion of erasures, the key-evolving signature functionality in Figure 1 and its realization in Appendix B.
