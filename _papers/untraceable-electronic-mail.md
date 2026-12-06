---
title: "Untraceable Electronic Mail, Return Addresses, and Digital Pseudonyms"
slug: untraceable-electronic-mail
paper_authors: ["David L. Chaum"]
venue: "Communications of the ACM 24(2), pp. 84–90"
year: 1981
doi: "10.1145/358549.358563"
paper_url: "https://users.ece.cmu.edu/~adrian/731-sp04/readings/Chaum81.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Encrypted mail can still reveal who wrote to whom. Chaum asks what a mail service must do to protect the relationship between correspondents."
key_results:
  - "A mix transforms sealed messages and releases equal-sized items in batches to conceal the correspondence between incoming and outgoing items."
  - "A cascade distributes trust across several mixes. The argument depends on a mix on the route preserving the correspondence in confidence."
  - "An untraceable return address lets a correspondent receive a reply while withholding their ordinary address from the person replying."
tags: [cryptography, privacy, anonymity, identity]
---

{% include research-revision.html %}

## What is visible outside the envelope?

Three readers send encrypted requests to a network of library branches. A person watching the links sees three readers send mail and three branches receive it. If each request travels straight to its destination, the observer can record which reader contacted which branch without opening anything. The library may have kept the book titles private while revealing which reader uses its specialist collection.

Chaum calls a computer that helps conceal this correspondence a *mix*. It processes a batch of equal-sized items, removing an encryption layer from each. It sends the resulting items onward in an order determined by their output values. The first arrival has no special claim on the first departure. Changing the appearance of each item also matters, since a distinctive envelope would otherwise survive a change of order.[^mix]

## Work through one batch

Suppose each of the three readers submitted one request and each of three branches received one. Those facts admit six possible one-to-one assignments. An observer who learns from an independent source that Rui wrote to the music branch has only two assignments left for the other two readers. The calculation counts possibilities. Assigning probabilities would require assumptions about the readers’ habits and the observer's other evidence.

This is also why a description of a mix should say what traffic it groups together. An observer who can identify all but one of the items in a batch can also identify which input went with the remaining output. The paper considers cascades of mixes so that no single operator needs to be entrusted with the whole correspondence. The anonymity argument depends on its cryptographic assumptions and on at least one mix in the cascade performing its role and keeping its correspondence secret.[^mix]

## How can the branch send a reply?

In the section on return addresses, a reader can supply routing information usable for a reply without disclosing their ordinary address to the recipient. The later discussion of pseudonyms takes up a different need. A signing key can let the branch recognize future messages from the same pseudonym. That continuity is itself information the branch retains. When evaluating a service, distinguish the ability to reply, the ability to recognize a returning correspondent, and knowledge of their civil identity.[^reply]

[^mix]: David L. Chaum, [original article](https://users.ece.cmu.edu/~adrian/731-sp04/readings/Chaum81.pdf), especially “Assumptions” and the treatment of a single mix and cascades. The three-reader batch is an illustrative example.
[^reply]: Chaum, [“Return Addresses” and “Digital Pseudonyms”](https://crysp.uwaterloo.ca/courses/pet/F07/cache/www.freehaven.net/anonbib/cache/chaum-mix.html). For the underlying public-key idea, see [Diffie and Hellman]({{ '/papers/new-directions-in-cryptography/' | relative_url }}).
