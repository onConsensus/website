---
title: "Dynamo: Amazon’s Highly Available Key-value Store"
slug: dynamo
paper_authors: ["Giuseppe DeCandia", "Deniz Hastorun", "Madan Jampani", "Gunavardhan Kakulapati", "Avinash Lakshman", "Alex Pilchin", "Swaminathan Sivasubramanian", "Peter Vosshall", "Werner Vogels"]
venue: "21st ACM Symposium on Operating Systems Principles (SOSP 2007), pp. 205–220"
year: 2007
doi: "10.1145/1294261.1294281"
paper_url: "https://www.amazon.science/publications/dynamo-amazons-highly-available-key-value-store"
pdf_url: "https://cdn.amazon.science/ac/1d/eb50c4064c538c8ac440ce6a1d91/dynamo-amazons-highly-available-key-value-store.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two successful writes can leave a reader with two versions of the same object. Dynamo records enough history to explain when an application must choose how to combine them."
key_results:
  - "An update carries the context of the version its client read. Vector clocks let Dynamo recognize when one version descends from another."
  - "Concurrent versions may both reach the reader. The application can reconcile their meanings and write back a common descendant."
  - "Dynamo can temporarily place replicas on alternative nodes during failures and hand the data back to the intended owners later."
tags: [replication, eventual-consistency, distributed-systems]
---

{% include research-revision.html %}

## One reading list, two edits

Imagine a library application using the key `reading-list` to store one patron's book selections. The list contains *Maps*. Two devices read this version before a connection between storage nodes fails. The phone adds *Tides* and saves `[Maps, Tides]`. The tablet removes *Maps* and saves an empty list. Enough reachable nodes accept each write. Later, a device retrieving the list can receive both versions.[^versions]

Which one supersedes the other? Each device built on the original copy. Neither knew about the other edit. The empty list could express a wish to remove the one book visible on the tablet. It tells us little about what its user would have done on seeing *Tides*. Choosing the last value to arrive would make the result depend on the route the messages took.

## Read the object’s history

Dynamo attaches a *vector clock* to a version. For an illustration with two coordinating nodes, write two counters in the order A, B. Let the starting version have counters (1, 0). A's update produces (2, 0), and B's independent update produces (1, 1). Each new pair equals or exceeds the original in both positions. Compare the new pairs with each other and the first counter favors A's version while the second favors B's. The clock comparison establishes that neither descends from the other.[^versions]

The application now has to choose a policy. Taking the union of both lists preserves *Tides* and brings back *Maps*. Honoring the removal as well as the addition would require more evidence about the edits, such as records of the individual operations. Once the client chooses a result, it can write it with the context for both branches. The store can then recognize the new version as their descendant.

## When a successful write reaches substitute nodes

During a temporary failure, Dynamo can place a copy on a reachable substitute that holds it for the intended node. Later delivery helps replicas catch up. It cannot decide what the patron meant by an empty list. Read section 4.4 on object versions alongside section 4.6 on recovering from temporary failures. Then compare [Gilbert and Lynch on partitions](/papers/brewers-conjecture/). Here the read interface itself allows conflicting versions, an important detail when asking which consistency guarantee a service offers.[^handoff]

[^versions]: Giuseppe DeCandia and colleagues, [published paper, section 4.4 and Figure 3](https://cdn.amazon.science/ac/1d/eb50c4064c538c8ac440ce6a1d91/dynamo-amazons-highly-available-key-value-store.pdf), 2007. The books and counters illustrate the version rules.
[^handoff]: DeCandia and colleagues, [Amazon’s paper record and full text](https://www.amazon.science/publications/dynamo-amazons-highly-available-key-value-store), section 4.6 on hinted handoff.
