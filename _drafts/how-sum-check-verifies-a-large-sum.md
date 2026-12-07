---
title: "How Sum-Check Verifies a Large Sum"
subtitle: "Two rounds over a field of seventeen elements show why a verifier can trust a total, and what it still has to know about the underlying table."
author: guillaume-lauzier
date: 2026-12-07 00:01:00 +0300
section: cryptography
tags: [sum-check, interactive-proofs, polynomial-commitments, zero-knowledge]
excerpt: "Trace a four-row audit from a claimed total to one polynomial evaluation, then see where soundness, verification cost, and privacy enter."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-07
math: true
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

An archive reports that it has processed twelve boxes from a selected set of collections. It keeps two tables in the same order. One holds the number of boxes processed from each collection. The other marks which collections belong in the report. The reviewer wants the sum of the counts in the marked rows. Four rows fit on a scrap of paper. What could the reviewer check if there were a billion rows and the two tables had already been committed to?

Sum-check replaces the total with a question about the values of two polynomials at a single, randomly chosen point. The potential saving turns on how the reviewer obtains those values. We can follow the arithmetic on four rows and then ask which costs grow when the archive does. The underlying technique dates to work by Lund, Fortnow, Karloff and Nisan on interactive proofs for algebraic computations. Thaler gives the modern Boolean-hypercube formulation in section 4.1 of *Proofs, Arguments, and Zero-Knowledge*.[^lfkn][^thaler]

## Give the rows an address

Assign each row two address bits, $$x$$ and $$y$$. To keep the arithmetic small, use the field of integers modulo 17. After any addition or multiplication we can subtract a multiple of 17 without changing the field value.

| Address $$(x,y)$$ | Boxes $$A$$ | Included $$B$$ | Contribution |
| --- | ---: | ---: | ---: |
| (0, 0) | 2 | 1 | 2 |
| (0, 1) | 5 | 0 | 0 |
| (1, 0) | 3 | 1 | 3 |
| (1, 1) | 7 | 1 | 7 |

The four contributions add to 12. For now the reviewer is checking that field element. A report claiming an ordinary integer must also establish a permitted range for the total. If 29 boxes were possible, 12 and 29 would produce the same field element.

Extend each table to a polynomial that is linear in either coordinate when the other is held fixed. The unique such extensions of these tables are

$$
A(x,y)=2+x+3y+xy,\qquad B(x,y)=1-y+xy.
$$

Substitution at the four addresses reproduces the columns. Let $$g(x,y)=A(x,y)B(x,y)$$. Its values on the four addresses are the contributions. Its degree in either coordinate is at most two. The extensions also prescribe what the prover must compute away from those addresses. That matters because most of the verifier's challenges will land there.[^thaler]

## Follow both rounds

The prover first sends a polynomial in one variable. For an honest prover it is the sum of the two entries obtained by fixing the first coordinate to $$t$$ and letting the second coordinate take its two Boolean values.

$$
h_1(t)=g(t,0)+g(t,1)=(2+t)+(5+2t)t=2+6t+2t^2.
$$

The verifier receives three coefficients. This representation enforces the degree-two limit. At zero the polynomial gives 2, the total of the first two rows. At one it gives 10, the total of the last two. The verifier checks that the two endpoint values add to the claimed 12. Only after receiving the coefficients does it draw a fresh uniform field element. Suppose the draw is 3. The running claim becomes $$h_1(3)=38\equiv 4\pmod{17}$$.

The number 4 represents a new claim about a slice through the polynomial, even though the archive has no row labeled 3. The prover sends the polynomial for that slice.

$$
h_2(t)=g(3,t)=(5+6t)(1+2t)=5+16t+12t^2.
$$

Its endpoints are 5 and 16 modulo 17. They add to 4 modulo 17, just as the previous round requires. The verifier now draws its second fresh challenge. Suppose it is 4. The polynomial gives $$h_2(4)=261\equiv 6\pmod{17}$$. The verifier can finish by evaluating the two original extensions at $$(3,4)$$. Their values are $$29\equiv12$$ and $$9$$, whose product is $$108\equiv6$$. The two calculations agree.

Which polynomial the verifier evaluates matters even in this tiny example. One could multiply the columns first and extend the resulting four entries. Their multilinear extension would be $$2+x-2y+6xy$$. It gives 1 at $$(3,4)$$. Both constructions agree on every original row and yield the same total, yet they answer the final challenge differently. The verifier and prover must agree on the construction before the exchange begins.

## Why the verifier sends each challenge late

Suppose a prover claims an incorrect total. To pass the first endpoint check, its polynomial must differ from the honest one, since the honest endpoints add to the correct total. The difference is a nonzero polynomial of degree at most two. It has at most two roots in the field. Once the coefficients are fixed, a fresh uniform challenge lands on such a root with probability at most $$2/17$$. Only on those roots can the incorrect polynomial give the correct next claim.[^thaler]

If the first challenge carries a false claim forward, the same reasoning applies at the second round. The prover may adapt its second message to the first draw. The next draw remains uniform after that second message is fixed. If a false claim survives both draws without ever becoming true, the final evaluation catches it. Adding the two chances gives an upper bound of $$4/17$$ on accepting a false total in this example. This is a bound over draws for a false claim. It gives no estimate of the probability that a particular accepted archive report was false.

With $$v$$ address bits, the table has $$2^v$$ rows. If the publicly enforced degree limit in coordinate $$i$$ is $$d_i$$ and the challenge field has $$q$$ elements, the same argument bounds the chance of accepting a false sum by $$\min(1,\sum_{i=1}^{v}d_i/q)$$. A large field makes the root-counting argument useful at realistic depths. An honest prover passes for every sequence of challenges, including zero and one.[^thaler]

## What a short exchange costs

At thirty address bits the archive can represent more than a billion rows. For this product of two multilinear extensions the straightforward coefficient encoding sends three field elements per round, or ninety prover-to-verifier elements in total. The verifier supplies thirty challenges. These counts leave out whatever evidence establishes the final two polynomial values.

If the reviewer receives two raw tables, evaluating their multilinear extensions at an ordinary field point can take a pass over all the rows. If the reviewer has authenticated polynomial commitments to both extensions, it can instead verify evaluation proofs for the two values and multiply them. That route adds commitment construction, verification costs and the security assumptions of the chosen scheme. The commitments must identify the exact inputs and row ordering of the report. The prover also has to form the round polynomials from the data. Counting transmitted elements alone measures none of that work. Setty's *Spartan* gives a concrete construction that composes sum-check with polynomial commitments and accounts separately for preprocessing.[^spartan]

## What the reviewer learns

Consider moving one box from row $$(0,0)$$ to row $$(1,1)$$. Both rows are included, so the reported total stays at 12. Yet the first-round endpoints become 1 and 11, replacing 2 and 10. A reviewer who knows only the public mask and total can distinguish the two underlying inventories from the very first message. Hiding the original table commitments would still leave those endpoints visible.

A privacy claim therefore has to account for the entire conversation, including partial sums and openings. Chiesa, Forbes and Spooner construct a zero-knowledge variant using an interactive proof model in which the prover also supplies an oracle that the verifier can query. Their guarantee applies to that construction and its query model.[^zk] The archive can now specify what its reviewer may see. Publishing 12 means releasing the total. Sending the first polynomial also releases both half-table totals. If the archive promises to keep those subtotals private, its protocol must explain how to simulate the reviewer's entire view using only the public information and the permitted output.

[^lfkn]: Carsten Lund, Lance Fortnow, Howard Karloff and Noam Nisan, [*Algebraic Methods for Interactive Proof Systems*](https://lance.fortnow.com/papers/files/ip.pdf), *Journal of the ACM* 39(4), 1992. Section 3 develops the interactive reduction for the permanent.
[^thaler]: Justin Thaler, [*Proofs, Arguments, and Zero-Knowledge*](https://people.cs.georgetown.edu/jthaler/ProofsArgsAndZK.pdf), section 4.1, in particular Theorem 4.1 and Table 4.1 on soundness and costs. The archive and field transcript are illustrative.
[^spartan]: Srinath Setty, [*Spartan: Efficient and General-Purpose zkSNARKs without Trusted Setup*](https://www.microsoft.com/en-us/research/publication/spartan-efficient-and-general-purpose-zksnarks-without-trusted-setup/), CRYPTO 2020. See the overview of computation commitments and the reduction to claims about polynomial evaluations.
[^zk]: Alessandro Chiesa, Michael A. Forbes and Nicholas Spooner, [*A Zero Knowledge Sumcheck and its Applications*](https://arxiv.org/abs/1704.02086), introduction and main result on zero knowledge in the interactive probabilistically checkable proof model.
