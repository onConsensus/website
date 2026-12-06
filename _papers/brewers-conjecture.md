---
title: "Brewer’s Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services"
slug: brewers-conjecture
paper_authors: ["Seth Gilbert", "Nancy Lynch"]
venue: "ACM SIGACT News 33(2), pp. 51–59"
year: 2002
doi: "10.1145/564585.564601"
paper_url: "https://www.comp.nus.edu.sg/~gilbert/pubs/BrewersConjecture-SigAct.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A release setting changes in one region. What can another region promise to a reader while all communication between the two regions is lost?"
key_results:
  - "No read/write object can guarantee atomic consistency and a terminating response at every non-failing node across all fair asynchronous executions that allow partitions."
  - "A non-failing replica isolated from a completed write can have the same local observations as in an execution in which the write never occurred."
  - "Even the paper's partially synchronous model retains the impossibility when messages between groups can be lost indefinitely."
tags: [consistency, availability, distributed-systems]
---

{% include research-revision.html %}

## Which release should the reader see?

Two regions, East and West, store a setting that names the current release. Initially both hold release 7. Both regions keep running, but messages between them stop arriving. Consider two histories for the same setting.

| History | East | West |
| --- | --- | --- |
| The release stays at 7 | Nobody writes a new value. | A client asks for the current release. |
| The release changes to 8 | A client writes 8 and receives acknowledgment. | A client then asks for the current release. |

In the first history the correct answer is 7. In the second, the write completes before the read begins, so an atomic register must return 8. West sees the same initial value, receives the same request, and hears nothing from East in either history. If West must provide a value in both histories, one of those answers must be wrong. East could defer its acknowledgment, or West could defer its read, until the regions communicate. With a permanent partition, at least one of those requests can then wait forever.[^proof]

## What counts as a response?

The consistency in this proof is [linearizability](/papers/linearizability/) for a read/write object. The availability requirement covers every request delivered to a non-failing node and allows any finite response time. For the read operation in the table, a successful response carries a value. A service may sensibly show “temporarily unavailable,” but a client still lacks the requested read. A percentage of successful requests over a month answers a different engineering question.[^definitions]

## Read the theorem one operation at a time

A release service might promise that a request for an immutable, already-cached build can succeed in either region. A request for the *current* release needs evidence about later writes. The two endpoints can offer different guarantees within the same service. To apply the theorem, specify the object, the response the client is owed, and the failures under which that response must arrive.

Read sections 2 and 3.1 for the definitions and the two executions behind Theorem 1. Then compare section 4.2. A timer can tell West how long it has waited. Even with the extra timing assumptions in that section, West cannot learn which release East acknowledged while communication remains cut.[^timing]

[^definitions]: Seth Gilbert and Nancy Lynch, [original paper, sections 2.1–2.3](https://www.comp.nus.edu.sg/~gilbert/pubs/BrewersConjecture-SigAct.pdf#page=2), 2002.
[^proof]: Gilbert and Lynch, [section 3.1, Theorem 1](https://www.comp.nus.edu.sg/~gilbert/pubs/BrewersConjecture-SigAct.pdf#page=4).
[^timing]: Gilbert and Lynch, [section 4, especially Theorem 2](https://www.comp.nus.edu.sg/~gilbert/pubs/BrewersConjecture-SigAct.pdf#page=7).
