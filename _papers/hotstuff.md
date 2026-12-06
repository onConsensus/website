---
title: "HotStuff: BFT Consensus with Linearity and Responsiveness"
slug: hotstuff
paper_authors: ["Maofan Yin", "Dahlia Malkhi", "Michael K. Reiter", "Guy Golan Gueta", "Ittai Abraham"]
venue: "ACM Symposium on Principles of Distributed Computing (PODC ’19), pp. 347–356"
year: 2019
paper_url: "https://malkhi.com/files/HotStuff-PODC2019.pdf"
doi: "10.1145/3293611.3331591"
arxiv: "1803.05069"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "How can a new leader recover enough evidence to move promptly? HotStuff uses compact certificates and an additional voting phase to simplify leadership changes."
key_results:
  - "After stabilization, a correct leader can advance at the speed of actual message delivery once enough correct replicas share its view."
  - "Threshold signatures let a leader forward compact evidence of a quorum. In a successful view the number of authenticators sent grows linearly with the number of replicas."
  - "Chained HotStuff pipelines the voting phases across blocks. In its three-chain rule, a replica commits an ancestor after checking the required links."
tags: [consensus, bft, replication, blockchain]
---

{% include research-revision.html slug="hotstuff" %}

## What does the next leader need to learn?

A leader collecting votes can disappear before everyone sees the result. Its successor needs enough evidence to propose safely even when some participants know more than others. Requests for that evidence can themselves become expensive if every participant forwards a large collection of individual signatures.

Basic HotStuff (section 4) is a Byzantine fault-tolerant (BFT) protocol with three voting phases called prepare, pre-commit, and commit. Replicas send votes to a leader, which combines enough valid shares into a compact *quorum certificate* for a proposal, view and phase. The replacement leader gathers reports of earlier certificates and extends the highest relevant certificate it learns about. Each correct replica also checks whether the proposal extends its locked branch or carries a justification from a higher view than its lock. Those local rules explain how a certificate becomes useful in the next view.[^hotstuff]

## Which block becomes final?

Use four replicas with at most one Byzantine member. Three votes form a quorum. Imagine four successive proposals labeled A, B, C, and D. B directly extends A and carries a certificate for A. C does the same for B, and D for C. A replica receiving D can trace three consecutive certified parent links back to A. Under the paper’s Chained HotStuff rule, it can commit A and its ancestors. B has two such links extending it, C has one, and D has none. Each needs further evidence to commit.[^chain]

Now change one detail. Suppose D points to C as its parent but carries a certificate for B. B is still an ancestor, yet that certificate skips C. The simple three-chain rule no longer licenses the same conclusion from these four proposals alone. This is why counting three certificates somewhere in a history gives a poor test for finality. Figure 2 illustrates a similar gap.

## What does linear communication measure?

With compact certificates, one leader can send a proposal to its peers, collect their votes, and distribute one combined certificate. Table 1 counts *authenticators* after network stabilization. Its linear bound is for a successful view or a single leader failure. The same table accounts separately for a sequence of faulty leaders. Application payload size, the cost of making and checking signatures, and actual end-to-end response time require their own measurements.

Read section 3 for fixed membership, authenticated channels and partial synchrony. In sections 4 and 5, follow one certificate as the protocol switches from separate phases to pipelined proposals. The pacemaker coordinates views so that enough correct participants eventually work with the same correct leader. [Partial synchrony](/papers/consensus-in-the-presence-of-partial-synchrony/) supplies the timing vocabulary. [PBFT](/papers/practical-byzantine-fault-tolerance/) provides an earlier design for carrying evidence across a change of leader.

[^hotstuff]: Maofan Yin, Dahlia Malkhi, Michael K. Reiter, Guy Golan Gueta, and Ittai Abraham, [PODC 2019 paper, especially Table 1 and sections 3–4](https://malkhi.com/files/HotStuff-PODC2019.pdf). The [authors’ preprint](https://arxiv.org/abs/1803.05069) has the subtitle *BFT Consensus in the Lens of Blockchain*.
[^chain]: Yin and colleagues, [Chained HotStuff, section 5 and Figure 2](https://malkhi.com/files/HotStuff-PODC2019.pdf#page=7).
