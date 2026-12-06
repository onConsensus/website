---
title: "What an Encrypted Archive Reveals Through Its Access Pattern"
subtitle: "Eight archive records move through a Path ORAM tree. A checked trace follows the hidden position map, the client stash and the traffic needed to conceal a lookup."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: [oblivious-ram, access-patterns, case-study]
excerpt: "Eight records move through a Path ORAM tree, showing how hidden positions and a client stash protect lookups while timing and recovery need separate treatment."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A historical archive encrypts its records before renting storage from another organization. The storage operator cannot read a file, but it sees the same location retrieved immediately after every request concerning one donor. Repeated locations can connect events even when the file contents remain confidential.

Oblivious RAM, or ORAM, addresses the relationship between a program's logical requests and the physical locations an observer sees. Goldreich and Ostrovsky formalized oblivious simulation around access patterns that do not distinguish inputs with the same running time.[^foundations] This leaves an essential question for the archive: which observations does its particular deployment actually conceal?

The following eight-record exercise illustrates Path ORAM. The record names, placements and random choices are invented; no production system was benchmarked. A small bucket size keeps the trace readable and supplies no quantified stash-overflow guarantee.

## Give each block a private destination

Path ORAM stores encrypted blocks in buckets on a binary tree. A private position map assigns each logical block a leaf. The block must reside somewhere on that leaf's path to the root, or in a private client buffer called the stash. An access fetches the old assigned path, chooses a fresh random leaf for the requested block, and writes the fetched path back with freshly encrypted blocks and dummies. Placement proceeds from leaf toward root, respecting the assigned paths.[^path]

For our example, use four leaves, labeled `00`, `01`, `10` and `11`, with two slots per bucket. The root is at level zero and leaves at level two. Assign A and E to `00`, B and F to `01`, C and G to `10`, and D and H to `11`. Start with this valid placement:

| Bucket | Real blocks | Why they fit |
| --- | --- | --- |
| Root | A, D | Every assigned path includes the root |
| Prefix `0` | B, E | Both assigned labels start with `0` |
| Prefix `1` | C, H | Both assigned labels start with `1` |
| Leaf `00` | None | Two dummy slots |
| Leaf `01` | F | F is assigned to `01` |
| Leaf `10` | G | G is assigned to `10` |
| Leaf `11` | None | Two dummy slots |

The positions are displayed here so a reader can check the example. The storage operator must not receive this plaintext table or the position map.

## Follow three accesses through the stash

First read A. Its old label is `00`, so fetch the root, prefix `0` and leaf `00`. Those buckets contain A, D, B and E. Suppose A's new random label is `11`.

Writing the path back from its leaf, E fits at `00`; B fits at prefix `0`; A and D fit at the root. Fill unused slots with dummies. The stash is empty after this access. Although A has been assigned `11`, it does not move directly into that leaf: the operation only writes the old `00` path.

Next read E, also through old path `00`, and suppose E is reassigned to `11`. Now A, D and E all require the right side of the tree, while this writeback visits the left side. B fits at prefix `0`. Only two of A, D and E fit at the root. Choose alphabetical order when equally eligible, leaving E in the stash.

Finally read A again. Its old label is now `11`; suppose its new label becomes `01`. Fetching path `11` collects A, D, C and H, and E is already in the stash. Place D and E at leaf `11`, C and H at prefix `1`, and A at the root. The stash becomes empty.

| Logical request | Path fetched | New private label | Residual stash |
| --- | --- | --- | --- |
| Read A | `00` | `11` | Empty |
| Read E | `00` | `11` | E |
| Read A | `11` | `01` | Empty |

Every block still exists exactly once, and every placement satisfies its label's path. A direct enumeration of these three transitions checks both properties. That validates the example's arithmetic and placement choices, not the protocol's cryptographic security.

The operator sees `00, 00, 11`. The repeated path came from two different logical records, while the repeated record used two different paths. This is a useful illustration, although one favorable trace cannot establish privacy. The security argument depends on the prescribed random assignments, encryption and observation model across possible executions.[^path]

E's temporary absence from the server also creates an operational obligation. After the second access, losing the stash loses the only current copy of E. Calling it a cache would encourage an unsafe recovery assumption. Its contents are part of the database state.

## Count bytes before claiming efficiency

Every access in this example reads three two-slot buckets and writes three two-slot buckets. That is twelve block transfers, even for a read whose contents stay unchanged. At 4 KiB per payload block:

$$
\begin{aligned}
\text{traffic} &= 2\times2\times3\times4\ \mathrm{KiB}\\
&=48\ \mathrm{KiB}.
\end{aligned}
$$

This excludes identifiers, authentication data, encryption overhead, network framing and any recursive position-map access. The seven server buckets provide fourteen slots, or 56 KiB of payload storage, for eight real records totaling 32 KiB. As an alternative design, downloading all eight records from a flat encrypted layout would transfer 32 KiB of payload, less than one illustrated ORAM access. Downloading this padded ORAM tree itself would require 56 KiB. Small examples should expose costs as well as mechanics.

The eight two-bit leaf labels occupy sixteen bits in an ideal packed position map. A real controller additionally needs addresses, encryption state, temporary fetched paths and persistent stash capacity. One residual block in this trace is not a safe capacity recommendation. The original paper's formal stash bound uses five slots per bucket and a specified tree height; it cannot be transferred to our two-slot demonstration.[^path]

As the database grows, storing the position map privately can become a substantial burden. Recursive designs put that map into another, smaller ORAM, adding further protected accesses.[^zerotrace] For the archive's procurement estimate, each recursion level belongs in the network and latency calculation. Reporting only the data tree's twelve transfers would omit work if the implementation used recursion.

## Decide which observations remain public

Suppose a request for one donor triggers three logical reads, while another triggers thirty. Concealing each block address does not make the resulting traffic totals equal. Likewise, a conspicuous burst immediately after a public inquiry may still link activity to an event. The archive should specify a workload envelope before claiming that observers cannot distinguish those requests.

One proposed envelope might reserve twenty logical access slots every minute, inserting dummy requests when there is less work. Under the toy transfer accounting, that spends 960 KiB of payload traffic each minute before other overhead. A request needing thirty accesses spans at least two such intervals if it cannot borrow extra slots. Privacy choices now have visible consequences for queueing, capacity and response time.

This proposed schedule is not an implementation of Obladi. That research system shows why a transaction service needs more than a block primitive: it combines concurrency control, fixed-size batches, dummy requests and epoch-based durability. Its read batches follow fixed intervals, and transaction completion is coordinated with epoch boundaries.[^obladi] The archive would need equivalent precision about its own transaction and recovery rules before multiple readers share one controller.

## Preserve the trusted state across failures

Now imagine that the controller acknowledges a change after storing new encrypted buckets but before preserving its updated map and stash. A restart with the old map may search the wrong path. Recovering an old snapshot of everything may be internally consistent while silently discarding an acknowledged update. The archive's recovery specification must identify one authoritative committed state covering both server data and private metadata.

Against an actively malicious storage operator, the service also needs to detect altered data and replay. Authenticated tree commitments can cover bucket contents and structure; freshness depends on retaining the appropriate trusted commitment. ZeroTrace treats integrity, persistent state and the controller's own access patterns as explicit concerns, rather than assuming an enclave automatically makes all memory activity oblivious.[^zerotrace]

For this archive, an incident drill should therefore ask whether a restored controller can reject stale state, recover stashed records and resume without issuing a revealing special access pattern. A successful decryption is insufficient evidence that the restored database is current. A fresh backup that omitted the stash is insufficient evidence that it is complete.

The design review ends with a concrete contract: which controller is trusted, which address observations are hidden, which timing and volume remain observable, what happens at capacity limits, and which durable state determines recovery. Path ORAM supplies a way to conceal logical accesses. The archive must make the surrounding service preserve that promise through ordinary operation and inconvenient failures.

The provider can still refuse to return a path. Availability therefore needs its own service and recovery arrangement, evaluated alongside the confidentiality claim.

[^foundations]: Oded Goldreich and Rafail Ostrovsky, *Software Protection and Simulation on Oblivious RAMs*, Journal of the ACM 43(3), May 1996, pp. 431–473, [author's paper page](https://www.wisdom.weizmann.ac.il/~oded/p_soft.html). The oblivious-simulation formulation separates input-dependent addresses from executions of equal duration.
[^path]: Emil Stefanov et al., *Path ORAM: An Extremely Simple Oblivious RAM Protocol*, [expanded manuscript, arXiv:1202.5150v3](https://arxiv.org/pdf/1202.5150v3), 14 January 2014, building on CCS 2013. See §§2–3 and Figure 1 for the observation model, placement invariant and access procedure; §5, Theorem 1 for the five-slot stash bound; §6.4 for the integrity extension. The two-slot trace and byte counts here are original illustrative calculations.
[^zerotrace]: Sajin Sasy, Sergey Gorbunov and Christopher W. Fletcher, [*ZeroTrace: Oblivious Memory Primitives from Intel SGX*](https://www.ndss-symposium.org/wp-content/uploads/2018/02/ndss2018_02B-4_Sasy_paper.pdf), NDSS 2018, §§III–V, especially the position-map recursion, integrity extension and oblivious controller operations. Its SGX assumptions describe that research design, not every enclave or current processor.
[^obladi]: Natacha Crooks, Matthew Burke, Ethan Cecchetti, Sitar Harel, Rachit Agarwal and Lorenzo Alvisi, [*Obladi: Oblivious Serializable Transactions in the Cloud*](https://www.usenix.org/system/files/osdi18-crooks.pdf), OSDI 2018, §§6–8, especially batching logic, epoch fate-sharing and recovery. Obladi uses Ring ORAM; the example in this article follows Path ORAM instead.
