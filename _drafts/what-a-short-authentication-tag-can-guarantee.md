---
title: "What a Short Authentication Tag Can Guarantee"
subtitle: "Count all 289 keys for a gauge reading, then see how message length and a receiver’s second decision change the calculation."
author: guillaume-lauzier
date: 2026-12-07 00:03:00 +0300
section: cryptography
tags: [authentication, universal-hashing, information-theoretic-security]
excerpt: "A worked Carter–Wegman example explains the odds behind an accepted tag, the price of authenticating long records, and which secret gets used up."
license: CC-BY-SA-4.0
math: true
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

A tide gauge sends a reading across a public radio link. Everyone on the shore can hear the level. The harbor office wants to know whether the reading it accepts is the one the gauge sent. Imagine that a reading and its authentication tag can each take only seventeen values. Even an outsider who knows no secrets can guess a tag. What would it take to prove that an outsider with unlimited computing power can do no better than guess?

J. Lawrence Carter and Mark Wegman introduced families of hash functions for which one can bound, over a random choice of function, the chance that two distinct inputs land in the same place. Their subsequent work on authentication calls for a stronger kind of counting. Someone listening to the radio already has a *correct* reading and tag. The useful question is what that observation tells the listener about the correct tag on a *different* reading. The gauge below is a small example constructed to make the count visible.[^foundations]

## Seventeen keys survive the first observation

Before transmission, the gauge and the office privately draw two independent numbers, $$a$$ and $$b$$, each uniformly from 0 through 16. For a reading $$x$$, they compute the tag $$t=ax+b\pmod{17}$$. Reduction modulo 17 leaves the remainder after division by 17. The modulus is prime, so every nonzero remainder has a multiplicative inverse. For this first experiment the receiver makes one decision about one expected transmission.

Suppose the secrets are 7 and 4 and the gauge reports level 9. Its tag is 16, since $$7\cdot9+4=67$$ and $$67=3\cdot17+16$$. The office repeats the calculation. A listener who hears 9 and 16 can narrow down the original 289 pairs. For each possible slope $$a$$, exactly one offset works, namely $$b=16-9a\pmod{17}$$. All seventeen remaining pairs had the same probability before the transmission, so they still have the same probability after it.

Consider what four of those possible keys imply for level 3.

| Possible slope | Offset consistent with the broadcast | Tag for level 3 |
| ---: | ---: | ---: |
| 0 | 16 | 16 |
| 1 | 7 | 10 |
| 2 | 15 | 4 |
| 7 | 4 | 8 |

The third column runs through all seventeen values once if the table is completed. Its formula is $$16+(3-9)a\pmod{17}$$. Multiplying by the nonzero difference permutes the field, as does adding 16. Any other level distinct from 9 gives the same counting result. Observing a genuine transmission therefore leaves the probability of correctly predicting a specified different level’s tag at exactly 1/17 on one try. Choosing that different level after hearing the transmission offers no advantage because the count holds for every choice.

This property is *pairwise independence*. Before seeing either transmission, any ordered pair of tags for two specified distinct readings occurs under exactly one of the 289 keys. Conditioning on the first tag leaves the second uniform. If the office receives an unsolicited reading before the gauge transmits anything, the independent offset also makes its tag uniform. These are two experiments, each with its own description of what the listener knows. Neither probability estimates the chance that a storm damaged the gauge or that its operator recorded the wrong level.[^definitions]

## What changes when a reading becomes a record

Suppose the gauge now sends a fixed record of $$L$$ field elements containing a site identifier, a sequence number and measurement data. Both ends must agree on field order and on how each possible record becomes one vector. Two physical records encoded as the same vector are identical to the mathematics. For variable-length records, an unambiguous length or an equivalent encoding rule is part of the construction.[^polynomial]

Use a prime modulus $$p$$ and let the message’s elements be $$m_1,\ldots,m_L$$. One illustrative hash with secret evaluation point $$a$$ is

$$
H_a(M)=m_1a+m_2a^2+\cdots+m_La^L\pmod p.
$$

Send the tag $$H_a(M)+b$$ using an independent, uniformly chosen secret mask $$b$$. The mask makes the authentic tag uniform for every fixed choice of $$a$$. For two distinct records, ask how often their hashes differ by *any specified amount* $$d$$. The equation $$H_a(M')-H_a(M)-d=0$$ is a polynomial equation in the secret point. At least one coefficient on a positive power differs because the records are distinct. Subtracting a constant leaves that coefficient intact. A nonzero polynomial of degree at most $$L$$ over a field has at most $$L$$ distinct roots. When $$L<p$$, the fraction of qualifying keys is at most $$L/p$$.[^polynomial]

This explains both the positive powers in the formula and the choice of probability to bound. A hash collision asks about the special case $$d=0$$. Authentication after one observed tag requires a bound for every possible tag difference. The common mask cancels in that comparison. The remaining uncertainty comes from the evaluation point, and the masked genuine tag has left that point uniformly distributed. The resulting bound can depend on the length of a record even when the tag format stays exactly the same.

Take $$p=65{,}537$$ and a fixed record of 16 elements. A guess before any transmission succeeds with probability $$1/65{,}537$$. After one genuine transmission the bound for a different record in that slot is $$16/65{,}537$$, about 0.0244 percent. The second number is a ceiling over record pairs and tag differences. Some of the corresponding polynomials have fewer roots. Quoting the first number alone would drop the very observation the radio makes available.

## Which secret pays for tomorrow’s reading?

The one-transmission calculation spent a fresh mask. For a schedule of readings, suppose the gauge and office reserve a distinct secret mask for each numbered time slot and retain a common hash key. Across honest transmissions, the masks make the sequence of tags uniformly distributed even for a listener who knows the readings. This statement requires fresh, independent, secret mask values. A publicly visible slot number can identify the right mask at each end. It contributes no secret randomness of its own.[^recycling]

The office also has to decide what a slot means. Accepting yesterday’s authentic packet a second time would not require anyone to predict a tag for a different message. The receiver needs to recognize which slot and direction it expects and enforce its rule for previous decisions. And a public observer cannot turn a successful symmetric check into proof that the gauge alone authored the packet. The office itself holds everything required to produce the same tag.

There is a further source of evidence even when masks are managed perfectly. If a receiver announces whether a changed reading passed, that decision can reveal something about the retained hash key. Fresh masks hide the hash values that accompany honest messages. They do not erase the receiver’s subsequent verdict. Christopher Portmann’s composable analysis accounts for this feedback. In the model of his Corollary 7, composing $$n$$ authentication rounds with per-round error parameter $$\varepsilon$$ gives total error at most $$n\varepsilon$$. This is a bound on the whole interaction. It does not assign every later attempt the original conditional probability regardless of what has happened.[^recycling]

A practical system can cut the amount of preshared secret material by deriving pads from a secret key and a nonce. UMAC, for example, specifies a block-cipher-based pad function and its own keyed universal hash. Its bound includes a computational assumption about the cipher. That design choice changes what unlimited computing power means in the opening question. The harbor office can keep its original promise even to a listener with unlimited computing power only under the assumptions it counted on. For this construction, the budget includes a secret hash key, fresh shared randomness for each reading, a maximum record length and a limit on how many verification decisions the receiver will make.[^umac]

[^foundations]: J. Lawrence Carter and Mark N. Wegman, [*Universal Classes of Hash Functions*](https://research.ibm.com/publications/universal-classes-of-hash-functions--1), 1979. Mark N. Wegman and J. Lawrence Carter, [*New Hash Functions and Their Use in Authentication and Set Equality*](https://research.ibm.com/publications/new-hash-functions-and-their-use-in-authentication-and-set-equality), 1981.
[^definitions]: Christopher Portmann, [*Key Recycling in Authentication*, section 2.3](https://arxiv.org/pdf/1202.1229#page=4), for strong universality, the difference condition and its relation to a masked tag. The example here uses addition in a prime field.
[^polynomial]: The Berkeley *Structure of Secure Systems* text derives the root-count argument for a length-sensitive polynomial encoding in [chapter 4, on the Carter–Wegman MAC](https://securitybook.eecs.berkeley.edu/chapters/lec04.html). The fixed-length construction and bound in this article use the displayed positive powers and modular difference.
[^recycling]: Christopher Portmann, [*Key Recycling in Authentication*, sections 5–6, especially Corollary 7](https://arxiv.org/pdf/1202.1229#page=16). The paper analyzes repeated Wegman–Carter authentication and explicitly models access to verification outcomes.
[^umac]: Ted Krovetz, editor, [RFC 4418, sections 3–6](https://www.rfc-editor.org/rfc/rfc4418.html#section-3), on UMAC's construction, pad derivation and security bounds.
