---
title: Constant-Size Commitments to Polynomials and Their Applications
slug: kzg-polynomial-commitments
paper_authors:
- Aniket Kate
- Gregory M. Zaverucha
- Ian Goldberg
venue: Advances in Cryptology – ASIACRYPT 2010, LNCS 6477, pp. 177–194
year: 2010
doi: 10.1007/978-3-642-17373-8_11
paper_url: https://cypherpunks.ca/~iang/pubs/PolyCommit-AsiaCrypt.pdf
tags:
- cryptography
- polynomial-commitments
- pairings
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A supplier commits to an entire calibration curve. How can a customer check one point on the curve using a proof just one group element long?"
key_results:
  - "A commitment to a bounded-degree polynomial and a witness for one evaluation can each occupy one group element in the basic construction."
  - "The opening works because subtracting the claimed value leaves a polynomial divisible by the linear factor for the point being checked."
  - "The public parameters depend on the supported degree. The paper also gives a randomized construction with stronger hiding."
---

{% include research-revision.html %}

## Open one point on a curve

A supplier publishes a commitment to a sensor calibration curve. A customer asks for its value at setting 2. The supplier can send the value and a short witness. If the check passes, the customer has evidence about the polynomial identified by that commitment. Kate, Zaverucha and Goldberg build the check from a familiar fact about division.[^paper]

Work modulo 17. Suppose the curve is *f(X) = X² + 3X + 4*. At 2 it gives 14. Subtract 14 and the polynomial becomes *X² + 3X − 10*, which factors as *(X − 2)(X + 5)*. The quotient *X + 5* is the object the supplier uses to make the witness. Try claiming 13 instead. Subtracting 13 leaves a remainder of 1 when divided by *X − 2*. Both calculations are possible with pencil and paper. The cryptographic problem is letting a customer check that a quotient exists without sending the whole curve.[^paper]

## How the equality reaches the verifier

In section 3.2, setup produces group elements encoding successive powers of a secret field element. The supplier uses these public parameters to encode the polynomial and the quotient at that hidden point. A pairing lets the verifier test the multiplication in the factorization using group elements. The verifier needs the commitment, the point, the claimed value, the witness and authentic public parameters. Someone who already has the commitment can check a new opening without downloading the coefficient list. The maximum degree still matters when generating and storing the parameters.[^paper]

Suppose the customer asks for a calibration table covering every setting and the supplier goes offline after answering the first request. The one opening remains checkable. It establishes nothing about whether the remaining values can be retrieved, or whether the original calibration measurements were accurate. There is also a limit to privacy. The basic commitment is deterministic. If the customer knows that the supplier chose between two published curves, the customer can commit to both candidates and compare. Section 3.3 adds a random polynomial to obtain a hiding construction.[^hiding]

Compare the opening with [Merkle’s authenticated directory](/papers/protocols-for-public-key-cryptosystems/). The Merkle path connects a supplied directory entry to a root through its sibling hashes. Here the witness connects a claimed value to one bounded-degree polynomial through a divisibility relation.

[^paper]: Aniket Kate, Gregory M. Zaverucha and Ian Goldberg, [ASIACRYPT 2010 paper](https://cypherpunks.ca/~iang/pubs/PolyCommit-AsiaCrypt.pdf), sections 3.1–3.2. The calibration curve is an illustrative example.
[^hiding]: Kate, Zaverucha and Goldberg, [published proceedings record](https://doi.org/10.1007/978-3-642-17373-8_11), sections 3.3–3.4 on the two constructions and their hiding properties.
