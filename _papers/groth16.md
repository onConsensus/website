---
title: On the Size of Pairing-Based Non-interactive Arguments
slug: groth16
paper_authors:
- Jens Groth
venue: Advances in Cryptology – EUROCRYPT 2016, Part II, LNCS 9666, pp. 305–326
year: 2016
doi: 10.1007/978-3-662-49896-5_11
paper_url: https://discovery.ucl.ac.uk/id/eprint/1501201/
pdf_url: "https://discovery.ucl.ac.uk/id/eprint/1501201/1/Groth_SNARK9.pdf"
tags:
- cryptography
- zero-knowledge
- zk-snarks
- pairings
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A verifier can check three group elements and accept a private calculation. What calculation did the verification key actually describe?"
key_results:
  - "Groth constructs a preprocessing argument of knowledge for arithmetic circuit satisfiability with a proof of three group elements."
  - "The verification equation uses three pairings once a fixed term is precomputed. Verification also processes the public inputs."
  - "The reference string depends on the relation. The zero-knowledge property concerns the private witness for the public statement."
---

{% include research-revision.html %}

## What did the counting circuit ask?

A collection has four samples. A laboratory wants to prove that exactly two passed an inspection while keeping the four individual results private. Give the verifier the public total 2. Give the prover four private values and a circuit specifying how to check them. The paper supplies a short argument that the prover knows a satisfying assignment for the stated relation. Writing that relation is the laboratory’s job.[^groth]

Consider a first circuit that checks only that the four values sum to 2 in the field of integers modulo 17. The values 1, 0, 1 and 0 satisfy it. So do 4, 15, 0 and 0, since 19 and 2 have the same remainder. Both witnesses answer the question encoded by that circuit. Only the first is a list of four pass-or-fail results.

For each private value *b*, add the constraint *b(b − 1) = 0*. In a field, a product can be zero only if one of its factors is zero. Every permitted *b* is therefore either 0 or 1. The ordinary integer sum of four such values lies between 0 and 4, so within that range a field sum of 2 identifies exactly two passes. There are six distinct assignments that satisfy the corrected statement. The verifier can know the count without learning which pair passed.[^relation]

## Where the work and trust go

Groth encodes the relation as a quadratic arithmetic program. A setup step produces parameters specific to it. The prover uses its witness to build a proof consisting of two elements in one group and one in a second group. The verifier combines the public inputs with terms from the verification key and checks a pairing equation. Increasing the number of private gates can leave the transmitted proof the same size while increasing setup or prover work. Increasing the number of public inputs also changes what the verifier must process.[^cost]

Which key did the laboratory publish? A proof for the sum-only circuit remains a proof for that weaker question even if the report’s cover says “two samples passed.” And even the corrected circuit admits an invented pair of passes. If readers need to establish that the four values came from identified inspections, the public statement must tie them to authenticated records. A short proof can preserve that link only if the relation actually checks it. For the earlier definition of what a verifier learns from a proof, read [Goldwasser, Micali and Rackoff](/papers/the-knowledge-complexity-of-interactive-proof-systems/).

[^groth]: Jens Groth, [paper and author manuscript at UCL](https://discovery.ucl.ac.uk/id/eprint/1501201/), EUROCRYPT 2016. The four inspections are an illustrative relation.
[^relation]: Groth, [published paper](https://doi.org/10.1007/978-3-662-49896-5_11), discussion of quadratic arithmetic programs and the separation of the statement from its witness.
[^cost]: Groth, [conference manuscript](https://iacr.org/archive/eurocrypt2016/96650272/96650272.pdf), construction and efficiency analysis, including the precomputation in the verifier’s reference string.
