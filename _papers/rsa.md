---
title: "A Method for Obtaining Digital Signatures and Public-Key Cryptosystems"
slug: rsa
paper_authors: ["Ronald L. Rivest", "Adi Shamir", "Leonard Adleman"]
venue: "Communications of the ACM 21(2), pp. 120–126"
year: 1978
doi: "10.1145/359340.359342"
paper_url: "https://people.csail.mit.edu/rivest/pubs/RSA78.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A secret calculation can leave evidence anyone can check. What exactly has a reader learned after verifying a publisher’s signature?"
key_results:
  - "The construction pairs a public modular exponent with a private exponent so that applying both recovers the original message representative."
  - "The recipient’s public operation can serve confidentiality, while the signer’s public operation enables verification."
  - "Factoring the modulus suffices to recover the private exponent. The paper leaves open whether every efficient method of inverting the public operation would require factoring."
tags: [cryptography, public-key-cryptography, digital-signatures]
---

{% include research-revision.html %}

## Who owns which key?

A publisher wants any library to check its catalog notices. It also wants a bookseller to be able to send it a confidential reply. Rivest, Shamir and Adleman describe one mathematical construction that illustrates both uses. The person who must keep a secret changes from the recipient of a confidential message to the author of a public signature.[^method]

Use a miniature example to follow the two directions. The public modulus is 55, the product of 5 and 11. The public exponent is 3 and the private exponent is 27. Their product, 81, leaves remainder 1 when divided by 40, the product of 4 and 10. This relationship makes the two operations undo each other. All results in the table are remainders modulo 55.

| Purpose | First operation on the number 7 | Second operation |
| --- | --- | --- |
| Send a value to the publisher | The bookseller computes 7³, obtaining 13. | The publisher raises 13 to power 27 and recovers 7. |
| Check a value from the publisher | The publisher computes 7 to power 27, obtaining 28. | A library raises 28 to power 3 and obtains 7. |

Each row can be verified with ordinary integer arithmetic. The value 7 stands for an already encoded message. These tiny numbers make the inverse relationship visible. They provide no secrecy, and the bare arithmetic leaves out the message encoding and checks that a signature or encryption scheme needs.[^standard]

## What would the librarian accept?

Suppose a signed notice says “edition 7 is approved.” If the librarian accepts a signature using a known publisher key, the next question is what the publisher authorized. An older, accurately signed notice could still refer to yesterday's edition. The catalog needs its own rules for version, issuer and date. It also needs a trusted way to associate the verification key with the publisher. The paper makes a related distinction when it gives a signed electronic check a unique number so that copying it does not authorize a second payment.[^method]

Read section IV for the signature story and section V for the arithmetic. Then read section IX.D, where the authors distinguish the consequences of factoring from the open converse. For a different use of a public value, compare [Diffie and Hellman on key agreement]({{ '/papers/new-directions-in-cryptography/' | relative_url }}).

[^method]: R. L. Rivest, A. Shamir, and L. Adleman, [1978 journal paper](https://people.csail.mit.edu/rivest/pubs/RSA78.pdf), sections IV–V and IX.D.
[^standard]: [RFC 8017](https://www.rfc-editor.org/rfc/rfc8017.html), sections 5, 7 and 8, distinguishes RSA primitives from encryption and signature schemes.
