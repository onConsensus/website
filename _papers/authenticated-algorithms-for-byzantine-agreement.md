---
title: Authenticated Algorithms for Byzantine Agreement
slug: authenticated-algorithms-for-byzantine-agreement
paper_authors:
- D. Dolev
- H. R. Strong
venue: SIAM Journal on Computing 12(4), pp. 656–666
year: 1983
doi: 10.1137/0212045
paper_url: https://epubs.siam.org/doi/10.1137/0212045
pdf_url: https://www.csa.iisc.ac.in/~arpita/BroadcastBAReadingGroup/DS83.pdf
tags:
- consensus
- byzantine-agreement
- digital-signatures
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A valid signature identifies who sent a notice. How many rounds must the recipients allow before they can agree on what everyone should record?"
key_results:
  - "The designated sender’s input must prevail when the sender behaves correctly. If it misbehaves, the correct participants must still choose a common output."
  - "The paper gives a worst-case lower bound of t + 1 synchronous phases in its authenticated agreement model, where t bounds the number of faulty processors."
  - "A matching construction uses t + 1 phases and O(nt) messages from correct processors, for n processors and a positive fault bound t."
---

{% include research-revision.html %}

## The missing recipient

A registrar must announce which of two examination rooms to use. Three desks await its notice. Everyone knows which verification key belongs to each participant. Messages between correct participants arrive within the designated round, and at most one of the four participants can behave arbitrarily. By a fixed deadline the correct desks must record the same outcome. If the registrar follows the protocol, that outcome must be its chosen room.[^paper]

Take a two-round signature-chain version of the protocol. In round one, only the west desk receives the registrar’s signed notice for Room A. The other desks hear nothing. West can check the signature immediately, yet the signature reveals nothing about which desks have received the notice. In round two West adds its signature to the notice and sends it to the other desks. Every correct desk now has qualifying evidence for Room A. If it is the only room in their sets when the round closes, they all record it.[^rounds]

Change the example so that the registrar also sent a signed notice for Room B to the east desk in round one. East relays its notice in round two just as West does. All three desks now have evidence for both rooms. A common rule, specified before the run, can tell them all to record “await rescheduling.” Both signatures remain valid. They establish that the registrar issued conflicting notices, and the round for forwarding gives every correct desk the evidence to apply the same rule.

## Why count signatures and rounds together?

In this presentation a new value introduced during round two needs a chain with two distinct signers, beginning with the registrar. A lone signature from the registrar that first arrives in round two does not qualify. With at most one faulty participant, a qualifying pair contains an honest signer. If that signer is the registrar, it sent its notice to everyone initially. If that signer is a desk, it sent the signed relay to everyone. A relay records that the desk saw the statement. It need not express the desk's preference for either room.[^rounds]

Dolev and Strong show that authentication still leaves a worst case requiring *t + 1* phases when the protocol must tolerate up to *t* faulty processors in their model. Their paper also gives a construction attaining that bound while controlling the number of messages correct processors send. The two-round example illustrates the timing argument for one possible fault. Applying its deadline to an ordinary network would require a separate justification for the assumed delivery bound. The [partial synchrony paper]({{ '/papers/consensus-in-the-presence-of-partial-synchrony/' | relative_url }}) examines what changes when that bound, or the time it starts to hold, is unknown.[^paper]

[^paper]: D. Dolev and H. R. Strong, [original journal publication](https://epubs.siam.org/doi/10.1137/0212045), 1983, pp. 656–666. The registrar and desks are illustrative.
[^rounds]: Tim Roughgarden, [*Foundations of Blockchains*, lecture 2](https://timroughgarden.github.io/fob21/l/l2.pdf), sections 10–11, presents a signature-chain version of authenticated broadcast and proves agreement in the final round.
