---
title: "The Sybil Attack"
slug: the-sybil-attack
paper_authors: ["John R. Douceur"]
venue: "1st International Workshop on Peer-to-Peer Systems (IPTPS 2002), pp. 251–260"
year: 2002
doi: "10.1007/3-540-45748-8_24"
paper_url: "https://www.microsoft.com/en-us/research/publication/the-sybil-attack/"
pdf_url: "https://www.microsoft.com/en-us/research/wp-content/uploads/2002/01/IPTPS2002.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "If three peers promise to hold three copies of a file, what evidence shows that three independent operators made the promise?"
key_results:
  - "Distinct network identities can belong to the same entity, undermining systems that rely on independent replicas."
  - "In the paper’s model, direct resource tests depend on bounds on relative capacity and on when identities are tested."
  - "Accepting endorsements from existing identities makes the initial trust in those endorsers consequential."
tags: [identity, peer-to-peer, trust, consensus]
---

{% include research-revision.html %}

## Count what can fail together

A volunteer archive stores one copy of a collection with each of three peers. Each peer returns a receipt signed by a different key. When the reader checks all three signatures, she learns that the receipts are valid for those keys. If all three keys belong to one operator, a single decision to leave the archive could still remove every copy. The archive has counted keys. Its preservation plan depends on independent operators.

Douceur calls the participant behind the messages an *entity*, and the name under which the participant appears an *identity*. The model gives the observer reliable delivery while withholding direct knowledge of the remote entities. This choice isolates the identity problem from packet loss or delay.[^douceur]

## What would count as independent evidence?

One option is to ask the peers to demonstrate a scarce resource. Such a test can establish capacity at a particular moment. To infer the number of independent participants from the result, the observer would also need to know how capacity varies between participants, and whether the tests overlap in time. An institution with three times the resources of a small archive may legitimately supply as much storage as three small archives. Those physical resources could still share one administrator and one decision about retention.[^douceur]

Another option is to accept endorsements from peers the archive already recognizes. Section 3 considers this separately because an endorsement inherits the assumptions that justified trusting the endorser. The chain of signatures can be perfectly valid even when its first set of trusted identities represents fewer independent entities than expected.[^douceur]

## What changes for consensus?

A membership policy might enroll three named institutions and check which institution controls each voting key. That gives the archive a source of evidence it lacked in the original model. The paper’s reasoning directs attention to how that enrollment authority recognizes members, and to which kinds of independence it verifies. Three legal entities, for example, can purchase hosting from the same provider.

Read section 2 before the four lemmas in section 3. For each claim, write down what the observer sees and what it hopes to infer. Then compare two answers from this library. [PBFT]({{ '/papers/practical-byzantine-fault-tolerance/' | relative_url }}) begins with a known set of replicas and a bound on how many may misbehave. [Bitcoin]({{ '/papers/bitcoin-a-peer-to-peer-electronic-cash-system/' | relative_url }}) assigns influence over chain selection through accumulated computational work. Neither participant counts nor numbers of distinct keys alone measure that work.

[^douceur]: John R. Douceur, [The Sybil Attack](https://www.microsoft.com/en-us/research/wp-content/uploads/2002/01/IPTPS2002.pdf), sections 1–3. The volunteer archive is an illustrative application of the distinction between an entity and an identity.
