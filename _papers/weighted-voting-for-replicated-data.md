---
title: Weighted Voting for Replicated Data
slug: weighted-voting-for-replicated-data
paper_authors:
- David K. Gifford
venue: Seventh ACM Symposium on Operating Systems Principles (SOSP ’79), pp. 150–162
year: 1979
doi: 10.1145/800215.806583
paper_url: https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/gifford79.pdf
tags:
- distributed-systems
- replication
- quorums
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A reader reaches two copies of a file. The older copy carries twice the voting weight of the newer one. Which version should the reader return?"
key_results:
  - "When the read and write thresholds sum to more than the total voting weight, every read quorum intersects every write quorum."
  - "The votes determine whether enough representatives have answered. Version numbers identify a current representative within that set."
  - "The serial consistency result builds on an underlying transactional storage system that makes writes atomic and protects concurrent reads."
---

{% include research-revision.html %}

## A vote buys a place in the read

Four depots hold copies of a railway timetable. Give depots A, B, C and D three, two, one and one votes respectively. All seven votes belong to this one file. Set its read threshold to three votes and its write threshold to five. Initially every depot holds edition 11. A transaction writes edition 12 to A, C and D and commits. Those three depots account for five votes. B still holds edition 11.[^gifford]

A booking office can now reach only B and C. B reports edition 11 and C reports edition 12. Together they carry three votes, enough for a read. If the office chose the edition with more votes among the responses, it would return the obsolete timetable by a margin of two to one. Gifford's reader compares version numbers once it has a quorum. It can obtain edition 12 from C. A reader that hears only from B has two votes and must keep waiting.

The arithmetic explains why the rule works. In a seven-vote system, at most two votes can lie outside a completed five-vote write. A three-vote read cannot fit entirely outside it. The reader therefore has at least one representative of the latest completed write when examining this sequence of committed transactions. It need only fetch the timetable itself from one current representative.[^read]

## What happens when the largest depot closes?

Suppose A goes offline. B, C and D can assemble four votes. Readers can still find the timetable, but an editor cannot commit an update under the five-vote rule. If the file had instead been configured with read and write thresholds of four from the outset, those three depots could meet both thresholds. The price shows up on normal days too. A, which formerly served a read on its own, would need another depot to answer. A choice about outages has changed the cost of an ordinary lookup.

The calculation assumes a fixed configuration and replicas that report their stored versions faithfully. Gifford also requires the representatives used for a write to be current and relies on the transactional file system beneath them to order conflicting operations. Counting replies alone would leave concurrent updates and interrupted writes unresolved. Compare the [Dynamo paper]({{ '/papers/dynamo/' | relative_url }}), where the application can encounter concurrent versions and has to decide what their contents mean together.[^transactions]

[^gifford]: David K. Gifford, [original conference paper](https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/gifford79.pdf), sections 1 and 3.2. The depots, vote weights and editions are illustrative.
[^read]: Gifford, [section 3.3, implementation](https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/gifford79.pdf#page=4), on collecting a read quorum and selecting a current representative.
[^transactions]: Gifford, [conference publication](https://doi.org/10.1145/800215.806583), section 3.1 and the appendix on serial consistency.
