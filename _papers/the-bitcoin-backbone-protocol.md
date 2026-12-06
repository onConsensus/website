---
title: "The Bitcoin Backbone Protocol: Analysis and Applications"
slug: the-bitcoin-backbone-protocol
paper_authors: ["Juan Garay", "Aggelos Kiayias", "Nikos Leonardos"]
venue: "Advances in Cryptology – EUROCRYPT 2015, Part II, pp. 281–310"
year: 2015
doi: "10.1007/978-3-662-46803-6_10"
paper_url: "https://www.research.ed.ac.uk/en/publications/the-bitcoin-backbone-protocol-analysis-and-applications/"
pdf_url: "https://www.weusecoins.com/assets/pdf/library/The%20Bitcoin%20Backbone%20Protocol.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two honest miners can disagree about the newest block. How far back must a disagreement reach before it threatens an earlier payment?"
key_results:
  - "Common prefix describes how much of two honest participants’ chains must agree after recent blocks are set aside."
  - "Chain quality bounds the share of adversarial blocks in a sufficiently long consecutive segment of an honest participant’s chain."
  - "The guarantees depend jointly on hashing power and how quickly honest participants can communicate relative to block production."
tags: [consensus, bitcoin, proof-of-work]
---

{% include research-revision.html %}

## Read two copies of the same ledger

Suppose a payment appears in block C. Two honest miners show you their local chains at the same point in a run. Both show the sequence A, B, C, D. One continues with E and F. The other continues with X and Y. Does the disagreement affect the payment?

Try the *common prefix* test from the 2015 conference paper. Choose a depth of two and trim the last two blocks from the first chain. What remains, A through D, is a prefix of the second chain. Repeat the test in the other direction and it succeeds again. Now try a depth of one. The first trimmed chain ends in E, which the second chain never contained. The same pair of observations passes one test and fails the other. Neither fork changes the payment in C.[^backbone]

Two blocks here make the example easy to inspect. A merchant choosing a confirmation depth needs an estimate of the chance that a deeper disagreement occurs. One snapshot supplies no such estimate. The authors derive probability bounds across executions of their protocol model. They assume a fixed population and relate the permitted adversarial hashing power to the rate at which participants learn about each other’s blocks.[^model]

## Who gets space in the shared history?

Agreement on older blocks leaves another question open. Who contributed them? For a *chain quality* test, move a window of a specified length along a chain and count adversarial contributions in every position. Suppose a ten-block window contains three adversarial blocks. Its observed fraction is three tenths. The bound must hold for every window covered by the definition. The next ten blocks could have a different composition. In a proof or simulation the analyst can label which participants control which blocks. A reader of a public ledger rarely has equivalent information about ownership.[^backbone]

Start with definitions 2 and 3 in section 3.2. Then read the authors’ public-ledger application and separate two promises a payment system makes. An accepted transfer should stay accepted, and a valid transfer submitted to honest participants should eventually be recorded under the stated conditions. [Nakamoto’s original white paper]({{ '/papers/bitcoin-a-peer-to-peer-electronic-cash-system/' | relative_url }}) explains the system that motivated those questions.[^model]

[^backbone]: Juan Garay, Aggelos Kiayias, and Nikos Leonardos, [EUROCRYPT conference text](https://iacr.org/archive/eurocrypt2015/90560288/90560288.pdf), section 3.2, definitions 2 and 3. The lettered chains illustrate these definitions.
[^model]: [Published chapter](https://doi.org/10.1007/978-3-662-46803-6_10), introduction and analysis of the public transaction ledger. The PDF button opens the [July 2015 manuscript](https://www.weusecoins.com/assets/pdf/library/The%20Bitcoin%20Backbone%20Protocol.pdf). The section numbers in this guide refer to the conference edition. The authors also maintain an [expanded version and revision history](https://eprint.iacr.org/2014/765).
