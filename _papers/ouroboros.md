---
title: "Ouroboros: A Provably Secure Proof-of-Stake Blockchain Protocol"
slug: ouroboros
paper_authors: ["Aggelos Kiayias", "Alexander Russell", "Bernardo David", "Roman Oliynykov"]
venue: "Advances in Cryptology – CRYPTO 2017, Part I, pp. 357–388"
year: 2017
doi: "10.1007/978-3-319-63688-7_12"
paper_url: "https://www.iog.io/papers/ouroboros-a-provably-secure-proof-of-stake-blockchain-protocol"
pdf_url: "https://opencryptology.org/2016/889/versions/20200417T103614Z.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "If one participant owns a quarter of the stake, what does that imply about the next four opportunities to produce a block?"
key_results:
  - "In the fixed-stake model, the chance of selection for a slot follows each participant’s share of stake."
  - "The security analysis connects the distribution of slot leaders to the probability that honest participants retain conflicting histories."
  - "The construction for evolving stake uses past ledger state and fresh randomness across epochs. Its proof depends on timing, stake movement, and corruption assumptions."
tags: [consensus, proof-of-stake, randomness]
---

{% include research-revision.html %}

## Four slots in a small ledger

Picture a ledger with 100 units of stake. Mira controls 25 and other participants control 75. A *slot* is a scheduled opportunity to make a block. In the paper’s idealized fixed-stake model, selecting the leader for a slot amounts to sampling the owner of a random unit of stake. Mira has a one-in-four chance each time. Across four slots her expected number of opportunities is one.[^slots]

How often could Mira get none? With four independent draws the probability is three quarters multiplied by itself four times, or 81/256, about 32 percent. A run of four other leaders is unsurprising. Dividing the same 25 units between five keys leaves the total probability of selecting one of Mira’s keys at one quarter. The expectation counts opportunities. An assigned leader still needs to be online and deliver a valid block for that slot to contribute to the ledger.

## From individual draws to a common history

Why should a reader care about the entire sequence of draws? A node decides which history to extend using the blocks it has received. Each block can carry a valid signature from an eligible leader, yet two nodes can temporarily see different histories. The authors study which sequences of honest and adversarial slots could support competing chains that diverge far back. Their security argument connects the probability of those sequences to the depth at which a transaction is considered settled.[^slots]

The calculation with Mira illustrates leader selection in isolation. A settlement estimate also needs the share of stake following the protocol, the settlement depth, and the network and participation assumptions. In particular, the original design relies on a common notion of time so participants can recognize slots.

## When the balances change

Suppose Mira transfers ten units shortly before an epoch boundary. Participants could see different recent blocks containing that transfer. Which balance should determine her chance of selection? The evolving-stake construction groups slots into epochs and takes the relevant distribution from sufficiently old ledger state. It uses fresh randomness for an epoch and places limits on how quickly stake and adversarial control can change.[^epochs]

Start with the ideal leader assignment in section 4.1 of the authors’ expanded text. Then return to the staged construction to see which assumptions it replaces. [The Bitcoin backbone paper]({{ '/papers/the-bitcoin-backbone-protocol/' | relative_url }}) provides a comparison using similar ledger properties with a different resource governing block production.

[^slots]: Aggelos Kiayias, Alexander Russell, Bernardo David, and Roman Oliynykov, [conference publication](https://doi.org/10.1007/978-3-319-63688-7_12), 2017. The [expanded text](https://opencryptology.org/2016/889/versions/20200417T103614Z.pdf), revised in 2019, presents the static-stake model in section 4.
[^epochs]: [Authors’ expanded text](https://opencryptology.org/2016/889/versions/20200417T103614Z.pdf), staged protocol overview, especially stages 2 and 3, and the subsequent analysis of dynamic stake.
