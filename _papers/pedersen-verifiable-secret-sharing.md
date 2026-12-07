---
title: Non-Interactive and Information-Theoretic Secure Verifiable Secret Sharing
slug: pedersen-verifiable-secret-sharing
paper_authors:
- Torben Pryds Pedersen
venue: Advances in Cryptology — CRYPTO ’91, LNCS 576, pp. 129–140
year: 1992
doi: 10.1007/3-540-46766-1_9
paper_url: https://www.cs.cornell.edu/courses/cs754/2001fa/129.PDF
tags:
- cryptography
- secret-sharing
- verifiable-secret-sharing
- commitments
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A custodian wants to check a recovery share before locking it away. What public evidence can the dealer supply while keeping the recovery secret private?"
key_results:
  - "Each recipient can verify a private pair of share values against public commitments to polynomial coefficients."
  - "With honest sharing, the public commitments and fewer than the threshold number of private shares leave the distribution of the secret unchanged."
  - "The consistency guarantee depends on the dealer being unable to compute the discrete logarithm relating the public group generators."
---

{% include research-revision.html %}

## A check before the envelopes go into storage

Three custodians receive recovery shares. Any two should be able to recover the secret. One custodian discovers an illegible number on the delivery slip. Can she check the replacement herself, while the envelopes are still open? Pedersen gives each custodian two private numbers and gives everyone the same public commitments. She can use her own pair to verify that it fits the published record. She needs no messages from the other custodians for this check.[^sharing]

Start with a two-person recovery threshold. The dealer chooses a line whose value at zero is the secret, just as in [Shamir’s scheme]({{ '/papers/how-to-share-a-secret/' | relative_url }}). The dealer also chooses a random masking line. For an example, let the two lines be 4 + 3x and 2 + 5x, with values reduced modulo 11. The first custodian’s pair, at x = 1, is (7, 7). The second’s, at x = 2, is (10, 1).

## Use both numbers to check one share

To commit to a coefficient *u* with a mask *v*, the dealer publishes the remainder of 2ᵘ × 3ᵛ modulo 23. Both bases have order 11, so exponents wrap on the same eleven values as the lines. The commitment to the constant coefficients is 2⁴ × 3², which gives 6. The commitment to the slopes is 2³ × 3⁵, which gives 12.[^sharing]

| Custodian | Check using her private pair | Check using public commitments |
| --- | --- | --- |
| At x = 1 | 2⁷ × 3⁷ gives 3 modulo 23. | 6 × 12 gives 3 modulo 23. |
| At x = 2 | 2¹⁰ × 3¹ gives 13 modulo 23. | 6 × 12² gives 13 modulo 23. |

The second commitment is raised to the custodian’s position because the slopes in both lines are multiplied by that position. Later, the two custodians can recover the original secret from their first coordinates alone. The values rise from 7 to 10 in one step, so stepping back from 7 gives 4.

## Who must be unable to compute what?

A uniformly random mask makes each coefficient commitment equally likely at every point in the group, for every fixed coefficient. The paper proves a stronger statement covering the commitments *together with* any collection of fewer than the threshold number of honestly issued shares. A custodian’s view leaves her prior odds for the secret unchanged. Consistency has a different premise. If an efficient dealer could issue accepted shares leading to conflicting secrets against the same commitments, the paper shows how this would contradict the assumed difficulty of finding the discrete logarithm between the two bases. The tiny group above only illustrates the checks. The real setup requires suitable generators whose relation the dealer cannot compute.[^guarantees]

[^sharing]: Torben Pryds Pedersen, [full paper](https://www.cs.cornell.edu/courses/cs754/2001fa/129.PDF), sections 3–4 on commitments, sharing and local verification. The numerical example is illustrative.
[^guarantees]: Pedersen, Theorems 4.3 and 4.4. The [publisher’s record](https://link.springer.com/chapter/10.1007/3-540-46766-1_9) identifies the CRYPTO ’91 conference and the 1992 proceedings edition.
