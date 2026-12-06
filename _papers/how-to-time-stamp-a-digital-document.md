---
title: "How to Time-Stamp a Digital Document"
slug: how-to-time-stamp-a-digital-document
paper_authors: ["Stuart Haber", "W. Scott Stornetta"]
venue: "Journal of Cryptology 3(2), pp. 99–111"
year: 1991
doi: "10.1007/BF00196791"
paper_url: "https://doi.org/10.1007/BF00196791"
pdf_url: "https://link.springer.com/content/pdf/10.1007/BF00196791.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "Before Bitcoin, Haber and Stornetta asked who else should hold the evidence that a document existed by a certain time."
key_results:
  - "A timestamp service can process a document’s digest while its owner retains the original bytes."
  - "Linking neighboring requests distributes evidence that constrains later changes to their order."
  - "A second scheme selects witnesses from a public directory using the document digest."
tags: [cryptography, timestamping, history]
---

{% include research-revision.html %}

## The date on a receipt

An editorial office accepts a confidential manuscript before noon and reveals it a month later. The author still has the file, but anyone can edit the date on a file or type yesterday’s date into a letter. What evidence could the office give a reader who doubts its account?

Haber and Stornetta begin with a useful economy. The office can send a cryptographic digest of the manuscript, so the timestamp service need never receive the manuscript itself. When the text is released, readers can compute the digest from the disclosed bytes and compare it with the receipt. The paper then asks what happens if the party issuing receipts is willing to cooperate with someone who wants a false date.[^timestamp]

## A receipt that another client can check

Picture three clients arriving in a row. An architect files a drawing, the office submits its manuscript digest, and a laboratory files a report. In the linking scheme the service gives the office a signed certificate with its sequence position, time, digest and information from the previous certificate. Once the next request arrives, the office also learns which client followed it.[^timestamp]

The laboratory’s copy now carries evidence of the office’s submission. If the office later presents a receipt for a different manuscript in that position, a reader can ask the laboratory for its certificate and compare the digests. The reader has a piece of evidence outside the custody of both the office and the service. This check depends on clients retaining records, on finding a credible witness, and on the difficulty of producing two different documents with the same digest.[^timestamp]

## What date can a reader infer?

Suppose a manuscript written on Monday receives its timestamp on Friday. A valid receipt gives evidence the matching version existed by Friday. Monday remains a claim about its earlier history. Even an exact byte-for-byte match leaves authorship and the accuracy of the reporting as separate questions.

Read sections 5.1 and 5.2 side by side. The second scheme uses the digest to select several witnesses who sign a time. Section 6.1 explains how this moves work to the moment of submission, when the selected witnesses must be reachable. Section 6.2 separates the time of stamping from the time of creation.[^timestamp] For the later problem of choosing between competing transaction histories, read [Bitcoin]({{ '/papers/bitcoin-a-peer-to-peer-electronic-cash-system/' | relative_url }}).

[^timestamp]: Stuart Haber and W. Scott Stornetta, [How to Time-Stamp a Digital Document](https://link.springer.com/content/pdf/10.1007/BF00196791.pdf), sections 4–6, especially the comparison of the two schemes on p. 106.
