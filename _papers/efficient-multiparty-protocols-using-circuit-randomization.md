---
title: Efficient Multiparty Protocols Using Circuit Randomization
slug: efficient-multiparty-protocols-using-circuit-randomization
paper_authors:
- Donald Beaver
venue: Advances in Cryptology — CRYPTO ’91, LNCS 576, pp. 420–432
year: 1992
doi: 10.1007/3-540-46766-1_34
paper_url: https://link.springer.com/chapter/10.1007/3-540-46766-1_34
pdf_url: "https://link.springer.com/content/pdf/10.1007/3-540-46766-1_34.pdf"
tags:
- cryptography
- multiparty-computation
- secret-sharing
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Four custodians want to disclose only whether they all agreed. Beaver’s technique explains which products can be prepared before any custodian answers."
key_results:
  - "Correlated random values can be prepared before the parties supply their private inputs."
  - "The online computation can obtain a shared product from local linear operations and the opening of masked differences."
  - "Independent multiplication gates can use the same exchange, while a gate that consumes their outputs must wait for the preceding layer."
---

{% include research-revision.html %}

## Four private answers, one public decision

Four custodians must consent before an institution can release a collection. Each supplies a secret bit to two computing services. A one means consent. The services should disclose whether all four consented. A negative decision need not identify which custodian declined. The program is just the product of four bits. Yet multiplying shares on separate machines normally requires communication, and some of those exchanges have to happen in sequence.[^beaver]

Beaver proposed paying for some of the work before the inputs arrive. His CRYPTO ’91 paper appeared in the 1992 proceedings. The calculation here uses the modern *multiplication triple* account of the technique. Assume the services follow the protocol, keep their shares separate, and receive correctly generated preprocessing. The example counts online exchanges after input sharing.[^volume][^triples]

## What the services open

Work modulo two, where 1 + 1 = 0. For one multiplication of secret bits x and y, the services already hold shares of independent uniform bits a and b and shares of their product c = ab. Each service subtracts its mask shares from its input shares. Together they open the two differences d = x − a and e = y − b. The unmasked inputs stay shared. Since x = a + d and y = b + e, their product is c + db + ea + de. Multiplying a share by a public bit is local. The parties add the public term de to just one of the two output shares.[^triples]

Suppose the first two custodians say yes and no, respectively. For illustration, let their gate’s hidden masks both equal one. Both services learn d = 0 and e = 1. Substitution makes the reconstructed product 1 + 0 + 1 + 0 = 0. In an actual run the services keep that intermediate result shared. An observer of the two opened differences who lacks the masks sees an equally likely pair of bits for any given pair of answers.

## Count the waits

Pair the first two custodians and the last two. Both pairs use their own triple and can open their differences in one exchange. A second exchange handles the product of the two intermediate answers using a third triple. A left-to-right chain uses the same three triples but requires three successive multiplication exchanges. That distinction matters when the services are far apart. Both arrangements also require input delivery, preprocessing and reconstruction of the final bit.

The services can keep all intermediate answers hidden and still reveal something about a particular person. Three custodians who know that they all consented can deduce the fourth custodian’s answer from the released bit. The disclosure follows from the institution’s unanimity rule itself.[^beaver]

[^beaver]: Donald Beaver, [original conference paper](https://link.springer.com/chapter/10.1007/3-540-46766-1_34), pp. 420–432, on randomizing circuit gates and reducing online communication. The four custodians are illustrative.
[^volume]: Joan Feigenbaum, ed., [CRYPTO ’91 proceedings](https://link.springer.com/book/10.1007/3-540-46766-1), Springer, print edition published in February 1992.
[^triples]: David Evans, Vladimir Kolesnikov and Mike Rosulek, [*A Pragmatic Introduction to Secure Multi-Party Computation*](https://securecomputation.org/docs/pragmaticmpc.pdf#page=46), section 3.4, gives the modern multiplication-triple formulation.
