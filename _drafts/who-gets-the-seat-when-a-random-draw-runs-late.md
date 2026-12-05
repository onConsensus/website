---
title: "Who Gets the Seat When a Random Draw Runs Late?"
subtitle: "An IETF committee selection and a ten-ticket draw show how a losing entrant can verify the result, even when the randomness arrives late."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: governance
tags: [randomness-beacons, sortition, drand]
excerpt: "An IETF committee selection and a ten-ticket draw show how a losing entrant can verify the result, even when the randomness arrives late."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

A blank line helped change the announced result of the Internet Engineering Task Force's 2024 nominations committee draw. The lottery numbers were public. The selection algorithm was public. But the file fed to the program began with an extra newline, and the program turned it into an extra prefix on the seed. A second input had a problem of its own. The published pool contained 163 names, while the file used for selection contained 162. After a reader flagged the discrepancy, the committee chair published the corrected inputs and results. A reader could now explain why the answers differed.[^1]

A protocol community drawing a seat on a review panel can replace the lotteries with a randomness beacon. It still has to settle which people occupy which positions in the list, which future round counts and what happens when the result is late. Each choice can change who gets the seat. A losing entrant ought to be able to answer one question. Once the designated random bytes arrived, did the rules everyone had seen in advance permit any other winner?

## The part of the draw that happens first

In 2025 the IETF NomCom chair moved the lottery dates used as seeds. The reason was timing. Volunteers could challenge the pool until 7 July, so all the seed sources were moved past that deadline. The final announcement identified 192 volunteers in their selection order and said when the first and last seeds were expected. An entrant could inspect the list before knowing which positions would win. The IETF used lotteries in this case. Its public record illustrates the sequencing problem that also arises with a cryptographic beacon.[^2]

For a single-seat draw, the equivalent commitment can be small. Publish the ordered roster as a downloadable file. Give entrants time to check inclusion, duplicates and the rule that assigns one entry to each eligible person. After resolving challenges, publish the file's digest, the selection rule, a specific beacon network and a future round number. Put those details somewhere independently witnessed before the round, such as an announcement archive whose subscribers already have copies. A digest printed beside the eventual winner lets a reader check a file's contents. The earlier announcement supplies the separately important evidence of *when* the organizer committed to those contents.[^3]

Consider a roster that is alphabetized for display but ordered by database insertion time in the selection script. An entrant can be on both lists and occupy a different position in each. Freezing a screenshot leaves the ambiguity intact. Publishing the exact bytes and stating that the first line has index zero resolves it. Eligibility still needs its own evidence. Ten independently verifiable ticket positions give someone who controls two eligible tickets two chances.

## What a beacon signature establishes

A drand network holds a signing key in shares. In each round participants sign a prescribed message. Once enough distinct valid shares are available, they combine into one signature under the network's public key. Different qualifying sets of participants arrive at the same signature for the same message. Drand derives the public random bytes by hashing that signature. In an unchained network the signed input is determined by the round number. A chained network also incorporates the previous round's signature. That difference matters when a reader verifies an archived result.[^4]

The organizing committee should name the network's chain hash and record its scheme and expected public key before the draw. A reader can then verify the selected round using a client configured with those trusted parameters. It can fetch the round from a second relay if the first is down. Once the signature verifies, hashing its bytes gives the randomness used for selection. Merely copying the relay's hexadecimal randomness field leaves the reader relying on the relay. Asking it for the “latest” round also leaves the chosen round dependent on when the request happened to arrive.[^5]

There are two distinct promises here. Under the threshold assumptions, one signer acting alone cannot calculate a future output when the threshold exceeds one. Holders of a threshold of shares can sign a known round input ahead of its scheduled release. In chained mode that input includes the previous signature. And even if nobody can know the answer early, too few reachable signers can delay publication. Compare a single-key verifiable random function as described in RFC 9381. A public proof lets readers verify the output for a fixed key and input, but the private key holder can evaluate that input before publishing. A panel offering a seat has good reason to ask both who could see the answer early and who could keep everyone else waiting.[^6]

## Ten tickets and one seat

Suppose the roster contains the ASCII identifiers `ticket-00` through `ticket-09` in ascending order. Each line ends with a single line-feed byte, including the last. The SHA-256 digest of those ten lines is `3b9fd07b50e51c2a1cd35711cec421f4bd756fbf91c585abead432c7222b371d`. Anyone checking that value is working from the same ordered roster.

One tempting rule takes the first random byte and divides it by ten, keeping the remainder as the index. A byte has 256 possible values. The first six positions each have 26 ways to win, while the last four have 25. The difference comes entirely from the organizer's arithmetic, even with an ideal source of random bytes.

An exact rule for this particular roster scans the bytes from left to right, accepts the first value below 250 and takes its remainder modulo ten. Now every position has exactly 25 representatives among accepted values. If all 32 bytes are rejected, the rule moves to the immediately following numbered round on the same chain and repeats. Advancing on that condition requires publishing the verified bytes that triggered it. A slow response from the relay never satisfies the condition.

Readers can exercise the rejection case with a fixed test input. The SHA-256 digest of the ASCII text `onconsensus practice draw 162`, with no trailing newline, starts with `fb a4`. The first byte equals 251 and is discarded. The second equals 164, giving index 4 and selecting `ticket-04`, the fifth entry. This deliberately chosen example tests the conversion from bytes to a seat. It supplies no evidence of a live draw or of the authenticity of a beacon signature.

Here is the full check using Python’s standard library. The two hashes serve different purposes. One commits to the roster’s bytes. The other supplies a reproducible practice input.

```python
from hashlib import sha256

tickets = [f"ticket-{i:02d}" for i in range(10)]
roster = ("\n".join(tickets) + "\n").encode("ascii")
print(sha256(roster).hexdigest())
sample = sha256(b"onconsensus practice draw 162").digest()
index = next(value for value in sample if value < 250) % len(tickets)
print(sample[:2].hex(), tickets[index])  # fba4 ticket-04
```

## The price of a second try

Suppose the draw rules give the chair a seemingly minor power. If the primary result is late, the chair can use a backup draw. Whose clock decides what counts as late? Can the chair know the first result before others can retrieve it? If the chair can retain a favorable result and discard an unfavorable one for an independent second draw, a preferred ticket among ten wins with probability 19 percent. It wins on the first try one time in ten, plus one time in ten in the nine cases out of ten when the first try misses. A genuine outage by itself creates no such advantage. The calculation depends on the power to choose after learning an outcome.[^7]

For a panel that can tolerate a delay, the simpler published rule is to wait for the designated round and accept a valid copy from any relay. The price is explicit. If the network never produces the round, the seat stays vacant under this procedure. A panel that must meet a fixed deadline needs an equally explicit rule for who serves in the interim and who records a missed deadline. Otherwise the first serious outage hands the choice of winner to whoever interprets the calendar.

The most informative public record of this particular draw would fit in two messages. The first would contain the roster, commitment, future round and rules. The second would contain the signed round and the byte-by-byte selection, with enough information to reproduce the winning position. The first gives the losing entrant a way to check that the organizer was bound in advance. The second gives them a way to catch a blank line.

[^1]: [The chair's correction, 7 July 2024](https://mailarchive.ietf.org/arch/msg/ietf-announce/GfCeGkAv3VEymrzBf-PasOB0WzU/)

[^2]: [Revised seed schedule](https://datatracker.ietf.org/nomcom/ann/1833819/) · [Final pool and order](https://datatracker.ietf.org/nomcom/ann/1870731/)

[^3]: [RFC 3797, sections 2 and 5](https://www.rfc-editor.org/rfc/rfc3797.html#section-2)

[^4]: [Drand cryptography documentation](https://docs.drand.love/docs/cryptography/)

[^5]: [Drand protocol specification](https://docs.drand.love/docs/specification/) · [Verifying clients](https://docs.drand.love/developer/clients/)

[^6]: [Drand security model](https://docs.drand.love/docs/security-model/) · [RFC 9381, sections 2 and 3](https://www.rfc-editor.org/rfc/rfc9381.html#section-2)

[^7]: [RFC 3797, section 3.1, on delayed and cancelled sources](https://www.rfc-editor.org/rfc/rfc3797.html#section-3.1)
