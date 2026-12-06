---
title: "Communication Theory of Secrecy Systems"
slug: communication-theory-of-secrecy-systems
paper_authors: ["Claude E. Shannon"]
venue: "Bell System Technical Journal 28(4), pp. 656–715"
year: 1949
doi: "10.1002/j.1538-7305.1949.tb00928.x"
paper_url: "https://www.cs.virginia.edu/~evans/greatworks/shannon1949.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "An observer correctly predicts most messages before seeing a single one. Shannon asks whether seeing the encrypted message improves those odds."
key_results:
  - "Perfect secrecy preserves the observer’s prior probability for every possible message after any ciphertext with positive probability is observed."
  - "In the finite model with exact decryption and perfect secrecy for arbitrary message probabilities, there must be at least as many possible keys as possible messages."
tags: [cryptography, information-theory, privacy]
---

{% include research-revision.html %}

## What can the weather station’s neighbor infer?

A weather station sends one of two instructions at noon each day. It usually sends *open* and occasionally sends *close*. A neighbor knows that four out of five instructions are expected to be *open*. That knowledge already makes *open* a good guess. The station wants to preserve those odds even if the neighbor records its transmission.

For one transmission, give the station and its receiver a shared, secret, fair coin toss independent of the instruction. On heads the station sends 0 for *open* and 1 for *close*. On tails it reverses the labels. The receiver knows which convention to use. A fresh toss is available for each instruction. The example assumes that both signals take the same time to send.

| Instruction | Prior probability | Chance of sending 0 given the instruction | Probability of that instruction and signal 0 |
| --- | ---: | ---: | ---: |
| Open | 4/5 | 1/2 | 2/5 |
| Close | 1/5 | 1/2 | 1/10 |

Together the last two entries give a probability of one half for signal 0. Of the cases in which 0 appears, the share for *open* is (2/5) divided by (1/2), or 4/5. Signal 1 gives the same result. The receiver recovers the instruction exactly, while the neighbor retains the same useful guess as before.[^secrecy]

## Why count the keys?

Choose any ciphertext that can occur. For every possible message, some key must let that message produce the chosen ciphertext. Otherwise observing it would rule out a message. With a fixed key, the receiver must obtain one unambiguous answer. Each possible message therefore needs a different key that explains this ciphertext. This gives Shannon’s lower bound on the number of possible keys in the finite model.[^secrecy]

The station's schedule matters. If it transmits only on days when the gates close, the presence of a transmission tells its neighbor the instruction without any need to inspect the signal. Read Shannon's footnote on representing silence by a blank message alongside Theorem 6. Then compare [Chaum’s guide to anonymous mail]({{ '/papers/untraceable-electronic-mail/' | relative_url }}), which asks what an observer can learn from who sends and who receives.[^record]

[^secrecy]: Claude E. Shannon, [original paper](https://www.cs.virginia.edu/~evans/greatworks/shannon1949.pdf), Part II, “Perfect Secrecy,” Theorem 6 and the finite-key argument on pp. 679–681.
[^record]: Shannon, [1949 publication record](https://doi.org/10.1002/j.1538-7305.1949.tb00928.x). The observation about a blank message is footnote 9 in the original.
