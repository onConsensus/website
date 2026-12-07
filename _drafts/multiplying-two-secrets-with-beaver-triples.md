---
title: "How Do You Multiply Two Numbers Neither Server Knows?"
subtitle: "A theatre company and a workshop want to release one labour estimate. A multiplication prepared before the bid lets two computing services add up the hours without seeing the designs or rates."
author: guillaume-lauzier
date: 2026-12-07 00:00:00 +0000
section: cryptography
tags: [multiparty-computation, secret-sharing, beaver-triples]
excerpt: "Follow one multiplication through two servers’ secret shares, then count the randomness, communication and trust required to release a total."
license: CC-BY-SA-4.0
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

A theatre company needs a labour estimate for an unannounced production. The design calls for six moving platforms and four painted backdrops. A workshop budgets eight hours per platform and three per backdrop. The producer needs one number, sixty hours. The designer wants to keep the set under wraps, and the workshop has agreed to disclose only the total hours. Can two computing services produce the estimate if neither receives the inventory or the rates in full?

Suppose each input owner splits each number between the services. One service can add its shares of two numbers, the other can do the same, and the sums will fit together correctly. Multiplication is where this arrangement gets interesting. When two people multiply their own shares locally, each misses a term involving a share held by the other. Donald Beaver’s circuit-randomization technique supplies those missing terms using secret random numbers whose product was prepared before the designer even chose a workshop.[^beaver][^guide]

## Why local multiplication gives the wrong answer

For an example small enough to check by hand, do all the arithmetic modulo 101. To split six, the designer can draw a number uniformly from 0 through 100, give it to the first service, and give the second service whatever brings the total to six modulo 101. Suppose the draws produce the following shares. The reader can see both columns to check the calculation. Each service receives only its own column over a private channel.

| Quantity | First service | Second service | Reconstructed value |
| --- | ---: | ---: | ---: |
| Platforms, x | 35 | 72 | 6 |
| Hours per platform, y | 56 | 53 | 8 |

If the services multiply their own shares and add the products, they get 19 modulo 101. The correct product is 48. Expand the ordinary product of two sums on paper. The local products account for 35 times 56 and 72 times 53. The expansion also contains 35 times 53 and 72 times 56. Sending each service the other’s input shares would let it finish the arithmetic and reconstruct the private inputs along the way. The question is how to account for those cross terms while the inputs stay shared.[^guide]

## A multiplication prepared before the inputs arrive

An ideal preprocessing service picks two independent uniform field elements, *a* and *b*, computes *c = ab*, and provides a fresh additive sharing of each of the three values. This correlated randomness is a **Beaver triple**. The two computing services can receive it before either knows which part of the set will occupy this multiplication gate. For our example, take *a* = 19 and *b* = 14. Their product, 266, has remainder 64 modulo 101. Here is one way the preprocessing could split those numbers.[^guide]

| Preprocessed quantity | First service | Second service | Reconstructed value |
| --- | ---: | ---: | ---: |
| Mask a | 8 | 11 | 19 |
| Mask b | 40 | 75 | 14 |
| Product c | 32 | 32 | 64 |

The services now subtract their shares of *a* from their shares of *x*. They disclose the two differences, 27 and 61, to each other, giving a public value *d* = 88. For *y* minus *b*, the differences are 16 and 79, giving *e* = 95. Opening both differences takes a single exchange when the two messages travel together. To see what 88 reveals, imagine fixing any possible *x*. Exactly one of the 101 equally likely choices of *a* would produce 88. The same reasoning holds for *e* with its independent mask. Each opening has the same distribution whichever input it masks. This reasoning assumes fresh, hidden masks and properly randomized shares.[^guide]

Every service can now use the identity *xy = (a + d)(b + e) = c + db + ea + de*. The first three terms on the right have shares that each service can compute locally. The last term is public, so the parties agree to add it to the first service’s share alone. Here *de* reduces to 78. The first service obtains *32 + 88 × 40 + 95 × 8 + 78*, or 47 modulo 101. The second obtains *32 + 88 × 75 + 95 × 11*, or 1 modulo 101. Together those answers represent 48. The product itself can stay in two pieces.

A second, independent triple handles the four backdrops at three hours each. Its output shares represent 12. Each service adds its two output shares and sends its one resulting share to the producer. The producer combines them and gets 60. The separate category estimates never need to be opened. As an ordinary integer, 60 is meaningful because we have also bounded the inputs. If the agreement allows two categories, each with at most six items and at most eight hours per item, the largest total is 96. The modulus represents every permitted total uniquely. Without a bound, a total of 161 would produce the same field element as 60.

## How much work moved offline?

In this two-category circuit, both products can share an online communication round because their inputs are ready at the same time. The consumable cost is still two triples. Extend the estimate to 1,000 categories and the same dependency pattern holds. For this protocol the online multiplication layer now opens 2,000 masked field elements and consumes 1,000 triples. Input delivery and output reconstruction are additional steps. If the shared total itself becomes an input to another multiplication, that gate must wait for the first layer. The number of gates helps size the preprocessing inventory. The longest chain of dependent multiplications helps estimate the number of online exchanges.[^beaver][^guide]

Where do the triples come from? A dealer that generates the masks must be trusted with the role, including keeping them away from anyone who sees the openings. A distributed preprocessing protocol replaces the dealer with another computation and a set of assumptions about its participants. Damgård, Pastro, Smart and Zakarias describe one such construction, commonly called SPDZ. It uses somewhat homomorphic encryption during preprocessing and attaches authentication information to shared values so the online protocol can check openings. Its claim against actively dishonest participants depends on these additional mechanisms. An ordinary additive share comes with no such integrity check. If the third value in a purported triple differs from the required product by one, the expansion above delivers an answer off by one, even when the two services follow every online step faithfully.[^spdz]

## What can the producer learn from sixty hours?

In the pencil calculation the two services follow the protocol and keep their shares separate. Two collaborating services holding both halves could reconstruct the inputs directly. There is also information that a recipient can learn without access to any shares. Suppose the producer already knows both rates and knows that the design calls for four backdrops. Subtracting twelve from sixty and dividing by eight tells it exactly how many platforms the show uses. A correct private computation can keep intermediate values hidden and still produce an output that answers a sensitive question.[^guide]

That distinction changes the theatre company’s procurement decision. The producer can reasonably ask how the services will obtain and check two independent triples, and who may combine the final shares. The designer has a different question for the producer. Is a category count already inferable from the total and the records on its desk? The first question can be settled by examining a protocol. The second requires examining the recipient’s information and the choice of what to release.

[^beaver]: Donald Beaver, [*Efficient Multiparty Protocols Using Circuit Randomization*](https://link.springer.com/chapter/10.1007/3-540-46766-1_34), CRYPTO ’91, pp. 420–432. The design, labour rates and services are illustrative.
[^guide]: David Evans, Vladimir Kolesnikov and Mike Rosulek, [*A Pragmatic Introduction to Secure Multi-Party Computation*](https://securecomputation.org/docs/pragmaticmpc.pdf), chapter 1 on private function evaluation and section 3.4 on multiplication with preprocessed triples. The numbers and the assignment of the public term above are specific to this additive-sharing example.
[^spdz]: Ivan Damgård, Valerio Pastro, Nigel Smart and Sarah Zakarias, [*Multiparty Computation from Somewhat Homomorphic Encryption*](https://eprint.iacr.org/2011/535), CRYPTO 2012. See the online arithmetic protocol, its checks on opened values and its separate construction of the preprocessing phase.
