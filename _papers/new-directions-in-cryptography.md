---
title: "New Directions in Cryptography"
slug: new-directions-in-cryptography
paper_authors: ["Whitfield Diffie", "Martin E. Hellman"]
venue: "IEEE Transactions on Information Theory 22(6), pp. 644–654"
year: 1976
doi: "10.1109/TIT.1976.1055638"
paper_url: "https://www-ee.stanford.edu/~hellman/publications/24.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "Two strangers can calculate the same secret across a public channel. How does either know who is at the other end?"
key_results:
  - "The paper describes public-key encryption and distinguishes it from public-key distribution."
  - "Its modular exponentiation scheme lets each participant combine a private exponent with the other participant’s public value to obtain a shared secret."
  - "The authors identify the integrity of a public-key directory as a separate trust requirement."
tags: [cryptography, authentication, key-agreement]
---

{% include research-revision.html %}

## What has to travel?

Two archives want to exchange confidential records. A courier could deliver a secret key before the first transmission, but the archives have never dealt with each other. Diffie and Hellman ask what each side could publish to let the other establish a secret, even if someone copies every message. Section III develops two ideas. One gives senders a public encryption key. The other lets two parties independently calculate the same secret and then use it with a shared-key cipher.[^original]

## Work the exchange with small numbers

Use the prime 23 and the public base 5. Each archive chooses an exponent and sends the remainder obtained by raising 5 to that exponent and dividing by 23. These deliberately tiny numbers make every step checkable by hand.

| Step | Archive A | Archive B |
| --- | --- | --- |
| Choose a private exponent | 6 | 15 |
| Publish a value | 5⁶ mod 23 = 8 | 5¹⁵ mod 23 = 19 |
| Use the received value | 19⁶ mod 23 = 2 | 8¹⁵ mod 23 = 2 |

Each calculation raises 5 to the product of the same two exponents. Both sides reach 2, although the only values they exchanged were 8 and 19. At this scale an observer can try the exponents one by one. In the intended construction the group and private exponents must make computing the shared value from the public ones infeasible. The identity that makes the arithmetic agree is exact. The difficulty of the observer’s problem is a computational assumption.[^original]

## Who owns the public value?

Suppose the receiving archive finds 19 beside its partner’s name in a directory. Nothing in the equality above establishes who wrote that entry. An incorrect directory could lead the archive to agree on a secret with a different party. This is why section III explicitly calls for protecting the public directory against changes. Readers need access to the entries. Only an authorized party should be able to change the key listed for an archive.[^original]

Read sections III and IV together. Notice where the authors shift from keeping a communication private to giving a recipient evidence about a message’s origin. In a distributed service, verifying a signature leaves open the question of which keys have a vote. For that next step, see [The Sybil Attack]({{ '/papers/the-sybil-attack/' | relative_url }}).

[^original]: Whitfield Diffie and Martin E. Hellman, [New Directions in Cryptography](https://www-ee.stanford.edu/~hellman/publications/24.pdf), especially sections III–IV. The numerical example above illustrates the published construction.
