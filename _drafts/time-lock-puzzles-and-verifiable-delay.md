---
title: "Can a Cryptographic Time Lock Keep a Calendar Date?"
subtitle: "MIT’s 1999 puzzle was solved fifteen years early. Follow twelve squarings and one short proof to see what an archive can promise about a release date."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [time-lock-puzzles, verifiable-delay-functions, timed-release-cryptography]
excerpt: "MIT’s 1999 puzzle was solved fifteen years early. Follow twelve squarings and one short proof to see what an archive can promise about a release date."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

In 1999, MIT posed a puzzle whose answer was intended to emerge around 2034. The instructions specified roughly 80 trillion successive squarings. In 2019, Bernard Fabrot delivered the answer after about three and a half years of computation. Rivest’s original estimate assumed a computer running continuously for 35 years, upgraded to the fastest model available each year. Fabrot finished fifteen years before the target date.[^mit]

That distinction matters to anyone promising a release date. Imagine an archive that wants to publish a sealed letter today and let everyone open it at noon on its centenary. It can give readers a calculation that takes considerable effort to finish. It can give them an efficient way to check a reported answer. To turn either promise into a statement about noon, it needs evidence about when the calculation could begin, how fast it could run, and who already knew the contents.

## How to seal a key behind repeated squaring

In the time-lock puzzle proposed by Ronald Rivest, Adi Shamir and David Wagner, the sender encrypts the letter with a random key. She then disguises the key with a number that the reader can recover by squaring a starting value repeatedly. The public puzzle includes a modulus *N*, the starting value *x* and a count *T*. Every squaring uses the previous result and takes its remainder modulo *N*. After *T* squarings the result is *x* raised to the power 2<sup>T</sup>, reduced modulo *N*.[^rsw]

Why can the sender seal the envelope this morning if opening it is meant to occupy a reader for years? She chose the two primes whose product is *N*. With the factors she can compute the order of the multiplicative group, reduce the enormous exponent modulo that order, and reach the same result quickly. She can now disguise the key and discard the factors and key. A recipient who has only the published puzzle faces the repeated squarings, assuming the parameters were chosen well and the sequentiality assumption holds.[^rsw]

There are two human decisions in the archive’s promise. Someone must start and keep a calculation running if the archive expects an answer by its anniversary. And a custodian who already had the letter or retained its key could release it early. A copy of the published puzzle tells a reader very little about either decision.

## How a stranger can check an answer

Suppose a volunteer sends the archive an answer and claims to have completed a long run. Asking a second volunteer to start again would make verification as slow as the original work. A verifiable delay function (VDF) adds a short proof. Under its security assumptions, the function has a unique valid output for a given input and parameters, computing that output on a fresh input takes sequential work, and checking it costs much less. A verifier learns that the answer is correct. Anyone who receives the answer and proof can forward them, so the proof carries no record of which volunteer did the work.[^vdf][^wes]

Benjamin Wesolowski’s proof uses division with remainder. A small example makes the reason visible. Choose *N* = 253, *x* = 9, and *T* = 12. The first three squarings produce 81, 236 and 36. After the twelfth, the answer *y* is 75. For the arithmetic demonstration, take the prime challenge to be 13. Dividing the exponent gives 4,096 = 315 × 13 + 1. The prover supplies one group element, 9<sup>315</sup> modulo 253, which equals 188.[^survey]

| What the verifier can compute | Result |
| --- | --- |
| Remainder of 2<sup>12</sup> modulo 13 | 1 |
| Proof raised to the challenge, 188<sup>13</sup> modulo 253 | 177 |
| Multiply by the remaining factor, 177 × 9<sup>1</sup> modulo 253 | 75 |

The last number matches the claimed answer. The proof works because multiplying powers of 9 adds their exponents. Raising the proof to the thirteenth power accounts for 4,095 of the exponent. The last factor of 9 supplies the missing one. A verifier can find the remainder by modular exponentiation even when 2<sup>T</sup> is too large to write down. Changing the claimed answer to 76 while keeping the example inputs and proof gives a mismatch. At this tiny scale the arithmetic is easy on both sides. The saving becomes consequential when *T* is large.[^wes][^survey]

Two shortcuts make this table teachable. The public modulus factors as 11 × 23, and the challenge prime is fixed on the page. The noninteractive Wesolowski construction uses a suitable group of unknown order and derives its large prime challenge from the statement being proved. In the formulation surveyed by Boneh, Bünz and Fisch, that statement includes the group, the starting element, the proposed result and the iteration count. Both prover and verifier can derive the same challenge after the result has been chosen.[^survey]

## What a network can learn about time

Chia puts this distinction to work. Its *timelords* evaluate a VDF and send proofs to the network. The challenge determines a class group in which the repeated squarings take place. Using this group avoids asking a trusted organizer to generate and destroy the factors of an RSA modulus. Timelords working on the same input and iteration count arrive at the same result. A full node can check the proof and use the result in the chain. Chia even allows a larger proof to be replaced with a smaller one for the same computation. The underlying result survives that change of evidence.[^chia][^timelords]

Consider two hypothetical devices asked to do 67,108,864 sequential steps. At a constant two microseconds per step the run takes about 134 seconds. At half a microsecond per step it takes about 34 seconds. Both devices produce the same valid output. Those times are an illustration, independent of Chia’s hardware. A fresh, unpredictable challenge can establish that useful computation began after some event, assuming nobody had early access to the challenge. Converting the work into a lower bound in seconds also requires a defensible bound on the fastest evaluator. A device that starts late or stops halfway can deliver the answer arbitrarily later.[^vdf]

For the archive, the decisive question is what a reader should be able to verify on the anniversary. If the aim is a public computation whose progress depends on successive work, publish the challenge, parameters and verification rule. If the letter must remain confidential until noon even while computers improve for a century, the clock has to enter the design somewhere else. The original time-lock paper also considered custodians entrusted to release secret information on a specified date. That gives the archive different questions to answer publicly. Who holds the key shares, how many custodians can authorize release, and what happens if too few are available at noon? The mathematics can certify an answer to a puzzle. Keeping an appointment calls for an account of who, or what, will open the letter.[^rsw]

[^mit]: MIT CSAIL, [*Time-Lock Crypto Puzzle, and Time Capsule of Innovations*](https://www.csail.mit.edu/time-lock-crypto-puzzle-and-time-capsule-innovations), May 2019. Rivest describes his original hardware forecast on page 1 of the [2019 puzzle specification](https://people.csail.mit.edu/rivest/pubs/Riv19f.new-puzzle.pdf).
[^rsw]: Ronald L. Rivest, Adi Shamir and David A. Wagner, [*Time-lock puzzles and timed-release Crypto*](https://publications.csail.mit.edu/lcs/pubs/pdf/MIT-LCS-TR-684.pdf), 1996, §§1–2. Equation 5 describes how the puzzle masks the separate message key.
[^vdf]: Dan Boneh, Joseph Bonneau, Benedikt Bünz and Ben Fisch, [*Verifiable Delay Functions*](https://cs.stanford.edu/people/dabo/pubs/abstracts/VDF.html), CRYPTO 2018. The definition distinguishes sequential evaluation, efficient verification and uniqueness.
[^wes]: Benjamin Wesolowski, [*Efficient verifiable delay functions*](https://eprint.iacr.org/2018/623), EUROCRYPT 2019. The construction and its security assumptions distinguish verification soundness from sequentiality.
[^survey]: Dan Boneh, Benedikt Bünz and Ben Fisch, [*A Survey of Two Verifiable Delay Functions*](https://crypto.stanford.edu/~dabo/pubs/papers/VDFsurvey.pdf), 2018, §§2–3. The table uses original, deliberately small parameters for the Wesolowski verification equation.
[^chia]: Chia documentation, [*Proof of Time (VDFs)*](https://docs.chia.net/chia-blockchain/consensus/proof-of-time/), on class groups and replaceable proofs.
[^timelords]: Chia documentation, [*Timelords*](https://docs.chia.net/chia-blockchain/architecture/timelords/), on concurrent evaluators and proof broadcasting.
