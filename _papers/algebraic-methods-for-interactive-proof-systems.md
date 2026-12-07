---
title: Algebraic Methods for Interactive Proof Systems
slug: algebraic-methods-for-interactive-proof-systems
paper_authors:
- Carsten Lund
- Lance Fortnow
- Howard Karloff
- Noam Nisan
venue: Journal of the ACM 39(4), pp. 859–868
year: 1992
doi: 10.1145/146585.146605
paper_url: https://lance.fortnow.com/papers/files/ip.pdf
tags:
- cryptography
- interactive-proofs
- counting-complexity
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two assignment counts become one question about a matrix chosen at random. Following that step shows how a verifier can check a difficult count."
key_results:
  - "A polynomial-time verifier can interactively check a claimed value of the permanent of a zero-one matrix with bounded probability of accepting a false answer."
  - "A low-degree polynomial lets the verifier replace two claims about equally sized matrices with one claim at a fresh random point."
  - "The authors use the permanent protocol and complexity-theoretic reductions to obtain interactive proofs for every language in the polynomial-time hierarchy."
---

{% include research-revision.html %}

## How many assignments fit?

Two technicians must each take a different shift. Write a one wherever a technician can work a shift and a zero elsewhere. If both can work either shift, there are two assignments. If each can work only their own shift, there is one. The *permanent* counts these assignments. For a two-by-two table with rows (a, b) and (c, d), its value is ad + bc. For a larger table, each possible one-to-one assignment contributes a product. There can be an enormous number of products to add.[^paper]

Lund, Fortnow, Karloff and Nisan give a verifier a way to check a reported count. Expanding a permanent along a row creates several claims about smaller matrices. Following every branch would soon give the verifier too much work. The paper’s *Shrink* step combines two claims into one. Here is that step with the two shift tables as its endpoints.[^shrink]

## Check a point between the two tables

Keep the two diagonal entries equal to one. Give each off-diagonal entry the value 1 − t. At t = 0 this gives the fully available team, and at t = 1 it gives the restricted team. Use arithmetic modulo 17 so there are seventeen possible choices for t. The permanent along this line is the polynomial 1 + (1 − t)².

The prover sends the coefficients of a polynomial of degree at most two. The verifier checks its values at zero and one against the two reported counts. Only then does the verifier draw a fresh random t. Suppose the draw is 3. The off-diagonal entries now equal −2, and the new permanent claim is 1 + 4 = 5. This matrix need not describe any real schedule. It gives the protocol one smaller list of claims to carry forward.

If either endpoint count was false, a polynomial that passes the endpoint checks must differ from the true polynomial. Their difference has at most two roots. A uniform draw therefore has at most a 2-in-17 chance of turning these false endpoint claims into a true claim at the new point. That is the error bound for **one** illustrative shrink step. The paper selects the field size for the whole computation and continues until the verifier can inspect a one-entry matrix directly.[^shrink]

[^paper]: Carsten Lund, Lance Fortnow, Howard Karloff and Noam Nisan, [authors’ paper](https://lance.fortnow.com/papers/files/ip.pdf), introduction and section 3. The assignment example is illustrative.
[^shrink]: Lund and colleagues, [Theorem 1 and the Expand and Shrink procedures](https://lance.fortnow.com/papers/files/ip.pdf#page=5). The theorem bounds error across the sequence of reductions.
