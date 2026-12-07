---
title: On Lattices, Learning with Errors, Random Linear Codes, and Cryptography
slug: learning-with-errors
paper_authors:
- Oded Regev
venue: Journal of the ACM 56(6), article 34, pp. 1–40
year: 2009
doi: 10.1145/1568318.1568324
paper_url: https://people.csail.mit.edu/vinodv/6892-Fall2013/regev.pdf
tags:
- cryptography
- lattice-cryptography
- public-key-cryptography
- learning-with-errors
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A receiver can read an encrypted bit even when the equations used to hide it contain deliberate errors. How much error can the receiver afford?"
key_results:
  - "Learning with errors asks for a hidden vector from random modular linear equations whose answers contain small, independently sampled errors."
  - "The paper gives a quantum reduction from specified worst-case lattice approximation problems to solving learning with errors at suitable parameters."
  - "Its classical public-key encryption scheme encodes one bit at a time. Correct decryption depends on how far the accumulated error moves the encoded bit."
---

{% include research-revision.html %}

## Read a bit on a circle

Suppose a sender wants to encrypt a single yes-or-no answer. Regev’s public key contains a collection of equations involving the recipient’s secret vector. Each published answer includes a small random error. The sender selects a random subset of equations and adds them together. The recipient can subtract the contribution of the secret vector, leaving the sum of the errors and an offset that represents the answer.[^scheme]

Work modulo 17 and take the secret vector to be (2, 5). Imagine the sender’s subset contains the two rows below. For the first exact answer, multiply matching coordinates and add them, obtaining 1 × 2 + 2 × 5 = 12. The table exposes the secret and the two errors so the reader can check the arithmetic.

| Public row | Exact answer | Sampled error | Published answer |
| --- | ---: | ---: | ---: |
| (1, 2) | 12 | −1 | 11 |
| (3, 1) | 11 | −1 | 10 |

Adding the public rows gives (4, 3). The published answers add to 21, or 4 modulo 17. To send zero the sender leaves that 4 alone. To send one the sender adds 8, obtaining 12. The recipient computes 4 × 2 + 3 × 5 = 23, or 6 modulo 17, and subtracts 6 from the received number.

For zero the remainder is 15, two steps from zero if one walks around the circle of seventeen residues. For one the remainder is 6, two steps from 8. Choosing the closer of the two centers decodes each bit correctly. The two errors have moved either center by exactly the same amount. A sufficiently large sum of errors could carry a value into the other center’s region. Lemma 5.1 relates that risk to the distribution of the accumulated error.[^scheme]

## Which direction does the hardness result go?

The decoding calculation shows what a recipient can do with the secret. The hardness theorem asks what an efficient solver for the underlying *learning* problem would imply. Under the paper’s specified dimension, modulus and noise conditions, such a solver would yield a quantum algorithm for two worst-case approximation problems. In one, GapSVP, the task is to distinguish a lattice with a short nonzero vector from one whose shortest vector exceeds a larger promised bound. In the other, SIVP, the task is to find a full set of linearly independent short vectors. The sender and recipient use ordinary classical arithmetic. The quantum steps belong to the reduction. The modulus 17 example demonstrates correctness for one subset and supplies no hardness estimate.[^reduction]

[^scheme]: Oded Regev, [full paper](https://people.csail.mit.edu/vinodv/6892-Fall2013/regev.pdf), section 5, particularly the encryption and decryption rules and Lemma 5.1. The two public rows and their errors are illustrative.
[^reduction]: Regev, [the author’s publication record](https://cs.nyu.edu/~regev/publications.php), links the 2009 journal article and identifies its STOC 2005 precursor. See Theorem 1.1 in the full paper for the quantum reduction and its parameter restrictions.
