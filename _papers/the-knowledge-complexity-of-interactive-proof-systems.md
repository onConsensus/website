---
title: "The Knowledge Complexity of Interactive Proof Systems"
slug: the-knowledge-complexity-of-interactive-proof-systems
paper_authors: ["Shafi Goldwasser", "Silvio Micali", "Charles Rackoff"]
venue: "SIAM Journal on Computing 18(1), pp. 186–208"
year: 1989
doi: "10.1137/0218012"
paper_url: "https://doi.org/10.1137/0218012"
pdf_url: "https://people.csail.mit.edu/silvio/Selected%20Scientific%20Papers/Proof%20Systems/The_Knowledge_Complexity_Of_Interactive_Proof_Systems.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "A verifier can become convinced that a square root exists without learning the root. A simulator makes the privacy claim precise."
key_results:
  - "The paper defines zero knowledge by comparing a verifier’s real interaction with an efficiently simulated one."
  - "It gives a perfect zero-knowledge proof system for quadratic residuosity and a statistical zero-knowledge proof system for the paper’s quadratic nonresiduosity language."
  - "Soundness and zero knowledge answer different questions about the same interaction."
tags: [cryptography, zero-knowledge, interactive-proofs]
---

{% include research-revision.html %}

## A proof can reveal too much

Imagine proving that a certain number has a square root modulo another number. Sending the root would settle the matter immediately. It would also give the recipient a root to keep. Goldwasser, Micali and Rackoff examine whether a verifier can come away convinced while learning only what it could have generated for itself from the public statement. This guide follows the 1989 journal version.[^gmr]

## Follow one challenge

The public claim is that 9 is a square modulo 35. For this hand calculation, every number is small enough to inspect. The protocol works with invertible remainders, the numbers relatively prime to 35 in this example. In one round of the section 5 protocol, the prover squares a random such remainder and sends the result. Suppose it sends 16. The verifier chooses one of two challenges at random.[^gmr]

| Challenge | One possible reply | What the verifier checks |
| --- | --- | --- |
| Give a root of the number you sent | 4 | 4² mod 35 = 16 |
| Give a root of that number times the public value | 12 | 12² mod 35 = 4, and (16 × 9) mod 35 = 4 |

Only one row is played in a round. For a false public claim, the prover cannot produce valid replies to both challenges for the same first message. If both roots existed and were invertible, dividing the second root by the first would give a root of the public value. That gives the verifier at least a one-in-two chance of detecting a false claim in a round. Fresh independent challenges compound that chance over repetitions.[^gmr]

This toy example happens to make every square root easy to find from the public inputs alone. The paper quantifies the guarantee over inputs of growing size, where trying all possibilities becomes expensive.

## Why believe the interaction reveals so little?

The two-row calculation explains **soundness**. **Zero knowledge** needs another argument. On a true statement, an efficient simulator that knows the public input can generate the verifier’s view without consulting the prover. The section 5 result is perfect zero knowledge, so the real and simulated views have the same distribution. Producing one plausible transcript would be a weaker accomplishment. The full argument also covers an efficient verifier that departs from the prescribed behavior.[^gmr]

Read section 3 for the definition, then section 5 twice, once for each argument. When someone describes a modern system as zero knowledge, ask which inputs are public. A proof can hide a private witness while its public statement identifies a transaction or a participant. Proof size, interaction and the cost of verification are further design choices. For how those costs enter a contemporary construction, see [Folding Schemes Without Romance]({{ '/feed/folding-schemes-without-romance' | relative_url }}).

[^gmr]: Shafi Goldwasser, Silvio Micali, and Charles Rackoff, [The Knowledge Complexity of Interactive Proof Systems](https://doi.org/10.1137/0218012), sections 3–6. The numbers in the table are an illustrative round of the quadratic-residuosity protocol.
